"""Read settings 82, 447, 31, 19 (current and stored) over MTP, no root. Run in a checkout with uv run python."""
import json, sys
from pathlib import Path
from epm2mod import camshell, camrecipes, camprim, macptp
allow = camshell.AllowList.load(json.loads(Path("data/cam/allow.json").read_text()))
link = macptp.open_mtp(allow)
try:
    cam = camrecipes.Cam(link, say=lambda t: None)
    camrecipes.open_session(cam)
    out = {f"{i}{'s' if s else 'c'}": camprim.get_setting(link, i, stored=s) for i in (82, 447, 31, 19) for s in (False, True)}
finally:
    link.close()
print("READ", json.dumps(out))
