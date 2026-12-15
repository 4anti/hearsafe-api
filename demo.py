"""Create repeatable test recordings or exercise a running server."""
import io
import json
import os
import sys
import wave
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import HTTPError

import numpy as np


def recording(seconds):
    t = np.arange(seconds * 16000) / 16000
    signal = np.sin(2 * np.pi * 440 * t) * (0.5 + 0.4 * np.sin(2 * np.pi * 3 * t))
    out = io.BytesIO()
    with wave.open(out, "wb") as wav:
        wav.setparams((1, 2, 16000, 0, "NONE", ""))
        wav.writeframes((signal * 32767).astype("<i2").tobytes())
    return out.getvalue()


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent.parent / "lab-samples"
    folder.mkdir(exist_ok=True)
    durations = {f"tone-{n}s.wav": n for n in (1, 10, 60)}
    for seconds in durations.values():
        (folder / f"tone-{seconds}s.wav").write_bytes(recording(seconds))
    (folder / "broken.wav").write_bytes(b"invalid header")
    for path in sorted(folder.glob("*.wav")):
        if path.name not in durations and path.name != "broken.wav":
            continue
        print(path.name)
        for _ in range(int(sys.argv[1]) if len(sys.argv) > 1 else 0):
            port = int(os.getenv("API_PORT", "8000"))
            req = Request(f"http://127.0.0.1:{port}/analyze", data=path.read_bytes(),
                          headers={"Content-Type": "audio/wav"})
            try:
                with urlopen(req, timeout=15) as response:
                    result = json.load(response)
                    if path.name == "broken.wav" or result["duration_seconds"] != durations[path.name]:
                        raise RuntimeError(f"Unexpected analysis for {path.name}")
                    print(response.status, result["request_id"])
            except HTTPError as error:
                if path.name != "broken.wav" or error.code != 422:
                    raise
                print(error.code, error.read())
