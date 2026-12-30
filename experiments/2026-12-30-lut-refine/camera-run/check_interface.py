"""The runner's calls against the real Camera of a checkout: python check_interface.py (with that checkout's environment)"""
import inspect
from epm2mod import camphoto, camrecipes, lutcheck
from epm2mod.camera import Camera, File
want = dict(sync=0, files=0, _look_pack=0, snapshot=0, restore=2, photo_info=1, remove_file=1, health=0, load_looks=1, write_card=1, restart=0, develop=3, take_off=2)
for name, n in want.items(): inspect.signature(getattr(Camera, name)).bind(None, *range(n))
inspect.signature(Camera.connect).bind(None, wait=60, say=print)
assert {"handle", "name", "size"} <= set(File.__dataclass_fields__) and "taken" in camphoto.Photo.__dataclass_fields__
assert {"level", "sensor", "attention"} <= set(camrecipes.Temperature.__dataclass_fields__) and hasattr(lutcheck, "_de") and lutcheck.DEVELOP[9] == 0
print("the runner's calls fit this checkout's Camera")
