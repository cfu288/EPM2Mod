// Reads the motion JPEG stream of `epm2mod camera webcam` (http://127.0.0.1:8484/stream.mjpg) and hands on each frame
// as a BGRA pixel buffer of the pool's size. The camera extension and the reader check (checks/reader) share it.
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import Network

/// A pool of IOSurface-backed BGRA pixel buffers of one size.
func makePixelBufferPool(width: Int32, height: Int32) -> CVPixelBufferPool {
    let attributes: NSDictionary = [
        kCVPixelBufferWidthKey: width,
        kCVPixelBufferHeightKey: height,
        kCVPixelBufferPixelFormatTypeKey: kCVPixelFormatType_32BGRA,
        kCVPixelBufferIOSurfacePropertiesKey: [:] as NSDictionary,
    ]
    var pool: CVPixelBufferPool?
    CVPixelBufferPoolCreate(kCFAllocatorDefault, nil, attributes, &pool)
    return pool!
}

/// Splits a `multipart/x-mixed-replace` byte stream into its JPEG parts. Every part carries Content-Length, as
/// camwebcam.send_mjpeg writes it; the HTTP response head has none and is skipped.
struct MultipartParser {
    private var buffer = Data()
    static let limit = 16 << 20  // no part of a 1920 x 1080 JPEG stream comes near this

    /// Adds received bytes and returns the parts now complete. Throws when the stream is not a part stream.
    mutating func feed(_ data: Data) throws -> [Data] {
        buffer.append(data)
        var parts: [Data] = []
        while let end = buffer.range(of: Data("\r\n\r\n".utf8)) {
            let head = String(decoding: buffer[buffer.startIndex..<end.lowerBound], as: UTF8.self).lowercased()
            guard let line = head.components(separatedBy: "\r\n").first(where: { $0.hasPrefix("content-length:") })
            else {
                guard head.hasPrefix("http/") else { throw ParseError.noLength(head) }
                guard head.split(separator: " ").dropFirst().first == "200" else { throw ParseError.status(head) }
                buffer.removeSubrange(buffer.startIndex..<end.upperBound)
                continue
            }
            guard let length = Int(line.dropFirst("content-length:".count).trimmingCharacters(in: .whitespaces)),
                length > 0, length < Self.limit
            else { throw ParseError.noLength(head) }
            guard buffer.distance(from: end.upperBound, to: buffer.endIndex) >= length else { break }
            let stop = buffer.index(end.upperBound, offsetBy: length)
            parts.append(Data(buffer[end.upperBound..<stop]))
            buffer.removeSubrange(buffer.startIndex..<stop)
        }
        if buffer.count > Self.limit { throw ParseError.tooLong }
        return parts
    }

    enum ParseError: Error {
        case noLength(String), status(String), tooLong
    }
}

/// Connects to the stream, reconnects 1 s after it ends or is not there, and calls `onFrame` with each decoded frame
/// and the host time its last byte arrived. All calls run on `queue`. H264Reader reads the H.264 stream the same way.
class MJPEGReader {
    let host: NWEndpoint.Host
    let port: NWEndpoint.Port
    let path: String
    let pool: CVPixelBufferPool
    let queue = DispatchQueue(label: "io.github.cfu288.epm2mod.camera.mjpeg", qos: .userInteractive)
    let onFrame: (CVPixelBuffer, CMTime) -> Void
    let log: (String) -> Void
    private var connection: NWConnection?
    private var parser = MultipartParser()
    private var running = false

    required init(
        host: NWEndpoint.Host = "127.0.0.1", port: NWEndpoint.Port = 8484, path: String = "/stream.mjpg",
        pool: CVPixelBufferPool, onFrame: @escaping (CVPixelBuffer, CMTime) -> Void,
        log: @escaping (String) -> Void
    ) {
        self.host = host
        self.port = port
        self.path = path
        self.pool = pool
        self.onFrame = onFrame
        self.log = log
    }

    func start() {
        queue.async {
            guard !self.running else { return }
            self.running = true
            self.connect()
        }
    }

    func stop() {
        queue.async {
            self.running = false
            self.connection?.cancel()
            self.connection = nil
        }
    }

    private func connect() {
        guard running, connection == nil else { return }
        reset()
        let c = NWConnection(host: host, port: port, using: .tcp)
        connection = c
        c.stateUpdateHandler = { [weak self] state in
            guard let self, self.connection === c else { return }
            switch state {
            case .ready:
                self.log("connected to \(self.host):\(self.port)\(self.path)")
                let request = "GET \(self.path) HTTP/1.0\r\nHost: 127.0.0.1\r\nUser-Agent: EPM2Mod camera extension\r\n\r\n"
                c.send(content: Data(request.utf8), completion: .contentProcessed { _ in })
                self.receive(c)
            case .waiting(let error), .failed(let error):
                self.retry(c, "no stream (\(error))")
            default:
                break
            }
        }
        c.start(queue: queue)
    }

    private func retry(_ c: NWConnection, _ why: String) {
        guard connection === c else { return }
        log(why + "; trying again in 1 s")
        c.cancel()
        connection = nil
        queue.asyncAfter(deadline: .now() + 1) { [weak self] in self?.connect() }
    }

    private func receive(_ c: NWConnection) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { [weak self] data, _, done, error in
            guard let self, self.connection === c else { return }
            do {
                try self.consume(data ?? Data(), arrived: CMClockGetTime(CMClockGetHostTimeClock()))
            } catch {
                self.retry(c, "cannot read the stream (\(error))")
                return
            }
            if done || error != nil {
                self.retry(c, "the stream ended")
                return
            }
            self.receive(c)
        }
    }

    /// A new connection: forget any part of a frame.
    func reset() {
        parser = MultipartParser()
    }

    /// Received bytes: hand on each frame now complete. Throws when the bytes are not this kind of stream.
    func consume(_ data: Data, arrived: CMTime) throws {
        for jpeg in try parser.feed(data) {
            decode(jpeg, arrived: arrived)
        }
    }

    private func decode(_ jpeg: Data, arrived: CMTime) {
        guard let source = CGImageSourceCreateWithData(jpeg as CFData, nil),
            let image = CGImageSourceCreateImageAtIndex(
                source, 0, [kCGImageSourceShouldCacheImmediately: true] as CFDictionary)
        else {
            log("a part is not a JPEG (\(jpeg.count) bytes)")
            return
        }
        var made: CVPixelBuffer?
        guard CVPixelBufferPoolCreatePixelBuffer(kCFAllocatorDefault, pool, &made) == kCVReturnSuccess,
            let buffer = made
        else {
            log("no free pixel buffer")
            return
        }
        CVPixelBufferLockBaseAddress(buffer, [])
        let width = CVPixelBufferGetWidth(buffer)
        let height = CVPixelBufferGetHeight(buffer)
        let context = CGContext(
            data: CVPixelBufferGetBaseAddress(buffer), width: width, height: height, bitsPerComponent: 8,
            bytesPerRow: CVPixelBufferGetBytesPerRow(buffer), space: CGColorSpaceCreateDeviceRGB(),
            bitmapInfo: CGImageAlphaInfo.premultipliedFirst.rawValue | CGBitmapInfo.byteOrder32Little.rawValue)
        // shortcut: a stream of another aspect ratio is stretched; all `--width` choices are 16:9 today.
        context?.draw(image, in: CGRect(x: 0, y: 0, width: width, height: height))
        CVPixelBufferUnlockBaseAddress(buffer, [])
        if context == nil {
            log("cannot draw into the pixel buffer")
            return
        }
        onFrame(buffer, arrived)
    }
}
