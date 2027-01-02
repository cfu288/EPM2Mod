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
    (nil, true, false, "Camera connected", false),
    (nil, true, true, "Connecting to camera…", true),
    (["status": "starting"], true, false, "Connecting to camera…", true),
    (["status": "streaming"], true, false, "Webcam live", true),
    (["status": "streaming", "paused": true], true, false, "Webcam: paused while saving a photo", true),
    (["status": "streaming", "warning": true], true, false, "Webcam live: camera is warm", true),
    (["status": "waiting"], false, false, "No camera connected", true),
    (["status": "stopping"], true, false, "Stopping webcam…", true),
    (["status": "stopped"], true, false, "Camera connected", false),
    (["status": error, "problem": "busy", "error": "Tethered shooting is using the camera: x"], true, false, "Camera connected", false),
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
let idle = menuState(server: nil, tether: nil, cameraOnUSB: true, launching: false)
let stopped = menuItems(idle, width: 1280, mirror: false, login: true, folder: "/tmp/Shoot 12", folderThere: true)
check(
    titles(stopped) == [
        "Camera connected", "Start Tethering, or select EPM2Mod in a video app", "-", "Webcam", "Start Webcam",
        "Picture Size", "Mirror", "Copy Stream Address", "-", "Tethering", "Start Tethering", "Take Photo",
        "Choose Folder: Shoot 12…", "Files to Copy: JPEG and RAW", "Open Folder", "-", "Start at Login", "Open EPM2Mod", "Quit",
    ], "menu: the rows in order (\(titles(stopped)))")
check(stopped.first { $0.id == "mirror" }?.checked == false && stopped.first { $0.id == "login" }?.checked == true,
    "menu: Mirror off and Start at Login on show as such")
check(stopped.first { $0.id == "size" }?.children.filter(\.checked).map(\.id) == ["size:1280"]
    && stopped.first { $0.id == "size" }?.children.allSatisfy(\.enabled) == true, "menu: the chosen size is checked, every size enabled while stopped")
let live = menuItems(MenuState(status: "Webcam live", running: true, live: true), width: 1920, mirror: true, login: false)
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
var warm = MenuState(status: "Webcam live", running: true, live: true)
warm.temperature = "Camera about 31 °C"
check(Array(titles(menuItems(warm, width: 1920, mirror: false, login: true)).prefix(3)) == ["", "Webcam live", "Camera about 31 °C"],
    "temperature: a gray line under the status during a session")
var thermometer = Thermometer()
let t0 = Date()
check(thermometer.update(31.4, now: t0) == "Camera about 31 °C", "temperature: the first sample shows at once")
check(thermometer.update(35, now: t0.addingTimeInterval(30)) == "Camera about 31 °C", "temperature: no change within a minute")
check(thermometer.update(35, now: t0.addingTimeInterval(61)) == "Camera about 35 °C", "temperature: a minute later, the new value")
check(thermometer.update(nil, now: t0.addingTimeInterval(62)) == "", "temperature: nothing without a session")

// tethering: a row per state of the design's table → the first line, the hint, and which rows are on
func onRows(_ state: MenuState) -> [String] {
    menuItems(state, width: 1920, mirror: false, login: true, folder: "/tmp/Shoot 12", folderThere: true)
        .filter { $0.enabled && ["start", "stop", "tether-start", "tether-stop", "shoot", "folder"].contains($0.id) }.map(\.id)
}
let folderGone = #"the folder "Shoot: 12 (b)" is gone: P1010235.JPG and any later photos were not copied. They are still on the camera's card"#
let webcamLive: [String: Any] = ["status": "streaming", "user": "webcam"]
let busy: [String: Any] = ["status": "error", "problem": "busy", "error": "Tethered shooting is using the camera: x"]
let runs: [([String: Any]?, [String: Any]?, Bool, String, String, [String])] = [
    (nil, nil, false, noCamera, noCameraHint, ["tether-start", "folder"]),
    (nil, nil, true, "Camera connected", "Start Tethering, or select EPM2Mod in a video app", ["start", "tether-start", "folder"]),
    (["status": "starting"], nil, true, "Starting tethering…", "", ["tether-stop"]),
    (["status": "waiting"], nil, false, "Tethering: waiting for the camera", noCameraHint, ["tether-stop"]),
    (["status": "connected"], nil, true, "Tethering: connected", "Press the shutter button, or select Take Photo", ["tether-stop", "shoot"]),
    (["status": "connected", "photos": 1], nil, true, "Tethering: 1 photo copied", "Press the shutter button, or select Take Photo", ["tether-stop", "shoot"]),
    (["status": "connected", "photos": 12, "copying": "P1010234.ORF"], nil, true, "Tethering: copying P1010234.ORF", "12 photos copied", ["tether-stop"]),
    (["status": "connected", "photos": 12, "shots_waiting": 1], nil, true, "Tethering: 12 photos copied", "Press the shutter button, or select Take Photo", ["tether-stop"]),
    (["status": "connected", "photos": 12, "menu_open": true], nil, true, "Tethering: 12 photos copied", "Close the menu on the camera, then try again", ["tether-stop", "shoot"]),
    (["status": "connected", "only": "raw", "camera_saves": "jpeg"], nil, true, "Tethering: connected", "The camera saves JPEG only, and you copy RAW only", ["tether-stop", "shoot"]),
    (["status": "connected", "warning": true], nil, true, "Tethering: connected", "Camera is warm: select Stop Tethering to let it cool", ["tether-stop", "shoot"]),
    (["status": "connected", "photos": 2], busy, true, "Tethering: 2 photos copied", "For the webcam: Stop Tethering, reopen the video app", ["tether-stop", "shoot"]),
    (["status": "reconnecting", "wait_left": 252], nil, false, "Tethering: camera disconnected", "Reconnect within 4 min 12 s and select MTP", ["tether-stop"]),
    (["status": "connected", "stopping": true], nil, true, "Stopping tethering…", "", []),
    (["status": "failed", "error": folderGone], nil, true, "Tethering stopped", #"The folder "Shoot: 12 (b)" is gone"#, ["start", "tether-start", "folder"]),
    (["status": "failed", "error": "the camera did not come back within 5 minutes: any photos you took after the disconnect are on the camera's card"],
     nil, false, "Tethering stopped", "The camera did not come back within 5 minutes", ["tether-start", "folder"]),
    (["status": "stopped"], nil, true, "Camera connected", "Start Tethering, or select EPM2Mod in a video app", ["start", "tether-start", "folder"]),
    (nil, webcamLive, true, "Webcam live", "", ["stop", "folder"]),
    (["status": "failed", "error": "x: y"], webcamLive, true, "Webcam live", "", ["stop", "folder"]),
    (nil, ["status": "idle", "user": "webcam"], true, "Camera connected", "Start Tethering, or select EPM2Mod in a video app", ["start", "folder"]),
]
for (run, server, usb, line, hint, on) in runs {
    let menu = menuState(server: server, tether: run.map { Run($0) }, cameraOnUSB: usb, launching: false)
    check(menu.status == line && menu.hint == hint && onRows(menu) == on,
        "tether: \(run ?? [:]) → \(menu.status) / \(menu.hint) / on: \(onRows(menu))")
    check(menu.status.count <= 40 && menu.hint.count <= 55, "tether: \(menu.status) fits a menu")
}

// the small window
func window(_ run: [String: Any]) -> Notice? { notice(Run(run)) }
check(window(["status": "connected"]) == nil && window(["status": "reconnecting", "wait_left": 9, "stopping": true]) == nil && notice(nil) == nil,
    "window: none while connected, stopping or idle")
let lost = window(["status": "reconnecting", "wait_left": 252])
check(lost?.lines.first?.contains("within 4 min 12 s") == true && lost?.buttons.map(\.id) == ["tether-stop"] && lost?.hasDefault == false,
    "window: the countdown, and Stop Tethering that Return does not press")
check(lost?.kind == window(["status": "reconnecting", "wait_left": 251])?.kind, "window: the countdown keeps one window")
let gone = window(["status": "failed", "error": folderGone])
check(gone?.title == #"Tethering stopped: the folder "Shoot: 12 (b)" is gone"#
    && gone?.lines.first == "P1010235.JPG and any later photos were not copied. They are still on the camera's card."
    && gone?.lines.count == 2 && gone?.buttons.map(\.id) == ["ok", "tether-start"],
    "window: the folder is gone, with the photo's name (\(gone?.title ?? "") / \(gone?.lines ?? []))")
check(window(["status": "connected", "only": "raw", "camera_saves": "jpeg"])?.buttons.map(\.id) == ["tether-stop", "ok"], "window: no matching files")
for (error, cause, advice) in [
    ("the disk with the folder \"Shoot 12\" is full: P1.JPG and any later photos were not copied. They are still on the camera's card",
     "The disk with the folder \"Shoot 12\" is full", "P1.JPG and any later photos were not copied. They are still on the camera's card."),
    ("the camera was disconnected while taking a photo: check the card before you take it again (error: 5)",
     "The camera was disconnected while taking a photo", "Check the card before you take it again."),
    ("the camera is too hot: let it cool for 30 minutes out of the sun, then start again",
     "The camera is too hot", "Let it cool for 30 minutes out of the sun, then start again."),
    ("this camera's firmware has no tethering: install the EPM2Mod firmware that has the webcam",
     "The camera's firmware has no tethering", "Select Open EPM2Mod and install the firmware."),
    ("live 1: no live view after 10 s (GUI state 0x2): close the menu", "The camera does not show live view",
     "Close the menu or the playback screen on the camera, then select Start Tethering."),
    ("the camera still shows One Moment: unplug the cable, switch the camera off, then press OK",
     "The camera still shows One Moment", "Unplug the cable, switch the camera off, then press OK."),
    ("your Mac hides the camera from EPM2Mod: open System Settings, then unplug the cable",
     "Your Mac hides the camera from EPM2Mod", "Open System Settings, then unplug the cable."),
    ("something else", "Something else", "Select Start Tethering to try again."),
] {
    let (gotCause, gotAdvice) = failure(error)
    check(gotCause == cause && gotAdvice == advice, "error: \(gotCause) / \(gotAdvice)")
}
check(countdown(42) == "42 s" && countdown(300) == "5 min 0 s", "window: \(countdown(42)), \(countdown(300))")
check(!replaced(own: "1", disk: "1", before: "1") && !replaced(own: "1", disk: "2", before: "1") && !replaced(own: "1", disk: nil, before: nil)
    && replaced(own: "1", disk: "2", before: "2"), "update: another version, seen twice, replaces this app")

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
check(webcam.menu.status == "Camera connected", "M1: no server and a camera: Camera connected")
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
check(spin(5) { webcam.menu.status == "Webcam live" && webcam.menu.live }, "M1: the menu shows Live")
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
check(spin(3) { webcam.menu.status == "Camera connected" && startEnabled(webcam.menu) },
    "menu: the camera comes back: Camera connected, Start enabled (\(webcam.menu.status))")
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

// tethering against the fake server
let shoot = folder.appendingPathComponent("Shoot 12")
try! FileManager.default.createDirectory(at: shoot, withIntermediateDirectories: true)
var asked = 0
webcam.startTethering { asked += 1; return nil }
check(asked == 1 && webcam.tether == nil, "tether: no folder: it asks, and a canceled dialog starts nothing")
let before = webcam.launches
webcam.tetherOnly = "raw"
webcam.startTethering { asked += 1; return shoot.path }
check(webcam.menu.status == "Starting tethering…" && webcam.tetherFolder == shoot.path, "tether: the chosen folder is kept, and it starts (\(webcam.menu.status))")
check(spin(15) { webcam.menu.status == "Tethering: connected" }, "tether: connected (\(webcam.menu.status))")
check(webcam.launches == before + 1 && record("launches").hasSuffix("--tether \(shoot.path) --only raw\n"),
    "tether: the server starts with the run, the folder and the files (\(record("launches").split(separator: "\n").last ?? ""))")
webcam.shoot()
check(spin(5) { webcam.menu.status == "Tethering: 1 photo copied" }, "tether: Take Photo (\(webcam.menu.status))")
func tetherState(_ json: String) {
    try! json.write(to: folder.appendingPathComponent("tether-state"), atomically: true, encoding: .utf8)
}
tetherState(#"{"status": "reconnecting", "wait_left": 252}"#)
check(spin(5) { notice(webcam.menu.tether) != nil }, "tether: the camera leaves: the small window (\(webcam.menu.status))")
try! FileManager.default.removeItem(at: folder.appendingPathComponent("tether-state"))
webcam.stopTethering()
check(webcam.menu.status == "Stopping tethering…", "tether: Stop shows at once, also while the camera is away")
check(spin(10) { webcam.tether == nil } && webcam.menu.status == "Camera connected", "tether: then idle (\(webcam.menu.status))")
check(record("calls").contains("POST tether stop token=true menubar=true"), "tether: Stop reaches the server")
check(spin(10) { !running() }, "tether: the server ends")

// the server knows nothing of the run: another start of EPM2Mod came first
webcam.start()
check(spin(15) { webcam.menu.live }, "tether: a webcam session runs")
webcam.startTethering { shoot.path }
check(webcam.tether == nil, "tether: no start while the webcam uses the camera")
webcam.stop()
check(spin(10) { !running() }, "tether: that server ends")

// a run that fails keeps its error after the server ends, until OK
webcam.startTethering { nil }
check(spin(15) { webcam.menu.status == "Tethering: connected" }, "tether: a second start asks for no folder")
tetherState(#"{"status": "failed", "error": "the camera is too hot: let it cool"}"#)
check(spin(5) { webcam.menu.status == "Tethering stopped" }, "tether: the error shows (\(webcam.menu.hint))")
try! FileManager.default.removeItem(at: folder.appendingPathComponent("tether-state"))
webcam.dismissTether()
check(webcam.menu.status == "Camera connected", "tether: OK clears it (\(webcam.menu.status))")
check(spin(10) { !running() } && webcam.tether == nil, "tether: and it stays cleared")

// the server dies during a run
webcam.startTethering { nil }
check(spin(15) { webcam.menu.status == "Tethering: connected" }, "tether: a third start")
if case .running(let serverPort, let token) = webcam.server {
    var request = URLRequest(url: URL(string: "http://127.0.0.1:\(serverPort)/api/quit")!)
    request.httpMethod = "POST"
    request.setValue(token, forHTTPHeaderField: "X-EPM2-Token")
    session.dataTask(with: request) { _, _, _ in }.resume()
}
check(spin(10) { webcam.menu.hint == "EPM2Mod stopped unexpectedly" }, "tether: a server that is gone is an error (\(webcam.menu.hint))")
webcam.dismissTether()
check(webcam.tether == nil, "tether: OK clears it with no server")

// Stop while the server is on its way
webcam.startTethering { nil }
webcam.stopTethering()
check(webcam.menu.status == "Stopping tethering…", "tether: Stop during the start")
check(spin(15) { webcam.tether == nil }, "tether: the run that came up is stopped")
check(spin(10) { !running() }, "tether: the last server ends")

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
check(spin(5) { !broken.menu.running }, "F10: and fails again")
broken.startTethering { shoot.path }
check(spin(5) { broken.menu.hint == "EPM2Mod did not start" }, "F10: Start Tethering says so too (\(broken.menu.hint))")


try? FileManager.default.removeItem(at: folder)
print(failures == 0 ? "every check passed" : "\(failures) check(s) failed")
exit(failures == 0 ? 0 : 1)
