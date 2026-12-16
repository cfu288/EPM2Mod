// EPM2Mod Webcam: the menu bar app inside EPM2Mod.app (Contents/Library/LoginItems), a login item once the webcam is
// set up. Its menu: the status and what to do, Start or Stop, the picture size, Open EPM2Mod… and Quit. The webcam
// itself is Webcam.swift.
//   EPM2Mod Webcam --menu-shot FILE STATUS HINT RUNNING   (checks) open the menu with this state, capture the screen
//                                                        into FILE with screencapture, and quit
import AppKit

let sizes: [(width: Int, title: String)] = [
    (1920, "Full HD (1920 × 1080)"), (1280, "HD (1280 × 720)"), (640, "Small (640 × 360)"),
]

final class MenuBar: NSObject, NSApplicationDelegate, NSMenuDelegate {
    let webcam: Webcam
    let item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
    let menu = NSMenu()
    /// EPM2Mod.app around this app.
    let mainApp: URL
    /// A fixed state and the file for its screen capture (--menu-shot).
    var shot: (state: MenuState, file: String)?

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
            // the menu blocks this thread while open: the capture and the quit come from another process
            let me = ProcessInfo.processInfo.processIdentifier
            let capture = Process()
            capture.executableURL = URL(fileURLWithPath: "/bin/sh")
            capture.arguments = ["-c", "sleep 2; /usr/sbin/screencapture -x \"$0\"; kill \(me)", shot.file]
            try? capture.run()
            DispatchQueue.main.asyncAfter(deadline: .now() + 0.5) { self.item.button?.performClick(nil) }
            return
        }
        webcam.run()
    }

    func menuNeedsUpdate(_ menu: NSMenu) { build() }

    func redraw() {
        let symbol = shown.live ? "video.fill" : "video"
        let image = NSImage(systemSymbolName: symbol, accessibilityDescription: "EPM2Mod webcam: \(shown.status)")
        image?.isTemplate = true
        item.button?.image = image
        item.button?.toolTip = "EPM2Mod webcam: \(shown.status)"
        if menu.numberOfItems > 0 { build() }
    }

    func build() {
        let state = shown
        menu.removeAllItems()
        let status = NSMenuItem(title: state.status, action: nil, keyEquivalent: "")
        status.isEnabled = false
        status.attributedTitle = NSAttributedString(
            string: state.status, attributes: [.font: NSFont.menuFont(ofSize: 0).bold])
        menu.addItem(status)
        if !state.hint.isEmpty {
            let hint = NSMenuItem(title: state.hint, action: nil, keyEquivalent: "")
            hint.isEnabled = false
            menu.addItem(hint)
        }
        menu.addItem(.separator())
        let toggle = NSMenuItem(
            title: state.running ? "Stop" : "Start", action: #selector(toggle), keyEquivalent: "")
        toggle.target = self
        menu.addItem(toggle)
        let size = NSMenuItem(title: "Picture Size", action: nil, keyEquivalent: "")
        let choices = NSMenu()
        for choice in sizes {
            let entry = NSMenuItem(title: choice.title, action: #selector(choose(_:)), keyEquivalent: "")
            entry.target = self
            entry.tag = choice.width
            entry.state = choice.width == webcam.width ? .on : .off
            entry.isEnabled = !state.running
            choices.addItem(entry)
        }
        size.submenu = choices
        menu.addItem(size)
        menu.addItem(.separator())
        let open = NSMenuItem(title: "Open EPM2Mod…", action: #selector(openApp), keyEquivalent: "")
        open.target = self
        menu.addItem(open)
        let quit = NSMenuItem(title: "Quit", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        menu.addItem(quit)
    }

    @objc func toggle() {
        if shown.running { webcam.stop() } else { webcam.start() }
    }

    @objc func choose(_ sender: NSMenuItem) {
        webcam.width = sender.tag
        UserDefaults.standard.set(sender.tag, forKey: "width")
    }

    @objc func openApp() {
        NSWorkspace.shared.openApplication(at: mainApp, configuration: NSWorkspace.OpenConfiguration())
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
let script = environment["EPM2MOD_LAUNCH"].map { URL(fileURLWithPath: $0) }
    ?? mainApp.appendingPathComponent("Contents/Resources/launch.sh")
let saved = UserDefaults.standard.integer(forKey: "width")
let webcam = Webcam(
    folder: folder, launchScript: script, width: sizes.contains { $0.width == saved } ? saved : 1920)

let app = NSApplication.shared
app.setActivationPolicy(.accessory)
let bar = MenuBar(webcam: webcam, mainApp: mainApp)
let args = CommandLine.arguments
if args.count == 6, args[1] == "--menu-shot" {
    bar.shot = (MenuState(status: args[3], hint: args[4], running: args[5] == "running", live: args[3].hasPrefix("Live")), args[2])
}
app.delegate = bar
app.run()
