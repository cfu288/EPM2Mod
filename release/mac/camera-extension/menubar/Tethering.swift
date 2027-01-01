// What the menu and the small window say about tethering: each new photo is copied from the camera into a folder. The
// run itself is in the EPM2Mod server (cli/src/epm2mod/camtether.py), which the menu asks once a second.
// experiments/2026-12-31-mac-tethering/DESIGN.md has the table of states and events. checks/menubar tests this file.
import Foundation

/// A tethering run, as the server's `GET /api/webcam` gives it under `tether`.
struct Run: Equatable {
    /// "starting" (this app asked for it, and the server has not answered), or the server's word: waiting, connected,
    /// reconnecting, failed or stopped.
    var status: String
    /// The server's sentence, "cause: what to do".
    var error = ""
    /// The files to copy: both, jpeg or raw.
    var only = "both"
    /// The files the camera saves for a photo: both, jpeg or raw; "" until it is known.
    var cameraSaves = ""
    var copying = ""
    var photos = 0
    var shotsWaiting = 0
    var menuOpen = false
    var stopping = false
    var warm = false
    var waitLeft = 0

    init(status: String, error: String = "") {
        self.status = status
        self.error = error
    }

    init(_ json: [String: Any]) {
        status = json["status"] as? String ?? ""
        error = json["error"] as? String ?? ""
        only = json["only"] as? String ?? "both"
        cameraSaves = json["camera_saves"] as? String ?? ""
        copying = json["copying"] as? String ?? ""
        photos = json["photos"] as? Int ?? 0
        shotsWaiting = json["shots_waiting"] as? Int ?? 0
        menuOpen = json["menu_open"] as? Bool ?? false
        stopping = json["stopping"] as? Bool ?? false
        warm = json["warning"] as? Bool ?? false
        waitLeft = json["wait_left"] as? Int ?? 0
    }

    /// It uses the camera, waits for it, or is on its way.
    var going: Bool { ["starting", "waiting", "connected", "reconnecting"].contains(status) }
    var failed: Bool { status == "failed" }
    /// The camera saves only files that Files to Copy leaves out.
    var nothingKept: Bool {
        status == "connected" && !cameraSaves.isEmpty && cameraSaves != "both" && only != "both" && cameraSaves != only
    }
}

/// The title of each choice of files to copy.
let kinds: [(only: String, title: String)] = [
    ("both", "JPEG and RAW"), ("jpeg", "JPEG Only"), ("raw", "RAW Only"),
]

/// At most `limit` characters, so a line fits the menu.
func short(_ text: String, _ limit: Int) -> String {
    text.count <= limit ? text : String(text.prefix(limit - 1)) + "…"
}

/// "12 photos copied".
func copied(_ photos: Int) -> String { "\(photos) photo\(photos == 1 ? "" : "s") copied" }

/// "4 min 12 s".
func countdown(_ seconds: Int) -> String {
    seconds < 60 ? "\(seconds) s" : "\(seconds / 60) min \(seconds % 60) s"
}

/// Why a run failed, and what that means for the photos, from the server's "cause: what to do".
func failure(_ error: String) -> (cause: String, advice: String) {
    if error.contains("has no tethering") {
        return ("The camera's firmware has no tethering", "Select Open EPM2Mod and install the firmware.")
    }
    if error.contains("no live view") {
        return (
            "The camera does not show live view",
            "Close the menu or the playback screen on the camera, then select Start Tethering."
        )
    }
    // the cause may hold the folder's name in quotes, with any characters: look for the colon after it
    let colon = error.range(of: ": ")
    var from = error.startIndex
    if let open = error.firstIndex(of: "\""), colon.map({ open < $0.lowerBound }) ?? true,
        let close = error[error.index(after: open)...].firstIndex(of: "\"")
    {
        from = close
    }
    let split = error.range(of: ": ", range: from..<error.endIndex)
    let cause = split.map { String(error[..<$0.lowerBound]) } ?? error
    let advice = split.map { String(error[$0.upperBound...]) } ?? "Select Start Tethering to try again"
    return (sentence(cause), sentence(advice) + ".")
}

/// `text` with a capital first letter, and without the program's own error in brackets or a period at the end.
private func sentence(_ text: String) -> String {
    var words = text
    if !words.contains("\""), let bracket = words.range(of: " (") { words = String(words[..<bracket.lowerBound]) }
    while words.hasSuffix(".") { words.removeLast() }
    return words.prefix(1).uppercased() + words.dropFirst()
}

/// The menu's first two lines for a run; nil when none goes on and none has failed.
func tetherLines(_ run: Run) -> (status: String, hint: String)? {
    if run.stopping { return ("Stopping tethering…", "") }
    switch run.status {
    case "starting": return ("Starting tethering…", "")
    case "waiting": return ("Tethering: waiting for the camera", noCameraHint)
    case "reconnecting":
        return ("Tethering: camera disconnected", "Reconnect within \(countdown(run.waitLeft)) and select MTP")
    case "failed": return ("Tethering stopped", short(failure(run.error).cause, 55))
    case "connected":
        if !run.copying.isEmpty { return ("Tethering: copying \(short(run.copying, 20))", copied(run.photos)) }
        var hint = "Press the shutter button, or select Take Photo"
        if run.menuOpen {
            hint = "Close the menu on the camera, then try again"
        } else if run.nothingKept {
            hint = "The camera saves \(run.cameraSaves.uppercased()) only, and you copy \(run.only.uppercased()) only"
        } else if run.warm {
            hint = "Camera is warm: select Stop Tethering to let it cool"
        }
        return ("Tethering: " + (run.photos == 0 ? "connected" : copied(run.photos)), hint)
    default: return nil
    }
}

/// The rows under Tethering. `folder` is "" before the first choice; `blocked`: the webcam uses the camera.
func tetherItems(_ run: Run?, blocked: Bool, folder: String, folderThere: Bool, only: String) -> [Item] {
    let going = run?.going == true
    let connected = run?.status == "connected" && run?.stopping == false
    let name = folder.isEmpty ? "" : ": " + short(URL(fileURLWithPath: folder).lastPathComponent, 30)
    let files = kinds.first { $0.only == only }?.title ?? ""
    return [
        going
            ? Item(title: "Stop Tethering", id: "tether-stop", enabled: run?.stopping == false)
            : Item(title: "Start Tethering", id: "tether-start", enabled: !blocked),
        Item(
            title: "Take Photo", id: "shoot",
            enabled: connected && run?.copying.isEmpty == true && run?.shotsWaiting == 0),
        Item(title: "Choose Folder\(name)…", id: "folder", enabled: !going),
        Item(
            title: "Files to Copy: \(files)", id: "files",  // it opens while tethering runs, with its rows off
            children: kinds.map { Item(title: $0.title, id: "only:\($0.only)", enabled: !going, checked: $0.only == only) }),
        Item(title: "Open Folder", id: "reveal", enabled: folderThere),
    ]
}

/// What the small window shows. `kind` stays the same while the text counts down, so a window that the user closed
/// stays closed until the state changes.
struct Notice: Equatable {
    var kind: String
    var title: String
    var lines: [String]
    /// The buttons from left to right, by the menu's ids, and "ok".
    var buttons: [Item]
    /// The last button is the default one.
    var hasDefault = true
}

/// The small window for a run; nil for none.
func notice(_ run: Run?) -> Notice? {
    guard let run, !run.stopping else { return nil }
    let stop = Item(title: "Stop Tethering", id: "tether-stop")
    let ok = Item(title: "OK", id: "ok")
    if run.status == "reconnecting" {
        return Notice(
            kind: run.status, title: "The camera is disconnected",
            lines: [
                "Reconnect the cable within \(countdown(run.waitLeft)). On the camera's USB screen, select MTP and press OK.",
                "Photos you take now are copied when the camera is back.",
            ], buttons: [stop], hasDefault: false)
    }
    if run.failed {
        let (cause, advice) = failure(run.error)
        let title = "Tethering stopped: " + cause.prefix(1).lowercased() + cause.dropFirst()
        return Notice(
            // two failures in a row are two windows, also with the same text: the run between them closes the first
            kind: "failed " + run.error, title: cause.hasPrefix("EPM2Mod") ? "Tethering stopped: " + cause : title,
            lines: [advice]
                + (cause.hasSuffix("is gone") ? ["To go on, select Start Tethering and choose a folder."] : []),
            buttons: [ok, Item(title: "Start Tethering", id: "tether-start")])
    }
    if run.nothingKept {
        let wanted = run.only == "raw" ? "RAW" : "a JPEG option"
        return Notice(
            kind: "nothing kept",
            title: "The camera saves \(run.cameraSaves.uppercased()) only, and you copy \(run.only.uppercased()) only",
            lines: [
                "On the camera, change MENU → Shooting Menu 1 → Image quality to \(wanted) or RAW+JPEG. "
                    + "Or stop tethering and change Files to Copy."
            ], buttons: [stop, ok])
    }
    return nil
}

/// True once an update replaced this app: `disk` is the version of the app now at this app's place, read twice some
/// seconds apart (`before`), so a copy that is still under way does not count.
func replaced(own: String, disk: String?, before: String?) -> Bool {
    guard let disk, !disk.isEmpty else { return false }
    return disk != own && disk == before
}
