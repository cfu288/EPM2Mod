// The menu bar app's webcam, without its menu (menubar/main.swift has the menu; checks/menubar tests this file).
// No EPM2Mod server runs while the webcam is idle: this listens on 127.0.0.1:8484, where the camera extension
// connects each second while a video app uses EPM2Mod E-PM2. Its request starts the server (launch.sh --background),
// which then serves the stream, starts the session by itself and stops it 10 s after the last video app closes; the
// server ends 30 s later. A Stop or an error holds the next start until the video app closes (a gap of HOLD_GAP s in
// the extension's requests), so the camera is not opened again in a loop.
// experiments/2026-12-16-menubar/DESIGN.md.
import Foundation
import IOKit
import Network

/// What the menu shows.
struct MenuState: Equatable {
    /// The first line: Live, Stopped, No camera, or a problem in a few words.
    var status: String
    /// What to do, under it; "" for none.
    var hint: String = ""
    /// A session runs or is on its way: the menu offers Stop and the size is fixed.
    var running: Bool = false
    /// The picture goes out: the icon is filled.
    var live: Bool = false
}

let noCameraHint = "Switch it off, plug it in, switch it on, choose MTP"
/// The stream's address for streaming apps (the server's stream, camwebcam.serve).
let streamAddress = "http://127.0.0.1:8484/stream.mjpg"
let sizes: [(width: Int, title: String)] = [
    (1920, "Full HD (1920 × 1080)"), (1280, "HD (1280 × 720)"), (640, "Small (640 × 360)"),
]

/// One row of the menu: `id` names its action ("" for a line of text, "-" for a separator).
struct Item: Equatable {
    var title: String
    var id: String
    var enabled = true
    var checked = false
    var children: [Item] = []
}

/// The menu's rows for a state and the settings: the status and its hint, Start or Stop, the settings, Open EPM2Mod…
/// and Quit.
func menuItems(_ state: MenuState, width: Int, mirror: Bool, login: Bool) -> [Item] {
    var items = [Item(title: state.status, id: "", enabled: false)]
    if !state.hint.isEmpty { items.append(Item(title: state.hint, id: "", enabled: false)) }
    items.append(Item(title: "-", id: "-"))
    items.append(Item(title: state.running ? "Stop" : "Start", id: state.running ? "stop" : "start"))
    items.append(Item(title: "-", id: "-"))
    items.append(
        Item(
            title: "Picture Size", id: "size",
            children: sizes.map {
                Item(title: $0.title, id: "size:\($0.width)", enabled: !state.running, checked: $0.width == width)
            }))
    items.append(Item(title: "Mirror", id: "mirror", checked: mirror))
    items.append(Item(title: "Start at Login", id: "login", checked: login))
    items.append(Item(title: "Copy Stream Address", id: "copy"))
    items.append(Item(title: "-", id: "-"))
    items.append(Item(title: "Open EPM2Mod…", id: "open"))
    items.append(Item(title: "Quit", id: "quit"))
    return items
}

/// The menu for a server's state (`GET /api/webcam`), or for none (`server` nil). `cameraOnUSB`: macOS lists an
/// E-PM2 in USB mode MTP. `launching`: a server is on its way.
func menuState(server: [String: Any]?, cameraOnUSB: Bool, launching: Bool) -> MenuState {
    let status = server?["status"] as? String ?? ""
    if launching && !["starting", "streaming", "waiting", "stopping"].contains(status) {
        return MenuState(status: "Connecting…", running: true)
    }
    switch status {
    case "starting":
        return MenuState(status: "Connecting…", running: true)
    case "streaming":
        if server?["paused"] as? Bool == true {
            return MenuState(status: "Paused: saving a photo", running: true, live: true)
        }
        if server?["warning"] as? Bool == true {
            return MenuState(status: "Live: camera warm", hint: "Move it somewhere cooler", running: true, live: true)
        }
        return MenuState(status: "Live", running: true, live: true)
    case "waiting":
        return MenuState(status: "No camera", hint: "Check its cable and battery", running: true)
    case "stopping":
        return MenuState(status: "Stopping…", running: true)
    case "error":
        return problem(
            error: server?["error"] as? String ?? "", kind: server?["problem"] as? String ?? "")
    default:
        return cameraOnUSB
            ? MenuState(status: "Stopped", hint: "Starts when a video app uses EPM2Mod E-PM2")
            : MenuState(status: "No camera", hint: noCameraHint)
    }
}

/// A session's error in a few words, and what to do.
func problem(error: String, kind: String) -> MenuState {
    let text = error.lowercased()
    if kind == "firmware" { return MenuState(status: "Needs webcam firmware", hint: "Open EPM2Mod… to install it") }
    if kind == "heat" { return MenuState(status: "Camera too warm", hint: "Let it cool, then choose Start") }
    if text.contains("no olympus camera") || text.contains("camera left") {
        return MenuState(status: "No camera", hint: noCameraHint)
    }
    if text.hasPrefix("battery low") { return MenuState(status: "Battery low", hint: "Charge it in its charger, then choose Start") }
    if text.contains("webcam's address") {
        return MenuState(status: "Another program uses the webcam", hint: "Quit it, then choose Start")
    }
    // the server's sentence is "cause: what to do": the cause, without the camera's values in brackets
    var cause = String(error.split(separator: ":", maxSplits: 1).first ?? "Problem")
    if let bracket = cause.firstIndex(of: "(") { cause = String(cause[..<bracket]) }
    cause = cause.trimmingCharacters(in: .whitespaces)
    if cause.count > 40 { cause = String(cause.prefix(39)) + "…" }
    return MenuState(status: cause.prefix(1).uppercased() + cause.dropFirst(), hint: "Open EPM2Mod… for help")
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

    static func find(in folder: URL) -> Server {
        guard let text = try? String(contentsOf: folder.appendingPathComponent("server.pid"), encoding: .utf8),
            let pid = Int32(text.trimmingCharacters(in: .whitespacesAndNewlines)), pid > 0,
            kill(pid, 0) == 0 || errno == EPERM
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

    /// The camera extension's request (MJPEG.swift): a GET of the stream, sent to 127.0.0.1, with its User-Agent. A
    /// web page cannot send this: its Host would be another name, and its own User-Agent needs a preflight.
    static func fromExtension(_ head: String) -> Bool {
        let lines = head.components(separatedBy: "\r\n")
        guard lines.first?.hasPrefix("GET /stream.mjpg ") == true else { return false }
        let fields = lines.dropFirst().map { $0.lowercased() }
        let host = fields.first { $0.hasPrefix("host:") }?.dropFirst(5).trimmingCharacters(in: .whitespaces) ?? ""
        return (host == "127.0.0.1" || host.hasPrefix("127.0.0.1:"))
            && fields.contains("user-agent: epm2mod camera extension")
    }
}

/// The webcam the menu shows and drives.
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
    private(set) var menu = MenuState(status: "Stopped")
    private(set) var server = Server.none
    private(set) var state: [String: Any]?
    private(set) var launches = 0
    private(set) var held = false
    private var doorbell: Doorbell!
    private var launchedAt: Date?
    private var pendingStart = false
    private var sizeSent = false
    private var mirrorSent = false
    private var timer: Timer?
    private let usb: () -> Bool

    init(folder: URL, launchScript: URL, width: Int, port: UInt16 = 8484, usb: @escaping () -> Bool = cameraOnUSB) {
        self.folder = folder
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
        timer = Timer.scheduledTimer(withTimeInterval: 1, repeats: true) { [weak self] _ in self?.tick() }
    }

    var listening: Bool { doorbell.isOpen }

    /// A video app opened EPM2Mod E-PM2 while no server runs; `gap`: seconds since the last request.
    private func ring(_ gap: TimeInterval) {
        if held && gap < Self.holdGap { return }
        held = false
        launch()
    }

    func tick() {
        let found = Server.find(in: folder)
        if found != server {
            if case .running = server, found == .none {
                // the server ended: after a Stop or an error, hold the next start until the video app closes
                let status = state?["status"] as? String
                if status == "error" { held = true } else { state = nil }
            }
            server = found
            sizeSent = false
            mirrorSent = false
        }
        switch found {
        case .none:
            if let at = launchedAt, Date().timeIntervalSince(at) > Self.launchLimit { launchedAt = nil }
            if launchedAt == nil { doorbell.open() }
            update()
        case .starting:
            doorbell.close()
            update()
        case .running(let port, let token):
            doorbell.close()
            launchedAt = nil
            call(port: port, token: token, method: "GET", body: nil) { [weak self] answer in
                guard let self, let answer else { return }
                self.state = answer
                let status = answer["status"] as? String ?? ""
                let busy = ["starting", "streaming", "waiting", "stopping"].contains(status)
                if self.pendingStart {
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
            let words = problem(error: kept["error"] as? String ?? "", kind: kept["problem"] as? String ?? "")
            if words.status == "No camera" && usb() { shown = nil }
        } else if server == .none {
            shown = nil
        }
        let next = menuState(server: shown, cameraOnUSB: usb(), launching: launchedAt != nil || server == .starting)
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
        post(["action": "stop"])
    }

    private func launch() {
        guard launchedAt == nil, server == .none else { return }
        doorbell.close()
        state = nil
        launchedAt = Date()
        launches += 1
        let process = Process()
        process.executableURL = URL(fileURLWithPath: "/bin/sh")
        process.arguments = [launchScript.path, "--background", "--width", String(width)] + (mirror ? ["--mirror"] : [])
        process.standardOutput = FileHandle.nullDevice
        process.standardError = FileHandle.nullDevice
        do {
            try process.run()
        } catch {
            launchedAt = nil
        }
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
        port: Int, token: String, method: String, body: [String: Any]?, done: @escaping ([String: Any]?) -> Void
    ) {
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/api/webcam")!)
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
