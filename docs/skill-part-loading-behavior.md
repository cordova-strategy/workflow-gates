# Read, compaction and hook behavior that decides how a skill's parts load

What Claude Code and Cursor's Grok Build did when an agent Read a file, when its context was compacted, and when hooks fired around both. Measured on synthetic files so a design that gates on a Read can rest on observed behavior. Raw captures stay outside this repository. This file holds shapes, counts and results, and copies no session, conversation, generation, agent or tool-use id, no path and no returned text from a payload.

- **Build:** Claude Code **2.1.353**, probed 2026-12-21 (UTC). Cursor's Grok Build **3.36.4**, probed from 2026-12-24 to 2026-12-25 (UTC), one conversation that crossed midnight. Re-verify by 2027-03-21, three months after the Claude Code probe, the interval `docs/handoff-nudge.md` uses for vendor behavior. Nothing raises this date when it lapses. The maintainer re-verifies by re-running the launches below on the then-current builds and updating this file.
- **Observed model per context:**
  - Claude Code, first run: `claude-sonnet-5-5` in the main context and in the subagent, with a 1,000,000-token window.
  - Claude Code, second run: `claude-haiku-4-5-20251001` in both, with a 200,000-token window.
  - Cursor: each `postToolUse` payload names its model and its host version as `headless`. Only `preCompact` names a model, `gemini-3.7-flash-low`.
- **How each result was read:** two readers derived each measured result independently from the raw captures, and they agreed on every result. Four things are exceptions:
  - What each Cursor Read returned rests on one session's report of its conversation, because no captured payload holds the returned text.
  - The account of how Cursor delivers a hook's payload rests on one session's diagnostic hook and log, not on the captures.
  - The results under "Earlier measurements carried forward" are one unrepeated reading.
  - The `session_id` on the subagent's `SessionStart` `compact` event rests on one reader.

## Method

### Generated files

All files are synthetic, written once per run under a scratch project outside any checkout.

- A **skill-parts file** is about 17,950 characters of 50-character hexadecimal lines (352 lines), each ending in a newline, with three labeled nonce lines of exactly 50 characters: `nonce-start:` on the first line, `nonce-middle:` on the middle line, `nonce-end:` on the last. A label's value is random hexadecimal. A whole Read counts only when its result holds all three nonces of its file.
- **`PROBE.md`** is the same, except that one 3,700-character line on line 11 takes the place of 72 ordinary lines, so the file stays near the same size. The line is opened by `nonce-long-head: <32 hex> ` and closed by ` nonce-long-tail: <32 hex>`. It has 281 lines and 17,981 characters.
- The project holds `PROBE.md`, `SUBPROBE.md`, `RANGED.md` and `FILLER_1.md` to `FILLER_7.md` under `.claude/skills/probe/parts/`, and ballast files `BALLAST_001.md` onward under `ballast/`. The first run generated none, the second 24. All are the same size as a skill-parts file.
- Every file is below the Read tool's 2,000-line default limit.

### Launches

Each launch is one `claude -p` process fed turns as stream-JSON:

```
claude -p --input-format stream-json --output-format stream-json --verbose \
  --session-id <uuid> --setting-sources project --strict-mcp-config \
  --max-budget-usd <remaining cap> --model <model> --agents '<one subagent definition>'
```

A resuming launch passes `--resume <seed session id>` in place of `--session-id`, and a forking launch adds `--fork-session`. The one subagent definition has the type `part-probe`, the tools `Read` and `Bash`, a prompt that says to do exactly what the instruction says in order and make one tool call per turn, and `model` `inherit`. The Agent call dispatches it by name only, with no `model` parameter.

Every plain turn begins with a tag naming its launch and step. Every whole-file Read turn says to Read "with the Read tool, whole, with no offset or limit". Each plain turn tells the agent to reply with only the word `DONE`. The ranged Read turn and the recall turns differ, as the lists below show.

- **Run 1, `sequence` launch**, on Sonnet:
  1. Read `PROBE.md` whole, then Read it again right after, with nothing between them.
  2. Dispatch the subagent to Read `PROBE.md` whole, then run `echo part-probe`.
  3. Read the seven filler files in order, then run `echo denier-probe`, which the denier denies after an 11-second sleep.
  4. `/compact`.
  5. Read `PROBE.md` and the seven fillers again in the same order, then Read `RANGED.md` with offset 5 and limit 10.
  6. `/clear`.
  7. Read `PROBE.md` whole.
- **Run 1, fork and resume**, on Sonnet, three launches:
  - Seed: Read `PROBE.md` whole, then a turn that calls no tool and replies with the start nonce.
  - Fork (`--resume` the seed, `--fork-session`): a no-tool turn that replies with the middle nonce, then a whole Read of `PROBE.md`.
  - Resume (`--resume` the seed): a no-tool turn that replies with the end nonce, then a whole Read.
  - Each recall asks for a different label, so no message in a conversation quotes the nonce its recall asks for.
- **Run 2, subagent launch**, on Haiku: one turn that Reads `PROBE.md`, then dispatches the subagent to Read `SUBPROBE.md` whole, then each ballast file in order, then `SUBPROBE.md` again.
- **Run 2, main-pressure launch**, on Haiku, turns sent over a pipe one at a time, the next sent only after the `result` that names the turn in flight: a whole Read of `PROBE.md`, then one turn per ballast file until the logger records a main-context compaction or the list runs out, then three closing turns that Read `PROBE.md` and the last two ballast files sent, older first.

Run 2 does not lower the automatic compaction trigger. Its contexts cross the trigger because the Read list fills the window.

### Hook registrations

The project's `settings.json` registers a logger command on `SessionStart`, `PreCompact`, `PostCompact`, `PostToolUse` with matcher `Read`, and `PreToolUse` with matcher `Bash`. It registers a denier beside the logger on `PreToolUse` `Bash`, with `onFailure` `block` and `timeout` 20. The denier allows every call at once except `echo denier-probe`, on which it sleeps 11 seconds, writes a completion file and denies with a fixed reason. The logger writes each event's input, unchanged, to its own file.

### Cursor

The logger is registered once for `postToolUse` and once for `preCompact`, each with the event name as an argument and a capture directory outside any git work tree, in the user-level `~/.cursor/hooks.json`. It keeps a `postToolUse` Read of the probe file and every `preCompact`. It drops the values of `cwd`, `workspace_roots`, `transcript_path` and any key naming an email, and it cuts every other path value to its last four components. One conversation, in order: a whole Read of the probe file, a ranged Read of the first five lines, a second whole Read as a control, the host's on-demand `/summarize` command, then a whole Read once more.

No adapter entry was registered during this capture. A first attempt with them registered had its first Read denied before any `postToolUse` fired, and captured nothing. Three pass-through entries, each counting its stdin bytes and printing `{}`, ran beside the logger on `beforeSubmitPrompt`, `sessionStart` and `preToolUse`. The one on `preToolUse` is the allow-all entry. At least one Claude Code hook still ran, and its source was not traced. The host's Claude Code import runs untranslated copies of such hooks (see `docs/cursor-adapter.md` § "What changes in Cursor"). Whether an imported gate ran during the capture is not established. No Read in the capture was denied.

### Reading rules

- A Read **returned content** when its result holds all three nonces of the file, and a **stub** when it holds a notice in place of file text.
- A context's **size at a turn** is the turn's `input_tokens` plus `cache_read_input_tokens` plus both cache-creation figures, from the assistant record's usage, one turn per request id.
- **Did text leave without an event:**
  - Turns split into segments at each compaction boundary and each session-id change, and are compared only inside one segment.
  - A turn's returned text is the character count of the results of the Reads it issued.
  - A segment's read rate `r` is the median, over turns whose Reads were all whole, of the next turn's rise in size divided by the turn's returned text. Its whole-file rise `m` is `r` times the median returned text of one whole Read.
  - A later turn's expected rise is `r` times the previous turn's returned text. Its shortfall is the expected rise minus its actual rise.
  - A turn loses text when its shortfall exceeds half of `m` and also exceeds the summed output tokens of the segment's earlier turns that carry a thinking block.
  - A segment needs two turns that issued only whole Reads, or it is skipped.

## Results

### After a compaction

- **A file Read before a compaction is re-attached by path only.** Each observed compaction boundary was followed by five `attachment` records of type `compact_file_reference`, each with `pathOnly` true and no file text. This held for a manual `/compact`, an automatic compaction and a subagent's own compaction. Whether a re-attached file's text also survived in the summary was not examined. The bullet below on preserved records covers one boundary. An invoked skill that the re-attach pool keeps returns with its text (see "Earlier measurements carried forward").
- **No largest re-attached file and no partial re-attach was observed.** No file returned whole by a re-attach, and no partial extent, because the attachments carry no text.
- **A re-Read after a manual `/compact` returned the whole file.** All eight re-Reads of the files read before the compaction returned all three nonces, though only five files were re-attached.
- **A re-Read after an automatic compaction returned the whole file.** All three rows (`PROBE.md` and two ballast files) returned all three nonces.
- **One of those three files had its first Read in the records the compaction preserved.** The boundary's `preservedSegment` chain held five records and `preservedMessages.allUuids` six uuids, five of which match records in the transcript. The sixth matches none, and what it names is not established. The first Read of the last ballast file sat in the preserved records, so its later re-Read is no evidence of a re-attach. The other two first Reads were before the preserved records.
- **A same-context second Read, with no compaction between, returned the whole file.**
- **A subagent's Read of a file its parent had already read returned the whole file.**
- **A subagent's own compaction** fired `PreCompact`, `PostCompact` and `SessionStart` with source `compact`, each carrying the subagent's `agent_id` and `agent_type`. The subagent's second Read of its first file, after its compaction, returned the whole file. The compaction fell at about 199,600 tokens on a 200,000-token window. Its `SessionStart` `compact` event carried the same `session_id` as that subagent's Reads and the main context's Read.

### One compaction of real skill parts

This is a separate observation that did not use the nonce method above, so it does not move the re-verify date. It comes from one interactive session on Claude Code 2.1.358 with `claude-sonnet-5-6`, 2026-12-30 (UTC), and one manual `/compact`.

- **Two of ten Read files were re-attached, both by path alone.** The ten were `code-review/SKILL.md`, its eight parts and one other skill file. The two were `parts/SPAWNING.md`, 12,755 characters, and the other skill file, 6,731 characters.
- **The 6,731-character file's token count was not measured.** The turn that Read it raised the context by 5,940 tokens, and that rise also covered other loaded text.
- **A re-Read of each of the eight parts returned it whole.** Each returned text, line-number prefixes aside, had the part's full character count, 4,297 to 18,060. No result was an unchanged-file stub.

### Session events

- **`clear`:** `SessionStart` with source `clear` and a new session id. The Read after it returned the whole file.
- **`fork`:** `SessionStart` with source `fork`, a session id different from the seed's. The fork's recall held the seed's Read. Its own Read returned the whole file.
- **`resume`:** `SessionStart` with source `resume` and the seed's session id, kept. The resume's recall held the seed's Read, and its Read returned the whole file.
- **Subagent Read logging:** the subagent's `PostToolUse` Read and its `PreToolUse` Bash each carry `agent_id`, the same one, and the main context's session id.
- **Session-id check:** every logged `session_id` and non-empty `agent_id` passed `_lib_valid_session_id_component`, in both runs.

### Hook timing and reading

- **A hook `timeout` of 20 outlasts an 11-second handler.** The denier completed and its fixed reason reached the tool result. What the harness does at the timeout was not probed.
- **A 3,700-character line came back whole** in a whole-file Read: both the head and tail nonces were in the result.
- **A whole-file Read's result is longer than the file.** The hook's `file.content` was 17,981 characters for `PROBE.md`, and the transcript's tool result 19,001, which includes the line-number prefixes.

### Whether text left a context without an event

In the three contexts below, no turn lost text by the rule above: the largest shortfall was 127 tokens, against a threshold of about half a whole-file rise. The Sonnet context never reached an automatic compaction. No other Claude Code context, and no Cursor context, was measured for this.

| Context | Segments | Whole-file rise `m` | Largest shortfall | Result |
| --- | --- | --- | --- | --- |
| Sonnet, `sequence` main, before `/clear` | 2, split at the manual compaction | about 12,740 tokens | 122 tokens, threshold about 6,370 | below pressure: its only compaction was manual |
| Haiku, subagent | 2, split at an automatic boundary | about 11,670 tokens | 84 tokens, threshold about 5,840 | none |
| Haiku, main-pressure main | 2, split at an automatic boundary | about 11,650 tokens | 127 tokens, threshold about 5,830 | none |

The read rate `r` was 0.66 on Sonnet and 0.605 on Haiku. The subagent's boundary fell at 199,620 tokens before and 6,958 after. The main-pressure boundary fell at 195,002 before and 10,020 after. Sonnet's turns carried no thinking blocks, and every Haiku turn did.

A whole-file rise of about 11,650 to 12,740 tokens for a file of about 18,000 characters is about 1.4 to 1.5 characters per token, so a four-characters-per-token estimate undercounts this hexadecimal text about threefold. Do not reuse these figures as the cost of other files. The cause is not established.

### Earlier measurements carried forward

These come from the plan revision that preceded the measurements above, which records them in the assumption ledger of `.claude/plans/skill-decomposition.md`. They were taken once on Claude Code 2.1.353 and not repeated here. Tokens were estimated as characters divided by four, and the content of the skills measured is not recorded in this file. The estimate was about threefold low for the hexadecimal text measured above. Its error for these skills is not known.

- After an automatic compaction, the pool that re-attaches invoked skills held about 25,000 estimated tokens, bounded between 23,982 and 28,482 by two runs.
- After a manual `/compact`, the pool held about 72,000 to 76,000.
- A manual `/compact` kept a 39,983-character skill whole, with no cut. This disagrees with the cut at 20,000 UTF-16 units that `docs/design-decisions/skill-character-cap-for-compaction-reinjection.md` § "Why 19,000" records on 2.1.337, also after a manual `/compact`. The disagreement is unresolved. This reading was ad hoc, so it cannot tell a vendor change from a method difference and does not show that the cut moved.
- Re-invoking a skill with unchanged content added only a short already-loaded note. Re-invoking a dropped skill returned its whole body. Either moved the skill to most recent.

## Observed shapes

Key paths with JSON types, from both Claude Code runs together (86 hook events). No id, path or returned text is copied.

### Claude Code

- `PostToolUse` (Read), 68 events, 41 from the main context and 27 from a subagent. Keys: `cwd`, `duration_ms` (number), `effort.level`, `context_window.context_window_size` (number), `hook_event_name`, `model`, `permission_mode`, `prompt_id`, `session_id`, `tool_name`, `tool_use_id`, `transcript_path`, `tool_input.file_path`, and `tool_response`. A subagent's event adds `agent_id` and `agent_type`.
- `tool_response` is `{type, file}`. `type` is a string. `file` is `{content (string), filePath (string), numLines, startLine, totalLines (numbers)}`.
- **A whole, a ranged and a stubbed Read:**
  - A whole Read has only `file_path` in `tool_input`, and `numLines` equals `totalLines` with `startLine` 1: 67 events.
  - A ranged Read adds `offset` and `limit` (numbers) to `tool_input`, and `numLines` is less than `totalLines`. The response keeps the same keys: 1 event.
  - No stub was observed. Every response held `file.content` as the file's text, and none was shorter than 400 characters. There is no stub text to record.
- `PreToolUse` (Bash): `tool_input.command` and, in the main context, `tool_input.description` (strings), the same context keys as `PostToolUse`, and `agent_id` and `agent_type` for a subagent.
- `SessionStart`:
  - `startup` and `clear`: `cwd`, `hook_event_name`, `session_id`, `source`, `transcript_path`.
  - `compact`: those, plus `model` and `prompt_id`, and `agent_id` and `agent_type` for a subagent's own compaction.
  - `resume` and `fork`: the startup keys, plus `context_tokens` (number), `estimated_cache_write_usd` (number), `prompt_cache_likely_expired` (boolean) and `seconds_since_last_response` (number).
- `PreCompact`: `cwd`, `hook_event_name`, `prompt_id`, `session_id`, `transcript_path`, `trigger` (string), `custom_instructions` (null), and `agent_id` and `agent_type` for a subagent. `PostCompact` has the same keys, with `compact_summary` (string) in place of `custom_instructions`.
- Transcript compaction records: a `system` record of subtype `compact_boundary` with `compactMetadata` holding `trigger`, `preTokens`, `postTokens`, `preservedSegment` and `preservedMessages.allUuids`, and `attachment` records of type `compact_file_reference` with a boolean `pathOnly`.

### Cursor

- **`postToolUse`**, four events, all Reads:
  - Keys: `conversation_id`, `generation_id`, `session_id`, `tool_use_id` (strings), `model_id`, `cursor_version` and `model` (strings, all `headless`), `duration` (number), `hook_event_name`, `tool_name`, `tool_input`, `tool_output`, `transcript_path`, `user_email` and `workspace_roots`. The last three were dropped before writing, so their original types are unknown.
  - `tool_input` is `{file_path}` and nothing else. **A ranged Read carries no `offset` or `limit`** in these four payloads. The logger cut `file_path` to its last four components before writing, so its original form is unknown.
  - `tool_output` is a string that parses as JSON into `{file_path, content_length}`. Its `file_path` is absolute, so it holds the home directory. The logger's path cut does not reach it.
  - **None of the four payloads holds the text a Read returned**, so no payload shows what a Read returned. No stub was observed, and whether `content_length` would reveal one is not established. The conversation was the only evidence of what came back. Cursor's other Read events, such as `beforeReadFile`, were not probed for this.
  - A ranged Read differs from a whole one only by `content_length`: 254 for the first five lines, against 17,981 for the whole file. Telling them apart needs the file's size.
- **`preCompact`**, one event on an on-demand summary:
  - Keys: `context_tokens`, `context_window_size`, `message_count`, `messages_to_compact` (numbers), `context_usage_percent` (number), `is_first_compaction` (boolean), `trigger`, `model`, `cursor_version`, `hook_event_name`, the three ids, and the three dropped keys. It has no `tool_*` or `duration` keys and no `model_id`.
  - `trigger` named the manual kind. The window was 256,000 tokens.
- **Ids:** one session id and one conversation id across all five events. The four Reads shared one generation id. `preCompact` had its own, and the Read after it returned to the first.

## Cursor results

- **`preCompact` fired on an on-demand summary.** The host's `/summarize` command, typed in the chat input, ran once and the conversation showed a "Chat context summarized" line. The host shows no hooks view or log, so the entry's registration was witnessed by its firing.
- **A whole-file Read after the summary returned the whole file**, as the control Read before it did. The agent quoted the start, middle and end nonce values from the Read after the summary, and they match the file. The result matches the control, so it is not attributed to the summary. The first three Reads each returned what the conversation showed: the whole file, the five requested lines, the whole file.
- **An entry added to the user-level `~/.cursor/hooks.json` fired.** No other hooks-file location was probed.
- **`conversation_id` and `session_id` both passed the session-id check.** The adapter's shim takes a call's session id from `parent_agent_id` when the payload carries one and from `conversation_id` otherwise, and never reads `session_id`. The captured payloads carry no `parent_agent_id`.

### How the host delivers a hook's payload

The host appended the payload to the hook's command text as a here-document (`<<'CURSOR_HOOK_EOF'`) and ran the whole text with `bash -c`. A here-document feeds only the command it is attached to, here the last one in the text. An entry that is one simple command, such as the logger, receives the payload. An entry made of a guarded sequence ending in a different command, such as the adapter's `{ out=$(... shim ...); } ...; exit 2`, gives its first command an empty stdin. The adapter's shim then read zero bytes, and each entry that gates a call on the shim's answer denied it with `payload-malformed`. An entry that only informs, not gates, did nothing.

- **Observed**, on `beforeSubmitPrompt`, by a diagnostic hook that recorded its parent process's command line (a `bash -c` command whose text ends in the here-document and its `CURSOR_HOOK_EOF` delimiter) and the byte count of its own stdin.
- **Inferred**, for `sessionStart` and `preToolUse`: the adapter's own log shows `payload-malformed` outcomes with an empty size field for shim entries registered on both.
- **Not established:** which host change introduced this delivery, and whether the host emits every other event the same way.

Two risks to a single-command hook are untested:
- A payload line equal to `CURSOR_HOOK_EOF` ends the here-document, and bash then runs the rest of the command text as further commands. Whether a payload can contain such a line is not established.
- A large payload rides inside the command text, so a limit on its size could apply. What happens at that limit is not established.