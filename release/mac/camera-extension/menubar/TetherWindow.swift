// The small window of tethering (Notice in Tethering.swift): the camera is disconnected, tethering stopped, or no file
// matches Files to Copy. It floats over the other windows and never takes the keyboard from the app in front.
import AppKit

final class TetherWindow: NSObject, NSWindowDelegate {
    /// A button of the window was pressed: its id.
    let act: (String) -> Void
    /// The window opens at the left of the screen, so an open menu does not cover it (--menu-shot).
    var atLeft = false
    private var panel: NSPanel?
    private var texts: [NSTextField] = []
    private var shown: Notice?
    /// The kind of the notice that the user closed.
    private var closed: String?

    init(act: @escaping (String) -> Void) { self.act = act }

    /// Show `notice`, unless the user closed it already; nil closes the window.
    func show(_ notice: Notice?) {
        if notice?.kind != closed { closed = nil }
        guard let notice, closed == nil else {
            hide()
            return
        }
        guard notice != shown else { return }
        if panel != nil, shown?.kind == notice.kind, texts.count == notice.lines.count + 1 {
            // the countdown: new text in the same window, so a button under the pointer stays there
            for (field, text) in zip(texts, [notice.title] + notice.lines) { field.stringValue = text }
        } else {
            hide()
            open(notice)
        }
        shown = notice
    }

    private func hide() {
        panel?.delegate = nil
        panel?.close()
        panel = nil
        shown = nil
    }

    private func open(_ notice: Notice) {
        let width: CGFloat = 340
        texts = ([notice.title] + notice.lines).map {
            let field = NSTextField(wrappingLabelWithString: $0)
            field.preferredMaxLayoutWidth = width
            field.isSelectable = false
            return field
        }
        texts[0].font = .boldSystemFont(ofSize: NSFont.systemFontSize)
        let buttons = notice.buttons.map { row -> NSButton in
            let button = NSButton(title: row.title, target: self, action: #selector(press(_:)))
            button.identifier = NSUserInterfaceItemIdentifier(row.id)
            return button
        }
        if notice.hasDefault { buttons.last?.keyEquivalent = "\r" }
        let row = NSStackView()
        row.setViews(buttons, in: .trailing)
        let stack = NSStackView(views: texts + [row])
        stack.orientation = .vertical
        stack.alignment = .leading
        stack.spacing = 10
        stack.edgeInsets = NSEdgeInsets(top: 14, left: 16, bottom: 14, right: 16)
        stack.translatesAutoresizingMaskIntoConstraints = false
        let content = NSView()
        content.addSubview(stack)
        NSLayoutConstraint.activate([
            stack.topAnchor.constraint(equalTo: content.topAnchor),
            stack.bottomAnchor.constraint(equalTo: content.bottomAnchor),
            stack.leadingAnchor.constraint(equalTo: content.leadingAnchor),
            stack.trailingAnchor.constraint(equalTo: content.trailingAnchor),
            stack.widthAnchor.constraint(equalToConstant: width + 32),
            row.trailingAnchor.constraint(equalTo: stack.trailingAnchor, constant: -16),
        ])
        let panel = NSPanel(
            contentRect: .zero, styleMask: [.titled, .closable, .nonactivatingPanel], backing: .buffered, defer: false)
        panel.title = "EPM2Mod Tethering"
        panel.isReleasedWhenClosed = false
        panel.level = .floating
        panel.hidesOnDeactivate = false
        panel.becomesKeyOnlyIfNeeded = true
        panel.collectionBehavior = [.canJoinAllSpaces, .fullScreenAuxiliary]
        panel.contentView = content
        panel.delegate = self
        panel.setContentSize(content.fittingSize)
        if let screen = NSScreen.main?.visibleFrame {
            panel.setFrameTopLeftPoint(NSPoint(x: atLeft ? screen.minX + 16 : screen.maxX - panel.frame.width - 16, y: screen.maxY - 16))
        }
        panel.orderFrontRegardless()
        self.panel = panel
    }

    @objc private func press(_ sender: NSButton) {
        let id = sender.identifier?.rawValue ?? ""
        if id == "ok" { dismiss() }
        act(id)
    }

    /// The close button.
    func windowWillClose(_ notification: Notification) {
        closed = shown?.kind
        panel = nil
        shown = nil
        act("ok")
    }

    private func dismiss() {
        closed = shown?.kind
        hide()
    }
}
