# ADR-140: A stranger's ask is refused too late

Status: **Proposed** 2026-12-07, the owner's idea ("just an idea, and a flaw of the current design"), recorded and
thought through by big sis (Claude Code); not designed to final, not built. To be taken after the open ADRs. Read
from the code at `321eb6d8a`; nothing of her data read yet.

## 1. The owner's idea (2026-12-07, in substance)

When the person whose ask opened her turn is not known to her, her action brain is refused, but only when she calls
it; by then she may already have promised. Later she does it anyway from a visit to that group. Neither is his
intention nor the design. The refusal should come early: perhaps her action brain is marked unavailable for a turn
opened by someone she does not know.

## 2. How it works today

- ADR-135 D1: in an outside turn, a task (`delegate`), a note home (`note`) or a new plan is refused when the ask is
  from someone who is not the owner and of whom she wrote no understanding on an earlier day (`guard.py`
  `_asker_not_known`, code `asker_not_known`, worded by D8's plain refusal). The asker is the person `for` names, else
  the turn's `whose` (`guard.asker`).
- The check runs when she calls the tool, after she has read the ask and possibly answered it in the same step.
- D1 says it is "a recorder, not a boundary": "a turn nobody opened passes". A visit she makes on her own has no
  asker, so the same task most likely passes there (inferred from `guard.asker` and D1's words; not yet read on her
  data). That is the workaround the owner saw, and it is the design as written, not a bug in the check.
- Two decisions stand in the way of the literal idea: D2 and ADR-038 keep a conversation's tool list fixed from turn
  to turn (the list is part of the cached prefix of every request), and D4 says no block tells an outside turn what
  her hands can do.

## 3. Thinking (big sis, for the owner to settle)

- **What "early" needs.** She must know before she answers that her hands will not move for this person, so she does
  not promise. Two ways to say it before the call:
  1. **The tools are not in this turn's list** (the owner's form). Clear and structural. Cost: the list changes
     whenever the turn's opener changes between known and not known, so the cached prefix of that conversation's
     requests breaks on each switch (ADR-038); in a busy group that may be most turns. It also departs from D2's rule
     that a list changes only with a setting.
  2. **The turn says it as a fact.** The list stays; the turn's own block says, as the familiarity line already
     says 「没写过」, that what is done for this person with her hands is not done this time. Cache-safe (turn content,
     not tools). It departs from D1 ("no text says writing an understanding opens anything": the fact must not
     name the way to open it) and from D4 (the owner chose that outside turns are not told their capabilities; this
     would be one sentence of it).
- **The visit is a separate question.** Neither form closes it: in a visit nobody asked. Closing it means a turn nobody
  opened still carries an ask refused earlier in that conversation, e.g. a refused ask stays the conversation's open
  ask for some time, and a visit's task in that conversation counts as for that person. That ties the program to
  guessing what her task is for, which it cannot read (her words are not read for rules). Before designing it: count
  how often it happens (refused `asker_not_known` rows of a conversation, then a task made from a visit to the same
  conversation within a day), by structure only.
- **A question only the owner answers:** may she, of her own will and later, help someone she does not know (D1 today:
  yes, a visit passes), or is a stranger's ask never hers to carry out? The visit fix depends on it.

## 4. Closes when

The owner has settled §3 (the form, and the visit question with its count), the design is read by her, built, and
shown by staged turns: a stranger's ask in a group turn finds no way to her action brain before she answers, a known
person's does, and the visit case behaves as decided.
