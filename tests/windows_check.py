"""Windows check, run by GitHub Actions after install.py: shortcuts, the message window, start / stop / save, the night run.

(c) 2026 Adva Kedmi Damari. All rights reserved.

GitHub's computer has no microphone, so the capture program is replaced by a stand-in that writes two short sound files.
"""
import ctypes
import json
import subprocess
import sys
import time
from ctypes import wintypes
from pathlib import Path

KIT = Path(__file__).resolve().parent.parent
PYW = KIT / ".venv" / "Scripts" / "pythonw.exe"
CALL = KIT / "recorder" / "record_call.py"
WORK = KIT / "work" / "call"
TITLE = "הקלטת שיחה"
u = ctypes.WinDLL("user32")
u.FindWindowW.argtypes, u.FindWindowW.restype = [wintypes.LPCWSTR, wintypes.LPCWSTR], wintypes.HWND
failed = []


def check(name, ok):
    print(("PASS " if ok else "FAIL ") + name, flush=True)
    if not ok:
        failed.append(name)


def window(seconds=15):
    """True when the message window appears; then waits until it closes by itself."""
    end = time.time() + seconds
    while time.time() < end:
        if u.FindWindowW(None, TITLE):
            while u.FindWindowW(None, TITLE) and time.time() < end + 10:
                time.sleep(0.1)
            return not u.FindWindowW(None, TITLE)
        time.sleep(0.05)
    return False


def click():
    subprocess.Popen([str(PYW), str(CALL), "toggle"])


sys.stdout.reconfigure(encoding="utf-8")
root = Path(json.loads((KIT / "config.json").read_text(encoding="utf-8"))["root"])

# the previous version's window, to know whether it was really the cause
old = f"(New-Object -ComObject WScript.Shell).Popup(\"בדיקה\", 4, '{TITLE}', 64) | Out-Null"
for label, flags in (("old flags", 0x08000000 | 0x8 | 0x200), ("without DETACHED", 0x08000000 | 0x200)):
    subprocess.Popen(["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", old], stdin=subprocess.DEVNULL,
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags)
    print(f"INFO previous PowerShell window, {label}: opened={window()}", flush=True)

for folder in ("Desktop", "Programs"):
    p = subprocess.run(["powershell", "-NoProfile", "-Command", "[Console]::OutputEncoding=[Text.Encoding]::UTF8;"
                        f"[Environment]::GetFolderPath('{folder}')"], capture_output=True, encoding="utf-8").stdout.strip()
    check(f"shortcut in {folder}", (Path(p) / f"{TITLE}.lnk").exists())

subprocess.Popen([str(PYW), str(CALL), "popup", "שלום\n\nשורה שנייה"])
check("message window opens and closes", window())

click()
check("no microphone: a window says so", window(45))
check("no microphone: nothing left locked", not (WORK / "recording.pid").exists())

helper = KIT / "recorder" / "windows" / "win_capture.py"
real = helper.read_text(encoding="utf-8")
helper.write_text('''import sys, time, wave
from pathlib import Path
b = sys.argv[1]
for n in ("mic", "system"):
    with wave.open(f"{b}.{n}.wav", "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"\\1\\2" * 96000)
print("RECORDING", flush=True)
while not Path(b + ".stop").exists():
    time.sleep(0.1)
Path(b + ".stop").unlink()
''', encoding="utf-8")
try:
    click()
    check("start: window", window())
    check("start: recording is on", (WORK / "recording.pid").exists())
    click()
    check("stop: window", window(30))
finally:
    helper.write_text(real, encoding="utf-8")
saved = list((root / "נכנס" / "מחשב").glob("*.m4a"))
check("the recording was saved", len(saved) == 1)

time.sleep(125)  # the engine skips files younger than two minutes (still syncing)
subprocess.run([str(PYW), str(KIT / "engine" / "nightly.py")])
log = (KIT / "work" / "nightly.log").read_text(encoding="utf-8")
print(log)
check("night run transcribed a Hebrew file name", "OK " + (saved[0].name if saved else "?") in log)
t = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-ScheduledTask -TaskName 'Adva Recorder nightly'"])
check("night task is registered", t.returncode == 0)
h = WORK / "helper.log"
print("helper.log:\n" + (h.read_text(encoding="utf-8", errors="replace") if h.exists() else "(none)"))
sys.exit(1 if failed else 0)
