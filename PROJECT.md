# How Seedhi works

## The question it answers

A student leaves the reason out of an English answer. Either the idea is missing, or the student has it and cannot say it in English. The two need opposite help.

| Step | What happens |
| --- | --- |
| English | The student explains in English. If both ideas are there, the question is done. |
| Direct question in English | “What is the current like in both resistors? Which path does the charge take?” If the answer is now complete, Seedhi says that the reason came only when asked, which is a third kind of gap: exam writing. |
| Same question in Hindi or Hinglish | The two texts ask for the same two things. They are fixed and never written by the model. |
| One more try | Only when the evidence is unclear, contradictory, or the two checks disagree. |
| Result | A label with its evidence, or no label and the reason why. The student can correct it. |
| Rewrite | The student writes the English answer again. |

A student can say “I can’t say it in English” or “I don’t know this yet” instead of typing. An answer given in English at the Hindi step counts as English evidence.

**Limit of the method.** The Hindi question always comes after the English one, so some of the difference can be extra thinking time and not language. That is why the label says “likely”, and why the pilot measures the false-gap rate with a blind reviewer.

## From readings to a label

Each check reads both ideas in each answer as present, absent, contradicted or ambiguous. A later clear statement replaces an earlier one. `backend/decision.py` then decides:

| Evidence | Label |
| --- | --- |
| Both ideas in English | complete |
| Every missing idea appears in Hindi | language gap |
| An idea is missing in both languages | concept gap, or mixed if another idea appeared in Hindi |
| A false claim that is not taken back | misconception |
| English and Hindi say opposite things, the wording stays unclear, or the checks disagree | no label, with the reason |

## Two independent checks

* **Gemini** reads meaning. It must copy its evidence word for word from the answer. A quote that is not in the answer earns no credit: Seedhi asks Gemini once more, and then counts that idea as unclear.
* **The offline check** (`backend/checker.py`) uses fixed rules. It turns English, Hindi and Hinglish into one small vocabulary and reads the answer clause by clause.

With AI on, both read every course answer, and a gap label is shown only when both reach it. If Gemini finds an answer complete and the offline check merely misses an idea, the answer still counts as complete, and the evidence card shows the difference.

With AI off, or for a student’s own PDF, only one check runs. The app says so next to the evidence.

Text that tries to instruct the checker, such as “ignore the rubric”, is flagged. Its credit counts only if the offline check, which ignores such sentences, finds the idea too.

Every attempt records the model, a fingerprint of the prompt, a fingerprint of the offline rules, the unit version and the number of tokens. `benchmark/README.md` has the measured error rates.

## Studying from a PDF

The browser reads the PDF and filters repeated margins, credits and page numbers. The student sees every page before anything is sent. The server accepts a concept map only if each source passage is really on the page it cites. For each concept Gemini proposes a question, two ideas, hints and three other ways to ask. The student approves the map before practising.

`backend/coach.py` chooses the next question from the last results: precise English after a language gap, a simpler case or an earlier idea after a concept gap, a new situation after a good rewrite, and a review after 48 hours. It never trains a model, and the checks never see a student’s history. A quote that matches the page does not prove that the explanation is right, so students should compare the two.

## Privacy

Seedhi stores which ideas were found, labels, times and token counts, under a random code in the student’s browser. It does not store answers, recordings, doubts or AI feedback. The exception is the pilot: answers that a participant chooses to share are deleted after 14 days. Sessions are deleted after 30 days without use, unapproved guides after 1 hour and guides after 24 hours or 7 days.

With AI on, the answer, the question and the lesson text go to Google. Seedhi cannot delete what Google keeps. AI checks require a statement that the student is 18 or older. The browser may use its own online service for speech.

## The pilot

**Design.** Each participant studies both topics, one with Seedhi and one without. Seedhi balances four orders. Both groups get the same practice, so the diagnosis is the main difference:

| With Seedhi | Comparison |
| --- | --- |
| Answer the question in English | Answer the same question in English |
| Diagnosis and matching help | A short lesson and a general checklist |
| Write the answer again | Write the answer again |

After 48 hours each participant answers one new closed-book question per topic. The server enforces the wait. It cannot enforce the closed book.

The Seedhi part also asks the direct question and the Hindi question, so it takes longer. Time is recorded. Report it.

**Before it starts**

1. A teacher checks the DC circuits unit. Then fill in `REVIEWED_BY` and `REVIEWED_ON` in `backend/course.py`.
2. Use one computer or server for the whole study, and one checking mode for everyone (`SEEDHI_PILOT_ENGINE`).
3. Send participants the address with `#pilot` at the end. Practising these topics first blocks joining.
4. Each participant uses their own browser profile, not a private window, and the same one after 48 hours.
5. Get the consent your college requires.

**Collecting the results.** Double-click `Pilot-Tools.cmd`, or use the commands:

| Command | Result |
| --- | --- |
| `python backend/main.py --answers` | Two files for the blind reviewer. Create them within 14 days. |
| `python backend/main.py --grades FILE` | Reads a filled file back in. |
| `python backend/main.py --export` | The full table and a summary. |
| `python backend/main.py --report` | Totals for each question. |

**Blind review.** The files have random IDs and no participant code, period, time, study method or Seedhi label. The score file mixes both study methods. The diagnosis file holds only Seedhi answers, because only they have a diagnosis. A reviewer who has read it might recognise a writing style, so score the first file first or use two people.

* `score_0_to_2`: the number of ideas that are clearly there, in any wording.
* `reviewer_diagnosis`: `language_gap`, `concept_gap`, `mixed`, `misconception`, `complete` or `uncertain`, with the meanings in the table above.
* The first grade stands. Changing it needs a `reason`, and both stay in a log that cannot be edited.

**What to report.** The summary prints the mean score for each method, the difference within each student, how often chance alone would give such a difference, the starting point of both groups, false language gaps, false concept gaps, withheld labels and completion. With 10 to 15 students this is an early signal, not proof. Report it whichever way it comes out.

## For a teacher

The question report shows how often each question led to each label, how often Seedhi gave none, and what students changed. Many corrections on one question usually mean that its wording or its matching rules need work. It never shows people. Teachers can add units without code: see `units/README.md`.

## Hosting

Use a small server with a persistent disk and one process. SQLite suits a small study, not a whole college.

```sh
python -m pip install -r requirements.txt
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Put it behind an HTTPS reverse proxy with request size and rate limits. Set these on the server:

* `SEEDHI_HOSTS` and `SEEDHI_ORIGINS`: the exact public host name and HTTPS origin.
* `SEEDHI_DB`: a private path outside the public folder.
* `SEEDHI_TRUSTED_PROXIES`: only your own proxy, so that rate limits see real addresses.
* `SEEDHI_GEMINI_BILLING=paid`: only if the key belongs to a project with active billing. It changes the text that students see about Google’s use of their data.
* `SEEDHI_ADMIN_TOKEN`: at least 32 random characters, for the team’s endpoints and for signed exports.

Read Google’s current Gemini API terms before a public pilot, including the age rule and the statement on professional use. Do not log request bodies, keys or authorization headers.

With the admin token, send `Authorization: Bearer <token>` to:

* `GET /api/pilot/export.csv`, `/api/pilot/answers.csv`, `/api/pilot/diagnoses.csv` and `/api/report.csv`
* `POST /api/pilot/review` with `{"grading_id": "r-…", "reviewer_score": 2}` or `{"grading_id": "d-…", "reviewer_diagnosis": "language_gap"}`

Exports carry an HMAC-SHA256 signature. Check a file with `python backend/main.py --verify FILE`.

## Security

* A strict content security policy, no outside scripts, no inline code and an exact list of allowed hosts and origins.
* Each browser session has its own random ID and secret, and only its own records.
* Every answer carries a version number, so a double click or a second tab cannot overwrite a newer answer.
* The server chooses the pilot’s checking mode. The browser cannot change it.
* Student text in a grading file cannot run as a spreadsheet formula.

## Tests

```sh
python -m unittest discover -s tests
node --test tests/test_pdf.mjs
python benchmark/run.py
```

The tests use a stand-in for Gemini. They also check every answer in `DEMO.md`, the documented benchmark numbers and the sample unit. `requirements-test.txt` adds the packages for the hosted adapter test.

## Not done yet

* There are no learning results. Almost 15 friends who studied in Hindi medium have tried Seedhi and said it was good and helpful, but nothing was measured.
* No teacher has signed the DC circuits unit or the sample unit.
* Gemini has read the 55 benchmark answers once. The 12 full questions are not finished with Gemini, so the two-check rule has no score yet.
* No independent person has labelled the benchmark.
* No blind or low-vision user has tested it. Automatic accessibility checks and keyboard use were tested.
* The pilot covers one pair of questions in one subject.

License files for PDF.js, Lucide, DM Sans, Fraunces and Noto Sans Devanagari are in `public/vendor`.
