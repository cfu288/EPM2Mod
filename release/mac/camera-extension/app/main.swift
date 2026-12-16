// EPM2Mod.app's program (make-dmg.sh). Opened from Finder, it starts launch.sh from the app's Resources in the
// background and quits: the installer page opens in the browser. The app's server runs it again to switch the camera
// "EPM2Mod E-PM2" on or off for Zoom, Meet and FaceTime, because macOS takes that request only from the app that
// holds the camera extension (Contents/Library/SystemExtensions):
//   EPM2Mod camera activate     wait for the user's approval in System Settings (at most 10 minutes)
//   EPM2Mod camera deactivate
//   EPM2Mod menubar on       start the menu bar app (Contents/Library/LoginItems) and make it a login item
//   EPM2Mod menubar off      quit it and take it out of the login items
//   EPM2Mod menubar status   print on, off or approval (the user turned it off under Login Items)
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

/// `EPM2Mod menubar on|off|status|login on|off`; macOS 13 or later, as the camera.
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
        print("done")
        return 0
    default:
        print("usage: EPM2Mod menubar on|off|status|login on|off")
        return 2
    }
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
