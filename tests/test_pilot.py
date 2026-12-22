"""A fair comparison, blind grading, and numbers that a reviewer can check."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import main as m
from test_seedhi import answer, complete, full, init, partial, partial_hindi, period, request, start, to_hindi


class Pilot(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        m.DB = Path(self.temp.name) / "test.db"
        m.KEY = ""
        m.ADMIN = "z" * 48
        m.PILOT_ENGINE = "auto"
        m.init()
        self.admin = {"authorization": "Bearer " + m.ADMIN, "content-type": "application/json"}

    def tearDown(self):
        self.temp.cleanup()

    def join(self, share=False):
        h = init()
        request(h, "pilot/enroll", {"consent": True, "share_study": share})
        return h

    def dump(self):
        with m.connection() as c:
            return str(list(c.iterdump()))

    def recall(self, h, texts):
        with patch.object(m, "now", return_value=m.now() + m.WINDOW + 1):
            for p in request(h, "state")["pilot"]:
                period(h, p["period"], "recall", answer=texts[p["method"]](p["topic"]), closed_book=True, share_answer=True)

    def test_both_methods_get_the_same_practice(self):
        h = self.join()
        period(h, 1)
        period(h, 2, code=409)
        methods = []
        for i in (1, 2):
            if i == 2:
                period(h, 2)
            p = request(h, "state")["pilot"][i - 1]
            self.assertEqual(p["active"]["stage"], "english")
            self.assertNotIn("lesson", p)
            q = answer(h, p["active"], partial(p["topic"]))
            if p["method"] == "usual":
                self.assertEqual(set(q), {"attempt_id", "stage", "version", "question", "engine", "aided"})
                shown = request(h, "state")["pilot"][i - 1]
                self.assertNotIn("present", str(shown))
                self.assertTrue(shown["lesson"]["lines"])
                answer(h, q, full(p["topic"]), stage="rewrite")
                answer(h, q, full(p["topic"]), 409, stage="rewrite")
            else:
                q = answer(h, q, full(p["topic"]))
                self.assertEqual(q["diagnosis"], "complete")
            period(h, i, "finish")
            methods.append(p["method"])
        self.assertEqual(sorted(methods), ["seedhi", "usual"])
        rows = {r["method"]: r for r in request(self.admin, "pilot/export.csv")}
        self.assertEqual(rows["usual"]["first_answer_ideas_of_two"], "1")
        self.assertEqual(rows["seedhi"]["first_answer_ideas_of_two"], "1")
        self.assertEqual(rows["usual"]["rewrite_ideas_of_two"], "2")
        self.assertEqual((rows["usual"]["diagnosis"], rows["usual"]["engine"]), ("", ""))
        self.assertEqual(rows["seedhi"]["reason_came_when_asked"], "1")
        self.assertEqual({r["first_answer_ideas_of_two"] for r in request(h, "me/export.csv")}, {""})

    def test_practice_first_means_no_pilot(self):
        looked = init()
        start(looked, "series-2")
        request(looked, "pilot/enroll", {"consent": True})
        practised = init()
        answer(practised, start(practised, "parallel-3"), "no idea")
        request(practised, "pilot/enroll", {"consent": True}, code=409)

    def test_study_answers_are_kept_only_with_consent_and_expire(self):
        secret = " tag8841"
        for share in (False, True):
            h = self.join(share)
            for i in (1, 2):
                period(h, i)
                p = request(h, "state")["pilot"][i - 1]
                q = answer(h, p["active"], partial(p["topic"]) + secret)
                if p["method"] == "seedhi":
                    q = answer(h, q, "", skip=True)
                    answer(h, q, partial_hindi(p["topic"]) + secret)
                period(h, i, "finish")
            self.assertEqual("tag8841" in self.dump(), share)
        sheet = request(self.admin, "pilot/diagnoses.csv")
        self.assertEqual(len(sheet), 1)
        self.assertIn("tag8841", sheet[0]["english_answer"])
        self.assertEqual(sheet[0]["focused_english_answer"], "")
        self.assertIn("tag8841", sheet[0]["hindi_answer"])
        text = str(sheet)
        for word in ("concept_gap", "participant", "seedhi", "period"):
            self.assertNotIn(word, text)
        request(h, "pilot/diagnoses.csv", code=403)
        with patch.object(m, "now", return_value=m.now() + m.SHARED_ANSWER + 5):
            self.assertEqual(request(self.admin, "pilot/diagnoses.csv"), [])
            self.assertNotIn("tag8841", self.dump())

    def test_blind_grading_round_trip(self):
        h = self.join(True)
        complete(h)
        self.recall(h, {"seedhi": full, "usual": partial})
        with m.connection(True) as c:
            c.execute("UPDATE periods SET recall_text='=1+1' WHERE method='usual'")
        scores, labels = request(self.admin, "pilot/answers.csv"), request(self.admin, "pilot/diagnoses.csv")
        self.assertIn("'=1+1", [r["answer"] for r in scores])
        code = request(h, "state")["participant"]
        exported = str(request(self.admin, "pilot/export.csv"))
        for r in scores + labels:
            self.assertNotIn(code, str(r))
            self.assertNotIn(r["grading_id"], exported)
        self.assertEqual(
            [r["grading_id"] for r in request(self.admin, "pilot/diagnoses.csv")], [r["grading_id"] for r in labels]
        )
        for r in scores:
            r["score_0_to_2"] = "1" if r["answer"].startswith("'") else "2"
        labels[0]["reviewer_diagnosis"] = "Language gap"
        broken = [{"grading_id": "r-nope", "score_0_to_2": "2"}, dict(scores[0], score_0_to_2="7"), {"grading_id": ""}]
        mixed = dict(scores[0], score_0_to_2="", reviewer_diagnosis="complete")
        with m.connection(True) as c:
            saved, problems = m.import_grades(c, scores + labels + broken + [mixed])
        self.assertEqual((saved, len(problems)), (3, 3), problems)
        rows = {r["method"]: r for r in request(self.admin, "pilot/export.csv")}
        self.assertEqual((rows["seedhi"]["reviewer_score_of_two"], rows["usual"]["reviewer_score_of_two"]), ("2", "1"))
        self.assertEqual(rows["seedhi"]["reviewer_diagnosis"], "language_gap")
        self.assertEqual(rows["seedhi"]["false_concept_gap"], "1")
        lines = "\n".join(m.summary(list(rows.values())))
        self.assertIn("Reviewer score (0 to 2), 1 pairs: Seedhi 2.00, comparison 1.00, difference +1.00", lines)
        self.assertIn("False concept gap 1/1 (100.0%)", lines)

    def test_exact_chance(self):
        self.assertIsNone(m.chance([]))
        self.assertEqual(m.chance([1]), 1.0)
        self.assertEqual(m.chance([1] * 5), 2 / 32)
        self.assertEqual(m.chance([0, 0]), 1.0)
        self.assertIsNone(m.chance([1] * 17))

    def test_teacher_report_has_counts_and_no_people(self):
        h = init()
        q = answer(h, to_hindi(h, start(h), partial("series")), partial_hindi("series"))
        request(h, "override", {"attempt_id": q["attempt_id"], "action": "correct", "correction": "language_gap"})
        answer(h, start(h, "series-2"), "4 ohm because the current is the same in both.")
        request(h, "report.csv", code=403)
        rows = {r["question_id"]: r for r in request(self.admin, "report.csv")}
        self.assertEqual(rows["series-1"]["concept_gap"], "1")
        self.assertEqual(rows["series-1"]["most_common_correction"], "concept_gap to language_gap")
        self.assertEqual(rows["series-2"]["complete"], "1")
        self.assertNotIn("participant", str(rows))

    def test_older_database_keeps_its_records(self):
        h = init()
        answer(h, start(h), full("series"))
        with m.connection(True) as c:
            c.execute("DROP TABLE grading")
            for table, columns in {"attempts": ("tokens_in", "tokens_out", "answers"), "students": ("share_study",)}.items():
                for name in columns:
                    c.execute(f"ALTER TABLE {table} DROP COLUMN {name}")
            c.execute('UPDATE attempts SET evidence=\'{"english": ["present", "present"], "respond_in": "hindi"}\'')
        m.init()
        self.assertEqual(request(h, "state")["history"][0]["diagnosis"], "complete")
        self.assertEqual(answer(h, start(h), full("series"))["diagnosis"], "complete")
        self.assertEqual(len(request(self.admin, "report.csv")), 1)


if __name__ == "__main__":
    unittest.main()
