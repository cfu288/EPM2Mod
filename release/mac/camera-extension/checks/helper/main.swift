// helper-check: the camera helper's request loop (ptp_helper.swift's `answer`) against a fake camera, with no camera
// and no ImageCaptureCore session. build.sh compiles it with ptp_helper.swift up to its program part.
//
//   helper-check [REQUESTS [BYTES]]   default 3000 requests of 65536 bytes, about 100 s of the webcam's reads
//
// A client sends REQUESTS peeks over a socket pair; the fake camera answers each with BYTES bytes. The check fails
// when the process's memory grew by more than 6 KB a request. With no autorelease pool per request the loop kept
// about 16 KB a request, of any size (this check, 2026-12-18): the soak's helper grew from 16 MB to 1,534 MB in 30 min.

import Darwin
import Foundation

func footprint() -> Int {
    var info = task_vm_info_data_t()
    var count = mach_msg_type_number_t(MemoryLayout<task_vm_info_data_t>.size / MemoryLayout<natural_t>.size)
    let kr = withUnsafeMutablePointer(to: &info) {
        $0.withMemoryRebound(to: integer_t.self, capacity: Int(count)) { task_info(mach_task_self_, task_flavor_t(TASK_VM_INFO), $0, &count) }
    }
    return kr == KERN_SUCCESS ? Int(info.phys_footprint) : -1
}

let args = CommandLine.arguments
let requests = args.count > 1 ? Int(args[1])! : 3000
let bytes = args.count > 2 ? Int(args[2])! : 65536

var fds: [Int32] = [0, 0]
guard socketpair(AF_UNIX, SOCK_STREAM, 0, &fds) == 0 else { print("FAIL: no socket pair"); exit(1) }
let server = FileHandle(fileDescriptor: fds[0], closeOnDealloc: true)
let client = Pipe(FileHandle(fileDescriptor: fds[1], closeOnDealloc: false),
                  FileHandle(fileDescriptor: fds[1], closeOnDealloc: false))

// The fake camera: each answer a new buffer, as ImageCaptureCore's completion hands over a new NSData each time.
var answered = 0
func fakeSend(_ code: UInt16, _ params: [UInt32], _ out: Data) -> Result<(UInt16, [UInt32], Data), Error> {
    answered += 1
    var data = Data(count: bytes)
    data[0] = UInt8(truncatingIfNeeded: answered)
    return .success((0x2001, [], data))
}

let done = DispatchSemaphore(value: 0)
Thread {
    answer(Pipe(server, server), heard: { Data() }, send: fakeSend)
    done.signal()
}.start()

var before = 0
for i in 0..<requests {
    if i == 100 { before = footprint() }  // after the first buffers and the thread's start
    let full = autoreleasepool { () -> Bool in  // the client's own buffers are not the helper's
        client.write(0x9484, [0xA0000000, UInt32(bytes)], Data())
        guard let (code, _, data) = client.read() else { return false }
        return code == 0x2001 && data.count == bytes
    }
    if !full { print("FAIL: request \(i) got no full answer"); exit(1) }
}
shutdown(fds[1], SHUT_WR)
done.wait()
let grown = footprint() - before
let limit = (requests - 100) * 6144
let mb = { (n: Int) in String(format: "%.1f MB", Double(n) / 1_048_576) }
if grown > limit {
    print("FAIL: memory grew \(mb(grown)) over \(requests - 100) answers of \(bytes) bytes (limit \(mb(limit)))")
    exit(1)
}
print("PASS: memory grew \(mb(grown)) over \(requests - 100) answers of \(bytes) bytes (limit \(mb(limit)))")
