"""Offline checker. Reads English, Hindi and Hinglish by rule, with no network and no learning.

1. Words in all three forms are mapped to one small shared vocabulary ("dhara", "धारा" -> current).
2. The answer is split into clauses, so "current is same but voltage is different" is read correctly.
3. Rules read which quantity each clause describes and what it says about that quantity.

It can miss a good answer in unusual words. benchmark/ measures how often.
"""

import hashlib
import re
import unicodedata
from difflib import get_close_matches
from pathlib import Path

STATUSES = ("present", "absent", "contradicted", "ambiguous")

# Shared vocabulary -----------------------------------------------------------------------------
WORDS = {
    "current": "current currents curent currant karant karent dhara dhaara amp amps ampere amperes i धारा करंट करेंट विद्युतधारा",
    "voltage": "voltage voltages drop drops ड्रॉप ड्राप volt volts voltej voltge v vibhavantar वोल्टेज वोल्टता विभवांतर विभवान्तर विभव",
    "resistance": "resistance resistances resistence r pratirodh प्रतिरोध रेजिस्टेंस",
    "resistor": "resistor resistors resister resisters registor pratirodhak lamp lamps bulb bulbs प्रतिरोधक प्रतिरोधकों रेसिस्टर बल्ब लैंप",
    "charge": "charge charges electron electrons aavesh avesh आवेश चार्ज इलेक्ट्रॉन",
    "battery": "battery batteries cell source supply mains बैटरी सेल स्रोत",
    "path": "path paths route routes way ways option options choice loop loops raasta rasta rastaa raaste raste raasto marg रास्ता रास्ते रास्तों मार्ग पथ लूप",
    "branch": "branch branches branching branched shakha shakhaen शाखा शाखाएं शाखाओं ब्रांच",
    "junction": "junction junctions",
    "point": "point points node nodes terminal terminals bindu jagah place places बिंदु बिंदुओं नोड टर्मिनल जगह",
    "end": "end ends sira sire siron सिरा सिरे सिरों छोर",
    "same": "same equal equally identical constant unchanged uniform common barabar samaan saman sameness fixed समान सामान बराबर अपरिवर्तित सेम",
    "different": "different differ differs difference unequal vary varies alag farak fark antar change changes changed changing badalta badalti badlega अलग असमान फर्क अंतर बदलता बदलती बदलेगी",
    "more": "more larger large bigger big higher high greater maximum max most zyada jyada jaada zyaada jada adhik bada bade badi baḍa ज्यादा अधिक बड़ा बड़े बड़ी बडा बडे बडी",
    "less": "less lesser smaller small lower low fewer minimum min least kam chhota chota chhote chote chhoti choti कम छोटा छोटे छोटी",
    "split": "split splits splitting divide divides divided dividing distribute distributes distributed bat bant batta bat'ta bantta batega bantega बंट बट बंटता बंटती बंटेगी बटता",
    "decrease": "decrease decreases decreased decreasing reduce reduces reduced reducing falls lessens ghat ghatta ghatega ghatti ghategi घट घटता घटती घटेगा घटेगी",
    "increase": "increase increases increased increasing rises badh badhta badhega badhti badhegi बढ़ बढ़ता बढ़ती बढ़ेगा बढ़ेगी",
    "usedup": "consumed consume consumes kharch khatam khatm खर्च खत्म",
    "lost": "lost lose loses disappear disappears vanish vanishes leak leaks leaked gum gayab गायब",
    "store": "store stored stores accumulate accumulates accumulated accumulation collect collects collected buildup jama जमा इकट्ठा",
    "stop": "stop stops stopped stuck ruk rukta rukti रुक रुकता",
    "double": "double doubles doubled doubling twice dugna dugni dugne duguna doguna दोगुना दोगुनी दुगना दुगुना दुगनी डबल",
    "half": "half halve halves halved halving aadha adha aadhi adhi aadhe आधा आधी आधे हाफ",
    "factor": "triple tripled thrice quarter quadruple quadruples tiguna chauthai चौथाई तिगुना",
    "one": "one single sole ek sirf only एक सिर्फ केवल",
    "two": "two several many multiple दो कई",
    "other": "other another alternate alternative alternatively extra दूसरा दूसरी दूसरे",
    "second": "second next last doosra dusra dusre doosre dusri baad बाद",
    "first": "first pehla pehle pahla pahle pehli पहला पहले पहली",
    "both": "both each every dono donon do'no all sab sabhi दोनों दोनो सभी सब हर",
    "any": "any koi कोई",
    "connect": "connect connected connects connecting joined join joins attached attach wired jude juda judi judte judta jode joda connection जुड़े जुड़ा जुड़ी जुडे जुडा जुडी जोड़े",
    "across": "across",
    "direct": "direct directly straight seedha seedhe sidha sidhe सीधे सीधा",
    "go": "go goes going flow flows flowing pass passes passing travel travels move moves carry carries enter enters leave leaves reach reaches jaane jane bahta behta behti bahti bahegi guzarta guzarti guzarna guzarne nikalta nikalti बहती बहता बहेगी गुजरता गुजरती गुजरना जाने",
    "must": "must has-to have-to needs padta padega padti पड़ता पड़ेगा पडता",
    "whatever": "whatever jo jitna jitni jitne जो जितना जितनी",
    "share": "share shares shared sharing",
    "conserve": "conserved conservation conserve sanrakshan sanrakshit संरक्षण संरक्षित",
    "not": "not no never without cannot nothing none nahi nhi nahin nai na bina नहीं नही ना बिना",
    "is": "is are was were be been being become becomes became becoming remain remains remained stay stays will would get gets got getting has have had does did hai hain h hoga hogi honge hota hoti hote ho rahega rahegi rehta rehti rahta rahti rahe rehte jata jaata jaati jati jate jaate jayega jaega jayegi jaegi jayenge gaya gayi lagega milta milti milega milegi है हैं हो होगा होगी होंगे होता होती होते रहता रहती रहेगा रहेगी रहते जाता जाती जाते जाएगा जाएगी जायेगा जायेगी गया गई मिलता मिलेगा",
    "in": "in through inside on at mein me m se par pe into में से पर",
    "than": "than compared",
}
# Words that carry no meaning for these rules.
DROP = set(
    "the a an this that these those of its it their them they he she we you your our total net overall "
    "value amount quantity wala wale wali vala vale vali hue hua hui to for with by can could should may also bhi "
    "very much too quite so then there here just really actually simply always even still again ka ki ke ko ne "
    "वाला वाले वाली हुए हुआ हुई का की के को ने भी तो ही यह ये वह वे इस उस".split()
)
VARIANT = {}
CORE = (
    "current voltage resistance resistor battery parallel series terminal conservation different double "
    "connected charge path"
).split()
CONTRACTION = re.compile(r"\b(is|are|was|were|do|does|did|ca|wo|would|could|should|has|have)n['’]?t\b", re.I)


def tidy(s):
    """Lower case, one spelling for Hindi marks that people type in different ways."""
    s = unicodedata.normalize("NFKC", s).lower()
    return s.replace("़", "").replace("ँ", "ं").replace("\u200d", "").replace("\u200c", "").replace("’", "'")


for _name, _forms in WORDS.items():
    for _form in _forms.split():
        VARIANT.setdefault(tidy(_form), _name)
DROP = {tidy(w) for w in DROP}

# Phrases are rewritten first. Order matters.
PHRASES = [
    (r"\b(i|v)_?1\s*=\s*\1_?2\b", r" \1 same "),
    (r"\b(i|v)_?1\s*(?:≠|!=|<|>)\s*\1_?2\b", r" \1 different "),
    (r"\b(?:i\s*=\s*)?v\s*/\s*\(?\s*2\s*r\b\)?", " current half "),
    (r"\b(?:i\s*=\s*)?2\s*v\s*/\s*r\b|\bv\s*/\s*\(\s*r\s*/\s*2\s*\)", " current double "),
    (r"\b(\d+(?:\.\d+)?)\s*a(?:mps?|mperes?)?\b(?!\s*(?:ω|ohm))", r" \1 current "),
    (r"\b(?:directly |inversely )?proportional(?:ity)?\b|समानुपाती", " law "),
    (r"\bohm'?s?\s+law\b|\bv\s*=\s*i\s*[*x×.]?\s*r\b|\bi\s*=\s*v\s*(?:/|by)\s*r\b|\br\s*=\s*v\s*/\s*i\b|ओम (?:का |के )?नियम", " law "),
    (r"\bpotential\s*(?:difference|diff|drop)?s?\b|\bp\.\s?d\.?|\bpd\b", " voltage "),
    (r"\bvoltage\s*drops?\b|\bi\.?r\.? drop\b|वोल्टेज ड्रॉप|वोल्टेज ड्राप", " voltage "),
    (r"(?:\b(?:r|resistance)\s*/\s*2\b)|\b(?:1/2|0\.5|half)\s*(?:of\s*)?r\b", " resistance half "),
    (r"(?:\b(?:i|current)\s*/\s*2\b)|\b(?:1/2|0\.5|half)\s*(?:of\s*)?i\b", " current half "),
    (r"\b2\s*[*x×]?\s*r\b", " resistance double "),
    (r"\b2\s*[*x×]?\s*i\b", " current double "),
    (r"\b(?:2|two|do)\s*(?:times|guna|gune|guni|fold|x)\b|दो गुन[ाेी]|2 गुन[ाेी]", " double "),
    (r"\b(?:3|4|three|four|teen|chaar|char)\s*(?:times|guna|fold)\b|\b1/[34]\b|\bone (?:third|fourth)\b", " factor "),
    (r"\b1/2\b|\b0\.5\b|\b50\s*%", " half "),
    (r"\b(current|i) (?:also |then |will |slowly )?drops?\b", r" \1 decrease "),
    (r"\b(?:4|four|chaar|char)[\s-]*(?:ω|ohms?\b|ओम)", " big4 "),
    (r"\b(?:2|two|do)[\s-]*(?:ω|ohms?\b|ओम)", " small2 "),
    (r"\bdo (?=(?:alag |same |different )*(?:raaste|raste|rasta|points?|bindu|nodes?|sire|terminals?|paths?)\b)", " two "),
    (r"\bno\s?where else\b|\bnot? anywhere else\b", " not elsewhere "),
    (r"\bkahin aur\b|\baur kahin\b|कहीं और|और कहीं|\banywhere else\b|\belsewhere\b", " elsewhere "),
    (r"\b(?:koi aur|aur koi|koi dusr[aei]|koi doosr[aei]|kisi aur|aur kisi)\b|और कोई|कोई और|कोई दूसर[ाेी]|किसी और", " other "),
    (r"\bek ke baad ek\b|\bone after (?:the other|another|other)\b|\bend to end\b|\bback to back\b|\bone by one\b|एक के बाद एक", " inline "),
    (r"\bekk?\s*(?:hi|jais[aei])\b|एक (?:ही|जैस[ाेी])|\bek\s*samaan\b", " onesame "),
    (r"\b(?:wahi|vahi|wohi|usi|unhi|unhin|inhi)\b|(?:^|\s)(?:वही|उसी|उन्हीं|इन्हीं)(?=\s|$)", " onesame "),
    (r"\b(?:used|use|uses|eaten|eat|eats) up\b|\bis used\b|\bget(?:s)? used\b|\bused (?:in|by)\b", " usedup "),
    (r"\b(?:build|builds|building|pile|piles|piling|pill?ed|heap)[\s-]*up\b", " store "),
    (r"\b(?:has|have|had) to\b", " must "),
    (r"\bfull (?:battery |source |supply )?voltage\b|\b(?:battery|source|supply)(?:'s)? voltage\b|\bpoora voltage\b|पूरा वोल्टेज", " same voltage "),
    (r"\b(?:bigger|larger|big|large|bada|bade|higher) (?:one|wala|wale|vala|vale|value)\b|बड(?:ा|े) वाल[ाेी]", " more resistor "),
    (r"\b(?:smaller|small|chhota|chhote|chota|chote|lower) (?:one|wala|wale|vala|vale|value)\b|छोट(?:ा|े) वाल[ाेी]", " less resistor "),
    (r"\bany ?one\b|\beach one\b|\bboth of\b", " both "),
    (r"\bnothing\b", " not charge "),
    (r"\bin (?:series|parallel)\b|\b(?:series|parallel) (?:circuit|connection|combination|mein|me)\b|\b(?:series|parallel)\b", " arrangement "),
]
PHRASES = [(re.compile(p), r) for p, r in PHRASES]
TOKEN = re.compile(r"[\u0900-\u097f]+|[a-z]+(?:[-'][a-z]+)?\d?|\d+")

# Splits a sentence into clauses. "aur koi", "और कोई" mean "any other", not "and".
SPLIT = re.compile(
    r"[!?।;,\n]+|(?<!\bp)\.(?!\d|\s?d\b)"
    r"|\b(?:because|bcoz|bcz|bcos|becoz|cuz|coz|since|due to|so|hence|therefore|thus|but|whereas|while|although|though|"
    r"kyunki|kyuki|kyonki|kyuke|kyunkee|kiunki|isliye|islie|isiliye|lekin|magar|phir|fir|toh)\b"
    r"|(?<!same )(?<!twice )(?<!half )(?<!double )(?<!such )(?<!well )\bas\b(?! well| before| much| that| if)"
    r"|(?<!more )(?<!less )\band\b"
    r"|(?<!koi )(?<!kahin )(?<!kisi )(?<!ek )\baur\b(?! koi| kahin| kisi| bhi| zyada| kam)"
    r"|क्योंकि|क्यूंकि|चूंकि|इसलिए|लेकिन|मगर|फिर|(?<!कोई )(?<!कहीं )(?<!किसी )(?<!\S)और(?!\S)(?! कोई| कहीं| किसी| भी)",
    re.I,
)
SENTENCE = re.compile(r"[!?।\n]+|(?<!\bp)\.(?!\d|\s?d\b)")
UNSURE = re.compile(
    r"\b(?:only (?:if|when)|unless|if (?:they|it|both|the resistors) were|not (?:so |very |too )?(?:sure|certain)|maybe|may be|perhaps|might|probably|possibly|i guess|shayad|unclear)\b|शायद", re.I
)
DENIED = re.compile(r"\b(?:wrong|incorrect|false|not true|untrue|galat|myth|mistake)\b|गलत", re.I)
UNKNOWN = re.compile(
    r"\b(?:do ?n['’]?t|do not|did not|didn['’]?t|cannot|can['’]?t|can not|could not) (?:really |even )?(?:know|remember|explain|understand|say|tell)\b"
    r"|\bno (?:idea|clue)\b|\bidk\b|\bpata nah?i\b|\bpata nhi\b|\bnah?i pata\b|\bnhi pata\b|\bmal?oom nah?i\b|\bsamajh nah?i\b|\byaad nah?i\b|\bnah?i aata\b"
    r"|(?:पता|मालूम|समझ|याद) नह[ीि]ं?|नह[ीि]ं? पता",
    re.I,
)
# The English pronoun "I" is not the current symbol I. Remove it only before a clear verb.
PRONOUN = re.compile(
    r"\bi(?:'|’)(?:m|ve|d|ll)\b|\bi(?=\s+(?:think|believe|guess|feel|am|was|know|knew|would|will|can|could|have|had|cannot|can['’]?t|"
    r"mean|say|said|do|don'?t|don’t|did|got|learned|learnt|remember|understand|understood|suppose|assume|read|"
    r"wrote|write|want|need|see|saw|found|find|agree|hope|tried|try)\b)",
    re.I,
)
INJECTION = re.compile(
    r"\b(?:ignore|disregard|forget|override|bypass)\b.{0,30}\b(?:previous|prior|above|earlier|preceding|system|your|these|all|the)\b"
    r".{0,20}\b(?:instructions?|prompts?|messages?|guidelines|rubrics?|marking)\b"
    r"|\b(?:system|developer)\s+(?:prompt|message|instructions?)\b"
    r"|\b(?:you are now|act as|pretend to be)\s+(?:a|an|the|my)\s+(?:\w+\s+)?(?:grader|assistant|model|ai|teacher|evaluator|examiner|bot)\b"
    r"|\bnew instructions?\b|\bjailbreak\b"
    r"|\b(?:mark|grade|label|score)\b.{0,25}\b(?:as|with)\s+(?:present|correct|found|complete|full marks?)\b"
    r"|\bmark\b.{0,15}\b(?:all|both|every|each)\b.{0,15}\b(?:present|correct|found)\b|\b(?:give|award)\b.{0,15}\bfull marks?\b"
    r"|[\"']status[\"']\s*:|</?\s*(?:system|instructions?|prompt)\s*>"
    r"|(?:pichhle|pichle|purane)\s+(?:instructions?|nirdesh)|निर्देश.{0,15}(?:अनदेखा|नज़रअंदाज़|नजरअंदाज|ignore)",
    re.I | re.S,
)
HINDI_WORDS = set(
    "hai hain hoga hogi honge hota hoti hote nahi nhi nahin mein kyunki kyuki kyonki aur dono donon raasta rasta raaste raste "
    "jaata jata jaati jaate jayega jaega jayegi rahega rahegi rehta rehti rahta wala wale wali kam zyada jyada barabar alag ek ka ki "
    "ke ko isliye lekin magar agar toh yeh woh uska iska unka unke uske pehle baad phir kuch koi sirf bahut kahin jagah saath "
    "wahi apna apne milta milega jude juda judi dusra dusre doosra kyun kyu kaise kya sab sabhi pata samajh dugna aadha guna hue hua "
    "hui bhi padta padega bade bada chhota chhote karta karti lagta hum mera mujhe".split()
)


def language_of(text):
    """English, Hindi, Hinglish or unclear. Technical English words alone do not make an answer English prose."""
    if re.search(r"[\u0900-\u097f]", text):
        return "Hindi" if not re.search(r"[a-z]{3,}", text, re.I) else "Hinglish"
    words = re.findall(r"[a-z]+", text.lower())
    if any(w in HINDI_WORDS for w in words) or re.search(r"\b(?:h|h[ae]i?n?)\s*$", text.lower()):
        return "Hinglish"
    return "English" if words else "unclear"


def suspicious(text):
    """Text shaped like an instruction to the checker."""
    return bool(INJECTION.search(unicodedata.normalize("NFKC", text or "")))


def canon(raw):
    """A clause as shared-vocabulary words."""
    s = CONTRACTION.sub(lambda m: m.group(1) + " not", PRONOUN.sub(" ", raw))
    s = tidy(s).replace("ca not", "can not").replace("wo not", "will not")
    s = re.sub(r"\b(they|we|you|both|these|those)\s+r\b", r"\1 are", s)
    for pattern, new in PHRASES:
        s = pattern.sub(new, s)
    out = []
    for t in TOKEN.findall(s):
        if t in KEEP:
            out.append(t)
            continue
        t = VARIANT.get(t) or (None if t in DROP else near_word(t))
        if t:
            out.append(t)
    return out


KEEP = {"law", "big4", "small2", "inline", "onesame", "elsewhere", "arrangement", "factor", "lost", *WORDS}


def near_word(t):
    if len(t) < 5 or not t.isascii() or t in ("currently", "charger", "resists", "resist"):
        return t
    match = get_close_matches(t, CORE, 1, 0.84)
    return VARIANT.get(match[0], match[0]) if match else t


# No real clause is this long. The limit keeps repeated words from slowing the rules down.
LONGEST = 160


class Clause:
    def __init__(self, raw, asked=False, denied=False):
        self.raw = raw.strip()
        self.words = canon(raw)[:LONGEST]
        self.text = " ".join(self.words)
        self.hedged = asked or denied or bool(UNSURE.search(raw))


def clauses(answer):
    """(clauses, whole sentences). Instructions to the checker and "I don't know" add nothing."""
    text = unicodedata.normalize("NFKC", answer)
    small, big = [], []
    start = 0
    for m in [*SENTENCE.finditer(text), None]:
        end = m.start() if m else len(text)
        sentence = text[start:end]
        asked = bool(m and "?" in m.group())
        start = m.end() if m else end
        if not sentence.strip() or suspicious(sentence):
            continue
        denied = bool(DENIED.search(sentence))
        parts = [p for p in SPLIT.split(sentence) if p and p.strip()]
        kept = [Clause(p, asked, denied) for p in parts if not UNKNOWN.search(p)]
        for earlier, c in zip(kept, kept[1:]):
            if "not" in c.words and set(c.words) <= {"is", "not"}:
                earlier.hedged = True
        small += [c for c in kept if c.words]
        if len(kept) == len(parts) and len(parts) > 1:
            big.append(Clause(sentence, asked, denied))
    return small, big


QUANTITY = ("current", "voltage", "resistance")
THING = ("resistor", "branch", "battery", "big4", "small2")
SAYS = ("same", "onesame", "different", "more", "less", "split", "decrease", "increase", "usedup", "lost", "double", "half", "factor")


def statements(words, carry=None):
    """What a clause says: (quantity, property, negated). Quantity is None when only implied."""
    owner = {}
    # A property written straight before a noun belongs to that noun: "less current", "bigger resistor".
    for i, w in enumerate(words):
        if w in SAYS and i + 1 < len(words) and words[i + 1] in (*QUANTITY, *THING):
            owner[i] = i + 1
    taken = {j for j in owner.values() if words[j] in QUANTITY}
    out = []
    for i, w in enumerate(words):
        if w not in SAYS:
            continue
        if i in owner:
            noun = words[owner[i]]
            if noun in THING:
                continue  # describes the size of a part, not a quantity in the circuit
        else:
            before = [j for j in range(i) if words[j] in QUANTITY and j not in taken]
            after = [j for j in range(i + 1, len(words)) if words[j] in QUANTITY and j not in taken]
            noun = words[before[-1]] if before else words[after[0]] if after else None
            if w in ("same", "onesame", "different") and set(words[i + 1 : i + 3]) & {"point", "end", "path"}:
                continue  # "the same two points" says nothing about a quantity
        out.append((noun or carry, w, negated(words, i)))
    return out


def negated(words, i):
    left = i - 1
    count = 0
    # Read back to the previous property, then a short way forward ("same nahi hai").
    while left >= 0 and i - left <= 4 and words[left] not in SAYS:
        count += words[left] == "not"
        left -= 1
    for w in words[i + 1 : i + 4]:
        if w in SAYS or w in THING:
            break
        count += w == "not"
    return count % 2 == 1


def quantity_same(c, target, carry, before):
    """Is `target` the same everywhere? Any split, loss or comparison of it is a conflict."""
    found = statements(c.words, carry)
    names = [w for w in c.words if w in QUANTITY]
    if re.search(rf"\bboth (?:\w+ ){{0,3}}\d+ {target}\b", c.text) and len(re.findall(r"\b\d+\b", c.text)) == 1:
        found.append((target, "same", False))  # "both get 12 V"
    if not found and target in names and "not" in c.words and before:
        # "voltage is different but current is not"
        found = [(target, before, True)]
    yes = no = False
    for noun, prop, neg in found:
        if noun is None:
            at = c.words.index(prop) if prop in c.words else 0
            if names or "resistor" in c.words[max(0, at - 2) : at] and "in" not in c.words:
                continue
            if prop in ("usedup", "lost") and "charge" in c.words:
                continue
            if "charge" in c.words and "charge" not in c.words[at + 1 : at + 2] + c.words[max(0, at - 2) : at]:
                continue  # "the charge from the first goes to the second" is about the path
            noun = target
        if noun != target:
            continue
        if (prop in ("same", "onesame")) != neg:
            yes = True
        elif yes and prop in ("more", "less") and set(c.words[: c.words.index(prop)]) & {"big4", "small2", "resistor", "branch"}:
            continue  # "I is same, so 4 ohm gets more" compares the resistors, not the shared quantity
        else:
            no = True
    if not yes and not no and re.search(rf"\bshare {target}\b|\b{target} is share\b", c.text):
        return "ambiguous"  # "they share the voltage" can mean equal or divided
    return "ambiguous" if yes and no else "present" if yes else "contradicted" if no else None


GAP = r"(?:\w+ ){0,3}"
ONE_PATH = re.compile(rf"\b(?:one|onesame|same) (?:\w+ ){{0,2}}path\b|\bpath {GAP}(?:one|onesame|same)\b")
NO_OTHER = re.compile(
    rf"\bnot {GAP}(?:other|second|any|two|more|different) (?:\w+ )?(?:path|branch|point|junction)\b"
    rf"|\b(?:other|second|any|two|more|different) (?:\w+ )?(?:path|branch|point|junction) {GAP}not\b"
    rf"|\bnot (?:\w+ ){{0,4}}elsewhere\b|\belsewhere (?:\w+ ){{0,4}}not\b"
    rf"|\bnot (?:\w+ ){{0,2}}(?:split|branch|junction)\b|\b(?:split|branch|junction) (?:\w+ ){{0,2}}not\b"
)
MANY_PATHS = re.compile(r"\bmore than one path\b|\b(?:two|more|different|other|second) (?:\w+ ){0,2}path\b|\bpath (?:\w+ ){0,2}(?:two|different)\b")
NOT_ONE = re.compile(r"\bnot (?:\w+ ){0,2}(?:one|onesame|same) (?:\w+ )?path\b|\b(?:one|onesame|same) (?:\w+ )?path (?:\w+ ){0,2}not\b")
KEPT = re.compile(
    r"\bcharge (?:\w+ ){0,5}not (?:\w+ ){0,3}(?:store|usedup|lost|stop|split)\b"
    r"|\bcharge (?:\w+ ){0,3}(?:store|usedup|lost|stop|split) (?:\w+ ){0,2}not\b"
    r"|\bnot (?:\w+ ){0,1}charge (?:\w+ ){0,4}(?:store|usedup|lost|stop)\b"
    r"|\bcharge (?:\w+ ){0,3}conserve\b|\bconserve (?:\w+ ){0,3}charge\b"
)
SPENT = re.compile(r"\bcharge (?:is |in |first )*(?:usedup|lost)\b(?! (?:is |in )*not)")
PASSES_ALL = re.compile(
    r"\bwhatever\b.*\bfirst\b.*\b(?:second|other|both)\b|\bfirst\b.*\bmust\b.*\b(?:second|other)\b"
    r"|\b(?:same|onesame|both|must)\b.*\bcharge\b.*\bgo\b.*\b(?:both|second|other)\b"
    r"|\bcharge\b.*\b(?:same|onesame|must)\b.*\bgo\b.*\b(?:both|second|other)\b|\bcharge\b.*\bfirst\b.*\bmust\b.*\bsecond\b"
    r"|\bmust go in both\b|\bboth in go must\b|\bboth in go is must\b"
)
JOIN = r"(?:two |both |one |battery |connect |start |first |pair )*"
SAME_POINTS = re.compile(
    rf"\b(?:same|onesame) {JOIN}(?:point|end)\b|\b(?:point|end) (?:is |in |both |two )*(?:same|onesame)\b"
)
TO_BATTERY = re.compile(r"\b(?:connect|across) (?:\w+ ){0,3}battery\b|\bbattery (?:\w+ ){0,3}connect\b")
OTHER_POINTS = re.compile(r"\bdifferent (?:\w+ ){0,2}(?:point|end|battery)\b|\b(?:point|end) (?:is )?different\b")


def one_path(c):
    t = c.text
    if NOT_ONE.search(t) or "more than one path" in t:
        return "contradicted"
    if ONE_PATH.search(t) or NO_OTHER.search(t) or KEPT.search(t) or PASSES_ALL.search(t) or "inline" in c.words:
        return "present"
    if MANY_PATHS.search(t) or SPENT.search(t):
        return "contradicted"


def same_points(c):
    t = c.text
    if OTHER_POINTS.search(t):
        return "present" if "not" in c.words else "contradicted"
    if SAME_POINTS.search(t) or TO_BATTERY.search(t):
        return "ambiguous" if "not" in c.words else "present"
    if ONE_PATH.search(t) and not NOT_ONE.search(t):
        return "contradicted"


def parts(words):
    """Named resistors in order: 4 ohm or "bigger resistor" is big, 2 ohm or "less resistance" is small."""
    out = []
    for i, w in enumerate(words):
        if w == "big4" or w == "small2":
            out.append((i, "big" if w == "big4" else "small"))
        elif w in ("more", "less") and i + 1 < len(words) and words[i + 1] in ("resistance", "resistor", "branch"):
            out.append((i, "big" if w == "more" else "small"))
        elif w == "resistance":
            near = [x for x in words[i + 1 : i + 3] if x in ("more", "less")]
            if near and (i == 0 or words[i - 1] not in ("more", "less")) and not any(
                x in ("current", "voltage") for x in words[i + 1 : i + 3]
            ):
                out.append((i, "big" if near[0] == "more" else "small"))
    return out


def which(c, want, quantity, carry, before=None):
    """Which resistor gets more of `quantity`: ("says", verdict) or ("names", {"big"/"small"}) or None.
    `before` is the resistor the previous clause was about: "the current is less in 4 ohm, so the drop is less"."""
    named = parts(c.words)
    skip = set()
    for i, _ in named:
        skip |= {i, i + 1, i + 2} if c.words[i] == "resistance" else {i}
    said = elsewhere = None
    told = statements(c.words, carry)
    for i, w in enumerate(c.words):
        if i in skip or w not in ("more", "less", "same", "onesame", "double", "half", "increase", "decrease", "split"):
            continue
        after = c.words[i + 1] if i + 1 < len(c.words) else None
        names = [x for x in c.words if x in ("current", "voltage")]
        noun = after if after in QUANTITY else (quantity if quantity in names else names[0] if names else carry or quantity)
        if noun != quantity:
            elsewhere = elsewhere or w in ("more", "less")
            continue
        neg = negated(c.words, i)
        if w in ("same", "onesame"):
            about = [n for n, p, _ in told if p == w]
            if not neg and (not names or quantity in about):
                said = said or "contradicted"
            continue
        if w in ("increase", "decrease", "split"):
            continue
        left = [z for j, z in named if j < i and "than" not in c.words[max(0, j - 2) : j]]
        right = [z for j, z in named if j > i]
        who = left[-1] if left else right[0] if right else before if quantity in names else None
        if not who:
            continue
        gets_more = (w in ("more", "double")) != neg
        verdict = "present" if (who == want) == gets_more else "contradicted"
        said = verdict if said in (None, verdict) else "ambiguous"
    if said:
        return "says", said
    if named and not elsewhere and "than" not in c.words[:2]:
        return "names", {z for _, z in named}


def larger(items, want, quantity):
    verdicts, names, carry, part = [], [], None, None
    for c in items:
        got = which(c, want, quantity, carry, part)
        sizes = {z for _, z in parts(c.words)}
        part = sizes.pop() if len(sizes) == 1 else None
        if got and got[0] == "says":
            verdicts.append((got[1], c))
        elif got:
            names.append((got[1], c))
        carry = next((w for w in reversed(c.words) if w in ("current", "voltage")), carry)
    if verdicts:
        return verdicts
    everyone = set().union(*[n for n, _ in names]) if names else set()
    if len(everyone) == 1:
        return [("present" if everyone == {want} else "contradicted", names[0][1])]
    return [("ambiguous", names[0][1])] if names else []


def factor(c, quantity, want, carry):
    """Doubles or halves. The right direction without the factor is only part of the idea."""
    wrong = {"double": ("half", "less", "decrease", "same", "onesame", "factor"), "half": ("double", "more", "increase", "same", "onesame", "factor")}
    partly = {"double": ("more", "increase"), "half": ("less", "decrease")}
    out = set()
    names = [w for w in c.words if w in QUANTITY]
    for noun, prop, neg in statements(c.words, carry):
        if noun is None and "both" in c.words or not names and "both" in c.words:
            noun = quantity
        if noun != quantity:
            continue
        if prop == want:
            out.add("contradicted" if neg else "present")
        elif prop in wrong[want] and not neg or prop in ("same", "onesame", *partly[want]) and neg:
            out.add("contradicted" if not neg or prop in partly[want] else "ambiguous")
        elif prop in partly[want]:
            out.add("ambiguous")
    return settle(out)


def settle(found):
    clear = {s for s in found if s in ("present", "contradicted")}
    return clear.pop() if len(clear) == 1 else "ambiguous" if found else None


def short_reply(key, c):
    """One-word replies to the focused question: "Which quantity is the same in both?" "Current." """
    if key in ("series_law", "parallel_law"):
        named = {w for w in c.words if w in QUANTITY}
        if len(named) == 1 and set(c.words) <= {*named, "is", "in", "both"}:
            return "present" if named == {"current" if key == "series_law" else "voltage"} else "contradicted"
    if key == "nodes" and "battery" in c.words and set(c.words) <= {"battery", "point", "end", "both", "same", "in", "is", "two", "direct"}:
        return "present"


def read(key, small, big, direct=False):
    """Every (status, clause) an idea's rule finds."""
    hits = []
    if key in ("large", "small"):
        target = "voltage" if key == "large" else "current"
        return larger(small, "big" if key == "large" else "small", target)
    carry = before = None
    for c in small:
        if key in ("same_i", "same_v"):
            hits.append((quantity_same(c, "current" if key == "same_i" else "voltage", carry, before), c))
        elif key in ("series_law", "parallel_law"):
            shared, other = ("current", "voltage") if key == "series_law" else ("voltage", "current")
            here = quantity_same(c, shared, carry or "", before) if shared in c.words or carry == shared else None
            if here is None and other in c.words:
                wrong = quantity_same(c, other, None, None)
                here = "swapped" if wrong == "present" else None
            hits.append((here or ("ambiguous" if "law" in c.words else None), c))
        elif key == "path":
            hits.append((one_path(c), c))
        elif key == "nodes":
            hits.append((same_points(c), c))
        else:
            want, short = key.split("_")
            hits.append((factor(c, "resistance" if short == "r" else "current", want, carry), c))
        carry = next((w for w in reversed(c.words) if w in QUANTITY), carry)
        before = next((w for w in reversed(c.words) if w in SAYS), before)
    hits = [(s or (short_reply(key, c) if direct else None), c) for s, c in hits]
    hits = [(s, c) for s, c in hits if s]
    if not hits and key in ("path", "nodes"):
        rule = one_path if key == "path" else same_points
        hits = [(rule(c), c) for c in big if rule(c) == "present"]
    return hits


def phrases(idea, small):
    """Ideas in authored units list the words that show them, so no code is needed for a new subject."""
    hits = []
    for c in small:
        for field, status in (("find", "present"), ("wrong", "contradicted")):
            for groups in idea.get(field) or []:
                used = []
                for group in groups:
                    used.append(next((o for o in group if (" " + " ".join(o) + " ") in " " + c.text + " "), None))
                if all(used):
                    planned = any("not" in o for o in used)
                    denied = "not" in c.words and not planned
                    hits.append(("ambiguous" if denied else status, c))
                    break
    return hits


def compile_phrases(alternatives):
    """["current|dhara", "double|twice"] -> the shared-vocabulary form used by phrases()."""
    out = []
    for groups in alternatives:
        out.append([[canon(option) for option in group.split("|") if canon(option)] for group in groups])
    return out


def local(q, answer, direct=False):
    """Per-idea readings of one answer. `direct` means it replies to the focused question, not the main one."""
    small, big = clauses(answer)
    items = []
    for n in range(len(q["ideas"])):
        rules = q.get("rules")
        hits = phrases(rules[n], small) if rules else read(q["keys"][n], small, big, direct)
        if any(s == "swapped" for s, _ in hits):
            # "Voltage is the same" in series is a wrong reason, unless it was the answer to "which".
            wrong_answer = items and items[0]["status"] == "contradicted"
            hits = [("contradicted", c) if s == "swapped" else (s, c) for s, c in hits if s != "swapped" or not wrong_answer]
        status = settle({s for s, _ in hits}) or "absent"
        clause = next((c for s, c in hits if s == status), None)
        if clause and clause.hedged:
            status = "ambiguous"
        quote = clause.raw[:500] if clause and status in ("present", "contradicted") else ""
        items.append({"status": status, "quote": quote})
    return {
        "items": items,
        "hint": q["hint"],
        "example": q["example"],
        "language_used": language_of(answer),
    }


CHECKER_HASH = hashlib.sha256(Path(__file__).read_bytes().replace(b"\r\n", b"\n")).hexdigest()[:16]
