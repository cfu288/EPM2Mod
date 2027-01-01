// EPM2Mod Webcam: the menu bar app inside EPM2Mod.app (Contents/Library/LoginItems), a login item once the webcam is
// set up. Its menu (menuItems in Webcam.swift): the status and what to do, the webcam, tethering, Start at Login, Open
// EPM2Mod… and Quit. The webcam and tethering themselves are in Webcam.swift; TetherWindow.swift is the small window.
// While the picture goes out and the menu is open, a small live picture tops the menu (Preview).
//   EPM2Mod Webcam --menu-shot FILE STATE   (checks) open the menu, and the small window if there is one, for STATE,
//       capture the screen into FILE with screencapture (after EPM2MOD_SHOT_WAIT s, default 2), and quit. STATE is
//       JSON: the server's answer (GET /api/webcam) under "server", and "usb", "folder" (a name) and "folderThere"
import AppKit
import ImageIO

final class MenuBar: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let webcam: Webcam
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let menu = NSMenu()
    /// EPM2Mod.app around this app; its program switches the login item (EPM2Mod menubar login on|off|status).
    let mainApp: URL
    /// A fixed state and the file for its screen capture (--menu-shot).
    var shot: (state: MenuState, file: String, folder: String, folderThere: Bool)?
    /// The small window of tethering.
    lazy var window = TetherWindow { [weak self] id in self?.choose(id) }
    /// The version of the app that an update may have put at this app's place, at the last look.
    var versionSeen: String?
    /// Quit was chosen during tethering: the app ends once tethering has stopped, or at this time.
    var quitBy: Date?
    /// The login item is on (`EPM2Mod menubar status`).
    var login = false
    /// The menu is open.
    var open = false
    /// The live picture at the top of the menu, read only while the menu is open.
    let picture = NSImageView(frame: NSRect(x: 14, y: 6, width: 240, height: 135))
    lazy var preview = Preview { [weak self] jpeg in
        // decoded at thumbnail size: the stream's frames are 1920 wide
        let options = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceThumbnailMaxPixelSize: 720]
        guard let source = CGImageSourceCreateWithData(jpeg as CFData, nil),
            let image = CGImageSourceCreateThumbnailAtIndex(source, 0, options as CFDictionary)
        else { return }
        self?.picture.image = NSImage(cgImage: image, size: .zero)
    }

    var shown: MenuState { shot?.state ?? webcam.menu }

    init(webcam: Webcam, mainApp: URL) {
        self.webcam = webcam
        self.mainApp = mainApp
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        menu.delegate = self
        menu.autoenablesItems = false
        item.menu = menu
        webcam.changed = { [weak self] in self?.redraw() }
        window.atLeft = shot != nil
        redraw()
        if let shot {
            login = true
            // the menu blocks this thread while open: the capture and the quit come from another process
            let me = ProcessInfo.processInfo.processIdentifier
            let capture = Process()
            capture.executableURL = URL(fileURLWithPath: "/bin/sh")
            let wait = ProcessInfo.processInfo.environment["EPM2MOD_SHOT_WAIT"] ?? "2"
            capture.arguments = ["-c", "sleep \(wait); /usr/sbin/screencapture -x \"$0\"; kill \(me)", shot.file]
            try? capture.run()
            // from a timer, not a main-queue block: the open menu's loop must still run main-queue blocks (Preview)
            Timer.scheduledTimer(withTimeInterval: 0.5, repeats: false) { _ in self.item.button?.performClick(nil) }
            return
        }
        refreshLogin()
        webcam.run()
        webcam.changed = { [weak self] in
            guard let self else { return }
            self.redraw()
            // the picture started or stopped going out while the menu is open
            self.preview.follow(live: self.shown.live, menuOpen: self.open)
            if self.quitBy != nil, self.webcam.tether?.going != true { self.quitNow() }
        }
        let look = Timer(timeInterval: 10, repeats: true) { [weak self] _ in self?.restartAfterUpdate() }
        RunLoop.main.add(look, forMode: .common)
    }

    /// Quit during tethering: stop it first, after the files that are being copied, so the camera is free.
    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard webcam.tether?.going == true else { return .terminateNow }
        quitBy = Date().addingTimeInterval(30)
        webcam.stopTethering()
        // the server ends the run by itself after a stop, so a copy that takes longer goes on without the menu
        let limit = Timer(timeInterval: 30, repeats: false) { [weak self] _ in self?.quitNow() }
        RunLoop.main.add(limit, forMode: .common)
        return .terminateLater
    }

    private func quitNow() {
        guard quitBy != nil else { return }
        quitBy = nil
        NSApp.reply(toApplicationShouldTerminate: true)
    }

    /// An update replaced EPM2Mod.app around this app: start the new one, once nothing uses the camera.
    private func restartAfterUpdate() {
        let info = NSDictionary(contentsOf: here.appendingPathComponent("Contents/Info.plist"))
        let disk = info?["CFBundleVersion"] as? String
        let own = Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? ""
        defer { versionSeen = disk }
        guard replaced(own: own, disk: disk, before: versionSeen), !open, !webcam.menu.running, webcam.tether == nil
        else { return }
        // the new app quits while this one holds the lock, so it opens after this one has ended
        let me = ProcessInfo.processInfo.processIdentifier
        let next = Process()
        next.executableURL = URL(fileURLWithPath: "/bin/sh")
        next.arguments = ["-c", "while kill -0 \(me) 2>/dev/null; do sleep 0.2; done; exec /usr/bin/open \"$0\"", here.path]
        guard (try? next.run()) != nil else { return }
        NSApp.terminate(nil)
    }

    func menuNeedsUpdate(_ menu: NSMenu) { build() }

    // opening the menu never starts the camera: the preview reads only a picture that already goes out
    func menuWillOpen(_ menu: NSMenu) {
        open = true
        // Start at Login may have changed in System Settings
        if shot == nil { refreshLogin() }
        preview.follow(live: shown.live, menuOpen: true)
    }

    func menuDidClose(_ menu: NSMenu) {
        open = false
        preview.stop()
        picture.image = nil
    }

    func redraw() {
        var symbol = shown.live ? "video.fill" : "video"
        if !shown.running, let run = shown.tether, !run.stopping {
            if run.status == "connected" { symbol = "camera.fill" }
            if run.failed || run.status == "reconnecting" { symbol = "exclamationmark.triangle" }
        }
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "EPM2Mod: \(shown.status)")
        image?.isTemplate = true
        item.button?.image = image
        item.button?.toolTip = "EPM2Mod: \(shown.status)"
        window.show(notice(shown.tether))
        if menu.numberOfItems > 0 { build() }
    }

    /// The ids of the rows in the menu.
    var built: [String] = []

    func build() {
        let rows = menuItems(
            shown, width: webcam.width, mirror: webcam.mirror, login: login, folder: shot?.folder ?? webcam.tetherFolder,
            folderThere: shot?.folderThere ?? webcam.tetherFolderThere, only: shown.tether?.going == true
                ? shown.tether?.only ?? webcam.tetherOnly : webcam.tetherOnly)
        if open, rows.map(\.id) == built {
            // new words in an open menu: the row under the pointer stays
            for (row, entry) in zip(rows, menu.items) { fill(entry, row) }
            fitPicture()
            return
        }
        built = rows.map(\.id)
        menu.removeAllItems()
        for row in rows { menu.addItem(entry(row)) }
        fitPicture()
    }

    /// Make the live picture as wide as the menu, which grows with its longest row.
    private func fitPicture() {
        guard let frame = picture.superview, frame === menu.items.first?.view else { return }
        frame.setFrameSize(NSSize(width: 268, height: 147))  // else the menu never gets narrower again
        let width = max(268, menu.size.width)
        frame.setFrameSize(NSSize(width: width, height: (width - 28) * 9 / 16 + 12))
        picture.frame = frame.bounds.insetBy(dx: 14, dy: 6)
    }

    private func entry(_ row: Item) -> NSMenuItem {
        if row.id == "-" { return .separator() }
        if row.id == "preview" {
            let entry = NSMenuItem()
            let frame = NSView(frame: NSRect(x: 0, y: 0, width: 268, height: 147))
            picture.imageScaling = .scaleProportionallyUpOrDown
            picture.setAccessibilityLabel("What the camera sees")
            if picture.superview !== frame { frame.addSubview(picture) }
            entry.view = frame
            return entry
        }
        let entry = NSMenuItem(title: row.title, action: nil, keyEquivalent: row.id == "quit" ? "q" : "")
        entry.representedObject = row.id
        if !row.children.isEmpty {
            let children = NSMenu()
            children.autoenablesItems = false
            row.children.forEach { children.addItem(self.entry($0)) }
            entry.submenu = children
        } else if !row.id.isEmpty, row.id != "header" {
            entry.target = self
            entry.action = #selector(act(_:))
        }
        fill(entry, row)
        return entry
    }

    /// Put a row's words and marks into its menu entry.
    private func fill(_ entry: NSMenuItem, _ row: Item) {
        if row.id == "-" || row.id == "preview" { return }
        entry.title = row.title
        entry.isEnabled = row.enabled
        if row.id == "header" {
            entry.attributedTitle = NSAttributedString(
                string: row.title, attributes: [.font: NSFont.menuFont(ofSize: NSFont.smallSystemFontSize).bold])
            return
        }
        entry.state = row.checked ? .on : .off
        if row.id.isEmpty, row.title == shown.status {
            entry.attributedTitle = NSAttributedString(
                string: row.title, attributes: [.font: NSFont.menuFont(ofSize: 0).bold])
        } else {
            entry.attributedTitle = nil
        }
        for (child, item) in zip(row.children, entry.submenu?.items ?? []) { fill(item, child) }
    }

    @objc func act(_ sender: NSMenuItem) {
        if let id = sender.representedObject as? String { choose(id) }
    }

    /// Do what a row of the menu or a button of the small window says, by its id.
    func choose(_ id: String) {
        guard shot == nil else { return }
        switch id {
        case "start": webcam.start()
        case "stop": webcam.stop()
        case "tether-start":
            webcam.startTethering(choose: chooseFolder)
            UserDefaults.standard.set(webcam.tetherFolder, forKey: "tetherFolder")
        case "tether-stop": webcam.stopTethering()
        case "ok": webcam.dismissTether()
        case "shoot": webcam.shoot()
        case "folder":
            guard let picked = chooseFolder() else { return }
            webcam.tetherFolder = picked
            UserDefaults.standard.set(picked, forKey: "tetherFolder")
        case "reveal": NSWorkspace.shared.open(URL(fileURLWithPath: webcam.tetherFolder, isDirectory: true))
        case "mirror":
            webcam.mirror.toggle()
            UserDefaults.standard.set(webcam.mirror, forKey: "mirror")
        case "login":
            program(["menubar", "login", login ? "off" : "on"])
            refreshLogin()
        case "copy":
            NSPasteboard.general.clearContents()
            NSPasteboard.general.setString(streamAddress, forType: .string)
        case "open":
            NSWorkspace.shared.openApplication(at: mainApp, configuration: NSWorkspace.OpenConfiguration())
        case "quit": NSApp.terminate(nil)
        default:
            if id.hasPrefix("size:"), let width = Int(id.dropFirst(5)) {
                webcam.width = width
                UserDefaults.standard.set(width, forKey: "width")
            }
            if id.hasPrefix("only:") {
                webcam.tetherOnly = String(id.dropFirst(5))
                UserDefaults.standard.set(webcam.tetherOnly, forKey: "tetherOnly")
            }
        }
    }

    /// The folder picked in the macOS dialog, or nil.
    func chooseFolder() -> String? {
        let dialog = NSOpenPanel()
        dialog.canChooseFiles = false
        dialog.canChooseDirectories = true
        dialog.canCreateDirectories = true
        dialog.prompt = "Choose"
        dialog.message = "Choose the folder for your photos."
        if webcam.tetherFolderThere { dialog.directoryURL = URL(fileURLWithPath: webcam.tetherFolder) }
        NSApp.activate(ignoringOtherApps: true)
        return dialog.runModal() == .OK ? dialog.url?.path : nil
    }

    /// Run EPM2Mod.app's program; its output.
    @discardableResult
    func program(_ arguments: [String]) -> String {
        let process = Process()
        process.executableURL = mainApp.appendingPathComponent("Contents/MacOS/EPM2Mod")
        process.arguments = arguments
        let pipe = Pipe()
        process.standardOutput = pipe
        process.standardError = FileHandle.nullDevice
        guard (try? process.run()) != nil else { return "" }
        let data = pipe.fileHandleForReading.readDataToEndOfFile()
        process.waitUntilExit()
        return String(decoding: data, as: UTF8.self)
    }

    func refreshLogin() {
        login = program(["menubar", "status"]).trimmingCharacters(in: .whitespacesAndNewlines) == "on"
    }
}

extension NSFont {
    var bold: NSFont { NSFontManager.shared.convert(self, toHaveTrait: .boldFontMask) }
}

// Contents/Library/LoginItems/EPM2Mod Webcam.app → EPM2Mod.app
let here = Bundle.main.bundleURL
let mainApp = here.deletingLastPathComponent().deletingLastPathComponent().deletingLastPathComponent()
    .deletingLastPathComponent()
let environment = ProcessInfo.processInfo.environment
let folder = environment["EPM2MOD_SUPPORT"].map { URL(fileURLWithPath: $0) }
    ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/EPM2Mod")
// One menu bar app: a second start quits. A lock, not the list of running apps: `menubar on` starts the login item
// and `open` in the same second, and both saw no other app in that list (two icons, 2026-12-22).
try? FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
let lock = open(folder.appendingPathComponent("menubar.lock").path, O_CREAT | O_RDWR | O_CLOEXEC, 0o644)
if !CommandLine.arguments.contains("--menu-shot"), lock < 0 || flock(lock, LOCK_EX | LOCK_NB) != 0 {
    exit(0)
}
let script = environment["EPM2MOD_LAUNCH"].map { URL(fileURLWithPath: $0) }
    ?? mainApp.appendingPathComponent("Contents/Resources/launch.sh")
let saved = UserDefaults.standard.integer(forKey: "width")
let webcam = Webcam(
    folder: folder, launchScript: script, width: sizes.contains { $0.width == saved } ? saved : 1920)
webcam.mirror = UserDefaults.standard.bool(forKey: "mirror")
webcam.tetherFolder = UserDefaults.standard.string(forKey: "tetherFolder") ?? ""
if let only = UserDefaults.standard.string(forKey: "tetherOnly"), kinds.contains(where: { $0.only == only }) {
    webcam.tetherOnly = only
}

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let bar = MenuBar(webcam: webcam, mainApp: mainApp)
let args = CommandLine.arguments
if args.count == 4, args[1] == "--menu-shot",
    let json = try? JSONSerialization.jsonObject(with: Data(args[3].utf8)) as? [String: Any]
{
    let server = json["server"] as? [String: Any]
    let run = (server?["tether"] as? [String: Any]).map { Run($0) }
    var state = menuState(
        server: server, tether: run, cameraOnUSB: json["usb"] as? Bool ?? true, launching: false)
    if state.live, let celsius = server?["celsius"] as? Double {
        var thermometer = Thermometer()
        state.temperature = thermometer.update(celsius)
    }
    bar.shot = (state, args[2], json["folder"] as? String ?? "", json["folderThere"] as? Bool ?? true)
}
app.delegate = bar
app.run()
