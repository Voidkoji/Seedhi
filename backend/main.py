"""Seedhi. Local stdlib launcher and optional FastAPI hosting share this application."""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import ipaddress
import json
import os
import re
import secrets
import sqlite3
import sys
import threading
import time
import uuid
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlsplit

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "backend"
from . import coach, units
from .course import BANK, GLOSSARY, LESSONS, RECALL, REVISION, evidence_source
from .decision import LABELS, STATUSES, clash, decide, label, merge
from .evaluation import CHECKER_HASH, PROMPT_HASH, ModelError, evaluate, language_of, local, suspicious
from .study import generate, pages_input

ROOT = Path(__file__).resolve().parent.parent
for f in [ROOT / "backend" / ".env", ROOT / ".env"]:
    if f.is_file():
        for line in f.read_text(encoding="utf-8-sig").splitlines():
            name, eq, value = line.strip().partition("=")
            if eq and name in (
                "GEMINI_API_KEY",
                "GEMINI_MODEL",
                "SEEDHI_ORIGINS",
                "SEEDHI_HOSTS",
                "SEEDHI_DB",
                "SEEDHI_ADMIN_TOKEN",
                "SEEDHI_TRUSTED_PROXIES",
                "SEEDHI_PILOT_ENGINE",
                "SEEDHI_GEMINI_BILLING",
                "SEEDHI_PREVIEW_UNITS",
            ):
                os.environ.setdefault(name, value.strip().strip('"').strip("'"))
DB = Path(os.getenv("SEEDHI_DB", str(Path.home() / ".seedhi" / "pilot.sqlite3")))
KEY = os.getenv("GEMINI_API_KEY", "").strip()
MODEL = os.getenv("GEMINI_MODEL") or "gemini-3.5-flash-lite"
ADMIN = os.getenv("SEEDHI_ADMIN_TOKEN", "")
PORT = int(os.getenv("SEEDHI_PORT", "4317"))
HOSTS = {"127.0.0.1", "localhost"}
for host in os.getenv("SEEDHI_HOSTS", "").split(","):
    host = host.strip().lower()
    if not host:
        continue
    if not re.fullmatch(r"[a-z0-9][a-z0-9.-]*", host):
        raise ValueError("Use exact host names without ports.")
    HOSTS.add(host)
ORIGINS = {
    f"http://127.0.0.1:{PORT}",
    f"http://localhost:{PORT}",
}
for o in os.getenv("SEEDHI_ORIGINS", "").split(","):
    if not o.strip():
        continue
    u = urlsplit(o.strip().rstrip("/"))
    if (
        u.scheme != "https"
        or not u.hostname
        or u.path
        or u.query
        or u.fragment
        or u.username
        or "*" in o
    ):
        raise ValueError("Use exact HTTPS origins.")
    ORIGINS.add(u.geturl())
# Only these reverse proxies may report the client address in X-Forwarded-For.
TRUSTED = [
    ipaddress.ip_network(p.strip(), strict=False)
    for p in os.getenv("SEEDHI_TRUSTED_PROXIES", "").split(",")
    if p.strip()
]
# The server, not the browser, decides how pilot answers are checked.
PILOT_ENGINE = os.getenv("SEEDHI_PILOT_ENGINE", "auto").strip().lower()
if PILOT_ENGINE not in ("auto", "gemini", "local"):
    raise ValueError("SEEDHI_PILOT_ENGINE must be auto, gemini or local.")
# Disclosed to learners: "paid" means a Gemini key linked to an active Cloud Billing account.
BILLING = os.getenv("SEEDHI_GEMINI_BILLING", "free").strip().lower()
if BILLING not in ("free", "paid"):
    raise ValueError("SEEDHI_GEMINI_BILLING must be free or paid.")


def accuracy():
    """Seedhi's own test results. They are shown only while they describe the checks that are running."""
    try:
        tested = json.loads((ROOT / "benchmark" / "results.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    now_running = {"offline": (CHECKER_HASH, None), "gemini": (PROMPT_HASH, MODEL)}
    return {k: v for k, v in tested.items() if (v.get("version"), v.get("model")) == now_running.get(k)}


ACCURACY = accuracy()
ADULT = "AI checks are only for people aged 18 or over. Turn them off in Settings to use offline checks."
LIMIT = 3600000
RETENTION = 30 * 86400
SHARED_ANSWER = 14 * 86400
WINDOW = 48 * 3600
# Units a teacher has signed join the course. The preview switch also shows unsigned ones, marked as drafts.
units.load(os.getenv("SEEDHI_PREVIEW_UNITS", "").strip() == "1")
STEPS = ("english", "focus", "hindi", "clarify", "why")
SEQUENCES = [
    (("series", "seedhi"), ("parallel", "usual")),
    (("parallel", "usual"), ("series", "seedhi")),
    (("parallel", "seedhi"), ("series", "usual")),
    (("series", "usual"), ("parallel", "seedhi")),
]


class Problem(Exception):
    def __init__(self, status, msg, retry=None):
        self.status = status
        self.msg = msg
        self.retry = retry
        super().__init__(msg)


def require(cond, msg="Invalid request.", code=422):
    if not cond:
        raise Problem(code, msg)


def now():
    return int(time.time())


def uid():
    return uuid.uuid4().hex


def digest(s):
    return hashlib.sha256(s.encode()).hexdigest()


@contextmanager
def connection(write=False):
    c = sqlite3.connect(DB, timeout=8)
    c.row_factory = sqlite3.Row
    try:
        c.execute("PRAGMA foreign_keys=ON")
        if write:
            c.execute("BEGIN IMMEDIATE")
        yield c
        c.commit()
    except BaseException:
        c.rollback()
        raise
    finally:
        c.close()


def init():
    DB.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    with connection(True) as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS students (
            sid TEXT PRIMARY KEY, secret TEXT NOT NULL, participant TEXT UNIQUE NOT NULL,
            created INTEGER NOT NULL, touched INTEGER NOT NULL, arm INTEGER, ai_ok INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS attempts (
            id TEXT PRIMARY KEY, sid TEXT REFERENCES students(sid) ON DELETE CASCADE,
            qid TEXT NOT NULL, scope TEXT NOT NULL, engine TEXT NOT NULL, started INTEGER NOT NULL,
            updated INTEGER NOT NULL, stage TEXT NOT NULL, version INTEGER NOT NULL,
            evidence TEXT NOT NULL DEFAULT '{}', diagnosis TEXT, decision TEXT, corrected TEXT, reviewer TEXT,
            retried INTEGER DEFAULT 0, retry_result TEXT, clarified INTEGER DEFAULT 0, aided INTEGER DEFAULT 0);
        CREATE INDEX IF NOT EXISTS student_attempts ON attempts(sid,scope,updated);
        CREATE TABLE IF NOT EXISTS periods (
            sid TEXT REFERENCES students(sid) ON DELETE CASCADE, period INTEGER NOT NULL, topic TEXT NOT NULL,
            method TEXT NOT NULL, started INTEGER, finished INTEGER, recalled INTEGER, recall_score INTEGER,
            reviewed_score INTEGER, attempt TEXT, PRIMARY KEY(sid,period));
        CREATE TABLE IF NOT EXISTS materials (
            sid TEXT PRIMARY KEY REFERENCES students(sid) ON DELETE CASCADE, code TEXT, body TEXT, created INTEGER);
        CREATE TABLE IF NOT EXISTS drafts (
            sid TEXT PRIMARY KEY REFERENCES students(sid) ON DELETE CASCADE, fingerprint TEXT NOT NULL, created INTEGER);
        CREATE TABLE IF NOT EXISTS limits (bucket TEXT PRIMARY KEY, start INTEGER, count INTEGER);
        """)
        c.executescript(coach.SCHEMA)
        c.executescript("""
        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT, sid TEXT NOT NULL REFERENCES students(sid) ON DELETE CASCADE,
            period INTEGER NOT NULL, field TEXT NOT NULL, value TEXT NOT NULL, previous TEXT, reason TEXT,
            stamp INTEGER NOT NULL);
        CREATE INDEX IF NOT EXISTS review_period ON reviews(sid,period,field,id);
        CREATE TABLE IF NOT EXISTS grading (
            id TEXT PRIMARY KEY, sid TEXT NOT NULL REFERENCES students(sid) ON DELETE CASCADE,
            period INTEGER NOT NULL, kind TEXT NOT NULL, UNIQUE(sid,period,kind));
        CREATE TRIGGER IF NOT EXISTS reviews_append_only BEFORE UPDATE ON reviews
            BEGIN SELECT RAISE(ABORT, 'reviews are append-only'); END;
        """)
        for table, columns in MIGRATIONS.items():
            have = {r[1] for r in c.execute(f"PRAGMA table_info({table})")}
            for name, kind in columns:
                if name not in have:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {name} {kind}")
        purge(c)


ATTEMPT_COLUMNS = (
    ("local_diagnosis", "TEXT"),
    ("agreement", "REAL"),
    ("model", "TEXT"),
    ("prompt_hash", "TEXT"),
    ("checker_hash", "TEXT"),
    ("rubric", "TEXT"),
    ("flagged", "INTEGER NOT NULL DEFAULT 0"),
    ("tokens_in", "INTEGER NOT NULL DEFAULT 0"),
    ("tokens_out", "INTEGER NOT NULL DEFAULT 0"),
    # Pilot answers are kept only when the participant agreed to share them with the reviewer.
    ("answers", "TEXT"),
)
MIGRATIONS = {
    "attempts": ATTEMPT_COLUMNS,
    "students": (("adult", "INTEGER NOT NULL DEFAULT 0"), ("share_study", "INTEGER NOT NULL DEFAULT 0")),
    # A closed-book answer is kept only when the learner chooses to share it with the reviewer.
    "periods": (("recall_text", "TEXT"),),
}


def purge(c):
    c.execute("DELETE FROM students WHERE touched<?", (now() - RETENTION,))
    c.execute("DELETE FROM long_guides WHERE until_time<=?", (now(),))
    c.execute(
        "DELETE FROM attempts WHERE qid LIKE 'pdf%' AND sid IN (SELECT sid FROM materials WHERE created<=? AND sid NOT IN (SELECT sid FROM long_guides))",
        (now() - 86400,),
    )
    c.execute(
        "DELETE FROM materials WHERE created<=? AND sid NOT IN (SELECT sid FROM long_guides)",
        (now() - 86400,),
    )
    c.execute("DELETE FROM drafts WHERE created<=?", (now() - 3600,))
    c.execute(
        "UPDATE periods SET recall_text=NULL WHERE recall_text IS NOT NULL AND recalled<?",
        (now() - SHARED_ANSWER,),
    )
    c.execute(
        "UPDATE attempts SET answers=NULL WHERE answers IS NOT NULL AND updated<?", (now() - SHARED_ANSWER,)
    )
    c.execute("DELETE FROM limits WHERE start<?", (now() - 86400,))


def rate(bucket, limit, window=60):
    with connection(True) as c:
        c.execute(
            "INSERT INTO limits VALUES(?,?,1) ON CONFLICT(bucket) DO UPDATE SET count=CASE WHEN start<=? THEN 1 ELSE count+1 END,start=CASE WHEN start<=? THEN ? ELSE start END",
            (bucket, now(), now() - window, now() - window, now()),
        )
        count, start = c.execute("SELECT count,start FROM limits WHERE bucket=?", (bucket,)).fetchone()
        if count > limit:
            raise Problem(429, "Too many requests. Please wait a minute.", max(1, start + window - now()))


def trusted(ip):
    try:
        address = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return any(address in net for net in TRUSTED)


def client_ip(peer, headers):
    """Use X-Forwarded-For only from a configured proxy, reading from the nearest hop outward."""
    if not trusted(peer):
        return peer
    for hop in reversed([x.strip() for x in headers.get("x-forwarded-for", "").split(",") if x.strip()]):
        try:
            hop = str(ipaddress.ip_address(hop))
        except ValueError:
            return peer
        if not trusted(hop):
            return hop
    return peer


def identity(headers):
    raw = headers.get("x-session-id", "")
    token = headers.get("authorization", "")
    require(
        re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", raw)
        and re.fullmatch(r"Bearer [0-9a-f]{64}", token),
        "Reopen your anonymous session.",
        401,
    )
    return digest(raw), digest(token[7:])


def authorize(c, sid, secret, create=False):
    if create:
        purge(c)
        c.execute(
            "INSERT OR IGNORE INTO students(sid,secret,participant,created,touched) VALUES(?,?,?,?,?)",
            (sid, secret, uid()[:16], now(), now()),
        )
    s = c.execute("SELECT * FROM students WHERE sid=?", (sid,)).fetchone()
    require(
        s and s["touched"] >= now() - RETENTION and hmac.compare_digest(s["secret"], secret),
        "Session unavailable. Open a new anonymous session.",
        401,
    )
    if create:
        c.execute("UPDATE students SET touched=? WHERE sid=?", (now(), sid))
    return s


def fingerprint(material):
    return digest(
        json.dumps(material, sort_keys=True, separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    )


def question(c, sid, qid):
    if qid in BANK:
        return BANK[qid]
    m = c.execute(
        "SELECT * FROM materials WHERE sid=? AND (created>? OR sid IN (SELECT sid FROM long_guides WHERE until_time>?))",
        (sid, now() - 86400, now()),
    ).fetchone()
    require(
        m and qid.startswith(m["code"] + "-"), "This chapter is no longer active. Import it again.", 404
    )
    try:
        r = json.loads(m["body"])["sections"][int(qid.split("-")[-1])]
    except (IndexError, ValueError):
        raise Problem(404, "Question unavailable.")
    return {
        **r,
        "topic": "pdf",
        "id": qid,
        "terms": [r["term"]],
        "lesson": [r["excerpt"], r["explanation"]],
        # One fixed question in two languages. The model never writes either.
        "focus": "Answer in two parts. What is the main idea? What is the reason for it?",
        "follow": "Do hisson mein likhiye. Main idea kya hai? Uska reason kya hai?",
    }


def public(q):
    return {k: q[k] for k in ("id", "topic", "question", "level", "page", "term", "plan") if k in q}


def source(q, i):
    if q["topic"] != "pdf":
        return evidence_source(q, i)
    return {"source_excerpt": q["excerpt"], "page": q["page"], "scan": q["scan"]}


def diagnose(q, english, hindi=None):
    """The label these readings support, and the source line behind each idea."""
    require(len(english) == len(q["ideas"]) and (hindi is None or len(hindi) == len(english)))
    require(all(v in STATUSES for v in english + (hindi or [])))
    found, reason = label(english, hindi or ["absent"] * len(english))
    cards = [
        {"idea": idea, "english_status": e, "hindi_status": h, **source(q, i)}
        for i, (idea, e, h) in enumerate(zip(q["ideas"], english, hindi or [None] * len(english)))
    ]
    return {"diagnosis": found, "reason": reason, "evidence": cards}


def stored_evidence(state):
    # Save only statuses and routing. A model may quote a student's text in feedback.
    keys = ("first", "english", "hindi", "rewrite", "why", "local", "reason", "skipped")
    return json.dumps({k: v for k, v in state.items() if k in keys})


AGAIN = {
    "conflict": "Aapke English aur Hindi jawab alag baat keh rahe hain. Jo sahi lagta hai, use phir se likhiye. ",
    "language": "Ab Hindi ya Hinglish mein likhiye. Technical words English mein rakh sakte hain. ",
}


def asks(q, stage, state):
    """The text shown at each step. It is always fixed text, never written by a model."""
    if stage == "focus":
        return q["focus"]
    if stage == "clarify":
        return AGAIN.get(state.get("reason"), "Ek baar aur, thoda detail mein samjhaiye. ") + q["follow"]
    return q["follow"]


def prompted(state):
    """Both ideas are there in English now, but not in the first answer."""
    return all(v == "present" for v in state.get("english", [None])) and any(
        v != "present" for v in state.get("first", [])
    )


def result(c, sid, a, q):
    state = json.loads(a["evidence"])
    stage = a["stage"]
    out = {
        "attempt_id": a["id"],
        "stage": stage,
        "version": a["version"],
        "question": public(q),
        "engine": a["engine"],
        "aided": bool(a["aided"]),
    }
    if a["scope"] == "control":
        return out
    if stage in ("focus", "hindi", "clarify", "why"):
        out["prompt"] = asks(q, stage, state)
        out["respond_in"] = "english" if stage == "focus" else "hindi"
    if a["diagnosis"]:
        out.update(coach.advice(q, state, a["corrected"] or a["diagnosis"]))
        cards = diagnose(q, state["english"], state.get("hindi"))["evidence"]
        shadow = state.get("local") or {}
        first = state.get("first") or state["english"]
        for i, card in enumerate(cards):
            card["prompted"] = card["english_status"] == "present" and first[i] != "present"
            if "rewrite" in state:
                card["rewrite_status"] = state["rewrite"][i]
            second = {k: v[i] for k, v in shadow.items() if k in ("english", "hindi", "rewrite") and i < len(v)}
            if second:
                card["second"] = second
        if q["topic"] != "pdf":
            out["glossary"] = {t: GLOSSARY[t] for t in q["terms"]}
        out.update(
            diagnosis=a["diagnosis"],
            evidence=cards,
            decision=a["decision"],
            corrected=a["corrected"],
            retry_result=a["retry_result"],
            terms=q["terms"],
            frame=q["frame"],
            hint=q["hint"],
            example=q["example"],
            why=state.get("why", False),
            clarified=bool(a["clarified"]),
            reason=state.get("reason") if a["diagnosis"] == "uncertain" else None,
            prompted=prompted(state),
            skipped=state.get("skipped", []),
            # How many independent checks read this answer. PDF answers and offline practice get one.
            checks=2 if shadow else 1,
        )
        if a["agreement"] is not None:
            out["assessors"] = {"agreement": a["agreement"], "independent": a["local_diagnosis"]}
    return out


def fetch_attempt(c, sid, aid):
    a = c.execute("SELECT * FROM attempts WHERE sid=? AND id=?", (sid, aid)).fetchone()
    require(a, "Attempt unavailable.", 404)
    return a


def new_attempt(c, sid, qid, scope, engine):
    require(
        engine in ("gemini", "local") and (engine != "gemini" or KEY),
        "Gemini is not configured. Choose local checks.",
        503,
    )
    q = question(c, sid, qid)
    require(
        q["topic"] != "pdf" or engine == "gemini",
        "PDF answer analysis requires Gemini. Use the self-check in your chapter.",
        400,
    )
    aid = uid()
    cloud = engine == "gemini"
    c.execute(
        "INSERT INTO attempts(id,sid,qid,scope,engine,started,updated,stage,version,model,prompt_hash,checker_hash,rubric) VALUES (?,?,?,?,?,?,?,?,0,?,?,?,?)",
        (
            aid,
            sid,
            qid,
            scope,
            engine,
            now(),
            now(),
            "english",
            MODEL if cloud else "local",
            PROMPT_HASH if cloud else None,
            CHECKER_HASH if q["topic"] != "pdf" else None,
            LESSONS[q["topic"]]["revision"] if q["topic"] != "pdf" else "pdf",
        ),
    )
    if q["topic"] == "pdf":
        qs = json.loads(c.execute("SELECT body FROM materials WHERE sid=?", (sid,)).fetchone()[0])[
            "sections"
        ]
        i = int(qid.split("-")[-1])
        past = coach.history(c, sid)
        path = coach.recommend(qs, past, now())
        if path["index"] != i:
            path = coach.recommend(qs, past, now(), i)
        c.execute(
            "INSERT INTO routes VALUES(?,?,?,?)", (aid, path["mode"], json.dumps(path), path["support"])
        )
        q = coach.adapt(c, sid, aid, q)
    return result(c, sid, fetch_attempt(c, sid, aid), q)


def enrich(c, sid, aid, q):
    a = fetch_attempt(c, sid, aid)
    out = result(c, sid, a, q)
    if q["topic"] == "pdf" and a["diagnosis"]:
        coach.observe(c, sid, a, q, now())
        material = c.execute("SELECT body FROM materials WHERE sid=?", (sid,)).fetchone()
        if material:
            qs = json.loads(material["body"])["sections"]
            plan = coach.recommend(qs, coach.history(c, sid), now())
            out["next"] = {**plan, "term": qs[plan["index"]]["term"]}
    return out


def still_open(c, sid, a, arm):
    """Pilot answers need an open study period. Practice waits until the pilot is over."""
    if a["scope"] in ("pilot", "control"):
        require(
            c.execute(
                "SELECT 1 FROM periods WHERE sid=? AND attempt=? AND finished IS NULL", (sid, a["id"])
            ).fetchone(),
            "That study period is closed.",
            409,
        )
    elif arm is not None:
        require(pilot_done(c, sid), "Finish the pilot before more practice.", 409)


def in_english(data, text):
    """The Hindi step was answered in English. Any Hindi word, or a model that sees Hindi, says otherwise."""
    return data.get("language_used") in ("English", "unclear") and language_of(text) not in ("Hindi", "Hinglish")


def probe_reason(a, q, step, past, coach_past):
    """Now and then a complete first answer earns one optional extra question."""
    if step != "english" or a["scope"] != "practice" or a["aided"]:
        return False
    if q["topic"] != "pdf":
        return past % 3 == 2
    return q.get("plan", {}).get("mode") == "transfer" or len(coach_past) % 4 == 2


def assess(sid, secret, b):
    aid = b.get("attempt_id")
    text = b.get("answer")
    skip = b.get("skip") is True
    require(
        isinstance(aid, str) and isinstance(text, str) and (skip or 1 <= len(text.strip()) <= 4000),
        "Write an answer of up to 4,000 characters.",
    )
    require(b.get("ai_acknowledged") is True, "Acknowledge the AI disclosure first.", 403)
    with connection() as c:
        student = authorize(c, sid, secret)
        require(student["ai_ok"], "Please read the AI disclosure.", 403)
        a = fetch_attempt(c, sid, aid)
        require(a["engine"] != "gemini" or student["adult"], ADULT, 403)
        q = coach.adapt(c, sid, aid, question(c, sid, a["qid"]))
        require(a["version"] == b.get("version"), "The answer has changed. Refresh to continue.", 409)
        stage = a["stage"]
        state = json.loads(a["evidence"])
        step = b.get("stage")
        require(
            (stage in STEPS and step == stage) or (stage in ("feedback", "lesson") and step == "rewrite"),
            "This step is already complete.",
            409,
        )
        still_open(c, sid, a, student["arm"])
        coach_past = coach.history(c, sid) if q["topic"] == "pdf" else []
        passes = c.execute(
            "SELECT count(*) FROM attempts WHERE sid=? AND diagnosis='complete' AND aided=0 AND coalesce(decision,'')!='correct' AND scope='practice'",
            (sid,),
        ).fetchone()[0]
    control = a["scope"] == "control"
    cloud = a["engine"] == "gemini"
    # The offline check independently reads every cloud-checked course answer.
    two = cloud and q["topic"] != "pdf"
    text = text.strip()
    asked = q["question"] if step in ("english", "rewrite") else q["focus"] if step == "focus" else q["follow"]
    values = shadow = ["absent"] * len(q["ideas"])
    data, usage, flagged = {}, {}, False
    if skip:
        require(step in STEPS[1:], "Write an answer first.", 409)
        state["skipped"] = [*state.get("skipped", []), step]
    else:
        if cloud:
            require(b.get("share") is True, "Consent is required to send text to Gemini.", 403)
            rate("ai" + sid, 12)
            rate("global-ai", 1000, 86400)
        speak = "Hindi or Hinglish" if step in ("hindi", "clarify", "why") else "English"
        data = evaluate(q, text, a["engine"], KEY, MODEL, speak, asked, usage)
        values = [i["status"] for i in data["items"]]
        flagged = suspicious(text)
        shadow = [i["status"] for i in local(q, text, asked != q["question"])["items"]] if two else None
    # The offline check drops instruction-shaped sentences, so only a model's credit is in doubt.
    distrust = cloud and (flagged or bool(a["flagged"]))
    readings = [(state, values)]
    if two:
        readings.append((state.setdefault("local", {}), shadow))
    verdict, retry, reason = a["diagnosis"], None, None
    heard = step  # the evidence this answer counts as: english, focus, hindi or rewrite
    if step == "rewrite":
        for store, got in readings:
            store["rewrite"] = got
        if not control:
            unclear = "ambiguous" in values or clash(values, shadow if two else None, distrust)
            shown = all(v == "present" for v in values)
            retry = "uncertain" if unclear else "complete" if shown else "needs_work"
        nxt = "done"
    elif control:
        # Same practice, no diagnosis: the lesson opens after the first answer.
        state["first"] = state["english"] = values
        nxt = "lesson"
    elif step == "why":
        for store, got in readings:
            store["hindi"] = got
        heard = "hindi"
        fine = skip or values[-1] == "present" and "contradicted" not in values
        nxt, verdict, reason = ("done", "complete", None) if fine else ("feedback", "uncertain", "why")
    else:
        spoken = step in ("hindi", "clarify") and not (data and in_english(data, text))
        slot = "hindi" if spoken else "english"
        heard = "hindi" if spoken else "english" if step == "english" else "focus"
        for store, got in readings:
            if step == "english":
                store["first"] = got
            store[slot] = merge(store[slot], got) if slot in store else got
        second = (state["local"]["english"], state["local"].get("hindi")) if two else None
        nxt, verdict, reason = decide(step, state["english"], state.get("hindi"), second, distrust)
        if verdict == "complete" and probe_reason(a, q, step, passes, coach_past):
            nxt, verdict, state["why"] = "why", None, True
    state.pop("reason", None)
    if reason:
        state["reason"] = reason
    # Compare-and-swap after model I/O. No global DB lock while waiting for Gemini.
    with connection(True) as c:
        latest = authorize(c, sid, secret)
        still_open(c, sid, a, latest["arm"])
        if q["topic"] == "pdf":
            question(c, sid, a["qid"])
        independent, agreement = second_opinion(state) if two else (None, None)
        kept = a["answers"]
        if a["scope"] == "pilot" and latest["share_study"] and text and step != "rewrite":
            kept = json.dumps({**json.loads(kept or "{}"), step: text}, ensure_ascii=False)
        updated = c.execute(
            "UPDATE attempts SET stage=?,version=version+1,evidence=?,diagnosis=?,updated=?,clarified=max(clarified,?),retried=?,retry_result=?,local_diagnosis=coalesce(?,local_diagnosis),agreement=coalesce(?,agreement),flagged=max(flagged,?),tokens_in=tokens_in+?,tokens_out=tokens_out+?,answers=? WHERE sid=? AND id=? AND version=?",
            (
                nxt,
                stored_evidence(state),
                verdict,
                now(),
                int(step == "clarify"),
                int(step == "rewrite"),
                retry,
                independent,
                agreement,
                int(flagged),
                usage.get("in", 0),
                usage.get("out", 0),
                kept,
                sid,
                aid,
                a["version"],
            ),
        )
        require(updated.rowcount, "A newer answer is already saved.", 409)
        out = enrich(c, sid, aid, q)
        if control:
            return out
        if data and out.get("diagnosis") and not retry:
            out.update(hint=data["hint"], example=data["example"])
            if "___" in data.get("frame", ""):
                out["frame"] = data["frame"]
            if data.get("clarity") and step in ("english", "focus"):
                out["explanation_cue"] = data["clarity"]
        out["quotes"] = [x["quote"] for x in data.get("items", [])]
        out["answered"] = heard
        return out


def second_opinion(state):
    """The label the offline check alone would give, and how often both checks read an idea alike."""
    shadow = state["local"]
    if all(v == "present" for v in shadow["english"]):
        alone = "complete"
    elif state.get("why") or "hindi" not in shadow:
        alone = "incomplete"
    else:
        alone = label(shadow["english"], shadow["hindi"])[0]
    pairs = [
        (g, o)
        for k in ("english", "hindi", "rewrite")
        if k in shadow and k in state
        for g, o in zip(state[k], shadow[k])
    ]
    return alone, round(sum(g == o for g, o in pairs) / len(pairs), 3)


def pilot_engine():
    if PILOT_ENGINE == "auto":
        return "gemini" if KEY else "local"
    return PILOT_ENGINE


def pilot_done(c, sid):
    return (
        c.execute(
            "SELECT count(*) FROM periods WHERE sid=? AND recalled IS NOT NULL", (sid,)
        ).fetchone()[0]
        == 2
    )


def pilot_status(c, sid):
    rows = c.execute("SELECT * FROM periods WHERE sid=? ORDER BY period", (sid,)).fetchall()
    out = []
    for r in rows:
        info = {k: r[k] for k in ("period", "topic", "method", "started", "finished", "recalled")}
        if r["finished"]:
            info["due"] = r["finished"] + WINDOW
            if all(other["finished"] for other in rows) and not r["recalled"] and now() >= info["due"]:
                info["recall_question"] = RECALL[r["topic"]]
        if r["started"] and not r["finished"]:
            a = fetch_attempt(c, sid, r["attempt"]) if r["attempt"] else None
            if a:
                info["active"] = result(c, sid, a, BANK[a["qid"]])
            # Without Seedhi, the lesson opens after the first answer. Both groups write before they get help.
            if r["method"] == "usual" and (not a or a["stage"] != "english"):
                info["lesson"] = LESSONS[r["topic"]]
        out.append(info)
    return out


def pilot(c, sid, s, action, b):
    if action == "enroll":
        require(
            s["arm"] is None and b.get("consent") is True and s["ai_ok"],
            "Read and accept the pilot information.",
            409,
        )
        require(
            pilot_engine() != "gemini" or s["adult"],
            "The pilot uses Google Gemini, which is only for people aged 18 or over.",
            403,
        )
        require(
            not c.execute(
                "SELECT 1 FROM attempts WHERE sid=? AND (qid LIKE 'series-%' OR qid LIKE 'parallel-%') AND (stage!='english' OR aided=1)",
                (sid,),
            ).fetchone(),
            "You have already practised these topics here, so your study results would not be fair. Thank you for offering.",
            409,
        )
        counts = [
            c.execute("SELECT count(*) FROM students WHERE arm=?", (i,)).fetchone()[0] for i in range(4)
        ]
        arm = secrets.choice([i for i, x in enumerate(counts) if x == min(counts)])
        c.execute(
            "UPDATE students SET arm=?,share_study=? WHERE sid=?", (arm, int(b.get("share_study") is True), sid)
        )
        for i, (topic, method) in enumerate(SEQUENCES[arm], 1):
            c.execute(
                "INSERT INTO periods(sid,period,topic,method) VALUES(?,?,?,?)", (sid, i, topic, method)
            )
        return {"enrolled": True}
    rows = c.execute("SELECT * FROM periods WHERE sid=? ORDER BY period", (sid,)).fetchall()
    p = b.get("period")
    require(len(rows) == 2 and type(p) == int and p in (1, 2), "Select an assigned period.")
    r = rows[p - 1]
    if action == "begin":
        require(
            not r["started"] and (p == 1 or rows[0]["finished"]),
            "Complete the earlier period first.",
            409,
        )
        scope, engine = ("pilot", pilot_engine()) if r["method"] == "seedhi" else ("control", "local")
        aid = new_attempt(c, sid, r["topic"] + "-1", scope, engine)["attempt_id"]
        c.execute(
            "UPDATE periods SET started=?,attempt=? WHERE sid=? AND period=?", (now(), aid, sid, p)
        )
    elif action == "finish":
        require(r["started"] and not r["finished"], "Study period unavailable.", 409)
        if r["attempt"]:
            a = fetch_attempt(c, sid, r["attempt"])
            require(
                a["diagnosis"] or a["scope"] == "control" and a["stage"] != "english",
                "Answer the question first.",
                409,
            )
        c.execute("UPDATE periods SET finished=? WHERE sid=? AND period=?", (now(), sid, p))
    elif action == "recall":
        require(
            all(x["finished"] for x in rows) and r["finished"] + WINDOW <= now() and not r["recalled"],
            "The closed-book check is locked.",
            409,
        )
        answer = b.get("answer")
        require(isinstance(answer, str) and 1 <= len(answer.strip()) <= 4000)
        require(b.get("closed_book") is True, "Confirm that the answer was written unaided.", 403)
        score = sum(x["status"] == "present" for x in evaluate(BANK[r["topic"] + "-1"], answer)["items"])
        shared = answer.strip() if b.get("share_answer") is True else None
        c.execute(
            "UPDATE periods SET recalled=?,recall_score=?,recall_text=? WHERE sid=? AND period=?",
            (now(), score, shared, sid, p),
        )
    else:
        raise Problem(404, "Unknown pilot action.")
    return {"ok": True}


COLUMNS = [
    "participant_code",
    "sequence",
    "period",
    "topic",
    "method",
    "elapsed_seconds",
    "engine",
    "diagnosis",
    "student_action",
    "student_correction",
    "reviewer_diagnosis",
    "false_language_gap",
    "false_concept_gap",
    "clarification_used",
    "second_attempt_offered",
    "second_attempt_completed",
    "rewrite_result",
    "recall_due_utc",
    "recall_completed",
    "hours_to_recall",
    "local_recall_ideas_of_two",
    "reviewer_score_of_two",
    "rubric_version",
    "assessment_id",
    "independent_diagnosis",
    "assessor_agreement",
    "model",
    "prompt_hash",
    "checker_hash",
    "instruction_flag",
    "review_revisions",
    "recall_answer_shared",
    "first_answer_ideas_of_two",
    "rewrite_ideas_of_two",
    "reason_came_when_asked",
    "withheld_because",
    "study_answers_shared",
    "gemini_tokens_in",
    "gemini_tokens_out",
]


def offline_ideas(state, slot):
    """Ideas the offline check found in one answer. It reads both study methods the same way."""
    seen = (state.get("local") or state).get(slot)
    return "" if seen is None else sum(v == "present" for v in seen)


def export_csv(c, sid=None):
    buffer = io.StringIO(newline="")
    w = csv.writer(buffer)
    w.writerow(COLUMNS)
    sql = """SELECT p.*,s.participant,s.arm,a.id AS aid,a.diagnosis,a.engine,a.decision,a.corrected,
        a.reviewer,a.clarified,a.retried,a.retry_result,a.local_diagnosis,a.agreement,a.model,a.prompt_hash,
        a.checker_hash,a.flagged,a.rubric,a.evidence,a.scope,a.tokens_in,a.tokens_out,s.share_study,
        (SELECT count(*) FROM reviews v WHERE v.sid=p.sid AND v.period=p.period) AS revisions
        FROM periods p JOIN students s ON s.sid=p.sid
        LEFT JOIN attempts a ON a.sid=p.sid AND a.id=p.attempt"""
    rows = c.execute(
        sql + (" WHERE p.sid=?" if sid else "") + " ORDER BY s.participant,p.period",
        (sid,) if sid else (),
    )
    for r in rows:

        def false_gap(label):
            if r["diagnosis"] != label or r["reviewer"] in (None, "uncertain"):
                return ""
            return int(r["reviewer"] != label)

        t = r["finished"]
        rec = r["recalled"]
        offer = r["diagnosis"] and r["diagnosis"] != "complete"
        state = json.loads(r["evidence"] or "{}")
        seedhi = r["scope"] == "pilot"
        w.writerow(
            [
                r["participant"],
                r["arm"] + 1,
                r["period"],
                r["topic"],
                r["method"],
                (t or now()) - r["started"] if r["started"] else "",
                r["engine"] if seedhi else "",
                r["diagnosis"],
                r["decision"],
                r["corrected"],
                r["reviewer"] if not sid else "",
                false_gap("language_gap") if not sid else "",
                false_gap("concept_gap") if not sid else "",
                r["clarified"] if seedhi else "",
                int(offer) if r["diagnosis"] else "",
                r["retried"] if offer or r["scope"] == "control" else "",
                r["retry_result"],
                time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(t + WINDOW)) if t else "",
                int(bool(rec)),
                round((rec - t) / 3600, 2) if rec else "",
                r["recall_score"] if not sid else "",
                r["reviewed_score"] if not sid else "",
                r["rubric"] or REVISION,
                r["aid"],
                r["local_diagnosis"] if not sid else "",
                r["agreement"] if r["agreement"] is not None and not sid else "",
                r["model"] if seedhi else "",
                r["prompt_hash"],
                r["checker_hash"],
                r["flagged"] if r["aid"] else "",
                r["revisions"] if not sid else "",
                int(r["recall_text"] is not None) if r["recalled"] else "",
                offline_ideas(state, "first") if not sid else "",
                offline_ideas(state, "rewrite") if not sid else "",
                int(prompted(state)) if r["diagnosis"] else "",
                state.get("reason", "") if r["diagnosis"] == "uncertain" else "",
                r["share_study"] if seedhi else "",
                r["tokens_in"] if seedhi else "",
                r["tokens_out"] if seedhi else "",
            ]
        )
    return buffer.getvalue()


def cell(text):
    """Student text that a spreadsheet would run as a formula is kept as plain text."""
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


def grading_id(c, sid, period, kind):
    """A random label that links a grading row to its record only inside this database."""
    c.execute(
        "INSERT OR IGNORE INTO grading VALUES(?,?,?,?)", (f"{kind[0]}-{secrets.token_hex(4)}", sid, period, kind)
    )
    return c.execute("SELECT id FROM grading WHERE sid=? AND period=? AND kind=?", (sid, period, kind)).fetchone()[0]


def sheet(columns, rows):
    """A grading file in random order, with empty columns for the reviewer."""
    buffer = io.StringIO(newline="")
    w = csv.writer(buffer)
    w.writerow(columns)
    secrets.SystemRandom().shuffle(rows)
    w.writerows(rows)
    return buffer.getvalue()


def answers_csv(c):
    """Shared closed-book answers for blind scoring: no participant code, period, time or study method."""
    rows = c.execute("SELECT * FROM periods WHERE recall_text IS NOT NULL").fetchall()
    return sheet(
        ["grading_id", "question", "idea_1", "idea_2", "answer", "score_0_to_2", "reason"],
        [
            [
                grading_id(c, r["sid"], r["period"], "recall"),
                RECALL[r["topic"]],
                *BANK[r["topic"] + "-1"]["ideas"],
                cell(r["recall_text"]),
                "",
                "",
            ]
            for r in rows
        ],
    )


def diagnoses_csv(c):
    """Shared study answers for a blind second diagnosis. Seedhi's own label is left out."""
    rows = c.execute(
        "SELECT p.sid,p.period,a.qid,a.answers FROM periods p JOIN attempts a ON a.id=p.attempt WHERE a.answers IS NOT NULL AND a.diagnosis IS NOT NULL"
    ).fetchall()
    out = []
    for r in rows:
        q, said = BANK[r["qid"]], json.loads(r["answers"])
        words = [cell(said.get(k, "")) for k in ("english", "focus", "hindi", "clarify")]
        out.append(
            [grading_id(c, r["sid"], r["period"], "diagnosis"), q["question"], *q["ideas"], q["focus"], q["follow"], *words, "", ""]
        )
    return sheet(
        [
            "grading_id",
            "question",
            "idea_1",
            "idea_2",
            "focused_question_english",
            "focused_question_hinglish",
            "english_answer",
            "focused_english_answer",
            "hindi_answer",
            "extra_answer",
            "reviewer_diagnosis",
            "reason",
        ],
        out,
    )


def import_grades(c, rows):
    """Save a filled grading file. Returns how many rows were saved, and what was wrong with the others."""
    saved, problems = 0, []
    for n, r in enumerate(rows, 2):
        body = {"grading_id": (r.get("grading_id") or "").strip(), "reason": (r.get("reason") or "").strip() or None}
        score = (r.get("score_0_to_2") or "").strip()
        found = (r.get("reviewer_diagnosis") or "").strip().lower().replace(" ", "_")
        if not score and not found:
            continue
        if score:
            body["reviewer_score"] = int(score) if score in ("0", "1", "2") else -1
        if found:
            body["reviewer_diagnosis"] = found
        try:
            review(c, body)
            saved += 1
        except Problem as e:
            problems.append(f"Row {n}: {e.msg}")
    return saved, problems


def chance(diffs):
    """Exact two-sided sign-flip test: how often chance alone gives a mean difference at least this large."""
    if not 1 <= len(diffs) <= 16:
        return None
    seen = abs(sum(diffs))
    totals = [0]
    for d in diffs:
        totals = [t + s for t in totals for s in (d, -d)]
    return sum(abs(t) >= seen for t in totals) / len(totals)


def summary(rows):
    """The numbers to report, in plain lines. Works on the rows of the pilot export."""
    out = []
    people = {}
    for r in rows:
        people.setdefault(r["participant_code"], {})[r["method"]] = r
    done = sum(all(r["recall_completed"] == "1" for r in p.values()) for p in people.values())
    out.append(f"Participants {len(people)}, both closed-book checks finished {done}")
    for field, name in (("reviewer_score_of_two", "Reviewer score"), ("local_recall_ideas_of_two", "Offline score")):
        pairs = [
            (int(p["seedhi"][field]), int(p["usual"][field]))
            for p in people.values()
            if len(p) == 2 and p["seedhi"][field] != "" and p["usual"][field] != ""
        ]
        if not pairs:
            out.append(f"{name} (0 to 2): no complete pairs yet")
            continue
        diffs = [a - b for a, b in pairs]
        n = len(pairs)
        line = (
            f"{name} (0 to 2), {n} pairs: Seedhi {sum(a for a, _ in pairs) / n:.2f}, comparison "
            f"{sum(b for _, b in pairs) / n:.2f}, difference {sum(diffs) / n:+.2f}. Seedhi higher for "
            f"{sum(d > 0 for d in diffs)}, equal {sum(d == 0 for d in diffs)}, lower {sum(d < 0 for d in diffs)}"
        )
        p = chance(diffs)
        out.append(line + (f". Chance alone gives this or more {p:.0%} of the time" if p is not None else ""))
    first = {m: [int(p[m]["first_answer_ideas_of_two"]) for p in people.values() if m in p and p[m]["first_answer_ideas_of_two"] != ""] for m in ("seedhi", "usual")}
    if all(first.values()):
        out.append(
            "Starting point, ideas in the first answer: "
            f"Seedhi {sum(first['seedhi']) / len(first['seedhi']):.2f}, comparison {sum(first['usual']) / len(first['usual']):.2f}"
        )
    for field in ("false_language_gap", "false_concept_gap"):
        flags = [int(r[field]) for r in rows if r[field] in ("0", "1")]
        value = f"{sum(flags)}/{len(flags)} ({sum(flags) / len(flags):.1%})" if flags else "no eligible reviewer labels yet"
        out.append(f"{field.replace('_', ' ').capitalize()} {value}")
    labels = [r["diagnosis"] for r in rows if r["diagnosis"]]
    if labels:
        out.append(f"No label given {labels.count('uncertain')}/{len(labels)}")
    paired = [r for r in rows if r["independent_diagnosis"] and r["diagnosis"]]
    if paired:
        same = sum(r["independent_diagnosis"] == r["diagnosis"] for r in paired)
        ideas = [float(r["assessor_agreement"]) for r in paired if r["assessor_agreement"]]
        out.append(f"Offline check alone reaches the same label {same}/{len(paired)} ({same / len(paired):.1%})")
        if ideas:
            out.append(f"Mean idea-level agreement {sum(ideas) / len(ideas):.1%}")
    out.append(f"Instruction-shaped answers {sum(r['instruction_flag'] == '1' for r in rows)}")
    spent = [(int(r["gemini_tokens_in"]), int(r["gemini_tokens_out"])) for r in rows if r["gemini_tokens_in"] not in ("", "0")]
    if spent:
        out.append(
            f"Gemini tokens for one diagnosed question: {sum(a for a, _ in spent) / len(spent):.0f} in, "
            f"{sum(b for _, b in spent) / len(spent):.0f} out"
        )
    return out


REPORT = [
    "question_id",
    "question",
    "answered",
    *(x for x in LABELS if x != "uncertain"),
    "reason_came_when_asked",
    "no_label_checks_disagreed",
    "no_label_unclear_wording",
    "no_label_languages_conflict",
    "no_label_other",
    "student_said_right",
    "student_said_wrong",
    "most_common_correction",
    "gemini_tokens_in",
    "gemini_tokens_out",
]


def report_csv(c):
    """Per-question totals for a teacher: which questions confuse students, and which ones confuse Seedhi."""
    groups = {}
    for r in c.execute("SELECT * FROM attempts WHERE diagnosis IS NOT NULL AND scope!='control'"):
        groups.setdefault(r["qid"] if r["qid"] in BANK else "pdf", []).append(r)
    buffer = io.StringIO(newline="")
    w = csv.writer(buffer)
    w.writerow(REPORT)
    for qid, rows in sorted(groups.items()):
        states = [json.loads(r["evidence"]) for r in rows]
        why = [s.get("reason") for r, s in zip(rows, states) if r["diagnosis"] == "uncertain"]
        fixes = [f"{r['diagnosis']} to {r['corrected']}" for r in rows if r["corrected"]]
        named = {"checks": "checks", "unclear": "unclear", "conflict": "conflict"}
        w.writerow(
            [
                qid,
                BANK[qid]["question"] if qid in BANK else "Questions from students’ own PDFs",
                len(rows),
                *(sum(r["diagnosis"] == x for r in rows) for x in LABELS if x != "uncertain"),
                sum(prompted(s) for s in states),
                *(why.count(x) for x in named),
                sum(x not in named for x in why),
                sum(r["decision"] == "confirm" for r in rows),
                len(fixes),
                max(set(fixes), key=fixes.count) if fixes else "",
                sum(r["tokens_in"] for r in rows),
                sum(r["tokens_out"] for r in rows),
            ]
        )
    return buffer.getvalue()


def signature(body):
    """Tamper-evident exports: HMAC-SHA256 over the exact bytes, keyed from the admin token."""
    if len(ADMIN) < 32:
        return None
    key = hmac.new(ADMIN.encode(), b"seedhi-export-v1", hashlib.sha256).digest()
    return "sha256=" + hmac.new(key, body, hashlib.sha256).hexdigest()


def verify(body, claimed):
    expected = signature(body)
    return bool(expected and isinstance(claimed, str) and hmac.compare_digest(expected, claimed.strip()))


def admin(headers):
    require(
        len(ADMIN) >= 32
        and hmac.compare_digest(headers.get("authorization", "").encode(), ("Bearer " + ADMIN).encode()),
        "Administrator access required.",
        403,
    )


def review(c, b):
    if b.get("grading_id") is not None:
        g = c.execute("SELECT * FROM grading WHERE id=?", (b["grading_id"],)).fetchone()
        require(g, "This grading ID is unknown.", 404)
        other = "reviewer_diagnosis" if g["kind"] == "recall" else "reviewer_score"
        require(b.get(other) is None, "This grading ID belongs to the other grading file.")
        row = c.execute("SELECT * FROM periods WHERE sid=? AND period=?", (g["sid"], g["period"])).fetchone()
    else:
        row = c.execute(
            "SELECT p.* FROM periods p JOIN students s ON s.sid=p.sid WHERE s.participant=? AND p.period=?",
            (b.get("participant_code"), b.get("period")),
        ).fetchone()
    require(row, "Pilot record unavailable.", 404)
    reason = b.get("reason")
    require(reason is None or isinstance(reason, str) and 3 <= len(reason.strip()) <= 300, "Give a short reason.")
    changes = []
    if b.get("reviewer_diagnosis") is not None:
        require(
            row["attempt"] and b["reviewer_diagnosis"] in LABELS,
            "Select a valid diagnosis for a Seedhi period.",
        )
        a = fetch_attempt(c, row["sid"], row["attempt"])
        require(a["diagnosis"], "This assessment is incomplete.")
        changes.append(("diagnosis", b["reviewer_diagnosis"], a["reviewer"]))
    if b.get("reviewer_score") is not None:
        require(
            row["recalled"] and type(b["reviewer_score"]) == int and 0 <= b["reviewer_score"] <= 2,
            "Score a completed recall from zero to two.",
        )
        changes.append(("score", b["reviewer_score"], row["reviewed_score"]))
    for field, value, previous in changes:
        # First label stands. A change needs a stated reason and is logged beside the original.
        require(
            previous is None or str(previous) == str(value) or reason,
            "A reviewer label is already recorded. Give a reason to supersede it.",
            409,
        )
    for field, value, previous in changes:
        if previous is not None and str(previous) == str(value):
            continue
        c.execute(
            "INSERT INTO reviews(sid,period,field,value,previous,reason,stamp) VALUES(?,?,?,?,?,?,?)",
            (
                row["sid"],
                row["period"],
                field,
                str(value),
                None if previous is None else str(previous),
                reason.strip() if previous is not None and reason else None,
                now(),
            ),
        )
        if field == "diagnosis":
            c.execute("UPDATE attempts SET reviewer=? WHERE id=?", (value, row["attempt"]))
        else:
            c.execute(
                "UPDATE periods SET reviewed_score=? WHERE sid=? AND period=?",
                (value, row["sid"], row["period"]),
            )
    return {"ok": True}


def check_api(method, path, h, b, client):
    if path == "/health" and method == "GET":
        return {"ok": True}
    require(isinstance(b, dict), "JSON object required.")
    exports = {
        "/api/pilot/export.csv": export_csv,
        "/api/pilot/answers.csv": answers_csv,
        "/api/pilot/diagnoses.csv": diagnoses_csv,
        "/api/report.csv": report_csv,
    }
    if path in exports or path == "/api/pilot/review":
        rate("admin" + digest(client), 60)
    if path in exports and method == "GET":
        admin(h)
        with connection(True) as c:
            purge(c)
            return exports[path](c)
    if path == "/api/pilot/review" and method == "POST":
        admin(h)
        with connection(True) as c:
            return review(c, b)
    sid, secret = identity(h)
    rate("ip" + digest(client), 600)
    if path == "/api/session" and method == "POST":
        rate("new" + digest(client), 150)
    if path == "/api/attempt" and method == "POST":
        return assess(sid, secret, b)
    if path == "/api/coach" and method == "POST":
        require(
            isinstance(b.get("attempt_id"), str)
            and isinstance(b.get("doubt"), str)
            and 1 <= len(b["doubt"].strip()) <= 700
            and b.get("language") in ("English", "Hindi", "Hinglish")
        )
        with connection() as c:
            s = authorize(c, sid, secret)
            require(s["ai_ok"] and b.get("share") is True, "Check your sharing preference first.", 403)
            require(s["adult"], ADULT, 403)
            require(
                s["arm"] is None or pilot_done(c, sid),
                "Independent study is paused during the pilot.",
                409,
            )
            a = fetch_attempt(c, sid, b["attempt_id"])
            require(
                a["scope"] == "practice" and a["qid"].startswith("pdf") and a["diagnosis"],
                "Complete your own explanation first.",
                409,
            )
            q = coach.adapt(c, sid, a["id"], question(c, sid, a["qid"]))
        rate("ai" + sid, 12)
        rate("global-ai", 1000, 86400)
        return coach.teach(q, json.loads(a["evidence"]), a["corrected"] or a["diagnosis"], b, KEY, MODEL)
    if path == "/api/study" and method == "POST":
        with connection() as c:
            s = authorize(c, sid, secret)
            require(
                s["arm"] is None or pilot_done(c, sid), "Study tools are paused during the pilot.", 409
            )
            require(
                s["ai_ok"] and b.get("share") is True, "Confirm sharing this selection with Gemini.", 403
            )
            require(s["adult"], ADULT, 403)
        require(KEY, "Gemini is not configured. Use local extraction.", 503)
        try:
            pages = pages_input(b.get("pages"))
        except (TypeError, ValueError):
            raise Problem(422, "Choose up to 12 pages, 5 scans or 50,000 characters.")
        rate("pdf" + sid, 5)
        rate("global-pdf", 100, 86400)
        payload = generate(pages, KEY, MODEL)
        # Only the current learner can approve this exact, source-validated draft.
        # Store a fingerprint, never the original pages or the unapproved draft.
        with connection(True) as c:
            s = authorize(c, sid, secret)
            require(
                s["arm"] is None or pilot_done(c, sid), "Study tools are paused during the pilot.", 409
            )
            c.execute("INSERT OR REPLACE INTO drafts VALUES(?,?,?)", (sid, fingerprint(payload), now()))
        return payload
    with connection(True) as c:
        s = authorize(c, sid, secret, method == "POST" and path == "/api/session")
        if path == "/api/session" and method == "POST":
            if b.get("ai_acknowledged") is True:
                c.execute("UPDATE students SET ai_ok=1 WHERE sid=?", (sid,))
            if b.get("adult") is True:
                c.execute("UPDATE students SET adult=1 WHERE sid=?", (sid,))
            return {"ok": True}
        if path == "/api/state" and method == "GET":
            locked = s["arm"] is not None and not pilot_done(c, sid)
            state = {
                "ai_enabled": bool(KEY),
                "acknowledged": bool(s["ai_ok"]),
                "pilot": pilot_status(c, sid),
                "locked": locked,
                "participant": s["participant"] if s["arm"] is not None else None,
                "now": now(),
                "revision": REVISION,
                "adult": bool(s["adult"]),
                "pilot_ai": pilot_engine() == "gemini",
                "ai_paid": BILLING == "paid",
                "accuracy": ACCURACY,
            }
            if not locked:
                hist = c.execute(
                    "SELECT id,qid,diagnosis,decision,corrected,retried,retry_result,updated,aided,engine FROM attempts WHERE sid=? AND scope='practice' AND diagnosis IS NOT NULL ORDER BY updated DESC,rowid DESC LIMIT 100",
                    (sid,),
                ).fetchall()
                m = c.execute(
                    "SELECT code,body FROM materials WHERE sid=? AND (created>? OR sid IN (SELECT sid FROM long_guides WHERE until_time>?))",
                    (sid, now() - 86400, now()),
                ).fetchone()
                state.update(
                    questions=[public(q) for q in BANK.values()],
                    glossary=GLOSSARY,
                    lessons=LESSONS,
                    history=[dict(r) for r in hist],
                    material={**json.loads(m["body"]), "code": m["code"]} if m else None,
                )
                latest = c.execute(
                    "SELECT id,qid,stage FROM attempts WHERE sid=? AND qid LIKE 'pdf%' ORDER BY rowid DESC LIMIT 1",
                    (sid,),
                ).fetchone()
                if (
                    latest
                    and latest["stage"] != "done"
                    and m
                    and latest["qid"].startswith(m["code"] + "-")
                ):
                    state["resume"] = dict(latest)
                state["learner"] = coach.profile(c, sid, state["material"], now())
                state["extended"] = bool(
                    c.execute(
                        "SELECT 1 FROM long_guides WHERE sid=? AND until_time>?", (sid, now())
                    ).fetchone()
                )
            return state
        if path == "/api/session" and method == "DELETE":
            c.execute("DELETE FROM students WHERE sid=?", (sid,))
            return {"ok": True}
        if path == "/api/me/export.csv" and method == "GET":
            return export_csv(c, sid)
        require(method == "POST", "Endpoint unavailable.", 404)
        if path.startswith("/api/pilot/"):
            return pilot(c, sid, s, path.split("/")[-1], b)
        if path == "/api/override":
            aid = b.get("attempt_id")
            require(isinstance(aid, str))
            a = fetch_attempt(c, sid, aid)
            require(
                a["diagnosis"] and not a["decision"],
                "This interpretation is unavailable or already reviewed.",
                409,
            )
            if a["scope"] == "pilot":
                require(
                    c.execute(
                        "SELECT 1 FROM periods WHERE sid=? AND attempt=? AND finished IS NULL",
                        (sid, aid),
                    ).fetchone(),
                    "Study period finished.",
                    409,
                )
            action = b.get("action")
            label = b.get("correction")
            require(
                (action == "confirm" and label is None)
                or (action == "correct" and label in LABELS and label != a["diagnosis"]),
                "Choose a different interpretation.",
            )
            c.execute(
                "UPDATE attempts SET decision=?,corrected=? WHERE id=? AND sid=?",
                (action, label, aid, sid),
            )
            extra = {}
            if a["qid"].startswith("pdf"):
                q = coach.adapt(c, sid, aid, question(c, sid, a["qid"]))
                extra = enrich(c, sid, aid, q)
            return {
                **extra,
                "ok": True,
                "decision": action,
                "corrected": label,
                "original": a["diagnosis"],
            }
        require(
            s["arm"] is None or pilot_done(c, sid),
            "Finish both pilot periods before independent practice.",
            409,
        )
        if path == "/api/study/approve":
            require(
                b.get("reviewed") is True and s["ai_ok"],
                "Review the questions and source passages first.",
                403,
            )
            payload = b.get("material")
            require(isinstance(payload, dict))
            ready = c.execute(
                "DELETE FROM drafts WHERE sid=? AND created>? AND fingerprint=?",
                (sid, now() - 3600, fingerprint(payload)),
            )
            require(
                ready.rowcount == 1,
                "This draft changed or expired. Generate a fresh guide and review it again.",
                409,
            )
            c.execute("DELETE FROM long_guides WHERE sid=?", (sid,))
            if b.get("remember") is True:
                c.execute("INSERT INTO long_guides VALUES(?,?)", (sid, now() + 7 * 86400))
            code = "pdf" + uid()[:12]
            c.execute("DELETE FROM attempts WHERE sid=? AND qid LIKE 'pdf%'", (sid,))
            c.execute(
                "INSERT OR REPLACE INTO materials VALUES(?,?,?,?)",
                (sid, code, json.dumps(payload), now()),
            )
            return {"code": code}
        if path == "/api/learner/clear":
            c.execute("DELETE FROM observations WHERE sid=?", (sid,))
            c.execute("DELETE FROM attempts WHERE sid=? AND qid LIKE 'pdf%'", (sid,))
            return {"ok": True}
        if path == "/api/study/remove":
            c.execute("DELETE FROM long_guides WHERE sid=?", (sid,))
            c.execute("DELETE FROM drafts WHERE sid=?", (sid,))
            c.execute("DELETE FROM materials WHERE sid=?", (sid,))
            c.execute("DELETE FROM attempts WHERE sid=? AND qid LIKE 'pdf%'", (sid,))
            return {"ok": True}
        if path == "/api/resume":
            require(isinstance(b.get("attempt_id"), str))
            a = fetch_attempt(c, sid, b["attempt_id"])
            require(a["scope"] == "practice" and a["qid"].startswith("pdf"), "Choose a PDF check.")
            q = coach.adapt(c, sid, a["id"], question(c, sid, a["qid"]))
            return result(c, sid, a, q)
        if path == "/api/start":
            qid = b.get("question_id")
            require(isinstance(qid, str) and re.fullmatch(r"[a-z0-9]+-[0-9]", qid))
            rate_count = c.execute(
                "SELECT count(*) FROM attempts WHERE sid=? AND started>?", (sid, now() - 60)
            ).fetchone()[0]
            if rate_count >= 25:
                raise Problem(429, "Please wait before opening more questions.", 60)
            require(b.get("engine") != "gemini" or s["adult"], ADULT, 403)
            return new_attempt(c, sid, qid, "practice", b.get("engine", "local"))
        if path == "/api/hint":
            a = fetch_attempt(c, sid, b.get("attempt_id"))
            require(a["scope"] == "practice" and a["stage"] == "english")
            c.execute("UPDATE attempts SET aided=1 WHERE id=?", (a["id"],))
            return {"hint": question(c, sid, a["qid"])["hint"]}
    raise Problem(404, "Unknown endpoint.")


ASSETS = {
    ("/" + str(p.relative_to(ROOT / "public")).replace(os.sep, "/")): p
    for p in (ROOT / "public").rglob("*")
    if p.is_file() and p.suffix in {".css", ".js", ".mjs", ".svg", ".png", ".ttf", ".html"}
}
ASSETS["/"] = ASSETS["/index.html"]
# The web app manifest is the only JSON file served.
ASSETS["/manifest.json"] = ROOT / "public" / "manifest.json"
TYPE = {
    ".html": "text/html; charset=utf-8",
    ".css": "text/css",
    ".js": "text/javascript",
    ".mjs": "text/javascript",
    ".svg": "image/svg+xml",
    ".png": "image/png",
    ".ttf": "font/ttf",
    ".json": "application/manifest+json",
}
SECURITY = {
    "Content-Security-Policy": "default-src 'none'; script-src 'self'; connect-src 'self'; style-src 'self'; font-src 'self'; img-src 'self' blob: data:; worker-src 'self'; manifest-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
    "Cache-Control": "no-store",
}


def dispatch(method, path, h, raw, client):
    mime = "application/json; charset=utf-8"
    status = 200
    client = client_ip(client, h)
    try:
        require(h.get("origin") in (None, *ORIGINS), "Origin not allowed.", 403)
        if method == "GET" and path in ASSETS:
            f = ASSETS[path]
            return 200, TYPE[f.suffix], f.read_bytes()
        require(len(raw) <= (LIMIT if path == "/api/study" else 90000), "Payload too large.", 413)
        if method == "POST":
            require(
                h.get("content-type", "").split(";")[0].strip() == "application/json", "Use JSON.", 415
            )
        b = json.loads(raw or b"{}")
        data = check_api(method, path, h, b, client)
        if isinstance(data, str):
            return 200, "text/csv; charset=utf-8", data.encode("utf-8-sig")
    except Problem as e:
        status = e.status
        data = {"error": e.msg}
        if e.retry:
            data["retry_after"] = e.retry
    except ModelError:
        status = 502
        data = {
            "error": "Gemini could not return verified content. Check your key, model or quota, then retry with a shorter passage."
            if path == "/api/study"
            else "Gemini could not return a verified check. Nothing was saved. Submit the same answer again. If this keeps happening, turn off AI checks in Settings and start the question again."
        }
    except (
        ValueError,
        TypeError,
        KeyError,
        RecursionError,
        OverflowError,
        AttributeError,
        sqlite3.ProgrammingError,
    ):
        status = 422
        data = {"error": "Invalid input. Check the requested fields."}
    except Exception:
        status = 500
        data = {"error": "The request could not be completed. Please retry."}
    return status, mime, json.dumps(data, ensure_ascii=True).encode()


def response_headers(mime, status=200, body=b""):
    extra = {}
    if mime.startswith("text/csv"):
        extra["Content-Disposition"] = 'attachment; filename="seedhi-pilot.csv"'
        sig = signature(body)
        if sig:
            extra["X-Seedhi-Signature"] = sig
    elif status == 429:
        try:
            extra["Retry-After"] = str(int(json.loads(body)["retry_after"]))
        except (ValueError, KeyError, TypeError):
            extra["Retry-After"] = "60"
    return {**SECURITY, "Content-Type": mime, **extra}


def serve_local():
    import webbrowser
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def handle_one_request(self):
            self.connection.settimeout(75)
            super().handle_one_request()

        def handle_verb(self):
            headers = {k.lower(): v for k, v in self.headers.items()}
            if headers.get("host") not in (f"127.0.0.1:{PORT}", f"localhost:{PORT}"):
                return self.send_error(403)
            if "transfer-encoding" in headers:
                return self.send_error(400)
            size = headers.get("content-length", "0")
            if not re.fullmatch("[0-9]{1,8}", size) or int(size) > LIMIT:
                return self.send_error(413)
            code, mime, body = dispatch(
                self.command,
                self.path.split("?")[0],
                headers,
                self.rfile.read(int(size)),
                self.client_address[0],
            )
            self.send_response(code)
            for name, value in response_headers(mime, code, body).items():
                self.send_header(name, value)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        do_GET = do_DELETE = do_POST = handle_verb

    class Server(ThreadingHTTPServer):
        def handle_error(self, request, client_address):
            # A page that reloads mid-request closes its connection. That is normal, so print nothing.
            if not isinstance(sys.exc_info()[1], (ConnectionError, TimeoutError)):
                super().handle_error(request, client_address)

    init()
    url = f"http://127.0.0.1:{PORT}/"
    try:
        server = Server(("127.0.0.1", PORT), Handler)
    except OSError:
        sys.exit(
            "Seedhi cannot start on the selected port. Close the previous launcher or set SEEDHI_PORT."
        )
    print("Open " + url + "   Keep this window open. Press Ctrl+C to stop.", flush=True)
    if "--open" in sys.argv:
        threading.Timer(0.35, webbrowser.open, args=(url,)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


def save(name, body):
    """Write one export next to the database, with a signature when an administrator token is set."""
    folder = DB.parent / "exports"
    folder.mkdir(mode=0o700, exist_ok=True)
    path = folder / (f"seedhi-{name}" + time.strftime("%Y%m%d-%H%M%S") + "-" + uid()[:4] + ".csv")
    with path.open("x", encoding="utf-8-sig", newline="") as f:
        f.write(body)
    sig = signature(path.read_bytes())
    if sig:
        path.with_name(path.name + ".sig").write_text(sig + "\n", encoding="ascii")
    print("Saved", path, "(signed)" if sig else "")
    return path


def tool_export():
    """Pilot table and results"""
    with connection(True) as c:
        purge(c)
        path = save("", export_csv(c))
    if not signature(b""):
        print("Unsigned. Set SEEDHI_ADMIN_TOKEN (32+ characters) to sign exports.")
    with path.open(encoding="utf-8-sig", newline="") as file:
        print("\n".join(summary(list(csv.DictReader(file)))))


def tool_answers():
    """Files for the blind reviewer"""
    with connection(True) as c:
        purge(c)
        save("score-", answers_csv(c))
        save("diagnose-", diagnoses_csv(c))
    print("Have the score file filled in first, or give the two files to two people.")


def tool_grades(path=None):
    """Read a filled reviewer file"""
    path = (path or input("Drag the filled CSV file here and press Enter: ")).strip().strip("\"'")
    try:
        raw = Path(path).read_bytes()
    except OSError:
        print("Cannot read that file. Check the path.")
        return 1
    # Excel may save another encoding or use semicolons. The IDs and grades survive both.
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    head = text.split("\n", 1)[0]
    if "grading_id" not in head:
        print("This is not a grading file. Export one with choice 2 and save it as CSV.")
        return 1
    graded = list(csv.DictReader(io.StringIO(text), delimiter=";" if head.count(";") > head.count(",") else ","))
    with connection(True) as c:
        saved, problems = import_grades(c, graded)
    print(f"Saved {saved} grades.", *problems, sep="\n")
    return bool(problems)


def tool_report():
    """Totals for each question, for a teacher"""
    with connection(True) as c:
        purge(c)
        save("questions-", report_csv(c))


TOOLS = {"--export": tool_export, "--answers": tool_answers, "--grades": tool_grades, "--report": tool_report}


def menu():
    choices = list(TOOLS.values())
    for n, tool in enumerate(choices, 1):
        print(f"  {n}  {tool.__doc__}")
    picked = input("Type a number and press Enter: ").strip()
    if picked in [str(n) for n in range(1, len(choices) + 1)]:
        choices[int(picked) - 1]()
    else:
        print("Nothing done.")


if __name__ == "__main__":
    command = next((a for a in sys.argv[1:] if a in TOOLS or a == "--tools"), None)
    if command:
        init()
        rest = sys.argv[sys.argv.index(command) + 1 :]
        if command == "--tools":
            menu()
        elif command == "--grades":
            sys.exit(tool_grades(rest[0] if rest else None))
        else:
            TOOLS[command]()
    elif "--verify" in sys.argv:
        target = Path(sys.argv[sys.argv.index("--verify") + 1])
        sig_file = target.with_name(target.name + ".sig")
        ok = sig_file.is_file() and verify(target.read_bytes(), sig_file.read_text(encoding="ascii"))
        print("Signature valid." if ok else "Signature INVALID or missing.")
        sys.exit(0 if ok else 1)
    else:
        if "--ask-key" in sys.argv and not KEY:
            import getpass

            if not sys.stdin.isatty():
                sys.exit("Open this launcher from a terminal to enter a key privately.")
            import inspect

            print("Paste your Gemini key here, then press Enter. Leave it blank for local mode.")
            if "echo_char" in inspect.signature(getpass.getpass).parameters:
                KEY = getpass.getpass("Key (masked): ", echo_char="*").strip()
            else:
                KEY = getpass.getpass("Key (typing is invisible): ").strip()
            print("Key received." if KEY else "No key entered.")
        print(
            "Gemini configured. Sharing is opt-in."
            if KEY
            else "Local mode. No Gemini API key configured."
        )
        serve_local()
else:
    try:
        from fastapi import FastAPI, Request, Response
        from fastapi.middleware.cors import CORSMiddleware
        from starlette.concurrency import run_in_threadpool
        from starlette.middleware.trustedhost import TrustedHostMiddleware
    except ImportError:
        app = None
    else:
        from contextlib import asynccontextmanager

        @asynccontextmanager
        async def lifespan(app):
            init()
            yield

        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
        app.add_middleware(
            CORSMiddleware,
            allow_origins=sorted(ORIGINS),
            allow_methods=["GET", "POST", "DELETE"],
            allow_headers=["Authorization", "X-Session-ID", "Content-Type"],
            allow_credentials=False,
        )
        app.add_middleware(TrustedHostMiddleware, allowed_hosts=sorted(HOSTS))

        @app.api_route("/{path:path}", methods=["GET", "POST", "DELETE"])
        async def api(path: str, request: Request):
            raw = bytearray()
            async for chunk in request.stream():
                raw.extend(chunk)
                if len(raw) > (LIMIT if path == "api/study" else 90000):
                    return Response(status_code=413, headers=SECURITY)
            status, mime, data = await run_in_threadpool(
                dispatch,
                request.method,
                "/" + path,
                dict(request.headers),
                bytes(raw),
                request.client.host if request.client else "unknown",
            )
            return Response(data, status_code=status, headers=response_headers(mime, status, data))
