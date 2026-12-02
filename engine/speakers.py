"""Who spoke when: speaker diarization that runs on this computer, with no account and no token.

(c) 2026 Adva Kedmi Damari. All rights reserved.

Models (downloaded once into build/adva-recorder/models/ by `process.py setup`):
  - pyannote segmentation 3.0, ONNX export (MIT) from the sherpa-onnx project
  - 3D-Speaker ERes2Net speaker embedding (Apache-2.0)
The result is "דובר 1", "דובר 2"... Real names are given afterwards by the skill (calendar, file name, the call itself).
"""
from __future__ import annotations

import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MODELS = ROOT / "models"
SEG = MODELS / "sherpa-onnx-pyannote-segmentation-3-0" / "model.onnx"
EMB = MODELS / "3dspeaker_speech_eres2net_base_sv_zh-cn_3dspeaker_16k.onnx"
REL = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
SEG_URL = f"{REL}/speaker-segmentation-models/sherpa-onnx-pyannote-segmentation-3-0.tar.bz2"
EMB_URL = f"{REL}/speaker-recongition-models/{EMB.name}"


def ensure_models() -> None:
    import tarfile
    MODELS.mkdir(exist_ok=True)
    if not SEG.exists():
        tgz = MODELS / "seg.tar.bz2"
        urllib.request.urlretrieve(SEG_URL, tgz)
        with tarfile.open(tgz) as t:
            t.extractall(MODELS, filter="data")
        tgz.unlink()
    if not EMB.exists():
        urllib.request.urlretrieve(EMB_URL, EMB)


def diarize(audio, num_speakers: int | None = None, threshold: float = 0.6) -> list[tuple[float, float, int]]:
    """audio: 16 kHz mono float32 numpy array. Returns [(start, end, speaker_index)] sorted by time."""
    import sherpa_onnx
    ensure_models()
    cfg = sherpa_onnx.OfflineSpeakerDiarizationConfig(
        segmentation=sherpa_onnx.OfflineSpeakerSegmentationModelConfig(
            pyannote=sherpa_onnx.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(SEG))),
        embedding=sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(EMB)),
        clustering=sherpa_onnx.FastClusteringConfig(num_clusters=num_speakers or -1, threshold=threshold),
        min_duration_on=0.3, min_duration_off=0.5)
    if not cfg.validate():
        raise RuntimeError("speaker models are not valid")
    sd = sherpa_onnx.OfflineSpeakerDiarization(cfg)
    result = sd.process(audio).sort_by_start_time()
    return [(r.start, r.end, r.speaker) for r in result]


def label(segs, turns, names: dict[int, str] | None = None) -> None:
    """Give every transcript segment the speaker that overlaps it most. Speakers are numbered by first appearance."""
    order: dict[int, int] = {}
    for _, _, s in turns:
        order.setdefault(s, len(order) + 1)
    for seg in segs:
        best, who = 0.0, None
        for a, b, s in turns:
            ov = min(seg.end, b) - max(seg.start, a)
            if ov > best:
                best, who = ov, s
        if who is None:  # no overlap: nearest turn
            who = min(turns, key=lambda t: min(abs(seg.start - t[1]), abs(seg.end - t[0])))[2] if turns else None
        seg.speaker = ((names or {}).get(who) or f"דובר {order[who]}") if who is not None else ""


# ---------- known voices (voiceprints) ----------
# A voiceprint is a short list of numbers that describes how a voice sounds. It is kept only on this computer
# (work/voices.json, never in git, never uploaded) and lets the engine write "אדווה" instead of "דובר 1".
VOICES = ROOT / "work" / "voices.json"


def _extractor():
    import sherpa_onnx
    ensure_models()
    return sherpa_onnx.SpeakerEmbeddingExtractor(sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(EMB)))


def embed(audio, ext=None):
    import numpy as np
    ext = ext or _extractor()
    st = ext.create_stream()
    st.accept_waveform(16000, audio)
    st.input_finished()
    v = np.array(ext.compute(st), dtype=np.float32)
    return v / (np.linalg.norm(v) + 1e-9)


def load_voices() -> dict:
    import json
    return json.loads(VOICES.read_text(encoding="utf-8")) if VOICES.exists() else {}


def enroll(name: str, audio) -> None:
    import json
    voices = load_voices()
    voices[name] = embed(audio).tolist()
    VOICES.parent.mkdir(parents=True, exist_ok=True)
    VOICES.write_text(json.dumps(voices, ensure_ascii=False), encoding="utf-8")


def match_names(audio, turns, threshold: float = 0.55) -> dict[int, str]:
    """For each diarized speaker, compare their voice to the known voices. Returns {speaker_index: name}."""
    import numpy as np
    voices = {k: np.array(v, dtype=np.float32) for k, v in load_voices().items()}
    if not voices:
        return {}
    ext = _extractor()
    found: dict[int, tuple[str, float]] = {}
    for spk in {t[2] for t in turns}:
        parts = [audio[int(a * 16000):int(b * 16000)] for a, b, s in turns if s == spk and b - a > 0.8]
        if not parts:
            continue
        v = embed(np.concatenate(parts)[: 16000 * 60], ext)
        name, score = max(((n, float(v @ e)) for n, e in voices.items()), key=lambda x: x[1])
        if score >= threshold and (name not in [f[0] for f in found.values()] or score > max(
                f[1] for f in found.values() if f[0] == name)):
            found = {k: f for k, f in found.items() if f[0] != name}
            found[spk] = (name, score)
    return {k: f[0] for k, f in found.items()}
