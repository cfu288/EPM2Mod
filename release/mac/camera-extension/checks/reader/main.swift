// The reader check: runs the camera extension's stream readers (extension/H264.swift, extension/MJPEG.swift) and its
// sample buffers (extension/Sample.swift) outside the extension, against a local stream, so their parsing, decoding,
// rate, reconnection and the frames a video app gets are checked with no camera and no installation.
//   reader-check make-jpeg PATH WIDTH HEIGHT     write a test JPEG (a gradient with noise)
//   reader-check make-h264 PATH SECONDS          write a test H.264 stream (1920 x 1080, 30 fps, a keyframe every 15
//                                                frames) as camwebcam.send_h264 sends it, every other second marked
//                                                mirror
//   reader-check read SECONDS FIRST [PORT] [h264]
//                                                read http://127.0.0.1:PORT/stream.mjpg (default 8484), or
//                                                /stream.h264, for SECONDS; pass: the first frame within FIRST s, then
//                                                at least 29 fps, every buffer 1920 x 1080, no gap over 0.5 s, median
//                                                decode 33 ms at most, and a sample buffer in the extension's stream
//                                                format for every frame
//   reader-check replay UNITS.h264 FRAMES.csv
//                                                decode a webcam run's saved units (a soak probe's frames.h264, cut by the
//                                                byte counts in its frames.csv: number,seen,returned,bytes) with the
//                                                extension's decoder; prints each unit that does not decode; pass: none
import Accelerate
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import Network
import UniformTypeIdentifiers
import VideoToolbox

let args = Array(CommandLine.arguments.dropFirst())

func now() -> Double { CMClockGetTime(CMClockGetHostTimeClock()).seconds }

func makeJPEG(path: String, width: Int, height: Int) {
    var pixels = [UInt8](repeating: 0, count: width * height * 4)
    var seed: UInt32 = 1
    for y in 0..<height {
        for x in 0..<width {
            seed = seed &* 1_664_525 &+ 1_013_904_223
            let noise = Int(seed >> 28)
            let i = (y * width + x) * 4
            pixels[i] = UInt8((x * 255 / width + noise) & 255)
            pixels[i + 1] = UInt8((y * 255 / height + noise) & 255)
            pixels[i + 2] = UInt8(((x + y) & 255))
            pixels[i + 3] = 255
        }
    }
    let context = CGContext(
        data: &pixels, width: width, height: height, bitsPerComponent: 8, bytesPerRow: width * 4,
        space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue)!
    let image = context.makeImage()!
    let url = URL(fileURLWithPath: path) as CFURL
    let destination = CGImageDestinationCreateWithURL(url, UTType.jpeg.identifier as CFString, 1, nil)!
    CGImageDestinationAddImage(destination, image, [kCGImageDestinationLossyCompressionQuality: 0.85] as CFDictionary)
    guard CGImageDestinationFinalize(destination) else { fatalError("cannot write \(path)") }
}

/// A moving gradient, 30 fps, encoded by VideoToolbox; each unit in Annex B with a delimiter first and the parameter sets
/// on keyframes, as the camera's encoder writes them.
func makeH264(path: String, seconds: Double) {
    var session: VTCompressionSession?
    var out = Data()
    let status = VTCompressionSessionCreate(
        allocator: nil, width: 1920, height: 1080, codecType: kCMVideoCodecType_H264, encoderSpecification: nil,
        imageBufferAttributes: nil, compressedDataAllocator: nil, outputCallback: nil, refcon: nil,
        compressionSessionOut: &session)
    guard status == noErr, let session else { fatalError("no H.264 encoder (\(status))") }
    VTSessionSetProperty(session, key: kVTCompressionPropertyKey_RealTime, value: kCFBooleanTrue)
    VTSessionSetProperty(session, key: kVTCompressionPropertyKey_AllowFrameReordering, value: kCFBooleanFalse)
    VTSessionSetProperty(session, key: kVTCompressionPropertyKey_MaxKeyFrameInterval, value: 15 as CFNumber)
    VTSessionSetProperty(session, key: kVTCompressionPropertyKey_AverageBitRate, value: 13_800_000 as CFNumber)
    let pool = makePixelBufferPool(width: 1920, height: 1080)
    let code = Data([0, 0, 0, 1])
    for k in 0..<Int(seconds * 30) {
        var made: CVPixelBuffer?
        CVPixelBufferPoolCreatePixelBuffer(nil, pool, &made)
        let picture = made!
        CVPixelBufferLockBaseAddress(picture, [])
        let base = CVPixelBufferGetBaseAddress(picture)!.assumingMemoryBound(to: UInt8.self)
        let row = CVPixelBufferGetBytesPerRow(picture)
        for y in 0..<1080 {
            for x in 0..<1920 {
                let p = base + y * row + x * 4
                p[0] = UInt8((x + k * 8) & 255)
                p[1] = UInt8((y + k * 4) & 255)
                p[2] = UInt8((x ^ y) & 255)
                p[3] = 255
            }
        }
        CVPixelBufferUnlockBaseAddress(picture, [])
        VTCompressionSessionEncodeFrame(
            session, imageBuffer: picture, presentationTimeStamp: CMTime(value: CMTimeValue(k), timescale: 30),
            duration: CMTime(value: 1, timescale: 30), frameProperties: nil, infoFlagsOut: nil
        ) { status, _, sample in
            guard status == noErr, let sample, let block = CMSampleBufferGetDataBuffer(sample),
                let format = CMSampleBufferGetFormatDescription(sample)
            else { fatalError("frame \(k) not encoded (\(status))") }
            var unit = code + Data([0x09, 0xF0])  // the access unit delimiter
            let attachments = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false) as? [NSDictionary]
            if attachments?.first?[kCMSampleAttachmentKey_NotSync] == nil {
                var count = 0
                CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
                    format, parameterSetIndex: 0, parameterSetPointerOut: nil, parameterSetSizeOut: nil,
                    parameterSetCountOut: &count, nalUnitHeaderLengthOut: nil)
                for i in 0..<count {
                    var pointer: UnsafePointer<UInt8>?
                    var size = 0
                    CMVideoFormatDescriptionGetH264ParameterSetAtIndex(
                        format, parameterSetIndex: i, parameterSetPointerOut: &pointer, parameterSetSizeOut: &size,
                        parameterSetCountOut: nil, nalUnitHeaderLengthOut: nil)
                    unit += code + Data(bytes: pointer!, count: size)
                }
            }
            var length = 0
            var pointer: UnsafeMutablePointer<CChar>?
            CMBlockBufferGetDataPointer(
                block, atOffset: 0, lengthAtOffsetOut: nil, totalLengthOut: &length, dataPointerOut: &pointer)
            let avcc = Data(bytes: pointer!, count: length)
            var at = 0
            while at + 4 <= avcc.count {
                let size = avcc[at..<at + 4].reduce(0) { $0 << 8 | Int($1) }
                unit += code + avcc[at + 4..<at + 4 + size]
                at += 4 + size
            }
            var header = UInt32(unit.count).bigEndian
            withUnsafeBytes(of: &header) { out.append(contentsOf: $0) }
            out.append(k / 30 % 2 == 0 ? 0 : 1)  // mirror every other second: both of the reader's paths
            out.append(unit)
        }
    }
    VTCompressionSessionCompleteFrames(session, untilPresentationTimeStamp: .invalid)
    guard FileManager.default.createFile(atPath: path, contents: out) else { fatalError("cannot write \(path)") }
}

func read(seconds: Double, first: Double, port: UInt16, h264: Bool) -> Never {
    var arrivals: [Double] = []
    var decodes: [Double] = []
    var sizes = Set<String>()
    var refused: [OSStatus: Int] = [:]
    let format = makeStreamFormat(width: 1920, height: 1080)
    let start = now()
    let kind: MJPEGReader.Type = h264 ? H264Reader.self : MJPEGReader.self
    let reader = kind.init(
        host: "127.0.0.1", port: NWEndpoint.Port(rawValue: port)!, path: h264 ? "/stream.h264" : "/stream.mjpg", pool: makePixelBufferPool(width: 1920, height: 1080),
        onFrame: { buffer, arrived in
            arrivals.append(arrived.seconds)
            decodes.append(now() - arrived.seconds)
            sizes.insert("\(CVPixelBufferGetWidth(buffer))x\(CVPixelBufferGetHeight(buffer))")
            let status = makeSample(buffer, format: format, arrived: arrived, frameRate: 30).status
            if status != noErr {
                if refused.isEmpty {
                    let attachments = CVBufferCopyAttachments(buffer, .shouldPropagate) as NSDictionary? ?? [:]
                    print("no sample buffer (\(status)) for a buffer of format \(CVPixelBufferGetPixelFormatType(buffer)),"
                        + " attachments \(attachments)")
                }
                refused[status, default: 0] += 1
            }
        }, log: { print(String(format: "%7.3f ", now() - start) + $0) })
    reader.start()
    Thread.sleep(forTimeInterval: seconds)
    reader.stop()
    reader.queue.sync {}
    guard arrivals.count > 1 else {
        print("FAIL: \(arrivals.count) frames")
        exit(1)
    }
    let firstAfter = arrivals[0] - start
    let fps = Double(arrivals.count - 1) / (arrivals.last! - arrivals[0])
    let gap = zip(arrivals.dropFirst(), arrivals).map { $0 - $1 }.max() ?? 0
    let median = decodes.sorted()[decodes.count / 2]
    let checks: [(String, Bool)] = [
        (String(format: "first frame after %.2f s (at most %.1f)", firstAfter, first), firstAfter <= first),
        (String(format: "%d frames at %.2f fps (at least 29)", arrivals.count, fps), fps >= 29),
        ("pixel buffers \(sizes.sorted().joined(separator: ", ")) (only 1920x1080)", sizes == ["1920x1080"]),
        (String(format: "longest gap %.3f s (at most 0.5)", gap), gap <= 0.5),
        (String(format: "median decode %.1f ms (at most 33)", median * 1000), median <= 0.033),
        (
            "sample buffers for \(arrivals.count - refused.values.reduce(0, +)) of \(arrivals.count) frames"
                + (refused.isEmpty ? "" : ", refused: \(refused)"), refused.isEmpty
        ),
    ]
    for (line, ok) in checks { print((ok ? "PASS: " : "FAIL: ") + line) }
    exit(checks.allSatisfy { $0.1 } ? 0 : 1)
}

func replay(units: String, frames: String) {
    guard let file = FileHandle(forReadingAtPath: units),
        let rows = try? String(contentsOfFile: frames, encoding: .utf8).split(whereSeparator: \.isNewline).dropFirst()
    else {
        print("FAIL: cannot read \(units) or \(frames)")
        exit(1)
    }
    var bad: [String] = []
    let decoder = H264Decoder(width: 1920, height: 1080, log: { _ in })
    var decoded = 0
    for (index, row) in rows.enumerated() {
        let cells = row.split(separator: ",")
        guard let size = cells.last.flatMap({ Int($0) }), let unit = try? file.read(upToCount: size), unit.count == size
        else {
            print("FAIL: frames.csv row \(index + 2) has no unit in \(units)")
            exit(1)
        }
        let before = decoder.failures
        if decoder.decode(unit) != nil { decoded += 1 }
        if decoder.failures > before { bad.append("unit \(index) (frame \(cells[0]), \(size) bytes)") }
    }
    for line in bad { print("did not decode: " + line) }
    print((bad.isEmpty ? "PASS: " : "FAIL: ") + "\(bad.count) of \(rows.count) units did not decode; \(decoded) pictures")
    exit(bad.isEmpty ? 0 : 1)
}

switch args.first {
case "make-jpeg" where args.count == 4:
    makeJPEG(path: args[1], width: Int(args[2])!, height: Int(args[3])!)
case "make-h264" where args.count == 3:
    makeH264(path: args[1], seconds: Double(args[2])!)
case "read" where args.count >= 3:
    read(
        seconds: Double(args[1])!, first: Double(args[2])!, port: args.dropFirst(3).first.flatMap { UInt16($0) } ?? 8484,
        h264: args.last == "h264")
case "replay" where args.count == 3:
    replay(units: args[1], frames: args[2])
default:
    print(
        "usage: reader-check make-jpeg PATH WIDTH HEIGHT | make-h264 PATH SECONDS | read SECONDS FIRST [PORT] [h264]"
            + " | replay UNITS.h264 FRAMES.csv")
    exit(2)
}
