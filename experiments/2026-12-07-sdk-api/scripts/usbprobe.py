"""Ask an E-PM2 over USB whether its factory PTP responder (ADJ) answers. Sends one harmless shell line, reads its output.

Ran on the owner's camera on 2026-12-07 (NOTES section 7). Run it on a computer with the camera connected in USB
mode Storage (--no-project and PYTHONDONTWRITEBYTECODE: root writes nothing into the checkout):

    sudo env PYTHONDONTWRITEBYTECODE=1 "$(command -v uv)" run --no-project --with pyusb --with libusb-package \
        python usbprobe.py                                  # the line `help`
    sudo env PYTHONDONTWRITEBYTECODE=1 "$(command -v uv)" run --no-project --with pyusb --with libusb-package \
        python usbprobe.py --line "sdk api l01"

Steps, each stops the run when it fails:
  1. find the camera: Olympus vendor id 0x07B4, product id 0x012E (the id the firmware gives USB types 0 and 5)
  2. take the mass-storage interface from the operating system (needs root on macOS)
  3. PTP OpenSession (0x1002), wrapped in the Olympus SCSI commands 0xC0-0xC4 (libgphoto2 camlibs/ptp2/olympus-wrap.c)
  4. op 0x902B sub-op 15, flag 1: one shell line, its console text captured
  5. op 0x902A sub-op 47: read the captured text back
  6. CloseSession (0x1003)

Only the lines in ALLOW are sent: each was run in the emulator and only reads. Never add a line that writes, erases,
formats, updates firmware, starts a life test, or uses 0x902B sub-op 14 (flash access).
"""

import argparse
import struct
import sys

ALLOW = {
    "help",  # U_SHELL prints its 54 command family names; calls no camera API
    "sdk api l01",  # Maintenance::getApiVersion: prints three numbers
    "sdk api A21",  # CameraCommon::getModeDialState
    "sdk api A27",  # CameraCommon::getTemperatureState
    "sdk api E01",  # DateCtrl::getCurrentDateTime
    "sdk api F01",  # MediaCtrl::getExistMedia
    "sdk api l04",  # Maintenance::getShippingInfo: five flags, MENU_BUTTON is the debug-menu gate
    "sdk api l06",  # Maintenance::getMaintenanceData: release (shutter) count, strobe, cleaning, live view counters
}
VID, PID = 0x07B4, 0x012E
OPEN, CLOSE, SHELL, READBACK = 0x1002, 0x1003, 0x902B, 0x902A


class Wrap:
    """PTP over the Olympus mass-storage wrapper: a bulk-only CBW with a vendor CDB 0xC0+n, data, then a CSW."""

    def __init__(self, dev, intf, ep_out, ep_in):
        self.dev, self.intf, self.out, self.inn, self.tag, self.tid = dev, intf, ep_out, ep_in, 0x42424242, 0

    def scsi(self, n, to_dev, data=b"", length=0):
        size = len(data) if to_dev else length
        cdb = bytes([0xC0 | n]) + bytes(8) + struct.pack("<I", size) + bytes(3)
        cbw = b"USBC" + struct.pack("<IIBBB", self.tag, size, 0 if to_dev else 0x80, 0, 12) + cdb
        self.tag += 1
        self.out.write(cbw)
        got = b""
        if to_dev and data:
            self.out.write(data)
        elif not to_dev and size:
            got = bytes(self.inn.read(size, timeout=5000))
        csw = bytes(self.inn.read(13, timeout=5000))
        if csw[:4] != b"USBS" or csw[12] != 0:
            raise RuntimeError(f"SCSI 0x{0xC0 | n:02X}: status {csw.hex()} (the camera refused the command)")
        return got

    def request(self, code, params, send=None, receive=False):
        """One PTP transaction; return (response code, response params, data received)."""
        req = struct.pack("<IHHI", 12 + 4 * len(params), 1, code, self.tid) + b"".join(struct.pack("<I", p) for p in params)
        self.scsi(0, True, req)
        data = b""
        if send is not None:
            self.scsi(1, True, struct.pack("<IHHI", 12 + len(send), 2, code, self.tid) + send)
        if receive:
            head = self.scsi(4, False, length=64)
            n = struct.unpack_from("<I", head, 12)[0]
            data = self.scsi(2, False, length=n)[12:]
        resp = self.scsi(3, False, length=64)
        length, _, rcode, _ = struct.unpack_from("<IHHI", resp)
        rparams = [struct.unpack_from("<I", resp, 12 + 4 * i)[0] for i in range(max(0, (length - 12) // 4))]
        self.tid += 1
        return rcode, rparams, data


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--line", default="help")
    a = ap.parse_args()
    if a.line not in ALLOW:
        sys.exit(f"refused: {a.line!r} is not in the allow-list")
    import usb.core  # pyusb
    import usb.util

    try:  # a bundled libusb: pyusb does not search Homebrew's folder on Apple silicon
        import libusb_package

        backend = libusb_package.get_libusb1_backend()
    except ImportError:
        backend = None
    dev = usb.core.find(idVendor=VID, idProduct=PID, backend=backend)
    if dev is None:
        everything = usb.core.find(find_all=True, backend=backend)
        found = [f"{d.idVendor:04x}:{d.idProduct:04x}" for d in everything if d.idVendor == VID]
        sys.exit(f"step 1: no camera 07b4:012e (Olympus devices seen: {found or 'none'}). Choose Storage on the camera")
    print("step 1: camera found", f"{dev.idVendor:04x}:{dev.idProduct:04x}")
    intf = dev.get_active_configuration()[(0, 0)]
    if dev.is_kernel_driver_active(intf.bInterfaceNumber):
        dev.detach_kernel_driver(intf.bInterfaceNumber)
    usb.util.claim_interface(dev, intf.bInterfaceNumber)
    eps = {usb.util.endpoint_direction(e.bEndpointAddress): e for e in intf}
    w = Wrap(dev, intf, eps[usb.util.ENDPOINT_OUT], eps[usb.util.ENDPOINT_IN])
    print("step 2: interface", intf.bInterfaceNumber, "class", intf.bInterfaceClass, "taken")
    try:
        rc, _, _ = w.request(OPEN, [1])
        print(f"step 3: OpenSession -> 0x{rc:04X}")
        if rc != 0x2001:
            sys.exit("step 3 failed: the ADJ responder did not open a session")
        rc, rp, _ = w.request(SHELL, [15, 1], send=a.line.encode("latin-1"))
        print(f"step 4: 0x902B/15 {a.line!r} -> 0x{rc:04X} params {rp}")
        rc, _, text = w.request(READBACK, [47], receive=True)
        print(f"step 5: 0x902A/47 -> 0x{rc:04X}, {len(text)} bytes:")
        print(text.rstrip(b"\0").decode("latin-1"))
    finally:
        try:
            print(f"step 6: CloseSession -> 0x{w.request(CLOSE, [])[0]:04X}")
        finally:
            usb.util.release_interface(dev, intf.bInterfaceNumber)
            usb.util.dispose_resources(dev)
    return 0


if __name__ == "__main__":
    sys.exit(main())
