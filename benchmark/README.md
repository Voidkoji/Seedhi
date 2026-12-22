# How often is Seedhi wrong?

```
python benchmark/run.py            offline check
python benchmark/run.py --show     also list every misread answer
python benchmark/run.py --gemini   Gemini and the two-check rule. Needs a key in .env and uses quota
```

## Results on 22 December 2026

Offline check, `checker.py` version 753efbe0cc3beefc.

| | Tuning set | Held-out set |
| --- | --- | --- |
| Answers | 198 | 55 |
| Ideas read correctly | 394 of 396 (99%) | **94 of 110 (85%)** |
| Answers fully correct | 197 of 198 | **43 of 55 (78%)** |
| Ideas it missed | 1 of 208 | **12 of 62 (19%)** |
| Credit for an idea that was not there | 0 of 188 | **0 of 48** |
| Full questions, right label | 22 of 22 | **12 of 12** |

**Quote only the held-out column.** The checker was improved on the tuning set. The held-out answers were written after the checker was frozen and scored once.

**Gemini: not measured yet.** Run `python benchmark/run.py --gemini --save` with your key. Seedhi then shows those numbers next to the offline ones under Settings.

## What these numbers do not show

* The answers and labels were drafted while building the checker, with AI help. No independent person has labelled them yet. Real students write in ways we did not think of, so expect lower numbers.
* Most errors are misses. With offline checks only, a miss can turn a language gap into a “concept gap”. With AI checks on, the two checks then disagree, and Seedhi asks again instead of giving a label.
* The sets cover six questions on DC circuits, not other subjects.

## Get an independent label

1. Run `python benchmark/run.py --sheet`. It writes `label-sheet.csv` without our labels.
2. Give it to someone who has not seen `answers.csv`, with the rules below.
3. Run `python benchmark/run.py --labels benchmark/label-sheet.csv`. It prints how often they agree with us (Cohen’s kappa) and the score against their labels.

Better still, replace the held-out answers with real ones from students who agree to it, and have two people label them.

## Labelling rules

| Label | Use it when |
| --- | --- |
| `found` | The idea is clearly there, in any words, language or grammar. Naming the right resistor is enough for a “which” idea. |
| `missing` | The idea is not mentioned. “I don’t know” and “because they are in series” count as missing. |
| `wrong` | The answer makes a false claim about this idea. |
| `unclear` | It is mentioned, but vague, hedged or contradictory. “Increases” is unclear when the idea says “doubles”. |
