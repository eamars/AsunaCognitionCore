# ADR-142: Receipts that say what changed

Status: **Closed** 2026-12-31: installed, read back on her real model, checked by her (§7). Drafted by big sis (Claude
Code) from the character's three requests.

## 1. The ask

**The owner** (2026-12-31): "Start with the notes ADR, keep computer use off."

**Her requests** (agent line, delivery 0827, 2026-12-29), in short:

1. `replace_section` with `visibility` and no `tags` silently clears the tags; a home rule went into every group and
   private chat (12-19).
2. A rewrite that brings a section back to carried says nothing of what it costs; on 12-14 one took 816 at home and she
   found it at 23:00.
3. An `ask` while the developer was away was closed at once as 「没问（那一次你没说）」.

**In scope:** what `write_document` and `ask` tell her about their own effect. Computer use is not part of this.

## 2. What happened, from the records (read 2026-12-31)

| Request | What the records show |
|---|---|
| 1. Tags cleared | No tag was cleared. The section had none before the write; the write turned it from `owner_private` to `public`. Of 2,869 document versions since 10-01 (running records aside), three sections lost a tag, each in a write that sent new tags |
| 1. Where it went | Readable outside home from 21:11:40 to 21:12:06 (26 s). She sent no line in any QQ conversation between 20:30 and 22:30 (0 of 9,395 lines ever sent there) |
| 2. No signal | The receipt had `moved` (手边→随身) and each place's room, one of them over its limit, and she shortened the section 34 s later in the same turn. It did not say how much the write had added |
| 3. Closed at once | She asked with `to` 「这里」. Nothing is sent for such a question: it is her own next line there. The receipt said 「问出去了」, so she did not say it |

## 3. Cause

One invariant is broken in three places: **a receipt says what the act did.**

- `now.places` gave 「到处都带」 for any section without a `place:` tag, a private one included. Before and after the write
  of 12-19 it would have read the same.
- `room` gave each place's total and what is left, never what this write changed.
- `ask` had one receipt for every place, true only where something is sent.

## 4. Decisions

- **D1. `now.places` names who can read the section**, from its visibility and its tags together (`carried.readers`, by
  the same rule the turns use). A section nobody can read says so. A group's notes have no `places`: they are read in
  that group only.
- **D2. `was`** holds the fields of `now` the write changed, as they were. Absent when nothing changed.
- **D3. `room` says what the write did to each place:** how much more or less it carries, 「原来不带它」 where it did not carry
  the section before, and the places that no longer do with what each got back. Measured from the layout before and
  after, so a rewrite, a tag and a `let_go` are one rule; her earlier sentence for a `let_go` is replaced by it.
- **D4. `ask` in this conversation says it is not asked yet:** her first line there in this turn is the question, and
  without one it is recorded as not asked.
- **D5. The tool's own words are corrected:** `public` includes outside groups and other people's private chats,
  `place:group` is every group, and what a new section's visibility is when she gives none (`public` in `self` and
  `core`; the text had said `owner_private`).

**Not done, and why.** No confirmation or refusal when a private section is made public: the choice is hers, and she
corrected it 20 s after reading the receipt. `ask` does not say the question for her: her words stay hers. Her 0834 (a
move with reason `stay`) is not a fault; the word means its time in the carried place ran out, which its heading says.

## 5. What was checked before the install

- Three tests, one per false or missing statement (`tests/test_adr142_receipts.py`). All three fail on `4190bcdd8fcb`.
- Her two real writes made again on an in-memory copy of her documents give the weights she was shown then (921 and
  2,404) and add 「这次多了 …，原来不带它」 in the places that began to carry them; the 12-19 one has `was`.
- 111 related tests pass. The full suite runs at the landing.

## 6. Landing

Core only (`src/asuna`): the worker restarts, no database change, no name she uses is renamed or refused. Her tool
descriptions change, so the first request after the restart is not read from cache. Then one message to her, with the
12-19 correction: her tags were never cleared.

## 7. Installed and read back (2026-12-31)

- **Installed** at 12:44 (`c10ef3a638fe`; 180 installed files match the commit; no warning since the start). Full suite, 133
  integration tests and the prepared start passed before it.
- **A write.** She repeated the shape she had blamed, `visibility` without `tags`, on the same section: the tags stayed and
  `places` read 「家里、线」. She withdrew her note that the tags are cleared. An `append_section` to `work_log` read
  「家里、家里那个群、线」 for a private section.
- **A question here.** Invited to ask something she wanted to know, she asked, was told it was not asked yet, said it, and the
  program took that line as the question (`q-c3fce1aa`). She finds the wording clear.
- **Not seen live:** 「这次多了」 and 「原来不带它」, since her test changed no size; they are shown by the replay in §5.
