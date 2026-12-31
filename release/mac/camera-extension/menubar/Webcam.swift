// The menu bar app's webcam and tethering, without the menu (menubar/main.swift has the menu, Tethering.swift the words
// of tethering; checks/menubar tests this file). No EPM2Mod server runs while the camera is not used: this listens on 127.0.0.1:8484, where the camera extension
// connects each second while a video app uses EPM2Mod E-PM2. Its request starts the server (launch.sh --background),
// which then serves the stream, starts the session by itself and stops it 10 s after the last video app closes; the
// server ends 30 s later. A Stop or an error holds the next start until the video app closes (a gap of HOLD_GAP s in
// the extension's requests), so the camera is not opened again in a loop.
// Start Tethering starts the same server with the run (launch.sh --background --tether FOLDER). One of the two uses the
// camera at a time: the server refuses the other.
// experiments/2026-12-16-menubar/DESIGN.md and experiments/2026-12-31-mac-tethering/DESIGN.md.
import Foundation
import IOKit
import Network

/// What the menu shows.
struct MenuState: Equatable {
    /// The first line: who uses the camera, no camera, or a problem in a few words.
    var status: String
    /// What to do, under it; "" for none.
    var hint: String = ""
    /// A session runs or is on its way: the menu offers Stop and the size is fixed.
    var running: Bool = false
    /// The picture goes out: the icon is filled.
    var live: Bool = false
    /// The tethering run, or the error of the last one.
    var tether: Run?
    /// The webcam can't start: it waits for a camera, or for another firmware.
    var webcamBlocked = false
    /// The installer page checks the webcam, so tethering can't start.
    var checking = false
    /// The camera's temperature while a session runs ("Camera about 31 °C"), else "".
    var temperature: String = ""
    /// Start can work in this state: not without a camera, with a low battery or with the wrong firmware.
    var canStart: Bool {
        !webcamBlocked && tether?.going != true && ![noCamera, batteryLow, "Webcam firmware required"].contains(status)
    }
}

let noCameraHint = "Turn off, connect USB, turn on, and select MTP"
let noCamera = "No camera connected"
let batteryLow = "Camera battery is low"
let connectingHint = "Keep the camera on and USB connected"
/// The stream's address for streaming apps (the server's stream, camwebcam.serve).
let streamAddress = "http://127.0.0.1:8484/stream.mjpg"
let sizes: [(width: Int, title: String)] = [
    (1920, "Full HD (1920 × 1080)"), (1280, "HD (1280 × 720)"), (640, "Small (640 × 360)"),
]

/// One row of the menu: `id` names its action ("" for a line of text, "-" for a separator, "header" for a group's name).
struct Item: Equatable {
    var title: String
    var id: String
    var enabled = true
    var checked = false
    var children: [Item] = []
}

/// The menu's rows for a state and the settings: the status and its hint, the webcam, tethering, and the app.
/// `folder`, `folderThere` and `only`: tethering's folder, whether it is there, and the files to copy.
func menuItems(
    _ state: MenuState, width: Int, mirror: Bool, login: Bool, folder: String = "", folderThere: Bool = false,
    only: String = "both"
) -> [Item] {
    // the live picture, only while the picture goes out (Preview)
    var items = state.live ? [Item(title: "", id: "preview", enabled: false)] : []
    items.append(Item(title: state.status, id: "", enabled: false))
    if !state.temperature.isEmpty { items.append(Item(title: state.temperature, id: "", enabled: false)) }
    if !state.hint.isEmpty { items.append(Item(title: state.hint, id: "", enabled: false)) }
    items.append(Item(title: "-", id: "-"))
    items.append(Item(title: "Webcam", id: "header", enabled: false))
    items.append(
        Item(
            title: state.running ? "Stop Webcam" : "Start Webcam", id: state.running ? "stop" : "start",
            enabled: state.running || state.canStart))
    items.append(
        Item(
            title: "Picture Size", id: "size",
            children: sizes.map {
                Item(title: $0.title, id: "size:\($0.width)", enabled: !state.running, checked: $0.width == width)
            }))
    items.append(Item(title: "Mirror", id: "mirror", checked: mirror))
    items.append(Item(title: "Copy Stream Address", id: "copy"))
    items.append(Item(title: "-", id: "-"))
    items.append(Item(title: "Tethering", id: "header", enabled: false))
    items += tetherItems(
        state.tether, blocked: state.running || state.checking, folder: folder, folderThere: folderThere, only: only)
    items.append(Item(title: "-", id: "-"))
    items.append(Item(title: "Start at Login", id: "login", checked: login))
    items.append(Item(title: "Open EPM2Mod…", id: "open"))
    items.append(Item(title: "Quit", id: "quit"))
    return items
}

/// The menu for the webcam and a tethering run. The run has the first lines while it goes on, and after a failure
/// until the webcam starts.
func menuState(server: [String: Any]?, tether: Run?, cameraOnUSB: Bool, launching: Bool) -> MenuState {
    let going = tether?.going == true
    var state = menuState(server: server, cameraOnUSB: cameraOnUSB, launching: launching && !going)
    let status = server?["status"] as? String ?? ""
    let refused = going && status == "error" && server?["problem"] as? String == "busy"
    state.checking = !state.running && server?["user"] as? String == "webcam"
    state.tether = tether
    guard let tether, let lines = tetherLines(tether), going || !state.running else { return state }
    state.webcamBlocked = !state.canStart
    state.status = lines.status
    // a video app asked for the camera, and the run keeps it
    state.hint = refused && tether.status == "connected" && !tether.menuOpen && tether.copying.isEmpty
        ? "For the webcam: Stop Tethering, reopen the video app" : lines.hint
    state.running = false
    state.live = false
    return state
}

/// The menu for a server's state (`GET /api/webcam`), or for none (`server` nil). `cameraOnUSB`: macOS lists an
/// E-PM2 in USB mode MTP. `launching`: a server is on its way.
func menuState(server: [String: Any]?, cameraOnUSB: Bool, launching: Bool) -> MenuState {
    let status = server?["status"] as? String ?? ""
    if launching && !["starting", "streaming", "waiting", "stopping"].contains(status) {
        return MenuState(status: "Connecting to camera…", hint: connectingHint, running: true)
    }
    switch server?["problem"] as? String == "busy" ? "" : status {
    case "starting":
        return MenuState(status: "Connecting to camera…", hint: connectingHint, running: true)
    case "streaming":
        if server?["paused"] as? Bool == true {
            return MenuState(status: "Webcam: paused while saving a photo", running: true, live: true)
        }
        if server?["warning"] as? Bool == true {
            return MenuState(
                status: "Webcam live: camera is warm", hint: "Choose Stop Webcam to let the camera cool down", running: true, live: true)
        }
        return MenuState(status: "Webcam live", running: true, live: true)
    case "waiting":
        return MenuState(status: noCamera, hint: "Check the USB cable and battery", running: true)
    case "stopping":
        return MenuState(status: "Stopping webcam…", running: true)
    case "error":
        return problem(
            error: server?["error"] as? String ?? "", kind: server?["problem"] as? String ?? "")
    default:
        return cameraOnUSB
            ? MenuState(status: "Camera connected", hint: "Start Tethering, or select EPM2Mod in a video app")
            : MenuState(status: noCamera, hint: noCameraHint)
    }
}

/// A session's error in a few words, and what to do.
func problem(error: String, kind: String) -> MenuState {
    let text = error.lowercased()
    if kind == "firmware" {
        return MenuState(
            status: "Webcam firmware required", hint: "Choose Open EPM2Mod… to install the firmware")
    }
    if kind == "heat" { return MenuState(status: "Camera is too hot", hint: "Let the camera cool down, then choose Start Webcam") }
    if text.contains("no olympus camera") || text.contains("camera left") {
        return MenuState(status: noCamera, hint: noCameraHint)
    }
    if text.hasPrefix("battery low") {
        return MenuState(status: batteryLow, hint: "Take the battery out and charge it in the charger")
    }
    if text.contains("webcam's address") {
        return MenuState(status: "Webcam address in use", hint: "Quit the other app, then choose Start Webcam")
    }
    // the server's sentence is "cause: what to do": the cause, without the camera's values in brackets
    var cause = String(error.split(separator: ":", maxSplits: 1).first ?? "Problem")
    if let bracket = cause.firstIndex(of: "(") { cause = String(cause[..<bracket]) }
    cause = cause.trimmingCharacters(in: .whitespaces)
    if cause.count > 40 { cause = String(cause.prefix(39)) + "…" }
    return MenuState(status: cause.prefix(1).uppercased() + cause.dropFirst(), hint: "Choose Open EPM2Mod… for help")
}

/// The camera's temperature line from the session's samples, changed at most once a `interval`; "" without a value.
/// The server's degrees are inferred from the body sensor, so the line says "about".
struct Thermometer {
    static let interval: TimeInterval = 60
    private(set) var line = ""
    private var at = Date.distantPast

    mutating func update(_ celsius: Double?, now: Date = Date()) -> String {
        guard let celsius else {
            line = ""
            at = .distantPast
            return line
        }
        if line.isEmpty || now.timeIntervalSince(at) >= Self.interval {
            line = String(format: "Camera about %.0f °C", celsius)
            at = now
        }
        return line
    }
}

/// macOS lists an Olympus E-PM2 in USB mode MTP (vendor 0x07B4, product 0x012F), as `macptp.camera_on_usb`.
func cameraOnUSB() -> Bool {
    guard let match = IOServiceMatching("IOUSBHostDevice") as NSMutableDictionary? else { return false }
    match["idVendor"] = 0x07B4
    match["idProduct"] = 0x012F
    var found: io_iterator_t = 0
    guard IOServiceGetMatchingServices(kIOMainPortDefault, match, &found) == KERN_SUCCESS else { return false }
    defer { IOObjectRelease(found) }
    let device = IOIteratorNext(found)
    if device != 0 { IOObjectRelease(device) }
    return device != 0
}

/// The EPM2Mod server of this Mac, from launch.sh's server.pid and the address line in start.log.
enum Server: Equatable {
    case none
    /// launch.sh runs; the server has not written its address yet.
    case starting
    case running(port: Int, token: String)

    /// `isLaunch(pid)`: the pid runs launch.sh, as launch.sh's own guard checks; a pid reused by another program after
    /// a server that ended without its trap is no server.
    static func find(in folder: URL, isLaunch: (Int32) -> Bool = runsLaunchScript) -> Server {
        guard let text = try? String(contentsOf: folder.appendingPathComponent("server.pid"), encoding: .utf8),
            let pid = Int32(text.trimmingCharacters(in: .whitespacesAndNewlines)), pid > 0,
            kill(pid, 0) == 0 || errno == EPERM, isLaunch(pid)
        else { return .none }
        let log = (try? String(contentsOf: folder.appendingPathComponent("start.log"), encoding: .utf8)) ?? ""
        let prefix = "EPM2Mod is open in your browser: http://127.0.0.1:"
        guard let line = log.split(separator: "\n").last(where: { $0.hasPrefix(prefix) }) else { return .starting }
        let rest = line.dropFirst(prefix.count)
        guard let slash = rest.firstIndex(of: "/"), let port = Int(rest[..<slash]),
            let mark = rest.range(of: "#token=")
        else { return .starting }
        return .running(port: port, token: String(rest[mark.upperBound...]))
    }
}

/// The last pid checked by `runsLaunchScript` and the answer: `ps` runs once per pid, not each second.
private var launchChecked: (pid: Int32, yes: Bool)?

/// True if `pid`'s command line runs launch.sh.
func runsLaunchScript(_ pid: Int32) -> Bool {
    if let checked = launchChecked, checked.pid == pid { return checked.yes }
    let process = Process()
    let out = Pipe()
    process.executableURL = URL(fileURLWithPath: "/bin/ps")
    process.arguments = ["-p", String(pid), "-o", "command="]
    process.standardOutput = out
    process.standardError = FileHandle.nullDevice
    guard (try? process.run()) != nil else { return true }
    let text = String(decoding: out.fileHandleForReading.readDataToEndOfFile(), as: UTF8.self)
    process.waitUntilExit()
    let yes = text.contains("launch.sh")
    launchChecked = (pid, yes)
    return yes
}

/// Listens on 127.0.0.1:`port` while no server runs, and calls `ring` for each request of the camera extension, with
/// the seconds since the listener opened or last rang.
final class Doorbell {
    private var listener: NWListener?
    private let port: NWEndpoint.Port
    private let ring: (TimeInterval) -> Void
    /// When the listener last opened or rang.
    private var since = Date()

    init(port: UInt16, ring: @escaping (TimeInterval) -> Void) {
        self.port = NWEndpoint.Port(rawValue: port)!
        self.ring = ring
    }

    var isOpen: Bool { listener != nil }

    func open() {
        guard listener == nil else { return }
        let parameters = NWParameters.tcp
        parameters.requiredLocalEndpoint = .hostPort(host: .ipv4(.loopback), port: port)
        guard let listener = try? NWListener(using: parameters) else { return }
        listener.newConnectionHandler = { [weak self] connection in self?.answer(connection) }
        listener.stateUpdateHandler = { [weak self, weak listener] state in
            // another program holds the address (the server starting): try again on the next tick
            if case .failed = state, let self, self.listener === listener {
                listener?.cancel()
                self.listener = nil
            }
        }
        listener.start(queue: .main)
        self.listener = listener
        since = Date()
    }

    func close() {
        listener?.cancel()
        listener = nil
    }

    private func answer(_ connection: NWConnection) {
        connection.start(queue: .main)
        connection.receive(minimumIncompleteLength: 1, maximumLength: 4096) { [weak self] data, _, _, _ in
            connection.cancel()
            let head = String(decoding: data ?? Data(), as: UTF8.self)
            guard let self, Self.fromExtension(head) else { return }
            let gap = Date().timeIntervalSince(self.since)
            self.since = Date()
            self.ring(gap)
        }
    }

    /// The camera extension's request (H264.swift; MJPEG.swift before it): a GET of a stream, sent to 127.0.0.1, with
    /// its User-Agent. A web page cannot send this: its Host would be another name, and its own User-Agent needs a
    /// preflight.
    static func fromExtension(_ head: String) -> Bool {
        let lines = head.components(separatedBy: "\r\n")
        guard let first = lines.first, first.hasPrefix("GET /stream.h264 ") || first.hasPrefix("GET /stream.mjpg ")
        else { return false }
        let fields = lines.dropFirst().map { $0.lowercased() }
        let host = fields.first { $0.hasPrefix("host:") }?.dropFirst(5).trimmingCharacters(in: .whitespaces) ?? ""
        return (host == "127.0.0.1" || host.hasPrefix("127.0.0.1:"))
            && fields.contains("user-agent: epm2mod camera extension")
    }
}

/// The webcam and the tethering run the menu shows and drives.
final class Webcam {
    /// A Stop or an error holds the next start until the extension's requests pause this long (s).
    static let holdGap: TimeInterval = 5
    /// A launch that shows no server in this time has failed (s): launch.sh's first start may download Python.
    static let launchLimit: TimeInterval = 300

    let folder: URL
    let launchScript: URL
    let session: URLSession
    var width: Int {
        didSet { sizeSent = false }
    }
    /// Flip the picture left to right (the server's Decoder.mirror), sent to each server.
    var mirror = false {
        didSet { mirrorSent = false }
    }
    /// Called on the main queue after each change of `menu`.
    var changed: () -> Void = {}
    private(set) var menu = MenuState(status: "Camera connected")
    /// The tethering run the server reports, one that is on its way, or the error of the last one.
    private(set) var tether: Run?
    /// The folder that gets the photos ("" before the first choice), and which files to copy: both, jpeg or raw.
    var tetherFolder = ""
    var tetherOnly = "both"
    /// This app's tethering calls: how many, and how many wait for their answer. What the server said before or during
    /// one is out of date.
    private var tetherCalls = 0
    private var tetherWaits = 0
    private(set) var server = Server.none
    private(set) var state: [String: Any]?
    private(set) var launches = 0
    private(set) var held = false
    private var doorbell: Doorbell!
    private var launchedAt: Date?
    private var pendingStart = false
    /// Stop was chosen while the server was on its way: sent once it runs.
    private var pendingStop = false
    private var sizeSent = false
    private var mirrorSent = false
    private var timer: Timer?
    private let usb: () -> Bool
    private var thermometer = Thermometer()

    private let isLaunch: (Int32) -> Bool

    init(
        folder: URL, launchScript: URL, width: Int, port: UInt16 = 8484, usb: @escaping () -> Bool = cameraOnUSB,
        isLaunch: @escaping (Int32) -> Bool = runsLaunchScript
    ) {
        self.folder = folder
        self.isLaunch = isLaunch
        self.launchScript = launchScript
        self.width = width
        self.usb = usb
        let configuration = URLSessionConfiguration.ephemeral
        configuration.timeoutIntervalForRequest = 5
        session = URLSession(configuration: configuration)
        doorbell = Doorbell(port: port) { [weak self] gap in self?.ring(gap) }
    }

    /// Start following the server, every second (a file read while none runs).
    func run() {
        tick()
        let timer = Timer(timeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
        RunLoop.main.add(timer, forMode: .common)  // also while the menu is open
        self.timer = timer
    }

    var listening: Bool { doorbell.isOpen }

    /// A video app opened EPM2Mod E-PM2 while no server runs; `gap`: seconds since the last request.
    private func ring(_ gap: TimeInterval) {
        if held && gap < Self.holdGap { return }
        held = false
        launch()
    }

    func tick() {
        let found = Server.find(in: folder, isLaunch: isLaunch)
        if found != server {
            if case .running = server, found == .none {
                // the server ended: after a Stop or an error, hold the next start until the video app closes
                let status = state?["status"] as? String
                if status == "error" { held = true } else { state = nil }
                if tether?.stopping == true {
                    tether = nil
                } else if tether?.going == true {
                    tether = Run(
                        status: "failed",
                        error: "EPM2Mod stopped unexpectedly: any photos you took since then are on the camera's card")
                }
            }
            server = found
            sizeSent = false
            mirrorSent = false
        }
        switch found {
        case .none:
            if let at = launchedAt, Date().timeIntervalSince(at) > Self.launchLimit { launchFailed() }
            if launchedAt == nil { doorbell.open() }
            update()
        case .starting:
            doorbell.close()
            update()
        case .running(let port, let token):
            doorbell.close()
            launchedAt = nil
            let asked = tetherCalls
            call(port: port, token: token, method: "GET", body: nil) { [weak self] answer in
                guard let self, let answer else { return }
                self.state = answer
                if asked == self.tetherCalls, self.tetherWaits == 0 {
                    self.follow((answer["tether"] as? [String: Any]).map { Run($0) })
                }
                let status = answer["status"] as? String ?? ""
                let busy = ["starting", "streaming", "waiting", "stopping"].contains(status)
                if self.pendingStop {
                    self.pendingStop = false
                    if busy { self.post(["action": "stop"]) }
                } else if self.pendingStart {
                    self.pendingStart = false
                    if !busy { self.post(["action": "start", "width": self.width]) }
                } else if !busy && !self.sizeSent && answer["width"] as? Int != self.width {
                    self.post(["action": "size", "width": self.width])
                }
                self.sizeSent = true
                if !self.mirrorSent && answer["mirror"] as? Bool != self.mirror {
                    self.post(["action": "mirror", "on": self.mirror])
                }
                self.mirrorSent = true
                self.update()
            }
        }
    }

    private func update() {
        var shown = state
        if server == .none, let kept = state, kept["status"] as? String == "error" {
            // a server that ended in an error: its problem stays, unless it was no camera and one is there now
            // once the error's cause is gone, it and its hold are forgotten: a video app still open starts again
            let words = problem(error: kept["error"] as? String ?? "", kind: kept["problem"] as? String ?? "")
            if words.status == noCamera && usb() {
                state = nil
                shown = nil
                held = false
            }
            // the battery comes out to charge, so the camera leaves USB: the low battery is then forgotten
            if words.status == batteryLow && !usb() {
                state = nil
                shown = nil
                held = false
            }
        } else if server == .none {
            shown = nil
        }
        var next = menuState(
            server: shown, tether: tether, cameraOnUSB: usb(), launching: launchedAt != nil || server == .starting)
        let running = ["starting", "streaming", "waiting"].contains(shown?["status"] as? String ?? "")
        next.temperature = thermometer.update(running ? shown?["celsius"] as? Double : nil)
        if next != menu {
            menu = next
            changed()
        }
    }

    /// Start the webcam: at once on a running server, else start one that then starts the session.
    func start() {
        held = false
        if case .running = server {
            state?["status"] = "starting"
            post(["action": "start", "width": width])
        } else {
            pendingStart = true
            launch()
        }
        update()
    }

    /// Stop the webcam; a video app that stays open does not start it again.
    func stop() {
        held = true
        pendingStart = false
        if case .running = server {
            post(["action": "stop"])
        } else if launchedAt != nil || server == .starting {
            pendingStop = true
        }
    }

    var tetherFolderThere: Bool {
        var isFolder: ObjCBool = false
        return FileManager.default.fileExists(atPath: tetherFolder, isDirectory: &isFolder) && isFolder.boolValue
    }

    /// Start tethering into the chosen folder; `choose` asks for one when there is none, or when it is gone.
    func startTethering(choose: () -> String?) {
        guard tether?.going != true, !menu.running else { return }
        if !tetherFolderThere {
            guard let picked = choose() else { return }
            tetherFolder = picked
        }
        tether = Run(status: "starting")
        if case .running = server { postStart() } else { launch(tethering: true) }
        update()
    }

    /// Stop tethering, also while the server is on its way or the camera is disconnected.
    func stopTethering() {
        guard tether?.going == true else { return }
        tether?.stopping = true
        if case .running = server { postTether("stop") }
        update()
    }

    /// Take a photo with the camera in live view.
    func shoot() { postTether("shoot") }

    /// The user has read why tethering stopped.
    func dismissTether() {
        guard tether?.failed == true else { return }
        tether = nil
        postTether("stop")
        update()
    }

    /// The server's answer about the run, each second.
    private func follow(_ answer: Run?) {
        let run = answer?.status == "stopped" ? nil : answer
        if let mine = tether, mine.status == "starting" {
            if mine.stopping {
                // Stop was chosen while the server was on its way
                tether = run
                if run?.going == true {
                    tether?.stopping = true
                    postTether("stop")
                }
                return
            }
            // another start of EPM2Mod came first, and its server knows nothing of the run
            if run == nil {
                postStart()
                return
            }
        }
        tether = run
    }

    private func postStart() { postTether("start", ["folder": tetherFolder, "only": tetherOnly]) }

    private func postTether(_ action: String, _ body: [String: Any] = [:]) {
        guard case .running(let port, let token) = server else { return }
        tetherCalls += 1
        tetherWaits += 1
        let mine = tetherCalls
        call(port: port, token: token, method: "POST", path: "tether/\(action)", body: body) { [weak self] answer in
            guard let self else { return }
            self.tetherWaits -= 1
            guard mine == self.tetherCalls else { return }
            if action != "stop", let answer {
                if answer["status"] != nil {
                    self.tether = Run(answer)
                } else if action == "start" {
                    self.tether = Run(status: "failed", error: answer["error"] as? String ?? "")
                }
            }
            self.update()
        }
    }

    private func launch(tethering: Bool = false) {
        guard launchedAt == nil, server == .none else { return }
        doorbell.close()
        state = nil
        launchedAt = Date()
        launches += 1
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = [launchScript.path, "--background", "--width", String(width)] + (mirror ? ["--mirror"] : [])
            + (tethering ? ["--tether", tetherFolder, "--only", tetherOnly] : [])
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        // launch.sh runs the server: an exit before the server wrote its address means none comes
        process.terminationHandler = { [weak self] ended in
            guard ended.terminationStatus != 0 else { return }
            DispatchQueue.main.async {
                guard let self, self.launchedAt != nil || self.server == .starting else { return }
                self.launchFailed()
            }
        }
        do {
            try process.run()
        } catch {
            launchFailed()
            return
        }
        update()
    }

    /// The launch script failed: the menu says so at once, not after `launchLimit`.
    func launchFailed() {
        held = true
        launchedAt = nil
        pendingStart = false
        pendingStop = false
        if tether?.status == "starting" {
            tether = tether?.stopping == true
                ? nil : Run(status: "failed", error: "EPM2Mod did not start: select Open EPM2Mod… for help")
            state = nil
            update()
            return
        }
        state = ["status": "error", "error": "Unable to start the webcam: open EPM2Mod for help", "problem": ""]
        update()
    }

    private func post(_ body: [String: Any]) {
        guard case .running(let port, let token) = server else { return }
        call(port: port, token: token, method: "POST", body: body) { [weak self] answer in
            if let answer { self?.state = answer }
            self?.update()
        }
    }

    /// One call to the server's API; `done` gets its JSON on the main queue, or nil.
    private func call(
        port: Int, token: String, method: String, path: String = "webcam", body: [String: Any]?, done: @escaping ([String: Any]?) -> Void
    ) {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/api/\(path)")!)
        request.httpMethod = method
        request.setValue(token, forHTTPHeaderField: "X-EPM2-Token")
        // the menu bar app's calls do not keep a server alive as a page does (serve.MENUBAR_HEADER)
        request.setValue("menubar", forHTTPHeaderField: "X-EPM2-Client")
        if let body {
            request.setValue("application/json", forHTTPHeaderField: "Content-Type")
            request.httpBody = try? JSONSerialization.data(withJSONObject: body)
        }
        session.dataTask(with: request) { data, _, _ in
            let answer = data.flatMap { try? JSONSerialization.jsonObject(with: $0) as? [String: Any] }
            DispatchQueue.main.async { done(answer) }
        }.resume()
    }
}

/// The menu's live picture: reads the server's stream as a preview (`?preview`: the server neither starts nor keeps a
/// session for it) and hands on at most `fps` JPEGs a second on the main queue, until `stop`. The stream is already
/// mirrored when Mirror is on.
final class Preview {
    let port: NWEndpoint.Port
    let fps: Double
    let onFrame: (Data) -> Void
    // The menu and all connection callbacks share the main serial queue.
    private var connection: NWConnection?
    private var parser = MultipartParser()
    private var last = Date.distantPast
    /// Frames handed on since the last start (read on the main queue).
    private(set) var frames = 0

    init(port: UInt16 = 8484, fps: Double = 5, onFrame: @escaping (Data) -> Void) {
        self.port = NWEndpoint.Port(rawValue: port)!
        self.fps = fps
        self.onFrame = onFrame
    }

    var reading: Bool { connection != nil }

    func start() {
        dispatchPrecondition(condition: .onQueue(.main))
        guard connection == nil else { return }
        frames = 0
        last = .distantPast
        parser = MultipartParser()
        let c = NWConnection(host: "127.0.0.1", port: port, using: .tcp)
        connection = c
        c.stateUpdateHandler = { [weak self, weak c] state in
            guard let self, let c, self.connection === c else { return }
            switch state {
            case .ready: break
            case .failed, .cancelled, .waiting: self.stop(); return
            default: return
            }
            let request = "GET /stream.mjpg?preview HTTP/1.0\r\nHost: 127.0.0.1\r\nUser-Agent: EPM2Mod menu bar\r\n\r\n"
            c.send(content: Data(request.utf8), completion: .contentProcessed { [weak self, weak c] error in
                guard let self, let c, self.connection === c else { return }
                if error != nil { self.stop() } else { self.receive(c) }
            })
        }
        c.start(queue: .main)
    }

    func stop() {
        dispatchPrecondition(condition: .onQueue(.main))
        connection?.stateUpdateHandler = nil
        connection?.cancel()
        connection = nil
    }

    /// Read while the picture goes out and the menu is open, also when the picture starts with the menu already open.
    func follow(live: Bool, menuOpen: Bool) {
        if live && menuOpen { start() } else { stop() }
    }

    private func receive(_ c: NWConnection) {
        c.receive(minimumIncompleteLength: 1, maximumLength: 1 << 20) { [weak self] data, _, done, error in
            guard let self, self.connection === c else { return }
            guard !done, error == nil, let parts = try? self.parser.feed(data ?? Data()) else {
                self.stop()
                return
            }
            // only the newest whole frame, and only `fps` of them a second: the rest are dropped unread
            if let jpeg = parts.last, Date().timeIntervalSince(self.last) >= 1 / self.fps {
                self.last = Date()
                self.frames += 1
                self.onFrame(jpeg)
            }
            if self.connection === c { self.receive(c) }
        }
    }
}
