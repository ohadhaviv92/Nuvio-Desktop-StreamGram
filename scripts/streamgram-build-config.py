#!/usr/bin/env python3
"""Create the allowlisted StreamGram environment bundled in the desktop app."""
import json
import os
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
CREDENTIALS = ("TELEGRAM_API_ID", "TELEGRAM_API_HASH", "TMDB_BEARER_TOKEN")
VISIBILITY = "STREAMGRAM_EMBEDDED_SHOW_ENV_CREDENTIALS"


def build_config(environ, root=ROOT):
    enabled = environ.get("STREAMGRAM_BUNDLE_CREDENTIALS", "0")
    if enabled not in ("0", "1"):
        raise ValueError("STREAMGRAM_BUNDLE_CREDENTIALS must be 0 or 1")
    values = {}
    # Do not even read a credentials file for a build that opts out.
    if enabled == "1":
        file = Path(environ.get("STREAMGRAM_ENV_FILE") or root / "streamgram.env.local")
        if file.exists():
            for line in file.read_text().splitlines():
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                key, separator, value = line.partition("=")
                key, value = key.strip(), value.strip()
                if not separator or key not in (*CREDENTIALS, VISIBILITY):
                    raise ValueError("Unsupported entry in StreamGram env file; use streamgram.env.example")
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[key] = value
        for key in (*CREDENTIALS, VISIBILITY):
            if key in environ:
                values[key] = environ[key].strip()
        missing = [key for key in CREDENTIALS if not values.get(key)]
        if missing:
            raise ValueError("Missing StreamGram credentials: " + ", ".join(missing))
        if not re.fullmatch(r"[1-9][0-9]*", values[CREDENTIALS[0]]) or int(values[CREDENTIALS[0]]) > 2147483647:
            raise ValueError("TELEGRAM_API_ID must be a positive 32-bit integer")
        if not re.fullmatch(r"[a-fA-F0-9]{32}", values[CREDENTIALS[1]]):
            raise ValueError("TELEGRAM_API_HASH must contain 32 hexadecimal characters")
    visibility = environ.get(VISIBILITY, values.get(VISIBILITY, "0"))
    if visibility not in ("0", "1"):
        raise ValueError(f"{VISIBILITY} must be 0 or 1")
    return {"STREAMGRAM_EMBEDDED": "1", VISIBILITY: visibility,
            **{key: values.get(key, "") for key in CREDENTIALS}}


if __name__ == "__main__":
    try:
        config = build_config(os.environ)
    except ValueError as error:
        raise SystemExit(str(error))
    print("Validated StreamGram build configuration (credential values not logged).")
