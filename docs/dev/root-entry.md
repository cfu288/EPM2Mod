# Root entry

On macOS, the camera's USB mode Storage needs root. Two camera steps happen there: the switch from Storage back to
MTP, and the firmware write on a build that has no update operations in MTP. The root entry runs only these two steps.
It is a copy of this repository that only root can change, and two sudoers lines allow exactly its two command lines:

```text
sudo -n /opt/epm2mod/bin/epm2mod-root usb-switch mtp
sudo -n /opt/epm2mod/bin/epm2mod-root flash < FRAMED-IMAGE
```

You never type these yourself: `epm2mod camera usb-switch` and `epm2mod camera flash` call them. The root entry
replaces the cable helper `serve.sh` for these two steps. `epm2mod lut camera-check` on macOS still runs its Storage
steps through the cable helper.

## What the root entry refuses

The code is [rootentry.py](../../cli/src/epm2mod/rootentry.py). It opens no camera and refuses in these cases:

- A file or folder of the install, or of the Python it runs, is not owned by root or is writable by another user.
- The command line is not one of the two above.
- The image is not Olympus's firmware, not a camera-tested build of the install, and has no valid CI signature. CI
  signs an image only after its start-up checks passed and the owner approved
  ([camera-shell.md](camera-shell.md#sign-an-image)).
- The image is not E-PM2 firmware.
- The bus holds more than one Olympus device, or the camera is not in USB mode Storage.
- The battery is under 80 %.

It reads its data (the allow-list and the build descriptions) only from the install, never from the current folder.
It sends the write only after the camera's own check of the uploaded image passed.

## Install

You need an admin account on the Mac, and the file `epm2mod-flash-key.pub` from the signing set-up in
[camera-shell.md](camera-shell.md#sign-an-image). Pick the commit to install (`COMMIT` below), usually the head of
main after the root entry's last change.

1. Install Python 3.12 with the macOS installer from python.org. Then let only root change it:

   ```bash
   sudo chown -R root:wheel /Library/Frameworks/Python.framework
   sudo chmod -R go-w /Library/Frameworks/Python.framework
   ```

2. Copy the code at `COMMIT` and make its Python environment, as root:

   ```bash
   sudo mkdir -p /opt/epm2mod
   sudo -H /usr/bin/git clone https://github.com/cfu288/EPM2Mod.git /opt/epm2mod/src
   sudo -H /usr/bin/git -C /opt/epm2mod/src checkout --detach COMMIT
   sudo -H /Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m venv /opt/epm2mod/venv
   sudo -H /opt/epm2mod/venv/bin/python3 -m pip install --require-hashes --no-deps -r /opt/epm2mod/src/tools/root/requirements.txt
   sudo install -d -o root -g wheel -m 755 /opt/epm2mod/bin
   sudo install -o root -g wheel -m 755 /opt/epm2mod/src/tools/root/epm2mod-root /opt/epm2mod/bin/epm2mod-root
   ```

3. Add CI's public key:

   ```bash
   printf 'epm2mod-ci %s\n' "$(cat /path/to/epm2mod-flash-key.pub)" | sudo tee /opt/epm2mod/allowed_signers > /dev/null
   sudo chown -R root:wheel /opt/epm2mod
   sudo chmod -R go-w /opt/epm2mod
   ```

4. Run `sudo visudo -f /etc/sudoers.d/epm2mod` and put in these lines, with your short user name for `USER`.
   `always_set_home` makes the entry run with root's home folder, not yours:

   ```text
   Defaults!/opt/epm2mod/bin/epm2mod-root always_set_home
   USER ALL=(root) NOPASSWD: /opt/epm2mod/bin/epm2mod-root usb-switch mtp
   USER ALL=(root) NOPASSWD: /opt/epm2mod/bin/epm2mod-root flash
   ```

5. Check the install. The first command prints the two command lines; the second, with the camera unplugged, prints
   `the bus holds 0 Olympus devices` and exits 5. Any message about a file that is not owned by root names the file
   to fix:

   ```bash
   sudo -l | grep epm2mod-root
   sudo -n /opt/epm2mod/bin/epm2mod-root usb-switch mtp; echo "exit $?"
   ```

## Update

Update the install when the root entry's code, the allow-list or the camera-tested builds change. Name the new commit
`COMMIT`:

```bash
sudo -H /usr/bin/git -C /opt/epm2mod/src fetch origin
sudo -H /usr/bin/git -C /opt/epm2mod/src checkout --detach COMMIT
sudo -H /opt/epm2mod/venv/bin/python3 -m pip install --require-hashes --no-deps -r /opt/epm2mod/src/tools/root/requirements.txt
sudo install -o root -g wheel -m 755 /opt/epm2mod/src/tools/root/epm2mod-root /opt/epm2mod/bin/epm2mod-root
sudo chown -R root:wheel /opt/epm2mod
sudo chmod -R go-w /opt/epm2mod
```
