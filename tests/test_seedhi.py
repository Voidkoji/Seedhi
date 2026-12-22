import csv
import io
import json
import secrets
import tempfile
import unittest
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from backend import evaluation as ev
from backend import main as m
from backend import study
from backend.course import BANK, GLOSSARY, LESSONS


def headers():
    return {
        "x-session-id": str(uuid.uuid4()),
        "authorization": "Bearer " + secrets.token_hex(32),
        "content-type": "application/json",
    }


def request(h, path, b=None, method=None, code=200):
    status, mime, raw = m.dispatch(
        method or ("POST" if b is not None else "GET"),
        "/api/" + path,
        h,
        json.dumps(b or {}).encode(),
        "test",
    )
    assert status == code, (path, status, raw[:300])
    return (
        json.loads(raw) if "json" in mime else list(csv.DictReader(io.StringIO(raw.decode("utf-8-sig"))))
    )


def init(ack=True, adult=True):
    h = headers()
    request(h, "session", {"ai_acknowledged": ack, "adult": ack and adult})
    return h


def start(h, q="series-1", engine="local"):
    return request(h, "start", {"question_id": q, "engine": engine})


def answer(h, q, text, code=200, **extra):
    return request(
        h,
        "attempt",
        dict(
            {
                "version": q["version"],
                "answer": text,
                "stage": q["stage"],
                "attempt_id": q["attempt_id"],
                "ai_acknowledged": True,
            },
            **extra,
        ),
        code=code,
    )


def enroll(h):
    request(h, "pilot/enroll", {"consent": True})


def period(h, i, action="begin", code=200, **kw):
    return request(h, "pilot/" + action, {"period": i, **kw}, code=code)


def full(topic):
    return (
        "Current is equal because there is only one path."
        if topic == "series"
        else "Voltage is the same because both branches use the same two nodes."
    )


def partial(topic):
    return "Both have the same current." if topic == "series" else "The voltage is the same."


def partial_hindi(topic):
    return "Dono mein current same hai." if topic == "series" else "Dono ka voltage same hai."


def to_hindi(h, q, text, **kw):
    """Answer in English, get the focused question, and move on to Hindi."""
    q = answer(h, q, text, **kw)
    assert q["stage"] == "focus", q
    q = answer(h, q, "", skip=True)
    assert q["stage"] == "hindi", q
    return q


def complete(h):
    for i in (1, 2):
        period(h, i)
        r = request(h, "state")["pilot"][i - 1]
        if r["method"] == "usual":
            assert "lesson" not in r
            q = answer(h, r["active"], partial(r["topic"]))
            assert q["stage"] == "lesson" and "diagnosis" not in q
            assert request(h, "state")["pilot"][i - 1]["lesson"]["lines"]
            q = answer(h, q, full(r["topic"]), stage="rewrite")
            assert q["stage"] == "done" and "retry_result" not in q
        else:
            q = answer(h, to_hindi(h, r["active"], partial(r["topic"])), partial_hindi(r["topic"]))
            assert q["diagnosis"] == "concept_gap", q
            request(
                h,
                "override",
                {"attempt_id": q["attempt_id"], "action": "correct", "correction": "language_gap"},
            )
            q = answer(h, q, full(r["topic"]), stage="rewrite")
            assert q["retry_result"] == "complete"
        period(h, i, "finish")


SAMPLE = {
    "title": "Waves",
    "sections": [
        dict(
            heading="Wave motion",
            page=2,
            term="Amplitude",
            definition="Maximum displacement",
            question="Define amplitude and period.",
            explanation="They measure distance and time.",
            hint="Consider a swing.",
            example="One cycle may take two seconds.",
            frame="Amplitude is ___ and period is ___.",
            ideas=["Amplitude is the maximum displacement", "The period is the time for a cycle"],
            excerpt="Amplitude is the maximum displacement. The period is the time for a cycle.",
        )
    ],
}


class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        m.DB = Path(self.temp.name) / "test.db"
        m.KEY = ""
        m.ADMIN = "z" * 48
        m.init()
        self.admin = {"authorization": "Bearer " + m.ADMIN, "content-type": "application/json"}

    def tearDown(self):
        self.temp.cleanup()

    def test_bank_pairs_and_locked_terms(self):
        self.assertEqual(len(BANK), 6)
        for q in BANK.values():
            self.assertEqual(len(q["ideas"]), 2)
            self.assertTrue(all(t in GLOSSARY for t in q["terms"]))
            d = m.diagnose(q, ["present", "absent"], ["present", "absent"])
            self.assertEqual(d["diagnosis"], "concept_gap")
            for item in d["evidence"]:
                self.assertIn(item["source_excerpt"], LESSONS[q["topic"]]["lines"])
                self.assertTrue(item["source_url"].startswith("https://openstax.org/"))

    def test_both_absent_and_mixed(self):
        for english, hindi, label in [
            (["absent"] * 2, ["absent"] * 2, "concept_gap"),
            (["absent"] * 2, ["present", "absent"], "mixed"),
            (["present", "absent"], ["absent", "present"], "language_gap"),
            (["present", "contradicted"], ["present", "absent"], "misconception"),
        ]:
            self.assertEqual(m.diagnose(BANK["parallel-1"], english, hindi)["diagnosis"], label)

    def test_english_complete_skips_hindi(self):
        h = init()
        for t in LESSONS:
            q = answer(h, start(h, t + "-1"), full(t))
            self.assertEqual(q["stage"], "done")
            self.assertEqual(q["diagnosis"], "complete")

    def test_optional_why(self):
        h = init()
        for t in LESSONS:
            answer(h, start(h, t + "-1"), full(t))
        q = answer(h, start(h), full("series"))
        self.assertEqual(q["stage"], "why")
        self.assertEqual(answer(h, q, "", skip=True)["diagnosis"], "complete")

    def test_hindi_devanagari(self):
        h = init()
        for t, hi in [
            ("series", "करंट का एक ही रास्ता है।"),
            ("parallel", "दोनों शाखाएँ समान दो नोड पर जुड़ी हैं।"),
        ]:
            q = to_hindi(h, start(h, t + "-1"), partial(t))
            self.assertEqual(answer(h, q, hi)["diagnosis"], "language_gap")

    def test_hinglish_and_rewrite(self):
        h = init()
        q = to_hindi(h, start(h), partial("series"))
        q = answer(h, q, "Dono mein current same hai kyunki ek hi raasta hai.")
        self.assertEqual(q["diagnosis"], "language_gap")
        self.assertEqual(q["evidence"][1]["hindi_status"], "present")
        r = answer(h, q, full("series"), stage="rewrite")
        self.assertEqual(r["retry_result"], "complete")
        self.assertEqual(r["diagnosis"], "language_gap")
        answer(h, q, "extra", 409, stage="rewrite")

    def test_clarify_once(self):
        h = init()
        q = to_hindi(h, start(h), "Maybe current is equal.")
        q = answer(h, q, "Shayad current same hai.")
        self.assertEqual(q["stage"], "clarify")
        q = answer(h, q, "Shayad same hai.")
        self.assertEqual((q["diagnosis"], q["reason"], q["stage"]), ("uncertain", "unclear", "feedback"))

    def test_contradiction_and_conflict(self):
        h = init()
        q = to_hindi(h, start(h), "Current decreases.")
        self.assertEqual(answer(h, q, "Current kam hota hai")["diagnosis"], "misconception")
        h = init()
        right = "Dono mein current same hai kyunki ek hi raasta hai."
        q = answer(h, to_hindi(h, start(h), "Current decreases."), right)
        self.assertEqual(q["stage"], "clarify")
        self.assertIn("alag baat", q["prompt"])
        q = answer(h, q, right)
        self.assertEqual((q["diagnosis"], q["reason"]), ("uncertain", "conflict"))

    def test_focused_english_question(self):
        h = init()
        q = answer(h, start(h), partial("series"))
        self.assertEqual((q["stage"], q["respond_in"]), ("focus", "english"))
        self.assertEqual(q["prompt"], BANK["series-1"]["focus"])
        self.assertNotIn("diagnosis", q)
        done = answer(h, q, "There is only one path for the charge.")
        self.assertEqual((done["diagnosis"], done["stage"], done["prompted"]), ("complete", "done", True))
        self.assertEqual([c["prompted"] for c in done["evidence"]], [False, True])
        # A correction in English replaces the earlier wrong claim.
        q = answer(h, start(h), "The second one gets less current.")
        q = answer(h, q, "Sorry, the current is the same. There is only one path.")
        self.assertEqual(q["diagnosis"], "complete")

    def test_not_knowing_is_a_concept_gap_and_skips_are_recorded(self):
        h = init()
        q = answer(h, to_hindi(h, start(h), "I don't know."), "Pata nahi.")
        self.assertEqual(q["diagnosis"], "concept_gap")
        q = to_hindi(h, start(h), partial("series"))
        q = answer(h, q, "", skip=True)
        self.assertEqual((q["diagnosis"], q["skipped"]), ("concept_gap", ["focus", "hindi"]))
        answer(h, start(h), "", 409, skip=True)

    def test_english_at_the_hindi_step_counts_as_english(self):
        h = init()
        q = answer(h, to_hindi(h, start(h), partial("series")), full("series"))
        self.assertEqual((q["diagnosis"], q["prompted"]), ("complete", True))
        q = answer(h, to_hindi(h, start(h), partial("series")), partial("series"))
        self.assertEqual(q["stage"], "clarify")
        q = answer(h, q, partial("series"))
        self.assertEqual((q["diagnosis"], q["reason"]), ("uncertain", "language"))

    def test_acknowledgement_and_ai_consent(self):
        h = init(False)
        q = start(h)
        answer(h, q, "same", 403)
        request(h, "session", {"ai_acknowledged": True, "adult": True})
        answer(h, q, "same", 403, ai_acknowledged=False)
        m.KEY = "test"
        q = start(h, engine="gemini")
        answer(h, q, "same", 403)
        request(h, "study", {"pages": []}, code=403)

    def test_anonymous_isolation(self):
        a, b = init(), init()
        q = start(a)
        answer(b, q, "same", 404)
        request({**b, "x-session-id": a["x-session-id"]}, "state", code=401)
        request({**b, "x-session-id": a["x-session-id"]}, "session", {}, code=401)
        q = answer(a, q, full("series"))
        action = {"attempt_id": q["attempt_id"], "action": "confirm"}
        request(b, "override", action, code=404)
        request(a, "override", action)
        request(a, "override", action, code=409)
        self.assertEqual(request(b, "state")["history"], [])
        request(a, "session", method="DELETE")
        request(a, "state", code=401)
        request(b, "state")

    def test_fifteen_parallel_students(self):
        def work(i):
            h = init()
            enroll(h)
            period(h, 1)
            s = request(h, "state")
            answer(h, s["pilot"][0]["active"], partial(s["pilot"][0]["topic"]))
            return h, s

        with ThreadPoolExecutor(max_workers=8) as pool:
            people = list(pool.map(work, range(15)))
        codes = {s["participant"] for _, s in people}
        self.assertEqual(len(codes), 15)
        for h, s in people:
            self.assertEqual(request(h, "state")["participant"], s["participant"])
            self.assertEqual(
                {r["participant_code"] for r in request(h, "me/export.csv")}, {s["participant"]}
            )
        rows = request(self.admin, "pilot/export.csv")
        self.assertEqual(len(rows), 30)
        self.assertTrue(
            all(6 <= len([x for x in rows if int(x["sequence"]) == i]) <= 8 for i in range(1, 5))
        )

    def test_pilot_and_review(self):
        h = init()
        enroll(h)
        request(h, "pilot/export.csv", code=403)
        request(h, "start", {"question_id": "series-1"}, code=409)
        self.assertNotIn("lessons", request(h, "state"))
        period(h, 2, code=409)
        complete(h)
        period(h, 1, "recall", 409, answer="test", closed_book=True)
        with patch.object(m, "now", return_value=m.now() + m.WINDOW + 1):
            for p in request(h, "state")["pilot"]:
                period(h, p["period"], "recall", answer=full(p["topic"]), closed_book=True)
                period(h, p["period"], "recall", 409, answer="test", closed_book=True)
            self.assertFalse(request(h, "state")["locked"])
        data = request(self.admin, "pilot/export.csv")
        first = next(r for r in data if r["method"] == "seedhi")
        self.assertEqual(first["second_attempt_completed"], "1")
        self.assertEqual(first["student_correction"], "language_gap")
        self.assertEqual(first["false_concept_gap"], "")
        request(
            self.admin,
            "pilot/review",
            {
                "participant_code": first["participant_code"],
                "period": int(first["period"]),
                "reviewer_diagnosis": "language_gap",
                "reviewer_score": 2,
            },
        )
        data = request(self.admin, "pilot/export.csv")
        self.assertEqual(next(r for r in data if r["method"] == "seedhi")["false_concept_gap"], "1")
        self.assertNotIn(h["x-session-id"], str(data))
        self.assertNotIn("Current is equal", str(data))

    def test_concurrent_duplicate(self):
        h = init()
        q = start(h)
        with ThreadPoolExecutor(2) as pool:

            def submit(i):
                b = {
                    "attempt_id": q["attempt_id"],
                    "version": 0,
                    "stage": "english",
                    "answer": full("series"),
                    "ai_acknowledged": True,
                }
                return m.dispatch("POST", "/api/attempt", h, json.dumps(b).encode(), "local")[0]

            self.assertEqual(sorted(pool.map(submit, [1, 2])), [200, 409])

    def test_model_evidence_contract(self):
        a = full("series")
        response = {
            "items": [dict(index=i, status="present", quote=a) for i in range(2)],
            "hint": "Think about the circuit.",
            "example": "A new example",
        }
        self.assertEqual(len(ev.validate(response, BANK["series-1"], a)["items"]), 2)
        response["items"][1]["quote"] = "invented"
        with self.assertRaises(ev.ModelError):
            ev.validate(response, BANK["series-1"], a)

    def test_pdf_contract_and_private_chapter(self):
        m.KEY = "test-only"
        h = init()
        b = init()
        row = SAMPLE["sections"][0]
        with patch.object(ev, "call_model", return_value=SAMPLE):
            d = request(h, "study", {"pages": [{"page": 2, "text": row["excerpt"]}], "share": True})
            request(
                h,
                "study",
                {"pages": [{"page": 2, "text": "Unrelated text from another chapter."}], "share": True},
                code=502,
            )
        request(h, "study/approve", {"material": d}, code=403)
        ref = request(h, "study/approve", {"material": d, "reviewed": True})["code"]
        self.assertIsNone(request(b, "state")["material"])
        q = start(h, ref + "-0", "gemini")
        response = {
            "items": [dict(index=i, status="present", quote="test") for i in range(2)],
            "hint": "Check again",
            "example": "Some example",
        }
        with patch.object(ev, "call_model", return_value=response):
            out = answer(h, q, "test answer", share=True)
            self.assertEqual(out["evidence"][0]["page"], 2)
        request(h, "study/remove", {})
        self.assertIsNone(request(h, "state")["material"])

    def test_scan_bounds(self):
        with self.assertRaises(ValueError):
            study.pages_input([{"page": 1, "image": "text"}])
        with self.assertRaises(ValueError):
            study.pages_input([{"page": 1, "text": "t" * 50001}])
        self.assertTrue(
            study.validate(SAMPLE, [{"page": 2, "image": True, "text": ""}])["sections"][0]["scan"]
        )

    def test_origin_and_static_allowlist(self):
        self.assertEqual(
            m.dispatch("GET", "/api/state", {"origin": "https://outside.example"}, b"", "ip")[0], 403
        )
        for resource in ("/.env", "/backend/main.py", "/pilot.sqlite3"):
            self.assertNotEqual(m.dispatch("GET", resource, {}, b"", "ip")[0], 200)
        self.assertEqual(m.dispatch("GET", "/", {}, b"", "ip")[0], 200)
        self.assertIn("frame-ancestors 'none'", m.SECURITY["Content-Security-Policy"])

    def test_study_draft_can_only_be_saved_once_by_originating_student(self):
        m.KEY = "test-only"
        h = init()
        other = init()
        pages = [{"page": 2, "text": SAMPLE["sections"][0]["excerpt"]}]
        with patch.object(ev, "call_model", return_value=SAMPLE):
            d = request(h, "study", {"pages": pages, "share": True})
            pending = {"material": d, "reviewed": True}
            request(other, "study/approve", pending, code=409)
            request(
                h, "study/approve", {"material": dict(d, title="Edited"), "reviewed": True}, code=409
            )
            request(h, "study/approve", pending)
            request(h, "study/approve", pending, code=409)
            request(h, "study", {"pages": pages, "share": True})
            with patch.object(m, "now", return_value=m.now() + 3601):
                request(h, "study/approve", pending, code=409)
                self.assertEqual(request(h, "state")["material"]["title"], "Waves")
            with patch.object(m, "now", return_value=m.now() + 86401):
                self.assertIsNone(request(h, "state")["material"])

    def test_guide_scan_and_disclosure(self):
        m.KEY = "test-only"
        h = init(False)
        pages = [{"page": 2, "image": "/9j/2Q=="}]
        with patch.object(ev, "call_model", return_value=SAMPLE) as model:
            request(h, "study", {"pages": pages, "share": True}, code=403)
            model.assert_not_called()
            request(h, "session", {"ai_acknowledged": True})
            request(h, "study", {"pages": pages, "share": True}, code=403)
            model.assert_not_called()
            request(h, "session", {"adult": True})
            guide = request(h, "study", {"pages": pages, "share": True})
            self.assertTrue(guide["sections"][0]["scan"])
            self.assertNotIn("image", guide["sections"][0])
            self.assertEqual(
                model.call_args.args[0]["contents"][0]["parts"][1]["inlineData"]["mimeType"],
                "image/jpeg",
            )

    def test_model_http_response_and_failure(self):
        first = SAMPLE["sections"][0]
        payload = {
            "candidates": [
                {"content": {"parts": [{"text": json.dumps(SAMPLE)}]}, "finishReason": "STOP"}
            ]
        }
        with patch.object(ev.urllib.request, "build_opener") as client:
            client.return_value.open.return_value.__enter__.return_value.read.return_value = json.dumps(
                payload
            ).encode()
            data = study.generate(
                [{"page": 2, "image": "", "text": first["excerpt"]}], "mock-only-key", m.MODEL
            )
            self.assertEqual(data["sections"][0]["question"], first["question"])
            outgoing = client.return_value.open.call_args.args[0]
            self.assertNotIn("mock-only-key", outgoing.full_url)
            self.assertEqual(
                json.loads(outgoing.data)["generationConfig"]["responseMimeType"], "application/json"
            )
            client.return_value.open.side_effect = TimeoutError()
            with self.assertRaises(ev.ModelError):
                ev.call_model({}, "mock-only-key", m.MODEL, 1)

    def test_english_feedback_does_not_persist_raw_answers(self):
        h = init()
        private = "There is only one path and current stays the same. randomtest9877"
        a = answer(h, start(h), private)
        self.assertIn("current", a["glossary"])
        with m.connection() as c:
            self.assertNotIn("randomtest9877", str(list(c.iterdump())))
        with patch.object(m, "now", return_value=m.now() + m.RETENTION + 1):
            request(h, "state", code=401)
            request(h, "session", {})
            self.assertEqual(request(h, "state")["history"], [])

    def test_practice_recall_stays_locked_until_both_finished(self):
        h = init()
        enroll(h)
        period(h, 1)
        p = request(h, "state")["pilot"][0]
        period(h, 1, "finish", 409)
        answer(h, p["active"], full(p["topic"]))
        period(h, 1, "finish")
        with patch.object(m, "now", return_value=m.now() + m.WINDOW + 10):
            self.assertNotIn("recall_question", request(h, "state")["pilot"][0])
            period(h, 1, "recall", 409, answer="still closed", closed_book=True)

    def test_no_cloud_substitution(self):
        h = init()
        request(h, "start", {"question_id": "series-1", "engine": "gemini"}, code=503)
        m.KEY = "test-only"
        q = start(h, engine="gemini")
        with patch.object(ev, "call_model", side_effect=ev.ModelError()):
            answer(h, q, full("series"), 502, share=True)
        self.assertEqual(request(h, "state")["history"], [])

    def test_hosted_adapter(self):
        if not m.app:
            self.skipTest("Optional FastAPI dependencies unavailable.")
        from fastapi.testclient import TestClient

        with TestClient(m.app, base_url="http://localhost") as client:
            h = headers()
            self.assertEqual(client.post("/api/session", headers=h, json={}).status_code, 200)
            self.assertEqual(client.get("/api/state", headers=h).status_code, 200)
            self.assertEqual(client.get("/").status_code, 200)
            self.assertEqual(client.get("/health", headers={"host": "other.invalid"}).status_code, 400)
            self.assertEqual(
                client.options(
                    "/api/attempt",
                    headers={
                        "origin": f"http://localhost:{m.PORT}",
                        "access-control-request-method": "POST",
                        "access-control-request-headers": "authorization,x-session-id,content-type",
                    },
                ).status_code,
                200,
            )


if __name__ == "__main__":
    unittest.main()
