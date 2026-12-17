// The frames the camera extension sends: its one stream format and the sample buffer of each frame. Provider.swift
// sends them; the reader check (checks/reader) makes them from every frame it reads, so a frame the stream format
// does not describe fails there and not only in a video app.
import CoreMedia
import CoreVideo

/// The stream's format: BGRA of one size, with no color tags, as the pixel buffers of makePixelBufferPool.
func makeStreamFormat(width: Int32, height: Int32) -> CMVideoFormatDescription {
    var format: CMVideoFormatDescription?
    CMVideoFormatDescriptionCreate(
        allocator: kCFAllocatorDefault, codecType: kCVPixelFormatType_32BGRA, width: width, height: height,
        extensions: nil, formatDescriptionOut: &format)
    return format!
}

/// The sample buffer of one frame in the stream's format, timed by its arrival, and CoreMedia's status (-12743 when the
/// format does not describe the pixel buffer, and no sample buffer).
func makeSample(_ buffer: CVPixelBuffer, format: CMVideoFormatDescription, arrived: CMTime, frameRate: Int32)
    -> (sample: CMSampleBuffer?, status: OSStatus)
{
    var timing = CMSampleTimingInfo(
        duration: CMTime(value: 1, timescale: frameRate), presentationTimeStamp: arrived, decodeTimeStamp: .invalid)
    var sample: CMSampleBuffer?
    let status = CMSampleBufferCreateForImageBuffer(
        allocator: kCFAllocatorDefault, imageBuffer: buffer, dataReady: true, makeDataReadyCallback: nil,
        refcon: nil, formatDescription: format, sampleTiming: &timing, sampleBufferOut: &sample)
    return (status == noErr ? sample : nil, status)
}
