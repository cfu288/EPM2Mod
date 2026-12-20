// Agent.swift: one request to the camera agent (cli/src/epm2mod/ptp_helper.swift, `ptp_helper serve`) while no server
// holds the camera. The menu's Turn Camera Screen On sends MTP operation 0x9124; webcam-10's firmware takes it as a
// wake request: the screen lights and the Backlit LCD timer starts again (gen/usb-screen/scrn.s). The app keeps no
// screen state of its own.
import Foundation

/// One connection to the camera agent's socket: its hello, then PTP transactions in the helper's frames
/// (ptp_helper.swift: u32 length of the rest, u16 code, u16 parameter count, u32 parameters, data).
final class AgentLink {
    /// MTP operation 0x9124 (GetLanguageCode in stock firmware): the firmware's wake request (usb-screen).
    static let wake: UInt16 = 0x9124

    private let fd: Int32

    /// Connect and read the hello; nil when no agent answers or it has no camera. `timeout`: the longest wait for
    /// any read or write (s), so a stuck agent cannot hold the app.
    init?(socket path: String, timeout: Int = 10) {
        fd = Darwin.socket(AF_UNIX, SOCK_STREAM, 0)
        guard fd >= 0 else { return nil }
        var limit = timeval(tv_sec: timeout, tv_usec: 0)
        var on: Int32 = 1
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &limit, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &limit, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &on, socklen_t(MemoryLayout<Int32>.size))
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        withUnsafeMutableBytes(of: &address.sun_path) { raw in
            path.utf8CString.withUnsafeBytes { raw.copyBytes(from: $0.prefix(raw.count - 1)) }
        }
        let connected = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                connect(fd, $0, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard connected == 0, let hello = frame(), hello.code == 0x2001 else {
            close(fd)
            return nil
        }
    }

    deinit { close(fd) }

    /// One transaction: the camera's response code, its parameters and the data in; nil when the link failed.
    func request(_ code: UInt16, _ params: [UInt32], _ out: Data = Data()) -> (code: UInt16, params: [UInt32], data: Data)? {
        var body = Data()
        body.append(contentsOf: withUnsafeBytes(of: UInt32(4 + 4 * params.count + out.count).littleEndian, Array.init))
        body.append(contentsOf: withUnsafeBytes(of: code.littleEndian, Array.init))
        body.append(contentsOf: withUnsafeBytes(of: UInt16(params.count).littleEndian, Array.init))
        for p in params { body.append(contentsOf: withUnsafeBytes(of: p.littleEndian, Array.init)) }
        body.append(out)
        let sent = body.withUnsafeBytes { send(fd, $0.baseAddress, $0.count, 0) }
        guard sent == body.count else { return nil }
        return frame()
    }

    private func frame() -> (code: UInt16, params: [UInt32], data: Data)? {
        guard let head = read(4) else { return nil }
        let length = Int(head.withUnsafeBytes { $0.loadUnaligned(as: UInt32.self) }.littleEndian)
        guard (4...(1 << 22)).contains(length), let body = read(length) else { return nil }
        let code = body.withUnsafeBytes { $0.loadUnaligned(as: UInt16.self) }.littleEndian
        let count = Int(body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 2, as: UInt16.self) }.littleEndian)
        guard length >= 4 + 4 * count else { return nil }
        let params = (0..<count).map { i in
            body.withUnsafeBytes { $0.loadUnaligned(fromByteOffset: 4 + 4 * i, as: UInt32.self) }.littleEndian
        }
        return (code, params, body.subdata(in: (4 + 4 * count)..<length))
    }

    private func read(_ count: Int) -> Data? {
        var out = Data(count: count)
        var have = 0
        while have < count {
            let got = out.withUnsafeMutableBytes { recv(fd, $0.baseAddress! + have, count - have, 0) }
            guard got > 0 else { return nil }
            have += got
        }
        return out
    }
}
