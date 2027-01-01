# Camera log: messages in RAW Data Edit (2027-01-01)

Both builds are on top of `raw-edit-colors-9`. The notes are in [experiments/2027-01-01-baking-message](../../experiments/2027-01-01-baking-message/NOTES.md).

| Date | Build | Image sha256 (Disable IBIS) | Result |
|---|---|---|---|
| 2027-01-01 | `data/builds/baking-1.json`, label 2027.04.15: the messages "Baking" and "Out for delivery", and the row Baking Message | `94a11569dea710f9e06e21052b3d762fcca5ee48b988f52575f43d924d836768` | Installed on the test camera at 03:13 UTC, with the settings and film simulations as before. The Pi camera saw OK 71 s after the write, and the servo pressed ON/OFF. The case `on_the_camera` passes: the box says "Baking", "Out for delivery", and with the row Off "Busy" twice. The two JPEGs have the same pixels |
| 2027-01-01 | `data/builds/baking-2.json`, label 2027.04.17: baking-1 with a loaf and a bicycle beside the words | `5b9f4902ea7ceb39881dbe8957097ad7e3378e068c036116338a71c6d0334881` | Installed on the test camera at 03:37 UTC, over baking-1, with the settings and film simulations as before. The case `on_the_camera` passes, with the same four texts and the same pixels. A recording of the screen shows both symbols clearly. Its first run failed in the test script, which called a recording function that the tools on the Pi did not have. Not checked on the camera: ART BKT, other languages, and the other screens with this box. The full emulator set was not run |
