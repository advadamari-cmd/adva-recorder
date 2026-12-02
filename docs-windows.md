# Windows setup (one time)

(c) 2026 Adva Kedmi Damari. All rights reserved.

> Status: written 1.12.2026, **not yet tested on a real Windows computer**. Check with the first Windows client.

Before `install.py`:
1. **Python 3.12**: `winget install Python.Python.3.12` (or python.org, tick "Add to PATH").
2. **Google Drive for desktop**, signed in. It shows up as a drive letter (usually `G:`) with "My Drive" inside.
3. **Claude Code** (for names, filing and summaries).

Then, in the kit folder: `py install.py`. It installs ffmpeg with winget if missing (then asks to open a new window
and run again), the packages, the models, the "הקלטת שיחה" shortcut and the nightly task.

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
