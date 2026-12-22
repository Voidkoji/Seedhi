"""Fixed, paired DC Circuits lessons. No model-generated glossary or rubrics."""

from urllib.parse import quote

REVISION = "dc-2"
# Fill both in only after a teacher has checked every question, idea and focused question below.
REVIEWED_BY = ""
REVIEWED_ON = ""
LINK = "https://openstax.org/books/college-physics-2e/pages/21-1-resistors-in-series-and-parallel"
CREDIT = "OpenStax, College Physics 2e, §21.1, Resistors in Series and Parallel"
GLOSSARY = {
    "current": ["Charge flowing per unit time, measured in amperes (A).", "एक सेकंड में बहने वाला आवेश"],
    "voltage": [
        "Potential difference between two points, measured in volts (V).",
        "दो बिंदुओं के बीच विभवांतर",
    ],
    "resistance": [
        "The ratio of voltage to current for an ohmic resistor, measured in ohms (Ω).",
        "धारा के प्रवाह का विरोध",
    ],
    "series circuit": ["Components connected end to end in a single path.", "धारा के लिए एक ही रास्ता"],
    "parallel circuit": [
        "Branches connected across the same two nodes.",
        "सभी शाखाएँ उन्हीं दो बिंदुओं से जुड़ी हैं",
    ],
    "node": [
        "A set of directly connected points at the same potential in an ideal circuit.",
        "समान विभव वाले जुड़े हुए बिंदु",
    ],
    "branch": ["A path between circuit nodes.", "सर्किट में धारा का एक रास्ता"],
    "voltage drop": [
        "The decrease in potential along the direction of current in a resistor.",
        "प्रतिरोधक के सिरों के बीच विभव की कमी",
    ],
    "equivalent resistance": [
        "The single resistance that draws the same total current at the same voltage.",
        "पूरे संयोजन के बराबर एक प्रतिरोध",
    ],
    "charge conservation": ["Charge cannot disappear inside a resistor.", "कुल आवेश संरक्षित रहता है"],
    "Ohm’s law": ["For a fixed ohmic resistance, V = IR.", "नियत प्रतिरोध के लिए V = IR"],
}
LESSONS = {
    "series": {
        "title": "Series circuits",
        "textbook": "all of the current must pass through each resistor",
        "section": "Resistors in Series, after Eq. 21.5",
        "lines": [
            "In a steady series circuit, the same current flows through each resistor.",
            "There is a single path for charge. Charge cannot build up at any point in steady state.",
            "Each voltage drop equals the common current times that resistance, so the larger resistance has the larger voltage drop.",
            "Series resistances add. Two identical resistors of resistance R have equivalent resistance 2R.",
            "At fixed supply voltage, doubling equivalent resistance halves the total current.",
        ],
    },
    "parallel": {
        "title": "Parallel circuits",
        "textbook": "Each resistor in parallel has the same full voltage",
        "section": "Resistors in Parallel, summary after Example 21.2",
        "lines": [
            "In a parallel circuit, each branch has the same voltage across it.",
            "Each branch connects to the same two nodes. Both ends therefore have the same pair of potentials.",
            "Each branch current equals the common voltage divided by its resistance, so the smaller resistance carries the larger current.",
            "Parallel conductances add. Two identical resistors of resistance R have equivalent resistance R/2.",
            "At fixed supply voltage, halving equivalent resistance doubles the total current.",
        ],
    },
}
for k, v in LESSONS.items():
    v.update(
        url=LINK + "#:~:text=" + quote(v["textbook"]),
        credit=CREDIT,
        reviewed_by=REVIEWED_BY,
        reviewed_on=REVIEWED_ON,
        revision=REVISION,
    )
BANK = {}


def add(topic, number, prompt, ideas, lines, keys, terms, focus, follow, hint, worked, frame):
    """focus and follow are one question in English and in Hinglish. They must ask for the same two things and give
    the same help, because the only planned difference between the two steps is the language."""
    key = f"{topic}-{number}"
    assert all(t in GLOSSARY for t in terms)
    BANK[key] = dict(
        id=key,
        topic=topic,
        level=number,
        question=prompt,
        ideas=ideas,
        lines=lines,
        keys=keys,
        terms=terms,
        focus=focus,
        follow=follow,
        hint=hint,
        example=worked,
        frame=frame,
    )


add(
    "series",
    1,
    "Two unequal resistors are in series. How do their currents compare, and why?",
    ["Both resistors carry the same current.", "There is only one path for charge, with no buildup."],
    [1, 2],
    ["same_i", "path"],
    ["series circuit", "current", "charge conservation"],
    "What is the current like in both resistors? Which path does the charge take?",
    "Dono resistors mein current kaisa hai? Charge kis raaste se jaata hai?",
    "Trace a charge through the circuit. Can it take a different route around either resistor?",
    "A 12 V source drives 2 Ω and 4 Ω in series. The total is 6 Ω, so 2 A passes through both. The voltage drops are 4 V and 8 V.",
    "The current through both resistors is ___ because charge has ___.",
)
add(
    "parallel",
    1,
    "Two unequal resistors are in parallel. How do their voltages compare, and why?",
    [
        "Both resistors have the same voltage across them.",
        "Both branches connect across the same pair of nodes.",
    ],
    [1, 2],
    ["same_v", "nodes"],
    ["parallel circuit", "voltage", "node", "branch"],
    "What is the voltage like across both branches? Where are their two ends connected?",
    "Dono branches ka voltage kaisa hai? Unke dono ends kahan connected hain?",
    "Mark the two terminals of the battery. Which terminals does each branch connect to?",
    "Connect 3 Ω and 6 Ω across a 12 V battery. Both see the same two terminals and therefore 12 V. Their currents are 4 A and 2 A.",
    "The voltage across each branch is ___ because both branches connect to ___.",
)
add(
    "series",
    2,
    "A 2 Ω and a 4 Ω resistor are in series. Which has the larger voltage drop, and why?",
    [
        "The 4 Ω resistor has the larger voltage drop.",
        "The same current flows through both, so V = IR gives a larger drop for larger R.",
    ],
    [3, 1],
    ["large", "series_law"],
    ["voltage drop", "current", "Ohm’s law"],
    "Which resistor has the larger voltage drop? Which quantity is the same in both?",
    "Kis resistor par zyada voltage drop hoga? Kaunsi quantity dono mein same hai?",
    "Write V = IR for each resistor. Which factor is shared?",
    "At 3 A, a 1 Ω resistor drops 3 V and a 3 Ω resistor drops 9 V.",
    "The ___ Ω resistor has a larger voltage drop because ___ is constant and ___.",
)
add(
    "parallel",
    2,
    "A 2 Ω and a 4 Ω resistor are in parallel. Which carries more current, and why?",
    [
        "The 2 Ω branch carries more current.",
        "Both branches share the same voltage, so I = V/R gives more current for smaller R.",
    ],
    [3, 1],
    ["small", "parallel_law"],
    ["branch", "voltage", "Ohm’s law"],
    "Which branch has more current? Which quantity is the same in both branches?",
    "Kis branch mein zyada current hai? Kaunsi quantity dono branches mein same hai?",
    "Write I = V/R for each branch. What happens when the denominator gets smaller?",
    "At 9 V, a 3 Ω branch carries 3 A and a 9 Ω branch carries 1 A.",
    "The ___ Ω branch carries more current because ___ is constant and ___.",
)
add(
    "series",
    3,
    "An identical resistor joins a single resistor in series. At fixed voltage, what happens to total resistance and supply current?",
    ["Equivalent resistance doubles.", "Supply current halves."],
    [4, 5],
    ["double_r", "half_i"],
    ["equivalent resistance", "current", "Ohm’s law"],
    "Compare the total resistance before and after. Compare the supply current before and after.",
    "Pehle aur baad ka total resistance compare kijiye. Pehle aur baad ka supply current compare kijiye.",
    "Add the two resistances, then use I = V/R.",
    "At 12 V, one 6 Ω resistor draws 2 A. Two in series give 12 Ω and draw 1 A.",
    "The equivalent resistance becomes ___, so the supply current becomes ___.",
)
add(
    "parallel",
    3,
    "An identical resistor joins a single resistor in parallel. At fixed voltage, what happens to total resistance and supply current?",
    ["Equivalent resistance halves.", "Supply current doubles."],
    [4, 5],
    ["half_r", "double_i"],
    ["equivalent resistance", "current", "Ohm’s law"],
    "Compare the total resistance before and after. Compare the supply current before and after.",
    "Pehle aur baad ka total resistance compare kijiye. Pehle aur baad ka supply current compare kijiye.",
    "Try adding the branch currents first. What resistance would give this total current?",
    "At 12 V, one 6 Ω resistor draws 2 A. Two in parallel give 3 Ω and draw 4 A in total.",
    "The equivalent resistance becomes ___, so the supply current becomes ___.",
)
RECALL = {
    "series": "A 3 Ω lamp and a 9 Ω lamp form a single loop with a battery. Explain how their currents compare.",
    "parallel": "A 3 Ω lamp and a 9 Ω lamp each connect directly across a battery. Explain how their voltages compare.",
}


def evidence_source(q, i):
    l = LESSONS[q["topic"]]
    line = q["lines"][i]
    return {
        "source_excerpt": l["lines"][line - 1],
        "source_line": line,
        "source_url": l["url"],
        "textbook_excerpt": l["textbook"],
        "section": l["section"],
    }
