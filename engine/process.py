"""Adva Recorder command line.

(c) 2026 Adva Kedmi Damari. All rights reserved.

    python engine/process.py inbox                 transcribe everything new in the inbox
    python engine/process.py file <path>           transcribe one file (audio or video), leaves it where it is
    python engine/process.py file-away <key> <topic> "<name>"
                                                   give a transcribed recording its name and topic folder
    python engine/process.py bench <path>          time both engines on one file (Mac)
    python engine/process.py status                what is waiting, what is done
    python engine/process.py names <key> "דובר 1=שם" ...  real names instead of "דובר N"
    python engine/process.py enroll "<name>" <file>   remember a voice (one person talking alone)
    python engine/process.py setup                 download the models once
"""
from __future__ import annotations

import re
import sys
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from core import (MEDIA, VIDEO, Index, Transcriber, duration, load_config, move, transcribe_file,  # noqa: E402
                  transcript_text, ts, utf8)


def header(src: Path, dur: float, engine: str) -> str:
    kind = "וידאו" if src.suffix.lower() in VIDEO else "אודיו"
    made = datetime.fromtimestamp(src.stat().st_mtime).strftime("%Y-%m-%d %H:%M")
    return (f"# {src.stem}\n\n- מקור: {src.name} ({kind})\n- תאריך הקובץ: {made}\n- אורך: {ts(dur)}\n"
            f"- תומלל: {datetime.now():%Y-%m-%d %H:%M} · מנוע: {engine}\n\n---\n\n")


def do_file(cfg: dict, src: Path, tr: Transcriber, index: Index, key: str) -> Path:
    import hashlib
    digest = hashlib.sha1(src.read_bytes()).hexdigest()
    same = next((k for k, v in index.data.items() if v.get("sha1") == digest), None)
    if same:
        # the same file sent twice (Telegram and Drive, or twice in a row): never transcribe or summarize again
        index.data[key] = {"source": str(src), "status": "duplicate", "duplicate_of": same, "sha1": digest,
                           "at": f"{datetime.now():%Y-%m-%d %H:%M}"}
        index.save()
        print(f"DUPLICATE {src.name} = {same} (left in the inbox, not transcribed)", flush=True)
        return None
    t0, dur = time.time(), duration(src)
    stereo = cfg.get("stereo_speakers")  # {"0": "אדווה", "1": "הצד השני"} for computer-recorded calls
    speakers = {int(k): v for k, v in stereo.items()} if stereo and src.parent.name == cfg.get("computer_folder", "מחשב") else None
    segs = transcribe_file(src, tr, speakers, diarize=cfg.get("diarize", True))
    out = cfg["transcripts"] / "חדש" / f"{src.stem}.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(header(src, dur, tr.kind) + transcript_text(segs) + "\n", encoding="utf-8")
    took = time.time() - t0
    index.data[key] = {"source": str(src), "transcript": str(out), "duration_sec": round(dur),
                       "took_sec": round(took), "status": "transcribed", "sha1": digest, "at": f"{datetime.now():%Y-%m-%d %H:%M}"}
    index.save()
    print(f"OK {src.name} | {ts(dur)} audio in {took:.0f}s ({tr.kind}) -> {out}", flush=True)
    return out


ZOOM_PARTICIPANT = re.compile(r"^audio(.+?)\d{6,}$")


def zoom_meetings(cfg: dict, tr: Transcriber, index: Index) -> None:
    """Zoom local recordings. 1) A finished meeting folder in the local Zoom folder (config zoom_local, outside Drive,
    because Zoom keeps writing for minutes) moves into <inbox>/זום. 2) Each meeting there is transcribed: with
    "Record separate audio file for each participant" every line gets the participant's Zoom name, otherwise
    the mixed audio goes through speaker detection."""
    import shutil
    local = cfg.get("zoom_local")
    dest = cfg["inbox"] / "זום"
    if local:
        local = Path(local).expanduser()
        for m in sorted(p for p in local.iterdir() if p.is_dir()) if local.exists() else []:
            files = [f for f in m.rglob("*") if f.is_file()]
            busy = any(f.suffix == ".zoom" for f in files) or not any(f.suffix.lower() in MEDIA for f in files)
            if busy or time.time() - max(f.stat().st_mtime for f in files) < 600:
                continue  # still recording or converting
            dest.mkdir(parents=True, exist_ok=True)
            shutil.move(str(m), str(dest / m.name))
            print(f"zoom: moved {m.name} to the inbox", flush=True)
    for m in sorted(p for p in dest.iterdir() if p.is_dir()) if dest.exists() else []:
        key = f"zoom/{m.name}"
        if key in index.data:
            continue
        t0 = time.time()
        parts = sorted((m / "Audio Record").glob("*.m4a")) if (m / "Audio Record").exists() else []
        mixed = sorted([f for f in m.iterdir() if f.suffix.lower() in MEDIA], key=lambda f: f.stat().st_size)
        segs = []
        if parts:
            for f in parts:
                who = ZOOM_PARTICIPANT.match(f.stem)
                name = who.group(1) if who else f.stem
                for s in transcribe_file(f, tr):
                    s.speaker = name
                    segs.append(s)
            segs.sort(key=lambda s: s.start)
        elif mixed:
            segs = transcribe_file(mixed[0], tr, diarize=cfg.get("diarize", True))
        else:
            continue
        src = parts[0] if parts else mixed[0]
        dur = max((duration(f) for f in (parts or mixed[:1])), default=0)
        out = cfg["transcripts"] / "חדש" / f"זום {m.name}.md"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(header(src, dur, tr.kind).replace(f"# {src.stem}", f"# זום {m.name}", 1)
                       + transcript_text(segs) + "\n", encoding="utf-8")
        index.data[key] = {"source": str(m), "transcript": str(out), "duration_sec": round(dur),
                           "took_sec": round(time.time() - t0), "status": "transcribed", "kind": "zoom",
                           "at": f"{datetime.now():%Y-%m-%d %H:%M}"}
        index.save()
        print(f"OK zoom {m.name} | {len(parts)} participant files -> {out}", flush=True)


def main() -> None:
    utf8()
    args = sys.argv[1:]
    cmd = args[0] if args else "status"
    cfg = load_config()
    index = Index(cfg)

    if cmd == "status":
        waiting = [p for p in cfg["inbox"].rglob("*") if p.suffix.lower() in MEDIA]
        print(f"inbox: {len(waiting)} waiting")
        for k, v in index.data.items():
            print(f"  {v['status']:12} {k}")
        return

    if cmd == "bench":
        from core import Transcriber as T
        src = Path(args[1])
        for engine in ("mlx", "ctranslate2"):
            cfg2 = dict(cfg, engine=engine, model=None)
            tr = T(cfg2)
            t0 = time.time()
            segs = transcribe_file(src, tr)
            print(f"\n== {engine}: {time.time() - t0:.0f}s for {ts(duration(src))}\n{transcript_text(segs)}")
        return

    tr = Transcriber(cfg)
    if cmd == "file":
        src = Path(args[1]).expanduser()
        do_file(cfg, src, tr, index, f"file/{src.name}")
    elif cmd == "inbox":
        zoom_meetings(cfg, tr, index)
        zoom_dir = cfg["inbox"] / "זום"
        files = sorted(p for p in cfg["inbox"].rglob("*")
                       if p.suffix.lower() in MEDIA and not p.name.startswith((".", "~"))
                       and zoom_dir not in p.parents)
        todo = [p for p in files if f"inbox/{p.relative_to(cfg['inbox'])}" not in index.data]
        print(f"{len(files)} in inbox, {len(todo)} new", flush=True)
        for p in todo:
            # a file still being written or synced: wait for the next run
            if time.time() - p.stat().st_mtime < 120:
                print(f"skip (still arriving): {p.name}")
                continue
            do_file(cfg, p, tr, index, f"inbox/{p.relative_to(cfg['inbox'])}")
    elif cmd == "file-away":
        key, topic, name = args[1], args[2], args[3]
        e = index.data[key]
        src, tx = Path(e["source"]), Path(e["transcript"])
        new_src = move(src, cfg["archive"] / topic / f"{name}{src.suffix.lower()}") if src.is_relative_to(cfg["root"]) else src
        new_tx = move(tx, cfg["transcripts"] / topic / f"{name}.md")
        body = new_tx.read_text(encoding="utf-8").split("\n", 1)
        new_tx.write_text(f"# {name}\n" + (body[1] if len(body) > 1 else ""), encoding="utf-8")
        e.update({"source": str(new_src), "transcript": str(new_tx), "topic": topic, "name": name, "status": "filed"})
        index.save()
        print(f"OK filed -> {new_tx}")
    elif cmd == "names":
        # process.py names <key> "דובר 1=רותם" "דובר 2=אדווה"  -> real names in the transcript
        e = index.data[args[1]]
        tx = Path(e["transcript"])
        text = tx.read_text(encoding="utf-8")
        for pair in args[2:]:
            old, _, new = pair.partition("=")
            text = text.replace(f"**{old.strip()}:**", f"**{new.strip()}:**")
        tx.write_text(text, encoding="utf-8")
        e["speakers"] = dict(p.split("=", 1) for p in args[2:])
        index.save()
        print(f"OK names -> {tx.name}")
    elif cmd == "enroll":
        # process.py enroll "<name>" <file>   one person talking alone, 20 seconds or more -> a known voice
        import tempfile
        from core import read_wav, to_wav
        from speakers import enroll
        with tempfile.TemporaryDirectory() as tmp:
            enroll(args[1], read_wav(to_wav(Path(args[2]).expanduser(), Path(tmp) / "v.wav")))
        print(f"OK voice saved: {args[1]}")
    elif cmd == "setup":
        from speakers import ensure_models
        ensure_models()
        Transcriber(cfg).download()
        print("OK models ready")
    else:
        raise SystemExit(__doc__)


if __name__ == "__main__":
    main()
