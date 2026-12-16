// The camera "EPM2Mod E-PM2": one device with one 1920 x 1080, 30 fps BGRA stream, after Apple's camera extension
// template. While an app (Zoom, Meet, FaceTime, OBS) streams from it, it reads the local webcam's H.264 stream,
// decodes each frame with the Mac's hardware (H264.swift) and sends it on as it arrives.
import CoreMediaIO
import Foundation
import IOKit.audio
import os

let width: Int32 = 1920
let height: Int32 = 1080
let frameRate: Int32 = 30
let logger = Logger(subsystem: "io.github.cfu288.epm2mod.camera", category: "extension")

func say(_ message: String) {
    logger.log("\(message, privacy: .public)")
}

final class DeviceSource: NSObject, CMIOExtensionDeviceSource {
    private(set) var device: CMIOExtensionDevice!
    private var streamSource: StreamSource!
    private var videoFormat: CMFormatDescription!
    private var reader: H264Reader!
    private var clients = 0  // streams started and not yet stopped; touched only on the reader's queue
    private var frames = 0
    private var since = CMClockGetTime(CMClockGetHostTimeClock())

    init(localizedName: String) {
        super.init()
        // A fixed ID, so apps keep the camera selected across restarts.
        let id = UUID(uuidString: "272dc3ab-4739-4985-a290-23611529ae80")!
        device = CMIOExtensionDevice(localizedName: localizedName, deviceID: id, legacyDeviceID: nil, source: self)
        CMVideoFormatDescriptionCreate(
            allocator: kCFAllocatorDefault, codecType: kCVPixelFormatType_32BGRA, width: width, height: height,
            extensions: nil, formatDescriptionOut: &videoFormat)
        let duration = CMTime(value: 1, timescale: frameRate)
        let format = CMIOExtensionStreamFormat(
            formatDescription: videoFormat, maxFrameDuration: duration, minFrameDuration: duration,
            validFrameDurations: nil)
        streamSource = StreamSource(
            localizedName: "EPM2Mod E-PM2 video", streamID: UUID(uuidString: "e6e49684-a78e-4d85-866f-e62f61484abe")!,
            streamFormat: format, device: device)
        reader = H264Reader(
            pool: makePixelBufferPool(width: width, height: height),
            onFrame: { [weak self] buffer, arrived in self?.send(buffer, arrived) }, log: say)
        do {
            try device.addStream(streamSource.stream)
        } catch {
            fatalError("cannot add the stream: \(error.localizedDescription)")
        }
    }

    var availableProperties: Set<CMIOExtensionProperty> { [.deviceTransportType, .deviceModel] }

    func deviceProperties(forProperties properties: Set<CMIOExtensionProperty>) throws -> CMIOExtensionDeviceProperties {
        let result = CMIOExtensionDeviceProperties(dictionary: [:])
        if properties.contains(.deviceTransportType) { result.transportType = kIOAudioDeviceTransportTypeVirtual }
        if properties.contains(.deviceModel) { result.model = "E-PM2" }
        return result
    }

    func setDeviceProperties(_ deviceProperties: CMIOExtensionDeviceProperties) throws {}

    func startStreaming() {
        reader.queue.async {
            self.clients += 1
            say("stream start (\(self.clients) client(s))")
            if self.clients == 1 {
                self.frames = 0
                self.since = CMClockGetTime(CMClockGetHostTimeClock())
                self.reader.start()
            }
        }
    }

    func stopStreaming() {
        reader.queue.async {
            self.clients = max(0, self.clients - 1)
            say("stream stop (\(self.clients) client(s))")
            if self.clients == 0 { self.reader.stop() }
        }
    }

    private func send(_ buffer: CVPixelBuffer, _ arrived: CMTime) {
        guard clients > 0 else { return }
        var timing = CMSampleTimingInfo(
            duration: CMTime(value: 1, timescale: frameRate), presentationTimeStamp: arrived, decodeTimeStamp: .invalid)
        var sample: CMSampleBuffer?
        let status = CMSampleBufferCreateForImageBuffer(
            allocator: kCFAllocatorDefault, imageBuffer: buffer, dataReady: true, makeDataReadyCallback: nil,
            refcon: nil, formatDescription: videoFormat, sampleTiming: &timing, sampleBufferOut: &sample)
        guard status == noErr, let sample else {
            say("cannot make a sample buffer (\(status))")
            return
        }
        streamSource.stream.send(
            sample, discontinuity: [], hostTimeInNanoseconds: UInt64(arrived.seconds * Double(NSEC_PER_SEC)))
        frames += 1
        if frames % 300 == 0 {
            let now = CMClockGetTime(CMClockGetHostTimeClock())
            say(String(format: "sent %d frames, %.2f fps", frames, Double(frames) / (now - since).seconds))
        }
    }
}

final class StreamSource: NSObject, CMIOExtensionStreamSource {
    private(set) var stream: CMIOExtensionStream!
    let device: CMIOExtensionDevice
    private let streamFormat: CMIOExtensionStreamFormat

    init(localizedName: String, streamID: UUID, streamFormat: CMIOExtensionStreamFormat, device: CMIOExtensionDevice) {
        self.device = device
        self.streamFormat = streamFormat
        super.init()
        stream = CMIOExtensionStream(
            localizedName: localizedName, streamID: streamID, direction: .source, clockType: .hostTime, source: self)
    }

    var formats: [CMIOExtensionStreamFormat] { [streamFormat] }

    var activeFormatIndex: Int = 0

    var availableProperties: Set<CMIOExtensionProperty> { [.streamActiveFormatIndex, .streamFrameDuration] }

    func streamProperties(forProperties properties: Set<CMIOExtensionProperty>) throws -> CMIOExtensionStreamProperties {
        let result = CMIOExtensionStreamProperties(dictionary: [:])
        if properties.contains(.streamActiveFormatIndex) { result.activeFormatIndex = 0 }
        if properties.contains(.streamFrameDuration) { result.frameDuration = CMTime(value: 1, timescale: frameRate) }
        return result
    }

    func setStreamProperties(_ streamProperties: CMIOExtensionStreamProperties) throws {
        if let index = streamProperties.activeFormatIndex { activeFormatIndex = index }
    }

    func authorizedToStartStream(for client: CMIOExtensionClient) -> Bool { true }

    func startStream() throws { (device.source as? DeviceSource)?.startStreaming() }

    func stopStream() throws { (device.source as? DeviceSource)?.stopStreaming() }
}

final class ProviderSource: NSObject, CMIOExtensionProviderSource {
    private(set) var provider: CMIOExtensionProvider!
    private var deviceSource: DeviceSource!

    init(clientQueue: DispatchQueue?) {
        super.init()
        provider = CMIOExtensionProvider(source: self, clientQueue: clientQueue)
        deviceSource = DeviceSource(localizedName: "EPM2Mod E-PM2")
        do {
            try provider.addDevice(deviceSource.device)
        } catch {
            fatalError("cannot add the device: \(error.localizedDescription)")
        }
    }

    func connect(to client: CMIOExtensionClient) throws {}

    func disconnect(from client: CMIOExtensionClient) {}

    var availableProperties: Set<CMIOExtensionProperty> { [.providerManufacturer] }

    func providerProperties(forProperties properties: Set<CMIOExtensionProperty>) throws
        -> CMIOExtensionProviderProperties
    {
        let result = CMIOExtensionProviderProperties(dictionary: [:])
        if properties.contains(.providerManufacturer) { result.manufacturer = "EPM2Mod" }
        return result
    }

    func setProviderProperties(_ providerProperties: CMIOExtensionProviderProperties) throws {}
}
