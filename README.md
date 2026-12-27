# Seedhi

**Is it the concept, or the English?**

Many engineering students learn physics in Hindi and are then examined in English. When their answer is incomplete, nobody can tell whether the idea is missing or only the words. Seedhi finds out, then gives the help that fits.

1. The student answers in English.
2. If something is missing, Seedhi asks a more direct question **in English**.
3. If it is still missing, Seedhi asks **the same question in Hindi or Hinglish**.
4. Found in Hindi means a likely language gap: useful words and a sentence frame. Missing in both means a likely concept gap: a hint and a worked example.
5. The student writes the English answer again. Seedhi never writes it for them.

Two independent checks read every course answer when AI is on. A gap label appears only when both reach it. Otherwise Seedhi asks once more, and then says plainly that it cannot tell, and why.

## Start on Windows

1. On this page choose **Code**, then **Download ZIP**, and extract the whole ZIP.
2. Install [Python](https://www.python.org/downloads/) 3.11 or newer if you do not have it. Tick **Add python.exe to PATH** in the installer.
3. Double-click a file below. It opens in your browser, so use a recent Chrome or Edge.

| Double-click | What it does |
| --- | --- |
| **Start-Seedhi.cmd** | Runs fully offline. Course answers are read by fixed rules. |
| **Start-with-AI.cmd** | Asks for a Gemini key, then runs with AI checks. The key stays in memory until you close the window. |
| **Pilot-Tools.cmd** | For the team: results, files for the blind reviewer, and totals for a teacher. |

Get a key from [Google AI Studio](https://aistudio.google.com/apikey). Use can cost money. If the browser does not open, go to http://127.0.0.1:4317/. Close the window to stop Seedhi.

On macOS or Linux: `python3 -I backend/main.py --open`, and add `--ask-key` for AI checks.

**Before a demo with AI**, put the key in `.env` and run `python benchmark/run.py --gemini --quick`. It takes about a minute and tells you whether the key, the model and the quota work.

## What is inside

* **DC circuits**: six questions on series and parallel circuits. Every idea points to a line in the lesson and to [OpenStax College Physics 2e, §21.1](https://openstax.org/books/college-physics-2e/pages/21-1-resistors-in-series-and-parallel).
* **Your own PDF**: choose up to 12 pages, check what will be sent, and get concept checks with page references. This needs AI checks. Without AI you get recall cards, made on your device.
* **My progress**: understanding and English are tracked apart. Only the student sees it.
* **Pilot study**: a fair comparison of Seedhi with ordinary practice, 48 hours apart. Share `http://<your address>/#pilot` with participants, because practising first means they cannot join.
* **Units by teachers**: a new unit is one JSON file and no code. See `units/README.md`.

There are no accounts, names, marks or rankings. Seedhi does not keep what a student types. The one exception is a pilot answer that the student chooses to share, which is deleted after 14 days.

## How often is it wrong?

Both checks read the same 55 test answers. The offline check was not tuned on them.

| | Offline check | Gemini |
| --- | --- | --- |
| Ideas read correctly | 94 of 110 | 96 of 110 |
| Ideas it missed | 12 of 62 | 3 of 62 |
| Credit for an idea that was not there | 0 of 48 | 3 of 48 |

Each check is strong where the other is weak. That is why a gap label needs both when AI is on. These answers were written and labelled while Seedhi was being built, so expect more mistakes on real ones. See `benchmark/README.md` for the details, to repeat the test, or to have someone else label it.

## Before you rely on it

* A teacher must check the DC circuits unit. Until `REVIEWED_BY` in `backend/course.py` is filled in, the app says “Teacher review pending”.
* The Hindi question always comes after the English one. Part of a “language gap” can therefore be extra thinking time. The pilot and the blind reviewer are there to measure how often that happens.
* Almost 15 friends who studied in Hindi medium have tried Seedhi. They said it was good and helpful. This is feedback only. Nobody has measured learning yet.

`DEMO.md` has a tested two-minute demonstration. `PROJECT.md` covers the design, pilot, hosting and tests.

## Licence

The code is under the MIT License, © 2026 Team Abyss. See `LICENSE`. The files in `public/vendor` keep their own licences: PDF.js (Apache 2.0), Lucide (ISC), and DM Sans, Fraunces and Noto Sans Devanagari (SIL Open Font License 1.1). Their texts are in the same folder.

Lesson quotes come from [College Physics 2e](https://openstax.org/books/college-physics-2e/pages/preface) by OpenStax, under CC BY 4.0.
