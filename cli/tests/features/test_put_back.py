"""The camera after a test session: as its owner left it (envs.CameraEnv.back, ``epm2mod camera restore``)."""

from __future__ import annotations

from envs import differs
from featurecases import HOME, WRITTEN, CameraCase, case

from epm2mod import camcard
from epm2mod.testcases import CAMERA

#: The shooting mode A, as the mode dial has it.
A = 2


@case(
    "camera restore",
    on=CAMERA,
    seconds=90,
    covers=["put_back/session-end", "put_back/file-of-a-test"],
)
def test_session_end(c: CameraCase) -> None:
    """After a test session my camera has my settings, my shooting mode and my card again."""
    if camcard.can_write(c.lab.peek):
        names = c.env.root()
        c.require(f"no {WRITTEN[0]} on the card", WRITTEN[0] not in names, names)
    mine = c.env.found()
    now = {i: mine["settings"][str(i)][0] for i in (2, 10)}
    c.put({2: 0 if now[2] == 170 else 170, 10: 1 if now[10] == 4 else 4})
    c.lab.mode("S" if mine["dial"] == A else "A")
    dial = c.lab.dial()
    c.require("another shooting mode than mine", dial != mine["dial"], dial)
    if camcard.can_write(c.lab.peek):
        c.env.write_card_file(*WRITTEN)
    c.measure("what the end of a session reports as left", c.env.back(), [])
    now_all = c.env.state()
    c.measure("what is not mine", differs(mine, now_all), [])
    c.measure("the test's file on the card", WRITTEN[0] in c.env.root(), False)
    # this is not the state between the cases: the next one makes that again
    c.state, c.after_set_up = mine, now_all
    c.env.kept.pop(HOME, None)
