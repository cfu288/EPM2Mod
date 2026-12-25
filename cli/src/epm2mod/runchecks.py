"""The seal of a saved camera record: a hash of its content, so an edited record shows (``camruns``, ``regression``). The
module needs only the standard library."""

from __future__ import annotations

import hashlib
import json
from typing import Any

#: A record: a JSON object.
Run = dict[str, Any]


def digest(doc: Run) -> str:
    """The sha256 of a run file's JSON without its ``sha256`` field."""
    body = {k: v for k, v in doc.items() if k != "sha256"}
    return hashlib.sha256(
        json.dumps(body, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def seal(doc: Run) -> Run:
    """Return ``doc`` with its ``sha256``."""
    return dict(doc, sha256=digest(doc))
