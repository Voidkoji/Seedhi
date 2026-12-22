# Two-minute demonstration

The test suite runs every answer in this table with the offline check, so they work without internet. **Rehearse once with your real key as well**, because Gemini can read an answer differently.

Open Seedhi in a normal window, choose **Start with series circuits** and accept the notice.

| Student | Step | Type this | You should see |
| --- | --- | --- | --- |
| Asha | english | Both have the same current. | focus |
| Asha | focus | Because they are in series. | hindi |
| Asha | hindi | Charge ke paas ek hi raasta hai. | language_gap |
| Asha | rewrite | The current through both resistors is the same because charge has only one path. | complete |
| Ravi | english | Both have the same current. | focus |
| Ravi | focus | Because they are in series. | hindi |
| Ravi | hindi | Dono mein current same hai. | concept_gap |
| Meera | english | The second one gets less current. | focus |
| Meera | focus | The first resistor uses some of it. | hindi |
| Meera | hindi | Dono mein current same hai kyunki ek hi raasta hai. | clarify |
| Meera | clarify | Dono mein current same hai. | uncertain |

## What to say

1. **Asha and Ravi write the same English answer, and a marker gives both the same score.** They need opposite help. Only the Hindi answer shows the difference.
2. **We ask the direct question in English first, then the same question in Hindi.** Without that step, the Hindi question would simply be easier, and every student would look like they had a language gap.
3. **Meera’s two answers contradict each other, so Seedhi gives no label and says why.** Most tools would guess.
4. **Open Settings, then “How often is it wrong?”** Seedhi shows its own error rate.
5. **Open Pilot study.** Both groups do the same practice. The only difference is the diagnosis.

## Questions the jury may ask

**Is a language gap proven?** No. It is a hypothesis with evidence. The Hindi question always comes last, so some students may simply have had more time to think. Two checks must agree, the student can correct the label, and a blind reviewer measures the false-gap rate in the pilot.

**Why not ask ChatGPT?** It would write the answer. Seedhi finds out what is missing and leaves the writing to the student. It also refuses to label an answer when its two checks disagree.

**What does it cost for one student?** Seedhi records the tokens that Google reports for each question. `python benchmark/run.py --gemini` prints the average for one check. Multiply by the current price on Google’s pricing page. Offline checks cost nothing.

**Do you have results?** Say only what is true on the day. If the pilot is not finished, show the plan and the error rate.
