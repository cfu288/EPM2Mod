// Reads the H.264 stream of `epm2mod camera webcam` (http://127.0.0.1:8484/stream.h264, camwebcam.send_h264): each
// access unit exactly as the server cut it from the camera's encoder, decoded by VideoToolbox (the Mac's hardware
// decoder) into a BGRA pixel buffer of the pool's size, and mirrored when the unit's flags say so. No JPEG on the way.
// The feeding follows Mark One by Charlie Gleason (MIT, github.com/superhighfives/mark-one): slices as AVCC with a
// 4-byte length, and a new format description with every parameter set seen so far whenever a new one comes (the
// camera adds new PPSs between keyframes). No Mark One code is copied.
import Accelerate
import CoreMedia
import CoreVideo
import Foundation
import Network
import VideoToolbox

/// Splits the stream into access units: the HTTP response head, then for each unit its length (4 bytes, big-endian),
/// a flags byte (1: mirror the picture) and the unit.
struct UnitParser {
    private var buffer = Data()
    private var head = true
    static let limit = 8 << 20  // the camera's largest frame is 0xBF440 bytes

    /// Adds received bytes and returns the units now complete. Throws when the stream is not a unit stream.
    mutating func feed(_ data: Data) throws -> [(unit: Data, mirror: Bool)] {
        buffer.append(data)
        if head {
            guard let end = buffer.range(of: Data("\r\n\r\n".utf8)) else {
                if buffer.count > 4096 { throw MultipartParser.ParseError.tooLong }
                return []
            }
            let status = String(decoding: buffer[buffer.startIndex..<end.lowerBound], as: UTF8.self).lowercased()
            guard status.hasPrefix("http/"), status.split(separator: " ").dropFirst().first == "200" else {
                throw MultipartParser.ParseError.status(status)
            }
            buffer.removeSubrange(buffer.startIndex..<end.upperBound)
            head = false
        }
        var units: [(Data, Bool)] = []
        while buffer.count >= 5 {
            let s = buffer.startIndex
            let length = buffer[s..<s + 4].reduce(0) { $0 << 8 | Int($1) }
            guard length > 0, length < Self.limit else { throw MultipartParser.ParseError.tooLong }
            guard buffer.count >= 5 + length else { break }
            units.append((Data(buffer[s + 5..<s + 5 + length]), buffer[s + 4] & 1 == 1))
            buffer.removeSubrange(s..<s + 5 + length)
        }
        return units
    }
}

/// The NAL units of an Annex B access unit, without their start codes and trailing zero bytes.
func nalUnits(_ unit: Data) -> [Data] {
    unit.withUnsafeBytes { (raw: UnsafeRawBufferPointer) -> [Data] in
        guard let base = raw.baseAddress else { return [] }
        let code: [UInt8] = [0, 0, 1]
        var starts: [Int] = []  // the first byte after each start code
        var at = 0
        while at < raw.count, let hit = memmem(base + at, raw.count - at, code, 3) {
            at = base.distance(to: hit) + 3
            starts.append(at)
        }
        return starts.indices.compactMap { k in
            var end = k + 1 < starts.count ? starts[k + 1] - 3 : raw.count
            while end > starts[k], raw[end - 1] == 0 { end -= 1 }  // the next start code's zero, or trailing zeros
            return end > starts[k] ? Data(raw[starts[k]..<end]) : nil
        }
    }
}

/// The pic_parameter_set_id of a PPS NAL unit (its first Exp-Golomb number).
func ppsID(_ nal: Data) -> Int {
    let bytes = [UInt8](nal.dropFirst().prefix(8))
    var bit = 0
    func next() -> Int {
        guard bit < bytes.count * 8 else { return 1 }
        defer { bit += 1 }
        return Int(bytes[bit >> 3] >> (7 - UInt8(bit & 7)) & 1)
    }
    var zeros = 0
    while next() == 0 { zeros += 1 }
    var value = 1
    for _ in 0..<zeros { value = value << 1 | next() }
    return value - 1
}

/// Decodes access units one at a time with VideoToolbox, synchronously, into untagged BGRA pixel buffers of one size. After a
/// start or a failed unit it waits for a keyframe, so no picture is made from missing references.
final class H264Decoder {
    let width: Int32
    let height: Int32
    let log: (String) -> Void
    private var sps: Data?
    private var pps: [Int: Data] = [:]
    private var format: CMVideoFormatDescription?
    private var session: VTDecompressionSession?
    private var waiting = true
    private(set) var failures = 0

    init(width: Int32, height: Int32, log: @escaping (String) -> Void) {
        self.width = width
        self.height = height
        self.log = log
    }

    deinit {
        if let session { VTDecompressionSessionInvalidate(session) }
    }

    /// The picture of one access unit, or nil (before the first keyframe, or the unit failed).
    func decode(_ unit: Data) -> CVPixelBuffer? {
        var slices = Data()
        var fresh = false
        var key = false
        for nal in nalUnits(unit) {
            switch nal[nal.startIndex] & 0x1F {
            case 7:
                if nal != sps { sps = nal; fresh = true }
            case 8:
                let id = ppsID(nal)
                if pps[id] != nal { pps[id] = nal; fresh = true }
            case 1, 5:
                key = key || nal[nal.startIndex] & 0x1F == 5
                var length = UInt32(nal.count).bigEndian
                withUnsafeBytes(of: &length) { slices.append(contentsOf: $0) }
                slices.append(nal)
            default:
                break
            }
        }
        if waiting && !key { return nil }
        if fresh && !makeSession() { return nil }
        guard let session, let format, !slices.isEmpty, let sample = sampleBuffer(slices, format) else { return nil }
        var picture: CVPixelBuffer?
        var result: OSStatus = noErr
        let status = VTDecompressionSessionDecodeFrame(session, sampleBuffer: sample, flags: [], infoFlagsOut: nil) {
            status, _, image, _, _ in
            result = status
            picture = image
        }
        VTDecompressionSessionWaitForAsynchronousFrames(session)
        guard status == noErr, result == noErr, let picture else {
            failures += 1
            waiting = true
            log("a frame did not decode (\(status), \(result)); \(failures) so far; waiting for a keyframe")
            return nil
        }
        waiting = false
        // VideoToolbox tags the picture with the stream's color information; the extension's stream format
        // (Sample.swift) has none, as the pool's buffers, and CoreMedia refuses a sample buffer of a tagged picture in it
        // (-12743: 040b, every frame). The colors are already converted to BGRA.
        CVBufferRemoveAllAttachments(picture)
        return picture
    }

    /// A format description with the parameter sets seen so far; a new session only when the old one cannot take it.
    private func makeSession() -> Bool {
        guard let sps, !pps.isEmpty else { return false }
        let sets = [sps] + pps.keys.sorted().map { pps[$0]! }
        let bytes = sets.map { [UInt8]($0) }
        var made: CMFormatDescription?
        guard bytes.allSatisfy({ !$0.isEmpty }) else { return false }
        // Each recursive call keeps the previous parameter set's buffer borrowed.
        func create(_ pointers: [UnsafePointer<UInt8>]) -> OSStatus {
            if pointers.count < bytes.count {
                return bytes[pointers.count].withUnsafeBufferPointer { buffer in
                    create(pointers + [buffer.baseAddress!])
                }
            }
            return CMVideoFormatDescriptionCreateFromH264ParameterSets(
                allocator: kCFAllocatorDefault, parameterSetCount: sets.count, parameterSetPointers: pointers,
                parameterSetSizes: sets.map(\.count), nalUnitHeaderLength: 4, formatDescriptionOut: &made)
        }
        let status = create([])
        guard status == noErr, let made else {
            log("the stream's parameter sets were refused (\(status))")
            return false
        }
        format = made
        if let session, VTDecompressionSessionCanAcceptFormatDescription(session, formatDescription: made) {
            return true
        }
        if let session { VTDecompressionSessionInvalidate(session) }
        session = nil
        let attributes: NSDictionary = [
            kCVPixelBufferPixelFormatTypeKey: kCVPixelFormatType_32BGRA,
            kCVPixelBufferWidthKey: width,
            kCVPixelBufferHeightKey: height,
            kCVPixelBufferIOSurfacePropertiesKey: [:] as NSDictionary,
        ]
        let specification: NSDictionary = [kVTVideoDecoderSpecification_EnableHardwareAcceleratedVideoDecoder: true]
        var created: VTDecompressionSession?
        let made2 = VTDecompressionSessionCreate(
            allocator: kCFAllocatorDefault, formatDescription: made, decoderSpecification: specification,
            imageBufferAttributes: attributes, outputCallback: nil, decompressionSessionOut: &created)
        guard made2 == noErr, let created else {
            log("no H.264 decoder (\(made2))")
            return false
        }
        VTSessionSetProperty(created, key: kVTDecompressionPropertyKey_RealTime, value: kCFBooleanTrue)
        session = created
        let dimensions = CMVideoFormatDescriptionGetDimensions(made)
        log("H.264 decoder for \(dimensions.width) x \(dimensions.height), \(pps.count) PPS")
        return true
    }

    private func sampleBuffer(_ slices: Data, _ format: CMVideoFormatDescription) -> CMSampleBuffer? {
        var block: CMBlockBuffer?
        var size = slices.count
        guard
            CMBlockBufferCreateWithMemoryBlock(
                allocator: kCFAllocatorDefault, memoryBlock: nil, blockLength: size, blockAllocator: nil,
                customBlockSource: nil, offsetToData: 0, dataLength: size, flags: 0, blockBufferOut: &block)
                == noErr, let block
        else { return nil }
        let copied = slices.withUnsafeBytes {
            CMBlockBufferReplaceDataBytes(
                with: $0.baseAddress!, blockBuffer: block, offsetIntoDestination: 0, dataLength: size)
        }
        guard copied == noErr else { return nil }
        var sample: CMSampleBuffer?
        CMSampleBufferCreateReady(
            allocator: kCFAllocatorDefault, dataBuffer: block, formatDescription: format, sampleCount: 1,
            sampleTimingEntryCount: 0, sampleTimingArray: nil, sampleSizeEntryCount: 1, sampleSizeArray: &size,
            sampleBufferOut: &sample)
        return sample
    }
}

/// Reads http://127.0.0.1:8484/stream.h264 as MJPEGReader reads the motion JPEG stream, with the same calls.
final class H264Reader: MJPEGReader {
    private var units = UnitParser()
    private var decoder: H264Decoder

    required init(
        host: NWEndpoint.Host = "127.0.0.1", port: NWEndpoint.Port = 8484, path: String = "/stream.h264",
        pool: CVPixelBufferPool, onFrame: @escaping (CVPixelBuffer, CMTime) -> Void,
        log: @escaping (String) -> Void
    ) {
        let attributes = CVPixelBufferPoolGetPixelBufferAttributes(pool) as NSDictionary? ?? [:]
        decoder = H264Decoder(
            width: (attributes[kCVPixelBufferWidthKey] as? NSNumber)?.int32Value ?? 1920,
            height: (attributes[kCVPixelBufferHeightKey] as? NSNumber)?.int32Value ?? 1080, log: log)
        super.init(host: host, port: port, path: path, pool: pool, onFrame: onFrame, log: log)
    }

    override func reset() {
        units = UnitParser()
        decoder = H264Decoder(width: decoder.width, height: decoder.height, log: log)
    }

    override func consume(_ data: Data, arrived: CMTime) throws {
        for (unit, mirror) in try units.feed(data) {
            guard let picture = decoder.decode(unit) else { continue }
            if mirror {
                guard let flipped = reflect(picture) else { continue }
                onFrame(flipped, arrived)
            } else {
                onFrame(picture, arrived)
            }
        }
    }

    /// The picture flipped left to right, in a buffer of the pool.
    private func reflect(_ picture: CVPixelBuffer) -> CVPixelBuffer? {
        var made: CVPixelBuffer?
        guard CVPixelBufferPoolCreatePixelBuffer(kCFAllocatorDefault, pool, &made) == kCVReturnSuccess,
            let out = made
        else {
            log("no free pixel buffer")
            return nil
        }
        CVPixelBufferLockBaseAddress(picture, .readOnly)
        CVPixelBufferLockBaseAddress(out, [])
        defer {
            CVPixelBufferUnlockBaseAddress(out, [])
            CVPixelBufferUnlockBaseAddress(picture, .readOnly)
        }
        let rows = vImagePixelCount(min(CVPixelBufferGetHeight(picture), CVPixelBufferGetHeight(out)))
        let columns = vImagePixelCount(min(CVPixelBufferGetWidth(picture), CVPixelBufferGetWidth(out)))
        var source = vImage_Buffer(
            data: CVPixelBufferGetBaseAddress(picture), height: rows, width: columns,
            rowBytes: CVPixelBufferGetBytesPerRow(picture))
        var target = vImage_Buffer(
            data: CVPixelBufferGetBaseAddress(out), height: rows, width: columns,
            rowBytes: CVPixelBufferGetBytesPerRow(out))
        return vImageHorizontalReflect_ARGB8888(&source, &target, vImage_Flags(kvImageNoFlags)) == kvImageNoError
            ? out : nil
    }
}
