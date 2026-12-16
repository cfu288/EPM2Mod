// menubar-check: the menu bar app's webcam (menubar/Webcam.swift) with no camera, against fake-launch.sh and
// fake-server.py (experiments/2026-12-16-menubar/DESIGN.md, checks M1 to M5).
//   menubar-check FAKE_LAUNCH     exit 0: every check passed; 1: one failed (each failure is printed)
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
    (nil, false, false, "No camera", false),
    (nil, true, false, "Stopped", false),
    (nil, true, true, "Connecting…", true),
    (["status": "starting"], true, false, "Connecting…", true),
    (["status": "streaming"], true, false, "Live", true),
    (["status": "streaming", "paused": true], true, false, "Paused: saving a photo", true),
    (["status": "streaming", "warning": true], true, false, "Live: camera warm", true),
    (["status": "waiting"], false, false, "No camera", true),
    (["status": "stopping"], true, false, "Stopping…", true),
    (["status": "stopped"], true, false, "Stopped", false),
    (["status": error, "problem": "firmware", "error": "this camera runs Olympus's firmware, which has no webcam: x"],
     true, false, "Needs webcam firmware", false),
    (["status": error, "problem": "heat", "error": "the camera became too hot, so the webcam stopped: x"],
     true, false, "Camera too warm", false),
    (["status": error, "error": "battery low (pwr level 3, vbat8 120): the camera does not charge over USB"],
     true, false, "Battery low", false),
    (["status": error, "error": "no Olympus camera in USB mode MTP: connect it, switch it on and choose MTP"],
     true, false, "No camera", false),
    (["status": error, "error": "another program already uses the webcam's address: quit any other EPM2Mod"],
     true, false, "Another program uses the webcam", false),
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
let stopped = menuItems(MenuState(status: "Stopped", hint: "Starts when a video app uses EPM2Mod E-PM2"), width: 1280, mirror: false, login: true)
check(
    titles(stopped) == [
        "Stopped", "Starts when a video app uses EPM2Mod E-PM2", "-", "Start", "-", "Picture Size", "Mirror",
        "Start at Login", "Copy Stream Address", "-", "Open EPM2Mod…", "Quit",
    ], "menu: the rows in order (\(titles(stopped)))")
check(stopped.first { $0.id == "mirror" }?.checked == false && stopped.first { $0.id == "login" }?.checked == true,
    "menu: Mirror off and Start at Login on show as such")
check(stopped.first { $0.id == "size" }?.children.filter(\.checked).map(\.id) == ["size:1280"]
    && stopped.first { $0.id == "size" }?.children.allSatisfy(\.enabled) == true, "menu: the chosen size is checked, every size enabled while stopped")
let live = menuItems(MenuState(status: "Live", running: true, live: true), width: 1920, mirror: true, login: false)
check(live[2].id == "stop" && live.first { $0.id == "mirror" }?.checked == true && live.first { $0.id == "mirror" }?.enabled == true,
    "menu: Live offers Stop, and Mirror stays available during a session")
check(live.first { $0.id == "size" }?.children.contains { $0.enabled } == false, "menu: no size change during a session")
check(streamAddress == "http://127.0.0.1:8484/stream.mjpg", "menu: Copy Stream Address copies the stream's address")

// the extension's request, and nothing else, rings
let ext = "GET /stream.mjpg HTTP/1.0\r\nHost: 127.0.0.1\r\nUser-Agent: EPM2Mod camera extension\r\n\r\n"
check(Doorbell.fromExtension(ext), "M2: the camera extension's request rings")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "EPM2Mod camera extension", with: "OBS")), "M2: another User-Agent does not")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "Host: 127.0.0.1", with: "Host: rebound.example:8484")), "M2: another Host (a web page) does not")
check(!Doorbell.fromExtension(ext.replacingOccurrences(of: "GET", with: "OPTIONS")), "M2: a preflight does not")

// the server's address from start.log
let folder = FileManager.default.temporaryDirectory.appendingPathComponent("menubar-check-\(getpid())")
try! FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
let pidFile = folder.appendingPathComponent("server.pid")
try! "\(getpid())\n".write(to: pidFile, atomically: true, encoding: .utf8)
check(Server.find(in: folder) == .starting, "a launch with no address yet is starting")
try! "Downloading uv\nEPM2Mod is open in your browser: http://127.0.0.1:51234/#token=abc_-9\n".write(
    to: folder.appendingPathComponent("start.log"), atomically: true, encoding: .utf8)
check(Server.find(in: folder) == .running(port: 51234, token: "abc_-9"), "the address and token from start.log")
try! "999999\n".write(to: pidFile, atomically: true, encoding: .utf8)
check(Server.find(in: folder) == .none, "a pid that has ended is no server")
try! FileManager.default.removeItem(at: pidFile)
try! FileManager.default.removeItem(at: folder.appendingPathComponent("start.log"))

// the life of a webcam, against the fake server
setenv("EPM2MOD_SUPPORT", folder.path, 1)
setenv("EPM2MOD_RECORD", folder.path, 1)
let launchScript = URL(fileURLWithPath: CommandLine.arguments[1])
let port = UInt16(ProcessInfo.processInfo.environment["MENUBAR_CHECK_PORT"] ?? "") ?? 8484
setenv("MENUBAR_CHECK_PORT", String(port), 1)
let webcam = Webcam(folder: folder, launchScript: launchScript, width: 1280, port: port, usb: { true })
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
    var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/stream.mjpg")!)
    request.setValue(agent, forHTTPHeaderField: "User-Agent")
    session.dataTask(with: request) { _, _, _ in }.resume()
}

check(spin(3) { webcam.listening }, "M5: with no server, it listens on the stream port")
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
webcam.start()
check(spin(5) { record("calls").contains("POST start 1280 token=true menubar=true") }, "M3: Start sends start at the menu's size")
check(spin(5) { webcam.menu.status == "Live" && webcam.menu.live }, "M1: the menu shows Live")
webcam.width = 640
webcam.mirror = true
check(spin(3) { record("calls").contains("POST mirror on=true token=true menubar=true") }, "mirror: turned on during a session, it reaches the server at once")
check(!record("calls").contains("POST size 640"), "M3: no size change while a session runs")
webcam.stop()
check(spin(5) { record("calls").contains("POST stop  token=true menubar=true") || record("calls").contains("POST stop token=true menubar=true") }, "M3: Stop sends stop")
check(spin(10) { !running() && webcam.listening }, "M5: when the server ends, it listens again")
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
webcam.stop()
spin(3)
check(record("launches").hasSuffix("--background --width 640 --mirror\n"), "M2: the next start takes the new size and the mirror (\(record("launches").trimmingCharacters(in: .newlines)))")

try? FileManager.default.removeItem(at: folder)
print(failures == 0 ? "every check passed" : "\(failures) check(s) failed")
exit(failures == 0 ? 0 : 1)
