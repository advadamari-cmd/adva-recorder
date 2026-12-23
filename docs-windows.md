# Windows setup (one time)

(c) 2026 Adva Kedmi Damari. All rights reserved.

> Status: first real Windows install reported 23.12.2026: the install hit a problem and the start / stop window did not open.
> Fixed the same day and checked on GitHub's Windows computer (`tests/windows_check.py`): install, shortcuts, windows, saving,
> night transcription. **Not checked there: recording from a real microphone and speakers** (that computer has none).

Before `install.py`:
1. **Python 3.12**: `winget install Python.Python.3.12` (or python.org, tick "Add to PATH").
2. **Google Drive for desktop**, signed in. It shows up as a drive letter (usually `G:`) with "My Drive" inside.
3. **Claude Code** (for names, filing and summaries).

Then, in the kit folder: `py install.py`. It installs ffmpeg with winget if missing, the packages, the models, the "הקלטת שיחה" shortcut and the nightly task.

Claude Code runs it (no keyboard to answer): `py install.py --yes --owner "<name>" --gender f` (or `m`), and
`--drive "G:\My Drive"` when there is more than one Drive or none was found.

**Updating an installed kit:** copy the new files over the old folder (keep `config.json`, `work/`, `models/`, `.venv/`)
and run the install again. It keeps the settings.

## "הקלטת שיחה"
- Desktop shortcut (also in the Start menu; right click → Pin to taskbar). Click = start, a window "הקלטת השיחה
  התחילה" and a sound. Click again = stop, saved to Drive.
- It records the default speakers (the other side) and the default microphone (the owner), together. A headset
  works: it is then the default device.
- First time: Settings → Privacy & security → **Microphone** → "Let desktop apps access your microphone": on.
- Transcription on Windows uses the processor (or an NVIDIA card if there is one): about real time on a modern
  laptop, so a one-hour call takes about an hour at night.

## Zoom on Windows
Zoom → Settings → Recording: store at `Documents\Zoom`; Advanced → **Record separate participant audio files**: on.

## Nightly
Task Scheduler → "Adva Recorder nightly", daily 02:00. It wakes a sleeping computer, and a computer that was off
runs it at the next start (both set by the installer). Log: `work\nightly.log`.
