// EPM2Mod.app's program (make-dmg.sh). Opened from Finder, it starts launch.sh from the app's Resources in the
// background and quits: the installer page opens in the browser. The app's server runs it again to switch the camera
// "EPM2Mod E-PM2" on or off for Zoom, Meet and FaceTime, because macOS takes that request only from the app that
// holds the camera extension (Contents/Library/SystemExtensions):
//   EPM2Mod camera activate     wait for the user's approval in System Settings (at most 10 minutes)
//   EPM2Mod camera deactivate
//   EPM2Mod menubar on       start the menu bar app (Contents/Library/LoginItems) and make it a login item
//   EPM2Mod menubar off      quit it and take it out of the login items, stop the server it started, and
//                            wait until port 8484 is free
//   EPM2Mod menubar status   print on, off or approval (the user turned it off under Login Items)
//   EPM2Mod menubar running  print yes when the menu bar app runs, else no
//   EPM2Mod menubar login on|off   only add it to the login items or take it out (its Start at Login); it keeps running
// Exit 0: done; 1: macOS refused (the line says why); 2: usage; 3: no answer in 10 minutes.
import AppKit
import ServiceManagement
import SystemExtensions

let extensionID = "io.github.cfu288.epm2mod.camera.extension"

final class Delegate: NSObject, OSSystemExtensionRequestDelegate {
    func request(
        _ request: OSSystemExtensionRequest, actionForReplacingExtension existing: OSSystemExtensionProperties,
        withExtension ext: OSSystemExtensionProperties
    ) -> OSSystemExtensionRequest.ReplacementAction {
        print("replacing version \(existing.bundleVersion) with \(ext.bundleVersion)")
        return .replace
    }

    func requestNeedsUserApproval(_ request: OSSystemExtensionRequest) {
        print("waiting for the approval in System Settings")
    }

    func request(_ request: OSSystemExtensionRequest, didFinishWithResult result: OSSystemExtensionRequest.Result) {
        print(result == .completed ? "done" : "done; restart the Mac to finish")
        exit(0)
    }

    func request(_ request: OSSystemExtensionRequest, didFailWithError error: Error) {
        let error = error as NSError
        print("failed: \(error.localizedDescription) (OSSystemExtensionError \(error.code))")
        exit(1)
    }
}

let menubarID = "io.github.cfu288.epm2mod.menubar"

/// `EPM2Mod menubar on|off|status|running|login on|off`; macOS 13 or later, as the camera.
func menubar(_ action: String?, _ value: String? = nil) -> Int32 {
    guard #available(macOS 13, *) else {
        print("failed: the menu bar app needs macOS 13 or later")
        return 1
    }
    let service = SMAppService.loginItem(identifier: menubarID)
    let bundle = Bundle.main.bundleURL.appendingPathComponent("Contents/Library/LoginItems/EPM2Mod Webcam.app")
    /// Start the menu bar app; a second start quits by itself (menubar/main.swift).
    func start() {
        let open = Process()
        open.executableURL = URL(fileURLWithPath: "/usr/bin/open")
        open.arguments = ["-g", bundle.path]
        try? open.run()
        open.waitUntilExit()
    }
    switch action {
    case "login" where value == "on":
        do {
            try service.register()
        } catch {
            print("failed: \(error.localizedDescription)")
            return 1
        }
        print("done")
        return 0
    case "login" where value == "off":
        try? service.unregister()
        // launchd may end a login item it no longer lists: the menu bar app stays for this session
        Thread.sleep(forTimeInterval: 1)
        if NSRunningApplication.runningApplications(withBundleIdentifier: menubarID).isEmpty { start() }
        print("done")
        return 0
    case "status":
        switch service.status {
        case .enabled: print("on")
        case .requiresApproval: print("approval")
        default: print("off")
        }
        return 0
    case "running":
        print(NSRunningApplication.runningApplications(withBundleIdentifier: menubarID).isEmpty ? "no" : "yes")
        return 0
    case "on":
        do {
            try service.register()
        } catch {
            print("failed: \(error.localizedDescription)")
            return 1
        }
        // register() may wait for the next login to start it: start it now
        start()
        print("done")
        return 0
    case "off":
        for running in NSRunningApplication.runningApplications(withBundleIdentifier: menubarID) {
            running.terminate()
        }
        do {
            try service.unregister()
        } catch {
            // not registered: nothing to take out
            print("not registered: \(error.localizedDescription)")
        }
        return stopMenubarServer()
    default:
        print("usage: EPM2Mod menubar on|off|status|running|login on|off")
        return 2
    }
}

/// The app's folder: launch.sh's server.pid and start.log (EPM2MOD_SUPPORT for the checks).
let support = ProcessInfo.processInfo.environment["EPM2MOD_SUPPORT"].map { URL(fileURLWithPath: $0) }
    ?? FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/EPM2Mod")
/// The webcam's stream port: the menu bar app waits on it, and a server's stream holds it.
let streamPort: UInt16 = 8484

/// One field of `ps` for `pid` ("" when it has gone).
func ps(_ pid: pid_t, _ field: String) -> String {
    let process = Process()
    let out = Pipe()
    process.executableURL = URL(fileURLWithPath: "/bin/ps")
    process.arguments = ["-p", String(pid), "-o", "\(field)="]
    process.standardOutput = out
    process.standardError = FileHandle.nullDevice
    guard (try? process.run()) != nil else { return "" }
    let text = String(data: out.fileHandleForReading.readDataToEndOfFile(), encoding: .utf8) ?? ""
    process.waitUntilExit()
    return text.trimmingCharacters(in: .whitespacesAndNewlines)
}

/// The running server's launch.sh pid, from server.pid; nil when none runs.
func serverPid() -> pid_t? {
    guard let text = try? String(contentsOf: support.appendingPathComponent("server.pid"), encoding: .utf8),
        let pid = pid_t(text.trimmingCharacters(in: .whitespacesAndNewlines)), pid > 0,
        kill(pid, 0) == 0 || errno == EPERM
    else { return nil }
    return pid
}

/// True if nothing listens on 127.0.0.1:`port`. A bind, not a connect: a connect to the menu bar app's port starts
/// a server.
func portFree(_ port: UInt16) -> Bool {
    let fd = socket(AF_INET, SOCK_STREAM, 0)
    guard fd >= 0 else { return false }
    defer { close(fd) }
    var on: Int32 = 1
    setsockopt(fd, SOL_SOCKET, SO_REUSEADDR, &on, socklen_t(MemoryLayout<Int32>.size))
    var address = sockaddr_in()
    address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
    address.sin_family = sa_family_t(AF_INET)
    address.sin_port = port.bigEndian
    address.sin_addr.s_addr = inet_addr("127.0.0.1")
    return withUnsafePointer(to: &address) {
        $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
            bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) == 0
        }
    }
}

/// `menubar off`'s end: stop the server a menu bar app started (launch.sh --background), which outlives the app,
/// through its own quit call, then confirm the stream port is free. A server this command runs under (the installer
/// page's switch) stays, with the port. A page's server stays and is named, and the port must still be free.
func stopMenubarServer() -> Int32 {
    if let pid = serverPid() {
        var parent = getppid()
        while parent > 1 && parent != pid { parent = pid_t(ps(parent, "ppid")) ?? 1 }
        if parent == pid {
            print("done")
            return 0
        }
        if !ps(pid, "command").contains("launch.sh --background") {
            // the installer page's server stays with its page, but its port is checked as any other (flash 2026-12-20:
            // a "done" here hid a page's server that a flash had to stop)
            print("the installer page's server (pid \(pid)) still runs: select Close the installer on its page")
            return waitPortFree()
        }
        let log = (try? String(contentsOf: support.appendingPathComponent("start.log"), encoding: .utf8)) ?? ""
        let prefix = "EPM2Mod is open in your browser: "
        guard let line = log.split(separator: "\n").last(where: { $0.hasPrefix(prefix) }),
            let page = URL(string: String(line.dropFirst(prefix.count))), let port = page.port,
            let token = page.fragment?.components(separatedBy: "token=").last
        else {
            print("failed: the server started by the menu bar app (pid \(pid)) has no address in start.log yet")
            return 1
        }
        var request = URLRequest(url: URL(string: "http://127.0.0.1:\(port)/api/quit")!)
        request.httpMethod = "POST"
        request.setValue(token, forHTTPHeaderField: "X-EPM2-Token")
        request.setValue("menubar", forHTTPHeaderField: "X-EPM2-Client")
        request.timeoutInterval = 5
        let answered = DispatchSemaphore(value: 0)
        URLSession.shared.dataTask(with: request) { _, _, _ in answered.signal() }.resume()
        answered.wait()
        // the server ends its webcam session first: the camera's settings come back
        let deadline = Date().addingTimeInterval(30)
        while serverPid() == pid && Date() < deadline { Thread.sleep(forTimeInterval: 0.1) }
        if serverPid() == pid {
            print("failed: the server started by the menu bar app (pid \(pid)) did not stop within 30 s")
            return 1
        }
    }
    return waitPortFree()
}

/// "done" once the stream port is free, within 10 s; else "failed" and 1.
func waitPortFree() -> Int32 {
    for _ in 0..<100 {
        if portFree(streamPort) {
            print("done")
            return 0
        }
        Thread.sleep(forTimeInterval: 0.1)
    }
    print("failed: port \(streamPort) is still in use")
    return 1
}

let args = Array(CommandLine.arguments.dropFirst())
if args.first == "menubar" {
    exit(menubar(args.dropFirst().first, args.dropFirst(2).first))
}
if args.first != "camera" {
    // Finder may add arguments of its own (-psn_...): anything but "camera" opens the installer page.
    let launcher = Bundle.main.bundleURL.appendingPathComponent("Contents/Resources/launch.sh").path
    let shell = Process()
    shell.executableURL = URL(fileURLWithPath: "/bin/sh")
    shell.arguments = ["-c", "\"$0\" >/dev/null 2>&1 &", launcher]
    try shell.run()
    shell.waitUntilExit()
    exit(shell.terminationStatus)
}

let request: OSSystemExtensionRequest
switch args.dropFirst().first {
case "activate":
    request = .activationRequest(forExtensionWithIdentifier: extensionID, queue: .main)
case "deactivate":
    request = .deactivationRequest(forExtensionWithIdentifier: extensionID, queue: .main)
default:
    print("usage: EPM2Mod camera activate|deactivate")
    exit(2)
}
let delegate = Delegate()
request.delegate = delegate
OSSystemExtensionManager.shared.submitRequest(request)
DispatchQueue.main.asyncAfter(deadline: .now() + 600) {
    print("no answer in 10 minutes")
    exit(3)
}
dispatchMain()
