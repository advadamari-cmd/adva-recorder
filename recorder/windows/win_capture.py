"""Adva Recorder · call recorder for Windows.

(c) 2026 Adva Kedmi Damari. All rights reserved.

Records what the computer plays (the other side of a WhatsApp desktop / Meet / Zoom call, through WASAPI loopback of the
default speakers) and the default microphone (the owner), at the same time. Nothing changes in the sound settings and the
speakers keep playing. Writes <base>.system.wav and <base>.mic.wav (16-bit, 48 kHz, mono). The launcher
(record_call.py) merges them into one stereo file, left = owner, right = the other side.

    win_capture.py <output base path>      stops when the file <base>.stop appears (written by the launcher)

Prints RECORDING once both devices are open, and SAVED when the files are closed.
"""
from __future__ import annotations

import sys
import threading
import time
import wave
from pathlib import Path

RATE = 48000
BLOCK = 4800  # 0.1 s


def capture(device, out: Path, stop: threading.Event, ready: threading.Event, errors: list) -> None:
    import numpy as np
    try:
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(RATE)
            with device.recorder(samplerate=RATE, channels=1, blocksize=BLOCK) as rec:
                ready.set()
                while not stop.is_set():
                    data = rec.record(numframes=BLOCK)  # float32, shape (frames, 1)
                    pcm = np.clip(data[:, 0], -1.0, 1.0)
                    w.writeframes((pcm * 32767).astype("<i2").tobytes())
    except Exception as e:  # a device that disappears mid-call (headset unplugged) must not lose the other side
        errors.append(f"{out.name}: {e!r}")
        ready.set()


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: win_capture.py <output base path>", file=sys.stderr)
        return 2
    import soundcard as sc

    base = Path(sys.argv[1])
    flag = Path(f"{base}.stop")
    flag.unlink(missing_ok=True)
    speaker = sc.default_speaker()
    loop = sc.get_microphone(id=speaker.id, include_loopback=True)
    mic = sc.default_microphone()

    stop = threading.Event()
    errors: list[str] = []
    jobs = []
    for dev, suffix in ((mic, "mic"), (loop, "system")):
        ready = threading.Event()
        t = threading.Thread(target=capture, args=(dev, Path(f"{base}.{suffix}.wav"), stop, ready, errors), daemon=True)
        t.start()
        ready.wait(timeout=10)
        jobs.append(t)
    if len(errors) == 2:
        print("PERMISSION_OR_START_ERROR: " + " | ".join(errors), file=sys.stderr)
        return 3
    for e in errors:  # one side only: the launcher tells the owner which one is missing
        print("MISSING " + ("mic" if ".mic.wav" in e else "system"))
    print("RECORDING", flush=True)
    while not flag.exists():
        time.sleep(0.2)
    stop.set()
    for t in jobs:
        t.join(timeout=5)
    flag.unlink(missing_ok=True)
    for e in errors:
        print("DEVICE_ERROR: " + e, file=sys.stderr)
    print("SAVED", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
