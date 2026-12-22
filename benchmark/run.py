"""Score Seedhi's checks against labelled answers.

    python benchmark/run.py                    offline check
    python benchmark/run.py --gemini           Gemini and the two-check rule (needs GEMINI_API_KEY, uses quota)
    python benchmark/run.py --gemini --quick   a one-minute test of your key with 4 answers and 1 full question
    python benchmark/run.py --show             also list every misread held-out answer
    python benchmark/run.py --save             store the held-out numbers. Seedhi shows them under Settings
    python benchmark/run.py --sheet            write a blank sheet for an independent person to label
    python benchmark/run.py --labels FILE      score against that person's sheet, and compare it with ours

The offline check was tuned on the "tuning" rows. Quote only the "held_out" numbers.
"""

import csv
import json
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from backend import checker, decision, evaluation  # noqa: E402
from backend.course import BANK  # noqa: E402

WORDS = {"found": "present", "missing": "absent", "wrong": "contradicted", "unclear": "ambiguous"}
NAMES = {v: k for k, v in WORDS.items()}
SKIPPED = "(skipped)"


def rows(name):
    with (HERE / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def offline(q, text, direct=False):
    return [x["status"] for x in checker.local(q, text, direct)["items"]]


def share(part, whole):
    return f"{part}/{whole} ({part / whole:.0%})" if whole else "0/0"


def score_ideas(data, read):
    """Per-idea results. False credit is worse than a miss, so the two are counted apart."""
    got = Counter()
    wrong = []
    for r in data:
        want = [WORDS[r["idea_1"]], WORDS[r["idea_2"]]]
        have = read(BANK[r["question"]], r["answer"])
        got["answers"] += 1
        got["ideas"] += 2
        got["answers_right"] += have == want
        for h, w in zip(have, want):
            got["ideas_right"] += h == w
            got["missed"] += w == "present" and h != "present"
            got["false_credit"] += h == "present" and w != "present"
            got["shown"] += w == "present"
        if have != want:
            wrong.append((r, have))
    return got, wrong


def run_case(r, first, second=None):
    """One full question through the same rules the app uses. Returns the label and the reason for withholding."""
    q = BANK[r["question"]]
    none = ["absent", "absent"]

    def both(text, direct):
        if text.strip() in ("", SKIPPED):
            return none, none
        return first(q, text, direct), second(q, text, direct) if second else none

    a, b = both(r["english"], False)
    stage, label, reason = decision.decide("english", a, None, (b, None) if second else None)
    if stage == "focus":
        x, y = both(r["focused_english"], True)
        a, b = decision.merge(a, x), decision.merge(b, y)
        stage, label, reason = decision.decide("focus", a, None, (b, None) if second else None)
    if stage == "hindi":
        x, y = both(r["hindi"], True)
        stage, label, reason = decision.decide("hindi", a, x, (b, y) if second else None)
    return label or "uncertain", reason


def score_cases(data, first, second=None):
    got = Counter()
    wrong = []
    for r in data:
        have, reason = run_case(r, first, second)
        kind = "right" if have == r["label"] else "withheld" if have == "uncertain" else "wrong"
        got[kind] += 1
        got["cases"] += 1
        if kind != "right":
            wrong.append((r, have, reason))
    return got, wrong


def gemini_reader(usage):
    from backend import main

    if not main.KEY:
        sys.exit("Set GEMINI_API_KEY in .env first.")

    def read(q, text, direct=False):
        for wait in (0, 20, 60):
            time.sleep(wait or 4.2)  # stay under a free-tier limit of 15 requests a minute
            try:
                started = time.monotonic()
                asked = q["focus"] if direct else q["question"]
                data = evaluation.evaluate(q, text, "gemini", main.KEY, main.MODEL, "English", asked, usage)
                usage["seconds"] = usage.get("seconds", 0) + time.monotonic() - started
                usage["calls"] = usage.get("calls", 0) + 1
                return [x["status"] for x in data["items"]]
            except evaluation.ModelError:
                usage["errors"] = usage.get("errors", 0) + 1
        sys.exit("Gemini did not return a valid check three times. Check the key, the model name and your quota.")

    return read, main.MODEL


def save(kind, version, model, got, done):
    """Keep the numbers with the exact version they describe. The app hides them once that version changes."""
    path = HERE / "results.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    data[kind] = {
        "version": version,
        "model": model,
        "date": time.strftime("%Y-%m-%d"),
        **{k: got[k] for k in ("answers", "answers_right", "ideas", "ideas_right", "shown", "missed", "false_credit")},
        **{k: done[k] for k in ("cases", "right", "withheld", "wrong")},
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    print(f"  Saved to {path.name}")


def report(name, got):
    print(f"  {name}")
    print(f"    ideas read correctly      {share(got['ideas_right'], got['ideas'])}")
    print(f"    answers fully correct     {share(got['answers_right'], got['answers'])}")
    print(f"    shown ideas it missed     {share(got['missed'], got['shown'])}")
    print(f"    ideas credited wrongly    {share(got['false_credit'], got['ideas'] - got['shown'])}")


def report_cases(name, got):
    print(f"  {name}: right {share(got['right'], got['cases'])}, withheld {got['withheld']}, wrong {got['wrong']}")


def agreement(ours, theirs):
    """Cohen's kappa over all ideas: agreement beyond chance."""
    n = len(ours)
    same = sum(a == b for a, b in zip(ours, theirs)) / n
    a, b = Counter(ours), Counter(theirs)
    chance = sum(a[k] * b[k] for k in a) / n / n
    return same, (same - chance) / (1 - chance) if chance < 1 else 1.0


def sheet():
    path = HERE / "label-sheet.csv"
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "question", "answer", "idea 1", "idea 2", "idea_1", "idea_2"])
        for r in rows("answers.csv"):
            if r["set"] == "held_out":
                q = BANK[r["question"]]
                w.writerow([r["id"], q["question"], r["answer"], *q["ideas"], "", ""])
    print(f"Wrote {path.name}. Fill idea_1 and idea_2 with found, missing, wrong or unclear.")
    print("The rules for each word are in benchmark/README.md. Do not show the labeller our labels.")


def main():
    # An old Windows console may not have every Hindi letter. Show a replacement instead of stopping.
    sys.stdout.reconfigure(errors="replace")
    args = sys.argv[1:]
    if "--sheet" in args:
        return sheet()
    answers, cases = rows("answers.csv"), rows("cases.csv")
    if "--labels" in args:
        with open(args[args.index("--labels") + 1], encoding="utf-8-sig", newline="") as f:
            theirs = {r["id"]: r for r in csv.DictReader(f)}
        both = [(r, theirs[r["id"]]) for r in answers if r["id"] in theirs]
        for _, t in both:
            for k in ("idea_1", "idea_2"):
                t[k] = t[k].strip().lower()
                if t[k] not in WORDS:
                    sys.exit(f'{t["id"]}: use found, missing, wrong or unclear in {k}.')
        ideas = [[x[k] for x, _ in both for k in ("idea_1", "idea_2")], [t[k] for _, t in both for k in ("idea_1", "idea_2")]]
        same, kappa = agreement(*ideas)
        print(f"Our labels and theirs match on {same:.0%} of {len(ideas[0])} ideas, kappa {kappa:.2f}.")
        got, _ = score_ideas([dict(r, idea_1=t["idea_1"], idea_2=t["idea_2"]) for r, t in both], offline)
        return report("offline check against the independent labels", got)
    usage = {}
    if "--gemini" in args:
        read, model = gemini_reader(usage)
        answers = [r for r in answers if r["set"] == "held_out"]
        cases = [r for r in cases if r["set"] == "held_out"]
        if "--quick" in args:
            answers, cases = answers[:4], cases[:1]
        print(f"Gemini ({model}), prompt {evaluation.PROMPT_HASH}")
        got, wrong = score_ideas(answers, read)
        report(f"held_out, {len(answers)} answers", got)
        done, bad = score_cases(cases, read, offline)
        report_cases(f"two-check rule on {len(cases)} full questions", done)
        calls = max(1, usage["calls"])
        print(f"  {calls} calls, {usage.get('errors', 0)} rejected replies, {usage['seconds'] / calls:.1f} s each")
        print(f"  tokens for one check: {usage.get('in', 0) / calls:.0f} in, {usage.get('out', 0) / calls:.0f} out")
        if "--save" in args and "--quick" not in args:
            save("gemini", evaluation.PROMPT_HASH, model, got, done)
    else:
        print(f"Offline check {checker.CHECKER_HASH}")
        for name in ("tuning", "held_out"):
            got, wrong = score_ideas([r for r in answers if r["set"] == name], offline)
            report(f"{name}, {got['answers']} answers", got)
        for name in ("tuning", "held_out"):
            done, bad = score_cases([r for r in cases if r["set"] == name], offline)
            report_cases(f"{name}, {done['cases']} full questions", done)
        if "--save" in args:
            save("offline", checker.CHECKER_HASH, None, got, done)
    if "--show" in args:
        print("  Misread held-out answers")
        for r, have in wrong:
            print(f"    {r['id']} {r['question']}: {r['answer']}")
            print(f"        read as {[NAMES[h] for h in have]}, labelled {[r['idea_1'], r['idea_2']]}")
        for r, have, reason in bad:
            print(f"    {r['id']} {r['question']}: gave {have} ({reason or 'no reason'}), labelled {r['label']}")


if __name__ == "__main__":
    main()
