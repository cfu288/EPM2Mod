// The capture check: opens the camera "EPM2Mod E-PM2" as Zoom, Meet, FaceTime and OBS do (AVFoundation), and
// measures what an app receives.
//   capture-check [SECONDS]   default 30
// Pass: the camera is listed; every frame is 1920 x 1080; at least 29 fps; no gap over 0.5 s; the median delay from
// a frame's arrival in the extension to the app is 50 ms at most. Exit 0 on pass, 1 on a failed check.
import AVFoundation
import CoreMedia
import Foundation

let name = "EPM2Mod E-PM2"
let seconds = Double(CommandLine.arguments.dropFirst().first ?? "30") ?? 30

final class Counter: NSObject, AVCaptureVideoDataOutputSampleBufferDelegate {
    var stamps: [Double] = []
    var delays: [Double] = []
    var sizes = Set<String>()

    func captureOutput(_ output: AVCaptureOutput, didOutput sample: CMSampleBuffer, from connection: AVCaptureConnection) {
        let pts = CMSampleBufferGetPresentationTimeStamp(sample).seconds
        stamps.append(pts)
        delays.append(CMClockGetTime(CMClockGetHostTimeClock()).seconds - pts)
        if let format = CMSampleBufferGetFormatDescription(sample) {
            let d = CMVideoFormatDescriptionGetDimensions(format)
            sizes.insert("\(d.width)x\(d.height)")
        }
    }
}

let types: [AVCaptureDevice.DeviceType]
if #available(macOS 14, *) {
    types = [.external, .builtInWideAngleCamera]
} else {
    types = [.externalUnknown, .builtInWideAngleCamera]
}
let devices = AVCaptureDevice.DiscoverySession(deviceTypes: types, mediaType: .video, position: .unspecified).devices
print("cameras: " + devices.map(\.localizedName).joined(separator: ", "))
guard let device = devices.first(where: { $0.localizedName == name }) else {
    print("FAIL: \(name) is not listed")
    exit(1)
}

let access = DispatchSemaphore(value: 0)
AVCaptureDevice.requestAccess(for: .video) { _ in access.signal() }
access.wait()
guard AVCaptureDevice.authorizationStatus(for: .video) == .authorized else {
    print("FAIL: no camera access for this terminal (System Settings > Privacy & Security > Camera)")
    exit(1)
}

let session = AVCaptureSession()
let output = AVCaptureVideoDataOutput()
let counter = Counter()
let queue = DispatchQueue(label: "capture")
output.setSampleBufferDelegate(counter, queue: queue)
do {
    session.addInput(try AVCaptureDeviceInput(device: device))
} catch {
    print("FAIL: cannot open \(name): \(error.localizedDescription)")
    exit(1)
}
session.addOutput(output)
session.startRunning()
Thread.sleep(forTimeInterval: seconds)
session.stopRunning()
queue.sync {}

let stamps = counter.stamps
guard stamps.count > 1 else {
    print("FAIL: \(stamps.count) frames in \(Int(seconds)) s (is `epm2mod camera webcam` running?)")
    exit(1)
}
let fps = Double(stamps.count - 1) / (stamps.last! - stamps[0])
let gap = zip(stamps.dropFirst(), stamps).map { $0 - $1 }.max() ?? 0
let sorted = counter.delays.sorted()
let median = sorted[sorted.count / 2]
let checks: [(String, Bool)] = [
    ("frames \(counter.sizes.sorted().joined(separator: ", ")) (only 1920x1080)", counter.sizes == ["1920x1080"]),
    (String(format: "%d frames at %.2f fps (at least 29)", stamps.count, fps), fps >= 29),
    (String(format: "longest gap %.3f s (at most 0.5)", gap), gap <= 0.5),
    (
        String(format: "delay extension to app: median %.1f ms, 95th %.1f ms (median at most 50)", median * 1000,
            sorted[sorted.count * 95 / 100] * 1000), median <= 0.05
    ),
]
for (line, ok) in checks { print((ok ? "PASS: " : "FAIL: ") + line) }
exit(checks.allSatisfy { $0.1 } ? 0 : 1)
