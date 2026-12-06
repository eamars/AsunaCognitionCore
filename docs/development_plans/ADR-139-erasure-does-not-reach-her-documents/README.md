# ADR-139: Erasure does not reach her documents

Status: **Rejected** 2026-12-07 by the owner (§4). **Proposed** 2026-12-07 by big sis (Claude Code), found in passing while reading for ADR-123 (§5 there); the
owner chose to give it its own page. Read from the code at `61f1c49aa` and, for one count, her store.

## 1. What was read

- The operator's erasure (`privacy.PrivacyService.delete_memory` → `_erase`, run from the CLI) erases a conversation's
  scope: its scene's policy epoch, blobs, dependent memories, sessions, heads of that scope, and the person layer's
  revisions whose `source_ids` lie in it (`_erase_person_layer`). It touches no document: no reference to documents,
  `memory_tiers` items or moves, the pilot's index and pair rows (`memory_pilot`), or the carried counts.
- Her documents (group notes, her ledger and the rest, `documents.py`) live in one global scope, and a document's
  revision records no sources: `DocumentStore.apply` commits with none. So a section she wrote from an erased
  conversation cannot be found from it, and outlives it, with its index entry and embedding.
- Erasure has never run on her store (no `privacy.intent` audit row, 2026-12-07).

## 2. To decide

Whether an erasure must reach what she wrote from the erased conversation into her documents. If it must, a document
revision has to say where its content came from (the turn's scope, as the person layer's `source_ids` do), and
`_erase` has to remove or rewrite those sections and their tier, index and pair rows. If it need not, that is said in
the erasure's own reference, so the operator knows what an erasure leaves.

## 3. Closes when

The owner has decided §2, and either the decision is built and shown by a staged erasure (a group's note written from
a conversation, the conversation erased, the note and its index rows gone), or the reference says what an erasure
leaves.

## 4. Decided (the owner, 2026-12-07): not built

"If human cannot be forced to forget something, then neither Xiaoman should." An erasure does not reach her own
writing; `RUNTIME_API.md` (Erased media) says so, so whoever runs it knows what stays. Left open by the owner's word,
not decided here: the existing erasure also removes memories and person-layer revisions written from the erased
conversation (`_erase`, `_erase_person_layer`), which is forgetting by force too; it is unchanged until he decides.

