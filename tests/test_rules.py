"""The offline check, the decision rule and teacher-written units."""

import json
import shutil
import tempfile
import time
import unittest
from copy import deepcopy
from pathlib import Path

from backend import checker, decision, units
from backend.course import BANK, GLOSSARY, LESSONS
from benchmark import run as bench

P, A, C, U = decision.STATUSES
UNIT = json.loads((units.FOLDER / "ohm.json").read_text(encoding="utf-8"))


class Checker(unittest.TestCase):
    def test_benchmark_does_not_get_worse(self):
        """The recorded numbers are the documented ones. Better is fine. Worse, or wrong credit, is not."""
        answers, cases = bench.rows("answers.csv"), bench.rows("cases.csv")
        held, _ = bench.score_ideas([r for r in answers if r["set"] == "held_out"], bench.offline)
        tuned, _ = bench.score_ideas([r for r in answers if r["set"] == "tuning"], bench.offline)
        self.assertGreaterEqual(held["ideas_right"], 94)
        self.assertGreaterEqual(tuned["ideas_right"], 394)
        self.assertEqual((held["false_credit"], tuned["false_credit"]), (0, 0))
        got, _ = bench.score_cases(cases, bench.offline)
        self.assertEqual(got["wrong"], 0)

    def test_quotes_are_copied_from_the_answer(self):
        for r in bench.rows("answers.csv"):
            for item in checker.local(BANK[r["question"]], r["answer"])["items"]:
                self.assertEqual(bool(item["quote"]), item["status"] in decision.CLEAR, r["answer"])
                self.assertIn(item["quote"], r["answer"])

    def test_language(self):
        for text, want in {
            "Current is the same.": "English",
            "Current same hai": "Hinglish",
            "धारा समान है": "Hindi",
            "दोनों में current same है": "Hinglish",
            "12 / 6": "unclear",
        }.items():
            self.assertEqual(checker.language_of(text), want, text)

    def test_one_word_replies_need_the_focused_question(self):
        q = BANK["series-2"]
        self.assertEqual([x["status"] for x in checker.local(q, "4 ohm. Current.", True)["items"]], [P, P])
        self.assertEqual([x["status"] for x in checker.local(q, "4 ohm. Current.")["items"]], [P, A])
        self.assertEqual([x["status"] for x in checker.local(q, "4 ohm. Voltage.", True)["items"]], [P, C])

    def test_long_or_hostile_text_is_quick(self):
        words = ("current same ", "one same ", "same two ", "both 2 ", "charge not ", "path one ", "not ", "more 4 ohm ", "a", "((((")
        for word in words:
            text = (word * 4000)[:4000]
            started = time.perf_counter()
            for q in BANK.values():
                checker.local(q, text)
            self.assertLess(time.perf_counter() - started, 1.5, word)


class Documents(unittest.TestCase):
    def test_demo_script_works_as_written(self):
        """Every row of DEMO.md, through the same rules the app uses."""
        text = (units.FOLDER.parent / "DEMO.md").read_text(encoding="utf-8")
        rows = [[c.strip() for c in line.strip("|").split("|")] for line in text.splitlines() if line.startswith("| ")][1:]
        q, english, hindi, seen = BANK["series-1"], None, None, 0
        for student, step, answer, want in (r for r in rows if r[1] in ("english", "focus", "hindi", "clarify", "rewrite")):
            got = bench.offline(q, answer, step in ("focus", "hindi", "clarify"))
            if step == "rewrite":
                self.assertEqual((got, want), ([P, P], "complete"))
            else:
                if step == "english":
                    english, hindi = got, None
                elif step == "focus":
                    english = decision.merge(english, got)
                else:
                    hindi = decision.merge(hindi, got) if hindi else got
                stage, found, _ = decision.decide(step, english, hindi)
                self.assertEqual(found or stage, want, (student, answer))
            seen += 1
        self.assertEqual(seen, 11)

    def test_documented_numbers_are_current(self):
        saved = json.loads((bench.HERE / "results.json").read_text(encoding="utf-8"))["offline"]
        self.assertEqual(saved["version"], checker.CHECKER_HASH, "Run: python benchmark/run.py --save")
        held, _ = bench.score_ideas([r for r in bench.rows("answers.csv") if r["set"] == "held_out"], bench.offline)
        for key in ("answers", "answers_right", "ideas", "ideas_right", "shown", "missed", "false_credit"):
            self.assertEqual(saved[key], held[key], key)
        for name in ("README.md", "benchmark/README.md"):
            text = (units.FOLDER.parent / name).read_text(encoding="utf-8")
            self.assertIn(f"{held['ideas_right']} of {held['ideas']}", text, name)
        self.assertIn(checker.CHECKER_HASH, text)


class Decision(unittest.TestCase):
    def test_later_clear_statement_wins(self):
        self.assertEqual(decision.merge([A, P, C, U, P], [U, A, P, A, C]), [U, P, P, U, C])

    def test_labels(self):
        for en, hi, want in [
            ([P, P], [A, A], ("complete", None)),
            ([P, A], [A, P], ("language_gap", None)),
            ([P, U], [A, P], ("language_gap", None)),
            ([P, A], [P, A], ("concept_gap", None)),
            ([A, A], [P, A], ("mixed", None)),
            ([C, A], [A, A], ("misconception", None)),
            ([C, A], [P, P], ("uncertain", "conflict")),
            ([P, A], [P, U], ("uncertain", "unclear")),
        ]:
            self.assertEqual(decision.label(en, hi), want)

    def test_no_gap_label_unless_both_checks_give_it(self):
        """Every combination of readings, at both Hindi steps."""
        states = [[a, b] for a in decision.STATUSES for b in decision.STATUSES]
        for en in states:
            for hi in states:
                for en2 in states:
                    for hi2 in states[::3]:
                        for step in ("hindi", "clarify"):
                            _, found, reason = decision.decide(step, en, hi, (en2, hi2))
                            if found in ("language_gap", "concept_gap", "mixed", "misconception"):
                                self.assertEqual(decision.label(en2, hi2)[0], found)
                            self.assertEqual(found in (None, "uncertain"), reason is not None)
                            self.assertFalse(step == "clarify" and found is None)

    def test_next_step(self):
        self.assertEqual(decision.decide("english", [P, P]), ("done", "complete", None))
        self.assertEqual(decision.decide("english", [P, A]), ("focus", None, None))
        self.assertEqual(decision.decide("focus", [P, A]), ("hindi", None, None))
        self.assertEqual(decision.decide("english", [P, P], None, ([P, A], None)), ("done", "complete", None))
        self.assertEqual(decision.decide("english", [P, P], None, ([P, C], None)), ("focus", None, None))
        self.assertEqual(decision.decide("focus", [P, P], None, ([P, C], None)), ("feedback", "uncertain", "checks"))
        # The checks disagree only about the English answer, so more Hindi cannot settle it.
        self.assertEqual(
            decision.decide("hindi", [P, A], [A, P], ([P, P], [A, P])), ("feedback", "uncertain", "checks")
        )
        self.assertEqual(decision.decide("hindi", [P, A], [A, P], ([P, A], [A, A])), ("clarify", None, "checks"))


class Units(unittest.TestCase):
    def test_sample_unit_waits_for_a_teacher(self):
        self.assertEqual(units.check(UNIT), [])
        self.assertFalse(units.signed(UNIT))
        self.assertNotIn("ohm", LESSONS)
        self.assertNotIn("ohm-1", BANK)

    def test_signature_covers_the_content(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "ohm.json"
            shutil.copy(units.FOLDER / "ohm.json", path)
            self.assertEqual(units.approve(path, "A Teacher"), [])
            unit = json.loads(path.read_text(encoding="utf-8"))
            self.assertTrue(units.signed(unit))
            unit["lines"][0] += " Changed."
            self.assertFalse(units.signed(unit))

    def test_signed_unit_joins_the_course_and_can_be_answered(self):
        bank, lessons, words = dict(BANK), dict(LESSONS), dict(GLOSSARY)
        try:
            with tempfile.TemporaryDirectory() as temp:
                shutil.copy(units.FOLDER / "ohm.json", temp)
                self.assertEqual(units.load(folder=Path(temp)), [])
                self.assertEqual(units.load(True, Path(temp)), ["ohm"])
                self.assertEqual(LESSONS["ohm"]["reviewed_by"], "")
                units.approve(Path(temp) / "ohm.json", "A Teacher")
                self.assertEqual(units.load(folder=Path(temp)), ["ohm"])
            self.assertEqual(LESSONS["ohm"]["reviewed_by"], "A Teacher")
            got = checker.local(BANK["ohm-1"], "Current aadha ho jayega.")["items"]
            self.assertEqual([x["status"] for x in got], [P, A])
        finally:
            for live, kept in ((BANK, bank), (LESSONS, lessons), (GLOSSARY, words)):
                live.clear()
                live.update(kept)

    def test_problems_are_named(self):
        def broken(change):
            unit = deepcopy(UNIT)
            change(unit)
            return " ".join(units.check(unit))

        q = lambda u: u["questions"][0]  # noqa: E731
        self.assertIn("already used", broken(lambda u: u.update(id="series")))
        self.assertIn("https://", broken(lambda u: u["source"].update(url="http://example.com/page")))
        self.assertIn("exactly two", broken(lambda u: q(u)["ideas"].pop()))
        self.assertIn("lesson line", broken(lambda u: q(u)["ideas"][0].update(line=9)))
        self.assertIn("at least 6", broken(lambda u: q(u).update(samples=[])))
        self.assertIn("reads as", broken(lambda u: q(u)["samples"][0].update(expect=["wrong", "found"])))
        self.assertIn("blank", broken(lambda u: q(u).update(frame="No gap here")))
        self.assertIn("not in the glossary", broken(lambda u: q(u).update(terms=["entropy"])))


if __name__ == "__main__":
    unittest.main()
