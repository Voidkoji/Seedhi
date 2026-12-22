"""Units written by teachers as plain JSON, with no code.

    python backend/units.py                                  check every unit
    python backend/units.py approve units/ohm.json --by "Name"   sign one off

A unit is shown to students only when it passes every check and a teacher has signed this exact version.
Editing the file afterwards lapses the signature.
"""

import hashlib
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import quote, urlsplit

if not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    __package__ = "backend"
from . import checker
from .course import BANK, GLOSSARY, LESSONS

FOLDER = Path(__file__).resolve().parents[1] / "units"
WORDS = {"found": "present", "missing": "absent", "wrong": "contradicted", "unclear": "ambiguous"}
SIGNATURE = ("approved_by", "approved_on", "approved_version")


def version(unit):
    """Fingerprint of everything except the signature."""
    body = {k: v for k, v in unit.items() if k not in SIGNATURE}
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:12]


def signed(unit):
    return bool(str(unit.get("approved_by", "")).strip()) and unit.get("approved_version") == version(unit)


def check(unit):
    """Everything that is wrong with a unit, in words a teacher can act on."""
    bad = []

    def text(owner, key, where, low=3, high=600):
        v = owner.get(key) if isinstance(owner, dict) else None
        if not isinstance(v, str) or not low <= len(v.strip()) <= high or "<" in v:
            bad.append(f'{where}: "{key}" needs {low} to {high} characters of plain text.')
            return ""
        return v

    if not isinstance(unit, dict):
        return ["The file must hold one JSON object."]
    name = unit.get("id")
    if not isinstance(name, str) or not re.fullmatch(r"[a-z]{2,16}", name) or name.startswith("pdf"):
        bad.append('"id" must be 2 to 16 small letters and must not start with "pdf".')
        name = "unit"
    elif name in ("series", "parallel"):
        bad.append(f'"id": {name} is already used.')
    text(unit, "title", "Unit", 3, 60)
    source = unit.get("source") or {}
    for k in ("name", "excerpt", "section"):
        text(source, k, "Source", 3, 300)
    link = urlsplit(text(source, "url", "Source", 12, 400))
    if link.scheme != "https" or not link.hostname:
        bad.append('Source: "url" must start with https://.')
    lines = unit.get("lines")
    if not isinstance(lines, list) or not 2 <= len(lines) <= 12 or not all(isinstance(x, str) and x.strip() for x in lines):
        bad.append('"lines" needs 2 to 12 short lesson sentences.')
        lines = []
    glossary = unit.get("glossary") or {}
    for term, pair in glossary.items():
        if term in GLOSSARY:
            bad.append(f'Glossary: "{term}" already exists. Remove it here and keep using the term.')
        if not (isinstance(pair, list) and len(pair) == 2 and all(isinstance(x, str) and x.strip() for x in pair)):
            bad.append(f'Glossary: "{term}" needs an English and a Hindi meaning.')
    questions = unit.get("questions")
    if not isinstance(questions, list) or not 1 <= len(questions) <= 9:
        return bad + ['"questions" needs 1 to 9 questions.']
    for n, q in enumerate(questions, 1):
        where = f"Question {n}"
        for k in ("question", "focus", "follow", "hint", "example", "frame"):
            text(q, k, where)
        if "___" not in str(q.get("frame")):
            bad.append(f'{where}: "frame" needs at least one ___ blank.')
        for term in q.get("terms") or [""]:
            if term not in GLOSSARY and term not in glossary:
                bad.append(f'{where}: term "{term}" is not in the glossary.')
        ideas = q.get("ideas")
        if not isinstance(ideas, list) or len(ideas) != 2:
            bad.append(f'{where}: "ideas" needs exactly two: what happens, then why.')
            continue
        ready = True
        for i, idea in enumerate(ideas, 1):
            text(idea, "text", f"{where}, idea {i}", 8, 200)
            if not isinstance(idea.get("line"), int) or not 1 <= idea["line"] <= len(lines):
                bad.append(f'{where}, idea {i}: "line" must point to a lesson line.')
            for field in ("find", "wrong"):
                rows = idea.get(field, [])
                fine = isinstance(rows, list) and all(
                    isinstance(r, list) and r and all(isinstance(g, str) and g.strip() for g in r) for r in rows
                )
                if not fine or field == "find" and not rows:
                    bad.append(f'{where}, idea {i}: "{field}" needs lists of words, such as [["current", "half|aadha"]].')
                    ready = False
        samples = q.get("samples")
        if not isinstance(samples, list) or len(samples) < 6:
            bad.append(f'{where}: "samples" needs at least 6 answers with the readings you expect.')
            continue
        seen, spoken = set(), set()
        for s in samples:
            want = s.get("expect") if isinstance(s, dict) else None
            if not isinstance(want, list) or len(want) != 2 or not set(want) <= set(WORDS) or not str(s.get("answer", "")).strip():
                bad.append(f'{where}: each sample needs "answer" and "expect", such as ["found", "missing"].')
                continue
            seen |= set(want)
            spoken.add(checker.language_of(s["answer"]) == "English")
            if ready:
                got = [x["status"] for x in checker.local(question(unit, n, q), s["answer"])["items"]]
                if got != [WORDS[w] for w in want]:
                    names = {v: k for k, v in WORDS.items()}
                    bad.append(f'{where}: "{s["answer"]}" reads as {[names[g] for g in got]}, but you expect {want}.')
        if not {"found", "missing", "wrong"} <= seen:
            bad.append(f"{where}: the samples must include found, missing and wrong ideas.")
        if len(spoken) < 2:
            bad.append(f"{where}: the samples must include English answers and Hindi or Hinglish answers.")
    return bad


def question(unit, level, q):
    return {
        "id": f'{unit.get("id")}-{level}',
        "topic": unit.get("id"),
        "level": level,
        "question": q.get("question"),
        "ideas": [i.get("text") for i in q["ideas"]],
        "lines": [i.get("line") for i in q["ideas"]],
        "rules": [{f: checker.compile_phrases(i.get(f) or []) for f in ("find", "wrong")} for i in q["ideas"]],
        "terms": q.get("terms"),
        **{k: q.get(k) for k in ("focus", "follow", "hint", "example", "frame")},
    }


def read(folder=FOLDER):
    """[(path, unit or None, problems)] for every unit file. Names starting with _ are templates."""
    out = []
    for path in sorted(folder.glob("*.json")):
        if path.name.startswith("_"):
            continue
        try:
            unit = json.loads(path.read_text(encoding="utf-8-sig"))
            out.append((path, unit, check(unit)))
        except (ValueError, AttributeError, TypeError, KeyError) as exc:
            out.append((path, None, [f"Cannot read this file: {exc}"]))
    return out


def load(preview=False, folder=FOLDER):
    """Add every signed unit to the course. preview also adds units that pass but wait for a signature."""
    added = []
    for _, unit, problems in read(folder):
        if problems or not (signed(unit) or preview):
            continue
        name, source = unit["id"], unit["source"]
        GLOSSARY.update(unit.get("glossary") or {})
        LESSONS[name] = {
            "title": unit["title"],
            "textbook": source["excerpt"],
            "section": source["section"],
            "lines": unit["lines"],
            "url": source["url"] + "#:~:text=" + quote(source["excerpt"]),
            "credit": source["name"],
            "reviewed_by": unit["approved_by"].strip() if signed(unit) else "",
            "reviewed_on": unit.get("approved_on", "") if signed(unit) else "",
            "revision": version(unit),
        }
        for n, q in enumerate(unit["questions"], 1):
            BANK[f"{name}-{n}"] = question(unit, n, q)
        added.append(name)
    return added


def approve(path, by):
    unit = json.loads(path.read_text(encoding="utf-8-sig"))
    problems = check(unit)
    if problems:
        return problems
    unit.update(approved_by=by.strip(), approved_on=time.strftime("%Y-%m-%d"), approved_version=version(unit))
    path.write_text(json.dumps(unit, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return []


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="replace")  # old Windows consoles may not have every Hindi letter
    args = sys.argv[1:]
    if args[:1] == ["approve"] and len(args) == 4 and args[2] == "--by" and args[3].strip():
        problems = approve(Path(args[1]), args[3])
        print("\n".join(problems) if problems else f"Signed by {args[3].strip()}. Restart Seedhi to show it.")
        sys.exit(bool(problems))
    failed = False
    for path, unit, problems in read():
        failed |= bool(problems)
        state = "NOT READY" if problems else "live" if signed(unit) else "passes every check, waiting for a teacher to sign"
        print(f"{path.name}: {state}")
        for line in problems:
            print("  -", line)
    sys.exit(failed)
