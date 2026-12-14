// The reader check: runs the camera extension's stream reader (extension/MJPEG.swift) outside the extension, against
// a local stream, so its parsing, decoding, rate and reconnection are checked with no camera and no installation.
//   reader-check make-jpeg PATH WIDTH HEIGHT     write a test JPEG (a gradient with noise)
//   reader-check read SECONDS FIRST [PORT]       read http://127.0.0.1:PORT/stream.mjpg (default 8484) for SECONDS;
//                                                pass: the first frame within FIRST s, then at least 29 fps, every
//                                                buffer 1920 x 1080, no gap over 0.5 s, median decode 33 ms at most
import CoreGraphics
import CoreMedia
import CoreVideo
import Foundation
import ImageIO
import Network
import UniformTypeIdentifiers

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

func read(seconds: Double, first: Double, port: UInt16) -> Never {
    var arrivals: [Double] = []
    var decodes: [Double] = []
    var sizes = Set<String>()
    let start = now()
    let reader = MJPEGReader(
        port: NWEndpoint.Port(rawValue: port)!, pool: makePixelBufferPool(width: 1920, height: 1080),
        onFrame: { buffer, arrived in
            arrivals.append(arrived.seconds)
            decodes.append(now() - arrived.seconds)
            sizes.insert("\(CVPixelBufferGetWidth(buffer))x\(CVPixelBufferGetHeight(buffer))")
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
    ]
    for (line, ok) in checks { print((ok ? "PASS: " : "FAIL: ") + line) }
    exit(checks.allSatisfy { $0.1 } ? 0 : 1)
}

switch args.first {
case "make-jpeg" where args.count == 4:
    makeJPEG(path: args[1], width: Int(args[2])!, height: Int(args[3])!)
case "read" where args.count >= 3:
    read(seconds: Double(args[1])!, first: Double(args[2])!, port: args.count > 3 ? UInt16(args[3])! : 8484)
default:
    print("usage: reader-check make-jpeg PATH WIDTH HEIGHT | read SECONDS FIRST [PORT]")
    exit(2)
}
