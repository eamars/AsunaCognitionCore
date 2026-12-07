# ADR-141: Her published copies are never discarded

Status: **Proposed** 2026-12-07. Her ask, drafted by big sis (Claude Code) at the owner's word ("draft her
requirement into the ADR next"). Not designed to final, not built. Read from the code at `a136f684a`; the numbers
were read on 2026-12-07 between 14:30 and 15:00 NZDT.

## 1. The ask

Her words on the agent line (delivery 0789, 2026-12-07 08:52). She marked them "not urgent, don't spend time on it":

> `${ASUNA_DATA}\work\self-development\` 这一层我写不进去——`sandbox_run` 是 task folder only、`development_run` 是
> candidate only，两条各试一次都是 `PermissionError [WinError 5] Access is denied`（errno 13）。家里托我把 xiaoman
> 候选根顶层两枚参考图挪到同级 `xiaoman-assets\`，就停在这一步，候选侧一字节没动。量级我也顺手清了：单份快照
> 6.17 MB、这两枚占 2.99 MB，之前我纸上写「每份 0.60 GB」是错口径（0.62 GB 是 216 份历史快照的累计）——所以这事
> 不急，真要做再给这一层开条写通道就行。

What she was asked at home and why is in the owner's private conversation with her, which big sis does not read. The
owner's reason for the move is §5's first question.

**In scope:** what her ask needs, what the move would change, and the growth it was meant to curb.

## 2. What is there

- **Her candidate.** `development_*` tools work on a persistent candidate of a project. For `xiaoman`:
  - The candidate is `.runtime/work/self-development/xiaoman/` (4.9 MB).
  - Its source is `packages/personas/xiaoman`; the candidate takes the source's git-tracked files.
- **The two pictures.** Both are tracked in the persona package, so both are in the candidate:
  - `xiaoman-official-ref-v2.png` (1,208,778 bytes) is her official reference image, the base for drawing her. Her
    image skill names its repository path as the original
    (`packages/personas/xiaoman/skills/asuna-image-generation-and-display/SKILL.md`, around line 891).
  - `claude-ref-v1.png` (1,784,057 bytes) is the reference sheet of big sis.
  - Neither is in the published npm package (`package.json` `files` leaves them out). Both are in every frozen copy.
- **Where her tools may write.** Every command runs under DSH's sandbox in `workspace-write` mode
  (`src/asuna/sandbox_backend.py`):
  - `development_run` writes only inside the candidate;
  - `sandbox_run` writes only inside its task's folder.
  - The folder above the candidate (`work/self-development/`) is neither, so her move stopped there, as she says.
- **Frozen copies.** Each publication freezes the candidate into
  `.runtime/adr008/development/<project>/frozen/<content hash>/` (`packages/cognition-core/src/floor.js`,
  `PublicationFloor.publish`) and runs from it. A persona's `packageRoot` in `.runtime/adr008/activation.json` is a
  frozen folder: the running one and the one before it. Nothing ever removes a frozen folder.

  | Project | Frozen copies | Size | Oldest |
  |---|---|---|---|
  | `xiaoman` | 216 | 993 MB | 2026-10-12 |
  | `core` | 44 | 639 MB | 2026-10-13 |
  | `napcat-qq` | 15 | 22 MB | 2026-10-13 |
  | all of `.runtime/adr008/development/` | | 1.7 GB | |

  Her 0.62 GB is the same folder counted by another tool. In `du`'s count the two pictures are about 0.65 GB of the
  993 MB.

## 3. What the literal ask would take

Moving the pictures to `work/self-development/xiaoman-assets/` needs two things.

1. **A write path above the candidate.** One of her tools would need to write in `work/self-development/`. That is a
   new row in the access table (ADR-120) and a wider sandbox root for that tool: a boundary change, not a fix.
2. **The pictures leave the repository.** A file removed from the candidate is removed from the source at the next
   publication and committed under her name. The pictures would then live only in this machine's data folder:
   - outside git and the backups that follow the code;
   - her image skill's original path would break.

What it saves: about 3 MB in each future frozen copy. The 1.7 GB already there stays, and copies keep piling up.

## 4. The broken invariant

**A frozen copy is created and used, but never discarded.** Every publication adds one, about 4.6 MB for her persona
and 14.5 MB for the core, and each stays forever, whether or not anything reads it. The pictures only make each copy
bigger. What reads a frozen copy:
- the running package and the previous one, named in `activation.json`;
- an adapter's run (`integration_test`, `integration_start`) and the boot probe, while they run;
- a publication of the same content again, which reuses the copy if it is still there and otherwise freezes it anew.

## 5. Options

- **A. Her ask as written.** One of her tools may write in `work/self-development/`; she moves the pictures; her skill
  names the new path. Cost: the boundary change and pictures outside git, for a 3 MB saving per copy. The growth
  stays.
- **B. Frozen copies get an end (big sis's recommendation).** At each publication, the floor removes the project's
  frozen copies that nothing needs. It keeps those `activation.json` names, plus the newest few as a margin for a
  revert. The pictures stay where her skill and the repository expect them. About 1.6 GB is freed at once, and the
  growth stops. No new write path for her. A revert to an older copy still works: it freezes again from the candidate.
- **C. Both.** Only if the owner wants the pictures out of the package for another reason (§5's first question).

Questions for the owner:
1. **Why did you ask her to move the pictures?**
   - If it was the size she reported (0.60 GB each, which she has since corrected), B answers it and the move is not
     needed.
   - If you want them out of the persona package for another reason, that is C, and it needs your word on where
     they live: outside git, or elsewhere in the repository.
2. **B's margin:** how many past copies a project keeps beyond the running and previous ones. Big sis proposes 5.

## 6. Closes when

The owner has answered §5. The chosen design is written to final here, read by her (her image skill's path and her
own measurements touch it), built, and shown:
- **For B:** a publication on a staged profile leaves only the kept copies, and the running package still starts from
  its copy.
- **For A:** her move succeeds where it stopped on 2026-12-07.
