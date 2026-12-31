# ADR-037: Following DSH alpha by alpha

Status: **Accepted 2026-10-10**, owner's decisions. The fork is set up; the routine below is handed to a dedicated
upgrade agent. **Owner, 2026-10-20:** upgrading DSH and keeping Asuna compatible with it is the owner's work; the
other agents build on the pinned DSH as it is (AGENTS.md).

## Context

Asuna runs DSH 0.2.0-rc.2 (commit `639ed015`). Newer builds are alphas only (0.2.1-alpha.1 on 2026-10-03,
alpha.2 on 2026-10-09, 935 commits ahead). The owner expects no stable DSH for a year or two: waiting for an rc
or a stable release only makes each merge larger. Asuna's coupling to DSH:

| Coupling | Where |
|---|---|
| Inline action-brain view: a patch to `ui-chat` and `ui-renderer` (Session-scoped chat content factory) | `tools/dsh-inline/rc2-inline.patch`, built by `tools/build_dsh_inline.mjs` |
| DSH's `ContextMeter` read from React internals (DSH does not export it) | `packages/cognition-core/src/client.js` |
| rc.2's `Session.append` cannot mark a record ignorable | `packages/cognition-core/src/persistence.js` |
| Exact pins of about 30 DSH packages | root `package.json`, `packages/cognition-core/package.json`, `packages/personas/*/package.json`, `package-lock.json` |
| The version named in tools and docs | `tools/build_dsh_inline.mjs`, `tools/probe_*.mjs`, `tools/release.py`, `deploy/docker/entrypoint.sh`, `INSTALL.md`, `RUN_ASUNA.md`, `NATIVE_PLUGIN.md`, the READMEs |
| DSH's public plugin API (llm, sessions, agents, subagents, tools, system prompt, settings, schedule, settings forms) | `packages/cognition-core/src` |

## Decision

- **D1. Follow every DSH alpha**, so each merge covers about a week of upstream work. *(Replaced by D8, 2026-11-04.)*
- **D2. Supply-chain delay: 7 days.** A DSH tag is taken once it is at least 7 days old (for DSH this replaces the
  general two-week rule for dependencies). *(Replaced by D9, 2026-11-04.)*
- **D3. Keep the inline action-brain view.** The owner prefers it to DSH's subagent view. Upstreaming Asuna's design
  is doubtful; a small generic extension point that would make the patch unnecessary may be offered upstream.
- **D4. Patches are commits on a fork**, not a diff file: https://github.com/eamars/deepseek-harness. Remotes in the
  owner's local DSH checkout: `origin` = the fork, `upstream` = deepseek-ai (push disabled).
  Branch `asuna/0.2.0-rc.2` = `639ed015` + two commits (`ui-renderer` factory cycle checks, `ui-chat`
  `conversation.chat.content`), identical to `rc2-inline.patch`. Each alpha gets its own branch
  `asuna/<version>`, the patch commits rebased onto that tag.
- **D5. A dedicated upgrade agent runs the routine**; Claude (Xiaoman's mentor) does not. The owner approves the
  switch of the live profile.
- **D6. Shrink the coupling over time**: export or replace the `ContextMeter` read; move `persistence.js` to DSH's
  session-record API once it is no longer experimental (alpha.2 adds it).
- **D7. A requirements ICD between DSH and Asuna** (owner, 2026-11-04). Asuna states what it needs from DSH as
  requirements, not code: the code interface may change, the requirements stay stable and are agreed by both
  sides. Big sis writes the ICD and its tests. The tests run against DSH alone (a DSH tag plus the fork's patches,
  no Asuna checkout, no live profile), so the DSH upgrade agent can test and verify a new DSH version on its own.
  Asuna then picks the new version up with its own code changes; an interface change is allowed while the ICD
  holds, and big sis takes it without a broad compatibility test.
- **D8. Migrations are manual and prompt** (owner, 2026-11-04). There is no automated reminder: when the owner hears
  of a new DSH version, he takes it up with the DSH upgrade agent. Delaying a migration slowly builds technical
  debt, so it is taken up as soon as time and bandwidth allow.
- **D9. No waiting period; the source tag is the guard** (owner, 2026-11-04). A version is taken once its `dsh-v*`
  tag exists on `upstream`, however new. A version published only on npm, without the tag, waits.

### Decision update (2026-11-04)

The owner's words: "Merge with RC5. Test the 0.2.2 compatibility. If we don't have clear boundary between DSH and
Asuna, then you need to message Big Sis Session (the master agent) to produce the clear ICD to make the future
migration easier. The intention is for Asuna project to expose a clear 'What the project needs, from requirement
perspective, not coding'. The code interface can change, but requirement should be consistent, and agreed between
up and downstream dependencies. The ICD should also allow the DSH migration agent to independently test and verify,
without relying on Asuna to cooperate. The Asuna project should then pickup the change with code changes (interface
change is allowed, as long as the ICD is clear, and Big Sis can pickup without excessive compatibility test. Ditch
the 7 day rule. And note down: delaying the compatibility migration will slowly building up technical debt." On
when: "When I remember to pick this up. This is manual work. I don't have automated workflow as the reminder." The
owner chose to keep the source-tag guard (D9) and that big sis writes the ICD's tests too (D7).

The DSH upgrade agent's survey on that day (upstream had `dsh-v0.2.1-rc.5` and `dsh-v0.2.2-alpha.3`):

- **0.2.1-rc.5** (8 fixes after rc.3): the three fork commits cherry-pick cleanly and the patched packages' tests
  pass (1,149). The rc.4 reasoning-body slot change does not reach `client.js`. Asuna moves from rc.2, so the items
  of the pending rc.3 note (entry customization, its three checks) still apply.
- **0.2.2-alpha.3** (1,910 commits): the `ui-chat` commit conflicts (upstream reworked the chat view's injected
  props); Schedule's Session-bound `create`/`list`/`update`/`delete` and timing selectors are replaced by one
  Host-wide `edit` API with typed timing, which `schedule.js`, `schedule.py` and `role_tools.py` use; the Schedule
  store moves to v2 on its first write and a v1 binary refuses it afterwards, so step 7's rollback needs a backup of
  that store. The coupling table above lists files and APIs, not requirements: that is the gap D7 closes.

## The routine (one version)

1. **Pick the tag**: the newest `dsh-v*` tag on `upstream` (D9). Read its release notes for breaking changes; check
   the ICD's requirements (D7) against them, and grep Asuna for each.
2. **Rebase the patch**: `git checkout -b asuna/<version> <tag>` then cherry-pick the previous `asuna/*` branch's
   patch commits; resolve conflicts commit by commit; run the patched packages' own tests (`ui-chat`,
   `ui-renderer`); push the branch to `origin`.
3. **Build the patched packages from the branch**: `tools/build_dsh_inline.mjs` (today it applies the diff file to a
   pinned commit; on the first run, change it to build from the fork branch and retire the diff file).
4. **Bump the pins** everywhere in the table above to the new version, and regenerate `package-lock.json`.
5. **Check**: `npm run test:native`, the Python suite (`.venv/Scripts/python -m pytest -q`),
   `tools/probe_plugin_install.mjs`, `tools/probe_fresh_profile.mjs`; then start the isolated demo profile (its own
   database, synthetic inference) and review the real Web page in a browser: the action brain shown inside the main
   chat, both context meters, the Asuna settings card (routes and efforts), the schedule session.
6. **Report** to the owner: the tag, the release notes that touch Asuna, conflicts and how they were resolved, the
   check results. Commit on main only after the owner says yes; the live profile switches at the next restart.
7. **Rollback**: revert that commit on main and restart (the launcher reinstalls the packages the checkout names).

## Consequences

- The first run (to 0.2.1-alpha.2) is the largest: pi-ai moves to 1.0, and four of the five patched files changed
  upstream; estimated one to two days. Later runs should take hours.
- Live behavior the routine must watch: DSH's in-conversation system-prompt updates (alpha.1) touch how Asuna's
  turn context reaches the model and its prompt caching; check against real traffic after the switch.

## First run (0.2.1-alpha.2, 2026-10-11)

The owner chose alpha.2 for the first run, one day after its release, overriding D2 once. What the next run needs:

- Work in a fresh worktree at the main checkout's `.runtime/wt-<name>` and remove it when done: the live Host runs
  from the main checkout's `node_modules`. The DSH fork clone stays as the inline build source.
  The worktree needs its own `uv sync`, a copy of `config/local.json` with `dsh_home` inside the worktree, and
  full control of its `.runtime` for the owner's account (DSH's Windows sandbox); without them pytest fails.
- In the DSH checkout, pnpm comes through `corepack`; DSH's pre-push hook runs its full typecheck and needs `pnpm`
  on PATH. Folders of packages that upstream removed keep their `node_modules` and break `tsdown`; delete them.
- alpha.2 moved Chat rows into the `conversation.chat.flow` slot. The patch now renders fragments through it,
  ungrouped and without Turn-process folding (a Turn's process group spans several of Asuna's work ranges).
- alpha.2 replaced `subagents.start()` with activations whose local children DSH composes itself; her tasks are now
  the worker's own catalogued children.
- Review: `tools/fixtures/inline_brains.mjs` wrapped as a stand-in `@asuna/cognition-core` package (index.js
  re-exports the fixture, client.js is the real client) in a profile with only the two patched UI packages, real
  model providers disabled and `agent-default-model` set to `inline-fixture/synthetic-one`; then `dual-flow`.
  The settings card is checked in the fresh-profile probe's home. The fixture has no context window, so the
  brain meters cannot be seen there.
- Before switching, rehearse one start against a copy of the live DSH home (another port, synthetic models).
  A fresh profile missed a startup race: alpha.2's Web ships its own Schedule service, which can still be starting
  when the worker looks for it, and the first live start mounted a second one and failed (fixed on main 92e263f1).
- npm 11 runs a dependency's install scripts only when `allowScripts` in the root `package.json` names it. It
  lists node-pty and koffi (native builds or prebuilds), the spawn-helper chmod of `dsh-subprocess-local` (it
  matters on Linux and in Docker) and protobufjs; a DSH alpha that adds an install script shows up as an
  `allow-scripts` warning in `npm ci`, to approve or deny there.

## Second run (0.2.1-rc.1, 2026-10-17)

The owner asked for rc.1 the same evening and, after the rehearsal incident below, to switch the live profile
without a second rehearsal and watch her closely that night. Live since 20:56 NZDT; her smoke tests passed (recall,
plans, a timed wake, pictures, notes, the action brain with web search, report paging) and a real group job got only
the skills that declare `group` (ADR-078). What the next run needs:

- rc.1's `dsh-session-persistence-jsonl` exports only `{Config, JsonlCompressionSchema, apply, name}`, no class to
  extend: `persistence.js` mounts it in an isolated `sessionPersistence` scope and delegates to it. Old compaction
  rows and session logs stay readable.
- The client conversation bundle imports `zod`; the stages test's module table resolves it from
  `dsh-client-ui-conversation`.
- DSH's plugin compatibility check refuses a package whose `@deepseek-ai/dsh*` peers name the old version, so every
  pin moves in one change; `tests/test_versions.py` lists the one that was missed (manifests, `source.json`, the
  current references). ADR-010's line that `engines.dsh` is only declared is stale: since alpha.3 DSH reads it for
  compatibility. Asuna declares none; the refusal it met came from the peers.
- `dsh plugin add` needs `pnpm`; the launcher and `setup_native_profile.py` give the DSH child a corepack shim, a
  hand-run command needs one on PATH. The probes need the persona and channel packages packed
  (`pack_plugins.py --persona … --channel …`); a fresh DSH home inside the checkout is refused, so it goes outside.
  The inline review profile must not list the real core among its bundles.
- **Rehearsal incident.** The rehearsal ran `asuna-launch.mjs` from the worktree, whose `.venv` was a junction to the
  main checkout's: the editable install imports `asuna` from main, so `setup_native_profile.py` (via
  `asuna.config.ROOT`) acted on the LIVE profile: pnpm pruned 11 packages, `cordis.patch.yml` and `launch.json` were
  rewritten to point at the worktree. They were restored from a copy taken before; the Host kept running. The
  first run's note already said the worktree needs its own `uv sync`; also check that
  `python -c "import asuna.config as c; print(c.ROOT)"` prints the worktree, and copy the live `cordis.patch.yml`
  and `launch.json` aside before any rehearsal.
- Never `npm ci` in the main checkout while the Host runs: a loaded `koffi.node` is locked, npm stops halfway and
  leaves `node_modules` half deleted. Stop the Host first (the switch is a restart anyway), then `npm ci`.
- Packed tarballs the old profile named are pruned only at the next pack; after the switch, prune them once
  (`pack_plugins.prune`) and remove the worktree, the fork clone and the probe homes.

## Third run (0.2.1-rc.2, 2026-10-18)

The owner asked for rc.2, one day old, and to switch directly without a rehearsal (a small change). The DSH
upgrade session rebased the two patches onto `dsh-v0.2.1-rc.2` cleanly (fork `asuna/0.2.1-rc.2`, 5713aab7); rc.1→rc.2
adds DeepSeek's Search and Fetch APIs behind a settings switch, off by default. Asuna changed only its pins.
- Clone the fork with `core.longpaths=true` on Windows (a test fixture path is too long otherwise).
- `uv` lives in the main checkout's `.venv`; a worktree's own `uv sync` does not install it, so `test_lock_files`
  skips there unless that `Scripts` folder is on PATH.
- `pyproject.toml` and the worker's bundled `pyproject.toml` named `0.1.0`; both now follow Asuna's version, and
  `tests/test_versions.py` checks the first.

## Fourth run (0.2.2-alpha.3, 2026-11-04)

The owner's plan (2026-11-04, decision update above): two landings, skipping rc.5. First, Asuna owns the LAN policy
for public-only tasks on rc.2 (ADR-116 §7, installed 16:30, `f080c38c`), because 0.2.2 dropped DSH's fetch address
check (upstream `2f01ad549c`). Then rc.2 to 0.2.2-alpha.3 in one switch. rc.3's entry-customization menus are disabled
in her profile (owner).
- Beyond the DSH agent's pickup list (from its ICD run, D7), 0.2.2 changed three things Asuna uses: the system prompt's
  assemble no longer carries tools, so her role tools register with `tools.register(def, {when})` and stage admission
  moved to `admit()` (an ICD tools requirement is still to be written); `sessions.prepare` is read-only until announced,
  so cold conversations are written through `Session.create(id, prepared.snapshotEvents(), prepared.header,
  prepared.inheritedEventCount)`; services gained an async `Service.init`, so test harnesses start through
  `ctx.plugin(AgentLoop)`. A fourth surfaced only on the live system: **a turn's model is resolved before the
  `agent/pre-step` hooks run**, so an agent without a provider and model ends every turn in an error even when a
  pre-step hook would have handled it.
- Rehearsal on copies (all 1,910 session logs through 0.2.2's own reader, 0 refused; the schedule store v1 to v2 kept
  her 28 plans) passed, but it counted the scheduler's dispatch rows, not the worker's `schedule.dispatched` audit, and
  so missed the fourth change: from the switch until 22:49 every scheduler turn ended "has no provider/model" and no
  plan fired. Fixed with `1ae2df95` (the scheduler agent carries the character brain's route and never calls it; a
  test runs a real scheduler turn); the firings that went stale meanwhile were skipped (`schedule.stale_skipped`).
  Lesson: verify a path at its consumer, not at an intermediate log.
- Switch 2026-11-04 21:08:56 to 21:10:40, one restart, no fallback; main `d8b9b795`. The suite runs in a worktree with
  0.2.2's own `node_modules`, and the main checkout's `node_modules` is reinstalled only while the Host is stopped.
- Rollback: restore the backups and `git revert -m 1` the switch. rc.2 and 0.2.2 share the 62 event types and format
  4, so rc.2 reads 0.2.2's logs; only `schedule.json` needs its v1 copy. Backups: `.runtime/private/dsh-022-switch-1104/`
  (774 KB: schedule v1, activation, launch and inline manifests, profile patch, package and lock, SHA256SUMS), deleted
  once she runs clean.
- Her checks after the switch: her package matches main file for file; 28 plans active; her two fetch checks on
  11-05 (ADR-116 progress).

## Fifth run (0.2.3-alpha.3, 2026-11-30)

The owner's words (11-30): "Yes I didn't realize her software stack doesn't support Node 26 after the upgrade. So I
want you to 1. Update her existing stack to Node 26, verify she is up then. 2. Update the DSH to the pinned version
from 0.2.3." The DSH upgrade session's pickup list of the same day is the starting map; rows it did not have are
marked *(found here)*. Fork branch `asuna/0.2.3-alpha.3` at `daea04084f31`: the previous branch's patches, the ICD,
and ui-chat's main variant passing `inspectRequest`. The pin is `66866084ca25`, the ICD commit (T2) the DSH session
pushed on it.

### Node 26 (step 1, done 13:54)

The machine moved to Node 26.13.1, and Node 25 and later no longer ship corepack (0.36.0 installed with npm, 13:28);
her Host was down. Her stack as installed ran on Node 26 without a change: DSH 0.2.2-alpha.3 declares
`node >=24.9.0`; node-pty 1.2.0-beta.15 and koffi 3.1.1 load and run; `pnpm` is on PATH from the npm-installed
corepack (11.28.5, resolved offline), which the launcher looks for before corepack next to `node.exe`, and DSH's plugin
manager runs it through execa (PATHEXT, so `pnpm.cmd`). Started through Explorer at 13:53:41, back 13:54:41
(`restart-20261130005342`): the same packages, all five selections ACTIVE, worker and adapter up, her line answers,
no error in host.log. What in the repository still assumed Node 24 is rows N1 and N2.

### Map

| Row | What | Where | Checked by |
|---|---|---|---|
| N1 | corepack is looked for next to `node.exe` only, where Node 24 and earlier keep it; from 25 it is an npm global on PATH. Find it on PATH too; with neither pnpm nor corepack, say so in the log | `tools/asuna-launch.mjs` `packageManagerEnv`, `tools/setup_native_profile.py` `with_pnpm`, `launch.test.js` | test; one call on Node 26 with pnpm off PATH |
| N2 *(found here)* | PowerShell resolves `corepack` to npm's `corepack.ps1`, which the execution policy refuses: the inline build failed at its first step | `tools/build_dsh_inline.mjs`: `corepack.cmd` on Windows, as `npm.cmd` already is | the build from `daea04084f31` |
| P1 | Pins: nine `package.json`, `source.json`, a regenerated `package-lock.json`, the version the docs name. *(found here)* cordis `~4.2.0-alpha.2`, its loader `~1.2.0-alpha.2`, schemastery `~3.20.0-alpha.2`: the old ranges refuse 0.2.3 | | `npm install` |
| N3 *(found here)* | Node 26's recursive `fs.readdir` enters a junction on Windows: a failed command's temporary-folder sentence counted the files it pointed at | `floor.js` | the publication test (failed on Node 26) |
| P2 | The three inline packages from `66866084ca25` | `.runtime/adr008/packages/` | built |
| P3 *(found here)* | 0.2.3 removes DSH's Exa provider (upstream `3859913c68`), and the 0.2.2 package pins 0.2.2 peers. Her order is searxng, exa, deepseek-official. Owner 11-30: carry Exa in Asuna, DSH 0.2.2's provider as an `exa` backend of `search.js`, the same requests and key | `search.js`, its test | test against a local server; her first real search after the switch |
| B1 | INS-4: the base config no longer sets `web.searchProvider`; her profile sets `asuna-search` | her profile | kept, no change |
| B2 | `dsh-tool-executor-native` is `dsh-tool-registry-native` (`setExecutor` is `setRoot`) | six tests: carry, errand, native-loop, navigation, stage-order, stages | suite |
| B3 | The DeepSeek adapter starts only after `dsh-deepseek-auth` | what mounts `dsh-llm-deepseek-api-key` alone | suite |
| B4 | `ContextMeter` takes `Portal`; `client.js` renders it with `{useProjection, t}` only | `client.js` | staging: a click on the action meter |
| B5 *(found here)* | 0.2.3 records every system section's order in `system/message`: her role section carries its `order`, or the record is refused | `index.js` `attachPreset` | suite; staging |
| W1 *(found here)* | 0.2.3 raised DSH's web search limit from 4 queries to 10; the action brain's `web_search` keeps Asuna's 4 (ADR-026) | `search.js` `WEB_SEARCH_QUERIES` | test |
| T1 | Her role tools under 0.2.3's step capture (below) | `index.js` `attachRole`, `admit`, `mismatch`, `startStage`; `steer.js`; `role_tools.standing` | tests; staging T1a, T1b |
| T2 | The ICD tools requirement (TL-7, per-Agent step tools) for T1, so the next upgrade catches a break there | fork `asuna-icd` | big sis wrote it, the DSH session committed it (`66866084ca25`); its TRN-3 idle case served the first T1 design only |
| S1 | Text shown only while a tool is callable goes in that tool's `guidance` | `fetch.js`, `search.js` | suite |
| S2 | The meter lookup walks two `parentElement`s; 0.2.3 wraps slot items (`display: contents`) | `client.js` `shippedContextMeter` | staging: both meters |
| S3 | React 19 is the client runtime: no removed API | `client.js` | read; staging |
| S4 | `sessions.retain` needs `facets: { conversation: true }` | `client.js` InlineWork | staging: an action turn inline |
| S5 | `parentAgent` is ignored by `agents.create` and resume: dropped | `index.js` | suite |
| S6 | `new LlmError` takes DSH's own codes only: `LlmError.fromFailure` for a passed-through one | `compaction.js` | suite |
| S7 | DeepSeek refusals arrive as `CONTENT_REFUSED`, not `MALFORMED_RESPONSE`: ADR-127's retry and `faults.py`'s words | `index.js` `retryBroken`, `faults.py` | suite |

### T1: her role tools under 0.2.3's step capture (owner's choices, 11-30)

0.2.3 captures a step's tools (`ToolStep.capture`, synchronous) before `system-prompt/assemble` and `agent/pre-step`,
and tools have no `when`. Her role tools waited in `when` for the worker's stage (`admit`), which now has no place
before the capture. Put to the owner: (1) the stage before the turn; (2) a fork hook before the capture, carried by
every later upgrade; (3) every role tool on every step, refused when called. Owner: (1).

(1) was built (`1df7865c0`, `181459cc4`): a Web message of hers was taken out of DSH's inbox inside its insertion and
handed to the worker, whose stage then started like any other. Staged on the real page, it failed T1c: DSH's chat
retires the echo of a cancelled insertion, so the owner's message vanished when sent and came back when her stage's
turn began. On her 0.2.2 records of the 14 days before (structure only), 956 Web turns waited from DSH's claim to
her stage's first request a median 2.4 s, p90 3.5 s, p99 60.5 s, at most 234.8 s (40 over 10 s, 10 over 60 s):
every message of his hidden that long. The turn the insertion woke also ran with no stage and resolved DSH's default
route (`MISSING_CREDENTIAL` on the staging profile). Put to the owner again with this; owner: standing tools.

Standing tools, as built (`180a1aebd`, `794d1f98b`):

- Her Web messages are claimed by DSH and admitted with their stage in the step's assembly, as in 0.2.2 (`admit`;
  ADR-127 S3's step-aside; `steer.js`).
- Each role Agent's tools are one `AgentToolRegistry` of its own. Its set stands: a stage the worker starts sets its
  own before its turn (`startStage`), and the set stays when the stage ends. A conversation opens on the tools it
  lists now (worker `role_tools_standing`, `role_tools.standing`: its `toolbox`, the list each of its turns is given
  until a setting changes).
- At home that set does not move: all 1,814 home turns of those 14 days had one 26-tool list (audit `turn.started`).
  A stage admitted with a list other than the one its first step offered gets its own from the next step, and
  `asuna/tools-differ` records what was offered beyond its list (`extra`) and what its list had that was not offered
  (`missing`); a call in that step to a tool outside its list meets the guard as any unlisted call does.
- A role Agent selects her character route when it is created or reopened, so no first step resolves DSH's default.
- No fork patch; no turn without her stage.

Staging (stub model, the demo profile, the real Web page):

- A first run tested the old installed package: the demo was started `--no-sync`, and the worktree has no `.venv`,
  so its launcher would not have installed anyway. The packages are installed with the main checkout's interpreter
  (`pack_plugins.py`, `setup_native_profile.py`) and the stub routes patched again (`stage_profile.mjs`).
- T1a, 16:09: the first Web message after a Host start showed at once and one turn answered it, her stage at step 1
  and the message once; but step 1 offered every registered role tool (37) against her stage's 25 and wrote
  `asuna/tools-differ` (12 extra: group, action and developer tools), step 2 offering the 25. Live that is a request
  on her long home conversation that misses the cache whenever the owner restarts her and writes first, and tools she
  should not see for a step: hence the opening on the conversation's own list (`794d1f98b`).
- T1a again, 16:14: shown at once, one turn, step 1 offered the stage's 25, no `tools-differ`, no tool change
  between its two steps.
- T1b, 16:17: a QQ line (`post.py`) opened a new group conversation; its first request offered the group's 19 tools
  with her stage at step 1, one turn.
- The schedule session lists her two automation tasks; no console error.
- S4, S2, B4 and the settings card, 18:01 to 18:05 (the demo's home does list `delegate`: its config's `chat` has a
  person and a workspace; the earlier note that it had none was wrong). Her turn thought, delegated and spoke; the
  action view showed inline under her words with the brief, "In progress", and on expanding, its live record; the
  action brain was held, then released: "Done · She has read it", its answer, "The action brain reported back", and
  her turn on the report. Both context meters showed, and a click on each opened its own breakdown (tool
  definitions about 2.7K and 4.7K tokens, messages about 0.5K and 5.3K: the stub reports no real usage, so both
  headers read 0%). The plugin's settings card read the business process ready,
  Mongo connected, her persona, the channel admission and both brains' routes. No console error.
- Seen, not T1's: the restart block's `loaded.edited` (a package installed from uncommitted edits) has no words in
  the intake table (`asuna/intake-unknown`).

### Rehearsal, landing, rollback

- Held (owner, 11-30 16:06): no landing before 18:00, and none until he says go; he is low on usage and will not have
  the install run into trouble without big sis there. The branch is otherwise ready to land from `794d1f98b`.
- The owner's go came at 17:59. Staged then (above), then an independent review of the branch.
- The suite runs on the landing merge with the branch's own `node_modules` (`suite_at.sh`, `SUITE_NODE_MODULES`):
  the main checkout's are 0.2.2 until the switch. land.py cites that run (`--suite-skip`).
- land.py's `--between`, while she is stopped, in the main checkout: back up (`switch_backup.py`: the profile's
  package and lock files, `cordis.patch.yml`, activation and launch records, `schedule.json`, the inline manifest and
  its three 0.2.2 tarballs, with SHA256SUMS, to `.runtime/private/dsh-023-switch-1130/`), `npm ci`, then
  `build_dsh_inline.mjs` from the fork checkout at the pin. The launcher's sync at start packs and installs.
- Suite on the merge `59799fb61` with 0.2.3's `node_modules`: Python 1322 passed, JS 359 passed, 0 skipped, 0
  unchecked.
- Independent review (a fresh agent, the diff and the fork at the pin): nothing blocks; every spec row checked
  against DSH's source. Not fixed before the landing, each a follow-up of this ADR, closed by a fix with a test or a
  reason it needs none:
  - R1: a Stop between a step's assembly and its pre-step leaves `state.admitted` set; the next turn's first assembly
    then offers that stale stage's tools and writes a false `tools-differ` (the stale notice is older than T1).
  - R2: a stage can find a role Agent in the registry before `attachRole` gave it tools: its first step then offers
    the standing set, unrecorded. The same list at home today.
  - R3: `startStage`'s hold-back puts a stage `resume()` already took at the queue's end and records its wait twice.
  - R4: `attachRole` selects the route on every open, so a reopened session whose recorded selection differs writes
    `model/selection` and `asuna/route` (a group session twice: base effort, then its stage's). Select only when
    `agent.model.current()` is unset, if every stage selects its own.
  - R5: the worker's `role_tools_standing` has no Python test; if it raises, that conversation cannot open.
- R1 to R5 settled 2026-12-02 (one landing; tests in `packages/cognition-core/test/stage-order.test.js`, each failing
  on the code before it, and `tests/test_adr135_switches.py`):
  - R1 fixed: a conversation that goes idle drops the stage its last step admitted (`state.admitted`), which only
    that step's pre-step may use.
  - R2 fixed, wider than found: DSH lists an Agent before its creation listeners run, one at a time, so a stage could
    meet her Agent while a listener before role.js's was still running. Its tools were then never set, and role.js
    put the standing set over them afterwards, with nothing recorded (staged: a listener taking 50 ms ahead of
    role.js's). `attachRole` is now once per Agent and returns the same wait to every caller; a character stage's
    `openAgent` and every step's assembly on her lane wait for it.
  - R3 fixed: a stage `resume()` took and finds the conversation busy again goes back to the front of the queue, its
    wait recorded once (`holdBack(..., again)`).
  - R4 not changed, for this reason: selecting her route when a conversation opens is what lets the first step of
    her next Web turn take a route changed in the settings (a Web turn has no stage before that step). Selecting
    only when none is set would put that step on the old route, to save one or two events per open.
  - R5: a test that `role_tools.standing` is the list her conversation's turns are given (a group, with her switch,
    and home). No code change.
  - Landed 2026-12-02 10:40 (`b99001fc2`); her start on it died of the heap limit and it was reverted
    (`6975c8912`). The heap, not R1-R5, was the cause (ADR-122 §1: their diff reads no data; her Host was already at
    3.7-3.9 GB of 4.1); ADR-122 brought it to 630-650 MB and kept the 8 GB limit. Landed again 2026-12-05.
- Rollback: stop, `git revert -m 1` the landing merge, restore the backup's files (the inline manifest and tarballs
  to `.runtime/adr008/packages/`), `npm ci`, start.
- Landed 2026-11-30: main `63d59dc73`; she started 18:39:44 on rung 0 (DSH 0.2.3-alpha.3, inline 0.2.3-alpha.3
  asuna.1, every shipped file equal to the commit). She was down from 18:27:23, by two faults of the landing, not
  of the branch: land.py's prepared start borrowed main's 0.2.2 `node_modules` (stopped safely; land.py now takes
  `--node-modules`), then `--between` failed twice (Git Bash rewrote its `C:/` paths; from PowerShell, land.py's bare
  `bash` was WSL's and installed Linux `node_modules`). Rung 0 refused to pack without the matching inline build, and
  rung 1 ran the installed 0.2.2 plugins, which DSH 0.2.3 disabled. Fixed by hand: stop, Windows `npm ci`,
  `build_dsh_inline.mjs`, start. land.py now calls Git's bash by its path. Next upgrade: rehearse the `--between` on
  the demo profile first.
- Her first turn on it, 18:44, at home: three steps, 151k input of which 79% cached (the first request after the
  switch misses part of the cache), no fault.
- T2's TRN-3 idle case is now unused: the DSH session reverts it in the fork's ICD at its next run (not woken for
  it); the code at the pin does not depend on it.
  Her sessions are `session.v4.jsonl.zstd` already, so 0.2.3 changes no session format; the schedule store is backed
  up before the switch with the rest.
- Her persona package's `package.json` pins change her package: she is told before the landing. land.py's `--between`
  reinstalls the main checkout's `node_modules` while she is stopped.

## Sixth run (0.3.0-rc.1, 2026-12-14)

The owner's words (12-14): "Upgrade to DSH 0.3.0rc1 once you, and Xiaoman is free. I want you to look into upgrading
the DSH. Make sure all compatibilities are checked. If there is new ICD needed to be updated, please work with the
upgrade worker agent to update the ICD from both sides. This is not a small update so please be very careful."

The DSH session's report of 12-14 is the starting map (B1 to B6): fork branch `asuna/0.3.0-rc.1` at `35180287aedd`,
the tag `dsh-v0.3.0-rc.1` (1,502 commits after 0.2.3-alpha.3) plus the 15 fork commits and 3 new ones; the ICD's
75 specs pass on it; the session format stays v4 and every persisted change between the tags is additive, so
0.2.3-alpha.3 reads what 0.3.0 writes. Then every one of the 47 upgrade guides between the tags
(`docs/upgrade-guide/v0.2.3-alpha.3`, `v0.2.3-alpha.4`, `v0.3.0-alpha.1` in the fork) was read against Asuna's code
(a read-only survey; the two claims that decide a design checked in DSH's source here). Rows it found are marked
*(found here)*. Every DSH package Asuna pins exists at 0.3.0-rc.1; none was renamed or removed.

### Map

| Row | What | Where | Checked by |
|---|---|---|---|
| P1 | Pins to `0.3.0-rc.1` (nine `package.json`, `source.json`, the lock, the docs); peers `dsh-session-store` (and `dsh-session`, already imported but never declared) | | `npm install` (done) |
| P2 | The inline packages from the new branch, now four: the projection cache joins them (B3). **Owner 12-14: the patched packages are required**; the core refuses to start without `writeData` (`DSH_PATCHES_NOT_INSTALLED`) and packing refuses without a current build, since without the cache a conversation written cold keeps a stale sidebar row | `build_dsh_inline.mjs`, `index.js` `apply`, `pack_plugins.py`; the references | built at `1d97b05ce661` (the pin); staging: the core starts on the profile's copy |
| B1 | `Session`, `SessionStore`, `foldSurface` come from `dsh-session-store`; `deriveEventMessage`, `isSurfaceEligibleType` stay in `dsh-session` | `navigation.js`, `window-seed.js`, 10 tests, 3 probes | suite (done) |
| B1t *(found here)* | Every harness that mounts DSH by hand needs a `sessionData` provider (`PersistedSessionDataService`, in memory without persistence); `AgentLoop` refuses an `agents` option | 11 tests, 2 probes | suite (done) |
| B2 | A new seeded conversation is created by `sessionData.create` (which creates its stored log when persistence is mounted) and `Session.fromData(data, {mode: 'create'})`; `Session.create` and `sessions.prepare(id, …)` are gone | `navigation.js` `organizeNativeWorkspaces`; `pairing.test.js` (`sessions.create`), `compaction.test.js` (`Session.create`) | suite; staging: a new conversation appears titled and loads |
| B3 | The cold checkpoint: `coldSnapshot`/`cachedSnapshot` are gone. The ICD's recipe restores a Session, which appends `session/end-seed` unless the log ends in one (session-store `index.ts:279`): every cold write of a channel line would add a marker to her log. The sidebar reads only the checkpoint, never the log's tail (the DSH session). The fork adds `sessionProjectionCache.writeData(data)` (`c7fab3c3dd`, SES-4): after the handle closes, `writeData(await sessionData.open(id, {mode: 'read'}))`; a new conversation's create uses it too. The suite runs on released DSH, where `test/dsh-start.js` stands in the fork's method | `navigation.js` `checkpointCold` (cold channel lines, titles, `appendCold` from `children.js`, `collab.js`); `api.js:110` | suite; staging: a cold channel line, the sidebar without reload, the log unchanged but for the line |
| W1 *(found here)* | The window seed's check builds an unstored Session from events: now `ArraySessionData(log, ctx.sessionData)` and `Session.fromData`; it reads the private `surface.projections` (now `ctx.sessions.messageProjections`) | `window-seed.js:57`, `:130`; callers in `index.js` | `rotate.test.js`, `errand.test.js` |
| W2 *(found here)* | The read-back of a window seed reads with the raw handle; `sessionData.open(id, {mode: 'read'})` runs DSH's own load check | `window-seed.js` `readsBack` | test |
| B6 | Invalid tool arguments fail `INVALID_TOOL_ARGUMENTS` on the DeepSeek Messages route too (pi-ai already did), and DSH retries them up to 5 times; Asuna's broken-step retry and her fault words know `MALFORMED_RESPONSE`/`CONTENT_REFUSED` only. Asuna's listener hears this code once, after DSH's last retry, and `next()` then says stop (LLM-4) | `faults.py` `CAUSES` names it as `MALFORMED_RESPONSE` (in her records since October: 32 `MALFORMED_RESPONSE`, no `INVALID_TOOL_ARGUMENTS`). `BROKEN` stays: DSH's default policy retries this code up to 5 times with backoff (as it did on pi-ai routes at the old pin), where Asuna's R1 asked once | suite; her first such fault after the switch |
| D1 *(found here)* | `sessionProjections.stateOf(session, 'agentPreset')` is deprecated (warns once): `agentPresets.presetForSession(session)` | `roots.js:154`, `roots.test.js` | suite |
| U1 *(found here)* | Message feedback now needs a live Session: listing a stored conversation's feedback (hovering a rating control) resumes it, and it stays loaded until the Host exits, holding its writer | DSH's web bundle (`message-feedback`, `ui-message-feedback`); her profile. **Owner 12-14: switched off in her profile** (`setup_native_profile.py`) | staging: no rating control, the page loads |
| U2 *(found here)* | Every Web profile now has Settings → General → Import DeepSeek chats | her profile | staging |
| U3 *(found here)* | An older session with no preset in its header gets `agent-preset/selected` appended before its first turn | her older conversations | staging |
| U4 | The working-directory line is a plugin of its own; her scoped empty shadow still keeps it out (ICD TL-1 runs against the real plugin) | `contexts.js` | staging: no working directory in a character request |
| U5 *(found here)* | The meter lookup reads a hashed CSS class (`client.js:557`); the component is unchanged between the tags, the hash not checked | `client.js` | staging: both meters |
| D2 | References naming 0.2.3-alpha.3, `coldSnapshot`, `cachedSnapshot`, the BROKEN set (`DSH_API.md`), and the patched packages as optional | docs | read |
| P3 *(found in staging)* | DSH's base bundle mounts the projection cache from the installation, so the profile's patched copy never ran: the first staged start refused (`DSH_PATCHES_NOT_INSTALLED`). DSH's loader resolves a plugin name in one project scope, the installation first (`cordis-plugin-loader` `resolve.ts`, `dsh-app-boot` `resolveBundleDir`), so even a row in the core's bundle naming the package loaded the released copy (second staged start). The core's own import of a peer resolves in the profile, as her compaction engine's has all along (her turn-end compaction runs on the patched engine). So the core's bundle disables `session-projection-cache` and mounts `asuna-session-projection-cache` from `@asuna/cognition-core/projection-cache`, a module re-exporting the cache (DSH's settings). No DSH package imports the cache module at runtime, only its type, so the two copies do not meet | `cordis.patch.yml`, `src/projection-cache.js`, the core's `exports` | staging: the core starts |
| P4 *(found in staging)* | The core reaches `ctx.sessionData` but did not declare it: a real Host refused it and her worker did not start ("cannot get property \"sessionData\" without inject"); the suite's hand-built contexts allow it | `index.js` `inject`; `unload.test.js` checks every service the core's modules reach is declared | test; staging: the worker starts |
| P5 *(found preparing the landing)* | The landing's prepared-start check packs the commit in a fresh worktree, which holds no patched build, so packing refused | `tools/check_prepared_start.py` takes a build of the pinned commit from the lending checkout or the one whose `node_modules` it lends | run as the landing runs it: PASS |
| R1 *(found in review)* | A log ending in an unfinished turn (a Host stopped mid-turn) is read with the turn's closing events in memory only (`dsh-session-data-persisted` `openRead`); a checkpoint from it stands past the stored log, and once a real event takes that position the row is accepted and the events after it never reach the sidebar (`restoreFromCheckpoint` accepts a row whose seq is not past the end). `checkpointCold` skips data whose `persistedEventCount` is not its `seq`: the conversation's resume closes the turn and checkpoints it. The fork's `writeData` refuses such data (`8e74fb1c60`, SES-4 spec at `1d97b05ce6`, ICD 85/85); the skip keeps Asuna from meeting the refusal. Writing the cold line through write-mode data instead would close her interrupted turn in the log, which her resume reads as unfinished, so it is not done | `navigation.js` `checkpointCold` | `navigation.test.js`: no row past the stored log after a line written into an unfinished turn (fails without the fix) |
| R2 *(found in review)* | Her core publications keep the exports the locked `cordis.patch.yml` names; `./projection-cache` is one now | `floor.js` | read |
| R3 *(review's cost note, measured)* | Each cold checkpoint reads the log again: on a copy of her largest active log (56,588 events, 36 MB compressed) the first raw read took ~0.5 s (as on 0.2.3), the read open after it 40-47 ms (DSH's persistence keeps the log just read). About 45 ms per cold write, at most ~1 s at a start over her 22 active logs | | measured |
| F1 *(found here)* | A fork's copied history reaches persistence through `create`'s `parentSource.events`, never through append, so Asuna's events in it were written unmarked (R6) | `persistence.js` `AsunaPersistence.create` | `persistence.test.js` |
| S | Rehearse the switch, `--between` included, on the demo profile before her landing (fifth run's lesson) | | staging |

### ICD (both sides, with the DSH session)

Requirements Asuna depends on that no spec covers, or that a spec states wrongly; the requirement text is Asuna's,
the specs and bindings the DSH session's:

- R0 (SES-1/SES-3): a plugin can create a new conversation cold, seeded with a list of events and with its metadata,
  and it loads normally in DSH (the DSH session found no spec creates one).
- R1 (SES-4): after a cold write, a plugin can write the session's projection checkpoint without appending anything
  to its log.
- R2 (replaces SES-10's stale `buildForkSeed`): a plugin can build an unstored session from a list of events with the
  store's message interpreters, and read its request header and folded surface messages.
- R3: a plugin can check, without loading a session, that DSH reads it back with the check a resume applies.
- R4 (LLM-4): a model answer that could not be read (a broken stream, invalid tool arguments) and a provider's content
  refusal each carry a stable code the plugin tells apart, and the plugin sees DSH's own retry decision for them.
- R5: a session created with a preset in its metadata counts as having that preset recorded.
- R6 (SES-5): every write DSH makes to a session, fork creation included, passes through the mounted persistence's
  append, where Asuna marks its own events ignorable (a gap already at the old pin).
- R7: looking at a stored conversation in the Web UI does not resume its agent or take its writer (U1 breaks it).

Bound by the DSH session on `asuna/0.3.0-rc.1` at `688caf23a378` (rows and specs; ICD 83/83, the patched packages
with the cache's own tests 1,637/1,637): SES-12 (R0), SES-4 (R1, with the fork's `writeData`), SES-10 (R2), SES-13
(R3), LLM-4 (R4), SES-14 (R5), SES-5 (R6). Two of Asuna's wordings did not hold and were rewritten there:

- R4: Asuna does not see DSH's decision for each failure. With DSH's retry mounted, an Agent-scoped listener hears
  `INVALID_TOOL_ARGUMENTS` once, after DSH's last retry; `MALFORMED_RESPONSE` and `CONTENT_REFUSED` reach it on the
  first failure, and DSH retries neither. Asuna keeps its own retry for those two (B6).
- R6: DSH never appends a fork's copied history; it hands it to `sessionPersistence.create(header, {parentSource:
  {events}})`. The row says every stored event passes through the mounted persistence service, by append, the
  backend's `session/event`, or create's `parentSource.events`; Asuna marks the third too (F1).

R7: DSH's `messageFeedback/list` always resolves a live Session. The owner's choice (U1, ratings off in her profile)
is a composition, bound as UI-12 (a composition condition) at `2f4a050faa52`, with LLM-4's rewording; INS-4 checks
every row her profile disables. The pin is `1d97b05ce661` (R1 above).

### Landing

Staging on an isolated demo profile (`asuna-demo030`, stub models, synthetic data): data made on 0.2.3 (a local turn, a
group line), then the switch in the landing's order, then on 0.3.0: both conversations resume; a group line written
cold after a restart adds one event and no marker, and its sidebar row moves to "now" without a reload; no rating
control; the settings card ready; no working directory or local path in her request; no preset record appended to
the older conversations; the inline action view and both meters. Three defects were found there (P3, P4, and the
launcher's fallback below) and one preparing the landing (P5).

- The launcher's own fallback (a selection unconfirmed after two starts returns to the previous one) cannot undo a
  DSH switch: every earlier package pins 0.2.3-alpha.3, which 0.3.0 refuses to install. The way back is the whole
  switch: one revert commit of exactly the landing's range on main (her later commits stay), `npm ci`, and her
  previous patched packages, saved before the landing (`dsh030_backup.sh`, `dsh030_rollback.sh` in the coding agent's
  private tools). 0.2.3-alpha.3 reads what 0.3.0 writes (session format v4, additive changes; the DSH session).
- The patched packages are built before her stop (in the upgrade's worktree) and placed while she is stopped, with
  `npm ci`, so the stop does not include the build: the landing's step between stop and start is
  `npm ci && place_inline.py <upgrade worktree> <her checkout>`; her launcher then packs and installs at its start.
- The landing's suite and prepared start borrow the upgrade worktree's `node_modules` (`land.py --node-modules`).


### Landed (2026-12-14)

Landed at `7a4a6f6d580e` (fork pin `1d97b05ce661`), she free and the owner present: the landing's suite, integration,
prepared start and map passed; she was stopped, `npm ci` and the four patched packages placed, and her first start
ran at once (14:44, no fallback); every installed file matched the commit. Two hours of watching after it (owner's
ask): every turn that started ended, no warning or error in the Host log, no sidebar record past its log over 215
active conversations, the Host's memory flat. She checked her own side (the engine's version, her package's
contents, outbound delivery) and found it matching.

Compaction on 0.3.0, at the owner's ask, on the coding agent's agent line: DSH's own `compact` command, 128 items,
written on her character model at the conversation's level, its events and summary message shaped as the automatic
one three hours before on 0.2.3, and continuing from that one's summary. Her next turn ran from it, and she found
her plans, her journal and her open items intact. The first notice after it gave her recent thoughts in full (the
copies the compaction took were no longer counted as in view), so 0.3.0's surface leaves out what a compaction
shadows.

The staging worktree, its demo database and the upgrade's worktree are removed; the saved packages and
`dsh030_rollback.sh` went with the owner's acceptance of 0.4.0 (2026-12-31). This run is closed.

## Seventh run (0.4.0-rc.1, 2026-12-28)

The DSH session's handover of 12-28 is the starting map: fork branch `asuna/0.4.0-rc.1` at `0c4d9be7a6d8` (tag
`dsh-v0.4.0-rc.1`, `a27af8b2726e`), ICD 85/85. Then the 58 new upgrade guides between the tags were listed, and those
that can touch Asuna read against its code. Rows it found are marked *(found here)*.

### Map

| Row | What | Where | Checked by |
|---|---|---|---|
| P1 | Pins to `0.4.0-rc.1`, the lock, the references; peers cordis `~4.3.0`, loader `~1.3.0`, schemastery `~3.21.0` | the package files, `source.json` | `npm ci`; prepared start PASS |
| E1 | `agent/request-error` is gone; `agent/request-finish` is heard after every attempt, answered ones too. A listener that said retry to an answered one would have it sent again forever, so the three listeners are wrapped in `failedOnly` | `tiers.js`, `index.js`, `image-refusal.js` | `tiers.test.js`; staging: an unreadable answer asked once more, a good one never |
| E2 | A seeded conversation starts from its session data (`agents.createFromData`) | `index.js` `openAgent` (errand copies) | staging: an errand's copy |
| E3 | A fork's `parentSource.continuation` holds events too; they are marked like the rest | `persistence.js` | `persistence.test.js` |
| C1 | Turn-end compaction keeps the last turn only with `retainTail` | `compaction.js` forces it, so persona packages already published work as they are | `compaction.test.js`; staging: automatic and `/compact` |
| C2 *(found here)* | A summary that does not fit is retried with the oldest messages left out. For her that is forgetting without a word: off (`maxSummaryOmissions: 0`) | `compaction.js` | `compaction.test.js` |
| C3 *(found here)* | The trigger is now `min(window * ratio, window - headroom)`. Hers (0.80) and the action brain's (0.75) do not move; the summary preset used DSH's defaults and would have gone from 163,840 to 229,376 tokens, so its old point is written down | `compaction.js` `pressure`, `cordis.patch.yml` | computed on both formulas |
| S1 *(found here)* | Sessions can be deleted for good from the page. Her history is not deletable: the persistence says it cannot, and DSH then does not offer it | `persistence.js` | staging: no Delete in the menu |
| S2 *(found here)* | Search over conversations' contents indexes every stored one at each start, her thinking included: off | `setup_native_profile.py` | staging: search covers titles, and says so |
| S3 | Saved environments write a required event (`environment/change`) that 0.3.0 refuses, which would close the way back: off | `setup_native_profile.py` | staging: no such event in any log |
| S4 | Computer use is on by default: off, for the owner to choose | `setup_native_profile.py` | staging: nothing of it in her request |
| I1 *(found here)* | Pictures are shrunk to 2,000 px before a request unless the provider says otherwise. Of 2,839 stored ones 203 (7%) would be sent smaller than today (median 0.85 of the side, worst 0.24). A custom provider sets `requestImageMaxDimension` | `docs/MODELS.md`; a live setting | counted |
| U1 | The meters are coloured by their place in the composer's dock instead of a hashed class. The class did not change in this release; a wrong hash copied in during this upgrade left both grey on the staged page | `client.js` | staging: purple and blue |

The three switches (S2 to S4) are rows of `profile_patch`; her launcher runs that setup at its install and adds the rows
her profile lacks, so they arrive with the landing. I1 is a value in her own `llm-pi-ai` row and does not.

Unchanged by this release: when 高 fails in a job's first step, the repeated request stays on 高 (docs/MODELS.md), so a
refused job ends there. The page then reads "ran Low tier" for a job that had no low step.

### Staging

An isolated demo profile, a stub model, synthetic data, each switch in the landing's order with its own `npm ci`:

- **Made on 0.3.0-rc.1**: a chat with a hand-off and a compaction, a group line, the schedule session.
- **On 0.4.0-rc.1**: the chat opens whole and takes a new turn; a group line written cold adds one event and no marker;
  the action view and both meters; no local path, working directory or harness text in her requests; no console error.
- **Back on 0.3.0-rc.1**, with the patched packages, `workspace.json` and `schedule.json` saved before the switch: the
  chat 0.4.0 wrote to opens and takes a turn, and a group line is recorded.
- **Forward again**: a group turn, then an errand into that group. Its copy holds the group's last turn and the same 19
  tools, names its parent, all of Asuna's events in it are marked, and the group's own log did not grow.

Suites: 375 JavaScript and 1,331 Python tests pass; two Python tests need a `config/local.json`, which a worktree does
not have. Three clock tests had been failing on every checkout since 2026-12-23 (a fixed September date read against
the machine's clock); fixed in a commit of their own.

The integration tests ran on 2026-12-28 against the real database server: 133 passed (the landing changes no database
code, so its own gate leaves them out). Not seen in staging: a real model on 0.4.0.

### Landing

With the owner's word (2026-12-28) and her engine on for the check after it. While she is stopped: `dsh040_backup.sh` (her
patched packages and the two stores 0.4.0 rewrites as version 3), the landing with
`npm ci && place_inline.py <upgrade worktree> <her checkout>` between stop and start, and `requestImageMaxDimension` on
her two custom providers. The way back is `dsh040_rollback.sh`: the landing reverted in one commit, `npm ci`, the
saved packages and stores. Sidebar changes and DSH schedules made after the switch are not in the saved stores. The
new picture setting has not been tried on 0.3.0; take it out on the way back.

### Landed (2026-12-29)

Landed at `218f4937f9fb` (fork pin `0c4d9be7a6d8`), she free and told before: 1,343 Python and 375 JavaScript tests
passed on that commit with none skipped, prepared start and map passed. Her Host stopped between 16:15:49 (its last
sign of life) and 16:15:58, and was back at 16:17:07: 69 to 78 seconds, with `npm ci`, the saved copies and the picture
setting in it. The first start ran at once (no fallback), the 180 installed files matched the commit, and QQ connected
again by itself.

Seen on her real model in the minutes after:

- a QQ conversation compacted whole (summary, checkpoint, end) and two background summaries;
- a turn on the coding agent's line that thought, handed a job over and answered. Its first hand-off was refused for a
  title of 92 characters against our own limit of 80, and she shortened it;
- that job on her action brain: 102 steps in 19 minutes, three compactions on the way, no refused call, its report
  delivered;
- her page: the conversations and their workspaces, the hand-off card, both meters in their colours, 93% read from
  cache, no Delete in either menu, no console error.

The job was her own check of the install. She found the commit, the package ids, the pins, the three profile switches
and outbound delivery matching, and corrected the receipt she had been given: the stop has no single time in her
records, her package's README changed as well as its `package.json`, and permanent deletion has no switch in the
profile (it is refused in `persistence.js`, unlike the other three).

Computer use stays off; the owner takes it up in the next ADR (2026-12-29).

**Accepted by the owner 2026-12-31:** the saved packages and stores and `dsh040_rollback.sh` are deleted, and there is no way
back to 0.3.0 kept. The upgrade's worktree is removed. This run is closed.

Group names that begin with a broken character in the sidebar are older than this upgrade (first written 2026-10-05).

Found 2026-12-31, from the fifth run on: a preset row that names a patched package loads DSH's released copy, so her action
brain had run without the kept-tail fix since 0.2.3-alpha.3. P3 fixed the projection cache alone. ADR-114 §11 has the
cause, the fix and the check that fails on such a row. The three compactions in the job above were its sign, read as normal.
