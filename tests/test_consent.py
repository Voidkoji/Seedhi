"""Age gate for AI checks, shared closed-book answers and per-idea second opinions."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from backend import evaluation as ev
from backend import main as m
from test_seedhi import answer, complete, enroll, full, init, period, request, start


class Consent(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        m.DB = Path(self.temp.name) / "test.db"
        m.KEY = ""
        m.ADMIN = "z" * 48
        m.PILOT_ENGINE = "auto"
        m.BILLING = "free"
        m.init()
        self.admin = {"authorization": "Bearer " + m.ADMIN, "content-type": "application/json"}

    def tearDown(self):
        self.temp.cleanup()

    def test_ai_checks_need_adult_confirmation(self):
        m.KEY = "test-only"
        h = init(adult=False)
        state = request(h, "state")
        self.assertFalse(state["adult"])
        self.assertTrue(state["pilot_ai"])
        self.assertFalse(state["ai_paid"])
        request(h, "start", {"question_id": "series-1", "engine": "gemini"}, code=403)
        local = start(h)
        self.assertEqual(local["engine"], "local")
        request(h, "pilot/enroll", {"consent": True}, code=403)
        request(h, "session", {"adult": True})
        self.assertTrue(request(h, "state")["adult"])
        q = start(h, engine="gemini")
        text = full("series")
        reply = {
            "items": [dict(index=i, status="present", quote=text) for i in range(2)],
            "language_used": "English",
            "hint": "Trace one charge.",
            "example": "One loop, one current.",
        }
        with patch.object(ev, "call_model", return_value=reply):
            out = answer(h, q, text, share=True)
        self.assertEqual(out["diagnosis"], "complete")
        self.assertEqual(
            [card["second"] for card in out["evidence"]],
            [{"english": "present"}, {"english": "present"}],
        )

    def test_local_pilot_needs_no_age_confirmation(self):
        h = init(adult=False)
        self.assertFalse(request(h, "state")["pilot_ai"])
        enroll(h)

    def test_shared_recall_answers_are_opt_in_blind_and_expire(self):
        h = init()
        enroll(h)
        complete(h)
        later = m.now() + m.WINDOW + 1
        with patch.object(m, "now", return_value=later):
            pilot = request(h, "state")["pilot"]
            first = pilot[0]
            period(h, 1, "recall", answer="Shared answer 4417", closed_book=True, share_answer=True)
            period(h, 2, "recall", answer="Private answer 9921", closed_book=True)
            request(h, "pilot/answers.csv", code=403)
            shared = request(self.admin, "pilot/answers.csv")
            self.assertEqual(len(shared), 1)
            self.assertEqual(shared[0]["answer"], "Shared answer 4417")
            self.assertEqual(shared[0]["question"], m.RECALL[first["topic"]])
            self.assertEqual(
                list(shared[0]), ["grading_id", "question", "idea_1", "idea_2", "answer", "score_0_to_2", "reason"]
            )
            rows = request(self.admin, "pilot/export.csv")
            self.assertNotIn("4417", str(rows))
            flags = {r["period"]: r["recall_answer_shared"] for r in rows}
            self.assertEqual(flags, {"1": "1", "2": "0"})
            with m.connection() as c:
                self.assertNotIn("9921", str(list(c.iterdump())))
        with patch.object(m, "now", return_value=later + m.SHARED_ANSWER + 1):
            self.assertEqual(request(self.admin, "pilot/answers.csv"), [])
            with m.connection() as c:
                self.assertNotIn("4417", str(list(c.iterdump())))

    def test_paid_billing_is_disclosed(self):
        m.BILLING = "paid"
        self.assertTrue(request(init(), "state")["ai_paid"])


if __name__ == "__main__":
    unittest.main()
