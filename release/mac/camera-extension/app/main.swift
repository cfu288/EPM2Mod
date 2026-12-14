// EPM2Mod.app's program (make-dmg.sh). Opened from Finder, it starts launch.sh from the app's Resources in the
// background and quits: the installer page opens in the browser. The app's server runs it again to switch the camera
// "EPM2Mod E-PM2" on or off for Zoom, Meet and FaceTime, because macOS takes that request only from the app that
// holds the camera extension (Contents/Library/SystemExtensions):
//   EPM2Mod camera activate     wait for the user's approval in System Settings (at most 10 minutes)
//   EPM2Mod camera deactivate
// Exit 0: done; 1: macOS refused (the line says why); 2: usage; 3: no answer in 10 minutes.
import Foundation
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

let args = Array(CommandLine.arguments.dropFirst())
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
