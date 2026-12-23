#!/usr/bin/env python3
""""הקלטת שיחה": start or stop recording a call on this computer. One click starts, the next click stops and saves.

(c) 2026 Adva Kedmi Damari. All rights reserved.

Mac: the ScreenCaptureKit helper (recorder/mac/adva-call-recorder, built from CallRecorder.swift).
Windows: recorder/windows/win_capture.py (speaker loopback + microphone, through the `soundcard` package).
The result is one stereo file, left = the owner (mic), right = the other side (computer sound), saved to
<root>/נכנס/מחשב/, where the engine writes the two names directly (config "stereo_speakers").

    record_call.py toggle        start if idle, stop if recording
    record_call.py install-app   Mac: "הקלטת שיחה.app" in ~/Applications, added to the Dock
                                 Windows: a "הקלטת שיחה" shortcut on the Desktop and in the Start menu
"""
from __future__ import annotations

import os
import platform
import shutil
import signal
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
sys.path.insert(0, str(KIT / "engine"))
from core import load_config  # noqa: E402

MAC = platform.system() == "Darwin"
WIN = platform.system() == "Windows"
WORK = KIT / "work" / "call"
LOCK = WORK / "recording.pid"
STARTING = WORK / "starting"  # exists while the devices open: a second impatient click is ignored
TITLE = "הקלטת שיחה"
MAC_HELPER = HERE / "mac" / "adva-call-recorder"
WIN_HELPER = HERE / "windows" / "win_capture.py"
RAW = ".wav" if WIN else ".m4a"
if MAC:  # a Dock app starts with a bare PATH (/usr/bin:/bin): add Homebrew so ffmpeg and ffprobe are found
    os.environ["PATH"] = "/opt/homebrew/bin:/usr/local/bin:" + os.environ.get("PATH", "/usr/bin:/bin")
MAC_SOUNDS = {"start": "Glass", "saved": "Hero", "error": "Basso"}
WIN_SOUNDS = {"start": "SystemAsterisk", "saved": "SystemExclamation", "error": "SystemHand"}
NO_WINDOW = 0x08000000  # Windows CREATE_NO_WINDOW
NEW_GROUP = 0x00000200  # Windows CREATE_NEW_PROCESS_GROUP. Never DETACHED_PROCESS: PowerShell exits silently under it


def sound(kind: str) -> None:
    """A sound is heard even when notifications are off. A computer that cannot play it must not break the recording."""
    try:
        if MAC:
            subprocess.Popen(["afplay", f"/System/Library/Sounds/{MAC_SOUNDS[kind]}.aiff"])
        elif WIN:
            import winsound
            winsound.PlaySound(WIN_SOUNDS[kind], winsound.SND_ALIAS)
    except Exception as e:
        note(f"sound failed: {e!r}")


def note(msg: str) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    with open(WORK / "helper.log", "a", encoding="utf-8") as log:
        log.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def python_no_console() -> str:
    pyw = Path(sys.executable).with_name("pythonw.exe")
    return str(pyw if pyw.exists() else sys.executable)


def popup(text: str, seconds: int = 4) -> None:
    """Windows: the message window itself, above every other window, right to left. Runs in its own small process."""
    import ctypes
    from ctypes import wintypes
    box = ctypes.WinDLL("user32", use_last_error=True).MessageBoxTimeoutW
    box.argtypes = [wintypes.HWND, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.UINT, wintypes.WORD, wintypes.DWORD]
    box.restype = ctypes.c_int
    # information icon | foreground | topmost | right aligned | right to left
    if not box(None, text, TITLE, 0x40 | 0x10000 | 0x40000 | 0x80000 | 0x100000, 0, seconds * 1000):
        raise ctypes.WinError(ctypes.get_last_error())


def say(text: str) -> None:
    """A window in the middle of the screen that closes by itself after 4 seconds (a notification can be silenced)."""
    if MAC:
        msg = text.replace('"', "'")
        subprocess.Popen(["osascript", "-e", "activate", "-e",
                          f'display dialog "{msg}" with title "{TITLE}" buttons {{"אישור"}} default button 1 '
                          f'giving up after 4 with icon note'],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         start_new_session=True)
    elif WIN:
        subprocess.Popen([python_no_console(), str(Path(__file__).resolve()), "popup", text],
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
                         creationflags=NO_WINDOW | NEW_GROUP)
    try:
        print(f"{TITLE}: {text}")
    except Exception:  # pythonw has no console
        pass


def alive(pid: int) -> bool:
    if WIN:  # os.kill(pid, 0) would END the process on Windows
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running() -> int | None:
    if not LOCK.exists():
        return None
    pid = int(LOCK.read_text(encoding="utf-8").split()[0])
    return pid if alive(pid) else None


def helper_command(base: Path) -> list[str]:
    if MAC:
        if not MAC_HELPER.exists():
            subprocess.run(["swiftc", "-O", "-o", str(MAC_HELPER), str(HERE / "mac" / "CallRecorder.swift")],
                           check=True)
        return [str(MAC_HELPER), str(base)]
    return [python_no_console(), str(WIN_HELPER), str(base)]


def start() -> None:
    if not (MAC or WIN):
        sound("error")
        say("ההקלטה במחשב הזה עוד לא נתמכת")
        return
    WORK.mkdir(parents=True, exist_ok=True)
    base = WORK / f"{datetime.now():%Y-%m-%d %H%M%S}"
    out = WORK / "helper.out"
    extra = {"creationflags": NO_WINDOW | NEW_GROUP} if WIN else {"start_new_session": True}
    # stdout goes to a file, not a pipe: the helper outlives this launcher, and a closed pipe would kill it
    with open(out, "w", encoding="utf-8") as o, open(WORK / "helper.log", "a", encoding="utf-8") as log:
        p = subprocess.Popen(helper_command(base), stdout=o, stderr=log, stdin=subprocess.DEVNULL, **extra)
    for _ in range(300):  # up to 30s: the first run on a Mac waits for the permission prompt
        if "RECORDING" in out.read_text(encoding="utf-8") or p.poll() is not None:
            break
        time.sleep(0.1)
    if "RECORDING" not in out.read_text(encoding="utf-8"):
        if p.poll() is None:
            p.terminate()
        sound("error")
        say("לא התחיל. צריך לאשר הקלטת מסך ושמע ומיקרופון בהגדרות המערכת, ואז ללחוץ שוב" if MAC else
            "לא התחיל. צריך לבדוק שיש מיקרופון ורמקולים מחוברים, ולאשר גישה למיקרופון בהגדרות הפרטיות של ווינדוס")
        return
    LOCK.write_text(f"{p.pid} {base}", encoding="utf-8")
    sound("start")
    started = out.read_text(encoding="utf-8")
    missing = ("\n\nשימו לב: המיקרופון לא נקלט, רק הצד השני מוקלט" if "MISSING mic" in started else
               "\n\nשימו לב: שמע המחשב לא נקלט, רק המיקרופון מוקלט" if "MISSING system" in started else "")
    say("🔴 הקלטת השיחה התחילה\n\nלחיצה נוספת על האייקון עוצרת ושומרת" + missing)


def salvage() -> None:
    """Raw recordings left behind by a stop that failed: merge and save them now."""
    for mic in sorted(WORK.glob(f"*.mic{RAW}")):
        base = Path(str(mic)[: -len(f".mic{RAW}")])
        if not LOCK.exists() or str(base) not in LOCK.read_text(encoding="utf-8"):
            finalize(base)


def stop(pid: int | None) -> None:
    base = Path(LOCK.read_text(encoding="utf-8").split(" ", 1)[1])
    if pid:
        if WIN:
            Path(f"{base}.stop").write_text("stop", encoding="utf-8")  # the helper closes its files and exits
        else:
            os.kill(pid, signal.SIGTERM)
        for _ in range(150):
            if not alive(pid):
                break
            time.sleep(0.1)
    LOCK.unlink(missing_ok=True)
    finalize(base)


def finalize(base: Path) -> None:
    mic, system = Path(f"{base}.mic{RAW}"), Path(f"{base}.system{RAW}")
    cfg = load_config()
    dest = cfg["inbox"] / "מחשב"
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"הקלטת שיחה {base.name}.m4a"
    have = [p for p in (mic, system) if p.exists() and p.stat().st_size > 2000]
    ffmpeg = shutil.which("ffmpeg") or "ffmpeg"
    if len(have) == 2:
        from core import duration
        length = max(duration(mic), duration(system))  # pad the shorter side with silence, never longer than the call
        cmd = [ffmpeg, "-v", "error", "-y", "-i", str(mic), "-i", str(system), "-filter_complex",
               "[0:a]apad[m];[1:a]apad[s];[m][s]amerge=inputs=2[a]", "-map", "[a]",
               "-t", f"{length:.2f}", "-c:a", "aac", "-b:a", "128k", str(out)]
    elif have:
        cmd = [ffmpeg, "-v", "error", "-y", "-i", str(have[0]), "-c:a", "aac", "-b:a", "96k", str(out)]
    else:
        sound("error")
        say("לא נקלט קול. הקבצים הגולמיים נשארו בתיקיית work/call")
        return
    r = subprocess.run(cmd, capture_output=True, text=True, **({"creationflags": NO_WINDOW} if WIN else {}))
    if r.returncode == 0 and out.exists():
        for p in have:
            p.unlink()
        sound("saved")
        say("✅ הקלטת השיחה הסתיימה\n\nההקלטה נשמרה בדרייב ותתומלל בלילה")
    else:
        sound("error")
        say("השמירה נכשלה, הקבצים הגולמיים נשארו בתיקיית work/call")


def add_to_dock(app: Path) -> None:
    """Adds the app to the end of the Dock, keeps everything already there."""
    import plistlib
    import urllib.parse
    raw = subprocess.run(["defaults", "export", "com.apple.dock", "-"], capture_output=True).stdout
    d = plistlib.loads(raw)
    apps = d.setdefault("persistent-apps", [])
    url = "file://" + urllib.parse.quote(str(app)) + "/"
    if any(a.get("tile-data", {}).get("file-data", {}).get("_CFURLString") == url for a in apps):
        return
    apps.append({"tile-type": "file-tile", "tile-data": {
        "file-data": {"_CFURLString": url, "_CFURLStringType": 15}, "file-label": TITLE}})
    subprocess.run(["defaults", "import", "com.apple.dock", "-"], input=plistlib.dumps(d), check=True)
    subprocess.run(["killall", "Dock"])


def shortcut_script(pyw: Path, me: Path) -> str:
    """WScript.Shell cannot save a Hebrew file name on a Windows whose system language is not Hebrew. So it saves
    under an English name in the temp folder, and Copy-Item (full Unicode) puts it in place with the Hebrew name."""
    def q(v) -> str:
        return "'" + str(v).replace("'", "''") + "'"
    return "\n".join([
        "$ErrorActionPreference='Stop'",
        "$tmp=Join-Path $env:TEMP 'adva-recorder.lnk'",
        "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($tmp)",
        f"$s.TargetPath={q(pyw)}",
        f"$s.Arguments={q(chr(34) + str(me) + chr(34) + ' toggle')}",
        f"$s.WorkingDirectory={q(KIT)}",
        "$s.IconLocation=\"$env:SystemRoot\\System32\\SndVol.exe,0\"",
        "$s.Save()",
        "foreach($f in 'Desktop','Programs'){",
        f"  Copy-Item -LiteralPath $tmp -Destination (Join-Path ([Environment]::GetFolderPath($f)) {q(TITLE + '.lnk')}) -Force",
        "}",
        "Remove-Item -LiteralPath $tmp"])


def install_app() -> None:
    if MAC:
        py = KIT / ".venv" / "bin" / "python"
        script = f'do shell script quoted form of "{py}" & " " & quoted form of "{Path(__file__).resolve()}" & " toggle"'
        app = Path.home() / "Applications" / f"{TITLE}.app"
        app.parent.mkdir(exist_ok=True)
        if not app.exists():  # rebuilding the app would reset the macOS permission it already has
            subprocess.run(["osacompile", "-o", str(app), "-e", script], check=True)
        add_to_dock(app)
        print(app)
    elif WIN:
        import base64
        ps = shortcut_script(KIT / ".venv" / "Scripts" / "pythonw.exe", Path(__file__).resolve())
        # EncodedCommand: the Hebrew name and the quotes arrive exactly as written, in any Windows language
        subprocess.run(["powershell", "-NoProfile", "-EncodedCommand",
                        base64.b64encode(ps.encode("utf-16-le")).decode()], check=True)
        print("shortcut created on the Desktop and in the Start menu")
    else:
        raise SystemExit("only Mac and Windows")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "toggle"
    if cmd == "install-app":
        install_app()
    elif cmd == "popup":
        try:
            popup(sys.argv[2])
        except Exception as e:
            note(f"popup failed: {e!r}")
    elif cmd == "toggle":
        if STARTING.exists() and time.time() - STARTING.stat().st_mtime < 40:
            sys.exit(0)
        try:
            pid = running()
            if pid:
                stop(pid)
            elif LOCK.exists():  # the recording stopped by itself (restart, sleep): save what was recorded
                stop(None)
                say("ההקלטה הקודמת נעצרה לבד ונשמרה. לחיצה נוספת מתחילה הקלטה חדשה")
            else:
                salvage()
                WORK.mkdir(parents=True, exist_ok=True)
                STARTING.touch()
                try:
                    start()
                finally:
                    STARTING.unlink(missing_ok=True)
        except Exception as e:  # never an error box: a short notice instead, the detail in the log
            note(f"launcher error: {e!r}")
            sound("error")
            say("משהו השתבש. הפרטים נשמרו, אפשר לבקש מקלוד לבדוק")
    else:
        raise SystemExit(__doc__)
