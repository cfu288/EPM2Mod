// menubar-check: the menu bar app's webcam (menubar/Webcam.swift) with no camera, against fake-launch.sh and
// fake-server.py (experiments/2026-12-16-menubar/DESIGN.md, checks M1 to M5). The camera switches its own screen over
// USB (usb-screen, webcam-10), so the app has no screen watch.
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
        "Start at Login", "Copy Stream Address", "Turn Camera Screen On", "-", "Open EPM2Mod…", "Quit",
    ], "menu: the rows in order (\(titles(stopped)))")
check(stopped.first { $0.id == "screen" }?.enabled == true
    && menuItems(MenuState(status: noCamera), width: 1280, mirror: false, login: true).first { $0.id == "screen" }?.enabled == false,
    "menu: Turn Camera Screen On works with the camera on the cable, and is grayed out without it")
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
/// A camera agent on a Unix socket that answers as `ptp_helper serve` does: its hello, then 0x2001 to each request;
/// it records each request's operation code.
final class WakeAgent {
    private(set) var ops: [UInt16] = []
    private let lock = NSLock()

    init(path: String) {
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
        listen(fd, 4)
        Thread {
            while true {
                let c = accept(fd, nil, nil)
                guard c >= 0 else { return }
                Self.answer(c)
                var head = [UInt8](repeating: 0, count: 4)
                while recv(c, &head, 4, MSG_WAITALL) == 4 {
                    let length = Int(head[0]) | Int(head[1]) << 8 | Int(head[2]) << 16 | Int(head[3]) << 24
                    var body = [UInt8](repeating: 0, count: length)
                    guard length >= 4, recv(c, &body, length, MSG_WAITALL) == length else { break }
                    self.lock.lock()
                    self.ops.append(UInt16(body[0]) | UInt16(body[1]) << 8)
                    self.lock.unlock()
                    Self.answer(c)
                }
                close(c)
            }
        }.start()
    }

    /// One frame: length 4, code 0x2001, no parameters, no data.
    private static func answer(_ c: Int32) {
        let frame: [UInt8] = [4, 0, 0, 0, 0x01, 0x20, 0, 0]
        _ = send(c, frame, frame.count, 0)
    }
}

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
// the menu is open when the picture starts going out: the preview starts then (MenuBar's webcam.changed)
let opened = CommandLine.arguments.count > 2 ? Preview(port: UInt16(CommandLine.arguments[2])!) { _ in } : nil
webcam.changed = { opened?.follow(live: webcam.menu.live, menuOpen: true) }
webcam.start()
check(spin(5) { record("calls").contains("POST start 1280 token=true menubar=true") }, "M3: Start sends start at the menu's size")
check(spin(5) { webcam.menu.status == "Live" && webcam.menu.live }, "M1: the menu shows Live")
if let opened {
    check(spin(3) { opened.frames > 0 }, "preview: it starts when the picture goes out while the menu is open (\(opened.frames) frames)")
}
webcam.width = 640
webcam.mirror = true
check(spin(3) { record("calls").contains("POST mirror on=true token=true menubar=true") }, "mirror: turned on during a session, it reaches the server at once")
check(!record("calls").contains("POST size 640"), "M3: no size change while a session runs")
webcam.screenOn()
check(spin(3) { record("calls").contains("POST screen token=true menubar=true") },
    "screen: during a session, Turn Camera Screen On goes to the server, which holds the camera")
webcam.stop()
check(spin(5) { record("calls").contains("POST stop  token=true menubar=true") || record("calls").contains("POST stop token=true menubar=true") }, "M3: Stop sends stop")
check(spin(10) { !running() && webcam.listening }, "M5: when the server ends, it listens again")
if let opened { check(!opened.reading, "preview: it stops when the picture stops") }
for _ in 0..<4 {
    knock("EPM2Mod camera extension")
    spin(1)
}
check(webcam.launches == 1, "M4: after a Stop, a video app that stays open does not start it again")

// screen: with no server, Turn Camera Screen On sends MTP operation 0x9124 through the camera agent's socket
let agentOps = WakeAgent(path: folder.appendingPathComponent("ptp-agent.sock").path)
webcam.screenOn()
check(spin(3) { agentOps.ops == [0x9124] }, "screen: with no server, the app sends 0x9124 to the camera agent (\(agentOps.ops))")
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


try? FileManager.default.removeItem(at: folder)
print(failures == 0 ? "every check passed" : "\(failures) check(s) failed")
exit(failures == 0 ? 0 : 1)
