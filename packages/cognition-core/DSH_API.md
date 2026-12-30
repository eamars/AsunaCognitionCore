# What Asuna relies on in DSH

The DSH services, hooks, events, APIs, UI facilities and file formats the core plugin (`packages/cognition-core`) uses, each with what it is used for and where in our code. For the owner at a DSH upgrade: when DSH changes one of these, the row says what to check. Paths are under `packages/cognition-core/src/` unless given otherwise; the profile's composition is `packages/cognition-core/cordis.patch.yml`. Patches Asuna carries on DSH itself are commits on the fork's `asuna/<version>` branches ([AGENTS.md](../../AGENTS.md)).

## Services (Cordis injection)

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| `agents` (`create`, `createFromData`, `resume`, `get`) | open and resume her role sessions, action sessions and the scheduler session; an errand's copy starts from session data made with its seed | `index.js` `openAgent`; `schedule.js` |
| `agentPresets` (`mount`, `presetForSession`) | mount the role, action, summary, appraiser, attend, scheduler and recovery presets; a session's preset as it stands now | `index.js` `openAgent`; `preset.js`; `roots.js` |
| `agentDefaultModel` (`currentSelection`) | the model a brain uses when its route is unset | `index.js` `routeFor` |
| `sessionPersistence` (`stat`, `open`, `create`, `list`; `capabilities`, `reserveDeletion`) | read and write her conversations' logs without loading an agent; permanent deletion of a stored conversation is reported as unsupported and refused (`SESSION_DELETE_UNSUPPORTED`) | `navigation.js` `recordChannelInput`; `persistence.js` `AsunaPersistence` |
| `sessionData` (`create`, `open`) | create a new conversation's stored log from its metadata and seed; open a stored one with the check a resume applies; the service the window check's unstored session binds | `navigation.js` `organizeNativeWorkspaces`; `window-seed.js`; `index.js` `openAgent` |
| `sessions` (`get`, `flush`, `list`, `retain`, `binding`, `messageProjections`) | write received lines into loaded conversations; client session lists; the message interpreters a new session gets | `navigation.js`; `client.js`; `window-seed.js` |
| `sessionController` (`list`, `rename`) | announce conversations to the sidebar; titles | `navigation.js`; `carry.js`; `schedule.js` |
| `sessionProjections` (`snapshot`, `getProjectionsFromCache`) | read a loaded session's projections for the API, and a stored one's from its checkpoint | `api.js` |
| `sessionProjectionCache.writeData` (the fork's, installed from `tools/dsh-inline`) | checkpoint a conversation written while it is not loaded, from its stored log, appending nothing to it: the sidebar reads only the checkpoint | `navigation.js` `checkpointCold`, `createSession` |
| `workspaceRegistry` (`create`, `list`, `insertBefore`, `delete`, `archiveSession`, `unarchiveSession`) | her workspaces (Local and one per channel), archiving and unarchiving conversations | `navigation.js` `organizeNativeWorkspaces`; `index.js` `openAgent` |
| `workspaceController`, `storageDomain`, `subagents` | injected by the core plugin; `subagents` catalogues her action tasks as DSH subagents | `index.js` `inject`; `children.js` |
| `tools` (`register`, `include`, `guard`, `restrict`) | register the action tools (`web_search`'s and `web_fetch`'s text as their `guidance`, shown while the scope can call them); include each role Agent's own registry of her role tools; refuse a tool a session may not use; tool-free presets | `index.js` `attachPreset`, `attachRole`, `attachAction`; `search.js`; `fetch.js`; `attend.js`; `appraiser.js`; `recovery.js` |
| `tools/execute` waterfall | the guard's door: an error-shaped result (`isError`, `error`, `content`) returned from it reaches the model with its content as given, where a thrown tool body is prefixed `Error: `; it runs before a tool the step does not offer is looked up | `index.js` `door` |
| `systemPrompt` (`section`, `getSectionOrder`) | her persona prefix and identity; each assembled section carries its `order` | `index.js` `attachPreset` |
| `llm` (`listProviders`, `listModels`, `resolveModelInfo`, `stream`) | the settings card's catalog, route checks, her compaction engine | `api.js`; `index.js` `resolveRoutes`; `compaction.js` |
| `tokenMeter` | a conversation's size in DSH's own measure, for condensing | `index.js` `conversationSize` |
| `commands` (`register`) | register `/heartbeat`; run `/compact` on a group's session | `index.js` `apply`, `compactSession` |
| `schedule` (`create`, `update`, `delete`, `list`, `catalog`) | her plans and rhythms; the worker waits up to a minute for it | `index.js` `attachSchedule`; `schedule.js` |
| `settings` | the plugin's settings and their revision fence | `index.js` `apply`; `api.js` |
| `credentials` | her credential records `asuna-cognition-core/<name>` and secret references | `index.js` `credentialRecords`, `credentialValues` |
| `sandbox` (`confine`) | confine the worker's and the floor's commands to one folder | `index.js` `sandboxProvider`; `floor.js` `apply` |
| `web` (`registerSearchProvider`, `registerFetchProvider`) | the `asuna-search` and `asuna-fetch` providers | `search.js`; `fetch.js` |
| `spillStore` | page an action session's spilled tool output | `index.js`; `spill.js` |
| `attachments` | the action preset's image attachments | `action.js` |

## Agent and session hooks

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| `tools/pre-execute` | check each action tool call against its task's fence (`stage.valid`) | `index.js` `attachPreset` |
| `agent/inbox/inserted`, `agent/inbox/claimed` | lines waiting in her conversation's next-step inbox; her Web message steered into a running turn waits as her next turn (`steer.js`); the Web messages a turn claimed, admitted in its assembly; a repair session's route selected when its input arrives | `index.js` `attachPreset`, `admit`; `steer.js`; `recovery.js` |
| `system-prompt/assemble` (its context's `toolStep`) | her role system prompt; her claimed Web input admitted with its stage (`admit`); a stage admitted there whose tools are not the ones the step offered gets its own from the next step (`asuna/tools-differ`) | `index.js` `attachPreset`, `admit`, `mismatch` |
| `agent/request` | attribute each request (`asuna/stage`); its model and effort are the ones DSH fixed when it prepared the step, and a route known only then (a stage admitted with its input, 高 after a fall) is selected for the next step | `index.js` `attachPreset` |
| `agent/pre-step` | deliver the turn's notice and held lines at a step boundary | `index.js` `attachPreset`, `openAgent`; `scheduler.js` |
| `agent/assistant-stream`, `agent/turn-stopping`, `agent/status`, `agent/error`, `agent/disposed` | follow her turns and end them | `index.js` `attachPreset` |
| `agent/request-finish` (heard after every request attempt; `failedOnly` passes on the failed ones) | a step whose answer came back broken (`MALFORMED_RESPONSE`, or `CONTENT_REFUSED`: DeepSeek's content review withheld it; `INVALID_TOOL_ARGUMENTS` is retried by DSH's own policy) requested again once, on her lane and, when the second tier's fallback does not take it, on the action lane (`asuna/retry`); the action brain's second tier falling back; refused pictures offloaded and retried | `index.js` `attachPreset`; `tiers.js` `failedOnly`; `image-refusal.js` |
| `agent/created` | attach the role and action presets to a new agent | `role.js`; `action.js` |
| `schedule/resolve-agent` | open her scheduler session for a delivery, so the plugin holds it and closes it when it moves on | `index.js`; `schedule.js` `resolve` |
| `session/event`, `domain/changed` | wait for a session's head and its projection checkpoint | `navigation.js`; `pairing.js` |
| `agent.inbox.splice`, `agent.inbox.nextStep`, `agent.followup` | queue lines before her first step; continue a stage | `navigation.js`; `children.js` |
| `agent.inbox.nextStep`, `agent.inbox.nextTurn`, `agent.inbox.remove`, `agent.status` | one copy of a stage's message (an older copy of the same stage still queued is removed, `asuna/stage-copy-replaced`); a stage becomes current only while no turn runs, checked again just before its message goes in (one that waits is recorded, `asuna/stage-waited`), and one that waited starts when the turn ends; a Web turn of hers waits for the worker only while no stage of its conversation waits, otherwise its step is refused (`asuna/input-stepped-aside`) and its messages come first in the next step whose stage answers a Web input of hers (`asuna/input-returned`); a stage's turn never claims her message waiting for the next turn; a waiting stage the worker gave up on is dropped (`asuna/stage-dropped`) | `index.js` `replaceCopies`, `onEvent`, `holdBack`, `startStage`, `resume`, `next`, `admit`, `agent/pre-step` |
| `agent.model` (`current`, `select`) | DSH fixes a step's provider, model and effort when it prepares the step: the route a stage's requests take (the gate's, a group turn's and a summary's own effort among them) is selected before its turn starts, and a session opens with the stage's effort, and a role Agent takes her character route when it is created or reopened; a repair session's, the publication floor's, when input arrives | `settings.js` `selectFor`; `index.js` `selectRoute`, `openAgent`; `children.js`; `recovery.js` |

## Session event types

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| `user/message` | received platform lines written into her conversation | `navigation.js` `recordChannelInput`; `pairing.js` |
| `agent/inbox/spliced` (target `next-step`) | lines waiting before her first turn (at most 40) | `navigation.js` `queueing` |
| `system/message` | the session head that must come before any line | `navigation.js` `recordChannelInput` |
| `step/start`, `step/end`, `turn/start`, `turn/end` | a platform line waits while a step is open (the request, her reply, its tool calls and results); `step/end` is appended in a `finally`, so a failed or aborted step closes too, and is where the held lines are released: `agent/turn-stopping` is dispatched only after a step that returned | `pairing.js` `stepOpen`, `mustHold`, `releaseAtBoundary` |
| `tool/call`, `tool/result` | find a line already written between a call and its result | `pairing.js` `strayLines` |
| `systemPrompt.context` (`working-directory:current`, registered `required`, which `suppressRuntimeContext()` keeps) | her lanes register an empty context of the same name through their own scope, which shadows it; the action brain keeps it | `contexts.js` `withoutWorkingDirectory` |
| `compaction/start`, `compaction/end`, `compaction/summary`, `session/end-seed` | hold lines during a compaction (and release them as it ends); a step or compaction started before an `end-seed` runs no more; carry a conversation past its window | `pairing.js` `compactionOpen`, `releaseAtBoundary`; `carry.js` |
| surface replace (`surfaceOp: {op: "replace"}`) | empty a stray line in place | `pairing.js` `repair` |
| `image/offload` | turn retained pictures into DSH's placeholders after a refusal | `image-refusal.js` |
| `session/title` | conversation titles | `navigation.js` |
| `assistant/message`, `assistant/live-chunk`, `subagent/descriptor`, `subagent/catalog`, `model/selection` | read in the client and API projections | `client.js`; `api.js` |
| Asuna's own `asuna/stage`, `asuna/stage-result`, `asuna/schedule`, `asuna/collab`, `asuna/web-search`, `asuna/route`, `asuna/retry`, `asuna/stage-copy-replaced`, `asuna/stage-waited`, `asuna/input-stepped-aside`, `asuna/input-returned`, `asuna/stage-dropped`, `asuna/intake-unknown`, `asuna/tools-differ` | written `ignorable: true`, so plain DSH readers skip them; `asuna/route` names a `model/selection` the program made itself, which never counts as a deliberate choice | `persistence.js` `ASUNA_EVENTS`; `settings.js` `deliberate` |

## Package APIs

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| `@deepseek-ai/dsh-llm` (`createUserMessage`, `BlockAssembler`, `LlmError.fromFailure`, `contentHasImage`, `CONTEXT_WINDOW_EXCEEDED_CODE`) | messages she receives; compaction (a summary request's failure raised again with its own code); carrying an overflowing conversation | `navigation.js`; `pairing.js`; `compaction.js`; `carry.js` |
| `@deepseek-ai/dsh-session-store` (`Session.fromData`, `foldSurface`) | a new conversation written through a detached session; the window check's fold | `navigation.js`; `window-seed.js` |
| `@deepseek-ai/dsh-session` (`deriveEventMessage`, `isSurfaceEligibleType`, `checkSessionLog`), `@deepseek-ai/dsh-session-data` (`ArraySessionData`) | the window seed and its check on an unstored session | `window-seed.js` |
| `@deepseek-ai/dsh-session-persistence`, `@deepseek-ai/dsh-session-persistence-jsonl` | the persistence service Asuna wraps to mark its events | `persistence.js` |
| `@deepseek-ai/dsh-compaction-basic` | base of her compaction engine (`floorTokens`, `turnEndTokens`; `compactNow` with `options.keepFrom` at her turn's end, when it takes one; `frameCheckpoint`, the checkpoint message's content, when the engine calls it: her checkpoint is the headed summary alone; `retainTail` on and `maxSummaryOmissions` 0 whatever the preset says) | `compaction.js` `RoleCompactionEngine`, `compactAtTurnEnd`, `TurnEnds`; `index.js` `turnEnd` |
| `@deepseek-ai/dsh-tools` (`defineTool`, `validateArgs`), `@deepseek-ai/dsh-tools/pipeline` (`AgentToolRegistry`) | tool definitions; argument refusals in DSH's own terms; each role Agent's tools, its conversation's standing set (the tools its conversation lists, from the worker's `role_tools_standing`, until a first stage sets its own; each stage sets its own before its turn; DSH fixes a step's tools when it claims its input) | `index.js` `attachRole`, `offerTools`, `mismatch`; `tool-args.js`; `search.js` |
| `@deepseek-ai/dsh-system-prompt` (`PERSONA_PREFIX_SECTION`) | her persona section's place | `index.js`; `recovery.js` |
| `@deepseek-ai/dsh-skill`, `dsh-skill-filesystem`, `dsh-tool-skill`, `dsh-tool-todo`, `dsh-tool-web` | the action brain's `skill`, `todo_write`, `web_search`, `web_fetch` | `index.js`; `search.js` `registerWebSearch` |
| `@deepseek-ai/dsh-web` (`WebError`), `dsh-web-fetch-http` | the search and fetch providers (the `exa` backend is the core's own request to the Exa API); `dsh-web-fetch-http` serves the owner lane only, the public lane is the core's copy of its rc.2 check | `search.js`; `fetch.js`; `vendor/web-fetch-http-rc2.js` |
| `@deepseek-ai/dsh-credentials` (`credentialKey`, `credentialRef`), `@deepseek-ai/dsh-settings` (`redactSecrets`) | secret references and redaction | `index.js`; `search.js` |
| `@deepseek-ai/dsh-spill-local` (`sessionDir`) | where a session's spilled output is | `spill.js` |
| `@deepseek-ai/dsh-typert-protocol` (`TypertRemoteService`, `Remote`) | the plugin's `/api` service the Web client calls | `api.js` `AsunaApi`; `client.js` |
| `@deepseek-ai/cordis`, `cordis-plugin-loader` (`EntryGroup`), `@deepseek-ai/schemastery` | the preset service and the settings schema | `preset.js`; `index.js` `Config` |

## Web UI facilities

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| slots `sidebar.right.pane.tab`, `plugins.bundle.config`, `conversation.composer.dock`, `conversation.chat.node`, `conversation.input.permission`, `conversation.session.header.actions`, `sidebar.session.row.leading`, `tool.call.toolview` | the memory tab, the settings card, brain meters, stage and thread rows, read-only composer notes | `client.js` `apply` |
| `ContextMeter` (props `useProjection`, `t`, `Portal`), not exported | the action meter: DSH's own meter, read from the one it renders in `[data-composer-dock]` (a few `display: contents` slot wrappers above the dock slot's item), rendered again with that one's `t` and `Portal` | `client.js` `shippedContextMeter`, `BrainMeters` |
| `sessions.retain` (`facets: { conversation: true }`) | an action session's records for a work range rendered inline | `client.js` `InlineWork` |
| `sidebarRightTabs`, `sidebarRight` | the memory tab and opening resources in it | `client.js` |
| `configForms`, `remote.settings`, `remote.credentials` | the settings card's form, its staged values and secret fields | `client.js` |
| `uiConversation` (`events.register`, `binding`), `conversation.blocks` | her thread entries and composer policy in the conversation view | `client.js` |
| `locale` (`register`, `subscribe`, `getSnapshot`, `bind`) | the client's words; the language reported back for task titles | `client.js`; `ui-language.js` |
| `connection.rpc` | calls to `/api` | `client.js` |
| `@deepseek-ai/dsh-client-ui-schedule` | DSH's task page, mounted for the owner | `cordis.patch.yml` (`asuna-ui-schedule`) |

## Composition and file formats

| DSH thing | What Asuna uses it for | file:name |
|---|---|---|
| `cordis.patch.yml` | mounts the JSONL persistence, spill store, Asuna's persistence wrapper, the patched projection cache in place of DSH's `session-projection-cache` row (through `projection-cache.js`, whose import resolves in the profile; DSH's loader resolves an in-box name from the installation first), floor, core plugin and presets; each preset's compaction (`dsh-compaction-basic`, the patched copy, reached the same way through `compaction-engine.js`; `dsh-command-compact`, `dsh-compaction-tool-result-pruner`) | `packages/cognition-core/cordis.patch.yml` |
| session logs (JSONL, event `seq`, `ignorable`) | written through `sessionPersistence`; read cold by `recordChannelInput` | `persistence.js`; `navigation.js` |
| credential store records | `asuna-cognition-core/<name>`, kind `grant`, payload `{note, env}` | `index.js` `credentialRecords` |
| profile data folder (`$DSH_HOME/asuna/<profile>/`) | the default data root | `paths.js` `dataRoot` |
