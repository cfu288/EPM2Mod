// MTP probe: sends usb-tools-2's vendor operations to an E-PM2 in MTP mode
// through ImageCaptureCore, with no root, and times peek (0x9484).
// Research code (see ../MTP-MACOS.md). The ImageCaptureCore pattern follows
// Mark One's mac/MarkOne/App/Camera.swift (superhighfives/mark-one, MIT).
//
// Build: swiftc -O probe.swift -o mtp-probe      Run: ./mtp-probe

import Foundation
import ImageCaptureCore

let olympus = 0x07B4
let peekOp: UInt16 = 0x9484
let ours: [(UInt16, String)] = [(0x9484, "peek"), (0x9487, "live"), (0x9488, "gather"), (0x902B, "shell")]
let small = UInt32(0xBE42_1020)  // uncached view of 0x7E421020 (NOTES.md §4)
let page = UInt32(0xBD73_E000)   // a video page, read whole in the boot lab (NOTES.md §4)

func say(_ s: String) { print(s); fflush(stdout) }

func fail(_ s: String) -> Never {
    say("FAIL: \(s)")
    exit(1)
}

extension Data {
    mutating func le<T: FixedWidthInteger>(_ v: T) { Swift.withUnsafeBytes(of: v.littleEndian) { append(contentsOf: $0) } }
    func le<T: FixedWidthInteger>(_: T.Type, _ at: Int) -> T {
        var v: T = 0
        _ = Swift.withUnsafeMutableBytes(of: &v) { copyBytes(to: $0, from: (startIndex + at)..<(startIndex + at + MemoryLayout<T>.size)) }
        return T(littleEndian: v)
    }
}

final class Probe: NSObject, ICDeviceBrowserDelegate, ICCameraDeviceDelegate {
    let browser = ICDeviceBrowser()
    var device: ICCameraDevice?
    let found = DispatchSemaphore(value: 0), opened = DispatchSemaphore(value: 0), ready = DispatchSemaphore(value: 0)
    var openError: Error?
    var tid: UInt32 = 0

    /// One PTP transaction: (response code, data from the camera, seconds).
    func send(_ code: UInt16, _ params: [UInt32]) -> (UInt16, Data, Double) {
        guard let device else { fail("the camera left") }
        tid &+= 1
        var cmd = Data()
        cmd.le(UInt32(12 + 4 * params.count)); cmd.le(UInt16(1)); cmd.le(code); cmd.le(tid)
        for p in params { cmd.le(p) }
        let done = DispatchSemaphore(value: 0)
        var data = Data(), resp = Data(), err: Error?
        let t0 = DispatchTime.now().uptimeNanoseconds
        // A pool per command: ImageCaptureCore leaves autoreleased objects holding Mach ports (Mark One).
        let ok = autoreleasepool { () -> Bool in
            device.requestSendPTPCommand(cmd, outData: nil) { d, r, e in data = d; resp = r; err = e; done.signal() }
            return done.wait(timeout: .now() + 15) == .success
        }
        let secs = Double(DispatchTime.now().uptimeNanoseconds - t0) / 1e9
        if !ok { fail(String(format: "no answer to 0x%04X in 15 s", code)) }
        if let err { fail(String(format: "0x%04X: %@", code, err.localizedDescription)) }
        if resp.count < 8 { fail(String(format: "0x%04X: response of %d bytes", code, resp.count)) }
        return (resp.le(UInt16.self, 6), data, secs)
    }

    func run() {
        DispatchQueue.main.async {
            self.browser.delegate = self
            self.browser.browsedDeviceTypeMask = ICDeviceTypeMask(rawValue:
                ICDeviceTypeMask.camera.rawValue | ICDeviceLocationTypeMask.local.rawValue)!
            self.browser.start()
        }
        say("1. looking for an Olympus camera (vendor 0x07B4) for 20 s")
        if found.wait(timeout: .now() + 20) == .timedOut {
            fail("no Olympus camera seen by ImageCaptureCore: is the camera on, cabled, and set to MTP?")
        }
        let d = device!
        say(String(format: "   found \"%@\", product 0x%04X", d.name ?? "?", d.usbProductID))
        DispatchQueue.main.async { d.requestOpenSession() }
        if opened.wait(timeout: .now() + 15) == .timedOut { fail("no session after 15 s") }
        if let openError { fail("open session: \(openError.localizedDescription)") }
        say("2. session open")
        // ImageCaptureCore reads the card's catalog after the session opens; wait for it so it does not share the timings.
        say(ready.wait(timeout: .now() + 30) == .success ? "   catalog read" : "   catalog not reported within 30 s (timings may include its traffic)")

        let (ic, info, _) = send(0x1001, [])
        say(String(format: "3. GetDeviceInfo: 0x%04X, %d bytes", ic, info.count))
        var listed: [UInt16] = []
        var off = 8
        if info.count > off {
            let n = Int(info[info.startIndex + off])
            let desc = String(decoding: (0..<max(0, n - 1)).map { info.le(UInt16.self, off + 1 + 2 * $0) }, as: UTF16.self)
            say("   vendor extension: \"\(desc)\"")
            off += 1 + 2 * n + 2
            if info.count >= off + 4 {
                let count = Int(info.le(UInt32.self, off))
                if info.count >= off + 4 + 2 * count { listed = (0..<count).map { info.le(UInt16.self, off + 4 + 2 * $0) } }
            }
        }
        say("   \(listed.count) operations listed: " + listed.map { String(format: "%04X", $0) }.joined(separator: " "))
        for (op, name) in ours { say(String(format: "   0x%04X %@: %@", op, name, listed.contains(op) ? "listed" : "not listed")) }

        let (c4, d4, t4) = send(peekOp, [small, 4])
        say(String(format: "4. peek 0x%08X, 4 B: 0x%04X, %d bytes in %.1f ms: %@", small, c4, d4.count, t4 * 1000,
                    d4.map { String(format: "%02x", $0) }.joined()))
        if c4 != 0x2001 || d4.count != 4 {
            fail(c4 == 0x2005 || c4 == 0x200A ? "the camera or ImageCaptureCore does not take 0x9484 in MTP" : "peek did not return 4 bytes")
        }

        let (cm, dm, tm) = send(peekOp, [page, 1 << 20])
        say(String(format: "5. peek 0x%08X, 1 MiB: 0x%04X, %d bytes in %.1f ms (%.1f MB/s)", page, cm, dm.count, tm * 1000,
                    Double(dm.count) / tm / 1e6))

        let size = 128 << 10
        var times: [Double] = []
        var bad = 0
        let start = DispatchTime.now().uptimeNanoseconds
        for _ in 0..<100 {
            let (c, dd, t) = send(peekOp, [page, UInt32(size)])
            if c != 0x2001 || dd.count != size { bad += 1 }
            times.append(t)
        }
        let total = Double(DispatchTime.now().uptimeNanoseconds - start) / 1e9
        times.sort()
        say(String(format: "6. 100 peeks of 128 KiB: %.2f s, %.1f MB/s, %.1f per second; per peek min %.1f, median %.1f, max %.1f ms; %d bad",
                    total, Double(100 * size) / total / 1e6, 100 / total, times[0] * 1000, times[50] * 1000, times[99] * 1000, bad))
        let frame = total / 100 + t4  // one 128 KiB read and one small read per frame
        say(String(format: "   one frame (128 KiB + 4 B) takes %.1f ms: %.1f frames/s, %@ 30", frame * 1000, 1 / frame,
                   1 / frame >= 30 ? "meets" : "below"))

        let done = DispatchSemaphore(value: 0)
        DispatchQueue.main.async { d.requestCloseSession(); done.signal() }
        done.wait()
        say("7. done")
        exit(bad == 0 ? 0 : 1)
    }

    func deviceBrowser(_ browser: ICDeviceBrowser, didAdd device: ICDevice, moreComing: Bool) {
        guard self.device == nil, let cam = device as? ICCameraDevice, cam.usbVendorID == olympus else { return }
        cam.delegate = self
        self.device = cam
        found.signal()
    }
    func deviceBrowser(_ browser: ICDeviceBrowser, didRemove device: ICDevice, moreGoing: Bool) {
        if device === self.device { fail("the camera left USB") }
    }
    func device(_ device: ICDevice, didOpenSessionWithError error: Error?) { openError = error; opened.signal() }
    func device(_ device: ICDevice, didCloseSessionWithError error: Error?) {}
    func didRemove(_ device: ICDevice) {}
    func deviceDidBecomeReady(withCompleteContentCatalog device: ICCameraDevice) { ready.signal() }
    func cameraDevice(_ camera: ICCameraDevice, didAdd items: [ICCameraItem]) {}
    func cameraDevice(_ camera: ICCameraDevice, didRemove items: [ICCameraItem]) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceiveThumbnail thumbnail: CGImage?, for item: ICCameraItem, error: Error?) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceiveMetadata metadata: [AnyHashable: Any]?, for item: ICCameraItem, error: Error?) {}
    func cameraDevice(_ camera: ICCameraDevice, didRenameItems items: [ICCameraItem]) {}
    func cameraDeviceDidChangeCapability(_ camera: ICCameraDevice) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceivePTPEvent eventData: Data) {}
    func cameraDeviceDidRemoveAccessRestriction(_ device: ICDevice) {}
    func cameraDeviceDidEnableAccessRestriction(_ device: ICDevice) {}
}

let probe = Probe()
Thread { probe.run() }.start()
RunLoop.main.run()  // ImageCaptureCore delivers its callbacks on the main run loop
