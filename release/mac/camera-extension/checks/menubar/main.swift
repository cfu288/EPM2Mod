// menubar-check: the menu bar app's webcam (menubar/Webcam.swift) with no camera, against fake-launch.sh and
// fake-server.py (experiments/2026-12-16-menubar/DESIGN.md, checks M1 to M5), and its screen watch
// (menubar/Screen.swift, checks S1 and S2) against a fake camera agent.
//   menubar-check FAKE_LAUNCH [STREAM_PORT]   with STREAM_PORT, also the preview against fake-stream.py on that port;
//   exit 0: every check passed; 1: one failed (each failure is printed)
// It listens on 127.0.0.1:8484 (MENUBAR_CHECK_PORT: another port), so nothing else may use it while it runs.
import Foundation

var failures = 0
func check(_ ok: Bool, _ line: String) {
    print((ok ? "PASS: " : "FAIL: ") + line)
    if !ok { failures += 1 }
}

/// Run the main loop for at most `seconds`, until `done`; return `done()`.
@discardableResult
func spin(_ seconds: Double, until done: () -> Bool = { false }) -> Bool {
    let end = Date().addingTimeInterval(seconds)
    while Date() < end {
        if done() { return true }
        RunLoop.main.run(until: Date().addingTimeInterval(0.05))
    }
    return done()
}

// M1: the status words for each state
let error = "error"
let table: [([String: Any]?, Bool, Bool, String, Bool)] = [
    (nil, false, false, "No camera connected", false),
    (nil, true, false, "Stopped", false),
    (nil, true, true, "Connecting to camera…", true),
    (["status": "starting"], true, false, "Connecting to camera…", true),
    (["status": "streaming"], true, false, "Live", true),
    (["status": "streaming", "paused": true], true, false, "Paused while saving a photo", true),
    (["status": "streaming", "warning": true], true, false, "Live: camera is warm", true),
    (["status": "waiting"], false, false, "No camera connected", true),
    (["status": "stopping"], true, false, "Stopping webcam…", true),
    (["status": "stopped"], true, false, "Stopped", false),
    (["status": error, "problem": "firmware", "error": "this camera runs Olympus's firmware, which has no webcam: x"],
     true, false, "Webcam firmware required", false),
    (["status": error, "problem": "heat", "error": "the camera became too hot, so the webcam stopped: x"],
     true, false, "Camera is too hot", false),
    (["status": error, "error": "battery low (pwr level 3, vbat8 120): the camera does not charge over USB"],
     true, false, "Camera battery is low", false),
    (["status": error, "error": "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP"],
     true, false, "No camera connected", false),
    (["status": error, "error": "another program already uses the webcam's address: quit any other EPM2Mod"],
     true, false, "Webcam address in use", false),
    (["status": error, "error": "the card is full (free 0x0): free some space"], true, false, "The card is full", false),
]
for (state, usb, launching, words, running) in table {
    let menu = menuState(server: state, cameraOnUSB: usb, launching: launching)
    check(
        menu.status == words && menu.running == running,
        "M1: \(state?["status"] ?? "no server") \(state?["error"] ?? "") → \(menu.status) / \(menu.hint) (running \(menu.running))")
    check(menu.status.count <= 40 && menu.hint.count <= 55, "M1: \(menu.status) fits a menu")
}

// the menu's rows and settings (D4, D7 to D9)
func titles(_ items: [Item]) -> [String] { items.map(\.title) }
let stopped = menuItems(MenuState(status: "Stopped", hint: "Select EPM2Mod E-PM2 in a video app to start"), width: 1280, mirror: false, login: true)
check(
    titles(stopped) == [
        "Stopped", "Select EPM2Mod E-PM2 in a video app to start", "-", "Start", "-", "Picture Size", "Mirror",
        "Start at Login", "Copy Stream Address", "-", "Open EPM2Mod…", "Quit",
    ], "menu: the rows in order (\(titles(stopped)))")
check(stopped.first { $0.id == "mirror" }?.checked == false && stopped.first { $0.id == "login" }?.checked == true,
    "menu: Mirror off and Start at Login on show as such")
check(stopped.first { $0.id == "size" }?.children.filter(\.checked).map(\.id) == ["size:1280"]
    && stopped.first { $0.id == "size" }?.children.allSatisfy(\.enabled) == true, "menu: the chosen size is checked, every size enabled while stopped")
let live = menuItems(MenuState(status: "Live", running: true, live: true), width: 1920, mirror: true, login: false)
check(live.contains { $0.id == "stop" } && live.first { $0.id == "mirror" }?.checked == true && live.first { $0.id == "mirror" }?.enabled == true,
    "menu: Live offers Stop, and Mirror stays available during a session")
check(live.first { $0.id == "size" }?.children.contains { $0.enabled } == false, "menu: no size change during a session")
check(streamAddress == "http://127.0.0.1:8484/stream.mjpg", "menu: Copy Stream Address copies the stream's address")
check(live[0].id == "preview" && !stopped.contains { $0.id == "preview" }, "preview: the live picture tops the menu only while live")
let firmware = menuState(server: ["status": "error", "problem": "firmware", "error": "x: y"], cameraOnUSB: true, launching: false)
/// Start is enabled in the menu for this state.
func startEnabled(_ state: MenuState) -> Bool {
    menuItems(state, width: 1920, mirror: false, login: true).first { $0.id == "start" }?.enabled == true
}
check(!startEnabled(firmware), "menu: Start is disabled while the camera needs the webcam firmware")
check(menuState(server: nil, cameraOnUSB: true, launching: true).hint == "Keep the camera on and USB connected",
    "menu: Connecting to camera… has a hint")
var warm = MenuState(status: "Live", running: true, live: true)
warm.temperature = "Camera about 31 °C"
check(Array(titles(menuItems(warm, width: 1920, mirror: false, login: true)).prefix(3)) == ["", "Live", "Camera about 31 °C"],
    "temperature: a gray line under the status during a session")
var thermometer = Thermometer()
let t0 = Date()
check(thermometer.update(31.4, now: t0) == "Camera about 31 °C", "temperature: the first sample shows at once")
check(thermometer.update(35, now: t0.addingTimeInterval(30)) == "Camera about 31 °C", "temperature: no change within a minute")
check(thermometer.update(35, now: t0.addingTimeInterval(61)) == "Camera about 35 °C", "temperature: a minute later, the new value")
check(thermometer.update(nil, now: t0.addingTimeInterval(62)) == "", "temperature: nothing without a session")

// the preview against a stream in the webcam's format (fake-stream.py at 30 fps): at most 5 frames a second, and
// nothing more once the menu closes
if CommandLine.arguments.count > 2 {
    let streamPort = UInt16(CommandLine.arguments[2])!
    var got = 0
    let preview = Preview(port: streamPort) { _ in got += 1 }
    preview.start()
    spin(3.2)
    check(got >= 5 && got <= 17, "preview: \(got) frames in 3.2 s from a 30 fps stream (at most 5 a second)")
    preview.stop()
    let after = got
    spin(1.5)
    check(got == after && !preview.reading, "preview: the reader stops when the menu closes")
}

// the extension's request, and nothing else, rings
let ext = "GET /stream.h264 HTTP/1.0\r\nHost: 127.0.0.1\r\nUser-Agent: EPM2Mod camera extension\r\n\r\n"
check(Doorbell.fromExtension(ext), "M2: the camera extension's request rings")
check(Doorbell.fromExtension(ext.replacingOccurrences(of: "/stream.h264", with: "/stream.mjpg")), "M2: an older extension's request rings")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "/stream.h264", with: "/other")), "M2: another path does not")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "EPM2Mod camera extension", with: "OBS")), "M2: another User-Agent does not")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "Host: 127.0.0.1", with: "Host: rebound.example:8484")), "M2: another Host (a web page) does not")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "GET", with: "OPTIONS")), "M2: a preflight does not")

// the server's address from start.log
let folder = FileManager.default.temporaryDirectory.appendingPathComponent("menubar-check-\(getpid())")
try! FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
let pidFile = folder.appendingPathComponent("server.pid")
try! "\(getpid())\n".write(to: pidFile, atomically: true, encoding: .utf8)
// launchd (pid 1) is alive and is not launch.sh: a pid reused after a server that ended without its trap
try! "1\n".write(to: pidFile, atomically: true, encoding: .utf8)
check(Server.find(in: folder) == .none, "F15: a live pid that does not run launch.sh is no server")
try! "\(getpid())\n".write(to: pidFile, atomically: true, encoding: .utf8)
let anyPid: (Int32) -> Bool = { _ in true }
check(Server.find(in: folder, isLaunch: anyPid) == .starting, "a launch with no address yet is starting")
try! "Downloading uv\nEPM2Mod is open in your browser: http://127.0.0.1:51234/#token=abc_-9\n".write(
    to: folder.appendingPathComponent("start.log"), atomically: true, encoding: .utf8)
check(Server.find(in: folder, isLaunch: anyPid) == .running(port: 51234, token: "abc_-9"), "the address and token from start.log")
try! "999999\n".write(to: pidFile, atomically: true, encoding: .utf8)
check(Server.find(in: folder, isLaunch: anyPid) == .none, "a pid that has ended is no server")
try! FileManager.default.removeItem(at: pidFile)
try! FileManager.default.removeItem(at: folder.appendingPathComponent("start.log"))

// the life of a webcam, against the fake server
setenv("EPM2MOD_SUPPORT", folder.path, 1)
setenv("EPM2MOD_RECORD", folder.path, 1)
let launchScript = URL(fileURLWithPath: CommandLine.arguments[1])
let port = UInt16(ProcessInfo.processInfo.environment["MENUBAR_CHECK_PORT"] ?? "") ?? 8484
setenv("MENUBAR_CHECK_PORT", String(port), 1)
var cameraThere = false
let webcam = Webcam(folder: folder, launchScript: launchScript, width: 1280, port: port, usb: { cameraThere })
webcam.run()
func record(_ name: String) -> String {
    (try? String(contentsOf: folder.appendingPathComponent(name), encoding: .utf8)) ?? ""
}
func running() -> Bool {
    if case .running = webcam.server { return true }
    return false
}
let session = URLSession(configuration: .ephemeral)
/// A request to 8484 as a client with this User-Agent sends it.
func knock(_ agent: String) {
    var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/stream.h264")!)
    request.setValue(agent, forHTTPHeaderField: "User-Agent")
    session.dataTask(with: request) { _, _, _ in }.resume()
}

check(spin(3) { webcam.listening }, "M5: with no server, it listens on the stream port")
check(webcam.menu.status == "No camera connected" && !startEnabled(webcam.menu), "menu: no camera: Start is disabled")
cameraThere = true
check(spin(3) { startEnabled(webcam.menu) }, "menu: a camera arrives: Start is enabled")
check(webcam.menu.status == "Stopped", "M1: no server and a camera: Stopped")
knock("OBS")
spin(2)
check(webcam.launches == 0, "M2: a request from another program starts no server")
knock("EPM2Mod camera extension")
knock("EPM2Mod camera extension")
check(spin(5) { webcam.launches > 0 }, "M2: the extension's request starts the server")
check(spin(15) { running() }, "the server is found from server.pid and start.log")
check(webcam.launches == 1, "M2: two requests at once start one server (\(webcam.launches))")
check(record("launches") == "--background --width 1280\n", "M2: launch.sh --background --width 1280 (\(record("launches").trimmingCharacters(in: .newlines)))")
check(!webcam.listening && record("calls").contains("stream port: bound"), "M5: it freed the stream port for the server")
check(spin(5) { record("calls").contains("POST size 1280 token=true menubar=true") }, "M3: a server at another size gets the menu's size")
check(spin(3) { webcam.cameraFree }, "S3: a running server with no session and no camera user: the screen watch may run")
// the menu is open when the picture starts going out: the preview starts then (MenuBar's webcam.changed)
let opened = CommandLine.arguments.count > 2 ? Preview(port: UInt16(CommandLine.arguments[2])!) { _ in } : nil
webcam.changed = { opened?.follow(live: webcam.menu.live, menuOpen: true) }
webcam.start()
check(spin(5) { record("calls").contains("POST start 1280 token=true menubar=true") }, "M3: Start sends start at the menu's size")
check(spin(5) { webcam.menu.status == "Live" && webcam.menu.live }, "M1: the menu shows Live")
check(!webcam.cameraFree, "S3: a session runs: the screen watch hands the camera over")
if let opened {
    check(spin(3) { opened.frames > 0 }, "preview: it starts when the picture goes out while the menu is open (\(opened.frames) frames)")
}
webcam.width = 640
webcam.mirror = true
check(spin(3) { record("calls").contains("POST mirror on=true token=true menubar=true") }, "mirror: turned on during a session, it reaches the server at once")
check(!record("calls").contains("POST size 640"), "M3: no size change while a session runs")
webcam.stop()
check(spin(5) { record("calls").contains("POST stop  token=true menubar=true") || record("calls").contains("POST stop token=true menubar=true") }, "M3: Stop sends stop")
check(spin(10) { !running() && webcam.listening }, "M5: when the server ends, it listens again")
check(webcam.cameraFree, "S3: no server: the screen watch may run")
if let opened { check(!opened.reading, "preview: it stops when the picture stops") }
for _ in 0..<4 {
    knock("EPM2Mod camera extension")
    spin(1)
}
check(webcam.launches == 1, "M4: after a Stop, a video app that stays open does not start it again")
spin(Webcam.holdGap + 1.5)
knock("EPM2Mod camera extension")
check(spin(5) { webcam.launches == 2 }, "M4: after a pause in its requests, a video app starts it again")
check(spin(15) { running() }, "the second server is found")
check(spin(5) { record("calls").contains("POST size 640") }, "M3: the new size reaches the next server")
// a start that fails on a low battery, against the same server
try! "battery low (pwr level 3, vbat8 120): the camera does not charge over USB".write(
    to: folder.appendingPathComponent("start-error"), atomically: true, encoding: .utf8)
webcam.start()
check(spin(5) { webcam.menu.status == "Camera battery is low" && !startEnabled(webcam.menu) },
    "menu: battery low: Start is disabled (\(webcam.menu.status))")
try! FileManager.default.removeItem(at: folder.appendingPathComponent("start-error"))
webcam.stop()
check(spin(10) { !running() } && webcam.menu.status == "Camera battery is low", "menu: the low battery stays after the server ends")
cameraThere = false
check(spin(3) { webcam.menu.status == "No camera connected" && !startEnabled(webcam.menu) },
    "menu: the camera leaves USB to charge: No camera, Start disabled (\(webcam.menu.status))")
cameraThere = true
check(spin(3) { webcam.menu.status == "Stopped" && startEnabled(webcam.menu) },
    "menu: the camera comes back: Stopped, Start enabled (\(webcam.menu.status))")
check(record("launches").hasSuffix("--background --width 640 --mirror\n"), "M2: the next start takes the new size and the mirror (\(record("launches").trimmingCharacters(in: .newlines)))")

// F9: Stop while the server is on its way: the start that was waiting is not sent
let starts = record("calls").components(separatedBy: "POST start").count
webcam.start()
webcam.stop()
check(spin(15) { running() }, "F9: the server started for the Start comes up")
spin(2)
check(record("calls").components(separatedBy: "POST start").count == starts, "F9: a Stop while it starts cancels the start")
webcam.stop()
check(spin(10) { !running() }, "F9: the server ends")

// F5: a no-camera error holds the next start; the camera's return clears the hold, so a video app still open starts it
cameraThere = false
try! "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP".write(
    to: folder.appendingPathComponent("start-error"), atomically: true, encoding: .utf8)
let launched = webcam.launches
webcam.start()
check(spin(15) { webcam.menu.status == noCamera && running() }, "F5: the start fails with no camera (\(webcam.menu.status))")
try! FileManager.default.removeItem(at: folder.appendingPathComponent("start-error"))
webcam.stop()
check(spin(10) { !running() } && webcam.held, "F5: the server ends, and the start is held")
cameraThere = true
check(spin(3) { !webcam.held }, "F5: the camera comes back: the hold is cleared")
knock("EPM2Mod camera extension")
check(spin(5) { webcam.launches == launched + 2 }, "F5: a video app still open starts it again at once")
check(spin(15) { running() }, "F5: that server comes up")
webcam.stop()
check(spin(10) { !running() }, "F5: and ends")

// F10: a launch script that fails: the menu says so at once
let failing = folder.appendingPathComponent("failing-launch.sh")
try! "exit 1\n".write(to: failing, atomically: true, encoding: .utf8)
let other = folder.appendingPathComponent("other")
try! FileManager.default.createDirectory(at: other, withIntermediateDirectories: true)
let broken = Webcam(folder: other, launchScript: failing, width: 1280, port: port + 1, usb: { true })
broken.run()
broken.start()
check(spin(5) { broken.menu.status == "Unable to start the webcam" && !broken.menu.running },
    "F10: a failed launch shows Unable to start the webcam (\(broken.menu.status))")

check(broken.held, "F10: retries from the same video call stay on hold")
broken.start()
check(broken.launches == 2, "F10: a fresh Start retries the launch")

// S1: the screen watch's rule, each cell of the table in Screen.swift
do {
    var w = ScreenWatch()
    check(w.read(0, usbScreen: true) == nil && w.level == 0 && !w.dark, "S1: not watching, USB screen, reading 0: nothing sent")
    w = ScreenWatch()
    check(w.read(1, usbScreen: true) == .dark && w.dark, "S1: not watching, USB screen, reading 1: off")
    w = ScreenWatch()
    _ = w.read(0, usbScreen: true)
    check(w.read(0, usbScreen: true) == nil, "S1: lit, USB screen, reading 0: nothing")
    check(w.read(1, usbScreen: true) == .dark && w.dark, "S1: lit, USB screen, 0 → 1 (the timer): off")
    check(w.read(1, usbScreen: true) == nil && w.dark, "S1: dark, USB screen, reading 1: nothing")
    check(w.read(0, usbScreen: true) == nil && w.dark, "S1: dark, USB screen, a key (1 → 0): nothing, the screen stays dark")
    w.settled(0)
    check(w.read(0, usbScreen: true) == nil && w.dark, "S1: dark, USB screen, a key that only arms the timer: nothing")
    check(w.read(1, usbScreen: true) == .dark, "S1: dark, USB screen, 0 → 1 again: off again")
    var v = w
    check(v.read(0, usbScreen: false) == .light && !v.dark, "S1: dark, then live view: on")
    check(v.read(1, usbScreen: false) == nil && !v.dark, "S1: live view, the stock dim: nothing (the camera wakes it)")
    var f = ScreenWatch()
    check(f.read(1, usbScreen: false) == nil && !f.dark, "S1: not watching, live view, reading 1: nothing")
    var u = w
    check(u.stop(handOver: false) == nil && u == ScreenWatch(), "S1: dark, unplug: stop, nothing sent")
    var s = w
    check(s.stop(handOver: true) == .light && s == ScreenWatch(), "S1: dark, a server starts or the app quits: on")
    var l = ScreenWatch()
    _ = l.read(0, usbScreen: true)
    check(l.stop(handOver: true) == nil, "S1: lit, a server starts or the app quits: nothing sent")
    var idle = ScreenWatch()
    check(idle.stop(handOver: true) == nil, "S1: not watching, any stop: nothing sent")

    // the column "a flash holds the lock": every event sends nothing, and the flash's end starts the watch over
    var fl = w
    fl.flash(true)
    check(fl.flashing && !fl.dark && fl.level == nil, "S1: dark, a flash takes the lock: the watch forgets, nothing sent")
    check(fl.read(1, usbScreen: true) == nil, "S1: flash, USB screen, reading 1: nothing")
    check(fl.read(0, usbScreen: true) == nil, "S1: flash, USB screen, a key (1 → 0): nothing")
    check(fl.read(1, usbScreen: true) == nil, "S1: flash, USB screen, the timer (0 → 1): nothing")
    check(fl.read(0, usbScreen: false) == nil && fl.read(1, usbScreen: false) == nil, "S1: flash, live view: nothing")
    var fs = fl
    check(fs.stop(handOver: true) == nil, "S1: flash, a server starts or the app quits: nothing")
    var fu = fl
    check(fu.stop(handOver: false) == nil, "S1: flash, unplug: nothing")
    fl.flash(false)
    check(!fl.flashing && fl == ScreenWatch(), "S1: the flash lets the lock go: not watching")
    check(fl.read(1, usbScreen: true) == .dark, "S1: after the flash, the next dim at the USB screen: off")
    var fn = ScreenWatch()
    fn.flash(true)
    check(fn.flashing && fn.read(1, usbScreen: true) == nil, "S1: not watching, a flash takes the lock: nothing")
}

/// A camera agent on a Unix socket that answers as ptp_helper serve does, for a camera in MTP with the usb-lcd firmware:
/// peek (the level word and the GUI state), live 3 and 0x200, the shell line and its read-back. Its camera does what
/// the Debug Log showed on 2026-12-19: live 3 stops the timer and sets the level to 0 (usb-lcd action 4); a key
/// while the timer is stopped only arms it again; a key while it runs and the screen is dimmed sets the level to 0.
final class FakeAgent {
    let path = "/tmp/epm2-screen-check-\(getpid()).sock"
    private let lock = NSLock()
    private var _level = 0, _mode = 1, _backlight = 1, _live = false
    private var _lines: [String] = []
    /// The GUI state: 0x6005 the USB screen, 0x5100 live view.
    var gui: UInt32 = 0x6005
    var failShell = false
    private func locked<T>(_ body: () -> T) -> T {
        lock.lock()
        defer { lock.unlock() }
        return body()
    }
    var level: Int { get { locked { _level } } set { locked { _level = newValue } } }
    var mode: Int { locked { _mode } }
    /// The owner presses a key on the camera.
    func key() {
        locked {
            if _mode == 1 { _level = 0 } else { _mode = 1 }
        }
    }
    var backlight: Int { locked { _backlight } }
    /// `epm2mod camera flash` switches the backlight on (its own `sdk api A11 1`).
    func flashLights() { locked { _backlight = 1 } }
    var live: Bool { locked { _live } }
    var lines: [String] { locked { _lines } }

    init() {
        unlink(path)
        let fd = socket(AF_UNIX, SOCK_STREAM, 0)
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        withUnsafeMutableBytes(of: &address.sun_path) { raw in
            path.utf8CString.withUnsafeBytes { raw.copyBytes(from: $0.prefix(raw.count - 1)) }
        }
        _ = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { bind(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size)) }
        }
        Darwin.listen(fd, 1)
        Thread { [self] in
            while true {
                let client = accept(fd, nil, nil)
                if client >= 0 { serve(client) }
            }
        }.start()
    }

    private func serve(_ fd: Int32) {
        defer { close(fd) }
        write(fd, 0x2001, [], Data("{}".utf8))
        while let (code, params, data) = read(fd) {
            lock.lock()
            var answer: (UInt16, [UInt32], Data) = (0x2001, [], Data())
            switch code {
            case 0x9484:
                let word = params.first == Screen.guiWord ? gui : UInt32(_level)
                answer.2 = withUnsafeBytes(of: word.littleEndian) { Data($0) }
            case 0x9487:
                _live = params.first == 3
                if _live {
                    _mode = 0
                    _level = 0
                }
            case 0x902B:
                let line = String(decoding: data, as: UTF8.self)
                _lines.append(line)
                if !_live || failShell {
                    answer.1 = [1]
                } else {
                    answer.1 = [0]
                    if line.hasPrefix("sdk api A11 ") { _backlight = Int(line.suffix(1)) ?? -1 }
                }
            case 0x902A: answer.2 = Data("CameraCommon::ctrlLcdBacklight, 0\nAPI_SUCCESS\n\0".utf8)
            default: answer.0 = 0x2005
            }
            lock.unlock()
            write(fd, answer.0, answer.1, answer.2)
        }
    }

    private func read(_ fd: Int32) -> (UInt16, [UInt32], Data)? {
        func exactly(_ n: Int) -> Data? {
            var out = Data(count: n), have = 0
            while have < n {
                let got = out.withUnsafeMutableBytes { recv(fd, $0.baseAddress! + have, n - have, 0) }
                if got <= 0 { return nil }
                have += got
            }
            return out
        }
        guard let head = exactly(4) else { return nil }
        let length = Int(head.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) })
        guard let body = exactly(length) else { return nil }
        let code = body.withUnsafeBytes { $0.loadUnaligned(as: UInt16.self) }
        let count = Int(body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 2, as: UInt16.self) })
        let params = (0..<count).map { i in body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4 + 4 * i, as: UInt32.self) } }
        return (code, params, body.subdata(in: (4 + 4 * count)..<length))
    }

    private func write(_ fd: Int32, _ code: UInt16, _ params: [UInt32], _ data: Data) {
        var out = Data()
        out.append(contentsOf: withUnsafeBytes(of: UInt32(4 + 4 * params.count + data.count)) { Array($0) })
        out.append(contentsOf: withUnsafeBytes(of: code) { Array($0) })
        out.append(contentsOf: withUnsafeBytes(of: UInt16(params.count)) { Array($0) })
        for p in params { out.append(contentsOf: withUnsafeBytes(of: p) { Array($0) }) }
        out.append(data)
        _ = out.withUnsafeBytes { send(fd, $0.baseAddress, $0.count, 0) }
    }
}

// S2: the screen watch against a fake camera agent, each event of the table through Screen's own connection code
do {
    let agent = FakeAgent()
    var said: [String] = []
    var screen = Screen(socket: agent.path, every: 0) { said.append($0) }
    func poll(camera: Bool = true, free: Bool = true) {
        screen.tick(camera: camera, free: free)
        screen.drain()
    }
    poll()
    check(agent.lines.isEmpty && agent.backlight == 1, "S2: plug-in at the USB screen, level 0: nothing sent")
    agent.level = 1
    poll()
    check(agent.lines == ["sdk api A11 0"] && agent.backlight == 0 && !agent.live,
        "S2: the timer dims (0 → 1): backlight off, inside live 3 ... live 0x200 (\(agent.lines))")
    check(agent.mode == 0 && agent.level == 0, "S2: the off's own session stopped the timer, as on the camera")
    poll()
    check(agent.lines.count == 1, "S2: after the off: nothing more sent")
    agent.key()
    poll()
    check(agent.backlight == 0 && agent.lines.count == 1 && agent.mode == 1,
        "S2: a key at the USB screen (0x6005): it arms the timer, the screen stays dark, nothing sent")
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == 2, "S2: the timer dims again: backlight off again")
    agent.key()
    agent.key()
    poll()
    check(agent.backlight == 0 && agent.lines.count == 2, "S2: keys at the USB screen never light it")
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == 3, "S2: dimmed once more: off")
    poll(camera: false)
    check(agent.lines.count == 3, "S2: unplug while dark: nothing sent")
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == 4, "S2: plug in again, dimmed: backlight off")
    poll(free: false)
    check(agent.backlight == 1 && agent.lines.count == 5, "S2: a server starts while dark: backlight on first")
    poll(free: false)
    check(agent.lines.count == 5, "S2: while the server runs: nothing sent")
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == 6, "S2: the server ended at the USB screen, dimmed: backlight off")
    screen.quit()
    check(agent.backlight == 1 && agent.lines.count == 7, "S2: the app quits while dark: backlight on")
    check(said.contains { $0.contains("backlight off, level 0 after") }, "S2: a log line per command (\(said.first ?? ""))")

    // live view (0x5100, after a session): the camera's own timer and wake, nothing sent
    screen = Screen(socket: agent.path, every: 0) { said.append($0) }
    agent.gui = 0x5100
    agent.level = 1
    poll()
    check(agent.lines.count == 7 && agent.backlight == 1, "S2: live view, dimmed: nothing sent, the camera's key wakes it")
    agent.gui = 0x6005
    agent.level = 0
    poll()
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == 8, "S2: at the USB screen, dimmed: off")
    agent.gui = 0x5100
    poll()
    check(agent.backlight == 1 && agent.lines.count == 9, "S2: dark, then live view: on")
    agent.gui = 0x6005

    // a command the camera refuses: forgotten, the next reading tries again
    screen = Screen(socket: agent.path, every: 0) { said.append($0) }
    agent.level = 1
    agent.failShell = true
    poll()
    check(agent.backlight == 1 && said.last?.hasSuffix("not sent") == true,
        "S2: a refused line is logged (\(said.last ?? ""))")
    agent.failShell = false
    agent.level = 1
    poll()
    check(agent.backlight == 0, "S2: the next reading sends it again")

    // a firmware write holds the screen lock (epm2mod camera flash, cli/src/epm2mod/flashlock.py): every event of
    // the table leaves the backlight as the flash set it, and nothing is sent
    let lockPath = "/tmp/epm2-flash-check-\(getpid()).lock"
    screen = Screen(socket: agent.path, lock: lockPath, every: 0) { said.append($0) }
    agent.gui = 0x6005
    agent.level = 0
    poll()
    agent.level = 1
    poll()
    check(agent.backlight == 0, "S2 flash: dark before the flash")
    let flashLock = open(lockPath, O_RDWR | O_CREAT, 0o644)
    check(flock(flashLock, LOCK_EX | LOCK_NB) == 0, "S2 flash: the flash takes the lock")
    agent.flashLights()
    let sentBefore = agent.lines.count
    agent.level = 1
    poll()  // the timer dims
    agent.key()
    poll()  // a key
    agent.level = 1
    poll()  // the timer dims again (0 → 1)
    agent.gui = 0x5100
    poll()  // live view
    agent.gui = 0x6005
    poll(camera: false)  // unplug
    poll()  // plug in
    poll(free: false)  // a server starts its session
    poll()  // the server ends
    screen.quit()  // the app quits
    check(agent.lines.count == sentBefore && agent.backlight == 1,
        "S2 flash: dim, key, timer, live view, unplug, plug, server start and end, quit: nothing sent, the backlight stays on (\(agent.lines.suffix(2)))")
    check(said.contains { $0.contains("holds the screen lock") }, "S2 flash: the log says why nothing is sent")
    close(flashLock)  // the flash ends
    agent.level = 0
    poll()
    agent.level = 1
    poll()
    check(agent.backlight == 0 && agent.lines.count == sentBefore + 1,
        "S2 flash: after the flash the watch starts over: the next dim switches it off")
    unlink(lockPath)

    // no agent: nothing happens
    let none = Screen(socket: "/tmp/epm2-no-agent-\(getpid()).sock", every: 0) { said.append($0) }
    let before = said.count
    none.tick(camera: true, free: true)
    none.drain()
    none.quit()
    check(said.count == before, "S2: no agent: no line, no wait")
    unlink(agent.path)
}

try? FileManager.default.removeItem(at: folder)
print(failures == 0 ? "every check passed" : "\(failures) check(s) failed")
exit(failures == 0 ? 0 : 1)
