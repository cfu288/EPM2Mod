// The camera extension's process: macOS starts it and keeps it running while the extension is activated.
import CoreMediaIO
import Foundation

let providerSource = ProviderSource(clientQueue: nil)
CMIOExtensionProvider.startService(provider: providerSource.provider)
say("EPM2Mod E-PM2 camera started")
CFRunLoopRun()
