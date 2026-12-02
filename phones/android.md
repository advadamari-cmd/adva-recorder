# Android → Adva Recorder

(c) 2026 Adva Kedmi Damari. All rights reserved.

> Status: written 1.12.2026, **not yet tested on a real Android phone**. Check with the first Android client and update.

Every recording ends in the Drive folder `תמלול שיחות/נכנס/מהטלפון/` and is processed the same way as on iPhone.

## Recording calls
- **Samsung** (One UI): Phone app → ⋮ → Settings → **Record calls** → turn on **Auto record calls** (all calls, or
  chosen numbers). Recordings are saved in My Files → Internal storage → **Recordings/Call**.
- **Google Pixel and other phones with the Google Phone app**: during a call → **Record** (where the law allows it;
  both sides hear a notice). Recordings are in the Phone app → Recents → the call → the recording.
- **Other phones** (Xiaomi, Oppo and more): usually Phone app → Settings → Call recording.
- WhatsApp calls on the phone cannot be recorded. Take them on the computer with "הקלטת שיחה".

## Sending to Drive: two ways
### A. Share (no extra app, one tap per recording)
Open the recording → Share → **Drive** → choose folder: האחסון שלי ← תמלול שיחות ← נכנס ← מהטלפון → Save.
Needs the Google Drive app signed in to the same account as the computer.

### B. Automatic (set once, then nothing to do)
Android can sync a folder to Drive with a sync app, for example **Autosync for Google Drive** (MetaCtrl) or
**FolderSync**. Set one pair:
- Phone folder: `Recordings/Call` (Samsung) or where the phone saves calls.
- Drive folder: `תמלול שיחות/נכנס/מהטלפון`.
- Direction: **upload only** (phone → Drive). Never "two-way": the system moves files out of `נכנס` after processing,
  and a two-way sync would delete them from the phone.
- Only on Wi-Fi and charging, if data or battery matters.

## Voice notes and video
Recorder app, voice notes, screen recordings, camera video: Share → Drive → the same folder.
