// ptp_helper.swift: the macOS link of `epm2mod camera live` to an E-PM2 in USB mode MTP, through ImageCaptureCore,
// with no root. A release carries it built for arm64 and x86_64 (release/mac/build-helper.sh); in a checkout epm2mod
// compiles it with swiftc (macptp.helper_binary). epm2mod talks to it in frames:
//
//   request:  u32 length of the rest, u16 operation, u16 parameter count, u32 parameters..., then the bytes sent to
//             the camera (the data phase out; none for most operations)
//   response: u32 length of the rest, u16 response code (0: the helper failed, the rest is its message in UTF-8),
//             u16 parameter count, u32 parameters..., then the bytes the camera sent (the data phase in)
//
// After it opened the camera's session the helper sends one response first: code 0x2001 and the camera's USB product
// id and name as JSON, with "events": true. The session closes (CloseSession) when the input ends.
//
// A request with operation 0 is answered by the helper and never sent to the camera: code 0x2001 with JSON
// {"events": HEX, "items": [HANDLE...]}, the PTP event containers the camera sent (ICCameraDeviceDelegate
// didReceivePTPEvent) and the PTP handles of the items ImageCaptureCore added (didAdd items) since the last ask or
// the session's start.
//
//   ptp_helper stdio          one session over stdin and stdout
//   ptp_helper serve SOCKET   a session for each client of the Unix socket SOCKET, one at a time: the per-user
//                             launch agent runs this in the login session, where ImageCaptureCore sees cameras
//
// The ImageCaptureCore pattern (requestSendPTPCommand, an autorelease pool per command) follows Mark One by Charlie
// Gleason (MIT, https://github.com/superhighfives/mark-one, mac/MarkOne/App/Camera.swift); no Mark One code is copied.

import Foundation
import ImageCaptureCore

let olympus = 0x07B4

extension Data {
    mutating func le<T: FixedWidthInteger>(_ v: T) { Swift.withUnsafeBytes(of: v.littleEndian) { append(contentsOf: $0) } }
    func le<T: FixedWidthInteger>(_: T.Type, _ at: Int) -> T {
        var v: T = 0
        _ = Swift.withUnsafeMutableBytes(of: &v) {
            copyBytes(to: $0, from: (startIndex + at)..<(startIndex + at + MemoryLayout<T>.size))
        }
        return T(littleEndian: v)
    }
}

/// Reads and writes whole frames on two file descriptors.
final class Pipe {
    let input: FileHandle, output: FileHandle
    init(_ input: FileHandle, _ output: FileHandle) { self.input = input; self.output = output }

    func readExactly(_ n: Int) -> Data? {
        var out = Data()
        while out.count < n {
            guard let part = try? input.read(upToCount: n - out.count), !part.isEmpty else { return nil }
            out.append(part)
        }
        return out
    }

    func read() -> (UInt16, [UInt32], Data)? {
        guard let head = readExactly(4) else { return nil }
        let length = Int(head.le(UInt32.self, 0))
        guard length >= 4, let body = readExactly(length) else { return nil }
        let code = body.le(UInt16.self, 0)
        let n = Int(body.le(UInt16.self, 2))
        guard length >= 4 + 4 * n else { return nil }
        let params = (0..<n).map { body.le(UInt32.self, 4 + 4 * $0) }
        return (code, params, body.subdata(in: (body.startIndex + 4 + 4 * n)..<body.endIndex))
    }

    func write(_ code: UInt16, _ params: [UInt32], _ data: Data) {
        var out = Data()
        out.le(UInt32(4 + 4 * params.count + data.count))
        out.le(code)
        out.le(UInt16(params.count))
        for p in params { out.le(p) }
        out.append(data)
        try? output.write(contentsOf: out)
    }

    func fail(_ message: String) { write(0, [], Data(message.utf8)) }
}

final class Camera: NSObject, ICDeviceBrowserDelegate, ICCameraDeviceDelegate {
    let browser = ICDeviceBrowser()
    private let state = NSCondition()
    private var device: ICCameraDevice?
    private var session: ICCameraDevice?

    private final class Attempt {
        var finished = false
        var error: Error?
    }

    private func currentSession() -> ICCameraDevice? {
        state.lock(); defer { state.unlock() }
        return session
    }

    var tid: UInt32 = 0
    let heard = NSLock()
    var events = Data(), items: [UInt32] = []
    /// What `heard` keeps when no client asks (a webcam session never does): the newest events up to this many bytes,
    /// whole containers only, and the newest items.
    let eventsKept = 65536, itemsKept = 4096

    /// The events and items heard since the last call, as JSON, and forget them.
    func takeHeard() -> Data {
        heard.lock(); defer { heard.unlock() }
        let doc: [String: Any] = ["events": events.map { String(format: "%02x", $0) }.joined(), "items": items]
        events = Data(); items = []
        return (try? JSONSerialization.data(withJSONObject: doc)) ?? Data()
    }

    func start() {
        DispatchQueue.main.async {
            self.browser.delegate = self
            self.browser.browsedDeviceTypeMask = ICDeviceTypeMask(
                rawValue: ICDeviceTypeMask.camera.rawValue | ICDeviceLocationTypeMask.local.rawValue)!
            self.browser.start()
        }
    }

    /// Open a session on the Olympus camera; nil, or why it failed.
    func open(wait: Double) -> String? {
        state.lock(); defer { state.unlock() }
        let deadline = Date(timeIntervalSinceNow: wait)
        while device == nil && state.wait(until: deadline) {}
        guard let d = device else {
            return "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP on its USB screen "
                + "(ImageCaptureCore sees cameras only in the user's login session)"
        }
        guard let attempt = request(d, opening: true) else { return "the camera opened no session within 15 s" }
        guard device === d else { return "the camera left USB" }
        if let error = attempt.error { return "the camera's session: \(error.localizedDescription)" }
        session = d
        return nil
    }

    /// Called with state locked. A late completion can only finish its own request.
    private func request(_ d: ICCameraDevice, opening: Bool) -> Attempt? {
        let attempt = Attempt()
        DispatchQueue.main.async {
            let complete: @Sendable (Error?) -> Void = { error in
                self.state.lock(); defer { self.state.unlock() }
                attempt.error = error
                attempt.finished = true
                self.state.broadcast()
            }
            if opening { d.requestOpenSession(options: nil, completion: complete) }
            else { d.requestCloseSession(options: nil, completion: complete) }
        }
        let deadline = Date(timeIntervalSinceNow: 15)
        while device === d && !attempt.finished {
            if !state.wait(until: deadline) { return nil }
        }
        return attempt
    }

    func close() {
        state.lock(); defer { state.unlock() }
        guard let d = session else { return }
        session = nil
        _ = request(d, opening: false)
    }

    /// One PTP transaction: (response code, its parameters, the data in), or a message.
    func send(_ code: UInt16, _ params: [UInt32], _ out: Data) -> Result<(UInt16, [UInt32], Data), Error> {
        guard let device = currentSession() else { return .failure(NSError(domain: "ptp_helper", code: 1,
                                                       userInfo: [NSLocalizedDescriptionKey: "the camera left USB"])) }
        tid &+= 1
        var cmd = Data()
        cmd.le(UInt32(12 + 4 * params.count)); cmd.le(UInt16(1)); cmd.le(code); cmd.le(tid)
        for p in params { cmd.le(p) }
        let done = DispatchSemaphore(value: 0)
        var data = Data(), resp = Data(), err: Error?
        let ok = autoreleasepool { () -> Bool in
            device.requestSendPTPCommand(cmd, outData: out.isEmpty ? nil : out) { d, r, e in
                data = d; resp = r; err = e; done.signal()
            }
            return done.wait(timeout: .now() + 15) == .success
        }
        if !ok { return .failure(NSError(domain: "ptp_helper", code: 2,
                                         userInfo: [NSLocalizedDescriptionKey: "the camera did not answer within 15 s"])) }
        if let err { return .failure(err) }
        guard resp.count >= 8 else {
            let hex = resp.map { String(format: "%02x", $0) }.joined()
            return .failure(NSError(domain: "ptp_helper", code: 3, userInfo: [NSLocalizedDescriptionKey:
                String(format: "a short PTP response to 0x%04X: %d bytes (%@), %d bytes of data", code, resp.count, hex,
                       data.count)]))
        }
        let rparams = resp.count >= 12 ? (0..<((resp.count - 12) / 4)).map { resp.le(UInt32.self, 12 + 4 * $0) } : []
        return .success((resp.le(UInt16.self, 6), rparams, data))
    }

    /// One session over a pipe: open, the hello frame, then every request until the input ends.
    func serve(_ pipe: Pipe, wait: Double) {
        if let why = open(wait: wait) { pipe.fail(why); return }
        let device = currentSession()
        let info: [String: Any] = ["product": device?.usbProductID ?? 0, "name": device?.name ?? "", "events": true]
        _ = takeHeard()  // what an earlier client's session heard
        pipe.write(0x2001, [], (try? JSONSerialization.data(withJSONObject: info)) ?? Data())
        answer(pipe, heard: takeHeard, send: send)
        close()
    }

    func deviceBrowser(_ browser: ICDeviceBrowser, didAdd device: ICDevice, moreComing: Bool) {
        state.lock(); defer { state.unlock() }
        guard self.device == nil, let cam = device as? ICCameraDevice, cam.usbVendorID == olympus else { return }
        cam.delegate = self
        self.device = cam
        state.broadcast()
    }
    func deviceBrowser(_ browser: ICDeviceBrowser, didRemove device: ICDevice, moreGoing: Bool) {
        didRemove(device)
    }
    func device(_ device: ICDevice, didOpenSessionWithError error: Error?) {}
    func device(_ device: ICDevice, didCloseSessionWithError error: Error?) {}
    func didRemove(_ device: ICDevice) {
        state.lock(); defer { state.unlock() }
        if device === self.device {
            self.device = nil
            session = nil
            state.broadcast()
        }
    }
    func deviceDidBecomeReady(withCompleteContentCatalog device: ICCameraDevice) {}
    func cameraDevice(_ camera: ICCameraDevice, didAdd items: [ICCameraItem]) {
        heard.lock()
        self.items += items.map { $0.ptpObjectHandle }
        if self.items.count > itemsKept { self.items.removeFirst(self.items.count - itemsKept) }
        heard.unlock()
    }
    func cameraDevice(_ camera: ICCameraDevice, didRemove items: [ICCameraItem]) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceiveThumbnail thumbnail: CGImage?, for item: ICCameraItem,
                      error: Error?) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceiveMetadata metadata: [AnyHashable: Any]?, for item: ICCameraItem,
                      error: Error?) {}
    func cameraDevice(_ camera: ICCameraDevice, didRenameItems items: [ICCameraItem]) {}
    func cameraDeviceDidChangeCapability(_ camera: ICCameraDevice) {}
    func cameraDevice(_ camera: ICCameraDevice, didReceivePTPEvent eventData: Data) {
        heard.lock()
        if events.count + eventData.count > eventsKept { events = Data() }  // the old ones go whole, never half
        events.append(eventData)
        heard.unlock()
    }
    func cameraDeviceDidRemoveAccessRestriction(_ device: ICDevice) {}
    func cameraDeviceDidEnableAccessRestriction(_ device: ICDevice) {}
}

/// Answer every request on `pipe` until its input ends: operation 0 with `heard`, the others with `send`.
///
/// Each request runs in its own autorelease pool. The thread that serves has only the pool `Thread` makes around its
/// whole block, so without one here Foundation's objects of every request stayed until the helper ended: about 16 KB
/// a request (helper-check, release/mac/camera-extension/checks/helper), and the 2026-12-18 soak's helper grew from
/// 16 MB to 1,534 MB in 30 min.
func answer(_ pipe: Pipe, heard: () -> Data,
            send: (UInt16, [UInt32], Data) -> Result<(UInt16, [UInt32], Data), Error>) {
    while autoreleasepool(invoking: { () -> Bool in
        guard let (code, params, out) = pipe.read() else { return false }
        if code == 0 { pipe.write(0x2001, [], heard()); return true }
        switch send(code, params, out) {
        case .success(let (rc, rp, data)): pipe.write(rc, rp, data)
        case .failure(let e): pipe.fail(e.localizedDescription)
        }
        return true
    }) {}
}

/// Accept clients on a Unix socket, one at a time, each with its own session.
func listen(_ path: String, _ camera: Camera) {
    unlink(path)
    let fd = socket(AF_UNIX, SOCK_STREAM, 0)
    var addr = sockaddr_un()
    addr.sun_family = sa_family_t(AF_UNIX)
    withUnsafeMutableBytes(of: &addr.sun_path) { raw in
        path.utf8CString.withUnsafeBytes { raw.copyBytes(from: $0.prefix(raw.count - 1)) }
    }
    let bound = withUnsafePointer(to: &addr) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
    }
    guard bound == 0, Darwin.listen(fd, 1) == 0 else { FileHandle.standardError.write(Data("cannot listen on \(path)\n".utf8)); exit(1) }
    chmod(path, 0o600)  // the user's own clients only
    while true {
        let client = accept(fd, nil, nil)
        if client < 0 { continue }
        let handle = FileHandle(fileDescriptor: client, closeOnDealloc: true)
        camera.serve(Pipe(handle, handle), wait: 5)
    }
}

// The program. helper-check compiles this file without what follows (release/mac/camera-extension/build.sh).
let args = CommandLine.arguments
let camera = Camera()
camera.start()
Thread {
    if args.count == 2, args[1] == "stdio" {
        camera.serve(Pipe(FileHandle.standardInput, FileHandle.standardOutput), wait: 20)
        exit(0)
    } else if args.count == 3, args[1] == "serve" {
        listen(args[2], camera)
    } else {
        FileHandle.standardError.write(Data("usage: ptp_helper stdio | serve SOCKET\n".utf8))
        exit(2)
    }
}.start()
RunLoop.main.run()  // ImageCaptureCore delivers its callbacks on the main run loop
