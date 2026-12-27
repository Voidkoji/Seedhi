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

## Gemini on 27 December 2026

Model `gemini-3.5-flash-lite`, prompt d59a47bd8b4df938, one run on the same 55 held-out answers.

| | Offline check | Gemini |
| --- | --- | --- |
| Ideas read correctly | 94 of 110 (85%) | 96 of 110 (87%) |
| Answers fully correct | 43 of 55 (78%) | 44 of 55 (80%) |
| Ideas it missed | 12 of 62 (19%) | 3 of 62 (5%) |
| Credit for an idea that was not there | 0 of 48 (0%) | 3 of 48 (6%) |

Gemini missed 3 ideas in total, so it found at least 9 of the 12 that the offline check missed. The offline check gave no false credit, so it did not repeat any of Gemini’s 3.

**Not finished:** Gemini stopped answering before the 12 full questions were done, so the two-check rule has no score with Gemini yet. The script saves only a complete run. The numbers above were copied into `results.json` from its output, and Seedhi shows them next to the offline ones under Settings.

To finish it, run `python benchmark/run.py --gemini --save` with your key. It makes about 90 calls, so a free key can reach its limit.

**Time and cost:** in a short test of 7 checks on the same day, one check took 1.4 seconds and used 747 tokens in and 173 out on average. At Google’s listed price on that day, $0.30 and $2.50 for a million tokens, that is about 6 paise.

## What these numbers do not show

* The answers and labels were drafted while building the checker, with AI help. No independent person has labelled them yet. Real students write in ways we did not think of, so expect lower numbers.
* Most errors of the offline check are misses. With offline checks only, a miss can turn a language gap into a “concept gap”. With AI checks on, the two checks then disagree, and Seedhi asks again instead of giving a label.
* If Gemini finds both ideas and the offline check only misses one, Seedhi accepts the answer as complete. A wrong credit from Gemini can get through that way. The evidence card shows the difference.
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
