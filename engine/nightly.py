#!/usr/bin/env python3
"""Nightly run of Adva Recorder (Mac: launchd; Windows: Task Scheduler). No questions, no sending to anyone but Adva.

(c) 2026 Adva Kedmi Damari. All rights reserved.

1. Transcribes everything new in the Drive inbox (this script, no AI).
2. If there is anything new, runs Claude Code headless with the `recorder` skill ("/recorder nightly"): names,
   speakers, filing, summaries, and the daily digest file for yesterday.
3. Writes a log (work/nightly.log) and, when something was processed, one short line to the Telegram topic.

    nightly.py              the normal run
    nightly.py --install    register at 02:00 (Mac launchd / Windows Task Scheduler)
    nightly.py --uninstall
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = HERE.parent
# Inside an AIOS folder the kit sits at <workspace>/build/adva-recorder; standalone, the kit folder is the workspace.
AIOS = KIT.parent.parent  # .parent never fails, also when the kit sits right under C:\
WORKSPACE = AIOS if (AIOS / ".claude").exists() and AIOS != Path.home() else KIT
LOG = KIT / "work" / "nightly.log"
LABEL = "com.myaios.recorder-nightly"
PY = Path(sys.executable)
# Windows reads a child's output in the local code page and crashes on Hebrew: always UTF-8. No console windows either.
TEXT = {"capture_output": True, "text": True, "encoding": "utf-8", "errors": "replace"}
if platform.system() == "Windows":
    TEXT["creationflags"] = 0x08000000


def allowed() -> list[str]:
    """Only what the nightly run needs. No mail, no WhatsApp, no deleting. Calendar tools come from config.json."""
    rel = KIT.relative_to(WORKSPACE).as_posix()
    rel = "" if rel == "." else rel + "/"
    py = f"{rel}.venv/Scripts/python.exe" if platform.system() == "Windows" else f"{rel}.venv/bin/python"
    sys.path.insert(0, str(HERE))
    from core import load_config
    return [f"Bash({py} {rel}engine/process.py:*)", "Read", "Grep", "Glob", "Write", "Edit",
            *load_config().get("calendar_tools", [])]


def log(msg: str) -> None:
    LOG.parent.mkdir(parents=True, exist_ok=True)
    with LOG.open("a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {msg}\n")


def find_claude() -> str | None:
    for c in (os.environ.get("CLAUDE_BIN"), shutil.which("claude"), str(Path.home() / ".local/bin/claude"),
              str(Path.home() / ".local/bin/claude.exe"),
              "/opt/homebrew/bin/claude", "/usr/local/bin/claude"):
        if c and Path(c).exists():
            return c
    return None


def run() -> int:
    log("start")
    r = subprocess.run([str(PY), str(HERE / "process.py"), "inbox"], cwd=WORKSPACE, **TEXT)
    log("inbox: " + " | ".join(l for l in r.stdout.splitlines() if l.startswith(("OK", "DUPLICATE", "skip")) or "new" in l))
    if r.returncode:
        log("inbox FAILED: " + r.stderr[-800:])
    st = subprocess.run([str(PY), str(HERE / "process.py"), "status"], cwd=WORKSPACE, **TEXT).stdout
    pending = [l for l in st.splitlines() if l.strip().startswith(("transcribed", "duplicate"))]
    yesterday = (datetime.now() - timedelta(days=1)).strftime("%Y-%m-%d")
    if not pending:
        sys.path.insert(0, str(HERE))
        from core import load_config
        d = load_config()["summaries"] / "סיכום יומי" / f"{yesterday}.md"
        if not d.exists():
            d.parent.mkdir(parents=True, exist_ok=True)
            d.write_text(f"# שיחות {yesterday}\n\nלא היו הקלטות חדשות.\n", encoding="utf-8")
        log("nothing new - end")
        return 0
    claude = find_claude()
    if not claude:
        log("claude CLI not found - transcripts are ready, naming and summaries wait for the next session")
        return 1
    prompt = (f"/recorder nightly\n\nNightly run, no one is watching: never ask questions, decide or leave for the morning. "
              f"Pending items: {len(pending)}. Process them (modes 1 and 2), then write the daily digest for {yesterday} "
              f"(mode 5). Answer with 3 short Hebrew lines for Adva: what was processed, new tasks, what waits for her.")
    res = subprocess.run([claude, "-p", prompt, "--model", "sonnet", "--allowedTools", *allowed()],
                         cwd=WORKSPACE, timeout=3 * 3600, **TEXT)
    out = (res.stdout or "").strip()
    log(f"claude exit={res.returncode}: {out[-1500:]}")
    if res.returncode == 0 and pending and out:
        subprocess.run([str(PY), str(KIT / "notify.py"), "🌙 ריצת הלילה של ההקלטות\n" + out[-3000:]], cwd=WORKSPACE,
                       **TEXT)
    log("end")
    return res.returncode


def plist(hour: int = 2) -> str:
    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>{LABEL}</string>
  <key>ProgramArguments</key><array><string>{PY}</string><string>{Path(__file__).resolve()}</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>{hour}</integer><key>Minute</key><integer>0</integer></dict>
  <key>WorkingDirectory</key><string>{WORKSPACE}</string>
  <key>StandardOutPath</key><string>{LOG}</string><key>StandardErrorPath</key><string>{LOG}</string>
  <key>EnvironmentVariables</key><dict><key>PATH</key>
    <string>{Path.home()}/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string></dict>
</dict></plist>
"""


def install() -> None:
    if platform.system() == "Darwin":
        p = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
        p.write_text(plist(), encoding="utf-8")
        subprocess.run(["launchctl", "unload", str(p)], capture_output=True)
        r = subprocess.run(["launchctl", "load", str(p)], capture_output=True, text=True)
        print("installed" if r.returncode == 0 else f"launchctl failed: {r.stderr}")
    elif platform.system() == "Windows":
        pyw = PY.with_name("pythonw.exe") if PY.with_name("pythonw.exe").exists() else PY
        ps = ("$ErrorActionPreference='Stop';"
              f"$a=New-ScheduledTaskAction -Execute '{pyw}' -Argument '\"{Path(__file__).resolve()}\"' "
              f"-WorkingDirectory '{WORKSPACE}';"
              "$t=New-ScheduledTaskTrigger -Daily -At 2am;"
              "$s=New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -AllowStartIfOnBatteries "
              "-DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 4);"
              "Register-ScheduledTask -TaskName 'Adva Recorder nightly' -Action $a -Trigger $t -Settings $s -Force | Out-Null;"
              "'installed'")
        r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True, text=True)
        print(r.stdout.strip() or r.stderr)
        if r.returncode:
            sys.exit(1)


def uninstall() -> None:
    if platform.system() == "Darwin":
        p = Path.home() / "Library/LaunchAgents" / f"{LABEL}.plist"
        subprocess.run(["launchctl", "unload", str(p)], capture_output=True)
        p.unlink(missing_ok=True)
    elif platform.system() == "Windows":
        subprocess.run(["powershell", "-NoProfile", "-Command",
                        "Unregister-ScheduledTask -TaskName 'Adva Recorder nightly' -Confirm:$false"])
    print("removed")


if __name__ == "__main__":
    if "--install" in sys.argv:
        install()
    elif "--uninstall" in sys.argv:
        uninstall()
    else:
        sys.exit(run())
