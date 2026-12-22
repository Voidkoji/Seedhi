"""From two languages and two checks to one label, or to no label at all.

A gap label is shown only when every check that ran leads to it. Otherwise Seedhi asks once more, then says
that it cannot tell and gives the reason.
"""

LABELS = ("language_gap", "concept_gap", "uncertain", "misconception", "complete", "mixed")
STATUSES = ("present", "absent", "contradicted", "ambiguous")
CLEAR = ("present", "contradicted")


def merge(old, new):
    """A later clear statement replaces an earlier one. Silence or vagueness never erases it."""
    return [n if n in CLEAR or o == "absent" else o for o, n in zip(old, new)]


def idea(english, hindi):
    """Where one idea was shown."""
    if {english, hindi} == {"present", "contradicted"}:
        return "conflict"
    if "contradicted" in (english, hindi):
        return "wrong"
    if english == "present":
        return "english"
    if hindi == "present":
        return "hindi"
    return "unclear" if "ambiguous" in (english, hindi) else "missing"


def label(english, hindi):
    """(label, reason). A reason is given only when the evidence does not support a label."""
    got = [idea(e, h) for e, h in zip(english, hindi)]
    if "conflict" in got:
        return "uncertain", "conflict"
    if "wrong" in got:
        return "misconception", None
    if "unclear" in got:
        return "uncertain", "unclear"
    if "missing" in got:
        return ("mixed" if "hindi" in got else "concept_gap"), None
    return ("language_gap" if "hindi" in got else "complete"), None


def clash(first, second, flagged):
    """Checks that say opposite things, or an answer that gives the checker orders and earns credit
    the offline check cannot see."""
    if second is None:
        return flagged and "present" in first
    return any({a, b} == {"present", "contradicted"} for a, b in zip(first, second)) or (
        flagged and any(a == "present" and b != "present" for a, b in zip(first, second))
    )


def decide(step, english, hindi=None, second=None, flagged=False):
    """Next stage, label and reason after one answer.

    second: (english, hindi) from the independent offline check, or None when only one check ran.
    hindi stays None when the Hindi step was answered in English, because that is still English evidence.
    """
    other_en, other_hi = second or (None, None)
    done = all(s == "present" for s in english)
    unsafe = clash(english, other_en, flagged)
    if done and not unsafe:
        return "done", "complete", None
    if step == "english":
        return "focus", None, None
    if done:
        return "feedback", "uncertain", "instruction" if flagged else "checks"
    if step == "focus":
        return "hindi", None, None
    if hindi is None:
        return ("clarify", None, "language") if step == "hindi" else ("feedback", "uncertain", "language")
    found, reason = label(english, hindi)
    if not reason and flagged and (unsafe or clash(hindi, other_hi, flagged)):
        reason = "instruction"
    if not reason and second and label(other_en, other_hi or ["absent"] * len(hindi))[0] != found:
        reason = "checks"
        # Another Hindi answer cannot settle a disagreement that is only about the English answer.
        if other_hi == hindi:
            return "feedback", "uncertain", reason
    if reason:
        return ("clarify", None, reason) if step == "hindi" else ("feedback", "uncertain", reason)
    return "feedback", found, None
