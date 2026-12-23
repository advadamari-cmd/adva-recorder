#!/usr/bin/env python3
"""Adva Recorder · one-time install on a Mac or a Windows computer. Safe to run again (it skips what is done).

(c) 2026 Adva Kedmi Damari. All rights reserved.

    Mac:      python3 install.py
    Windows:  py install.py

    Without questions (when Claude Code runs it, there is no keyboard to answer):
    install.py --yes --owner "<name>" --gender f|m [--drive "<Google Drive folder>"] [--folder "תמלול שיחות"]

1. Checks Python and ffmpeg (offers to install ffmpeg: Homebrew on Mac, winget on Windows).
2. Creates .venv and installs requirements.txt.
3. Finds the Google Drive folder, asks for the owner's name, writes config.json, creates the Drive folders.
4. Downloads the Hebrew transcription model and the speaker models (about 2GB, once).
5. Mac: builds the call recorder and adds "הקלטת שיחה" to the Dock. Windows: a Desktop and Start menu shortcut.
6. Registers the nightly run at 02:00.
7. Installs the `recorder` skill for Claude Code (into the AIOS folder around this kit, or into the user's skills).
Every step prints one line. Nothing is sent anywhere except the package and model downloads.
"""
from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

KIT = Path(__file__).resolve().parent
MAC = platform.system() == "Darwin"
WIN = platform.system() == "Windows"
VPY = KIT / ".venv" / ("Scripts/python.exe" if WIN else "bin/python")
FOLDERS = ["נכנס/מהטלפון", "נכנס/טלגרם", "נכנס/מחשב", "נכנס/זום", "ארכיון", "תמלולים/חדש", "סיכומים/סיכום יומי"]


def step(msg: str) -> None:
    print(f"\n▸ {msg}", flush=True)


def option(name: str) -> str | None:
    """--owner "x" from the command line, or None."""
    return sys.argv[sys.argv.index(name) + 1] if name in sys.argv[:-1] else None


def ask(q: str, default: str = "", opt: str = "") -> str:
    if opt and option(opt):
        return option(opt)
    if "--yes" in sys.argv:
        if not default:
            raise SystemExit(f"חסרה תשובה: {q.strip()}. להוסיף {opt} לפקודה")
        return default
    a = input(f"{q}{f' [{default}]' if default else ''}: ").strip()
    return a or default


def yes(q: str) -> bool:
    return ask(q + " (כן/לא)", "כן").lower() in ("כן", "y", "yes", "")


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, **kw)


def check_python() -> None:
    step("בודקת Python")
    if sys.version_info < (3, 10):
        raise SystemExit("צריך Python 3.10 ומעלה. Mac: brew install python@3.12 · Windows: winget install Python.Python.3.12")
    if sys.version_info >= (3, 15):  # onnxruntime has no Windows package for it yet: continue with an older Python
        for v in ("3.12", "3.13", "3.14"):
            cmd = ["py", f"-{v}"] if WIN else [f"python{v}"]
            if shutil.which(cmd[0]) and run([*cmd, "-c", ""], capture_output=True).returncode == 0:
                print(f"  Python {platform.python_version()} חדש מדי לחבילות, ממשיכה עם {v}", flush=True)
                raise SystemExit(run([*cmd, str(Path(__file__).resolve()), *sys.argv[1:]]).returncode)
        raise SystemExit("Python 3.15 עוד לא נתמך בחבילות. מתקינים 3.12 ומריצים שוב. "
                         "Mac: brew install python@3.12 · Windows: winget install Python.Python.3.12")
    print(f"  Python {platform.python_version()} ✓")


def refresh_windows_path() -> None:
    """winget updates PATH in the registry only; read it from there so the install continues in the same window."""
    import winreg
    for hive, key in ((winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment"),
                      (winreg.HKEY_CURRENT_USER, "Environment")):
        try:
            with winreg.OpenKey(hive, key) as k:
                os.environ["PATH"] += os.pathsep + os.path.expandvars(winreg.QueryValueEx(k, "Path")[0])
        except OSError:
            pass
    os.environ["PATH"] += os.pathsep + os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")


def check_ffmpeg() -> None:
    step("בודקת ffmpeg")
    if MAC:
        os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + os.environ["PATH"]
    elif WIN:
        refresh_windows_path()
    if shutil.which("ffmpeg") and shutil.which("ffprobe"):
        print("  ffmpeg ✓")
        return
    if MAC and shutil.which("brew") and yes("  ffmpeg חסר. להתקין עם Homebrew?"):
        run(["brew", "install", "ffmpeg"], check=True)
    elif WIN and shutil.which("winget") and yes("  ffmpeg חסר. להתקין עם winget?"):
        run(["winget", "install", "-e", "--id", "Gyan.FFmpeg", "--accept-source-agreements",
             "--accept-package-agreements"])  # no check: "already installed" also returns an error code
        refresh_windows_path()
        if not shutil.which("ffmpeg"):
            print("  ווינדוס עוד לא רואה את ffmpeg: לסגור את החלון הזה, לפתוח חדש ולהריץ שוב את ההתקנה.")
            raise SystemExit(1)
    if not (shutil.which("ffmpeg") and shutil.which("ffprobe")):
        raise SystemExit("ffmpeg חסר. Mac: brew install ffmpeg · Windows: winget install Gyan.FFmpeg")


def make_venv() -> None:
    step("מכינה סביבת Python נפרדת (.venv) ומתקינה חבילות, כמה דקות")
    # a .venv left by a failed install with a Python that is too new is rebuilt
    good = VPY.exists() and run([str(VPY), "-c", "import sys; sys.exit(sys.version_info >= (3, 15))"]).returncode == 0
    if not good:
        run([sys.executable, "-m", "venv", "--clear", str(KIT / ".venv")], check=True)
    run([str(VPY), "-m", "pip", "install", "-q", "--upgrade", "pip"], check=True)
    run([str(VPY), "-m", "pip", "install", "-q", "-r", str(KIT / "requirements.txt")], check=True)
    print("  חבילות ✓")


def drive_candidates() -> list[Path]:
    found = []
    if MAC:
        for acc in sorted((Path.home() / "Library" / "CloudStorage").glob("GoogleDrive-*")):
            for my in ("My Drive", "האחסון שלי"):
                if (acc / my).is_dir():
                    found.append(acc / my)
    elif WIN:
        import string
        for letter in string.ascii_uppercase:
            for my in ("My Drive", "האחסון שלי"):
                p = Path(f"{letter}:/{my}")
                try:
                    if p.is_dir():
                        found.append(p)
                except OSError:
                    pass
    return found


def write_config() -> dict:
    step("הגדרות: תיקיית הדרייב והשם")
    cfg_path = KIT / "config.json"
    if cfg_path.exists():
        cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
        print(f"  config.json כבר קיים ({cfg['root']}), משאירה אותו ✓")
        return cfg
    cfg = json.loads((KIT / "config.example.json").read_text(encoding="utf-8"))
    drives = drive_candidates()
    if not drives:
        print("  לא מצאתי את Google Drive במחשב. מתקינים את Google Drive for desktop, מתחברים, ומריצים שוב.")
        print("  אפשר גם להקליד נתיב מלא לתיקייה אחרת.")
    for i, d in enumerate(drives, 1):
        print(f"  {i}. {d}")
    pick = ask("  מספר הדרייב (או נתיב מלא)", "1" if drives else "", "--drive")
    if not pick:
        raise SystemExit("לא נבחרה תיקייה")
    base = drives[int(pick) - 1] if pick.isdigit() and drives else Path(pick).expanduser()
    if not base.is_dir():
        raise SystemExit(f"התיקייה לא קיימת: {base}")
    root = base / ask("  שם התיקייה להקלטות בדרייב", "תמלול שיחות", "--folder")
    owner = ask("  השם של בעל או בעלת העסק (כך יופיע בתמלול)", opt="--owner")
    gender = "f" if ask("  לפנות בלשון נקבה או זכר? (נ/ז)", "נ", "--gender")[0] in "נf" else "m"
    cfg.update({"root": str(root), "owner_name": owner, "owner_gender": gender,
                "stereo_speakers": {"0": owner, "1": "הצד השני"}, "calendar_tools": []})
    cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("  config.json ✓")
    return cfg


def make_folders(cfg: dict) -> None:
    step("יוצרת את התיקיות בדרייב")
    root = Path(cfg["root"]).expanduser()
    for f in FOLDERS:
        (root / f).mkdir(parents=True, exist_ok=True)
    print(f"  {root} ✓")


def models() -> None:
    step("מורידה את מודל התמלול העברי ואת מודלי הדוברים (בערך 2GB, פעם אחת)")
    run([str(VPY), str(KIT / "engine" / "process.py"), "setup"], check=True)


def recorder_app() -> None:
    step("כפתור \"הקלטת שיחה\"")
    if MAC:
        helper = KIT / "recorder" / "mac" / "adva-call-recorder"
        if not helper.exists():
            if not shutil.which("swiftc"):
                print("  חסרים כלי הפיתוח של אפל. מריצים: xcode-select --install, ואז את ההתקנה שוב.")
                return
            run(["swiftc", "-O", "-o", str(helper), str(KIT / "recorder" / "mac" / "CallRecorder.swift")], check=True)
    run([str(VPY), str(KIT / "recorder" / "record_call.py"), "install-app"], check=True)
    print("  ✓ " + ("נוסף ל-Dock. בלחיצה הראשונה המק מבקש אישור הקלטת מסך ושמע ומיקרופון: לאשר." if MAC else
                    "קיצור דרך על שולחן העבודה ובתפריט התחל. אפשר להצמיד לשורת המשימות."))


def nightly() -> None:
    step("ריצה לילית ב-02:00")
    if run([str(VPY), str(KIT / "engine" / "nightly.py"), "--install"]).returncode:
        print("  הריצה הלילית לא נרשמה (הפרטים למעלה). כל השאר עובד, ואפשר לתמלל בכל רגע דרך Claude.")
    if not (shutil.which("claude") or (Path.home() / ".local/bin/claude").exists()):
        print("  שימו לב: Claude Code לא מותקן. התמלול ירוץ, אבל השמות, התיוק והסיכומים מחכים ל-Claude Code.")


def skill(cfg: dict) -> None:
    step("מתקינה את הסקיל recorder ל-Claude Code")
    aios = KIT.parent.parent  # .parent never fails, also when the kit sits right under C:\
    if (aios / ".claude").exists() and aios != Path.home():
        target, kit_ref = aios / ".claude" / "skills" / "recorder", KIT.relative_to(aios).as_posix()
    else:
        target, kit_ref = Path.home() / ".claude" / "skills" / "recorder", KIT.as_posix()
    if (target / "SKILL.md").exists() and "Adva Recorder" not in (target / "SKILL.md").read_text(encoding="utf-8"):
        print(f"  יש כבר סקיל אחר בשם recorder ב-{target}, לא נוגעת בו.")
        return
    py = f"{kit_ref}/.venv/" + ("Scripts/python.exe" if WIN else "bin/python")
    text = (KIT / "skill" / "SKILL.md").read_text(encoding="utf-8")
    text = text.replace("{{OWNER}}", cfg["owner_name"]).replace("{{KIT}}", kit_ref).replace("{{PY}}", py)
    target.mkdir(parents=True, exist_ok=True)
    (target / "SKILL.md").write_text(text, encoding="utf-8")
    print(f"  {target} ✓")


def main() -> None:
    os.environ["PYTHONUTF8"] = "1"  # the child programs print Hebrew too
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    if not (MAC or WIN):
        raise SystemExit("ההתקנה נתמכת במק ובווינדוס")
    print("התקנת Adva Recorder · כל שלב מדפיס שורה אחת")
    check_python()
    check_ffmpeg()
    make_venv()
    cfg = write_config()
    make_folders(cfg)
    models()
    recorder_app()
    nightly()
    skill(cfg)
    print("\nסיימנו ✓  הצעד הבא: START-HERE.md, חלק \"אחרי ההתקנה\" (טביעת קול, זום, הטלפון).")


if __name__ == "__main__":
    main()
