# transcript-analysis.py architecture

This is the contributor-facing counterpart to the CLI reference ([`docs/transcript-analysis.md`](transcript-analysis.md)
and the files it lists): where each piece of `transcript-analysis.py`'s logic lives, not what each subcommand does.

`transcript-analysis.py` stays a plain top-level script at its own path — every existing caller
(the hook nudge, the `/transcript-analysis` skill, a contributor's own shell history) keeps working
unchanged. Its body imports `build_parser()` and `main()` from `transcript_analysis/cli.py`, re-exports
both, and calls `main()`. Everything else lives in the `transcript_analysis/` package
(`claude/.claude/scripts/transcript_analysis/`).

`cli.py` imports the command-group modules, and no package module imports `cli.py`.
A command-group module may import another by module (attribute access). In the current import graph
among the review modules, `review_rounds.py` imports no other command-group module, and `reviewer_yield.py`
imports only `orchestrator_spawns.py` and `review_rounds.py`. `review_trace.py` imports `reviewer_yield.py` (for
`_is_reviewer_subagent_type`) and `skill_invocation.py` (for `_normalize_skill_name`), and it imports
`review_rounds.py` for the reads listed in the `review_trace.py` section below.
`friction_count.py` imports `fail_seq.py` (for `TEST_RUNNER_RE` and `FAILED_RE`) and `struggle.py` (for
`STRUGGLE_PHRASES`), and `user_input.py` imports `struggle.py` (for `STRUGGLE_PHRASES`) and
`review_rounds.py` (for `_SLASH_COMMAND_RE`).
`turn_shape.py` imports `denials.py` (for `_drop_denial_command_flag_values`).
`context_composition.py` imports `read_scope.py` (for `_READ_SCOPE_CHARS_PER_TOKEN`) and `subagents.py` (for `_MCP_TOOL_BUCKET_LABEL`).
`build_parser()` registers every subcommand by calling its owning module's `_add_<command>_subparser` from
`cli.py` at that command's place in registration order.
Each module's own registration binds `set_defaults(func=...)` to its own handler.
A test that needs to steer a command patches the module whose binding the
handler reads at call time, not `cli.py`.

## The package

### `corpus.py`

JSONL transcript read/parse and session iteration: `iter_sessions`, `read_session_file`,
`SUBAGENT_SUBDIR` (the `<session_id>/subagents/*.jsonl` split-transcript convention),
`CONVERSATION_RECORD_TYPES` (the record types a walk over `message.content` must filter to), `_parse_ts`,
`_session_source_files` (one session's main file, then its sorted subagent files), `_branch_prefilter`
(the `--this-repo` `--branches` skip of a session no filtered name can match), and
`_index_subagent_dispatches` (one session's toolUseId → paired subagent `.jsonl`/requested-model
join). The harness writes every nested dispatch's `.meta.json` into the session's own flat
`subagents/` directory. One session's index therefore also resolves a dispatch spawned from inside
another subagent. `review_rounds.py`'s nested-dispatch descent reuses it. No dependency on scope
resolution, redaction, or pricing — every other module builds on this one.

Also owns `split_command_segments` (tokenize a raw shell command, then split on `&&`/`||`/`;`/`|`)
as the shared command segmenter.

Also owns the archived-generation registry: `_register_archived_generation` records which generation of an archived
file a session enumeration picked, and `generation_path` returns it, so every later read of that session's plain path
opens the same bytes.

### `scope.py`

Scan-root and project-scope resolution: `PROJECTS_DIR`, `resolve_scan_roots`,
`print_resolved_scope`, the `--this-repo` project-slug machinery, and the multi-root
`--config-dir` resolution cost-family subcommands share (`_resolve_cost_roots`,
`_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`).

`scope.py` also owns `_add_project_scope_args`, which registers the mutually exclusive
`--projects`/`--this-repo` flags on a subparser. `_resolve_project_scope` reads the `this_repo`
attribute that function defines. `review-cost-by-size` also reads it, and never calls `_resolve_project_scope`. `_add_extra_config_dirs_arg` registers the repeatable subcommand-level
`--config-dir`, whose `extra_config_dirs` values `_resolve_cost_roots` reads.

`scope.py` also owns the shared `--no-redact` refusal. `_refuse_no_redact_above_one_root` exits 2 when the flag
meets more than one root. `resolve_redaction` calls it and returns whether the subcommand redacts. Nine of the ten
subcommands that register `--no-redact` read their decision through `resolve_redaction`. `cost` reads `redact` directly
and calls only `_refuse_no_redact_above_one_root`. Both root resolvers (`resolve_scan_roots`, `_resolve_cost_roots`)
call `_refuse_no_redact_above_one_root` on the roots they return.

`scope.py` also owns `_iso_date`, the argparse `type=` validator for every YYYY-MM-DD flag, which
`_parse_absolute_window_args` relies on.

Read reassignable module globals (`scope.PROJECTS_DIR`, `scope.config_dir`,
`pricing._usage_drift_warned`) via attribute access, never `from module import NAME` — the latter
binds at import time and misses later reassignment or monkeypatching.

### `session_scan.py`

The `--this-repo` admission rule, session iteration over scan roots and their transcript archives with its scan-gap
record, and transcript counting and root attribution. `scope.py` and `redaction.py` import it, not the reverse. Its
callers pass the scan roots.

`session_scan.py` also owns the live-then-archived merge. `iter_root_sessions` enumerates a single root when no scan gaps are counted,
and the multi-root iterators merge each root's archived sessions after its live ones through
`_iter_archived_root_sessions`. `resolve_transcript_archives` and `classify_transcript_archives` are the HOME seam
(`_archive_home`) over `archived_sessions.py`.

Also owns `_redaction_ordinals` — kept here instead of `redaction.py` because the iterators here call it and
`redaction.py` imports this module, so defining it there would close an import cycle.

### `archived_sessions.py`

One account's branch-records transcript archive, for the readers. It imports only `_branch_records` and `corpus`.
`classify_root_archives` classifies each scan root's archive into one of five outcomes (`none`, `unresolvable`,
`unmounted`, `unreadable`, `present`) once per config dir per process, and keeps the result.
`resolve_root_archives` turns a refusing outcome into the `transcript-analysis:` refusal line and its exit code.
The refusal constants and `ARCHIVE_GAP_NOTE`, which both scan-gap refusals carry, live here.
`archived_sessions_in` lists one archived slug directory and maps each session id to its newest generations, or to `GAP` (see its docstring).
`scanned_archive_for` answers which kept archive holds a path, for account attribution, the ledger lookup and
`period_cost.py`'s and `cost.py`'s coverage exclusions.

### `cwd_scope.py`

The `--this-repo` arm for sessions filed above this repo's worktrees. `ancestor_cwd_scope` returns the project-dir
names of the ancestor directories and the per-record `cwd` containment filter. The same result keeps each filtered
session's branches with their homes, which `session_scan.py`'s reader reads from all the session's records before the
filter drops any.
`cwd_scope.py` also owns the path tests of
detached-`HEAD` attribution (`head_turn_ran_in_branch_checkout`), the `.claude/worktrees/` path helper that test shares
with `period_cost.py`, and the `cwd` helper that `branch_attribution.py` and `period_cost.py` call. It imports no other
package module, and `scope.py` passes it the slug rule.

### `branch_attribution.py`

The per-record branch attribution that the consumers listed under "Pre-branch default-branch attribution" in
`docs/transcript-analysis-attribution.md` share: `_session_branch_context` (built once per session), `_main_thread_branch` (a
main-thread record's branch after the detached-`HEAD` step, which positional consumers carry forward),
`_attributed_branch` (the timeline step for sidechain records, then the pre-branch step) and
`_attribute_carried_branch` (the pre-branch step alone, for positional consumers).
The rules themselves are documented in `docs/transcript-analysis-attribution.md` under "Subagent attribution",
"Detached-`HEAD` attribution" and "Pre-branch default-branch attribution".
`session_scan.py` imports it, not the reverse.

### `redaction.py`

Project-label pseudonymization: the redact map (`_build_redact_map`), the corpus fingerprint,
and session/branch/subagent-type label assignment. Reads `scope` and `session_scan` by attribute access, per the
discipline above. Also imports
`render._sanitize_table_cell` directly (not by attribute access, since it's a pure function with
no reassignable state) to strip control characters from a `--this-repo`-disclosed raw label
before it reaches a table row. No cycle: `render.py` stays a leaf with no dependency back on
`redaction.py`. `subagents.py`'s `cmd_subagents` and `subagent_mix.py`'s `cmd_subagent_mix` also
call `render._sanitize_table_cell` on their single-root labels, and `cmd_subagents` also calls it
on its `tool_name` column. Every `gitBranch`/`subagent_type`/`tool_name` value these two
subcommands print is therefore control-character-sanitized unconditionally, regardless of the
`--this-repo`/multi-root disclosure gating described above. The model-mix table's `Declared` column is a deliberate
exception: it's read from a local agent-definition file's own `model:` frontmatter, not from
transcript content, and is left unsanitized on the theory that a local file's trust boundary
differs from a remote model/subagent/MCP-tool-result's.

Also owns the `--this-repo` subagent_type disclosure allowlist:

- `_BUILT_IN_AGENT_TYPES` — the Claude Code built-in `subagent_type` values present in every
  install.
- `_REPO_AGENT_DEFINITIONS_DIR` — this repo's own tracked `agents/` directory, `None` when the module is outside the checkout layout.
- `_repo_tracked_agent_type_names` — the stems of every `agents/*.md` file that directory
  git-tracks, unioned with `_BUILT_IN_AGENT_TYPES`.

`subagent_mix.py`'s `cmd_subagent_mix` and `cmd_cost_counts`, `read_cost.py`'s `_read_cost_report` and
`reviewer_reads.py`'s `_reviewer_reads_report` call
`redaction._repo_tracked_agent_type_names` (attribute access) to gate which raw `subagent_type`
values a `--this-repo` report may disclose versus fold into a withheld row. `reviewer_yield.py`'s
`cmd_reviewer_yield` calls `redaction._untracked_agent_type_labels` (attribute access) under `--redact`,
which keeps each tracked name and numbers every other name `agent-type-<N>`.

It also owns `_repo_tracked_skill_names`, the skill-name allowlist `skill_reinjection.py` prints against, taken from this
module's own checkout, never the working directory. Both allowlists' `git` calls run without the variables in
`_REPOSITORY_LOCATING_GIT_VARIABLES`, such as `GIT_DIR`.

### `pricing.py`

Rate tables, per-turn dollar pricing (`_price_turn`), token counts, context-window sizing, and
`dedup_turns_by_request_id` (collapsing Claude Code's one-record-per-content-block write pattern
into one record per API call). Self-contained: no dependency on `scope.py` or `redaction.py`.
`_dedup_session` is the per-session step that `cost.py`'s report loop and `session_pricing.py` share:
it deduplicates one session's records and returns its subagent-spawn count, its sidechain
assistant-turn count, and whether any merged run's usage drifted during that call. `_rate_expired` is
the re-verify-by staleness rule both apply.
`read_cost.py` consumes `_cache_read_equivalent_weights`.

### `session_pricing.py`

Per-session, per-UTC-day pricing for importers outside this repository: `price_sessions_by_utc_day`,
its frozen result dataclasses `SessionSpend` and `SessionPricingResult`, and `SessionPricingError`.
Each field's meaning is in its dataclass's docstring. It reads each session with
`corpus._read_session_file_partitioned`, deduplicates it and collects its drift-canary inputs with
`pricing._dedup_session` (the step `cost.py`'s report loop also calls), checks usage with its own
strict token-field validator, built on `input_checks.is_non_negative_integer`, and prices each turn with
`pricing._price_turn`. It imports only `corpus`, `input_checks` and `pricing` from the package, by module (attribute
access), plus the standard library.
It reads each path in `session_paths` as given and derives `<stem>/subagents` from it, so a `sessions --paths` line
ending in a UTC stamp has no such directory and its subagent spend is silently left out.

**Import path.** Append `<config-dir>/scripts` to the end of `sys.path`, where `<config-dir>` is the
Claude Code config directory this repo is stowed into. Then run
`from transcript_analysis import session_pricing`. Do not insert the directory at the front: it also
holds top-level modules and packages such as `tests`, `_config` and `_config_dir`, which would then
shadow an importer's own modules of the same name. The module needs only the standard library and the
Python version `README.md` requires.

**Stability promise.** This is the only module in `transcript_analysis` with a stability promise.
Every other module, and every underscore-prefixed name anywhere in the package, may change without
notice. The promise covers:

- the names in `session_pricing.__all__`;
- the parameters of `price_sessions_by_utc_day`;
- every field of `SessionSpend` and `SessionPricingResult`, with its type and documented meaning;
- the `SessionPricingResult.format_drift_detected` property;
- `SessionPricingError`, its `session_index` attribute, and its index-only message;
- the error contract and the stderr contract below.

The promise covers reading named fields. Constructing these types, relying on field order, hashing a
result, mutating its day maps, and comparing or serializing whole results (for example with
`dataclasses.asdict` or `repr`) are outside it.

A new public name, a new result field, or a new keyword-only parameter with a default is an additive
change. Any other change to the list above is a breaking change, and so is removing this module. A
breaking change updates the pins in `tests/test_transcript_session_pricing.py` and states the break in
this section.

**Breaking change: `unpriced_models` now defaults to populated.** `price_sessions_by_utc_day`'s
keyword-only `include_unpriced_model_ids` parameter changed from default `False` to default `True`.
A caller that wants `unpriced_models` withheld must now pass `include_unpriced_model_ids=False`.
The `unpriced_model_count` field reports the count either way. This default diverges from `cost.py`'s
own tiering for the identical model-ID exposure risk, a deliberate tradeoff rather than an oversight.
See `cost.py`'s `_print_excluded_spend_banner` docstring for that tiering's own rationale.

**Breaking change: `usage_drift_detected` no longer compares some all-zero `<synthetic>` records**, as its field description states, so `format_drift_detected` narrows with it.

**Error contract.** `price_sessions_by_utc_day` raises `ValueError` when `start` is after `end` or a
path cannot be passed to the operating system (it contains a NUL byte or does not encode in the
filesystem encoding), and `TypeError` for a wrongly typed argument, before it reads any session.
It raises `SessionPricingError` for the first session it cannot read, deduplicate, validate or price,
and reads no later session. An assistant turn with a non-empty usage object and a truthy non-string
timestamp fails its session this way. A malformed usage object fails its session even on a turn
outside `[start, end]`. A missing or unreadable main file is not an error: it comes back
as `main_file_readable=False`. A `SessionPricingError` does not say whether the session's content is
malformed, claude-config failed while processing it, or the environment failed. `__cause__` holds the original
exception for diagnosis; its type and text are outside the promise. Any other exception signals a
claude-config defect or a failing environment.

**Stderr contract.** `price_sessions_by_utc_day` writes nothing to stdout or stderr itself. The
`pricing.py` functions it calls may write four lines to stderr:

- a usage-drift warning starting `WARNING: requestId `, at most once per process;
- a merge notice starting `NOTICE: non-contiguous requestId run merged -- `, at most once per process;
- a merge notice starting `NOTICE: non-contiguous requestId run rejected -- `, at most once per process;
- a subagent-format warning starting `WARNING: subagent spawns detected in main thread`, at most once per call.

Each of the first three names one requestId, copied from the transcript with control characters
escaped and no limit on its length. Only these prefixes are stable; the rest of each line may change.
After a process has printed the usage-drift warning it prints it no more, but each call's
`usage_drift_detected` still reports that call's own sessions.

**What the output can disclose.**

- The fixed text of the four stderr lines names no transcript path, session ID, project slug, config
  directory, or model ID.
- The requestId in the first three lines, described in the stderr contract, is the one
  transcript-supplied substring on stderr, so treat those lines as carrying untrusted text.
- `str()` of a `SessionPricingError` names only `session_index`.
- `__cause__`, `__context__` and tracebacks are outside this guarantee and may carry a path or
  transcript content. Record only `session_index` and the exception class in output you share.
- `unpriced_models` is the only result field whose strings come from transcript content, and it is empty
  only when the call passed `include_unpriced_model_ids=False`.
  - Its entries are `message.model` values, verbatim, and are untrusted transcript text of any length.
  - Pass `include_unpriced_model_ids=False` when the caller has nowhere safe to put that text. A model
    ID can carry an account-identifying pre-announcement name when the account has early access to an
    unreleased model.
  - Also escape entries before rendering.
  - `unpriced_model_count` carries no transcript content and is always populated. Prefer it over
    `include_unpriced_model_ids=True` wherever only the count is needed.

**Trust in inputs and results.** `session_paths` are not confined to a root, and symlinks are followed.
`main_file_readable` and the results reveal whether a path is readable. A FIFO blocks the read, and an
endless device file such as `/dev/zero` grows memory without bound, which a timeout does not stop. Pass only
paths whose directories nobody else can write. The call also reads each path's `<stem>/subagents/*.jsonl`, so
checking `session_paths` alone is not enough. Every result derives from unauthenticated transcript text, and its integers are
unbounded.

### `render.py`

Small display-formatting and text-normalization helpers with no state of their own: model-family
labels (`_fam`), markdown/table rendering, `_content_text`, `_fmt_usd`, `_pct_of`,
`_strip_task_notifications`, `_is_main_thread_user_text`, `_is_task_notification`,
`_is_fresh_user_prompt`. It also holds the user-record origin atoms: `HUMAN_ORIGIN_KIND` with
`_has_human_origin`, `NO_ORIGIN_PROMPT_MARKERS` with `_has_headless_markers`, `_is_interrupt_marker`,
`_is_interpretable`, the check that a record's message and text blocks are readable, and
`_first_command_args` with its two tag constants. Self-contained.
`_is_fresh_user_prompt` has its one definition here, built
on the other two predicates; `judgment_pair.py`, `review_rounds.py`'s round-window detection, and
`period_cost.py`'s review windows read it, as do `user_input.py` and `compaction-context.py` (see
"Sibling scripts").
`rearm_backtest.py`'s boundary detection reads
`_is_main_thread_user_text`, which also accepts a task notification.

### `cost.py`

The cost command family: `cmd_cost`, `cmd_cost_trend`, and every helper used only by them —
corpus-wide dollar-cost reporting by token class/model ID/thread/account/project
(`_cost_report`), and per-ISO-week cost-trend accumulation (`compute_cost_trend_data`,
`_cost_trend_report`). The first command-group module in the package, not a leaf: it imports
its package dependencies by module (attribute access), matching
the cross-module discipline every other package module already follows. `compute_cost_trend_data`
is the one public (non-underscore-prefixed) name here, read by `cost_ledger.py` as
`cost.compute_cost_trend_data` — a normal cross-module package read. It returns two dicts keyed by
ISO week: the dollar figures, which hold only weeks with a priced turn, and what those figures leave
out (unpriced turns, unpriced tokens by model, turns with malformed usage).
`cli.py` imports no public (non-underscore, non-`cmd_`) name from `cost.py` by name;
`test_transcript_analysis_cost_import_direction.py` pins that.
`_add_cost_subparser` and `_add_cost_trend_subparser` are the two names `build_parser()` reaches bare.

### `reviewer_yield.py`

The reviewer-yield command family: `cmd_reviewer_yield` and every helper used only by it —
joining each main-thread reviewer-agent dispatch to its own subagent transcript, classifying its
verdict (findings-found/zero-finding/unclassified), and scoring cited-path edit overlap
(`compute_reviewer_yield_data`). It also scores the reviewers that a main-thread `review-orchestrator` dispatch runs,
read from the orchestrator's own transcript through `orchestrator_spawns.py`. That nested population is the reviewers
of every agent type in `review_rounds._ROUND_OPEN_AGENT_SKILLS`, which holds `review-orchestrator` alone today, and a
reviewer nested under any other subagent type is out. Imports `corpus`, `orchestrator_spawns`, `pricing`, `redaction`,
`render`, `review_rounds`, `scope`, and `session_scan` all by module (attribute access), matching `cost.py`'s convention. `compute_reviewer_yield_data` is the one
public name here. Other modules read these names from it:

- `cost_ledger.py`: `compute_reviewer_yield_data`, the verdict, active-floor and
  insufficient-data constants, the two line builders (`_orchestrated_active_share_line`,
  `_orchestrator_coverage_line`), and the two record-time predicates (`_in_dispatch_window`,
  `_is_at_or_after`). It also indexes the returned dict's `transcript_read_errors_file_present`,
  the count of failed reviewer reads whose file still exists.
- `reviewer_reads.py`: `compute_reviewer_yield_data`, the verdict and insufficient-data constants, and
  `_is_reviewer_subagent_type`. It also indexes the three orchestrator coverage keys
  (`orchestrator_transcripts_read`, `orchestrator_transcript_read_errors`,
  `orchestrator_reviewer_dispatches_unresolved`) in the dict `compute_reviewer_yield_data` returns.
- `review_trace.py`: `_is_reviewer_subagent_type`.
- `subagent_mix.py`: nothing.

Every name read this way goes through `reviewer_yield.<name>` (attribute access).
`_add_reviewer_yield_subparser` is the one name `build_parser()` reaches bare.

### `review_rounds.py`

The review-round-cost command family: `cmd_review_round_cost` and every helper used only by it —
per-branch review-round-window detection across three invocation shapes (the `Skill` tool_use, the
`/slash` tag, and an `Agent`/`Task` spawn of a `review-orchestrator`), and recursive per-round
subagent dollar attribution via `corpus._index_subagent_dispatches`' toolUseId join (`compute_review_round_costs`). Also exports `compute_review_round_counts`, a
count-only sibling reusing the same detection helpers to produce per-skill round counts with no
pricing, no dispatch index, and no recursion — `subagent_mix.py`'s `cmd_cost_counts` calls it as
`review_rounds.compute_review_round_counts` for the `### Review rounds` half of its output. Imports its package
dependencies by module (attribute access), matching `cost.py`'s convention — deliberately no
`cost.py` import: a round's own branch is its opening record's `branch_attribution._main_thread_branch`, carried forward
when absent and passed through `branch_attribution._attribute_carried_branch`, and every record inside that round's
window is attributed to it, never `branch_attribution._attributed_branch`'s sidechain timeline step, which a
main-thread round-opening record never needs. `REVIEW_SKILLS`, `REVIEW_ROUND_RULE`, `COMPARABLE_ROUND_RULES` (the rules whose cells `ledger_rounds.py`, `pr_cost.py` and their consumers read together), `compute_review_round_costs`, `compute_review_round_counts`, `detect_round_windows`,
`spawn_round_skill`, and `round_opened_by_spawn` are the public names here. `compute_review_round_costs`
is read by `pr_cost.py`. `spawn_round_skill` maps a spawn block to the
review skill it opens (`orchestrator_spawns.py` is its consumer), and `round_opened_by_spawn` reports
whether a record's round came from a spawn block rather than a `Skill` block (the review-bench
miner's round filter and `routing_guard.py`'s per-round `spawn_open` flag are its consumers).
`REVIEW_SKILLS` is read by:

- `judgment_pair.py`: judgment-pair's `--skills` default.
- `pr_cost.py` and `pr_cost_export.py`: the skills a `review_rounds` cell holds.
- `subagent_mix.py`: its round filter and the round-count table keys.

`_round_skill_name` and `_SLASH_COMMAND_RE` are read by `review_trace.py`:
`_round_skill_name` for its `REVIEW_TRACE_SKILLS` membership test and `--skill` filter comparison, and
`_SLASH_COMMAND_RE` to extract a `/slash`-invoked skill name before `_round_skill_name` normalizes it.
`_SLASH_COMMAND_RE` is also `skill_invocation.py`'s `/slash` pattern, and this is its one definition.
`period_cost.py`, `user_input.py` and `compaction-context.py` (see "Sibling scripts") read it as well.
`detect_round_windows` is public (no leading
underscore) for a separate reason: `author_outcome.py` is a second consumer, reading only each
window's own `open_idx`/`skill`. `review_trace.py`, `reviewer_yield.py` and `routing_guard.py` are further ones.
`_add_review_round_cost_subparser` is the one name `build_parser()` reaches bare.

### `review_cost_by_size.py`

The review-cost-by-size command: `cmd_review_cost_by_size`, its `_add_review_cost_by_size_subparser`
registration, and every helper used only by it. It reads each kept PR's `code-review` rounds from
`ledger_rounds.read_ledger_prs`, which re-prices them, and prints aggregates, ledger diagnostics and per-PR
rows. Imports `gh_cli`, `ledger_rounds`, `pr_cost_ledger`, `render`, and `scope` all by module (attribute access).
`cli.py` reads `_add_review_cost_by_size_subparser` bare. The aggregation and the diagnostics are separate functions
so tests can feed each one literals.

### `orchestrator_spawns.py`

The shared find-and-read of a main-thread `review-orchestrator` spawn's own transcript:
`iter_spawn_transcripts` yields one `SpawnTranscript` (spawn index, `tool_use_id`, round skill, parsed
records) for each spawn block that `review_rounds.spawn_round_skill` maps to a review skill, on each
assistant record at a caller-passed round-open index. It locates each transcript through
`corpus._index_subagent_dispatches`' `toolUseId` join. The records are not deduped by `requestId`.
Each caller keeps its own projection of them. `author_outcome.py` and `reviewer_yield.py` are its callers. Imports `corpus` and
`review_rounds` by module (attribute access). Its tests live in `tests/test_transcript_orchestrator_spawns.py`.

### `author_outcome.py`

The author-outcome command family: `cmd_author_outcome` and every helper used only by it —
for each `--agent`-typed dispatch (default `code-writer`), joins it to the `code-review` round
that judged its diff (`compute_author_outcomes`), by completion-index ordering against
`review_rounds.detect_round_windows`' own `open_idx`, and classifies the outcome by reading that
session's own review-narrative-ledger rows through `review_ledger`. See `docs/transcript-analysis-reviewers.md`'s
author-outcome section ("Ledger lookup") for the attribution rules and the residual gaps they
still leave. `_round_blocks` groups a session's rows into blocks, and the k-th round-open takes
the k-th block by rank, not by `round` value. The transcript is still the sole source for
round-open positions, dispatch completion ordering, and the `marker.sh write code-review` Bash
`tool_use` signal (`_is_clean_marker_write`). For a main-thread
`review-orchestrator` round-open, `_orchestrator_spawns` also projects that spawn's own
transcript, when it has readable records,
into a `_OrchestratorSpawn` of derived facts (the marker-write facts and the nested `--agent`
dispatches). It reads each transcript through `orchestrator_spawns.iter_spawn_transcripts`, which
locates it through `corpus._index_subagent_dispatches`' `toolUseId` join.

See `_lib.sh`'s own `_lib_acquire_append_lock`/`_lib_append_json_line_locked`
docstrings for the append-lock mechanism `review-ledger.sh`'s
write depends on.

Imports `corpus`, `input_checks`, `orchestrator_spawns`, `pricing`, `render`, `review_ledger`, `review_rounds`, and `scope` all by module
(attribute access), matching `review_rounds.py`'s own convention.
`_add_author_outcome_subparser` is the one name `build_parser()` reaches bare. See
`docs/transcript-analysis-reviewers.md`'s author-outcome section for the full failure definition, output
shape, and documented scope gaps.

### `review_ledger.py`

Reads the review-narrative-ledger files under a config-dir root and attributes their rows to sessions. It imports its
package dependencies by module and, outside the package, `_branch_records`, which locates the archive directory. `_LedgerIndex` holds one
config-dir root's parsed ledger files, refreshed on
every session lookup, and attributes each row to a session by its `session_id` field or, for a row without one, by its
filename. `_read_ledger_row_entries_for_session` returns one session's rows sorted by `event_time`.
`_read_ledger_rows_from_file` prints the file's path on an open failure, with an `author-outcome:` prefix.
It also reads the archived copies of a ledger stem as one history.
`LEDGER_STEM_PATTERN` and the copy-name rule say which names are a stem and its copies, and `group_ledger_files` returns one
`LedgerFile` per stem. `read_ledger_file` reads a `LedgerFile` through the caller's own one-file reader, so each caller
keeps its failure policy. It also skips a copy whose rows another opened member begins with. `LedgerArchive` holds one run's
per-root archive lookups and copy counts.
`author_outcome.py` and `ledger_dispositions.py` import it by module.

### `denials.py`

Hook-denial detection and classification, with no dependency on any `cmd_*` function: the shared
`hook_denial_key` predicate covering both transcript shapes (a legacy `attachment` record and a
current-format `is_error` `tool_result`), the label/cause/command-shape classifiers
(`_denial_hook_label`, `_denial_cause_kind`, `_denial_command_shape`), and `toolDenialKind`
non-gate-friction classification (`_is_nongate_friction_kind`, `_friction_kind_label`). A leaf:
imports `corpus`, `pricing`, and `render` by module (attribute access), matching `cost.py`'s
convention. `turn_shape.py` reads
`_drop_denial_command_flag_values` as `denials._drop_denial_command_flag_values`. `friction_count.py` reads `hook_denial_key` as `denials.hook_denial_key`. `review_rounds.py` reads `hook_denied_tool_use_ids` as `denials.hook_denied_tool_use_ids`. `routing_guard.py` reads `hook_denials_in_record` as `denials.hook_denials_in_record`.

### `review_trace.py`

The review-trace command family: `cmd_review_trace` and every helper used only by it —
`--deny-summary`'s grouped denial/friction accumulation and report (`compute_deny_summary_data`,
promoted from a shim-private `_compute_deny_summary_data`), and the per-session event-timeline
detector both the default output and `--deny-summary` share (`_review_trace_session_events`).
Imports its package dependencies by module (attribute access), matching `cost.py`'s convention; calls
`reviewer_yield._is_reviewer_subagent_type` for its own reviewer-spawn detection and `review_rounds._round_skill_name`/
`review_rounds._SLASH_COMMAND_RE` for its `/slash`-invocation skill matching — see the intro for the
cross-command-group import rule. It also calls `pricing.dedup_turns_by_request_id` and
`review_rounds.detect_round_windows`, to label each reviewer spawn with its review round, and
`review_rounds._assistant_content_blocks`, to read an assistant record's content blocks. It ends a
`plan-review` round at that run's `marker.sh deactivate plan-review` call. It finds the call with its own
line-by-line `shlex` segmenter, not `corpus.split_command_segments`, which splits at neither an attached
operator nor a newline.
`_review_trace_session_events` reads `skill_invocation._normalize_skill_name` for the emitted display
label's directory-only strip.
`_add_review_trace_subparser` is the one name `build_parser()` reaches bare.
`compute_deny_summary_data` is read by `cost_ledger.py` as
`review_trace.compute_deny_summary_data`, a normal cross-module package read.

### `read_scope.py`

The read-scope command family: `cmd_read_scope` and every helper used only by it — the Read-call
census by cohort and scope (`_scan_read_scope_session`), repeat-whole-file-read detection, and
per-file-and-sessionId prompt-token growth. Imports its package dependencies
by module (attribute access), matching `cost.py`'s convention. `_add_read_scope_subparser` is the one
name `build_parser()` reaches bare. `context_composition.py` reads `_READ_SCOPE_CHARS_PER_TOKEN` as
`read_scope._READ_SCOPE_CHARS_PER_TOKEN`.

### `read_cost.py`

The read-cost command: `cmd_read_cost`, its `_add_read_cost_subparser` registration, and every helper
used only by it. Imports its package dependencies
by module (attribute access). `cli.py` reads `_add_read_cost_subparser` bare. Cross-module
private reads include `session_pricing._usage_is_invalid`, `redaction._repo_tracked_agent_type_names`,
`subagent_mix._WITHHELD_AGENT_TYPE_LABEL`, and the single-account root, scope refusal and scope header from
`publication_scope`, called with the `read-cost` label.

`_scan_window` also reads each Read's structured `toolUseResult.file` fields into `_ReadEvent`, with a
`structured_status` naming the first failed check when they are absent. It records failed Read calls as
`_FailedRead` entries, each classified by `limit_refusal` without keeping the error text, and collects the
`toolUseID` of each `read_truncation_notice` attachment. None of this changes the printed report. The unit caption
and the skipped-input line are separate functions, so another command can print them over its own counters.
`_read_call` is the one Read predicate (tool name, path rule, id rule and whole-file test) that `_scan_window` and
`reviewer_reads.py`'s round-window count share.

### `skill_reinjection.py`

The skill-reinjection command: `cmd_skill_reinjection`, its `_add_skill_reinjection_subparser` registration, and every
helper used only by it. Every skill name this repo does not track folds into one withheld row before anything prints,
and the print function takes only that fold's output. Imports its package dependencies
by module (attribute access). `cli.py` reads `_add_skill_reinjection_subparser` bare.
Cross-module private reads include `corpus._parse_iso_datetime`, `redaction._repo_tracked_skill_names`,
`scope._resolve_project_scope` and `session_scan`'s scan-gap tags, plus the single-account root, scope refusal and scope header
from `publication_scope`, called with the `skill-reinjection` label.

### `publication_scope.py`

The scope a command's figures may be published under: one account, the working directory's repository only.
`_single_account_roots`, `_refuse_wider_scope` and `_scope_header` take the command label, which prefixes the
refusals and titles the header. `_this_repo_ledger_files` selects the review-ledger files named for one of the
checkout's worktree paths, hashing each path as printed and as resolved with `_ledger_repo_hash`, which repeats the
formula of `_marker_lib_repo_hash` in `hooks/_lib.sh`. It lists the directory through
`session_scan._list_dir_recording_gaps` into the caller's counter and opens no file. Imports its package dependencies
by module (attribute access). Cross-module reads are `scope.config_dir`, `scope.TRANSCRIPT_CONFIG_DIRS_LABEL` and the
private `session_scan._list_dir_recording_gaps`.

### `ledger_dispositions.py`

The review ledger's terminal dispositions over this checkout's ledger files. It owns `count_ledger_dispositions`, which
takes the config root, the worktree paths, the window and the scanned session ids, and returns a
`LedgerDispositionCounts` of aggregates only.

- It reads each file `publication_scope._this_repo_ledger_files` selects through `review_ledger._read_ledger_rows_from_file`, with stderr held in a buffer.
- A file is unreadable when a point-in-time `os.lstat` by name finds a symlink, a named pipe or any other non-regular entry, which is refused unopened. A hard link and a swap between the check and the open are not detected, and the ledger writer's own check has the same limits.
- `publication_scope._this_repo_ledger_files` drops a directory, or a symlink to a directory, without counting it.
- A file is also unreadable when its read printed anything, because that reader prints the file's path.
- A file whose read raises `ValueError` or `RecursionError` is unreadable too, and the exception reaches no output.
- The row reduction and the supersession rule are in the module docstring. `docs/transcript-analysis-reviewers.md`'s `reviewer-reads` section states them under "Review-ledger dispositions".
- The module takes no transcript gap counter, so an unreadable ledger directory shows only as its `directory_state`.

Imports, all by module (attribute access): `author_outcome`, `corpus`, `publication_scope` and `review_ledger`.

Cross-module private reads:
- `review_ledger._read_ledger_rows_from_file`, `_SESSION_ID_PATTERN`, `_DECODER_LIMIT_ERRORS` and `_REVIEW_LEDGER_DIRNAME`;
- `author_outcome`'s disposition and `carry` constants;
- `corpus._parse_ts`;
- `publication_scope._this_repo_ledger_files` and `_GAP_LEDGER_DIR`.

### `reviewer_reads.py`

The reviewer-reads command: `cmd_reviewer_reads`, its `_add_reviewer_reads_subparser` registration, the per-window
accumulation of each Read's outcome, and the report.

- It scans the main thread and each reviewer subagent window through `read_cost._scan_window`, which pairs the calls.
- It classifies each whole-file call from the structured fields that scan carries, in one precedence order.
- It decides the follow-up and coverage figures per window over line intervals, in one pass over each path's reads.
- Its round-window count finds Read calls through `read_cost._read_call`, the predicate `_scan_window` applies.
- `_usable_record` reduces the record fields the shared consumers read. Its docstring lists them, and `docs/transcript-analysis-reviewers.md`'s `reviewer-reads` section states them under "Malformed records". Fields outside that list are not checked.
- It calls `scope._repo_worktree_paths` once and seeds `args._this_repo_slugs` from the result, so the transcript scope and the ledger scope use the same worktree paths and both iterators over the scope share one resolution.
- A second, subagent-inclusive iterator over the same root feeds `reviewer_yield.compute_reviewer_yield_data`. An `AttributeError`, `TypeError`, `ValueError` or `RecursionError` from that pass ends it with a fixed notice, because `reviewer_yield` and `corpus` read some fields unguarded. The `RecursionError` catch is reachable through a `.meta.json` sidecar, and a transcript line nested past the decoder's stack aborts the run in the shared corpus parser before this pass.
- It keeps its own untracked-agent-type fold, because `read_cost._fold_untracked_agent_types` merges read-cost's row type.

`cli.py` reads `_add_reviewer_reads_subparser` bare.

Imports, all by module (attribute access): `author_outcome`, `corpus`, `ledger_dispositions`, `pricing`, `publication_scope`, `read_cost`, `redaction`, `render`, `review_rounds`, `reviewer_yield`, `scope` and `subagent_mix`.

Cross-module private reads:
- `read_cost`'s scanner, event and weight helpers, `_read_call`, `_file_kind`, `_SeenIds`, `_skipped_input_line` and `_print_unit_caption`;
- `reviewer_yield._is_reviewer_subagent_type`, `_REVIEWER_YIELD_INSUFFICIENT` and its verdict constants;
- `redaction._repo_tracked_agent_type_names`;
- `subagent_mix._WITHHELD_AGENT_TYPE_LABEL`;
- `pricing._MODEL_BASE_INPUT_RATES`, `_cache_read_equivalent_weights` and `_warn_if_subagent_format_drift`;
- the single-account root, scope refusal and scope header from `publication_scope`, called with the `reviewer-reads` label.

### `ledger_common.py`

Recording primitives shared by the cost-ledger and pr-cost ledgers: the generated per-config-dir
machine identity (`_resolve_machine_identity`, `_machine_identity_path`), the git-tracked
destination check (`_ledger_path_is_git_tracked`), the machine-label format, the merge-conflict
markers both parsers refuse, and the local-lock timing both `--record` paths use. It also holds the
create-new file publish helpers `_publish_new_file`, `_refuse_unusable_out_path` and
`_publish_new_owner_file`. A leaf: no
dependency on any other package module. Binds `config_dir` by name from `_config_dir`, mirroring
`scope.py`'s own binding (see the attribute-access discipline noted under `scope.py` above) — every
package consumer (`cost_ledger.py`, `pr_cost_ledger.py`, `pr_cost.py`, `pr_cost_export.py`) reads
through this one binding. `cost_ledger.py` reads the other six names by attribute access too
(`ledger_common.<name>`), matching every other package module's cross-module discipline:
`_MACHINE_LABEL_RE`, `_COST_LEDGER_CONFLICT_MARKERS`, both lock constants,
`_ledger_path_is_git_tracked`, `_resolve_machine_identity`, and
`_warn_machine_identity_absent_from_ledger`.

### `gh_cli.py`

gh and git-remote access shared by pr-link, pr-cost, workstream-cost, period-cost, and review-cost-by-size:
origin host/owner/repo parsing, gh stderr classification, the gh call, auth preflight,
effective-repo pinning, and PR lookup by branch name or number. Imports `pr_cost_ledger` and `redaction` by
module — `pr_cost_ledger` for the two degraded-status constants `_gh_call` returns
(`_PR_COST_STATUS_DEGRADED_RATE_LIMIT`/`_PR_COST_STATUS_DEGRADED_NETWORK`), keeping the ledger's own
status enum a single source of truth rather than a duplicated pair of strings. `pr_link.py` reads six of its names by attribute access
(`gh_cli.<name>`): `_classify_gh_error`, `_gh_kind_text`, `_environ_without_gh_color_forcing`,
`_git_remote_origin_host_and_owner_repo`, `_gh_host_qualified_repo`, and `_GH_CALL_TIMEOUT_S`.
`workstream_cost.py` reads `_git_remote_origin_host_and_owner_repo`, `_require_gh_auth_preflight`,
`_resolve_pinned_gh_repo`, and `_gh_lookup_prs_by_branch`
by attribute access (`gh_cli.<name>`), matching every other package module's cross-module
discipline.

- **`_gh_lookup_prs_by_branch`** asks GitHub for the PRs on each named head branch with `gh api graphql`,
  and **`_gh_lookup_pr_head_branch`** asks for one PR's head branch by number. Each request gets one try,
  and a failed call or an unusable reply exits 1.
- **The command name.** `_resolve_pinned_gh_repo`, `_pr_cost_abort_on_gh_failure` and both lookups take
  `command_name`, which prefixes their messages and defaults to `pr-cost`.
- **The environment `gh` receives.** Each call through `_gh_call` runs without
  `GH_FORCE_TTY` and `CLICOLOR_FORCE`, so a forced color setting cannot make `gh`'s JSON unreadable.

The period-cost command shares four pieces of this module:

- **`_gh_pr_list`** is the one bulk `gh pr list` call. It returns `(payload, status)` and aborts
  nothing: an empty status is success, and `_GH_PR_LIST_UNPARSEABLE` is gh answering with stdout that
  is empty or not JSON. It takes `env`, which it forwards to the call, and `command_name`, which prefixes
  every message `_gh_call` prints. The call is bounded by
  `_GH_PR_LIST_TIMEOUT_S`, not the shorter `_GH_CALL_TIMEOUT_S` that every other gh call uses. The values are in `docs/transcript-analysis-cost-over-time.md` § "period-cost".
- **`_is_plain_owner_repo`** is the Python copy of the owner/repo grammar in `_lib_parse_pr_identity`
  (`claude/.claude/hooks/_lib.sh`), with parity tests against the bash parser.
- **`_environ_without_gh_tokens`** returns a copy of `os.environ` without the four variables gh reads as
  tokens. A child that must not send an ambient gh token gets that environment. The call sites are in
  `docs/transcript-analysis-cost-over-time.md` § "period-cost".
- **`_origin_identity_at`** resolves a recorded directory's `origin` where the cwd lookup resolves the
  process's own, so it lives in `gh_cli` beside that lookup. It returns `None` on any failure and prints
  nothing. See docs/transcript-analysis-cost-over-time.md, "Repository resolution", for the git call and the vetting.

### `pr_cost_ledger.py`

The pr-cost ledger's on-disk format: column schema, status and join-confidence enums, path
resolution, canonical parser and formatter, append-only upsert, crash-safe write, and the
`--record` lock. Imports `input_checks` and `ledger_common` by module. `input_checks` supplies the not-bool
integer test, and `ledger_common` supplies `_ledger_path_is_git_tracked` and the machine-identity primitives its
own writers call before recording. Binds `config_dir` by name from `_config_dir`, the same pattern `ledger_common.py` uses, for its own `_pr_cost_ledger_path`.
`pr_cost_ledger_path_overridden` is the predicate the commands outside `pr_cost_ledger.py` call.
It delegates to `_ledger_path_override`, the one rule that a non-empty `PR_COST_LEDGER_PATH` counts as set.
`_pr_cost_ledger_path_or_exit` is the one exit for a relative override, and
`_collapse_pr_cost_rows_to_current` is the one current-row collapse.

### `pr_cost.py`

The pr-cost command family: `cmd_pr_cost` and every helper used only by it — the branch-to-merged-PR
join, and the read/`--record` report. Every
stdout/stderr path routes branch and repo values through `redaction._assign_root_scoped_redact_label`,
never raw. Imports its package dependencies by module. The `cost` import reaches `cost.py`'s own
`_compute_pr_cost_branch_totals` and `_new_pr_cost_agg` — the pr-cost command group depending on the
cost command group, not the reverse. `_add_pr_cost_subparser` is the one name `build_parser()` reaches bare.

### `pr_cost_export.py`

The pr-cost-export command family: `cmd_pr_cost_export` and every helper used only by it —
collapsing every declared account's pr-cost ledger to current rows, redacting them, and publishing
one TSV. Makes no gh call and scans no transcript corpus. Imports its package dependencies
by module. `_add_pr_cost_export_subparser` is the one name `build_parser()` reaches
bare.

### `ledger_rounds.py`

The reader for the pr-cost ledger's `review_rounds` cells: `read_ledger_prs` reads each account's ledger and
`select_ledger_prs` applies the selection policy to parsed rows, so the policy is testable without a ledger file.
Makes no gh call and scans no transcript corpus. Imports its package dependencies
by module. The `session_scan` import exists so an error names an account by an `account-N` ordinal.
`pr_cost.py` reads `_round_is_after_merge`, so read mode's per-skill round counts and the reader apply one
after-merge rule.

### `cache_rebuild_rules.py`

A leaf: the cache-rebuild family's pure rules — per-call cause classification against the vendor's
5m/1h cache tiers, subagent idle-gap cause attribution, per-call priced excess and cacheTtl switch
deltas, and the `--ttl-verdict` per-root reducers, plus every label constant they emit. Imports
`corpus` and `pricing` by module (attribute access), matching `cost.py`'s convention. No name here
is reached bare from `cli.py`.

### `cache_rebuild.py`

The cache-rebuild command family: `cmd_cache_rebuild` and its report. Imports its other package dependencies
by module (attribute access), matching `cost.py`'s
convention. Unlike every other command-group module, it also imports `cache_rebuild_rules.py`'s 31
constants and pure functions by name, since none is reassigned at runtime. A test that
monkeypatches one of those 31 names must patch both `cache_rebuild_rules`'s own binding and this
module's separate imported binding to take effect. `_add_cache_rebuild_subparser` is the one name
`build_parser()` reaches bare.

### `audit_routing.py`

The audit-routing command family: the three `cmd_*` functions (`cmd_audit_routing`,
`cmd_audit_routing_shape`, `cmd_audit_routing_samples`) and every helper only they use. Imports
its package dependencies by module (attribute access), matching
`cost.py`'s convention. Its three registrars, `_add_audit_routing_subparser`,
`_add_audit_routing_shape_subparser`, and `_add_audit_routing_samples_subparser`, are the only names
`build_parser()` reaches bare.

### `cost_ledger.py`

The cost-ledger command family: `cmd_cost_ledger` and its real implementation,
`_cost_ledger_report` — read (default) the local per-week cost/efficiency ledger, write a row for
each closed week that can be recorded whole (`--record`), or compute one named week again
(`--force WEEK`). The opt-in check and the git-tracked-destination refusal both run inline in
`_cost_ledger_report`, before either write path, per the governing decomposition plan's rule that a
ledger's guard checks stay with its write; the git-tracked check itself calls the already-shared
`ledger_common._ledger_path_is_git_tracked`. Imports `archived_sessions`, `cost`,
`cost_ledger_closed_weeks`, `ledger_common`, `pricing`, `render`, `review_trace`, `reviewer_yield`,
`scope`, and `session_scan` all by module (attribute access), matching `cost.py`'s convention. The
`reviewer_yield` names it reads are listed in that module's section above. Binds `config_dir` by name
from `_config_dir`, the same pattern `pr_cost_ledger.py` uses. `_add_cost_ledger_subparser` is the one
name `build_parser()` reaches bare.

### `cost_ledger_closed_weeks.py`

Which ISO weeks `cost-ledger --record` may write: the week arithmetic (`_week_label`, `_week_bounds`,
`_window_weeks`, `_last_recordable_day`) and the window that each scanned account's
`cleanupPeriodDays` allows (`_retention_window_days`), which exits 1 on a setting it cannot use. It
also holds `_COST_LEDGER_DOC`, the doc that `--record`'s messages about week selection name. Imports `session_scan`
by module (attribute access), for the `account-N` ordinals in its messages. Only `cost_ledger.py`
imports it.

### `workstream_cost.py`

The workstream-cost command: `cmd_workstream_cost` and `_print_workstream_session_stats` —
per-branch session count and continuation "startup burn" dollars, via `cost._compute_workstream_dollars`
(the cost command group's own bare-caller-retained helper), plus an optional `--check-pr-status` gh
classification pass reusing pr-cost's own repo-pinning machinery. Imports its package dependencies
by module (attribute access), matching `cost.py`'s convention.
`_add_workstream_cost_subparser` is the one name `build_parser()` reaches bare.

### `subagents.py`

The subagents command: `cmd_subagents` and `_MCP_TOOL_BUCKET_LABEL` — per-branch `isSidechain` turn
counts by model family, plus tool-result text bytes per thread and per producing tool, with every
`mcp__<server>__<tool>` name collapsed into the one bucket label (an MCP server name is a per-account
integration identifier). Imports its package dependencies by
module (attribute access), matching `cost.py`'s convention. `_add_subagents_subparser` is the one name
`build_parser()` reaches bare. `context_composition.py` reads
`_MCP_TOOL_BUCKET_LABEL` as `subagents._MCP_TOOL_BUCKET_LABEL`.

### `subagent_mix.py`

The subagent-mix and cost-counts commands: `cmd_subagent_mix` and `cmd_cost_counts`, plus every helper
only they use — `_dispatch_usage_summary` (one dispatch's modal observed model and priced dollar
totals), the `--this-repo` disclosure partition (`_partition_spawn_counts_by_disclosure`), and
`_UNKNOWN_SUBAGENT_TYPE`, which both commands' spawn counting reads so the two never disagree on the
fallback `subagent_type`. Imports its package dependencies by module (attribute access), matching `cost.py`'s
convention.
`cmd_cost_counts` reads its one root, `config_dir() / "projects"`, as `scope.config_dir()` by
attribute access, per the rule under `scope.py` above, so `fake_projects`' existing
`scope.config_dir` patch isolates it with no further patch. `_add_subagent_mix_subparser` and
`_add_cost_counts_subparser` are the two names `build_parser()` reaches bare.

### `handoff_nudge.py`

The handoff-nudge family's shared core, with no `cmd_*` of its own: the mirror of the hook's fire
threshold (`_hook_effective_fire_threshold`, `_HANDOFF_NUDGE_ABS_CAP`, `_HANDOFF_NUDGE_PCT_THRESHOLD`),
the turn-index ramp curve (`_ramp_curve_turn_index_bucket`, `_ramp_curve_from_corpus`), the single
dedup-and-price pass over one session (`_extract_rearm_session_turns`) with its whole-session scope
filter (`_session_matches_rearm_scope`), and the `.handoff-nudge.log` reader, parser,
operator-response lag join, and diagnostic footer (`_read_bounded_log_lines`,
`_parse_nudge_log_entries`, `_operator_response_lag_from_log`, `_print_nudge_log_diagnostic`). Its
consumers are `rearm_backtest.py`, `spend_over_threshold.py`, `plan_boundary.py`, and
`handoff_signal_response.py`. Imports `corpus`, `pricing`, and `scope` all by module (attribute
access), matching `cost.py`'s convention. `_print_nudge_log_diagnostic` reads
`config_dir() / ".handoff-nudge.log"` as `scope.config_dir()` by attribute access, per the rule
under `scope.py` above, so `fake_projects`' existing `scope.config_dir` patch isolates it with no
further patch.

### `rearm_backtest.py`

The rearm-backtest command: `cmd_rearm_backtest` and `_rearm_backtest_report`, plus every helper only
they use — hook-observable boundary detection (`_hook_observable_boundaries`), per-spacing replay
(`_simulate_rearm_spacing`), `--spacings` parsing (`_parse_rearm_spacings_arg`), the
nudge-to-handoff conversion classifier (`_nudge_conversion_from_log`), and the per-root log-size
disclosure line (`_rearm_backtest_log_size_lines`). Imports its package dependencies
by module (attribute access), matching `cost.py`'s convention. `_rearm_backtest_report` reads its
`--no-redact` decision through `scope.resolve_redaction`, ahead of any output, which refuses more than
one root. `_add_rearm_backtest_subparser` is the one name
`build_parser()` reaches bare.

### `spend_over_threshold.py`

The spend-over-threshold command: `cmd_spend_over_threshold` — each ISO week's share of session spend
earned at or above the hook's fire threshold, followed by the nudge-log diagnostic footer. Reads its
per-session turns through `handoff_nudge._extract_rearm_session_turns` and prints the footer through
`handoff_nudge._print_nudge_log_diagnostic`. Imports `corpus`, `handoff_nudge`, `render`, and `scope`
all by module (attribute access), matching `cost.py`'s convention. `_add_spend_over_threshold_subparser`
is the one name `build_parser()` reaches bare.

### `plan_boundary.py`

The plan-boundary command: `cmd_plan_boundary` and `_plan_boundary_report`, plus every helper only
they use — boundary-turn location (`_plan_boundary_turn_index`), the three arms' repricing
(`_arm_b_boundary_plus_one_dollars`, `_arm_b_later_turn_dollars`, `_arm_c_turn_dollars`), and the
pairwise work-inflation breakeven (`_plan_boundary_work_inflation_breakeven`). Imports
`handoff_nudge`, `pricing`, `render`, and `scope` all by module (attribute access), matching
`cost.py`'s convention. `_plan_boundary_report` reads its `--no-redact` decision
through `scope.resolve_redaction`, ahead of any output, which refuses more than one root.
`_add_plan_boundary_subparser` is the one name `build_parser()` reaches bare.

### `handoff_signal_response.py`

The handoff-signal-response command: `cmd_handoff_signal_response` and every helper only it uses — the
per-record signal classifiers (`_handoff_signal_bash_check_call`, `_handoff_signal_marker_transition`,
`_handoff_signal_is_handoff_event`), the excerpt and forward-context windows, the single-pass session
scan (`_handoff_signal_response_session_rows`), spend ranking, curation cards, the startup-burn
benchmark, and the aggregate and markdown renderers. Imports `corpus`, `cost`, `handoff_nudge`,
`pricing`, `redaction`, `render`, and `scope` all by module (attribute access), matching `cost.py`'s
convention. `cmd_handoff_signal_response` reads its `--no-redact` decision through
`scope.resolve_redaction`, which refuses more than one root. Its `.handoff-nudge.log` read goes through
`scope.config_dir()` by attribute access, per the rule under `scope.py` above, so `fake_projects`'
existing `scope.config_dir` patch isolates it. `_add_handoff_signal_response_subparser` is the one name
`build_parser()` reaches bare.

### `judgment_pair.py`

The judgment-pair command: `cmd_judgment_pair`, which pairs each review skill's last main-thread
assistant output with the user's next fresh prompt, and the `_add_judgment_pair_subparser`
registration. Imports its package dependencies by module
(attribute access), matching `cost.py`'s convention; `review_rounds.REVIEW_SKILLS` is the default
for its `--skills` flag. `_add_judgment_pair_subparser` is the one name `build_parser()` reaches
bare.

### `correction_candidates.py`

The correction-candidates command: `cmd_correction_candidates`, which writes each answered, declined or errored
main-session `AskUserQuestion` exchange and each typed prompt in the window, each with the agent text
around it, as JSON Lines to a new owner-only file, and the `_add_correction_candidates_subparser` registration. The extraction is a set of
functions of in-memory records, so tests drive it without files:
`_session_candidates`, `_answer_is_free_text`, `_dedup_and_order`, `_failed_relations`,
`_counts_and_checks`, `_scope_record` (which takes its generation time as an argument), and
`_jsonl_text`. Imports `corpus`, `ledger_common`, `pricing`, `redaction`, `render`,
`scope`, `skill_invocation`, and `user_input` all by module (attribute access), matching `cost.py`'s
convention. The record schema lives in `docs/transcript-analysis-corrections.md`, and the typed-prompt rule in `docs/transcript-analysis.md`.
`_add_correction_candidates_subparser` is the one name `build_parser()` reaches bare.

### `correction_labels.py`

The correction-labels command: `cmd_correction_labels`, which checks the correction-candidates files it is given,
splits their lines into batches for read-only `Explore` labelers, and runs one of three nested actions
(`plan`, `report`, `sample`) over them, and the `_add_correction_labels_subparser` registration. The parent parser
binds `cmd_correction_labels`, which dispatches on those actions and exits 2 when no action is given. The command
joins `scope._SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`, since it reads the active config directory for labeler
transcripts and the read-guard entry.
The batch plan (`_plan_batches`) is a function of the checked files alone. Each labeler's return is read from its own
subagent transcript by `correction_labels_returns.find_labeler_returns`, so `_outcome_of` decides each batch's status
from the returns for that batch's dispatch sentence. `plan` and `compare` read two passes over the one batch plan, the
second pass's batches being copies with `pass_name` set. `_model_lines` compares the two passes' model families batch
by batch.
Imports `correction_candidates`, `correction_labels_returns`, `input_checks`, `ledger_common` and `period_cost` by module
(attribute access), matching `cost.py`'s convention, and `config_dir` from `_config_dir`.
The label format and the statuses live in `docs/transcript-analysis-corrections.md`.
`_add_correction_labels_subparser` is the one name `build_parser()` reaches bare.

### `correction_labels_compare.py`

The correction-labels command's `compare` action: the comparison of the two passes' labels, the count, summary and
disputed lines, and `_add_compare_action`. `build_parser()` passes it the action object that
`_add_correction_labels_subparser` returns, and `compare`'s own `func` default replaces `cmd_correction_labels`.
Imports `correction_labels` and `correction_labels_returns` by module (attribute access). `correction_labels` does not
import it, so the package keeps no import cycle. `_add_compare_action` is the one name `build_parser()` reaches bare.

### `correction_labels_returns.py`

What the correction-labels command reads from the labelers' own transcripts: `find_labeler_returns`, which scans the
active config directory's `.meta.json` files itself because `corpus._index_subagent_dispatches` keys on `toolUseId`
and aborts on a file whose top level is not an object. A return belongs to the batch whose dispatch sentence is exactly
one line of the transcript's prompt. `_scan_labeler_transcript` also walks the matched transcript's tool calls, for the
`barred_call` and `read_failed` stop lines, and collects its model families. `labels_of_return` and `parse_label`
validate labels per unit. The module also holds the act and problem vocabularies, the `Label`, `StopCall` and
`LabelerReturn` records and `LabelerScan`. Its module docstring states which failures the scan counts, which stop the
action and which raise. It does not import `correction_labels`, so the batch plan reaches it through a mapping of
dispatch sentences to batch file paths. Imports `corpus`, `correction_candidates`, `input_checks`, `pricing`, `render`
and `reviewer_yield` by module (attribute access), and `config_dir` from `_config_dir`.

### `input_checks.py`

The checks several subcommands share when they validate untrusted input: `refuse`, which prints a message to stderr as
given and exits (2 unless the caller says otherwise), and the not-bool integer tests `is_integer` and
`is_non_negative_integer`. A caller keeps its own message prefix. It imports nothing from the package.

### `skill_invocation.py`

The skill-invocation command: `cmd_skill_invocation`, the per-skill tally of top-level, routed, and
`/slash` invocations, `_normalize_skill_name`, the display-label helper that strips a directory
qualifier from a skill name, and the `_add_skill_invocation_subparser` registration. Imports
its package dependencies by module (attribute access), matching
`cost.py`'s convention. `_normalize_skill_name` has its one definition here, and `review_trace.py` and
`correction_candidates.py` read it. The `/slash` pattern is `review_rounds._SLASH_COMMAND_RE`.
`_add_skill_invocation_subparser` is the one name `build_parser()` reaches bare.

### `skill_pair.py`

The skill-pair command: `cmd_skill_pair`, the ISO-week rate at which a follower skill fires in
sessions where a leader skill fired on the main thread, and the `_add_skill_pair_subparser`
registration. Imports its package dependencies by module (attribute access), matching
`cost.py`'s convention. `_add_skill_pair_subparser` is the one name `build_parser()` reaches bare.

### `period_cost.py`

The period-cost command: `cmd_period_cost` and every helper used only by it — the inclusive UTC
window refusals, the per-session stream assignment, the anchor directories, the review windows, the
repository resolver, the per-repository PR join, the Slack report renderer, and the stderr notices.
The stream assignment runs the PR-cost attribution and pricing primitives per record
(`pricing.dedup_turns_by_request_id`, `branch_attribution._attributed_branch`, `pricing._price_turn`) instead of
calling `cost._compute_pr_cost_branch_totals`, which takes no time window. Imports its package dependencies by module (attribute
access), matching `cost.py`'s convention; the `cost` import reaches only `_LIST_PRICE_CAVEAT` and
`_CORPUS_COVERAGE_WARNING_THRESHOLD_SECONDS`. It reads its one root, `scope.config_dir() / "projects"`,
as `scope.config_dir` by attribute access, per the rule under `scope.py` above, and registers no
`--config-dir` flag. Its subprocess calls are listed in
`docs/transcript-analysis-cost-over-time.md` § "period-cost".
`_add_period_cost_subparser` is the one name `build_parser()` reaches bare.

### `buckets.py`

The buckets command: `cmd_buckets`, the per-branch count of main-thread assistant turns by model
family with project and session counts and the date range, and the `_add_buckets_subparser`
registration. Imports its package dependencies by module (attribute
access), matching `cost.py`'s convention. `_add_buckets_subparser` is the one name `build_parser()` reaches bare.

### `fail_seq.py`

The fail-seq command: `cmd_fail_seq`, each branch's ordered test-run failed-count sequence with its
failing rate and longest failing streak (`_longest_fail_streak`), and the `_add_fail_seq_subparser`
registration. Imports its package dependencies by module (attribute access), matching `cost.py`'s
convention. It is the one home of `TEST_RUNNER_RE` and `FAILED_RE`, which `friction_count.py` reads as
`fail_seq.TEST_RUNNER_RE` and `fail_seq.FAILED_RE`. `_add_fail_seq_subparser` is the one name
`build_parser()` reaches bare.

### `struggle.py`

The struggle command: `cmd_struggle`, each branch's count of user turns matching `STRUGGLE_PHRASES` by
the preceding model family, and the `_add_struggle_subparser` registration. Imports its package dependencies by
module (attribute access), matching `cost.py`'s convention. It is the one home of
`STRUGGLE_PHRASES`, which `user_input.py` and `friction_count.py` read as `struggle.STRUGGLE_PHRASES`.
`_add_struggle_subparser` is the one name `build_parser()` reaches bare.

### `user_input.py`

The user-input command: `cmd_user_input`, the per-session narrative of fresh user prompts classified as
initial, follow-up, or explicit correction, the prompt-classification helpers
(`_is_fresh_user_prompt_for_narrative`, `_is_unrecognized_user_list_record`, `_classify_prompt`,
`_attribute_model_to_prompt`, `_truncate_prompt_text`), and the `_add_user_input_subparser`
registration. Of those helpers, only `_is_fresh_user_prompt_for_narrative` and `_truncate_prompt_text` have a
production caller outside the module: `compaction-context.py` reads the first (see "Sibling scripts"), and
`correction_candidates.py` reads the second. `user_input.py` also holds the typed-prompt rule that `--typed-only` and
`correction_candidates.py` share: the `VERDICT_TYPED` and prompt `SKIP_*` constants, `_is_prompt_shaped`,
`_slash_command_args`, `_prompt_verdict`, and `_iter_main_thread_verdicts`. Imports its package dependencies by
module (attribute access), matching `cost.py`'s convention; `_classify_prompt` reads
`struggle.STRUGGLE_PHRASES`. It scans `scope.PROJECTS_DIR` only, ignoring declared roots. Its
`--redact` map comes from `redaction._build_redact_map`'s default root. `_add_user_input_subparser`
is the one name `build_parser()` reaches bare.

### `duration.py`

The duration command: `cmd_duration`, each branch's span, active, and idle minutes and activity-burst
count, and the `_add_duration_subparser` registration. Imports its package dependencies by module
(attribute access), matching `cost.py`'s convention. `_add_duration_subparser` is the one name
`build_parser()` reaches bare.

### `friction_count.py`

The friction-count command: `cmd_friction_count`, one transcript's composite of hook denials, failed
test runs, and struggle-phrase user turns, its `--checkpoint` incremental byte-offset scan
(`_read_friction_checkpoint`, `_write_friction_checkpoint`, `_consume_new_transcript_lines`), and the
`_add_friction_count_subparser` registration. Imports `denials`, `fail_seq`, `input_checks`, `render`, and `struggle`
all by module (attribute access), matching `cost.py`'s convention: it reads `denials.hook_denial_key`,
`fail_seq.TEST_RUNNER_RE`, `fail_seq.FAILED_RE`, and `struggle.STRUGGLE_PHRASES`. It reads no scope,
since it takes one transcript path rather than a corpus. `nudge-error-mode-analysis.sh` runs it
through the shim with `--checkpoint` and reads a bare integer from stdout.
`_add_friction_count_subparser` is the one name `build_parser()` reaches bare.

### `turn_shape.py`

The turn-shape commands: `cmd_turn_shape`, the per-turn tool-call-count and single-call streak-length
distributions weighted by priced dollars; `cmd_turn_shape_samples` and `cmd_turn_shape_holdout_samples`,
random samples of flagged and unflagged streaks; the mutating-git classifier the delegation-rule streak
excludes (`_bash_command_is_mutating_git`); and the `_add_turn_shape_subparser`,
`_add_turn_shape_samples_subparser`, and `_add_turn_shape_holdout_samples_subparser` registrations. The
three commands share `_turn_shape_session_turns` and `_turn_shape_streaks`. Imports `corpus`, `denials`,
`pricing`, `render`, and `scope` all by module (attribute access), matching `cost.py`'s convention: the
classifier reads `corpus.split_command_segments` and `denials._drop_denial_command_flag_values`. The three
registrars are the only names `build_parser()` reaches bare.

### `commit_gate.py`

The commit-gate command: `cmd_commit_gate`, each ISO week's main-thread git commits with and without a
prior invocation of a named skill, optionally split by permissionMode, and the
`_add_commit_gate_subparser` registration. Imports `corpus` and `scope` both by module (attribute
access), matching `cost.py`'s convention. `_add_commit_gate_subparser` is the one name `build_parser()`
reaches bare.

### `pr_link.py`

The pr-link command: `cmd_pr_link`, each named branch's GitHub PR number, main-thread model split, and
per-PR comment counts from gh, with its two failure-reporting helpers (`_pr_link_gh_failure_kind`,
`_pr_link_report_gh_failure`) and the `_add_pr_link_subparser` registration. Imports its package dependencies by
module (attribute access), matching `cost.py`'s convention. `_add_pr_link_subparser`
is the one name `build_parser()` reaches bare.

### `sessions.py`

The sessions command: `cmd_sessions`, the resolved scope's transcript paths one per line, plus split
subagent files under `--include-subagents`, and the `_add_sessions_subparser` registration. Imports
`corpus` and `scope` both by module (attribute access), matching `cost.py`'s convention: it reads
`corpus._session_source_files`. `_add_sessions_subparser` is the one name `build_parser()` reaches bare.

### `context_distribution.py`

The context-distribution command: `cmd_context_distribution`, each session's peak main-thread
context-at-turn bucketed at candidate percentage and absolute-token thresholds with each threshold's
session and dollar shares, and the `_add_context_distribution_subparser` registration. Imports its package
dependencies by module (attribute access), matching `cost.py`'s convention. The
threshold tuples and `_session_peak_context` live in `pricing.py`, and `_context_distribution_rows` lives
in `render.py`. `_add_context_distribution_subparser` is the one name `build_parser()` reaches bare.

### `context_composition.py`

The context-composition command: `cmd_context_composition`, rate-weighted token-turns by content-item
category over each context sequence, gated by the static-prefix reconciliation residual's per-sequence
instability, and the `_add_context_composition_subparser` registration. Imports its package dependencies
by module (attribute access), matching `cost.py`'s
convention. It makes two cross-command reads, `read_scope._READ_SCOPE_CHARS_PER_TOKEN` and
`subagents._MCP_TOOL_BUCKET_LABEL`. `_add_context_composition_subparser` is the one name `build_parser()`
reaches bare.

### `cache_efficiency.py`

The cache-efficiency command: `cmd_cache_efficiency`, the per-thread cold-cache read-collapse census of
cache read and write tokens, with a per-account breakdown above one root, and the
`_add_cache_efficiency_subparser` registration. Imports its package dependencies by
module (attribute access), matching `cost.py`'s convention. `_add_cache_efficiency_subparser` is the one
name `build_parser()` reaches bare.

### `edit_format.py`

The edit-format command: `cmd_edit_format`, the Edit/Write/MultiEdit call census with per-tool failure
classification, governance-hook re-bucketing, not_found cause attribution, and
old_string/new_string/Write token overhead, with a per-account breakdown above one root, and the
`_add_edit_format_subparser` registration. Imports its package dependencies by module
(attribute access), matching `cost.py`'s convention. `_add_edit_format_subparser` is the one name
`build_parser()` reaches bare.

### `instrument_authoring.py`

The instrument-authoring command: `cmd_instrument_authoring`, the aggregate-only census of Bash heredoc
and inline-program calls and Write-to-scratchpad calls, size-bucketed by main-thread and subagent scope
and split into zero-dispatch and dispatched session cohorts, and the `_add_instrument_authoring_subparser`
registration. Imports `pricing`, `render`, and `scope` all by module (attribute access), matching
`cost.py`'s convention. `_add_instrument_authoring_subparser` is the one name `build_parser()` reaches
bare.

### `routing_guard.py`

The routing-guard command: `cmd_routing_guard` and the `_add_routing_guard_subparser` registration.
`docs/transcript-analysis-routing-gate.md` § "routing-guard" states what each mode reads and writes. Imports its package dependencies by module (attribute access), and `_config` for the opt-in read.
`_add_routing_guard_subparser` is the one name `build_parser()` reaches bare.

### `routing_study.py`

The routing-study command: `cmd_routing_study` and the `_add_routing_study_subparser` registration.
`docs/design-decisions/review-orchestrator-routing-gate.md` § "Dogfood" states the study's rule. Imports its package
dependencies by module (attribute access). It reuses `ledger_rounds.select_ledger_prs` for the ledger exclusions and `routing_guard`'s opt-in
and session config-keys log readers. The logged label, look read, closed-look figures, readout, stdout line and
`--pool` reader are plain functions, so tests can feed each one literals. `_add_routing_study_subparser` is the one
name `build_parser()` reaches bare.

### `cli.py`

`build_parser()`, which composes every subcommand's parser, and `main()`, which parses the command line,
handles the top-level `--config-dir`, and calls the chosen subcommand's handler. `main()` refuses the
top-level `--config-dir` for every subcommand in `scope._SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR`, and
otherwise reassigns `scope.PROJECTS_DIR`. `transcript-analysis.py` re-exports both functions.

## Sibling scripts

`token-analyzer.py` and `analyze-context.py` import these modules directly
(`from transcript_analysis.corpus import read_session_file`, `from transcript_analysis import
scope`, etc.) instead of loading the entire `transcript-analysis.py` CLI via
`importlib.util.spec_from_file_location` to reach a handful of helpers. Both also import
`render.py`'s `_fam`/`_content_text` rather than maintaining their own copies.

`compaction-context.py` imports `branch_attribution`, `render`, `review_rounds`, and `user_input` by module and reads
these underscore-prefixed names:

- `user_input._is_fresh_user_prompt_for_narrative` and `user_input._fence_for_text`.
- `render._content_text` and `render._is_fresh_user_prompt`.
- `render._has_human_origin`, `render._has_headless_markers`, `render._is_interrupt_marker`,
  `render._is_interpretable`, and `render._first_command_args`.
- `branch_attribution._branch_tag` and `branch_attribution._DETACHED_HEAD_BRANCH`.
- `review_rounds._SLASH_COMMAND_RE`.

A rename of any of them breaks that script when it runs, so grep `compaction-context.py` before
changing one. Tightening `_is_fresh_user_prompt_for_narrative` or `render._is_fresh_user_prompt` also narrows the
prompts that script quotes, the prompts `correction_candidates.py` emits, and the prompts `user-input --typed-only`
lists.

## Tests

`.claude/rules/transcript-analysis-tests.md` sets which file a new test goes in. This section records where
the existing tests live.

`corpus.py`'s, `pricing.py`'s, `redaction.py`'s, and `render.py`'s tests live in
`tests/test_transcript_corpus.py`, `tests/test_transcript_pricing.py`,
`tests/test_transcript_redaction.py`, and `tests/test_transcript_render.py`.

`session_scan.py`'s tests live in:

- `tests/test_transcript_session_scan.py`: the scan-traversal, scan-gap, glob-selection, branch-prefilter-gap and
  redaction-ordinal classes.
- `tests/test_transcript_session_scan_admission.py`: the `--this-repo` admission rule and the live/unlisted counts.
- `tests/test_transcript_session_scan_archive.py`: the archive merge, attribution and the per-root scan count.
- `tests/test_transcript_session_scan_ancestor_sessions.py`: the ancestor-directory arm.

`scope.py`'s tests live in:

- `tests/test_transcript_scope_project_scope.py`: what `_resolve_project_scope` decides on scan gaps, transcript
  archives and ancestor directories.
- `tests/test_transcript_scope_worktree_admission.py`: what `_resolve_project_scope` caches, passes on or refuses
  under `--this-repo`.
- `tests/test_transcript_scope_absolute_projects.py`: the absolute `--projects` value class.
- `tests/test_transcript_scope_active_account.py`: the active-account narrowing helpers.
- `tests/test_transcript_scope_no_redact.py`: the shared `--no-redact` refusal.
- `tests/test_transcript_scope_repo_scope.py`: the `--projects` keywords of `_add_project_scope_args`.
- `tests/test_transcript_scope.py`: the rest of `scope.py`.

`branch_attribution.py`'s tests live in
`tests/test_transcript_branch_attribution.py`, and those of its detached-`HEAD` step in
`tests/test_transcript_branch_attribution_detached_head.py`.
`archived_sessions.py`'s tests live in `tests/test_transcript_archived_sessions.py`.
The archive refusal of every enumeration entry point is tested in `tests/test_transcript_analysis_archive_wiring.py`,
`pr_cost.py`'s archive skip in `tests/test_transcript_pr_cost_archive.py`, `cost.py`'s coverage warnings in
`tests/test_transcript_cost_archive.py`, and `period_cost.py`'s in `tests/test_transcript_period_cost_archive.py`.
`tests/test_transcript_analysis_pr_cost_block_corpus.py` pins the sessions the two `transcript-analysis.py` calls in `pr-cost-section.sh` parse.
`tests/test_transcript_analysis_iter_sessions_callers.py` pins `session_scan.iter_root_sessions` as the one `iter_sessions` caller.
`tests/_transcript_archive_helpers.py` holds the archive builders and the spelled-out refusal and warning text. `reviewer_yield.py`'s `AgentType` label map, both the `--redact` relabelling and the raw path's control-character strip, is tested in
`tests/test_transcript_reviewer_yield_redaction.py`. Its orchestrated-reviewer population, Orch column, share footer and
edit threshold are tested in `tests/test_transcript_reviewer_yield_orchestrator.py`, and its orchestrator coverage counts
and window in `tests/test_transcript_reviewer_yield_orchestrator_coverage.py`. The rest of its tests live in
`tests/test_transcript_reviewer_yield.py`. `TestNoRedactFamilyRefusalThroughMain` and
`TestProjectsFlagHasNoArgparseType` live in `tests/test_transcript_cli.py` because each walks every
subparser `build_parser()` registers. `TestSkillFilesQuoteRootCountDescLiteral` lives
in `tests/test_transcript_analysis_multi_root_scope.py`. `pricing.py`'s
shared per-session step, staleness rule, and canary return values, and
`cost.py`'s accumulation of that step's counts, also have direct tests in
`tests/test_transcript_pricing_session_helpers.py`. `pricing.py`'s prompt-length tier tests live in `tests/test_transcript_pricing_prompt_tiers.py`. `session_pricing.py`'s tests, including the pins
its stability promise relies on, live in `tests/test_transcript_session_pricing.py`. Every other package module has its own per-command-group (or, for `denials.py`,
per-leaf) test file: `cost.py`'s in `tests/test_transcript_cost.py`, `denials.py`'s in
`tests/test_transcript_denials.py`, `review_trace.py`'s in
`tests/test_transcript_review_trace.py` and three seam files
(`tests/test_transcript_review_trace_detection.py`, `tests/test_transcript_review_trace_deny_summary.py`,
`tests/test_transcript_review_trace_spawn_rounds.py`), `review_cost_by_size.py`'s in
`tests/test_transcript_review_cost_by_size.py` and `tests/test_transcript_review_cost_by_size_aggregates.py`,
`read_scope.py`'s in
`tests/test_transcript_read_scope.py`, `ledger_common.py`'s (`TestMachineIdentity`) in
`tests/test_transcript_ledger_common.py`, `pr_cost_ledger.py`'s in
`tests/test_transcript_pr_cost_ledger.py` (its capture-scope columns and short-row hint in
`tests/test_transcript_pr_cost_ledger_capture_scope.py`), and `pr_cost_export.py`'s per-account gating, ordinals,
and provenance in `tests/test_transcript_pr_cost_export_accounts.py`. The pr-cost family splits
further along module seams rather than one file per module: `gh_cli.py`'s own unit coverage lives
in `tests/test_transcript_gh_cli.py`; `pr_cost.py`'s local-mechanics coverage lives in
`tests/test_transcript_pr_cost.py`, its gh-integration coverage (exercised end to end through
`cmd_pr_cost`) in `tests/test_transcript_pr_cost_gh.py`, its read-mode table (including the per-skill
round-count columns) in `tests/test_transcript_pr_cost_read_mode.py`, its repo-scope default, recorded
`capture_scope` and branch-join guard in `tests/test_transcript_pr_cost_capture_scope.py`; `pr_cost_export.py`'s export of the `capture_scope`,
`earliest_surviving_activity_at` and `review_rounds_absence` columns in
`tests/test_transcript_pr_cost_export_capture_scope.py`; and its remaining coverage (redaction,
timestamps, refusals) lives in `tests/test_transcript_pr_cost_export.py`.
The integer and boolean columns whose cell may be empty have their own test files:
`tests/test_transcript_pr_cost_ledger_uncollected_columns.py` for the ledger and
`tests/test_transcript_pr_cost_export_uncollected_columns.py` for the export.
`tests/test_transcript_pr_cost_pr_selection.py` covers which PR a `--record` run gives the row, which it skips and the
shared-head-name rules.
`tests/test_transcript_pr_cost_uncollected_columns.py` covers what a `--record` run copies or leaves empty.
Every
pr-cost-family test file named above, plus `tests/_pr_cost_helpers.py` (a plain module, not a test file
itself — see `.claude/rules/test-tree-packaging.md` for why its own consumers import it as
`from ._pr_cost_helpers import ...`), share the family-only fixtures the legacy pr-cost tests used:
`_enable_pr_cost`, `_pr_cost_args`, `_pr_cost_export_args`, `_fake_pr_cost_subprocess_run`,
`_sample_pr_cost_row`, and `_legacy_row_line`. `tests/_pr_cost_record_helpers.py`
holds more `--record` helpers that several of those files share.
`tests/_pr_cost_round_rule_helpers.py`, also a plain module, holds the older-`rule` literals and seeds a ledger row
under an older rule, for the pr-cost tests and the reports that read its ledger. A test file that reads
only package-resident names imports those modules directly, unaliased, as `from
transcript_analysis import <module>`, and reads `<module>.<name>`. A test file that reads
`build_parser` or `main` imports `cli` like any other package module. A test file that loads its
own copy of `transcript-analysis.py` via `spec_from_file_location` can read `build_parser` and `main`
from that copy instead, because the script re-exports both names. Such a file imports every package module it reads directly. `tests/conftest.py` carries the
shared fixtures that reach across the shim/package
boundary and across every test file (`fake_projects`, `fake_config_dir_factory`, `_table_cols`,
`cost_ledger_file`, `cost_ledger_enabled`, `_hook_deny`, `_hook_deny_current`, `_review_trace_args`,
`_compact_boundary_rec`, `_cost_ledger_args`, `_cost_ledger_row`, `_two_declared_roots`,
`_attr_ts`, `_exit_plan_mode`, `_priced_opus`, `_priced_sidechain_asst`, `_read_use`, `_skill_use_rec`, `_thinking_block`); see its own
docstrings for why `fake_projects` patches four `config_dir` bindings: `scope.config_dir`, plus
`cost_ledger.config_dir`, `ledger_common.config_dir`, and
`pr_cost_ledger.config_dir` (each module's own by-name binding, mirroring `scope.py`'s pattern). `author_outcome.py`'s own tests
live in `tests/test_author_outcome.py`. Most exercise the package module directly through
`from transcript_analysis import author_outcome as ao`. That alias is the exception to the
unaliased rule, so the file is absent from `TEST_FILES`. A small `spec_from_file_location`-loaded
shim copy is reserved for the argparse-wiring tests. `review_ledger.py`'s tests live in
`tests/test_transcript_review_ledger.py`, `tests/test_transcript_review_ledger_copies.py` and
`tests/test_transcript_review_ledger_decode_limits.py`.
All three import `review_ledger` unaliased and are listed in `TEST_FILES`.

`fake_projects`, `cost_ledger_file`, and `cost_ledger_enabled` patch the package modules directly, so a
test file that uses them needs no `transcript-analysis.py` loader of its own.
`tests/test_transcript_shared_fixtures.py` requests them from a file that loads no shim. It also holds
`TestTableColsHelper`, the tests of `conftest.py`'s `_table_cols`.

`tests/_move_fidelity.py` checks a code move between files: moved-node AST equality modulo a rename
map applied to code only, what remains of each source file, byte-compared CLI captures under a pinned
environment, a per-subcommand dump of each parser's argparse configuration, and per-test outcomes
across junit XML runs. Its seeded-defect self-test is split by subject:
`tests/test_transcript_move_fidelity_test_ids.py` covers `test-ids`,
`tests/test_transcript_move_fidelity_parser.py` covers the parser dump and
`compare-captures --moved-callable`, and `tests/test_transcript_move_fidelity.py` covers the rest.
Run `tests/_move_fidelity.py` with `--help` for usage.
`tests/_move_fidelity_helpers.py`, a plain module, not a test file itself, holds the helpers
the self-test files share: `_invoke` and `_checks` (run the harness and read its output) and `_write`
and `_write_capture` (write input files and capture directories). The test-ids file imports only
`_invoke` and `_checks`. A new self-test file imports these helpers instead of defining its own
copies.

The cache-rebuild family splits along thematic seams rather than one file per module:

- `tests/test_transcript_cache_rebuild.py` — core report mechanics
- `test_transcript_cache_rebuild_attribution.py` (`_attribution.py`) — subagent idle-gap cause attribution
- `test_transcript_cache_rebuild_switch_delta.py` (`_switch_delta.py`) — 5m-to-1h switch-delta pricing and per-dispatch dispersion
- `test_transcript_cache_rebuild_ttl_rules.py` (`_ttl_rules.py`) — `--ttl-verdict` wiring and each verdict rule's own tests
- `test_transcript_cache_rebuild_ttl_accumulation.py` (`_ttl_accumulation.py`) — per-root accumulation and dominance reduction
- `test_transcript_cache_rebuild_ttl_footing.py` (`_ttl_footing.py`) — pure-1h idle-band reads, rate-multiplier footing, and the default-path regression

All six share
`tests/_cache_rebuild_helpers.py` (a plain module, not a test file itself — see
`.claude/rules/test-tree-packaging.md` for why its own consumers import it as
`from ._cache_rebuild_helpers import ...`), plus the family-only helpers each file keeps local to
itself. `TestCacheRebuildCrossInstrumentReconciliation` lives in `tests/test_transcript_cache_rebuild.py`:
it tests cache-rebuild's sidechain W5m accumulator, and runs cache-efficiency only as the oracle that
accumulator must agree with.

The audit-routing family splits along its three subcommands rather than one file per module:
`tests/test_transcript_audit_routing.py` (`cmd_audit_routing`),
`test_transcript_audit_routing_shape.py` (`cmd_audit_routing_shape`), and
`test_transcript_audit_routing_samples.py` (`cmd_audit_routing_samples`). All three share
`tests/_audit_routing_helpers.py`, a plain module, not a test file itself. Its own consumers
import it as `from ._audit_routing_helpers import ...` — see
`.claude/rules/test-tree-packaging.md` for why. Each file keeps its own family-only helpers
local to itself. `TestMultiRootFormatOutliers` lives in
`tests/test_transcript_analysis_multi_root_scope.py` rather than with the rest of the family: it spans
cost, audit-routing-samples, and judgment-pair.

The cost-ledger command family splits at the `--record` refusal-gate seam rather than one file per
module: `tests/test_transcript_cost_ledger.py` covers path resolution, read mode, serialization,
parser hostility, the reviewer-gap floor, record parity, write fidelity, auto-create, idempotence,
degenerate corpora, concurrency, and CLI wiring; `tests/test_transcript_cost_ledger_record_gates.py`
covers every path where `--record` must refuse and write nothing, plus each gate's boundary success
cases (`TestCostLedgerPublishSafety`, `TestCostLedgerSentinelGate`).
`tests/test_transcript_cost_ledger_closed_weeks.py` covers which weeks `--record` writes, the
`cleanupPeriodDays` window (`cost_ledger_closed_weeks.py`), what keeps a week from getting a row,
exit statuses and `--force WEEK`. `workstream_cost.py`'s own
tests live in `tests/test_transcript_workstream_cost.py`, alongside `cost.py`'s
`_compute_workstream_dollars` coverage. `tests/test_transcript_package_module_prefixes.py` pins the
by-module import discipline of every module in its `PRODUCTION_MODULES` tuple. For every file in
its `TEST_FILES` tuple, it:

- checks that each `<module>.<name>` read names a binding the module has
- requires at least one such read
- requires an unaliased whole-module import

It also fails any test file that imports from `transcript_analysis` without loading the shim and is
missing from `TEST_FILES`. These checks are permanent, not a one-time migration-time script.
A separate test, `test_shim_copy_reads_only_build_parser_and_main`, requires every test file that
loads a shim copy, in `TEST_FILES` or not, to read only `build_parser` and `main` through it, so a
`_mod.<module>.<name>` read fails there.

The subagent command family splits at command seams rather than one file per module:

- `tests/test_transcript_subagents.py` covers `cmd_subagents`, plus the declared-roots multi-root class
  for both `cmd_subagents` and `cmd_subagent_mix`
- `tests/test_transcript_subagents_format_drift.py` covers `cmd_subagents`'s format-drift canary
- `tests/test_transcript_subagent_mix.py` covers `cmd_subagent_mix`'s spawn table, model-mix columns,
  declared-pin path safety, `--since`, and multi-root disclosure
- `tests/test_transcript_subagent_mix_dollars.py` covers the `Actual $` and `Counterfactual $` columns
  and `_dispatch_usage_summary`'s dedup-before-pricing
- `tests/test_transcript_cost_counts.py` covers `cmd_cost_counts`'s refusals, rendering, nested-spawn counting and
  attribution, disclosure allowlist, and the agent-type charset pin

All five share `tests/_subagent_helpers.py`, a plain module, not a test file itself. All its consumers import it
relatively, as `from ._subagent_helpers import ...` — see `.claude/rules/test-tree-packaging.md` for why. It holds
only helpers used by more than one file. Each file keeps its other family-only helpers local to itself. Each
command's format-drift canary tests live with that command: `cmd_skill_pair`'s in
`tests/test_transcript_skill_pair.py` and `cmd_cache_efficiency`'s in `tests/test_transcript_cache_efficiency.py`.
`TestSubagentFormatContract` lives in `tests/test_transcript_corpus.py`: it checks the subagent record shape
`corpus.iter_sessions` reads back from fixture files and reads no name from the family.

The handoff-nudge command family splits at module seams, and handoff-signal-response's tests split
again at its detection/reporting seam:

- `tests/test_transcript_handoff_nudge.py` covers `handoff_nudge.py`: fire threshold, ramp curve,
  per-session turn extraction and scope, and nudge-log parsing, including a contract test against
  the real hook
- `tests/test_transcript_rearm_backtest.py` covers `rearm_backtest.py`'s boundary detection, spacing
  replay, `--spacings` parsing, and report
- `tests/test_transcript_rearm_backtest_nudge_log.py` covers its nudge-to-handoff conversion
  classifier and per-root log-size disclosure line
- `tests/test_transcript_spend_over_threshold.py` covers `cmd_spend_over_threshold`, including its
  diagnostic footer
- `tests/test_transcript_plan_boundary.py` covers `plan_boundary.py`: boundary-turn location, the
  three arms' repricing helpers, the work-inflation breakeven, and the report end to end
- `tests/test_transcript_handoff_signal_response_detection.py` covers `handoff_signal_response.py`'s
  per-record signal classifiers, excerpt and forward-context windows, and single-pass session-row
  detection
- `tests/test_transcript_handoff_signal_response.py` covers its reporting side: spend ranking,
  curation cards, the startup-burn benchmark, the renderers, and `cmd_handoff_signal_response` end
  to end
- `tests/test_transcript_period_cost.py` covers `period_cost.py`: the window refusals, review windows,
  anchor directories, repository resolution, PR join, report rendering, notices, and `cmd_period_cost`
  end to end against a fake `subprocess.run`. Its golden test compares `--sample` to the sample in
  `docs/transcript-analysis-cost-over-time.md`.

`tests/_handoff_nudge_helpers.py`, a plain module, not a test file itself, holds the six helpers more
than one file reads: `_spend_over_threshold_args`, `_rearm_backtest_args`,
`_ramp_curve_from_records`, `_check_result_json`, `_handoff_advisory_attachment`, and
`_check_call_turn`. `tests/test_transcript_analysis_multi_root_scope.py` imports only `_spend_over_threshold_args` and
`_rearm_backtest_args`, for its cross-subcommand table. All consumers import it relatively, as `from ._handoff_nudge_helpers import ...`
— see `.claude/rules/test-tree-packaging.md` for why. Each file keeps its other family-only helpers
local to itself.

The skill command group splits at command seams, one test file per module:
`tests/test_transcript_skill_invocation.py` covers `cmd_skill_invocation` (invocation buckets,
`--branches` and `--include-subagents` scoping, name normalization, provenance, the repo-scoped
default, and the `/slash` `<command-args>` exclusion), `tests/test_transcript_skill_pair.py` covers
`cmd_skill_pair`, and `tests/test_transcript_judgment_pair.py` covers `cmd_judgment_pair`. None of the
three loads the shim: each imports its package module directly and relies on the loader-free
`fake_projects` fixture. `tests/_skill_helpers.py`, a plain module, not a test file itself, holds the
helpers more than one of those files, `tests/test_transcript_analysis_multi_root_scope.py`, or
`tests/test_transcript_analysis_branch_attribution.py` reads. Each imports it as
`from ._skill_helpers import ...` — see `.claude/rules/test-tree-packaging.md` for
why. `TestIsFreshUserPrompt` lives in `tests/test_transcript_render.py` because it tests
`render.py`, not the judgment-pair command.

The correction-candidates command's tests split at the extraction seam:

- `tests/test_transcript_correction_candidates_extraction.py` covers exchanges, context text, truncation, dedup,
  serialization, and the record key sets.
- `tests/test_transcript_correction_candidates_questions.py` covers the question entries and lines.
- `tests/test_transcript_correction_candidates_counts.py` covers the scope record's counters, the count relations,
  and robustness under field mutation.
- `tests/test_transcript_correction_candidates_canaries_and_aborts.py` covers what reaches the terminal and the
  scope record, and the corpus-abort messages.
- `tests/test_transcript_correction_candidates.py` covers the subparser wiring, refusals, preview, and the written
  file through `main()`.

`tests/_correction_candidates_helpers.py` holds the shared builders. It is a plain module, not a test file. The args
builder lives in `tests/conftest.py`; see the helper module's docstring for why.

The correction-labels command's tests split at the labeler-transcript seam and below it:

- `tests/test_transcript_correction_labels.py` covers the code of `correction_labels.py` that sits above a batch's
  status: the file checks, the read guard, the work-tree check, the `plan` output, plan's output budget, the bare
  subcommand, retry, the stop lines and exit-status wiring.
- `tests/test_transcript_correction_labels_batching.py` covers `_capped_runs` and `_plan_batches` over in-memory lines.
- `tests/test_transcript_correction_labels_paging.py` covers `_count_fitting`, `_lead_pages` and a `report` run's
  lead pages under a small budget.
- `tests/test_transcript_correction_labels_report.py` covers the `report` action: act counts, the quote check behind
  each lead, lead pages and printed text.
- `tests/test_transcript_correction_labels_sample.py` covers the `sample` action: the draw, scoring and its budget.
- `tests/test_transcript_correction_labels_returns.py` covers the cases that read a labeler transcript, through the
  command: which transcript answers which batch, the tool-call and Read-error stops, unreadable subagent files, the
  folder listing and the labels a return gives.
- `tests/test_transcript_correction_labels_passes.py` covers, through the command, the two labeling passes, the stops
  across them and the model check.
- `tests/test_transcript_correction_labels_compare.py` covers, through the command, the `compare` action of
  `correction_labels_compare.py`.
- `tests/test_transcript_correction_labels_returns_labels.py` covers the validation of label lines over in-memory
  returns.
- `tests/test_transcript_analysis_correction_labels_contract.py` covers the agreement of the SKILL.md,
  its `Labeler rules` section included, with the module.

`tests/_correction_labels_helpers.py` holds the builders these test files share. It is a plain module, not a test
file, and it builds on `_correction_candidates_helpers.py`. `tests/test_transcript_input_checks.py` covers
`input_checks.py`.

The session-signal command group splits at command seams, one test file per module:
`tests/test_transcript_buckets.py`, `tests/test_transcript_fail_seq.py`,
`tests/test_transcript_struggle.py`, `tests/test_transcript_user_input.py`,
`tests/test_transcript_duration.py`, and `tests/test_transcript_friction_count.py`. None of the six
loads the shim: each imports its package module directly and relies on the loader-free
`fake_projects` fixture. `TestInlineSidechainRecordsFollowTheDispatchingBranchInBucketsAndDuration`
covers buckets and duration from `tests/test_transcript_buckets.py`. `tests/_session_signal_helpers.py`,
a plain module, not a test file itself, holds the helpers more than one of those files, or
`tests/test_transcript_analysis_branch_attribution.py`, reads. Each imports it as
`from ._session_signal_helpers import ...` — see `.claude/rules/test-tree-packaging.md` for why.
`TestPerRecordConsumersCreditPrefixToTheBranchEntered` lives in `tests/test_transcript_analysis_branch_attribution.py`
because it also spans judgment-pair and pr-link.

The turn-shape, commit-gate, and pr-link commands each have one test file:
`tests/test_transcript_turn_shape.py`, `tests/test_transcript_commit_gate.py`, and
`tests/test_transcript_pr_link.py`. None of the three loads the shim: each imports its package modules
directly and relies on the loader-free `fake_projects` fixture. `tests/_commit_gate_helpers.py`, a plain
module, not a test file itself, holds `_gate_args`, which the commit-gate file and
`tests/test_transcript_analysis_multi_root_scope.py`'s cross-subcommand header table both read. Both import it
as `from ._commit_gate_helpers import ...` — see `.claude/rules/test-tree-packaging.md` for why.
`tests/test_transcript_sessions.py` covers `sessions.py`'s `--paths` refusal.
The cross-subcommand header table in `tests/test_transcript_analysis_multi_root_scope.py` covers the `sessions`
resolved-scope header. `tests/test_transcript_cli_bootstrap.py` covers `sessions`' dispatch and its
`--paths --include-subagents` emission, in a subprocess. The pr-link method of
`TestPerRecordConsumersCreditPrefixToTheBranchEntered` stays with that class (see the paragraph above).

The context-distribution, context-composition, and cache-efficiency commands each have one test file:
`tests/test_transcript_context_distribution.py`, `tests/test_transcript_context_composition.py`, and
`tests/test_transcript_cache_efficiency.py`. None of the three loads the shim: each imports its package
modules directly. `tests/_cache_efficiency_helpers.py`, a plain module, not a test file itself, holds
`_cache_efficiency_args`, which the cache-efficiency file and `tests/test_transcript_cache_rebuild.py` both
read. Both import it as `from ._cache_efficiency_helpers import ...` — see
`.claude/rules/test-tree-packaging.md` for why. `TestConfigDirRouting` lives in `tests/test_transcript_cli.py`
with `main()`'s other `--config-dir` tests. `TestCacheEfficiencyArgparseWiring`, the cache-efficiency
subcommand's flag and default wiring, lives in `tests/test_transcript_cache_efficiency.py`.

The edit-format and instrument-authoring commands each have one test file:
`tests/test_transcript_edit_format.py` and `tests/test_transcript_instrument_authoring.py`. Neither
loads the shim: each imports its package modules directly. `_UNCONDITIONAL_HEADER_CASES` in
`tests/test_transcript_analysis_multi_root_scope.py` reads `edit_format.cmd_edit_format` and
`instrument_authoring.cmd_instrument_authoring` directly.
