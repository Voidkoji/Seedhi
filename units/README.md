# Add a unit without code

A unit is one JSON file in this folder. Copy `ohm.json`, change it, then run:

```
python backend/units.py
```

It lists every problem in plain words. When it reports none, a teacher reads the whole file and signs it:

```
python backend/units.py approve units/ohm.json --by "Name of the teacher"
```

Restart Seedhi and the unit appears. The signature covers the exact text. If anyone edits the file later, the unit disappears again until it is signed.

To look at an unsigned unit, start Seedhi with `SEEDHI_PREVIEW_UNITS=1` in `.env`. It is marked as a draft.

`ohm.json` is a complete example written by the team. **No teacher has signed it.**

## What each question needs

| Field | Meaning |
| --- | --- |
| `question` | The question in English. |
| `focus` and `follow` | One more direct question, in English and in Hinglish. **They must ask for the same two things and give the same help.** Otherwise the comparison between languages is not fair. |
| `ideas` | Exactly two: what happens, then why. `line` is the lesson line that supports it. |
| `find` | Words that show the idea. Each inner list must be found together in one clause, and `\|` means “or”: `[["current", "half"], ["more resistance", "less current"]]`. |
| `wrong` | The same, for a false claim. |
| `hint`, `example`, `frame` | A question to think about, a different worked example, and a sentence with `___` blanks. |
| `samples` | At least six answers in English and in Hindi or Hinglish, with the readings you expect: `found`, `missing`, `wrong` or `unclear`. The unit is refused if the offline check reads any of them differently. |

Common words are already matched across languages and spellings, so `current` also finds *dhara* and धारा, `half` finds *aadha* and आधी, and `same`, `more`, `less`, `double`, `not` and similar words work the same way. `law` matches V = IR and its other forms. Add other Hindi words yourself, for example `"momentum|samveg|संवेग"`.
