# ADR-141: Too many copies of her own files

Status: **Closed** 2026-12-07: D1 installed and counted after the start; D2 decided; D3 hers. Drafted by big sis
(Claude Code); it began as her ask (§1), then the owner named his concern and asked big sis to lead and justify the
change. She withdrew her ask (§8).

## 1. The ask

**Her words** on the agent line (delivery 0789, 2026-12-07 08:52), marked "not urgent":

> `${ASUNA_DATA}\work\self-development\` 这一层我写不进去——`sandbox_run` 是 task folder only、`development_run` 是
> candidate only，两条各试一次都是 `PermissionError [WinError 5] Access is denied`（errno 13）。家里托我把 xiaoman
> 候选根顶层两枚参考图挪到同级 `xiaoman-assets\`，就停在这一步，候选侧一字节没动。量级我也顺手清了：单份快照
> 6.17 MB、这两枚占 2.99 MB，之前我纸上写「每份 0.60 GB」是错口径（0.62 GB 是 216 份历史快照的累计）——所以这事
> 不急，真要做再给这一层开条写通道就行。

**The owner's concern** (2026-12-07, asked why the pictures should move):

> I don't worry about the size. I'm more concerned the increasing size will make her harder to identify the file she
> needs. I'm not 100% sure she get the right idea. I need you to take the lead and justify the change.

**In scope:** the copies of her files that pile up where she looks, and the two pictures. Disk space is not the aim.

## 2. What she finds when she looks

Her action brain reads anywhere under her data root. The table counts copies of three of her files under the checkout
and her data root on 2026-12-07, by `find` on their paths:
- her image skill, `asuna-image-generation-and-display/SKILL.md`;
- her official reference picture, `xiaoman-official-ref-v2.png`;
- her persona text, `seeds/persona.md`.

| Where | Image skill | Official picture | Persona text | Made by |
|---|---|---|---|---|
| Frozen publication copies, `.runtime/adr008/development/<project>/frozen/` | 217 | 210 | 0 | the program, at each publication |
| Her conversation folder on big sis's agent line, `.runtime/channels/agent-claude-code/` | 44 | 39 | 40 | her tasks (repository clones) |
| Her home work folder, `.runtime/work/local-user/` | about 20 | about 5 | about 5 | her tasks (repository clones) |
| The current ones: the repository, her two candidates | 3 | 3 | 3 | |

- Her folders hold 57 whole repository copies: 37 in the agent-line conversation's folder, 18 in her home work
  folder, one each in two more.
- The frozen copies number 275: `xiaoman` 216 (993 MB), `core` 44 (639 MB), `napcat-qq` 15 (22 MB). The oldest are from
  2026-10-12.
- For one of her files, the current copy is a handful among hundreds of stale ones.
- Her own measurement above shows the cost. She first read the frozen copies' total as the size of each copy (0.60 GB
  "per copy") and corrected it herself.

## 3. Why they pile up

- **Frozen copies have no end.**
  - Each publication freezes the candidate into a folder named by its content hash (`packages/cognition-core/src/
    floor.js`, `PublicationFloor.publish`). The selected package runs from that folder.
  - `.runtime/adr008/activation.json` names the running copy and the one before it.
  - Nothing removes any other copy. A publication of the same content again reuses its copy if it is there and
    freezes it anew if not.
  - The adapter's own snapshots already have an end. `IntegrationRunner._sweep_snapshots` (`src/asuna/integration.py`)
    keeps the active, enabled and in-flight ones and removes the rest. The floor has no counterpart.
- **Her task folders keep their clones.** A task that needs the repository clones it into its folder. The folder stays
  when the task ends: it is hers, and nothing in the program decides it is finished.
- **The two pictures are not the cause.** They are one current copy each, in the persona package where her image skill
  names the original (`SKILL.md` around line 891). Moving them to `work/self-development/xiaoman-assets/` would:
  - add a place to look rather than remove one;
  - take the original out of git, because a file removed from the candidate is removed from the source and committed
    at publication (`floor.js` around line 566);
  - need a write path above her candidate, which none of her tools has (ADR-120's access table). That is a boundary
    change.

## 4. Proposal (big sis)

- **D1. A frozen copy ends when nothing needs it.**
  - After each publication, and once at the first start after the install, the floor removes a project's frozen
    copies except:
    - those `activation.json` names;
    - the newest five, as a margin for going back.
  - This follows `_sweep_snapshots`.
  - A removal that fails is left for the next publication. It never fails the publication.
  - Effect on 2026-12-07's numbers: 275 copies down to about 21 (seven per project), and the growth stops.
- **D2. The pictures stay where they are.** One current copy each, at the path her skill names, in git. No new write
  path. Her ask as written is not built, because it would make finding harder (§3).
- **D3. Her clones are hers.** The program does not touch her folders.
  - Big sis gives her the owner's concern in his words, and the counts above.
  - How she keeps her task folders is her own way of working, as with her measurement copies.
  - She started on the agent-line folder on 2026-12-07 (delivery 0798, a read-only task listing what each clone holds
    before she deletes anything).
- **Not proposed:**
  - hiding stale copies from her reads: that is a guard on her reads;
  - a rule or a reminder about cleaning up: that is a rule of hers built into the system.

## 5. Failure modes

| What | Then |
|---|---|
| A frozen copy still in use is removed | The kept set is what `activation.json` names, the same file the start reads; a copy being prepared is the newest, so always kept |
| She wants to go back further than five | A publication of that content freezes it again from her candidate; only the folder is gone, not the content (git has every published commit) |
| A copy is locked on Windows | Left; the next publication tries again; nothing waits on it |
| Her own scripts read the frozen folder (her measurements) | Her counts change once, on the install day; she is told in the landing message |

## 6. Closes when

- The owner agrees with D1-D3.
- She reads the parts that touch her (D1's effect on what she measures, D2, D3).
- D1 is built and shown by a staged profile: two publications past the margin leave the kept set, and the running
  package still starts from its copy.
- After the install, her data root counts about 21 frozen copies.
- D3 is hers and is not a closing condition.

## 7. The build (D1)

- `packages/cognition-core/src/floor.js`:
  - `PublicationFloor.sweepFrozen(projectId)` removes the project's folders under
    `<floor state>/development/<project>/frozen/`. It keeps:
    - every folder `activation.json` names: `projects[id].candidate`, `active[id].candidate` and the `previous`
      candidate of each;
    - the newest `KEEP_FROZEN` = 5 folders by modification time.

    A folder whose removal fails stays for the next sweep. The sweep returns what it removed, and never throws into
    a publication.
  - `sweepAll()` runs it for every project folder.
- **When it runs:**
  - in `publish`, after the selection is written: the new copy is then named, so it is never removed;
  - in `apply`, once at every Host start, without waiting: this clears the copies made before the install.
- **Tests** (`packages/cognition-core/test/publication.test.js`):
  - folders named by `activation.json` survive however old they are;
  - of the others, only the newest five survive;
  - a publication leaves the new copy and the kept set.
- **References:** RUNTIME_API.md's self-development section says how long a frozen copy lives.
- **Landing:** with `land.py` and a Host restart (a core JavaScript change). The start's sweep is checked by counting
  the frozen folders after the start.

## 8. Her reading (2026-12-07, delivery 0799)

- **A launcher fallback after the start's sweep.** Could the copy it returns to be gone? No:
  - the launcher returns only one step, to `projects[id].previous` (`tools/asuna-launch.mjs` from line 211);
  - the sweep always keeps that copy, and the package file inside it.
  - Nothing returns further back by itself. Going further back is a new publication, which freezes again from the
    candidate.
- **"The newest five" counts by folder time**, so it may not hold the one she wants. It is a margin, not the safety;
  the safety is the named set above.
- **A read-only rehearsal on her data** (2026-12-07 14:45):

  | Project | Copies | Kept | Note |
  |---|---|---|---|
  | `xiaoman` | 217 | 5 | both named copies among them |
  | `core` | 44 | 5 | runs from the installed profile |
  | `napcat-qq` | 15 | 5 | runs from the installed profile |

  261 copies would be removed.
- **She uses no old frozen copy.** Her runtime reads the one `activation.json` names, and her measuring scripts do not
  read the frozen folder. She marked her 12-06 measurement of it as history.
- **She withdrew her ask to move the pictures.** No write path is needed, and nothing is queued after ADR-123.
- **The owner's concern changed how she sorts her own folders.** She now asks whether she will still recognise and
  need a thing, not how big it is.

## 9. Installed (2026-12-07)

- **Landed** at `f1fb3ccb6f5d` with `land.py`: suite green, her "不用等，装吧", Host restarted 15:58.
  `loaded.commit` is `f1fb3ccb6`, and the 180 installed files match the commit.
- **The start's sweep**, counted after the start:

  | Project | Frozen copies before | After |
  |---|---|---|
  | `core` | 44 | 5 |
  | `napcat-qq` | 15 | 5 |
  | `xiaoman` | 217 | 5 |

  `.runtime/adr008/development/` went from 1.7 GB to 130 MB. All four candidates `activation.json` names are present,
  and her persona runs `ACTIVE` from its copy.
- **D3 stays hers.** She is sorting her agent-line folder by whether she will still recognise and need a thing. 21
  temporary folders in it refuse her access (WinError 5); she sends their list, and big sis removes them with her
  word.
