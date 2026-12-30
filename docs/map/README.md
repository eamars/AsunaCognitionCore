# Project map

Read this before the code. It answers how the main things are done, in words, and points to where each one lives.
Below that, every module has one line, by area. Each area page gives a module's description and its public
functions, without code. Open the code once the map has told you where to look.

Names like `visibility.session_class` are a module and a function in `src/asuna`; JavaScript files are named with
their extension. The ADRs in [docs/development_plans](../development_plans/README.md) say why a thing was decided.

## How it is done

### How is home kept apart from public?

Every turn has a **class**, decided by the program from the conversation and the speaker:
`visibility.session_class`.
- **owner_private:** the owner's local chat, his private chats, and the trusted home lines (the agent lines and the
  peer line, whose channel kind declares `HOME`).
- **public:** everything else.

`visibility.place` refines this into four places: home, peer, group and dm.

- **What she reads follows the class.**
  - Memory recall searches only this conversation's scope, the shared `global-safe` scope and, at home, her
    owner-private scope (`retrieval.Retrieval.search`). A linked conversation adds its scope but never raises the
    class (`scene_links`).
  - Documents and persona sections are filtered the same way (`visibility.readable`, `render.readable_sections`), and
    a section tagged with places renders only there. What each (place, class) pair carries of her persona, voice,
    `self` and `core` is one function's (`carried.carried`), with its own identity budget (`carried.gate`).
  - `context.ContextBuilder` adds the home-only blocks only in owner_private turns: her mood's reasons, her questions,
    her places, errands and credentials.
- **What she can do follows the place.** Each conversation lists its tools by place (`role_tools.toolbox`): her
  settings, `restart` and her idea notebook only at home; `errand` only in the owner's own conversations; `visit`,
  `promote_memory` and `credential` only in the local chat.
- **What work may use follows its origin** (`access`): home, home from outside (work for someone outside she takes on
  at home) or outside, and a level per resource (files, commands, credentials, the owner's network, the disk, drawing,
  integrations, development, sends). `access.allowed` decides when a task is given its tools (`coordinator.Coordinator`)
  and at every call (`tasks.ToolBroker`); the owner's setting `access` changes rows. Every refusal by the table is
  recorded (`access.record`) and listed in her review at home (`guard.review`).
- **What crosses is always hers and always visible.**
  - A note she writes from one conversation to another (`notes`) arrives marked trusted when it comes from home and
    untrusted from outside. An untrusted one that opens a turn at home gives that turn the class of where it came
    from (`notes.outside_class`): it speaks at home and reads her own notebook and questions there, its notes and
    plans go as from outside, and what needs home's authority is refused.
  - A visit (she goes to a group) carries only the words she takes there (`places`). An errand (home sends her
    elsewhere) is a home turn speaking into another place (`errands`): it runs in its own copy of that conversation
    with home's authority, and only what she says there goes out; the request and what she read stay home. The
    conversation's next turn hears once that home sent her and what she said.
  - An untrusted note can open an errand only when it carries the owner's own line, checked by his account
    (`notes.owner_line`).
  - Public lines never reach home live. A home heartbeat sees, from outside, only her own delivered words and how
    the groups are going (`places.places_block`, `places.elsewhere`). What others said comes home only through her
    own review: her idea notebook and her night's promotion of a memory
    (`role_tools.RoleTools.tool_promote_memory`).
  - Files and pictures: outside, a conversation reads, lists and sends its own (`own_files`: made or received there,
    or sent or carried there, `shared_scopes`); home reads any and sends any (`own_files.send_refused`).
  - Files go to groups only, and only those her tasks registered (`outbound_files.offer`).
- **Her words** leave only through `speak`, every part checked before any of the call leaves
  (`role_tools.RoleTools.tool_speak`). At home, tool names are a normal topic.

Decided in ADR-009 §2, ADR-017 (the home and public boundary), ADR-018 (notes), ADR-032 (places), ADR-038 (tools by
place).

### How is QQ connected to DSH, and how do her words get back?

Two hops, each over a local HTTP API: NapCat ⇄ the QQ adapter ⇄ Asuna's channel server ⇄ her DSH session.

1. **NapCat → adapter.** The adapter is the napcat-qq package's integration
   ([qqadapter](../../packages/channels/napcat-qq/integration/qqadapter)). It runs under the worker as a managed
   service (`integration`, in DSH's sandbox) and keeps a forward WebSocket to NapCat (`onebot.py`: one `/event`
   connection, one `/api` connection).
   - An event is written to a disk spool first (`journal.py`), then checked against the allowlists and the group's
     member snapshot (`inbound.py`).
   - After a gap it reads the missed lines from QQ history (`catchup.py`).
2. **Adapter → Asuna.** It posts each line to the channel server on `127.0.0.1:8766` (`hostapi.py` →
   `POST /v1/channels/qq/events`), authenticated with the channel token and the route's key.
   - The server is `channels.ChannelServer`; `channels.Channels.receive` admits new groups and people
     (`channel_admission.admit`) and hands the line to the queue.
   - `ingress.persist_input` stores it, and the scene's queue takes it in order (`chat.Chat`).
   - A voice in the line is fetched by the adapter before the line is posted (`qqadapter/voice.py`: `get_record`,
     mp3) and posted to `POST /v1/channels/qq/voice`, where `voice.receive` has `voice.Transcriber` turn it into text
     on this machine within the request; the audio is never stored. The line then arrives with its voices settled
     (`voice.entries_for`) and is stored with their words in its text (`voice.read_text`; the text as received stays
     in `event.received_text`), so every reader has the words.
   - In a group, the relevance gate (`attend`) decides whether she joins in: it asks her one question, with her mood
     as one public paragraph, for unaddressed talk and for an @ or a reply to her alike; 不理 on an addressed line
     leaves it in her next catch-up there, and a gate that fails on one falls back to the full turn. In a group
     she lets rest, only an @, a reply to her, her awaited answers and watched people wake her (`focus.wake`); an @
     or a reply from the person she is waiting on, or inside her open question's wait, runs the full turn at once
     (`answers_her`).
3. **Asuna → DSH.** The line becomes input to the conversation's DSH role session.
   - The worker emits `channel_input` (`native_worker`); the Host plugin ([index.js](../../packages/cognition-core/src/index.js))
     puts it into the session's inbox.
   - Her turn runs there (see the next question). The QQ conversation in the Web page is that session, view only.
4. **Back out.** Her words are stored as an outbound message, an outbox row (`publish.PublishService`).
   - The adapter long-polls `GET /v1/channels/qq/outbox` (`channels.Channels.claim`) and sends through NapCat
     (`outbound.py`: `send_group_msg`, `send_private_msg`, with pictures and stickers; a file through
     `upload_file_stream` and `upload_group_file`, its bytes read in pieces, `outbound_files.serve_piece`).
   - It reports the platform's answer with `POST …/receipt` (`channels.Channels.receipt`). Until that receipt her
     words are "not yet confirmed".

The platform's own formats (ids, mentions, faces) are in the kind module
[napcat_qq](../../packages/channels/napcat-qq/python/napcat_qq/__init__.py), loaded by `channel_kinds`; the core names
no platform. Decided in ADR-005, ADR-016 and ADR-093 (voices); the adapter's own manual is
[its README](../../packages/channels/napcat-qq/README.md).

### How does one of her turns run?

1. **Episode.** An input becomes an episode (`ingress`), and `coordinator.Coordinator` runs one turn per episode.
2. **Context.** `context.ContextBuilder` assembles what she reads: memories, people, mood, tasks, places, notes, all
   as words. `render.render_system` renders the system prompt (core prompts plus her persona's carried sections,
   `carried.carried`).
3. **The turn.** It is a native DSH turn in the conversation's role session. She calls `think` first, then any tools
   (`role_tools`). She speaks only through `speak`, each part its own message; the text she writes in the body is
   hers and is never sent.
4. **Checks.** Each `speak` call's parts pass their checks before any of them leaves
   (`role_tools.RoleTools.tool_speak`); a refused call is told to her in the same turn.
5. **Publish.** `coordinator.Coordinator.queue_reply` writes the parts as rows and `publish` sends them.

Context that has not changed since she last saw it is not sent again (`context-delivery.js`), nor is one of her own
thoughts she can still read where she wrote it. A past thought she does get back says when she had it and what she
did then (`reasons.then`). The tool list is the
same in every turn of a conversation, so the model keeps the conversation cached (ADR-038).

A tool's parameters have two sets of names. She is shown one (`do`, `why`, `content`, `section`, `when_shown`…), and
a handler reads another (`op`, `reason`, `body`, `sid`, `inject`…). The table is `param_names.RENAMED`;
`param_names.inbound` maps a call before anything reads it, so the program's own records of a call
(`episodes.tool_calls`, the audit) hold the handlers' names. DSH's session keeps the call as she wrote it, so the Web
page's tool rows ([client.js](../../packages/cognition-core/src/client.js)) read the shown name, then the old one.

### How does the action brain get a job and hand it back?

1. **Handing over.** `delegate` (`role_tools.RoleTools.tool_delegate`) creates a task (`tasks.TaskService`) with the
   tools its origin grants (`grants`).
2. **Running.** `tasks.Executor` runs it in its own DSH session, a child of her conversation
   ([children.js](../../packages/cognition-core/src/children.js)), and the Web page shows it inline under her turn.
   Every tool call goes through `tasks.ToolBroker` and is checked against the task's grant.
   - **Its folder.** A task's files are its `/task` folder and nothing else: the folder of the person the task is
     for (`grants.workspace_grant`, bound in `tasks.ToolBroker.bind`). Home's tasks, begun at home or on an errand
     from home, use home's folder, which holds her working copy of the project
     ([working-copy.js](../../packages/cognition-core/src/working-copy.js)). A task begun in a group or in someone's
     chat uses that person's own folder in that conversation (one per person per conversation, so the same person's
     task in another group does not see it), which holds only what was made there; when that person has no grant
     there, the task has no folder at all (`WORKSPACE_NOT_AUTHORIZED`). `read_only_paths` marks files inside
     `/task` as read-only sources; it opens nothing outside, and reaching outside fails as `PATH_DENIED`. A job
     that needs the project's files is handed over from home, or on an errand from home.
3. **Handing back.** The report comes back to her conversation as a task result. A long report comes as its first
   page, and she turns the rest with `task` do `page`. With `task` she also talks to a task (`message`), stops it
   (`stop`), and answers its questions (`answer`).

Decided in ADR-011.

### How does she remember and recall?

- **Indexing.** Her conversations are stored as messages and indexed into memory units (`memory_indexer`).
- **Summaries.** Batches are summarized with the speakers attributed by the program (`dialogue_summary`,
  `summary_attribution`).
- **Recall.** A turn recalls by meaning within what the class may read (`retrieval.Retrieval.search`), and she can
  `recall` more herself. Her own items come back by their keys or their meaning (`memory_tiers.deliver`, `key_words`); a recall also
  reaches her other groups' lines and her notes' past versions (`crossing`, through its rebuildable word index
  `crossing_words`).
- **Keeping.** At night she promotes what is worth keeping long term (`promote_memory`). Her own documents (persona,
  voice, notes) live in `documents`, and her understanding of people in `understanding`.
- **Carried.** Each of her sections has a tier (`memory_tiers.Tiers`); what a turn carries follows it
  (`carried.carried`), and what was carried is counted per day (`carried.count_days`).

### How do her plans, heartbeats and nights happen?

- **Plans.** Her plans are DSH Schedule jobs (`schedule.ScheduleService` on the Host's Schedule service); `plan`
  writes them, and `schedule_rules` checks the timing.
- **Turns.** A plan coming due opens a `scheduled` turn. Her heartbeat (`presence`), her night (`settlement`) and her
  self-improvement time (`self_development`) are rhythm plans the program keeps (`schedule.RHYTHM_KINDS`).

### How does a change to herself go live?

- **Her records** (persona, voice, policies) change at once through her own tools (`write_document`, `update_self`,
  `set_policy`).
- **Capabilities.**
  - Code, skills and adapters change in a candidate through the action brain's development tools (`development`), and
    take effect through `development_publish` (the publication floor,
    [floor.js](../../packages/cognition-core/src/floor.js)).
  - A change the Host must load needs a restart. She asks with `restart` (`restarts`).
- **The states of a publication.** `development_publish` (`PublicationFloor.publish` in
  [floor.js](../../packages/cognition-core/src/floor.js)) checks the candidate, probes that it boots and packs it, then
  selects it in `.runtime/adr008/activation.json`:
  - **HOST_RESTART_REQUIRED:** JavaScript, package or lock files changed. Nothing runs it yet. At the next start the
    launcher installs it (`applySelection` in [asuna-launch.mjs](../../tools/asuna-launch.mjs)), which makes it APPLIED.
    An unattended self-improvement turn cannot publish on top of one still waiting.
  - **APPLIED:** installed. The worker loads it when it next starts.
  - **ACTIVE:** running. `PublicationFloor.workerReady` sets it when the worker has started on it; the Host plugin
    calls it once the worker is ready ([index.js](../../packages/cognition-core/src/index.js), which tells the worker
    `publication.activated`).
  - A selection that has not become ACTIVE after two starts goes back to the last ACTIVE one (`advanceSelection` in
    asuna-launch.mjs; the supervisor does the same when it falls back).
  - So "published" is not "running": running is ACTIVE, after a start.
- **Protected files.** The publication floor cannot be changed by her own publishing: the launcher and start scripts,
  the pack and install tools, floor.js and the modules it imports, and the runtime manifest (`protectedPaths` in
  floor.js). Writing one in a candidate is refused, and so is publishing a candidate that changed one
  (`DEVELOPMENT_FLOOR_PROTECTED`). Only the owner, or his coding agents, change them in the checkout.
- **The launcher.** It prepares each start from the code on disk
  ([asuna-launch.mjs](../../tools/asuna-launch.mjs)), and its supervisor falls back to the previous version when a
  start fails ([asuna-supervisor.mjs](../../tools/asuna-supervisor.mjs)).

Decided in ADR-011 §6 and ADR-034; her skill
[asuna-self-improvement](../../packages/cognition-core/skills/asuna-self-improvement/SKILL.md) says how.

### Where does state live?

- **Mongo.** Messages, episodes, memories, tasks, documents, plans' records and audit (`state.Store`; every write has
  an expected revision and is audited).
- **DSH's home.** Her sessions, settings and credentials (`.runtime/adr008/home`).
- **The data root.** Files she works on, published versions and private lists (`.runtime`).

[DEVELOPMENT.md](../DEVELOPMENT.md#where-state-lives) has the full table.

## Modules by area

<!-- map:modules -->
### [Entry and hosting](hosting.md)

The worker the Host plugin starts, its store, configuration and audit.

- [`native_worker`](../../src/asuna/native_worker.py) — Private business worker for the DSH Host plugin; no model or Web runtime.
- [`host`](../../src/asuna/host.py) — Long-lived owner of Application, queues and adapter listeners; Web is a client.
- [`application`](../../src/asuna/application.py) — Wires the worker's services together: `Application` opens the store, starts retrieval and the action brain's tool broker, then the model lanes, the coordinator, the executor and the router.
- [`cli`](../../src/asuna/cli.py) — The `asuna` command line: `asuna ui` opens the native DSH Web profile; every other command is debug or maintenance only and needs `--debug`.
- [`config`](../../src/asuna/config.py) — Paths and checks every module shares: `ROOT` (the source tree), `DATA` (this profile's data folder), `LOCKS`, the allowed-database and endpoint rules, and credential redaction.
- [`repo_files`](../../src/asuna/repo_files.py) — The files of a source tree as git lists them, with or without git.
- [`native_settings`](../../src/asuna/native_settings.py) — Native DSH settings migration and model-free runtime validation.
- [`lanes`](../../src/asuna/lanes.py) — The model-lane contract: `LaneResult` is what one turn returns (its text, tool calls and everything she said), and `FakeLane` is the scripted stand-in tests use instead of a model.
- [`queue`](../../src/asuna/queue.py) — Process-wide and cross-process endpoint serialization, without cloud routes.
- [`state`](../../src/asuna/state.py) — The worker's store: every write goes through `Store.put` with an expected revision and is recorded in a hash-chained audit stream.
- [`clock`](../../src/asuna/clock.py) — The core's one clock: the time now, in UTC, never the same twice in this process.
- [`audit`](../../src/asuna/audit.py) — The owner of the audit trail (`audit_events`), and its checks and replays: `verify` walks each stream's hash chain, `verify_documents` compares stored documents with their last audited commit, and `replay` rebuilds the state in an empty tes
- [`evidence`](../../src/asuna/evidence.py) — File evidence for runs and probes: `Evidence` writes each event as a hash-chained JSON file in a new folder; `canonical` and `sha` are the stable JSON bytes and digests the store's audit chain also uses.
- [`testing`](../../src/asuna/testing.py) — Explicit teardown for databases owned by isolated tests and probes.
- [`restarts`](../../src/asuna/restarts.py) — Her restarts (ADR-034): the worker side of the Host supervisor (tools/asuna-supervisor.mjs).
- [`host_stops`](../../src/asuna/host_stops.py) — When the Host was taken away from outside, she should not have to infer from a gap in the logs whether she was away.
- [`host_lease`](../../src/asuna/host_lease.py) — One running Host per database, across machines (ADR-020 M1).
- [`local_time`](../../src/asuna/local_time.py) — Times a model reads are on her one clock (owner 2026-10-08; one clock in every conversation, ADR-106): stored records keep UTC for the program, and everything handed to a model passes `for_model` first.
- [`tool_watch`](../../src/asuna/tool_watch.py) — Every tool call of both brains, timed where the worker dispatches it (native_worker.py): the calls in flight, one `tool.time` audit row as each ends, and a watchdog that records a call running past its limit, once.
- [`time_up`](../../src/asuna/time_up.py) — An action stage at its limit (ADR-112 §12.2): the program asks her, and cuts only if she does not decide.
- [`store/__init__`](../../src/asuna/store/__init__.py) — The store: the core's way to its database, with no database named.
- [`store/words`](../../src/asuna/store/words.py) — The words the core describes records with: conditions, changes, sorts and totals, their JSON form for her read tool, and their validation against a collection's declaration before any adapter sees them.
- [`store/catalog`](../../src/asuna/store/catalog.py) — The catalog: every collection the core keeps, declared once, and the vector spaces searched in them.
- [`store/errors`](../../src/asuna/store/errors.py) — The store's errors: what the shared layer and an adapter raise, each a message that starts with its code.
- [`store/adapters`](../../src/asuna/store/adapters.py) — The registry of database adapters, and the results adapters return.
- [`store/memory`](../../src/asuna/store/memory.py) — The in-memory adapter: the meaning table of the store's words written as code.
- [`store/mongodb`](../../src/asuna/store/mongodb.py) — The MongoDB adapter: the store's words as MongoDB queries, the catalog's collections, validators and indexes, blobs in the GridFS bucket `artifact_blobs`, and exact vector search.
- [`records/__init__`](../../src/asuna/records/__init__.py) — The owners of the collections read across many domains: one module per collection, the only code that names its fields and builds its conditions (ADR-104).
- [`records/scenes`](../../src/asuna/records/scenes.py) — The owner of `scenes`: a conversation's record (its kind, members, scope and epoch, its position counter, and the marks the program keeps on it), read and written only through these operations.
- [`records/messages`](../../src/asuna/records/messages.py) — The owner of `messages`: the lines of every conversation (what people wrote, her lines and where they are on their way, the program's own lines), read and written only through these operations.
- [`records/episodes`](../../src/asuna/records/episodes.py) — The owner of `episodes`: her turns (what woke her, what she was given, what she thought, said and called, and the state the turn reached), read and written only through these operations.
- [`records/sessions`](../../src/asuna/records/sessions.py) — The owner of `sessions`: the bindings of her native sessions (which conversation, lane, persona, epoch and working folder a session belongs to, the sessions it continues and is continued by, its title and carry), read and written only throu
- [`records/receipts`](../../src/asuna/records/receipts.py) — The owner of `lane_receipts` and `sink_receipts`: what a model lane answered for an operation (its result, kept so a replay answers the same), and what a sink received (a publication's delivery, her self-development publications and their s
- [`records/view`](../../src/asuna/records/view.py) — What the owners of `episodes`, `sessions` and the receipts share: a named read (`View`) and the checks of a fence.
- [`records/tasks`](../../src/asuna/records/tasks.py) — The owner of `tasks` and `task_messages`: the work she hands to the action brain (its request, lease, state, result and hand-back) and the messages between her and the action session about it, read and written only through these operations.
- [`records/plans`](../../src/asuna/records/plans.py) — The owner of `plans`: what she and the program scheduled (her plans in a conversation, the rhythms of the heartbeat, settlement, self-development and condensing, their next fire and last outcome), read and written only through these operati
- [`records/memories`](../../src/asuna/records/memories.py) — The owner of `memory_units`: her recall (the chat chunks of her conversations, their summaries, her thoughts, imported entries) and its vector space, read and written only through these operations; and of `chunk_marks`, how far each convers
- [`records/artifacts`](../../src/asuna/records/artifacts.py) — The owner of `artifacts`: the rows of what she and the program keep apart from the conversation (stored files and pictures with their bytes' manifest, the action brain's tool records, held notices and passed lines, requests and group action
- [`records/heads`](../../src/asuna/records/heads.py) — The owner of `state_heads` and `state_revisions`: her revisioned state (documents, relationships and the person layer, scene affect, policy, self descriptions), a head per entity and scope naming its current revision, read and written only 
- [`records/people`](../../src/asuna/records/people.py) — The owner of `identities` and `scene_people`: who a person is on this machine (their identity: platform, account, the name the operator gave them) and how each conversation labels them (its label rows: number, card, nickname, role, when las
- [`records/ideas`](../../src/asuna/records/ideas.py) — The owner of `ideas`: her improvement-idea notebook (each idea, why, its state and what she decided), read and written only through these operations.

### [A turn](turn.md)

From an input to her words: queueing, context, her tools, the checks, publishing.

- [`ingress`](../../src/asuna/ingress.py) — Durable input boundary.
- [`router`](../../src/asuna/router.py) — Trusted host envelopes and debug fixtures share the persisted application route.
- [`coordinator`](../../src/asuna/coordinator.py) — One character turn per episode (ADR-011 §3).
- [`context`](../../src/asuna/context.py) — Builds what her turn shows her: `ContextBuilder.prepare` reads one event's scene, persona, relationship, memories, history, tasks and other state, and returns the system text, the context blocks and a manifest of them.
- [`context_budget`](../../src/asuna/context_budget.py) — What a turn may carry on its own, and how her own notes stay short (owner 2026-10-06, ADR-014).
- [`block_guide`](../../src/asuna/block_guide.py) — What her turns' blocks are for, said once in her role system prompt (ADR-056 rule 1).
- [`intake`](../../src/asuna/intake.py) — The intake (ADR-137 D1): the plugin's table of her words for the program's keys, as the Host hands it to the worker.
- [`render`](../../src/asuna/render.py) — Role system prompt rendering (ADR-009 §8.1).
- [`carried`](../../src/asuna/carried.py) — What she carries: one function says it for every reader (ADR-096).
- [`role_tools`](../../src/asuna/role_tools.py) — Her mind's tools: what the character brain may do in one native turn (ADR-011 §3, §5.1).
- [`param_names`](../../src/asuna/param_names.py) — ADR-060: one name per idea in what a tool shows, and the old names still working for a while.
- [`tool_args`](../../src/asuna/tool_args.py) — What she plainly meant, before a tool checks its arguments (owner 2026-10-06).
- [`tool_schema`](../../src/asuna/tool_schema.py) — The two schemas of one tool of hers (ADR-108 D4b), and the shapes the program repairs.
- [`wake_words`](../../src/asuna/wake_words.py) — What woke her when no one spoke (ADR-108 D5): one versioned table by episode kind.
- [`answers`](../../src/asuna/answers.py) — Deterministic checks on a model's answer wherever the program needs one to continue (owner 2026-10-05).
- [`publish`](../../src/asuna/publish.py) — Sends her accepted lines: `PublishService.publish` checks the turn is still current, then queues a platform line for its channel route or delivers a local-chat line with an idempotent receipt.
- [`lines`](../../src/asuna/lines.py) — Her own open/close of a peer line (ADR-013 §6).
- [`chat`](../../src/asuna/chat.py) — Shared local controller reused by the native Web host; there is no terminal adapter.
- [`handover`](../../src/asuna/handover.py) — ADR-030: the program's watchdog over handovers between the brains.
- [`unfinished`](../../src/asuna/unfinished.py) — What a restart leaves unfinished (ADR-134): every input that ends ends its turn, and a cut turn is resumed or ended.
- [`reasons`](../../src/asuna/reasons.py) — The reasons behind her actions: what she did after each thought, and the thought behind each action.
- [`guard`](../../src/asuna/guard.py) — The guardrail (ADR-135 D8): whether a call is allowed, decided from stored facts before any handler runs.
- [`classifier`](../../src/asuna/classifier.py) — A safety classifier on what crosses between outside and home (ADR-135 D9): only traffic in and out of home.

### [Groups and people](people.md)

Who is talking, whether she joins in, her places, notes between conversations.

- [`attend`](../../src/asuna/attend.py) — The relevance gate (owner direction 2026-10-04): may she let a group message pass?
- [`proactive`](../../src/asuna/proactive.py) — ADR-005 P5：没被@的时候要不要醒一次——分寸从这个场景已经落库的真实行里算。
- [`rhythm`](../../src/asuna/rhythm.py) — Rhythm block and recent-phrasing hint (ADR-009 §10.1, §11.2).
- [`dice`](../../src/asuna/dice.py) — The heartbeat's die (ADR-058): before a heartbeat reaches her, the program rolls one of seven outcomes.
- [`self_review`](../../src/asuna/self_review.py) — self_review_from_program (ADR-058): her own day in raw readings, for a heartbeat that rolled self evaluation.
- [`tools_week`](../../src/asuna/tools_week.py) — tools_week_from_program (ADR-070): her week of tools in raw readings, each with its source, for her own review.
- [`reflection_map`](../../src/asuna/reflection_map.py) — map_from_program (ADR-073): in a reflection turn, a map of what she has, what changed since the last map she saw, and how to open each; what she changed, in her own words with the reasons she gave; and where her attention went, as counts.
- [`people`](../../src/asuna/people.py) — Who is who in a scene, as the character reads it.
- [`peer_context`](../../src/asuna/peer_context.py) — Bind and store the verified platform peer snapshot; people.py turns it into what she reads.
- [`familiarity`](../../src/asuna/familiarity.py) — How well she knows a person, in words (AGENTS.md: interpreted state from a versioned table).
- [`group_admin`](../../src/asuna/group_admin.py) — Group administration where she is an admin (owner direction 2026-10-04: on by default).
- [`group_members`](../../src/asuna/group_members.py) — Who is in a group (owner 2026-10-08, her design in member-list-eval): the channel adapter fetches each admitted group's member list when it starts and periodically, and posts it when it changed.
- [`watches`](../../src/asuna/watches.py) — Her watchlist (owner 2026-10-06): people she wants to hear about when they speak, in any conversation.
- [`waiting`](../../src/asuna/waiting.py) — Who she is still waiting for: her lines of the last hour in a group that called someone with an @ (speak's wait not turned off), whose people have not spoken there since.
- [`places`](../../src/asuna/places.py) — Her places (ADR-012 §4.2, §4.4): the groups she can visit from home, and what a visit sees.
- [`errands`](../../src/asuna/errands.py) — An errand carries home (ADR-066).
- [`focus`](../../src/asuna/focus.py) — Her active and resting groups (ADR-039): she stays present in a few groups and lets the others rest.
- [`switches`](../../src/asuna/switches.py) — Her switches (ADR-052): mute a group, turn tools off in a conversation, block a person.
- [`own_mute`](../../src/asuna/own_mute.py) — Her own mute in a group: one state slot per group conversation, so she knows where her words cannot go out.
- [`condense`](../../src/asuna/condense.py) — Quiet-time upkeep of a group (ADR-049): what she learns there and condensing its conversation.
- [`notes`](../../src/asuna/notes.py) — Notes between her own conversations (ADR-018, owner 2026-10-07).
- [`questions`](../../src/asuna/questions.py) — Her questions (ADR-061): one question, or a problem report, to one or more of her home places or the action brain, each place with a patience; what came back is kept with the question, never judged.
- [`scene_links`](../../src/asuna/scene_links.py) — 跨场景只读联动（A2）：一条有向边 + 一个 canonical person，配置是唯一真相。
- [`visibility`](../../src/asuna/visibility.py) — Session class and data visibility (ADR-009 §2).
- [`understanding`](../../src/asuna/understanding.py) — Her understanding of a person, in two layers (owner 2026-10-08, with her wording).
- [`private_words`](../../src/asuna/private_words.py) — Words that point at real people and places, kept per deployment and never committed.

### [Memory](memory.md)

What she remembers, how it is recalled, her documents, mood and blobs.

- [`memory`](../../src/asuna/memory.py) — Her written memory: `commit_understanding` saves the understanding of a person she writes in a turn, `chunk` cuts chat lines into memory units for recall, in each conversation up to its mark (`chunk_marks`, before which every line is settle
- [`memory_indexer`](../../src/asuna/memory_indexer.py) — Index persisted local dialogue off the generation thread; restart scans pending work.
- [`memory_pilot`](../../src/asuna/memory_pilot.py) — The item index of tiered memory.
- [`memory_tiers`](../../src/asuna/memory_tiers.py) — Tiered memory (ADR-062): where each of her items lives, kept up by what is memorable, moved down by the program.
- [`key_words`](../../src/asuna/key_words.py) — The words that bring her items back by themselves (ADR-097): keys, a place's common words, and the segmenter.
- [`crossing`](../../src/asuna/crossing.py) — What she learned elsewhere comes back when she asks (ADR-097 D3, D4): lines from her other groups, past versions of her notes, and the place rules that decide what may leave a group.
- [`retrieval`](../../src/asuna/retrieval.py) — Local embeddings and server-side, prefiltered Mongo vector retrieval.
- [`history_query`](../../src/asuna/history_query.py) — 查宿主保存的授权消息（P1-b）：字面检索覆盖完整 messages，原文整条回读。
- [`dialogue_summary`](../../src/asuna/dialogue_summary.py) — Low-priority, source-bound summaries for new dialogue batches (DM and authorized groups).
- [`discussion_digest`](../../src/asuna/discussion_digest.py) — ADR-005 P1-c：按需整理当前授权群里指定时间／主题的讨论（同一来源、同一授权）。
- [`data_children`](../../src/asuna/data_children.py) — The action brain's history search and discussion digest, run in the data child (data_worker.py) while the Host runs, so their work, however long, never holds the worker's interpreter lock and ends at its deadline.
- [`data_worker`](../../src/asuna/data_worker.py) — The data child (data_children.py): `python -X utf8 -P -m asuna.data_worker <host pid>`.
- [`summary_trigger`](../../src/asuna/summary_trigger.py) — ADR-005 P2：自动摘要什么时候该动手——触发点从场景自己真实出现过的节奏里算出来。
- [`summary_attribution`](../../src/asuna/summary_attribution.py) — ADR-005 P2：摘要条目上的说话人归属与更正——由程序从真实行算出来，不让模型自己认领。
- [`documents`](../../src/asuna/documents.py) — Document layer ``doc:<persona>:<slug>`` (ADR-009 ARCHITECTURE §5).
- [`self_state`](../../src/asuna/self_state.py) — Role-owned self descriptions, stored in the existing revision ledger.
- [`night`](../../src/asuna/night.py) — What her night turns changed, for her first heartbeat after them.
- [`affect`](../../src/asuna/affect.py) — Affect ledger and projection (ADR-009 ARCHITECTURE §6).
- [`blobs`](../../src/asuna/blobs.py) — Scoped, hash-verified storage of bytes past the record size limit: the `blobs` owner, the only user of the store's blob interface (write, open, delete, of_scope).
- [`privacy`](../../src/asuna/privacy.py) — Explicit operator erasure, with scope invalidation and auditable redaction roots.

### [Persona](persona.md)

The persona package, its model and policies, her skills and ideas.

- [`persona_model`](../../src/asuna/persona_model.py) — Persona model: validation and effective parameter values (ADR-009 PERSONA_CONTRACT §3).
- [`persona_data`](../../src/asuna/persona_data.py) — Persona data API and probes (ADR-009 PERSONA_CONTRACT §5–§6).
- [`persona_jobs`](../../src/asuna/persona_jobs.py) — Persona jobs: run-to-completion programs a persona package declares (ADR-009 PERSONA_CONTRACT §7).
- [`policy`](../../src/asuna/policy.py) — Policy store ``policy:<persona>`` (ADR-009 PERSONA_CONTRACT §3).
- [`skills`](../../src/asuna/skills.py) — Skill discovery roots; discovery and parsing remain native DSH services.

### [Channels and pictures](channels.md)

The channel API, platform kinds, stickers, seeing and sending pictures and files, voices as text.

- [`channels`](../../src/asuna/channels.py) — Authenticated transport-neutral adapter seam.
- [`channel_kinds`](../../src/asuna/channel_kinds.py) — Channel kinds registered by channel plugins (e.g. @asuna/napcat-qq).
- [`capabilities`](../../src/asuna/capabilities.py) — What a channel's running adapter says it carries (ADR-079 §9.7).
- [`channel_admission`](../../src/asuna/channel_admission.py) — Channel admission: who may speak to her.
- [`notices`](../../src/asuna/notices.py) — Platform notices as one-off lines (ADR-064 phase 1): the adapter projects a notice into words, the host passes them on as the program's line, never as the words of the person who did it.
- [`faults`](../../src/asuna/faults.py) — When one of her turns fails in the program (FAILED_RUNTIME), or fails its check (FAILED_PROTOCOL, ADR-128 D3), nobody may be left not knowing (ADR-076 R4).
- [`caught_up`](../../src/asuna/caught_up.py) — Lines caught up after a gap: a channel adapter fetched them from the platform's history once it was back.
- [`forwards`](../../src/asuna/forwards.py) — Merged forwards in her conversations (QQ 合并转发): what a forward carried, kept on the line that brought it.
- [`stickers`](../../src/asuna/stickers.py) — Her sticker shelf and the platform's own faces (ADR-016).
- [`vision`](../../src/asuna/vision.py) — 入站图片元数据与行动脑 DSH ``read_image`` 接线。
- [`media_keys`](../../src/asuna/media_keys.py) — Current signatures for a platform's media links (ADR-035).
- [`media_life`](../../src/asuna/media_life.py) — How long stored media bytes live: every kind of stored picture has an owner or an expiry.
- [`outbound_media`](../../src/asuna/outbound_media.py) — 出站图片附件：她的 speak 的 picture（一条 picture 一条消息）→ SPEAK 行上的元数据 → 通道字节端点 → 已送达历史。
- [`outbound_files`](../../src/asuna/outbound_files.py) — Files she sends to a group through the outbox (ADR-092): registered from a task's folder, offered to her turn, sent as speak's `file` part, read by the adapter in pieces, their bytes kept 7 days after they were last sent.
- [`received_files`](../../src/asuna/received_files.py) — Files people send her (ADR-102): offered by ref, read when she asks, stored, kept or let go.
- [`animated`](../../src/asuna/animated.py) — Animated pictures as something a still-image model can see: one labelled contact sheet plus words.
- [`voice`](../../src/asuna/voice.py) — Voice messages arrive as text (ADR-093): a channel adapter fetches each voice of a message before it submits the line and posts the audio to `POST /v1/channels/<id>/voice`; the program turns it into text on this machine within that request 
- [`lane_faults`](../../src/asuna/lane_faults.py) — Faults of the channel lanes, counted by signature and hour (ADR-095 §5.6, step 1).
- [`media_children`](../../src/asuna/media_children.py) — Voice and video decoding in child processes (ADR-095 §5.3.1): one long-lived child per kind, each on its own, so a hang or a crash in native decoding holds only its own kind of work and never the Host.
- [`media_worker`](../../src/asuna/media_worker.py) — The child process of one media kind (media_children.py): `python -P -m asuna.media_worker voice <host pid> <model directory>` or `...

### [Work and tools](work.md)

The action brain's tasks, grants, schedules, sandbox, development and integrations.

- [`tasks`](../../src/asuna/tasks.py) — The action brain's tasks: `TaskService` claims, leases, cancels and hands each result back to her, `ToolBroker` checks and runs every tool call a task makes, and `Executor` runs one task in its workspace.
- [`access`](../../src/asuna/access.py) — Who may use what: the access table.
- [`own_files`](../../src/asuna/own_files.py) — A conversation's own files (ADR-120 §4), the one answer every read, list and send fence asks.
- [`downloads`](../../src/asuna/downloads.py) — web_fetch's save (ADR-120 D2): an address's bytes into the task's folder and its conversation's own files.
- [`action_tiers`](../../src/asuna/action_tiers.py) — ADR-075: her action brain in two tiers, 低 and 高, told by what each can do, never by model, provider, price or how it is run.
- [`machine_words`](../../src/asuna/machine_words.py) — What a conversation outside home reads of an action brain's report holds nothing of the machine (ADR-050, ADR-098).
- [`local_roots`](../../src/asuna/local_roots.py) — No local root of this computer reaches her character brain (ADR-098): the root table and its two directions.
- [`grants`](../../src/asuna/grants.py) — Host-owned resource grants, never inferred from a message or model role.
- [`whose`](../../src/asuna/whose.py) — Whose work a task is (ADR-111): who asked, and where.
- [`schedule`](../../src/asuna/schedule.py) — Business ownership for native DSH reminders; no host time wheel.
- [`schedule_rules`](../../src/asuna/schedule_rules.py) — ADR-005 P3：把自然语言里的时间换算成 DSH 的那一次钟点——纯换算，不碰网络也不碰 Mongo。
- [`sandbox`](../../src/asuna/sandbox.py) — A task's commands, run under DSH's sandbox (sandbox_backend.py): writes stay in the task folder.
- [`sandbox_backend`](../../src/asuna/sandbox_backend.py) — Where commands the worker does not write itself run: DSH's own sandbox (owner 2026-10-06).
- [`development`](../../src/asuna/development.py) — Schemas for the native Host publication floor; no second publisher.
- [`credentials`](../../src/asuna/credentials.py) — Her credentials (owner 2026-10-07): secrets a home task may use without any brain holding the value.
- [`dbread`](../../src/asuna/dbread.py) — Reading the character's database from her task scripts: `from asuna import dbread`.
- [`image_generation`](../../src/asuna/image_generation.py) — Pictures from the configured local image service, for any task (owner 2026-10-06).
- [`svg_render`](../../src/asuna/svg_render.py) — render_svg (ADR-027): an SVG file in the task folder made into a PNG she can look at and send.
- [`integration`](../../src/asuna/integration.py) — Owner-granted (and, narrowly, agent-line) fixed-network integration lifecycle; contains no platform protocol.
- [`integration_fetch`](../../src/asuna/integration_fetch.py) — Trusted one-shot artifact fetcher, run by the managed integration (integration.py) for one configured endpoint.
- [`integration_image`](../../src/asuna/integration_image.py) — Trusted one-shot image generation, run only inside the managed integration namespace.
- [`integration_import`](../../src/asuna/integration_import.py) — Owner-local import of one artifact from an already configured integration endpoint.
- [`developer_inbox`](../../src/asuna/developer_inbox.py) — Notes for the developer agent (the agent that changes her program, not the owner) that the program leaves itself: when a task's result could not be handed back to her (handover.py), one row in `developer_inbox`, marked `source.by: program`.

### [The Web page's data](page.md)

What the Web page reads and changes through the worker.

- [`native_api`](../../src/asuna/native_api.py) — Bounded, read-only projections for native DSH's Asuna memory tab.
- [`native_cognition`](../../src/asuna/native_cognition.py) — Read-only cognitive state coverage for the existing native Memory view.
- [`native_ui`](../../src/asuna/native_ui.py) — Compatibility entry for the installed native DSH profile; stdlib only.

### [The Host plugin](plugin.md)

The DSH plugin (JavaScript): the worker it starts, her sessions, the action brain's children, the publication floor and the Web page contributions.

- [`action.js`](../../packages/cognition-core/src/action.js) — The action brain's preset plugin: each action agent gets the executor's system prompt and only the tools its task was granted (`attachAction` in index.js).
- [`api.js`](../../packages/cognition-core/src/api.js) — The `asunaApi` remote service the Web page calls: worker and model status, the settings card's save and apply, her memory pages, brain context views, session kinds and titles, and persona jobs.
- [`appraiser.js`](../../packages/cognition-core/src/appraiser.js) — The optional affect appraiser's preset plugin: a tool-free session that proposes affect events and never speaks.
- [`attend.js`](../../packages/cognition-core/src/attend.js) — The relevance gate's preset plugin: a small tool-free session for each question, deciding whether she joins in (attend.py), never speaking itself.
- [`carry.js`](../../packages/cognition-core/src/carry.js) — A conversation that no longer fits the model's window continues in a new session (ADR-028).
- [`channel.js`](../../packages/cognition-core/src/channel.js) — Channel contribution: a platform plugin (e.g. @asuna/napcat-qq) registers its kind with Core.
- [`children.js`](../../packages/cognition-core/src/children.js) — Her action brain's children: tasks (catalogued DSH subagents) and the worker's own hidden stages.
- [`classify.js`](../../packages/cognition-core/src/classify.js) — The safety classifier's preset plugin (ADR-135 D9): a small tool-free session for each question, judging one text against the owner's policy (classifier.py), never speaking itself.
- [`client.js`](../../packages/cognition-core/src/client.js) — The Web page's Asuna parts in DSH's browser client: the memory tab, the settings card, the two brains' thread, her tool rows, conversation marks and turn titles.
- [`collab.js`](../../packages/cognition-core/src/collab.js) — The two brains' collaboration thread in her conversation (ADR-011 §7.1).
- [`compaction-engine.js`](../../packages/cognition-core/src/compaction-engine.js) — DSH's basic compaction engine as the profile installs it: the patched copy (tools/dsh-inline), whose kept tail is counted in the model's own tokens.
- [`compaction.js`](../../packages/cognition-core/src/compaction.js) — Character-brain compaction: DSH's basic engine with a Chinese role-play checkpoint.
- [`context-delivery.js`](../../packages/cognition-core/src/context-delivery.js) — Per-turn context delivery for the character brain: of the whole context the worker prepares every turn, only what her session does not still show is sent.
- [`contexts.js`](../../packages/cognition-core/src/contexts.js) — What the host adds to her requests that is deployment detail and not hers (ADR-108 A11).
- [`fetch.js`](../../packages/cognition-core/src/fetch.js) — Her web_fetch, underneath (ADR-026 §6): one fetch provider on DSH's web seam.
- [`floor.js`](../../packages/cognition-core/src/floor.js) — Minimal publication floor, deliberately independent of the business worker.
- [`gc-pauses.js`](../../packages/cognition-core/src/gc-pauses.js) — Her Host's heap in the Host log (ADR-122).
- [`image-refusal.js`](../../packages/cognition-core/src/image-refusal.js) — A model that refuses a picture must not end her turn, nor leave the conversation resending it (owner 2026-10-06).
- [`index.js`](../../packages/cognition-core/src/index.js) — The Host plugin's core: `CognitionCore` starts the Python worker and runs the turns it prepares in her native DSH sessions, with her role and action tools served by the worker.
- [`intake.js`](../../packages/cognition-core/src/intake.js) — The intake (ADR-137 D1): her turn notice with every key in her words, drawn from the context the worker prepares.
- [`log-sink.js`](../../packages/cognition-core/src/log-sink.js) — Asuna's own log lines, kept.
- [`marks.js`](../../packages/cognition-core/src/marks.js) — What Asuna writes at the head of what it puts into her conversation, so a message says whose it is (ADR-108 D3).
- [`navigation.js`](../../packages/cognition-core/src/navigation.js) — Her conversations as DSH sessions: `organizeNativeWorkspaces` creates and titles the workspaces and sessions the worker plans, and `recordChannelInput` writes a received platform line into its conversation without starting a turn.
- [`outage.js`](../../packages/cognition-core/src/outage.js) — The span she was down while the Host ran on (ADR-101).
- [`pairing.js`](../../packages/cognition-core/src/pairing.js) — A tool call and its result stay adjacent in her conversation, and a compaction sees the surface it summarizes.
- [`paths.js`](../../packages/cognition-core/src/paths.js) — Where a profile's files live: `dataRoot` (the profile's data folder, which the worker also gets as ASUNA_DATA_ROOT), the local chat's working folder and the publication floor's state folder.
- [`persistence.js`](../../packages/cognition-core/src/persistence.js) — DSH compatibility seam for informational plugin event envelopes.
- [`persona.js`](../../packages/cognition-core/src/persona.js) — Persona contribution v2 (ADR-009 PERSONA_CONTRACT §2): shape checks at registration.
- [`preset.js`](../../packages/cognition-core/src/preset.js) — An Asuna agent preset row: DSH's own preset row (@deepseek-ai/dsh-agent-preset) with its name and description declared per language.
- [`private-words.js`](../../packages/cognition-core/src/private-words.js) — The deployment's "keep out" list (src/asuna/private_words.py keeps it; this reads it the same way) and what it finds in a text that will become public: words on the list, and digit runs shaped like a QQ or group number.
- [`projection-cache.js`](../../packages/cognition-core/src/projection-cache.js) — DSH's session projection cache as the profile installs it: the patched copy (tools/dsh-inline), which has `writeData` (ICD SES-4).
- [`python-env.js`](../../packages/cognition-core/src/python-env.js) — Builds the worker's Python environment on first start: a venv in the profile's data folder, installed from the package's `requirements.lock` with uv, or with any Python 3.12+ and pip.
- [`recovery.js`](../../packages/cognition-core/src/recovery.js) — The recovery preset plugin: a repair session limited to the project development tools, which runs through the publication floor even while the cognition worker is down.
- [`restart-tell.js`](../../packages/cognition-core/src/restart-tell.js) — The worker restarts she is told about afterwards (ADR-113), kept until the worker each one brought up records it.
- [`role.js`](../../packages/cognition-core/src/role.js) — The character brain's preset plugin: her role session gets the worker-rendered system prompt and her role tools (`attachRole` in index.js).
- [`roots.js`](../../packages/cognition-core/src/roots.js) — No local root of this computer reaches her character brain (ADR-098).
- [`schedule.js`](../../packages/cognition-core/src/schedule.js) — Business receipt adapter over the single native Host scheduler.
- [`scheduler.js`](../../packages/cognition-core/src/scheduler.js) — The scheduler session's preset plugin: when DSH's scheduler wakes it, it hands the due reminders to the worker (schedule.js) and makes no model request.
- [`search.js`](../../packages/cognition-core/src/search.js) — Her web_search, underneath (ADR-026): one search provider on DSH's web seam (ctx.web) that tries the backends of `deployment.search.order` in turn.
- [`settings.js`](../../packages/cognition-core/src/settings.js) — Business validation around DSH's authoritative revisioned settings store.
- [`spill.js`](../../packages/cognition-core/src/spill.js) — Read only this action's native spill directory; never widen its workspace.
- [`steer.js`](../../packages/cognition-core/src/steer.js) — Steer in her role sessions (owner 2026-10-06).
- [`summary.js`](../../packages/cognition-core/src/summary.js) — The dialogue-summary preset plugin: a tool-free session on the action route that writes low-priority conversation summaries.
- [`svg-worker.js`](../../packages/cognition-core/src/svg-worker.js) — Renders one SVG to PNG with resvg in a worker thread (started by svg.js), so a heavy picture cannot hold up the Host.
- [`svg.js`](../../packages/cognition-core/src/svg.js) — The Host side of render_svg (ADR-027): resvg renders an SVG the worker has already made safe (no links to pictures outside it), in a worker thread with a time and pixel limit.
- [`tiers.js`](../../packages/cognition-core/src/tiers.js) — ADR-075: her action brain's two routes.
- [`tool-args.js`](../../packages/cognition-core/src/tool-args.js) — Her tool calls whose arguments do not fit the tool's schema are refused in her words, before DSH's own validation would answer `invalid arguments: missing required property "op"` in English with no fix (ADR-076 R3).
- [`tool-output.js`](../../packages/cognition-core/src/tool-output.js) — Save images before exposing their durable native attachment references.
- [`ui-language.js`](../../packages/cognition-core/src/ui-language.js) — The language of the names the program gives what DSH shows as plain text: her rhythm tasks in the task page and the scheduler session's title.
- [`window-seed.js`](../../packages/cognition-core/src/window-seed.js) — A session's window as the seed of another session (ADR-122 §8, §9): what its model reads, without its history.
- [`worker.js`](../../packages/cognition-core/src/worker.js) — Runs the Python business worker (`asuna.native_worker`) as a child process in the profile's data folder and talks to it in JSON lines: `call` sends a request and waits for its answer; a line without an id is an event for index.js.
- [`working-copy.js`](../../packages/cognition-core/src/working-copy.js) — Her own working copies of the local checkout (owner 2026-10-13, ADR-065): a full clone in each home place's working folder (a command writes only its own folder), where her confined commands may write, commit and push.

### [Channel packages](channel-packages.md)

Each platform plugin: its kind module (ids and formats), its Host plugin and its adapter.

- [`agent-line/python/agent_line/__init__.py`](../../packages/channels/agent-line/python/agent_line/__init__.py) — Coding agents on this machine as an Asuna channel kind (asuna/channel_kinds.py).
- [`agent-line/src/index.js`](../../packages/channels/agent-line/src/index.js) — The agent-line channel plugin: registers the channel kind `agent`, the lines coding agents use to talk with her; agents post and poll through the channel API themselves (tools/agent_line.py).
- [`dsh-peer/python/dsh_peer/__init__.py`](../../packages/channels/dsh-peer/python/dsh_peer/__init__.py) — Another DeepSeek Harness agent as an Asuna channel kind (asuna/channel_kinds.py).
- [`dsh-peer/src/bridge.js`](../../packages/channels/dsh-peer/src/bridge.js) — The bridge between Asuna's channel API and one session of another DSH Web server (ADR-013).
- [`dsh-peer/src/index.js`](../../packages/channels/dsh-peer/src/index.js) — The DSH peer channel plugin: registers the channel kind `dsh` and, when a peer session is configured, runs the bridge (bridge.js) between her and one session of another DSH Web server.
- [`napcat-qq/integration/adapter.py`](../../packages/channels/napcat-qq/integration/adapter.py) — NapCat/OneBot v11 adapter entry point for the managed integration runner.
- [`napcat-qq/integration/qqadapter/__init__.py`](../../packages/channels/napcat-qq/integration/qqadapter/__init__.py) — NapCat / OneBot v11 forward-WebSocket adapter for the Asuna runtime host.
- [`napcat-qq/integration/qqadapter/admission.py`](../../packages/channels/napcat-qq/integration/qqadapter/admission.py) — The core's answer to "may this sender speak in this conversation?" (ADR-107).
- [`napcat-qq/integration/qqadapter/catchup.py`](../../packages/channels/napcat-qq/integration/qqadapter/catchup.py) — Catch-up after a gap: the messages she missed while this adapter or its event socket was down.
- [`napcat-qq/integration/qqadapter/config.py`](../../packages/channels/napcat-qq/integration/qqadapter/config.py) — Load and validate /integration/config.json.
- [`napcat-qq/integration/qqadapter/faces.py`](../../packages/channels/napcat-qq/integration/qqadapter/faces.py) — QQ's own faces (小黄脸): id <-> name, from faces.json next to this file.
- [`napcat-qq/integration/qqadapter/faults.py`](../../packages/channels/napcat-qq/integration/qqadapter/faults.py) — This adapter's lane faults, counted by signature and hour and posted to the host (ADR-095 §5.6, step 1).
- [`napcat-qq/integration/qqadapter/fixtures.py`](../../packages/channels/napcat-qq/integration/qqadapter/fixtures.py) — Built-in placeholder fixtures for the offline self checks.
- [`napcat-qq/integration/qqadapter/forward.py`](../../packages/channels/napcat-qq/integration/qqadapter/forward.py) — Merged forwards (合并转发): the messages a forward carried, brought to the host as raw.asuna_forward.
- [`napcat-qq/integration/qqadapter/hostapi.py`](../../packages/channels/napcat-qq/integration/qqadapter/hostapi.py) — HTTP client for the runtime host channel API (stdlib only).
- [`napcat-qq/integration/qqadapter/inbound.py`](../../packages/channels/napcat-qq/integration/qqadapter/inbound.py) — OneBot message event -> host envelope, with the authorization gate.
- [`napcat-qq/integration/qqadapter/journal.py`](../../packages/channels/napcat-qq/integration/qqadapter/journal.py) — Disk-backed spool, journals and counters.
- [`napcat-qq/integration/qqadapter/mdflat.py`](../../packages/channels/napcat-qq/integration/qqadapter/mdflat.py) — Flatten a QQ `markdown` message element into the plain text a reader wants (0.15.0).
- [`napcat-qq/integration/qqadapter/media_keys.py`](../../packages/channels/napcat-qq/integration/qqadapter/media_keys.py) — The current picture-link signatures for the host (ADR-035).
- [`napcat-qq/integration/qqadapter/members.py`](../../packages/channels/napcat-qq/integration/qqadapter/members.py) — Group member lists for the host (0.7.1): who is in each admitted group, not only who spoke.
- [`napcat-qq/integration/qqadapter/mutes.py`](../../packages/channels/napcat-qq/integration/qqadapter/mutes.py) — Her own mute in each admitted group, told to the host (`POST /v1/channels/<id>/own_mute`).
- [`napcat-qq/integration/qqadapter/notices.py`](../../packages/channels/napcat-qq/integration/qqadapter/notices.py) — NapCat notices and requests as one-off lines (ADR-064 phase 1): every kind projected, the shown ones posted.
- [`napcat-qq/integration/qqadapter/onebot.py`](../../packages/channels/napcat-qq/integration/qqadapter/onebot.py) — Forward WebSocket client: one read-only /event connection, one /api call connection, with echo correlation and late-ack tolerance.
- [`napcat-qq/integration/qqadapter/outbound.py`](../../packages/channels/napcat-qq/integration/qqadapter/outbound.py) — Host outbox -> OneBot send_private_msg / send_group_msg -> receipt.
- [`napcat-qq/integration/qqadapter/peers.py`](../../packages/channels/napcat-qq/integration/qqadapter/peers.py) — Peer identity: who is speaking, and whether it is still the same person.
- [`napcat-qq/integration/qqadapter/selfrole.py`](../../packages/channels/napcat-qq/integration/qqadapter/selfrole.py) — Her own role in each group (owner / admin / member), so the host knows what she may do there.
- [`napcat-qq/integration/qqadapter/selftest.py`](../../packages/channels/napcat-qq/integration/qqadapter/selftest.py) — Offline + live self checks.
- [`napcat-qq/integration/qqadapter/service.py`](../../packages/channels/napcat-qq/integration/qqadapter/service.py) — Wiring: WS reader -> durable spool -> one lane per conversation -> host, host outbox -> send.
- [`napcat-qq/integration/qqadapter/voice.py`](../../packages/channels/napcat-qq/integration/qqadapter/voice.py) — Voice messages, settled before their line goes to the host (ADR-093): NapCat clears its voice cache, so a voice not fetched soon is lost, and a line that reaches her should already carry its words.
- [`napcat-qq/integration/qqadapter/watch.py`](../../packages/channels/napcat-qq/integration/qqadapter/watch.py) — Who is doing what, and the watchdog (ADR-095 §5.5, §5.7).
- [`napcat-qq/python/napcat_qq/__init__.py`](../../packages/channels/napcat-qq/python/napcat_qq/__init__.py) — QQ through NapCat, as a channel kind of the Asuna core (asuna/channel_kinds.py).
- [`napcat-qq/skills/qq-napcat-adapter/decode_log.py`](../../packages/channels/napcat-qq/skills/qq-napcat-adapter/decode_log.py) — 把 qq-napcat-adapter 的日志行翻成人话摘要（离线，只读 stdin 或文件）。
- [`napcat-qq/src/index.js`](../../packages/channels/napcat-qq/src/index.js) — The QQ channel plugin: registers the channel kind `qq` with Core, with its kind module (`napcat_qq`), the NapCat adapter her integration tools develop and run, and its skills.
- [`qq-bot/python/qq_bot/__init__.py`](../../packages/channels/qq-bot/python/qq_bot/__init__.py) — QQ through the official QQ Bot open platform, as a channel kind of the Asuna core (asuna/channel_kinds.py).
- [`qq-bot/src/bridge.js`](../../packages/channels/qq-bot/src/bridge.js) — The bridge between Asuna's channel API and the official QQ Bot open platform (ADR-046).
- [`qq-bot/src/index.js`](../../packages/channels/qq-bot/src/index.js) — The QQ Bot channel plugin: registers the channel kind `qqbot` and, once the channel is configured, runs the bridge (bridge.js) between her and the official QQ Bot open platform.

### [Tools](tools.md)

Commands for setup, packing, launching, probes and maintenance.

- [`agent_line.py`](../../tools/agent_line.py) — A coding agent's line to her (ADR-033): post a message, poll her answers.
- [`asuna-launch.mjs`](../../tools/asuna-launch.mjs) — Stable entry: native Web and repair tools boot without importing Python code.
- [`asuna-supervisor.mjs`](../../tools/asuna-supervisor.mjs) — The Host supervisor (ADR-034): the launcher stays as DSH's parent, restarts it when she asks or when it exits on its own, and brings it back down a fallback ladder when a start fails.
- [`build_dsh_inline.mjs`](../../tools/build_dsh_inline.mjs) — Build the reviewed DSH patches from the pinned commit of the Asuna branch on the DSH fork: the native rendering extension (two client packages), the compaction engine (`dsh-compaction-basic`, whose `compactNow` takes a keep-from point, ADR-
- [`carried_check.py`](../../tools/carried_check.py) — ADR-096's install checks, read only: what the turns carry is what carried() says, in numbers only.
- [`check_dsh_release.py`](../../tools/check_dsh_release.py) — Read the public release tag without changing the project or global runtime.
- [`check_prepared_start.py`](../../tools/check_prepared_start.py) — Run the launcher's start preparation (rung 0) for one commit in a scratch folder and check what it installed.
- [`check_staged_secrets.py`](../../tools/check_staged_secrets.py) — Report paths only; never print configured secret values or matching bytes.
- [`cleanup_test_databases.py`](../../tools/cleanup_test_databases.py) — Inventory or remove only explicitly inventoried Asuna test databases.
- [`import_native_credentials.mjs`](../../tools/import_native_credentials.mjs) — One-time private migration through DSH's credential provider; never logs values.
- [`integration_import_offline_check.py`](../../tools/integration_import_offline_check.py) — 集成产物导入的离线自检：不需要 Mongo、不需要 pytest，直接跑同一套用例。
- [`journal_import.py`](../../tools/journal_import.py) — ADR-117 L4's one-off: one of her working documents becomes a running record, one row per section.
- [`make_demo_config.py`](../../tools/make_demo_config.py) — Create the ignored demo config (ADR-009 §0.3) from config/demo.example.json.
- [`memory_fires_report.py`](../../tools/memory_fires_report.py) — ADR-097: the reading of what came back, from the count rows (memory_fires), in counts only (no text, word, heading, query, id or place name).
- [`mood_probe.py`](../../tools/mood_probe.py) — Mood probe (ADR-086 §9): does the pull sentence of her mood paragraph steer whether she speaks in a group, and how long? Staged, on synthetic group lines, with her real persona package.
- [`outbound_image_offline_check.py`](../../tools/outbound_image_offline_check.py) — 出站图片附件（QQ 私聊 B 阶段第一步）的离线自检：不需要 Mongo、不需要 pytest、不联网、不发 QQ。
- [`p1c_offline_check.py`](../../tools/p1c_offline_check.py) — ADR-005 P1-c 离线自检：不需要 Mongo、不需要 pytest，直接跑同一套整理用例。
- [`p2_offline_check.py`](../../tools/p2_offline_check.py) — ADR-005 P2 离线自检：不需要 Mongo、不需要 pytest，直接跑摘要闭环那批用例。
- [`p5_offline_check.py`](../../tools/p5_offline_check.py) — ADR-005 P5 离线自检：不需要 Mongo、不需要 pytest，直接跑话题追踪＋主动参与那批用例。
- [`pack_plugins.py`](../../tools/pack_plugins.py) — Build the core plugin and the persona and channel packages passed with --persona / --channel; no local state or secrets.
- [`probe_blob.py`](../../tools/probe_blob.py) — Probe of large-file storage on a real MongoDB: a synthetic blob over 1 MB goes into the blob store (GridFS), wrong-scope and non-operator reads are refused, and deleting its memory removes it (its blob is no longer stored).
- [`probe_fresh_profile.mjs`](../../tools/probe_fresh_profile.mjs) — Sets up a brand-new DSH profile in an empty home that installs the packed or released tarballs with `dsh plugin add` and takes nothing else from this checkout.
- [`probe_host_seam.py`](../../tools/probe_host_seam.py) — --debug only: isolated host replay, fake cognition, real Mongo and loopback HTTP.
- [`probe_native_atomicity.mjs`](../../tools/probe_native_atomicity.mjs) — Probe of DSH's installed compaction: a cut through a tool call and its result, or a summary that fails, leaves the session's history and its saved log unchanged.
- [`probe_native_image.mjs`](../../tools/probe_native_image.mjs) — Probe of a picture in the action brain's native tool loop: `read_image` returns an image that DSH stores as an attachment, the next model request carries it, and a cold reload of the session replays it unchanged.
- [`probe_native_schedule.mjs`](../../tools/probe_native_schedule.mjs) — Probe of her reminders on DSH's own scheduler: a timer created through the scheduler session fires, reaches the worker boundary once without a model step, and is still recorded once after the session reloads.
- [`probe_plugin_install.mjs`](../../tools/probe_plugin_install.mjs) — Probe of a clean install: the packed tarballs go into a new DSH profile outside this checkout, and every core export and persona package resolves and imports through DSH's public resolver.
- [`project_map.py`](../../tools/project_map.py) — Write the project map (docs/map): what each module owns and what it offers, from the code's own docstrings.
- [`publication_scan.py`](../../tools/publication_scan.py) — The checks that guard main, run on a candidate before it is published (`PublicationFloor.publish`, packages/cognition-core/src/floor.js), so a publication is refused where it can still be fixed:
- [`refusal_probe.py`](../../tools/refusal_probe.py) — Refusal probe (ADR-080): can the model under test do what the character brain needs with the current design, without being refused? PASS or FAIL, for that model on that day.
- [`release.py`](../../tools/release.py) — Build and check a GitHub Release of the distributable plugins (ADR-010 D10).
- [`setup_native_profile.py`](../../tools/setup_native_profile.py) — Install the core, one persona package and its channel packages into a local-only native Web profile.
<!-- /map:modules -->
