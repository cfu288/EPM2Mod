// EPM2Mod Webcam: the menu bar app inside EPM2Mod.app (Contents/Library/LoginItems), a login item once the webcam is
// set up. Its menu (menuItems in Webcam.swift): the status and what to do, Start or Stop, Picture Size, Mirror, Start
// at Login, Copy Stream Address, Open EPM2Mod… and Quit. The webcam itself is Webcam.swift.
// While the picture goes out and the menu is open, a small live picture tops the menu (Preview).
//   EPM2Mod Webcam --menu-shot FILE STATUS HINT RUNNING [TEMPERATURE]   (checks) open the menu with this state,
//       capture the screen into FILE with screencapture (after EPM2MOD_SHOT_WAIT s, default 2), and quit
import AppKit
import ImageIO

final class MenuBar: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let webcam: Webcam
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let menu = NSMenu()
    /// EPM2Mod.app around this app; its program switches the login item (EPM2Mod menubar login on|off|status).
    let mainApp: URL
    /// A fixed state and the file for its screen capture (--menu-shot).
    var shot: (state: MenuState, file: String)?
    /// The login item is on (`EPM2Mod menubar status`).
    var login = false
    /// The menu is open.
    var open = false
    /// The live picture at the top of the menu, read only while the menu is open.
    let picture = NSImageView(frame: NSRect(x: 14, y: 6, width: 240, height: 135))
    lazy var preview = Preview { [weak self] jpeg in
        // decoded at thumbnail size: the stream's frames are 1920 wide
        let options = [kCGImageSourceCreateThumbnailFromImageAlways: true, kCGImageSourceThumbnailMaxPixelSize: 480]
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
        }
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
        let symbol = shown.live ? "video.fill" : "video"
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "EPM2Mod webcam: \(shown.status)")
        image?.isTemplate = true
        item.button?.image = image
        item.button?.toolTip = "EPM2Mod webcam: \(shown.status)"
        if menu.numberOfItems > 0 { build() }
    }

    func build() {
        menu.removeAllItems()
        for row in menuItems(shown, width: webcam.width, mirror: webcam.mirror, login: login) {
            menu.addItem(entry(row))
        }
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
        entry.isEnabled = row.enabled
        entry.state = row.checked ? .on : .off
        entry.representedObject = row.id
        if row.id.isEmpty, row.title == shown.status {
            entry.attributedTitle = NSAttributedString(
                string: row.title, attributes: [.font: NSFont.menuFont(ofSize: 0).bold])
        }
        if !row.children.isEmpty {
            let children = NSMenu()
            children.autoenablesItems = false
            row.children.forEach { children.addItem(self.entry($0)) }
            entry.submenu = children
        } else if !row.id.isEmpty {
            entry.target = self
            entry.action = #selector(act(_:))
        }
        return entry
    }

    @objc func act(_ sender: NSMenuItem) {
        guard let id = sender.representedObject as? String else { return }
        switch id {
        case "start": webcam.start()
        case "stop": webcam.stop()
        case "mirror":
            webcam.mirror.toggle()
            UserDefaults.standard.set(webcam.mirror, forKey: "mirror")
        case "login":
            program(["menubar", "login", login ? "off" : "on"])
            refreshLogin()
        case "screen": webcam.screenOn()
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
        }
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

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let bar = MenuBar(webcam: webcam, mainApp: mainApp)
let args = CommandLine.arguments
if args.count >= 6, args[1] == "--menu-shot" {
    var state = MenuState(status: args[3], hint: args[4], running: args[5] == "running", live: args[3].hasPrefix("Live"))
    state.temperature = args.count > 6 ? args[6] : ""
    bar.shot = (state, args[2])
}
app.delegate = bar
app.run()
