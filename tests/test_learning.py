"""Behaviour tests with controlled, quoted assessments instead of network I/O."""

import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

from test_seedhi import SAMPLE, answer, ev, init, m, request, start

from backend import study


class LearningTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        m.DB = Path(tmp.name) / "qa.sqlite3"
        m.KEY = "test-only"
        m.init()
        self.a = init()
        self.b = init()
        self.fixture = deepcopy(SAMPLE)
        row = self.fixture["sections"][0]
        row.update(
            domain="Mechanics",
            simpler="What do the two measurements mean?",
            apply="A swing repeats. What would you measure and why?",
            bridge="Describe the two quantities in one English sentence.",
            hindi="दूरी और समय समझाइए।",
            prerequisite=0,
        )
        self.fixture["sections"].append(
            dict(
                row,
                term="Period",
                prerequisite=1,
                heading="Time period",
                question="How is a cycle measured?",
                simpler="What do you time for a single swing?",
            )
        )
        self.code = self.guide(self.a)

    def guide(self, h, remember=True):
        with patch.object(ev, "call_model", return_value=self.fixture):
            d = request(
                h,
                "study",
                {"pages": [{"page": 2, "text": self.fixture["sections"][0]["excerpt"]}], "share": True},
            )
        return request(h, "study/approve", {"material": d, "reviewed": True, "remember": remember})[
            "code"
        ]

    def open(self, i=0):
        return start(self.a, self.code + "-" + str(i), "gemini")

    def response(self, t, statuses, txt="test-phrase-19283", **extra):
        reply = {
            "items": [
                dict(index=i, status=s, quote=txt if s in ("present", "contradicted") else "")
                for i, s in enumerate(statuses)
            ],
            "hint": "Check the units.",
            "example": "Think of one swing.",
            "frame": "The swing ___ because ___.",
            "clarity": "State a reason.",
        }
        with patch.object(ev, "call_model", return_value=reply):
            return answer(self.a, t, txt, share=True, **extra)

    def gap(self, i=0, language=True):
        t = self.response(self.open(i), ["present", "absent"])
        self.assertEqual((t["stage"], t["respond_in"]), ("focus", "english"))
        t = answer(self.a, t, "", skip=True)
        self.assertEqual(t["stage"], "hindi")
        return self.response(t, ["absent", "present"] if language else ["present", "absent"])

    def test_language_then_rewrite_then_transfer(self):
        t = self.gap()
        self.assertEqual(t["next"]["mode"], "bridge")
        self.assertIn("period", t["bridged"][0])
        self.assertEqual(self.open()["question"]["question"], self.fixture["sections"][0]["bridge"])
        t = self.response(t, ["present", "present"], stage="rewrite")
        p = request(self.a, "state")["learner"]
        self.assertEqual((p["checks"], p["rewrites"], p["total"]), (0, 1, 1))
        self.assertEqual(p["next"]["mode"], "transfer")
        fresh = self.open()
        self.assertIn("swing", fresh["question"]["question"])
        fresh = self.response(fresh, ["present", "present"])
        self.assertEqual(fresh["stage"], "why")
        fresh = self.response(fresh, ["absent", "present"])
        self.assertEqual(fresh["diagnosis"], "complete")
        self.assertEqual(fresh["next"]["index"], 1)
        self.assertEqual(request(self.a, "state")["learner"]["checks"], 1)

    def test_prerequisite_then_return(self):
        t = self.gap(1, False)
        self.assertEqual(t["next"]["mode"], "prerequisite")
        self.assertEqual(t["next"]["index"], 0)
        base = self.open()
        self.assertEqual(base["question"]["plan"]["mode"], "prerequisite")
        t = self.response(base, ["present", "present"])
        self.assertEqual((t["next"]["index"], t["next"]["mode"]), (1, "rebuild"))
        self.assertEqual(self.open(1)["question"]["question"], "What do you time for a single swing?")

    def test_correction_replans_without_inflating_mastery(self):
        q = self.gap()
        info = request(
            self.a,
            "override",
            dict(attempt_id=q["attempt_id"], action="correct", correction="concept_gap"),
        )
        self.assertEqual(info["next"]["mode"], "rebuild")
        self.assertEqual(request(self.a, "state")["learner"]["checks"], 0)
        self.assertEqual(request(self.a, "state")["learner"]["total"], 1)

    def test_two_day_check_and_seven_day_erasure(self):
        self.response(self.open(), ["present", "present"])
        with patch.object(m, "now", return_value=m.now() + 172801):
            self.assertEqual(request(self.a, "state")["learner"]["next"]["mode"], "recall")
        with patch.object(m, "now", return_value=m.now() + 604801):
            request(self.a, "session", {})
            s = request(self.a, "state")
            self.assertIsNone(s["material"])
            self.assertEqual(s["learner"]["total"], 1)

    def test_cross_chapter_memory_and_clear(self):
        self.gap()
        self.code = self.guide(self.a)
        self.assertEqual(self.open()["question"]["plan"]["mode"], "bridge")
        self.assertEqual(request(self.b, "state")["learner"]["total"], 0)
        request(self.a, "learner/clear", {})
        self.assertEqual(request(self.a, "state")["learner"]["total"], 0)
        self.assertEqual(self.open()["question"]["plan"]["mode"], "first")

    def test_coaching_boundaries_and_no_answer_log(self):
        t = self.open()
        payload = dict(attempt_id=t["attempt_id"], doubt="explainAgain987", language="Hindi", share=True)
        request(self.a, "coach", payload, code=409)
        for _ in range(3):
            t = self.response(t, ["present", "absent"])
        self.assertEqual((t["diagnosis"], t["checks"]), ("concept_gap", 1))
        request(self.b, "coach", payload, code=404)
        request(self.a, "coach", dict(payload, share=False), code=403)
        with patch.object(
            ev, "call_model", return_value={"explanation": "Think of a wave.", "prompt": "What repeats?"}
        ):
            result = request(self.a, "coach", payload)
            self.assertEqual(result["page"], 2)
        with m.connection() as c:
            raw = str(list(c.iterdump()))
            self.assertNotIn("explainAgain987", raw)
            self.assertNotIn("test-phrase-19283", raw)

    def test_resume_and_independent_histories(self):
        t = self.gap(1)
        aid = t["attempt_id"]
        self.assertEqual(request(self.a, "state")["resume"]["id"], aid)
        self.assertEqual(request(self.a, "resume", {"attempt_id": aid})["diagnosis"], "language_gap")
        request(self.b, "resume", {"attempt_id": aid}, code=404)
        self.assertEqual(self.open(1)["question"]["plan"]["mode"], "bridge")

    def test_metadata_and_invalid_references_dropped(self):
        data = deepcopy(self.fixture)
        data["title"] = "Fictional University"
        data["sections"][0]["term"] = "College name"
        pages = study.pages_input(
            [{"page": 2, "text": "Professor Jones\n" + data["sections"][1]["excerpt"]}]
        )
        self.assertNotIn("Professor", pages[0]["text"])
        guide = study.validate(data, pages)
        self.assertEqual(len(guide["sections"]), 1)
        self.assertIsNone(guide["sections"][0]["requires"])
        self.assertNotIn("University", guide["title"])

    def test_second_english_answer_is_not_proof_of_language_gap(self):
        t = self.response(self.open(), ["present", "absent"])
        t = answer(self.a, t, "", skip=True)
        reply = {
            "language_used": "English",
            "items": [dict(index=i, status="present", quote="both") for i in range(2)],
            "hint": "Think again",
            "example": "A swing",
        }
        with patch.object(ev, "call_model", return_value=reply):
            t = answer(self.a, t, "both", share=True)
        self.assertEqual((t["diagnosis"], t["prompted"]), ("complete", True))
        # It took help to get there, so it does not count as explained independently.
        self.assertEqual(request(self.a, "state")["learner"]["checks"], 0)

    def test_repeat_gap_can_switch_support_and_respects_no_double_count(self):
        t = self.gap(0, False)
        self.response(t, ["present", "absent"], stage="rewrite")
        new = self.open()
        self.assertEqual(new["question"]["plan"]["support"], "hindi")
        self.assertEqual(request(self.a, "state")["learner"]["total"], 1)
