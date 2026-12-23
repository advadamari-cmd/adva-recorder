"""Adva Recorder engine: config, platform, Hebrew transcription, transcript files.

(c) 2026 Adva Kedmi Damari. All rights reserved.

Runs on macOS (Apple Silicon uses MLX on the GPU) and Windows / Linux (faster-whisper, NVIDIA GPU or CPU).
Every path comes from config.json next to this folder. Nothing here sends audio anywhere.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config.json"
MEDIA = {".m4a", ".mp3", ".wav", ".aac", ".ogg", ".opus", ".flac", ".amr", ".3gp", ".caf", ".webm", ".oga",
         ".mp4", ".mov", ".m4v", ".mkv", ".avi"}
VIDEO = {".mp4", ".mov", ".m4v", ".mkv", ".avi", ".webm"}

# Same Hebrew model (ivrit.ai, large-v3-turbo) in two formats, one per engine.
MODELS = {
    "mlx": "mlx-community/ivrit-ai-whisper-large-v3-turbo-mlx",
    "ctranslate2": "ivrit-ai/whisper-large-v3-turbo-ct2",
}


# Windows: no black window flashes when a program without a console runs ffmpeg
QUIET = {"creationflags": 0x08000000} if platform.system() == "Windows" else {}
if platform.system() == "Windows":  # ffmpeg from winget lives here; a shortcut or the night task may have an old PATH
    os.environ["PATH"] += os.pathsep + os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")


def utf8() -> None:
    for s in (sys.stdout, sys.stderr):
        try:
            s.reconfigure(encoding="utf-8")
        except AttributeError:
            pass


def os_name() -> str:
    return {"Darwin": "mac", "Windows": "windows"}.get(platform.system(), "linux")


def apple_silicon() -> bool:
    return os_name() == "mac" and platform.machine() == "arm64"


def load_config() -> dict:
    if not CONFIG.exists():
        raise SystemExit(f"Missing {CONFIG}. Copy config.example.json to config.json and fill it in.")
    cfg = json.loads(CONFIG.read_text(encoding="utf-8"))
    base = Path(os.path.expandvars(os.path.expanduser(cfg["root"])))
    cfg["root"] = base
    for key, default in (("inbox", "נכנס"), ("archive", "ארכיון"), ("transcripts", "תמלולים"),
                         ("summaries", "סיכומים")):
        cfg[key] = base / cfg.get(key, default)
    return cfg


def secret(name: str) -> str | None:
    """Environment first, then the project's root .env (AIOS rule), then the OS keychain."""
    if os.environ.get(name):
        return os.environ[name]
    for env in (ROOT / ".env", ROOT.parent.parent / ".env"):
        if env.exists():
            for line in env.read_text(encoding="utf-8").splitlines():
                k, _, v = line.partition("=")
                if k.strip() == name and v.strip():
                    return v.strip().strip('"').strip("'")
    try:
        import keyring
        return keyring.get_password("adva-recorder", name)
    except Exception:
        return None


# ---------- audio ----------

def duration(path: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)],
                       capture_output=True, text=True, **QUIET)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return 0.0


def channels(path: Path) -> int:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=channels",
                        "-of", "csv=p=0", str(path)], capture_output=True, text=True, **QUIET)
    try:
        return int(r.stdout.strip().splitlines()[0])
    except (ValueError, IndexError):
        return 1


def to_wav(src: Path, dst: Path, channel: int | None = None) -> Path:
    """Any audio or video -> 16 kHz mono wav. channel=0/1 keeps only the left/right side of a stereo call."""
    af = ["-af", f"pan=mono|c0=c{channel}"] if channel is not None else ["-ac", "1"]
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-vn", *af, "-ar", "16000", str(dst)], check=True, **QUIET)
    return dst


# ---------- transcription ----------

@dataclass
class Seg:
    start: float
    end: float
    text: str
    speaker: str = ""


class Transcriber:
    def __init__(self, cfg: dict):
        t = cfg.get("transcription", {})
        if t.get("mode", "local") == "cloud":
            raise SystemExit("transcription.mode is 'cloud' but no cloud provider is built yet. "
                             "Set it back to 'local' in config.json.")
        want = cfg.get("engine") or t.get("local_engine", "auto")
        self.lang = cfg.get("language", "he")
        if want == "mlx" or (want == "auto" and apple_silicon()):
            self.kind = "mlx"
        else:
            self.kind = "ctranslate2"
        self.model_name = cfg.get("model") or MODELS[self.kind]
        self._model = None

    def download(self) -> None:
        """Fetch the transcription model now, so the first night does not wait for it."""
        if self.kind == "mlx":
            from huggingface_hub import snapshot_download
            snapshot_download(self.model_name)
        else:
            from faster_whisper import download_model
            download_model(self.model_name)

    def _faster(self):
        if self._model is None:
            from faster_whisper import WhisperModel
            try:
                self._model = WhisperModel(self.model_name, device="cuda", compute_type="float16")
            except Exception:
                self._model = WhisperModel(self.model_name, device="cpu", compute_type="int8")
        return self._model

    def run(self, wav: Path) -> list[Seg]:
        import wave
        import numpy as np
        with wave.open(str(wav)) as w:  # our own 16 kHz mono wav; avoids PyAV version clashes
            audio = np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0
        if self.kind == "mlx":
            # MLX Whisper alone sometimes skips 10-20 seconds on long input. Cut at pauses into short chunks
            # (voice activity detection) and transcribe each one, so nothing is skipped and silence is not "heard".
            import mlx_whisper
            raw = []
            for a, b in speech_chunks(audio):
                out = mlx_whisper.transcribe(audio[a:b], path_or_hf_repo=self.model_name, language=self.lang,
                                             condition_on_previous_text=False)
                off = a / 16000
                raw += [(s["start"] + off, s["end"] + off, s["text"]) for s in out["segments"]]
        else:
            segs, _ = self._faster().transcribe(audio, language=self.lang, vad_filter=True, beam_size=5,
                                                condition_on_previous_text=False)
            raw = [(s.start, s.end, s.text) for s in segs]
        return clean(raw)


def speech_chunks(audio, max_sec: float = 25.0) -> list[tuple[int, int]]:
    """Speech regions (Silero VAD, bundled with faster-whisper) merged into chunks of up to max_sec."""
    from faster_whisper.vad import VadOptions, get_speech_timestamps
    sr, pad = 16000, 3200  # 0.2 s padding on each side
    regions = get_speech_timestamps(audio, VadOptions(min_silence_duration_ms=400))
    chunks: list[list[int]] = []
    for r in regions:
        a, b = max(0, r["start"] - pad), min(len(audio), r["end"] + pad)
        if chunks and b - chunks[-1][0] <= max_sec * sr:
            chunks[-1][1] = b
        else:
            chunks.append([a, b])
    return [(a, b) for a, b in chunks]


NOISE = {"תודה רבה.", "תודה רבה", "תודה שצפיתם.", "תודה שצפיתם", "כתוביות על ידי", "תמלול"}


def clean(raw) -> list[Seg]:
    """Drop Whisper's invented lines on silence: the same sentence three times in a row, and known filler."""
    out: list[Seg] = []
    for a, b, t in raw:
        t = t.strip()
        if not t:
            continue
        if len(out) >= 2 and out[-1].text == t and out[-2].text == t:
            continue
        if t in NOISE and (b - a) < 3 and out and out[-1].text in NOISE:
            continue
        out.append(Seg(a, b, t))
    return out


def read_wav(wav: Path):
    import wave
    import numpy as np
    with wave.open(str(wav)) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768.0


def transcribe_file(src: Path, tr: Transcriber, speakers: dict[int, str] | None = None,
                    diarize: bool = False, num_speakers: int | None = None) -> list[Seg]:
    """Stereo calls from our computer recorder: left = owner, right = the other side -> transcribe each side.
    Everything else: one track; with diarize=True every line gets "דובר N" (who spoke when)."""
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        if speakers and channels(src) == 2:
            segs: list[Seg] = []
            for ch, who in speakers.items():
                for s in tr.run(to_wav(src, tmp / f"c{ch}.wav", ch)):
                    s.speaker = who
                    segs.append(s)
            return sorted(segs, key=lambda s: s.start)
        wav = to_wav(src, tmp / "a.wav")
        segs = tr.run(wav)
        if diarize and segs:
            from speakers import diarize as who_when, label, match_names
            audio = read_wav(wav)
            turns = who_when(audio, num_speakers)
            if len({t[2] for t in turns}) > 1:
                label(segs, turns, match_names(audio, turns))
        return segs


# ---------- output ----------

def ts(t: float) -> str:
    t = int(t)
    return f"{t // 3600}:{t % 3600 // 60:02d}:{t % 60:02d}" if t >= 3600 else f"{t // 60:02d}:{t % 60:02d}"


def transcript_text(segs: list[Seg]) -> str:
    lines, last = [], None
    for s in segs:
        who = f"**{s.speaker}:** " if s.speaker and s.speaker != last else ""
        last = s.speaker or last
        lines.append(f"[{ts(s.start)}] {who}{s.text}")
    return "\n".join(lines)


class Index:
    """<transcripts>/index.json: one entry per recording (source, transcript, length, status)."""

    def __init__(self, cfg: dict):
        self.path = cfg["transcripts"] / "index.json"
        self.data = json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else {}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.path)


def move(src: Path, dst: Path) -> Path:
    """Move without ever overwriting: a name that exists gets (2), (3)..."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    final, n = dst, 2
    while final.exists():
        final = dst.with_name(f"{dst.stem} ({n}){dst.suffix}")
        n += 1
    shutil.move(str(src), str(final))
    return final
