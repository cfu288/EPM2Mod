// The camera's screen while the camera is plugged in over USB in MTP and no EPM2Mod server holds it. With the usb-lcd
// firmware the stock Backlit LCD timer dims the screen after the Backlit LCD time: its level word 0x605A5C74 reads 0
// (lit) or 1 (dimmed). The dim only lowers the brightness, so on the USB screen (GUI 0x6003-0x6005) this app
// switches the backlight off at the dim (`sdk api A11 0`).
//
// It never switches it on again for a key there. A shell line over MTP needs our session (live 3), and the session's
// start makes usb-lcd stop the timer (action 4: mode 0, level 0; the camera's Debug Log, 2026-12-19). The stock wake
// works only while the timer runs, so a key after the off neither lights the screen nor changes the level, and a
// key at the USB screen shows nothing anyway: lit, the USB screen is black (owner, 2026-12-19). A key there arms
// the timer again, and it dims and goes dark once more after the Backlit LCD time.
// In live view (a session leaves the camera in 0x5100, with its icons) this app leaves the screen to the camera: the
// stock timer dims it and a key wakes it.
// It reaches the camera through the camera agent's socket (cli/src/epm2mod/ptp_helper.swift, `ptp_helper serve`),
// one short connection per poll, so another client of the agent waits at most one poll.
//
// State × event (ScreenWatch; checks/menubar tests each cell):
//   event                           not watching            watching, lit           watching, dark (this app's off)
//   USB screen, reading 0           watch, nothing sent     nothing                 nothing
//   USB screen, reading 1           watch, off              off                     nothing (the level stayed 1)
//   USB screen, reading 0 → 1       -                       off                     off again (the timer ran again)
//   USB screen, a key (level stays  -                       nothing                 nothing: the screen stays dark
//     0 or goes 1 → 0)
//   another screen (live view)      watch, nothing sent     nothing                 on
//   plug in                         first reading as above  -                       -
//   unplug                          -                       stop                    stop, nothing sent (a replug
//                                                                                   switches the camera on anew)
//   a server starts (a session)     -                       stop                    on, then stop
//   the server ends                 first reading as above  -                       -
//   the app quits                   -                       stop                    on, then stop
//   a command fails                 -                       -                       forget: the next reading starts
//                                                                                   over
// After each command the level is read again and taken as the new start: the command's own session resets it.
import Foundation

/// What to send to the camera: the backlight off or on.
enum ScreenCommand: Equatable {
    case dark, light
}

/// The screen watch's state and its rule, the table above.
struct ScreenWatch: Equatable {
    /// The level after the last reading or command (0 lit, 1 dimmed); nil while not watching.
    private(set) var level: Int?
    /// This app switched the backlight off and has not switched it on since.
    private(set) var dark = false

    /// A poll read the level `now` while the camera shows the USB screen (`usbScreen`) or another screen; the
    /// command to send, if any. The first reading of a watch counts as coming from lit.
    mutating func read(_ now: Int, usbScreen: Bool) -> ScreenCommand? {
        let was = level ?? 0
        level = now
        if !usbScreen {
            defer { dark = false }
            return dark ? .light : nil
        }
        if now == 1 && was == 0 {
            dark = true
            return .dark
        }
        return nil
    }

    /// The level read right after a command: the new start, never a key press.
    mutating func settled(_ now: Int) { level = now }

    /// Stop watching. `handOver`: a server starts or the app quits while the camera is there: `.light` when this app
    /// left the backlight off. Unplugged, the camera needs nothing.
    mutating func stop(handOver: Bool) -> ScreenCommand? {
        defer { self = ScreenWatch() }
        return handOver && dark ? .light : nil
    }
}

/// One connection to the camera agent's socket: its hello, then PTP transactions in the helper's frames
/// (ptp_helper.swift: u32 length of the rest, u16 code, u16 parameter count, u32 parameters, data).
final class AgentLink {
    private let fd: Int32

    /// Connect and read the hello; nil when no agent answers or it has no camera. `timeout`: the longest wait for
    /// any read or write (s), so a stuck agent cannot hold the app.
    init?(socket path: String, timeout: Int = 10) {
        fd = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        var limit = timeval(tv_sec: timeout, tv_usec: 0)
        var on: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout<Int32>.size))
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        withUnsafeMutableBytes(of: &address.sun_path) { raw in
            path.utf8CString.withUnsafeBytes { raw.copyBytes(from: $0.prefix(raw.count - 1)) }
        }
        let connected = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard connected == 0, let hello = frame(), hello.code == 0x2001 else {
            close(fd)
            return nil
        }
    }

    deinit { close(fd) }

    /// One transaction: the camera's response code, its parameters and the data in; nil when the link failed.
    func request(_ code: UInt16, _ params: [UInt32], _ out: Data = Data()) -> (code: UInt16, params: [UInt32], data: Data)? {
        var body = Data()
        body.append(contentsOf: withUnsafeBytes(of: UInt32(4 + 4 * params.count + out.count).littleEndian, Array.init))
        body.append(contentsOf: withUnsafeBytes(of: code.littleEndian, Array.init))
        body.append(contentsOf: withUnsafeBytes(of: UInt16(params.count).littleEndian, Array.init))
        for p in params { body.append(contentsOf: withUnsafeBytes(of: p.littleEndian, Array.init)) }
        body.append(out)
        let sent = body.withUnsafeBytes { send(fd, $0.baseAddress, $0.count, 0) }
        guard sent == body.count else { return nil }
        return frame()
    }

    /// The camera RAM word at `address` (0x9484 peek, uncached view); nil when the link or the peek failed.
    func word(_ address: UInt32) -> UInt32? {
        guard let answer = request(0x9484, [address, 4]), answer.code == 0x2001, answer.data.count == 4 else { return nil }
        return answer.data.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }.littleEndian
    }

    /// Run one shell line (0x902B sub-op 15, then the read-back 0x902A sub-op 47); its console text, or nil.
    func shell(_ line: String) -> String? {
        guard let run = request(0x902B, [15, 1], Data(line.utf8)), run.code == 0x2001, run.params.first ?? 0 == 0,
            let back = request(0x902A, [47]), back.code == 0x2001
        else { return nil }
        return String(decoding: back.data.prefix { $0 != 0 }, as: UTF8.self)
    }

    private func frame() -> (code: UInt16, params: [UInt32], data: Data)? {
        guard let head = read(4) else { return nil }
        let length = Int(head.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }.littleEndian)
        guard (4...(1 << 22)).contains(length), let body = read(length) else { return nil }
        let code = body.withUnsafeBytes { $0.loadUnaligned(as: UInt16.self) }.littleEndian
        let count = Int(body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 2, as: UInt16.self) }.littleEndian)
        guard length >= 4 + 4 * count else { return nil }
        let params = (0..<count).map { i in
            body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4 + 4 * i, as: UInt32.self) }.littleEndian
        }
        return (code, params, body.subdata(in: (4 + 4 * count)..<length))
    }

    private func read(_ count: Int) -> Data? {
        var out = Data(count: count)
        var have = 0
        while have < count {
            let got = out.withUnsafeMutableBytes { recv(fd, $0.baseAddress! + have, count - have, 0) }
            guard got > 0 else { return nil }
            have += got
        }
        return out
    }
}

/// Watches the camera's screen while `tick` says the camera is free (see the top of this file).
final class Screen {
    /// The level word of the stock Backlit LCD timer (0x605A5C74) in the uncached view that peek reads.
    static let levelWord: UInt32 = 0xA05A_5C74
    /// The GUI state (camprim.GUI_STATE, 16 bits), and its values on the USB screen after the USB mode is chosen.
    static let guiWord: UInt32 = 0xBE4F_D096
    static let usbScreen: ClosedRange<UInt32> = 0x6003...0x6005
    /// live (0x9487): open our session without shooting (a shell line over MTP needs it), and end it.
    static let openOnly: UInt32 = 3, endSession: UInt32 = 0x200

    let socket: String
    let every: TimeInterval
    /// One line per change, for `log show --predicate 'process == "EPM2Mod Webcam"'`.
    let log: (String) -> Void
    private let queue = DispatchQueue(label: "io.github.cfu288.epm2mod.screen")
    /// Touched only on `queue`.
    private var watch = ScreenWatch()
    /// Main thread only: a poll is on its way, polls have started, and when the last one started.
    private var busy = false
    private var watching = false
    private var last = Date.distantPast

    init(socket: String, every: TimeInterval = 2, log: @escaping (String) -> Void = { NSLog("EPM2Mod screen: %@", $0) }) {
        self.socket = socket
        self.every = every
        self.log = log
    }

    /// Called each second on the main thread. `camera`: macOS lists the E-PM2 in MTP. `free`: no server runs or starts.
    func tick(camera: Bool, free: Bool) {
        guard !busy else { return }
        if !(camera && free) {
            guard watching else { return }
            watching = false
            run { $0.finish(handOver: camera) }
            return
        }
        guard Date().timeIntervalSince(last) >= every else { return }
        watching = true
        last = Date()
        run { $0.poll() }
    }

    /// The app quits: switch the backlight on if this app left it off. Waits for the camera (the agent's timeout).
    func quit() {
        queue.sync { finish(handOver: true) }
    }

    /// Wait until the poll or stop on its way is done (checks).
    func drain() {
        queue.sync {}
        RunLoop.main.run(until: Date().addingTimeInterval(0.01))
    }

    private func run(_ work: @escaping (Screen) -> Void) {
        busy = true
        queue.async { [self] in
            work(self)
            DispatchQueue.main.async { self.busy = false }
        }
    }

    private func poll() {
        guard let link = AgentLink(socket: socket), let now = link.word(Self.levelWord),
            let gui = link.word(Self.guiWord)
        else { return }
        guard let command = watch.read(Int(now), usbScreen: Self.usbScreen.contains(gui & 0xFFFF)) else { return }
        if send(command, on: link), let after = link.word(Self.levelWord) {
            watch.settled(Int(after))
            log("level \(now): backlight \(command == .dark ? "off" : "on"), level \(after) after")
        } else {
            watch = ScreenWatch()
            log("level \(now): backlight \(command == .dark ? "off" : "on") not sent")
        }
    }

    private func finish(handOver: Bool) {
        guard let command = watch.stop(handOver: handOver) else { return }
        let sent = AgentLink(socket: socket).map { send(command, on: $0) } ?? false
        log("hand-over: backlight on \(sent ? "sent" : "not sent")")
    }

    /// live 3, the backlight line, live 0x200; true when the camera answered API_SUCCESS.
    private func send(_ command: ScreenCommand, on link: AgentLink) -> Bool {
        guard link.request(0x9487, [Self.openOnly])?.code == 0x2001 else { return false }
        // in live view the camera's own brightness write follows our session's start within 0.1 s (T_GUI runs
        // about 10 times a second, usb-lcd action 4): the line goes after it, so it is the last word
        usleep(200_000)
        let answer = link.shell("sdk api A11 \(command == .dark ? 0 : 1)") ?? ""
        _ = link.request(0x9487, [Self.endSession])
        return answer.contains("API_SUCCESS")
    }
}
