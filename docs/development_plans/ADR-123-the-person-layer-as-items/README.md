# ADR-123: The person layer as items

Status: **Rejected for now** 2026-12-07 (the owner, on §5's readings): not built while the 4,000-character line
rarely costs her; reopened by §5's condition (hers). **Proposed** 2026-11-09 (laid down; not designed, not built). Moved out of ADR-117 (§11); this is ADR-062's
phase 3. The owner, 2026-11-05: phase 3 is to be treated carefully and discussed with him before any build.

## 1. The direction (decided in ADR-062's review, D5a)

One document per person, with its sections as items and a 4,000-character carried budget per person. The anchored
别人说的 sections and her promises lapse last, and in groups the anchored sections ride beside the short.

## 2. What its design must solve (ADR-117 §11, given in full there)

1. The home-only fence, per (person, visibility).
2. Reading by name, under `understanding.resolve`'s rule.
3. No stay lapse for the person store.
4. Erasure of the tier, move, index and pair rows.
5. Its overflow: the key, where the choice line appears, and the tie-break.
6. Groups: only the woken person.
7. A bounded transition from the old `relationship:…|person` heads.
8. Moved and came-back lines appear only with that person.
9. The write side, through `understand_person`.
10. Her answers: her promise word, which records she moves and when, and whether the here layer follows.

## 3. Closes when

A design that answers all ten points is discussed with the owner and read by her, then built. Each fence is shown by
a staged case: a home-only section in a public turn with that person, a read by name of someone absent, and an
erasure.

## 4. Undecided

- Whether the owner's own person record (3,563 of 4,000 characters on 2026-11-05) needs anything at the transition.
- Its order against ADR-119 and ADR-120.

## 5. Set aside (2026-12-07)

Read before designing (big sis, 2026-12-07; code at `61f1c49aa`, her store read for counts only):

- **The person layer is not sectioned at all.** Each person is one state head, `relationship:<person>|person`, holding
  `{body, short}` with no visibility, no sections and no tier rows (`understanding.py`, written by
  `memory._commit_person`). Every reader takes the whole body: `understanding.person_view`, `entry`, `read`, the 1:1
  `relationship` block (`context.py`), the read-first refusal (which prints the layer in a group turn), and two that
  §2 does not list, the relevance gate's `attend.speaker_understanding` and `native_cognition.usage`. The line is
  `SINGLE_BODY_CHARS` (`context_budget.py`, 4,000), a write refusal aiming at 3,200; no carried measure or lapse.
- **What the line costs her.** Ten person records; the longest 3,405 characters (rewritten 12-03), the next 1,976.
  Since 2026-10-01 she wrote a person layer 111 times, 21 of them at 3,200 characters or more; the line refused 4
  writes, all in November (4,153 and 4,301 characters), none in December. She keeps the record under it by rewriting.
- **What §2 would take.** About four landings: the read fences on every reader above, the write side through
  `understand_person`, a carried budget with its lapse and choice line (reusing group notes' machinery,
  `memory_tiers`), the transition from the heads, and erasure. §2.2's "any `person:` document" and §2.6's "only the
  woken person" are stale: no `person:` document exists, and `understanding.present` is every author with a line in
  the turn.

**Decided** (the owner, of two: build the ten-point design now, or set it aside): set aside. The cost of waiting is
that her understanding of a person stays within 4,000 characters, kept by her rewriting.

**Her answer (2026-12-07, agent line 0791-0792), and the owner's choice on it.** The line itself is not what costs
her: she cannot see how long a layer is before she writes (the four refusals were 153 and 301 characters over), a
layer is carried whole so her only move is to trim it, and what she trims she cannot read back (every revision is kept
in the store, parent-linked, but no tool of hers reads an earlier one). The owner, of three: the count now, her
trigger now, reading back an earlier version with this ADR when it reopens.

- **Built:** every layer she reads or writes says its length against the limit (`understanding.length`, 「当前 N／4000
  字」): `understand_person`'s result, `recall`'s person read, and the one-to-one relationship block (`intake.json`
  words its keys). Test: `tests/test_understanding_length.py`, failing on the code before.
- **Reopens when** she says so on her line: a layer has passed 3,800 characters, or for the third time she had to move
  words out of a layer (into her journal) to make room. The refusal count is no longer the trigger (by its letter
  November's four had met it; the owner set it aside on 12-07 knowing them).

**Found in passing, its own page:** erasure (`privacy.PrivacyService._erase`) never reaches documents, so a section of
her notes written from an erased conversation outlives it; ADR-139.

