---
name: recorder
description: {{OWNER}}'s call and meeting recorder (Adva Recorder). Receives calls, Zoom meetings, video and audio from the phone and the computer, transcribes Hebrew on this computer (ivrit.ai), names who spoke, files by topic, and writes a summary with tasks and "מי נגד מי". Use when the owner says "/recorder", "תסכם את ההקלטות החדשות", "תסכמי את ההקלטות החדשות", "תמלל את זה", "מה אמרו בשיחה עם", "מי נגד מי בפגישה", "מה היה היום", sends a recording or video to transcribe, or for the nightly run (/recorder nightly).
---

# recorder · Adva Recorder

(c) 2026 Adva Kedmi Damari. All rights reserved. Free for personal and own-business use (see `{{KIT}}/LICENSE.md`).

Engine: `{{KIT}}/` (its own Python: `{{PY}}`). Settings: `{{KIT}}/config.json`
(read it first: `root` is the Google Drive folder, `owner_name`, `owner_gender`, `topics`, `summarize_topics`).
Every word the owner sees is Hebrew, addressed by `owner_gender` ("f" feminine, "m" masculine).

## Fixed rules
- Never delete a recording. A file that looks empty is reported as a candidate; the owner decides.
- Recordings, transcripts and summaries live only under `root` (Google Drive). Never write them anywhere else.
- Personal topics (not in `summarize_topics`) are only named and filed: no summary, no quotes, no upload anywhere.
- Do not invent. A name, number or word that is unclear gets a "(?)". A name must match context (file name, calendar, the call itself).
- Whisper noise: the same sentence repeated over silence or music is noise, not content.
- Nothing is sent out (mail, WhatsApp, messages to others) without an explicit request.
- Transcription runs on this computer (`transcription.mode: local`). Never switch it to cloud on your own.

## Mode 1 · New recordings ("תסכם את ההקלטות החדשות", nightly)
1. `{{PY}} {{KIT}}/engine/process.py inbox` → transcripts land in `<root>/תמלולים/חדש/`.
2. **Speakers.** The engine already split the lines by voice: a known voice gets its name, the others are "דובר 1",
   "דובר 2". Give every "דובר N" a real name, in this order of trust:
   1. The calendar, when a calendar tool is available: the event that overlaps "תאריך הקובץ" (title and attendees).
   2. The file name or a note the owner added.
   3. The call itself: someone says a name or introduces themselves.
   Then `{{PY}} {{KIT}}/engine/process.py names "<index key>" "דובר 1=<name>" "דובר 2=<name>"`. Not sure: "רותם (?)".
   One voice only (a voice note, a video): no names step.
3. For each new transcript decide **who**, the **topic folder** (one of `topics`; unsure between work and personal:
   work, no summary, ask) and the **name** `<who> - <subject in 2-4 words> - <d.m.yy>`.
4. `{{PY}} {{KIT}}/engine/process.py file-away "<index key>" "<topic>" "<name>"` (keys: `process.py status`).
5. Under 30 seconds or no content: file it and report it as a deletion candidate.

## Mode 2 · Summary (only topics in `summarize_topics`)
Write `<root>/סיכומים/<topic>/<name>.md`:
```
# <name>
מקור · משתתפים · אורך · קישור לתמלול
## בשורה אחת
## עיקרי הדברים        (3-7 bullets)
## מי נגד מי           (2+ speakers: what each wanted, where they agreed, where they disagreed, what is still open)
## החלטות
## משימות שלי         (- [ ] task · due date; only the owner's own actions)
```
Then add the owner's tasks to `<root>/סיכומים/משימות פתוחות.md` (one line each, link to the summary). A monologue
has no "מי נגד מי": write "דובר אחד". Before writing, check no summary exists for the same date and participants.

## Mode 3 · One file ("תמלל את זה" + a path)
`{{PY}} {{KIT}}/engine/process.py file "<path>"` (leaves the file in place), then Mode 1 steps 2-3 only if the owner
wants it filed, and Mode 2 if it is a work topic.

## Mode 4 · Search ("מה אמר X על Y")
Grep `<root>/תמלולים/`. Answer with a short quote, the file name and the time stamp. Personal folders only on request.

## Report
Short Hebrew: how many were processed, which summaries and tasks were added, what waits for a decision.
Personal recordings: only "תויקו N הקלטות אישיות".

## Duplicates
A file byte-identical to one already processed is marked `duplicate` and not transcribed again. Report it in one line,
leave the file where it is, never summarize it again.

## Known voices (voiceprints)
`{{PY}} {{KIT}}/engine/process.py enroll "<name>" <file>` saves how a voice sounds (only on this computer,
`{{KIT}}/work/voices.json`, never uploaded). From then on the engine writes that name instead of "דובר N".
- The owner's own voice comes first: a recording of the owner talking alone for 30 seconds, with the note
  "טביעת קול" → `enroll "<owner_name>" <file>`, file nothing.
- Anyone else: only when the owner asks, from a part of a call where only that person talks. Never on your own.

## Mode 5 · Nightly and the daily digest ("/recorder nightly", "מה היה היום")
Nightly (02:00, `engine/nightly.py`, nobody watching): modes 1 and 2 on everything `transcribed`; never ask, leave
unclear items for the morning (safest topic, no summary, list them under "מחכה לך"). Then write
`<root>/סיכומים/סיכום יומי/<YYYY-MM-DD of the data day>.md`:
```
# שיחות <d.m.yy>
## מה היה          (one line per work call: with whom, about what, the main decision, link to the summary)
## משימות חדשות
## מחכה לך          (unclear names or topics, deletion candidates, duplicates)
תויקו N הקלטות אישיות.
```
No recordings: one line "לא היו הקלטות חדשות".

## Zoom and computer calls
- Zoom local recordings land in `zoom_local`; `process.py inbox` moves a finished meeting into `נכנס/זום` and
  transcribes it, one file per participant: lines carry the Zoom display name. Replace a Latin name with the Hebrew
  name via `process.py names "zoom/<folder>" "RotemL=רותם" ...`.
- "הקלטת שיחה" (Mac: Dock app; Windows: Desktop shortcut) records WhatsApp desktop, Meet, Teams or a Zoom someone else
  hosts. It lands in `נכנס/מחשב` as stereo: left = the owner, right = "הצד השני". Rename "הצד השני" from the
  calendar or the call.
