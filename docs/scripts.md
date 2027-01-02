# Script reference

Full descriptions for utility scripts in `claude/.claude/scripts/` (stowed to `~/.claude/scripts/`). User-facing scripts are installed as wrappers under `~/.local/bin/` — see [README PATH setup](../README.md#requirements).

- **`analyze-context.py`** — inspect context window growth for a Claude Code session. Reads `<config-dir>/projects/<project>/<session>.jsonl` and `<config-dir>/usage-data/session-meta/` locally (`<config-dir>` means `$CLAUDE_CONFIG_DIR` when set, else `~/.claude`), scanning every root declared in `~/.claude/transcript-config-dirs` in addition to the active profile (see [`docs/transcript-analysis.md`](transcript-analysis.md)); no network calls, no writes. Its `--top` view carries the project-name and session-ID hazard that the `token-analyzer.py` entry below states.

  ```bash
  # Latest session in current project (run from project root)
  analyze-context

  # Heaviest sessions across all projects
  analyze-context --top
  analyze-context --top 20

  # Specific session
  analyze-context <session-id>
  ```

  The per-session view reports start/peak/end token counts, a growth curve
  (context window size per turn), and the ten turns with the largest single-step
  jumps — useful for identifying which tool results or subagent returns are
  expanding the context most.

  The `--top` view ranks sessions by direct token usage (input + output; cache
  reads excluded) from session metadata, and prints the session ID so you can
  drill in with the per-session view.

- **`token-analyzer.py`** — cross-session per-model token breakdown (Opus / Sonnet / Haiku) with cache-hit rates, plus a list of Opus sessions that likely could have run on Sonnet (no plan-mode, no edits, no sub-agent dispatch, no extended thinking, no judgment-skill invocations). Reads `<config-dir>/projects/*/*.jsonl`, scanning every root declared in `~/.claude/transcript-config-dirs` in addition to the active profile; no network calls, no writes. `analyze-context.py --top` and `token-analyzer.py` print project names and session IDs from every declared account.

  ```bash
  token-analyzer             # all-time
  token-analyzer --since 7d  # include token activity from the last N days (e.g. 2d, 7d)
  ```

- **`transcript-analysis.py`** — analysis toolkit for Claude Code transcripts (`<config-dir>/projects/*/*.jsonl`, unioned by default across every root declared in `~/.claude/transcript-config-dirs`, with single-account exceptions listed in `docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"; single-account scope alone does not make a figure publishable, see `docs/private-project-redaction.md` § "Publishing a tooling measurement"); local-only reads except the subcommands `docs/transcript-analysis.md` lists as calling `gh` or writing to disk. Invoked directly: `python3 ~/.claude/scripts/transcript-analysis.py <subcommand>`. The per-subcommand reference is the files that the index in [`docs/transcript-analysis.md`](transcript-analysis.md) lists; the `/transcript-analysis` skill documents which subcommand answers which question. For where each piece of its logic lives (the `transcript_analysis/` package vs. the script itself), see [`docs/transcript-analysis-architecture.md`](transcript-analysis-architecture.md).

- **`record-cost-ledgers.py`** — `record-cost-ledgers.py <directory>` runs `pr-cost --record --all-accounts --this-repo` for the repository that holds `<directory>`, and keeps the run's output. It is meant for unattended runs, and nothing starts it yet. [`docs/pr-cost.md`](pr-cost.md) says what the opt-in then covers.
  - **Exit codes:**
    - `0`: `pr-cost` exited 0, or the session account's `pr_cost_recording` is off, in which case nothing starts and nothing is written.
    - `1`: anything else that goes wrong, including an opt-in that cannot be used, whether or not the key reads as off.
    - `2`: a wrong argument.
  - **Run files:** each run writes a new file in `<config-dir>/ledger-runs/`. A failure before the file is created goes to stderr and leaves none.
    - The name starts with a key for the repository, which all its worktrees share, then the UTC start time.
    - The last line is JSON with `pr-cost`'s exit code, negative when a signal ended it.
    - A file with no last line is from a run that is still going, was stopped, or failed before it could write that line.
    - A run that exits 0 can still print a line to act on.
    - Nothing deletes them. They are readable by their owner only, and git ignores them.
  - **Do not publish one.** It can hold other opted-in accounts' output, and config paths and config lines, those of accounts not opted in included.
  - **Unset `PR_COST_LEDGER_PATH` when more than one account resolves.** Every run that starts `pr-cost` fails otherwise.
  - **No hook or other trigger may start it** until an unattended run does both of these, whatever the given directory's own git data says.
    - It reads only worktrees of that directory's own repository.
    - It sends nothing to an `origin` host that has no stored `gh` sign-in. A token in the environment does not count as one.

- **`compaction-context.py`** — derives the facts a compaction must keep verbatim from one session transcript. `state --transcript PATH` prints a block of three things:

  - The skills loaded this session, each with its SKILL.md path, most recently loaded first.
  - The branch's plan file.
  - The five newest prompts, quoted from the transcript, oldest first. A prompt sent headless through `claude -p` is preceded by a label line saying so. A prompt longer than 1,500 characters is cut to its first and last 750 characters around an omission marker, `… [N characters omitted] …`, that names how many characters it dropped. A prompt only slightly over 1,500 characters stays whole when the cut would not shorten it. A skill slash invocation is quoted as `/NAME <args>`.

  The plan line names the absolute `<checkout root>/.claude/plans/<slug>.md`. It carries a sentence saying the block does not check who wrote the file or whether the session used it. The script reads the file `PATH` names and checks the checkout's `.git` and plan file on disk. It makes no network call and writes nothing.

  The plan line is silently left out when:

  - the plan file does not exist;
  - the plan path, which holds the checkout root and the branch slug, has a character outside `[A-Za-z0-9._/@+-]` or a `..` segment;
  - the recorded `cwd` is relative, longer than 4,096 characters, or has no `.git` ancestor;
  - the plan file is a symlink;
  - `.claude` or `plans` is a symlink, or the plan otherwise resolves outside `<root>/.claude/plans`;
  - no main-thread record carries both a branch and a cwd, or the branch is detached HEAD;
  - a filesystem probe raises an error.

  ```bash
  python3 ~/.claude/scripts/compaction-context.py state --transcript <path-to-session>.jsonl
  ```

  Limits and omissions:

  - **Output limits:** the block stays within 9,000 code points. Over that it drops older prompts first, then the least recently loaded skills, and never drops the newest prompt or the plan line. The one exception is a block whose framing text, plan line and newest prompt alone exceed 9,000 code points. That takes a newest prompt made almost entirely of `~` characters, whose fences grow with it, together with a plan path near the longest the filesystem accepts. Each prompt is also cut to the per-message limit above.
  - **Exit codes:** it prints nothing and exits 0 when the transcript holds no skill, prompt or plan file. It exits 1 with one stderr line when the file cannot be opened. Exit 1 is also the interpreter's default code for an import-time or other uncaught failure outside `main`, with a traceback and no `compaction-context:` stderr line, so exit 1 alone does not show the transcript was the problem. An argparse usage error exits 2. It exits 3 with one stderr line naming the exception type on an unexpected internal error, a failed write of the block included. A record or line it cannot interpret costs that record or line, not the block.
  - **Silent omissions:** a skill directory holding a space, a non-ASCII letter, another character outside `[A-Za-z0-9._/@+-]` or a `..` segment yields no skill line. The plan line has its own omission list above. The block also omits AskUserQuestion answers, typed prompts older than the fifth newest, and a typed prompt that opens with a tag-shaped token.
  - **Redaction limit:** do not paste a hand-run block into a PR, issue or channel: it carries the engineer's prompts and absolute paths and is not safe to publish, whatever the channel.
    - Quoted text is not redacted.
    - Leaving the quoted prompts unredacted holds only while the block reaches the model as SessionStart `additionalContext` after the summary, never as PreCompact stdout.
    - Once a compaction hook injects the block, a secret pasted into one of the five newest prompts returns to context at each compaction that quotes it and is copied into later transcript records.
    - The quoted set is the last five admitted prompts by transcript file order, so a prompt from a rewound branch that remains in the file may be quoted.
    - A secret can also persist in later compaction summaries beyond the five-prompt window, with no lifetime the script controls.
    - The output can contain raw terminal control bytes, so view a hand-run block through something that escapes them.
  - **Verified build and Python target:** the record shapes it reads were verified on one Claude Code build, which `docs/precompact-hook-behavior.md` § "What survives compaction — survival probe findings" names alongside the re-verify-by date. It targets Python 3.14, the version CI pins and the README's floor.

- **`post-crash-sessions.py`** — enumerates Claude Code sessions orphaned by an unclean shutdown, including a same-day crash that never rebooted the machine, and prints `cd <cwd> && claude --resume <id>` commands for recoverable ones. Cross-references the session registry (`<config-dir>/sessions/<pid>.json`), scheduled-task lock files (`<project>/.claude/scheduled_tasks.lock`), the transcript corpus, capture-session-id.sh's `<config-dir>/sessions/<pid>` lookup files, and record-session-end.sh's `<config-dir>/session-end-records/<pid>` SessionEnd records — see the script's module docstring for the per-source evidence-weighting rationale. `--config-dir DIR` (repeatable) also scans an additional Claude Code config profile; absent this flag, every root declared in `~/.claude/transcript-config-dirs` is scanned by default too, and passing `--config-dir` explicitly overrides that default. `--redact` maps project directories and session ids to ordinals and drops git branch names, for pasting into a public issue or channel — unredacted is the default, and the text report always carries a not-publish-safe footer either way. `--json --details` adds what a consumer needs to group and filter sessions (see the contract below). Stdlib-only, no `requirements-dev.txt` dependency. Complements `resume-context.sh` below: this discovers *which* sessions are recoverable at all and prints the raw `claude --resume` invocation, while `resume-context.sh` handles the deliberately-authored `/handoff`/`/brief` continuity-file path. Read-only — writes no file, ever.

  ```bash
  post-crash-sessions                              # scan active profile + every declared root (default)
  post-crash-sessions --config-dir ~/.claude-work   # scan active profile + only this dir — overrides the declared-roots default
  post-crash-sessions --redact                      # ordinal-mapped output safe to paste publicly
  post-crash-sessions --crash-window-hours 72       # recover sessions from a crash up to 3 days ago (--near-boot-hours also accepted)
  post-crash-sessions --json --details              # adds names, branches, last work and exit at the prompt, restarts
  ```

  Gated `--json` consumption. The filter refuses when `schema_version` is not 1 or `refuse_reasons` is missing, not an array, or non-empty, and selects `resumable` and `possible-crash` rows only. A `transcript-only` row is left out because no liveness check ran on it. Adding `or .classification == "transcript-only"` to the classification `select` opts in, and the operator must then confirm each such session is not still open before anything resumes it (see the contract below):

  ```bash
  set -o pipefail
  post-crash-sessions --json | jq -r '
    if .schema_version != 1 then error("unsupported schema_version: " + (.schema_version | tostring))
    elif (.refuse_reasons | type) != "array" then error("refusing: refuse_reasons is missing or not an array")
    elif (.refuse_reasons | length) > 0 then error("refusing: " + (.refuse_reasons | join(",")))
    else .sessions[]
      | select(.classification == "resumable" or .classification == "possible-crash")
      | select(.config_dir != null and .cwd != null)
      | [.classification, .config_dir, .cwd, (.evidence_sources | join("+")), .session_id] | @tsv
    end'
  ```

  **`--json` contract (`schema_version` 1).** Stdout is one JSON document and nothing else; warnings go to stderr. Every classification is emitted, `live-process` and `confirmed-clean-exit` included, and filtering is the consumer's policy. The output carries raw `config_dir` paths, session ids, working directories, and git branch names. It does so even when the declared-roots file, not `--config-dir`, chose the roots (the text report withholds the `config_dir` paths there unless `--config-dir` was passed or a single root was scanned). With `--details` it also carries session names, Remote Control ids, the directories and branch names under `branches`, and work, exit, and restart times. A session name can restate conversation content. The output is **not publish-safe**: the document says so in-band as `"publish_safe": false`, and `--json` with `--redact` exits 2.

  To read session names from the active profile alone, pass its own directory to `--config-dir`. The flag replaces the declared roots and still scans the active profile. Without it, session names come from the active profile and every declared root, so one document can hold names from several accounts.

  Top level: `schema_version`, `publish_safe`, `generated_at` and `boot_time` (epoch seconds; `boot_time` null when undeterminable), `crash_window_seconds`, `refuse_reasons`, `ps_usable`, `find_timed_out`, `unvalidated_registry_versions`, `unparsed_registry_entries`, `unparsed_lock_files`, `config_dirs`, `sessions`.
  - `config_dirs` is scan coverage: the resolved absolute path of every root scanned, whether or not any session mapped to it.
  - `unvalidated_registry_versions` holds registry version strings. It is informational: a version the tool has not validated changes no parsing, so it is not a refuse reason. It can still signal registry format drift, so a consumer that wants a stricter gate may refuse on a non-empty list.
  - `ps_usable`, `find_timed_out`, `unparsed_registry_entries`, and `unparsed_lock_files` are the raw values behind `refuse_reasons`.

  Each `sessions[]` object, in session-id order:
  - `session_id`, `classification`: one of the seven values below. The text report prints a resume command only for `resumable`, `possible-crash`, and `transcript-only`. A consumer treats any value it does not recognize as not actionable. Each value is defined by its guarantee and the consumer action it implies. The evidence rules live in `_classify_session` and the module docstring.
    - `resumable` and `possible-crash`: no tracked pid was found live, at least one was found dead, and a main transcript exists. Other tracked pids may be indeterminate. `resumable` means the tool found crash evidence. `possible-crash` means a clean exit is not ruled out. Both are resume candidates and carry the same launch authority.
    - `transcript-only`: the session has no tracked pid, so no liveness check ran. The operator must confirm it is not still open before resuming it, and a consumer never auto-launches it.
    - `live-process`: a tracked pid was found live. Never resume it.
    - `crashed-no-transcript`: crash evidence exists but there is no main transcript to resume. Not actionable.
    - `confirmed-clean-exit`: the session ended deliberately. Not actionable.
    - `unknown`: the evidence is missing, unparsable, or contradictory. Not actionable.
  - `evidence_sources`: sorted subset of `registry`, `lock`, `lookup`, `transcript`, `session_end`.
    - It is informational, not a verdict. A registry-backed row can still be `unknown`, `live-process`, or `possible-crash`.
    - The absence of `registry`, `lock`, `lookup`, or `session_end` proves nothing.
  - `cwd` (nullable) and `cwd_missing`. `cwd_missing` is evaluated when the report is generated, is false when `cwd` is null, and is always false for `live-process` rows.
  - `config_dir`: resolved root the tool attributes the session to.
    - A null `config_dir` means the only evidence is a scheduled-task lock. Such a row is never actionable, and a consumer must never fall back to its ambient account.
  - `git_branch`: the branch recorded on the first record with a cwd in the session's main transcript. It is null when there is no main transcript, and when that record carries no branch.
  - `last_activity`: epoch seconds, a best-effort display hint, nullable. Its source is unspecified.
  - `detail`: human prose, not part of the contract.

  `--details` requires `--json`. It reads whole transcripts and adds the fields below, which are absent without it.

  `name`, `remote_control_id`, `branches`, and `last_worked_at` come from the transcripts of the session id under the row's `config_dir`, or under every root when `config_dir` is null. Of those four, only `branches` draws on subagent transcripts. A session can have several main transcripts. They are read oldest first by modification time, so "last" below follows that order. A record or file the run cannot read is left out of `name`, `remote_control_id`, and `last_worked_at` without marking them, so their "last" and "newest" cover only what was read.
  - `sessions[].name` (nullable): the session's last custom title, else its last agent name, else its last AI title.
  - `sessions[].remote_control_id` (nullable): the last non-empty Remote Control id written to a main transcript.
  - `sessions[].branches` (nullable): distinct `{cwd, git_branch}` pairs. Both fields are nullable.
    - Pairs are in first-seen order. The main transcript that supplies the row's `cwd` and `git_branch` comes first, then the other main transcripts, then the subagents'.
    - It is null when a branch may be missing, because a transcript of the session id could not be read in full or lies under another config dir.
    - A `live-process` session's pairs come from main transcripts only.
  - `sessions[].last_worked_at` (nullable): epoch seconds of the newest prompt or model reply in the main transcripts. A built-in command such as `/exit` is neither, and nor is a task notification, a peer message, or a placeholder reply Claude Code writes itself.
  - `sessions[].last_exit_at` (nullable): epoch seconds of the newest SessionEnd record under this session's id whose reason is `prompt_input_exit`, in the session's config dir or in another that shares its main transcript through a symlink. Null does not mean the session never exited at the prompt. Records are one file per pid, so a later process with the same pid can replace one. `record-session-end.sh` also deletes records older than 30 days.
  - `boot_history` (top level, nullable): the boots `last reboot` lists, newest first, as `{booted_at, shutdown_recorded}`. `booted_at` is epoch seconds to the minute. `shutdown_recorded` says whether a shutdown was recorded since the boot before, and is null for the oldest. The field is null off macOS and when the command fails or times out.

  `session_id`, `cwd`, `git_branch`, `detail`, `name`, `remote_control_id`, `branches`, and the `unvalidated_registry_versions` strings are untrusted data. Never put them into a prompt or a shell string, and treat `git_branch` and `branches[].git_branch` as display-only.
  - C0 control characters, DEL, and surrogate code points are stripped, except that `cwd` and `branches[].cwd` are instead null when the recorded path holds one. `name` also loses C1 controls and bidi control characters, which survive in the other values of the `--json` document. Shell metacharacters survive in all of them.
  - `session_id` can originate from a `scheduled_tasks.lock` file found under a cloned repository, so validate its grammar before use.
  - `cwd`, and each `branches[].cwd`, must be an absolute, existing directory that does not begin with `-` before a consumer uses it.
  - Launch only through an argv-array exec, never a shell string.
  - tmux shell-command arguments and format strings (`#(...)`) are sinks for these values.
  - Never parse `detail`.

  Refuse to act on the document whenever `refuse_reasons` is non-empty, including a reason the consumer does not recognize, so a reason added later fails safe. Each reason means evidence may be missing. An empty `refuse_reasons` means only that none of the reasons listed below applies. It is not a claim that the evidence is complete.

  Each reason below states whether it clears and how. The text report (rerun without `--json`) prints a WARNING or NOTE line for each reason, but the `unparsed_*` line gives counts only and never names a file.
  - `ps_unusable`: `ps -o lstart=` returned no usable output, so no pid liveness could be confirmed and every row is `unknown`. No flag clears it.
    - Causes: a `ps` that lacks that output specifier, a `ps` timeout or launch failure, and a malformed pid (negative or out of range) in a registry, lock, or bare-pid file, which makes the one batched `ps` call fail.
    - A rerun clears the first two causes only if the condition was transient.
    - For the third cause, the operator inspects the pid files.
  - `find_timed_out`: the `scheduled_tasks.lock` sweep of the home directory did not finish, either because it exceeded its fixed time limit or because `find` could not be started. Lock evidence may be missing. The "Locations read" bullet under `unparsed_lock_files` names what is read besides the sweep. No flag changes the limit. It clears when a rerun finishes the sweep in time. It does not clear while `find` cannot be started on this machine.
  - `unparsed_registry_entries`: a `*.json` file directly under a scanned `sessions/` directory is rejected by `_read_registry`, or a `sessions/` directory could not be listed. That file or directory is excluded from every row. It clears once every `sessions/` directory under `config_dirs` can be listed and all of its `*.json` files parse. The tool names neither, so the operator must inspect them.
  - `unparsed_lock_files`: a `scheduled_tasks.lock` file is rejected by `_read_lock`.
    - Locations read: files found by the sweep of the home directory, such as one inside a cloned repository, and `.claude/scheduled_tasks.lock` in the first recorded working directory of each scanned main transcript and of each transcript directly under a `subagents/` directory. Such a directory can lie outside the home directory. The tool does not name the file, so the operator must search both locations.
    - Clears when the file is repaired or removed.
    - Before removing, inspect it: check which project owns it and whether a Claude Code session is running there. Many first-party locks failing at once suggests the lock format changed and the tool needs an update, not a deletion. Remove only a file confirmed to be junk or stale.
  - `no_registry_directory`: no scanned config dir has a `sessions/` directory, so registry evidence is unavailable. It clears when a run scans a config dir that has one, for example by passing `--config-dir`.

  `sessions` is not a full inventory: `crash_window_seconds` bounds which lookup-file and transcript-only sessions appear.

  Re-run the tool immediately before acting and do not cache the document. A fresh session can overwrite a crashed session's registry entry at the same pid, and `generated_at` is the only staleness signal. On any failure exit (a usage error exits 2, an uncaught error exits 1) stdout is empty, and `| jq` succeeds on empty input, so use `set -o pipefail` or check the tool's exit status before reading "no sessions".

  Stability: adding a field, a `refuse_reasons` value, or a `classification` or `evidence_sources` value does not bump `schema_version`, and a consumer ignores fields it does not know. Removing or renaming a field or value, changing a type, or changing a classification's guarantee or consumer action does bump it. Changing the evidence rules behind a classification does not. A consumer rejects an unknown version. Raw registry fields (`status`, `procStart`, per-row `version`) and pids are deliberately not passed through: the contract is the tool's own verdict.

- **`mark-terminal.py`** — resolves a PID's controlling terminal and titles it, so a blocked or stuck session (a stuck lock, a hung command) can be found among many open terminal windows by PID alone. Resolves the TTY via `ps -o tty= -p <pid>` and writes an OSC 0 title-set escape sequence directly to the resolved `/dev/ttysNNN` device. The title is auto-derived from that PID's entry in the session registry (`<config-dir>/sessions/<pid>.json`) when one exists and isn't stale (a `procStart` mismatch means the pid was recycled since the entry was written); an explicit `--title` always wins. `--list` enumerates every currently-live registry entry with its PID/TTY/cwd, for the "many windows open, which one is it" case. `--config-dir DIR` (repeatable) follows the same precedence as `post-crash-sessions.py` above. macOS/BSD only — exits loudly on Linux/WSL2, where the no-tty sentinel and `/dev/ttysNNN` naming this relies on are shaped differently. Complements `post-crash-sessions.py` above: that discovers *which* sessions are recoverable, this answers "which open window is this live PID."

  ```bash
  mark-terminal 12345                    # title PID 12345's terminal, auto-derived from the session registry
  mark-terminal 12345 --title "stuck"    # explicit title, overrides auto-derivation
  mark-terminal --list                   # list every live session's PID/TTY/cwd
  ```

- **`marker.sh`** — write and remove review markers on behalf of workflow skills. `/code-review`, `/skill-review`, `/plan-review`, `/ready-for-review`, `/respond-pr`, and `/ai-instruction-and-memory-files` write or activate markers via `~/.claude/scripts/marker.sh`. `enforce-marker-script-shape.sh`'s `MARKER_SHAPE` enumerates the valid invocation shapes; every shape except the two `clear-stale` forms (which prompt for confirmation instead) is allowlisted in `settings.json` for silent auto-approval (see [`docs/hooks.md`](hooks.md)). `deactivate` removes the active-bypass marker, and `clear-stale` evicts markers and review-pr artifacts left by dead sessions. `resume ready-for-review` re-activates the ready-for-review marker of an open run whose marker lapsed, only while a clean cumulative review matches the current cumulative diff, a review that may predate the run. The run record that gates it persists until the same session runs `deactivate ready-for-review`, and nothing else reaps it. `activate ready-for-review` refuses such a run so the agent runs `resume` instead. `marker.sh --help` owns the exit statuses of all four. After a successful `write plan-review`, it prints `plan-review marker covers: <absolute path>` for each file in the active `.claude/plans/` set. `announce-approved-plan-path.sh` relays those lines; its header lists when nothing is printed or announced (see [`docs/hooks.md`](hooks.md)).

- **`diff-size-ack.sh`** — records the engineer's `Proceed anyway` answer to the diff-size gate for the current branch. Takes no arguments: any argument exits 2. Run it as the bare command `~/.claude/scripts/diff-size-ack.sh`, from the branch's directory, after the gate's deny and the engineer's answer. It is listed under `permissions.ask`. See `require-diff-size-prompt.sh` in [`docs/hooks.md`](hooks.md) for the gate, the latch it writes and the documented, unobserved ask-prompt behavior in auto mode and `bypassPermissions`, and the hook's header for the `dontAsk` and unmatched-spelling cases. The script's header owns its exit statuses.

- **`marker-clear-stale.py`** — the sweep `marker.sh clear-stale [--dry-run]` runs to evict orphaned entries under `<config-dir>/.*-active.d/`: active-bypass markers, plus the `.body`, `.provenance`, `.diff`, and `.context.json` artifacts `review-pr` leaves in `.review-pr-active.d/`. Usage: `marker-clear-stale.py CONFIG_DIR DRY_RUN` (`DRY_RUN` is `"1"` or `"0"`), or `marker-clear-stale.py --pid-alive PID`, the one-PID probe `marker.sh status` runs after its own `kill -0` fails. It never removes a `.run-started` run record, whatever its age. Records from runs abandoned after `/clear`, `--fork-session` or a killed session therefore accumulate in `.ready-for-review-active.d/`. The script's module docstring owns the output format and the exit status.

- **`findings-path-suffix.sh`** — prepares this review round's reviewer-findings destination and prints its `<epoch>-<slug>` suffix. Invoked once per round by `/code-review`, `/plan-review`, and `/ready-for-review`, each of which reuses the printed suffix across every reviewer spawned in that round. See [`docs/design-decisions.md`](design-decisions.md) §12 for the `findings_path` mechanism this feeds.

- **`review-ledger.sh`** — append-only review-narrative ledger. `/code-review` appends a row for each finding disposition and a STOP row for each stop no finding row records, so a compaction, a session resume or a new session on the branch keeps which findings were raised and how they were decided. Subcommands are `append`, `show`, `render` and `clear-stale`, and `review-ledger.sh --help` states their flag grammar, the `--source`, `--ref` and carry rules, the `show` header shape, the `render` output and exit codes, and the exit-status split. This entry records what the usage text does not. The script sources `_review-ledger-lib.sh` and `_branch-records-lib.sh` from beside it. See [`docs/hooks.md`](hooks.md)'s `session-marker-dashboard.sh` entry for how the ledger file is keyed and its "Who may write the review ledger" section for which callers may append.
  - **Install.** `review-ledger.sh` exits 2 when `_review-ledger-lib.sh` or `_branch-records-lib.sh` is not linked beside it. The user runs `./install.sh` from the claude-config checkout, or re-runs whichever installer stows the packages that `claude/.claude/scripts/stow-packages.sh` lists. `./install.sh` stows into `$HOME` only.
  - **Retention sweep.** With the `agent_branch_records` key on, the sweep copies each stale ledger file into the branch-records archive before removing it. See [`docs/agent-branch-records.md`](agent-branch-records.md) for the layout, failure handling and what each trigger prints.
  - **Files.** `append` creates the ledger directory 0700 and each new ledger file 0600, because rows hold verbatim engineer quotes. An existing directory or file keeps its mode, so a quote row appended to a file with a wider mode lands at that mode. `append` and `show` exit 2, and `render` exits 1, when the ledger file is a symlink or not a regular file, and `append` applies the same refusal to the lock file. The check refuses symlinks and non-regular files only. It is a point-in-time test, not an atomic no-follow open, and it does not detect a hard link, which is a regular file, so `ln -f -t <ledger directory> <file>` (a residual the hook's header lists) yields a ledger the check accepts. The refusal tells the caller to stop and report the path to the engineer without removing it, because an object planted there may be evidence of a write that bypassed the review-state hook, and `rm` is unscanned by that hook. The engineer recovers by inspecting where the link or non-regular object points and what created it, then removing it and re-running the command.
  - **Show and the session file.** In branch scope `show` also reads this worktree's own session file. That file holds rows appended while HEAD was detached and rows appended earlier on the default branch. The default-branch rows appear in a later feature branch's `show` and count toward its `max_round`, and rows carry no scope field to tell them apart. A subcommand that builds PR text from the ledger reads only the resolved file, never the session file. `show` prints each row through the shared `clean` step described under Render, so the stored row stays verbatim and the printed one does not carry format characters. Rows from that file also count toward `/code-review`'s second-noise-verdict stop and its contradiction-route site count.
  - **Show `--out`.** `show --out <path>` writes the cleaned rows bare `show` prints. `review-ledger.sh --help` states the target rule, the stdout lines and the exits, and this bullet records only what the usage text does not.
    - `--trend`, accepted only with `--out`, adds a second stdout line, `trend: <series>`, which `announce-branch-review-history.sh` hands to every `plan-architect` dispatch. `review-ledger.sh --help` states the series' format and counting rules.
    - `show --out` shares `render --out`'s `_review_ledger_check_out`, whose ignore check fails closed: anything other than git's confirmation that the target is ignored refuses.
      - The check covers only the target's name. It covers the killed-write temporary `<path>.XXXXXX` only when the ignore entry is directory-form, as the `agent-reviews/` entry `findings-path-suffix.sh` writes is. A file-form entry such as `agent-reviews/*.md` leaves the temporary unignored.
    - The path check, the stale-target delete and `mkdir -p` all run before the session is resolved. `render` creates the directory only after the ledger resolves.
    - The write goes to a temporary file beside `<path>`, moved into place with `mv`, at mode 0600.
    - Two concurrent runs to the same path can remove each other's file, because each deletes the target first.
    - Under a rejected date `test()` construct (see jq version), `show --out` writes no file and exits 1 after deleting the stale target. The usage text states the exit.
    - The file copies full rows, engineer quotes included, and stays until a zero-row `show --out` to the same path, a failure after the delete, or the worktree's removal.
  - **In-flight branch.** A branch whose earlier rows sit in per-session files starts with an empty branch ledger. The first new session on it re-decides those findings once.
  - **Reset.** To clear a branch's ledger, delete the branch ledger file among the comma-joined paths after `files=` in the header `review-ledger.sh show` prints on stderr. In branch scope the header lists the branch file first, then the session file, and lists only non-empty files. A header with one path therefore names either the branch file alone or, when the branch file is empty or absent, the session file. That also clears the rows of a deleted branch whose name was later reused, because a recreated branch at the same path resolves to the same file. Deleting the ledger leaves its `--out` copies under `agent-reviews/`, which hold the same rows or quotes: the `review-history-*`, `review-ledger-*` and `pr-body-*` files, plus a killed write's `.XXXXXX` temporary beside any of them. Delete those too. Delete the branch-records archive's copies by hand too; see `docs/agent-branch-records.md`. The archive keeps what it copied while `agent_branch_records` was on, which can include these rows and files, and nothing prunes it.
  - **Call tally.** The comment above the append in `review-ledger.sh` lists the calls an append makes that can hang. With neither `timeout` nor `gtimeout` on PATH, the capped calls lose their 5-second bound.
  - **jq version.** No CI job installs jq 1.6 to exercise it. The script and its library are read against that grammar, not run on it. The unrun constructs include the Oniguruma classes of the shared `clean` step (`\p{Cf}`, `\p{Zl}`, `\p{Zp}`), and the date-shape `test()` in `event_time_text` and in the dashboard. A construct that jq or its regex engine rejects fails by site: `show` and `render` print no rows and exit 1, `--ref` exits 2 with "could not read the ledger to check --ref", the quote echo prints its `(not shown: jq could not clean it)` placeholder, a rejection message that echoes a caller value uses the `[[:cntrl:]]` fallback the `_review_ledger_reject` header comment describes and prints after jq's own error line, and the dashboard summary vanishes with no message because its jq stderr goes to `/dev/null`. A carry exits 2 at `--ref` for the same reason, because the lookup cleans first. The carry-line placeholder appears only when its own clean call fails alone, for example on a timeout. Under a rejected date `test()` construct `show` still prints the cleaned rows, without a header. Because of the id splice `${LINE%\}}` in `append`, `append` parses the row it built, id included, before writing it, and exits 2 with "The row was not recorded" when the row does not parse, so a misexpanded splice cannot leave a row every reader skips.
  - **Flags.** The script, not the skill text, enforces which flags each disposition needs. An empty value for `--ref`, `--decided-by`, `--engineer-quote`, `--defer-criterion`, `--cited-line`, `--reviewer`, `--stop` or `--architect-matched` is rejected rather than read as an omitted flag.
  - **Consult verdicts.** A `CONSULT` row records a round-cap consult's verdict for `/code-review`'s second-noise-verdict stop. It is not a decision, so `render` never publishes it, `--trend` skips it and the dashboard does not count it. Its round counts toward `show`'s `max_round`. A `CONSULT` row cannot be retracted because `--ref` is rejected on it. An over-count still stops each later noise verdict, which the engineer clears with the stop's "continue review" answer, and only the ledger sweep removes the rows.
  - **Stop records.** `--stop` names a stop's rule from the library's closed list, and a STOP row records a stop no finding row records. Its rationale holds the chosen option, never the engineer's words. `--architect-matched yes|no|neither`, accepted only with `--stop`, records whether the engineer chose an architect return's position, the orchestrator's, or neither at that stop.
    - Readers treat a STOP row this way:
      - `render` never publishes it.
      - `--trend` skips it.
      - The dashboard does not count it.
      - `show --out` copies it, as it copies every row.
      - Its round counts toward `max_round`.
    - From schema 7 every row stores `stop` and `architect_matched`, and older rows have neither key.
    - A later PR that removes a stop corroborates each record it relies on against the engineer's answer in the transcript, or a keep's record against the quoted engineer SETTLED row that logs that keep, never against STOP counts or `architect_matched` alone.
      - Retention: transcripts age out under Claude Code's `cleanupPeriodDays` setting. The branch-records archive keeps a transcript past it only when a cleanup script copied it while archiving its worktree with `agent_branch_records` on. The `transcript-analysis.py` commands read those copies (`docs/transcript-analysis.md` § "Archived transcripts"). So a record whose transcript is in neither the live corpus nor the archive can rank stops but cannot justify removing one.
      - Reason: the append gate bars roster agents from every append and every subagent from `--engineer-quote`. That bar is best-effort, and the header comment of `claude/.claude/hooks/enforce-marker-script-shape.sh` lists its residuals. A non-roster subagent or the main session can therefore write `--stop`, `--architect-matched` and a STOP row. Only an engineer SETTLED row's quote is kept from subagents.
    - [`docs/design-decisions/review-ledger-stop-records.md`](design-decisions/review-ledger-stop-records.md) states how they are read.
  - **Lanes.** Each ADDRESS, DEFER and SETTLED row stores the declared lanes of its finding in a `reviewers` array (a `--relog` row stores its `--ref` decision's lanes).
    - Values come from `_LIB_REVIEWER_PERSONA_AGENTS` plus `orchestrator`, `skill-tool` and `unrostered-agent`. A reviewer agent outside that roster takes `unrostered-agent` until it joins `_LIB_REVIEW_ONLY_AGENTS` and gets its own lane.
    - No ranking may rest on lane integrity. The lane and the `--relog` choice are an unauthenticated declaration by any principal the append gate's denial list does not cover. In practice that principal is the session running `/code-review`. The gate, `enforce-marker-script-shape.sh`, is best-effort: its residuals are listed in that file's header comment.
    - CLEAN, CONSULT and STOP take no lanes; ADDRESS, DEFER and SETTLED take at least one lane (`--reviewer`) or `--relog`, never both. `--relog` marks a row that re-logs its `--ref` decision and copies its lanes, unchecked against the roster.
    - The row stores `reviewers` sorted and duplicate-free. It is `[]` on CLEAN, CONSULT and STOP and on a copy of a row that holds no lanes, and absent on a row from before schema 5.
    - A second append of one finding with other lanes lands as a second row when the row is ref-less or a carry. On any other `--ref` row it is rejected as no longer live.
  - **Pass kind.** From schema 8 each row stores `pass_kind`, one of `staged`, `cumulative`, `review-pr` or `other`. `code-review/SKILL.md` § "Step 0.1 — Short-circuit already-reviewed diff" says which value a round passes.
    - `append` refuses a row without one of the four, so every row at schema 8 or more holds one.
    - A row is below schema 8 when its `schema_version` is absent, not a number, or less than 8. Such a row has no `pass_kind`.
    - A pass kind belongs to a round, as "To compare two rounds" below forms rounds. A round's pass kind is the one value its rows at schema 8 or more hold. A round with no such row, or with two values among them, has an unknown pass kind, which is none of the four.
    - Every row of a round counts under its round's pass kind, a row below schema 8 included. A pair's tally of round N+1's rows therefore counts under round N+1's pass kind.
    - A row below schema 8 takes its round's pass kind on the round number alone, so the count is only as good as that session's round sequence.
    - A CONSULT or STOP row is left out of its round, as "To compare two rounds" has it. It counts under its own `pass_kind`, or as unknown below schema 8 even when its round has a known pass kind. STOP rows began at schema 7, so a STOP row below schema 8 is a schema-7 row.
    - The value is the appending session's declaration. Nothing checks it against the diff the round reviewed.
    - An append whose round already holds a row at schema 8 or more with a different `pass_kind` still lands and exits 0, and prints a stderr notice naming the stored kind and saying the round now reads as an unknown pass kind.
    - `pass_kind` is in the dedup key, so an append that repeats a landed row with another value is not a retry:
      - A ref-less row or a carry lands as a second row. Its round then holds two values, and a per-row tally counts that finding twice.
      - Any other `--ref` row is rejected as no longer live, so a landed `--ref` row's pass kind is final.
      - A `--ref` append that landed before schema 8, retried after it, is rejected as no longer live, because the landed row has no `pass_kind`.
    - `show` prints `pass_kind`, and `render` does not.
  - **Id and site hash.** Every row gets a script-stamped `id`, the first 12 hex digits of the row's sha256. Only a range-form `DEFER` or `SETTLED` row also stores a `site_hash`, and it never renders. The `id` renders in full in the Id column, and 12 digits stay below the redaction gate's 32-digit hex-run detector.
  - **Reviewed state.** From schema 6 each row stores `reviewed_head`, the commit HEAD named, and `reviewed_tree`, the index written as a tree object. Both are read when the row is appended.
    - Either field can be empty, and the row lands either way. The row does not record why a field is empty.
    - `append` prints a line starting `review-ledger.sh: the reviewed state was not fully recorded` when it leaves a field empty, except in three cases that print nothing:
      - `reviewed_head` when git reports no HEAD commit. That covers a branch with no commit, and also a repository git cannot read, so a silent empty `reviewed_head` can hide a broken repository.
      - `reviewed_tree` with no index file.
      - `reviewed_tree` when the index has unmerged entries.
    - The note goes to `append`'s stderr, so only the session that ran the append sees it, and a `review-orchestrator` return does not relay it. A retry leaves an empty field empty, as the dedup bullet below says.
    - A step that times out ends the capture, so a hung call costs one capped call's time limit after the steps before it. A capture that never times out takes the sum of its steps' times, which grows with the size of the index.
    - The tree is written from a copy of the index, so an append never takes the repository's index lock.
    - Both record the state at append time. `code-review/parts/LEDGER.md` § "Review-narrative ledger" runs a round's appends before any fix is dispatched or applied, but nothing checks that a session follows that order. A fix staged before the append, a change staged or committed between the review and the append, or an unstaged edit a reviewer read makes the stored state differ from what the round reviewed.
    - `append` pins each non-empty `reviewed_tree` under the local ref `refs/review-ledger/<YYYY-MM>/<tree id>`, where `<YYYY-MM>` is the first seven characters of the row's `event_time`. The ref points at the tree, so `git gc` keeps the tree and every object under it until the pin is deleted. Rows that share a tree and a month share one ref.
    - Linked worktrees share the namespace, so a pin outlives its worktree and its branch. `git push` sends a pin only under `--mirror`, to a mirror remote (below), or under a refspec that covers the namespace, such as `refs/*:refs/*`.
    - Other git use meets the pins too. This is unverified:
      - A remote whose `remote.<name>.mirror` is true, which `git clone --mirror` sets on `origin`, makes a plain `git push` send the pins.
      - A fetch whose refspec maps into `refs/*`, as `git clone --mirror` sets up, deletes the pins when it prunes.
      - Unfiltered ref listings show them, such as `git for-each-ref`, `git show-ref`, `git log --all` and an editor's ref picker.
      - Tools that copy or walk every ref carry them, such as `git clone --mirror`, `git bundle create --all`, `git fast-export --all` and history-rewrite tools.
      - With `core.logAllRefUpdates=always`, each pin also gets a reflog file, which `git pack-refs` does not pack.
    - A pin that fails prints a line starting `review-ledger.sh: the reviewed tree was recorded but not pinned` to the same stderr as the note above, and the row still lands with both fields. A tree with no pin resolves only until `git gc` deletes it, once nothing reaches it and it is older than `gc.pruneExpire`, two weeks by default (`git help gc`).
    - Two appends that pin one tree at once can print that line although the other append's pin landed. The audit command below tells the two apart.
    - That line naming `timed out` can mean the killed `git update-ref` left a lock file behind, and later writes of that ref then fail on it.
    - To see git name the lock's path, run the audit command's hand pin below for that tree; `append` discards git's error. `docs/hooks.md` § "Gate deadlock recovery" gives the recovery and says what else the lock can block.
    - A pin can outlive every row. An append that aborts after the capture, or a retry deduped after the index moved, still pins its own tree. Deleting a ledger file takes its rows with it and leaves their pins, whether the stale-file sweep each append runs deletes it, `clear-stale` does, or the reader does under the Reset bullet above.
    - `reviewed_head` is not pinned, because a commit pin keeps every ancestor and placement compares head ids without reading the commit. A head commit resolves while a branch, a reflog or a remote's ref reaches it. Once its branch is deleted, a staged round's `git diff <reviewed_head> <reviewed_tree>` can stop resolving if that head was never pushed or was rewritten.
    - A pin writes no object, because `git add` and the capture already wrote them. It stops `git gc` deleting what nothing else keeps under its tree: staged file versions no kept commit holds, and the directory trees above them.
    - Each pin is a file of its own until `git pack-refs`, which `git gc` runs, moves it into `packed-refs` (`git help pack-refs`, and `gc.packRefs` in `git help gc`).
    - A large file in the index at an append is kept once for each version a recorded tree holds.
    - Run each command below in bash, from a worktree of the repository whose pins or ledger file it reads. Each assumes a full clone, because in a partial clone git can fetch from the promisor remote a missing object a command reads.
    - To measure what the pins alone keep, run `LC_ALL=C comm -13 <(git rev-list --objects --exclude='refs/review-ledger/*' --all | cut -d' ' -f1 | LC_ALL=C sort -u) <(git rev-list --objects --glob='refs/review-ledger/*' | cut -d' ' -f1 | LC_ALL=C sort -u) | git cat-file --batch-check='%(objecttype) %(objectsize:disk)' | awk '{n[$1]++; s[$1]+=$2} END {for (t in n) print t, n[t], s[t]}'`.
      - It prints one line per object type: the type, the object count and the bytes on disk. It prints only when done.
      - The pins' total is the sum of the byte column over every line.
      - Its run time grows with the repository's object count.
      - It also counts objects that only a reflog or an index holds, so it can overstate.
    - `git for-each-ref refs/review-ledger/ | wc -l` counts the pins.
    - To list recorded trees whose pin is missing, run this once for each ledger path `show`'s stderr header lists, as `FILE`: `jq -rR 'fromjson? | objects | select((.reviewed_tree // "") != "") | "\(.event_time[0:7]) \(.reviewed_tree)"' FILE | sort -u | while read -r month tree; do [ "$(git rev-parse --verify -q "refs/review-ledger/$month/$tree")" = "$tree" ] || [ -z "$(git for-each-ref --count=1 "refs/review-ledger/$month/")" ] || printf 'unpinned: %s %s\n' "$month" "$tree"; done`.
      - It prints one `unpinned:` line for each recorded tree whose ref is missing or names another object, in a month that still holds a pin.
      - It therefore lists nothing for a month deleted as below, and nothing for a month whose every pin failed.
      - Run it within `gc.pruneExpire` of the appends, while an unpinned tree still resolves.
      - `git update-ref refs/review-ledger/<YYYY-MM>/<tree id> <tree id>` pins a listed tree by hand.
      - Do not hand-pin a tree from a month you deleted. Once a later append pins a tree in a deleted month, the audit lists that month's deleted trees again.
    - Each pin runs the repository's `reference-transaction` hook, if it has one. A hook that rejects the update makes the pin print its note (`git help githooks`).
    - The tree capture's `write-tree` on the index copy also fires the repository's `post-index-change` hook, with `GIT_INDEX_FILE` set to the copy. Observed on git 2.50.1.
    - The hook runs inside the capped `write-tree`, so a hook that outlasts the cap shows up as a `timed out` note with an empty `reviewed_tree`. A slow hook was not run.
    - Nothing expires a pin. `git for-each-ref --format='delete %(refname)' refs/review-ledger/<YYYY-MM>/ | git update-ref --stdin` deletes one month's pins in one transaction. When git prints an error, it deleted none of them, as when a listed pin's lock is stranded.
    - A month also holds the pins of PRs still open in it. Once their trees are gone, every pair with a round whose tree only that month pinned is not placed, whether both rounds fall in the month or the pair crosses it.
    - Run `git gc --prune=now` only while no other git command writes to the repository.
    - Deleting a pin frees nothing by itself.
      - A later `git gc` deletes what only that pin kept, when nothing else holds it, once it is older than `gc.pruneExpire`. `git gc --prune=now` deletes it at once.
      - An object already in a pack goes only when a `git gc` repacks every pack, which `git gc --auto` does not do on every run (`git help gc`).
    - Neither field is in the dedup key. A retry after HEAD or the index moved is a no-op, and the landed row keeps the first attempt's state.
    - `render` never prints them. A full id is 40 or 64 hex digits, above the redaction gate's 32-digit hex-run detector. `show` and the file `show --out` writes carry them. The detector blocks a row copied from either into a commit or a PR body. It never catches an abbreviated id. `docs/private-project-redaction.md` § "The three scans" says where the detector runs. Anywhere else, keeping the ids out of published text is the writer's job.
    - Rows from before schema 6 have neither key.

    To compare two rounds:
    - Read rows from the branch ledger file alone, one line at a time with `jq`, skipping a line that does not decode to an object, as `show` does. `show` itself merges in the session file, whose rows can share a `session_id` and continue the round count, and no row field tells the two files apart.
    - The Reset bullet above says how `show`'s stderr header names the branch file. Nothing is compared when the header names no branch file:
      - The header reads `scope=session`.
      - The one path listed is the session file, which is named `<repo hash>.<session id>.jsonl` after the `session_id` its rows carry. It is listed alone when the branch file is empty or absent.
    - A round is the rows sharing one `session_id` and `round`, because other sessions on the branch file can reuse a round number. CONSULT and STOP rows are left out, because neither records a finding. A CONSULT row records a consult verdict and is appended before the round retries its denied spawn. A STOP row records a blocking stop's answer. Form rounds, and apply the two pairing rules below, from these whole groups, whatever their schema or state.
    - Pair round N with round N+1 only when round N has an ADDRESS row. A CLEAN round starts no fix, so the delta after it is new work.
    - Round N+1 is the same session's round N+1 when it has one. Otherwise it is the round-N+1 group whose earliest row is the first by `event_time` after round N's earliest row, because a resumed or new session continues the branch's round count.
    - Take a round's state from its earliest row by `event_time` that has a `schema_version` of 6 or more and a non-empty `reviewed_tree`.
    - A `--relog` row (a reopen, a gate-denial recovery or a `--carry-forward` withdrawal) and a retried append record the state at their own append time, which can follow the round's fix or commit.
    - Each ADDRESS, DEFER and SETTLED row of round N+1 is placed by its cited location: its `source`, or its `cited_line` on a carry (`decided_by` of `carry`), whose `source` is the decided text's range. A `path:N` location is the one-line range N to N. A location with no line, such as the path alone that names a file a fix creates, is not placed.
    - The tally is per row, and it covers every reviewer lane unless the reader filters rows on `reviewers`.
    - A `--relog` row counts like any other row of its round, because no field marks one. It stores its `--ref` decision's lanes, and a fresh decision on a repeat also stores a `ref`. A gate-denial recovery therefore repeats its decision's location in the same round.
    - Drop rows whose `ref` is set and whose `cited_line` is empty. These are reopen and `--carry-forward` withdrawal rows, gate-denial recoveries and fresh decisions on repeats. A reopen or a withdrawal adds an earlier decision's location, whose line numbers belong to the text that decision cited, not to round N+1's tree, so whether it reads inside is arbitrary.
    - A location is inside when any of its lines falls in a hunk's `+` range of `git diff -U0 <round N tree> <round N+1 tree>` for its file, and outside otherwise. Default context lines would count unchanged neighbours as changed.
    - Inside means changed between the two recorded states, not written by fix N. The delta also holds whatever else reached the index between the two appends, such as the engineer's own staged edits, a rebase or a merge. Each adds `+` ranges of its own, which push counts toward inside.
    - Inside is block-granular. An ADDRESS, DEFER or SETTLED `source` ranges the whole block the finding concerns, so a finding reads as inside when the delta changed any line of that block, not only the defect's own line.
    - A pair whose `reviewed_head` values differ, an empty one included, is placed and counted apart from pairs with one HEAD. A HEAD move means a commit, a rebase or a merge landed between the two appends. Consecutive cumulative passes bracket a committed fix, so leaving such pairs out would drop every cumulative pair.
    - Hunk boundaries follow the reader's `diff.algorithm`, and with `diff.renames` off a renamed and edited file reads as all `+` lines. Counts from readers with different diff config are therefore approximate at that margin.
    - A hunk header's `+c,n` covers lines c through c+n-1, and `+c` alone covers line c. A deletion-only hunk's `+c,0` covers no line, so the line before a deletion is not changed.
    - A pair is not placed, which counts as neither inside nor outside, in five cases:
      - Either round has no row with a state.
      - Either round's `reviewed_tree` fails `git cat-file -e <id>^{tree}`.
      - The two trees are equal, so no delta was recorded. That happens when round N was appended after its fix was staged and round N+1 was not, or when fix N left the index unchanged by round N+1's append. The first is the one late-append pattern the rows show.
      - The diff exits nonzero.
      - An `event_time` tie between rows or groups with different trees leaves the round's state or its pair ambiguous.
    - An unresolvable `reviewed_head` does not change a pair's placement. Once a tree is gone, every row that recorded it reads as not placed for good.
    - Placement assumes each round's rows were appended before that round's fix was staged, and no row records whether that held. A late append has these outcomes, so its error has no single direction:
      - Round N late and round N+1 on time: both trees hold fix N, so the trees are equal and the pair is not placed.
      - Both late: the delta is fix N+1, which was written for round N+1's own ADDRESS findings, so those findings read as inside. A line fix N wrote reads as outside.
      - Round N on time and round N+1 late: the delta holds both fixes, so round N+1's ADDRESS findings read as inside.
      - In the last two, the `+` ranges number the lines of the tree after fix N+1, not the tree round N+1 cited.
  - **Source checks.** A range-form DEFER or SETTLED source gets a `site_hash` from the working-tree file's lines, and an unterminated last line counts. A file whose physical path lies outside the repository (a symlink out) is rejected for such a source. A control character in any source's path, a tab or newline for one, is rejected.
  - **Row links.** A carry binds the decided text, not its site: the script checks that the carry's range hashes to the decision's `site_hash` and does not compare paths, so a block-length copy of the decided text in another file carries. A `--ref` is checked against the resolved ledger file only. An id that lives in a session-scope file (a detached-HEAD or default-branch session, or another session), in a torn line, or in a swept ledger reads as "not in this branch's ledger".
    - A retry of a `--ref` append whose first attempt landed under schema 8 is a no-op. The **Pass kind** bullet above gives the outcome for an earlier first attempt. `docs/design-decisions/review-ledger-stop-records.md` § "Accepted residuals" records the same outcome across the schema-7 upgrade. A non-carry row naming a retired decision is accepted only when the row that retired it holds the same fields, apart from `id`, `schema_version`, `event_time`, `reviewed_head` and `reviewed_tree`, which is the append's dedup key.
    - Validation runs before the append lock, so two sessions that validate at the same moment can both land.
  - **Render.** `render` builds the PR-body block from the resolved ledger file's live decisions and, unlike `show`, reads no other session's file. Without `--pr-json` it prints the block alone, which `/code-review` writes to `agent-reviews/review-ledger-<suffix>.md` for reviewers to read. Nothing is written when no decision is live.
    - With `--pr-json`, a delimiter counts only as a whole line outside a fenced code block, so a fenced example that quotes the delimiters stays outside-body text.
    - A body whose last code fence never closes passes through unchanged when no decision is live and no block sits above the fence, and a block above the fence is replaced as usual. `render` exits 1 with a message naming the line that opened the fence when it would have to append a block, because a delimiter after the open fence goes unseen and each `render` would append another block.
    - A kept row stays in the table it sat under, with each `<!--` neutralized. That keeps rows from before ids existed and rows of a swept ledger.
    - `--out` also exits 2 on a symlinked `agent-reviews/` directory or target, an existing non-regular file, the `--pr-json` file, a path under the ledger directory, or a target git does not confirm is ignored.
    - A stale `<path>` is deleted after the argument-parse, repo-root and `--out` confinement checks, which exit 2, and before the session-id, ledger-location and render steps.
    - The skill's `gh pr edit <n> --body-file <path>` runs only after `changed:`, so the redaction and escaped-backtick gates read the body.
    - `render` needs jq 1.6 or later, for `--rawfile`.
    - A line inside the delimited block that is not a recognized row shape is dropped on the next render, so a hand-edited block loses it.
    - Each cell turns control, format (bidi, zero-width) and line or paragraph separator characters into spaces, and ordinary non-ASCII text passes through unchanged. The zero-width joiner and non-joiner are format characters too, so a quote holding them publishes with a space where each stood. The step strips Cc, Cf, Zl and Zp only, so variation selectors and blank-rendering letters pass through. A plain cell also doubles each backslash, escapes each `|` as `\|`, and turns `<!--` into `&lt;!--`. The engineer's quote renders as a code span whose fence is one backtick longer than the quote's longest backtick run, padded by one space, with only `|` escaped. A `|` after N backslashes in the quote is written to the PR body with N+1 backslashes and renders with N, because GitHub drops one backslash from each `\|` in a table cell (`test_backslashes_before_a_pipe_display_as_the_quote_despite_one_extra_source_backslash` pins it).
  - **Ledger runbook.**
    - To reopen a decision, log `ADDRESS --ref <id> --relog` with the decision's `--source`, taking the id from the Id column of `review-ledger.sh render` or of the PR block. That retires the decision and every carry of it from the PR block, and a carry cannot be the `--ref` target.
    - A `gh pr edit` denied by the redaction or escaped-backtick gate stops and recovers through a superseding row, as `code-review/parts/LEDGER.md` § "Review-narrative ledger" states.
    - A credential that reached a published PR body is not caught by any gate. The session stops and tells the owner, who rotates the credential and deletes the PR body revision. `ADDRESS --ref` only stops later renders.
    - A kept row in the PR block retires only by editing the PR body by hand. Deleting the ledger file clears no PR-block row.

- **`pr-diff-against-base.sh`** — prints the cumulative PR-vs-base diff (`git diff-tree -r -p -M <merge-base of origin/<base-branch> and HEAD> HEAD`) to stdout. The script header holds the base order and the stops, and `docs/design-decisions/ready-for-review-stacked-pr-base.md` records why. `ready-for-review` step 3 invokes it with `--record --diff-file` for its own cumulative `/code-review` pass and hands the printed `DIFF_FILE:` path onward to that pass and to step 4. Step 4 invokes the script itself only when the run's latest step 3 took the cache-hit branch, where nothing was computed. `/code-review` invokes it with `--staged --diff-file` immediately before spawning the one reviewer that carries no `Bash`. `marker.sh status`'s `cumulative-review` line invokes it indirectly through `_lib_cumulative_diff_hash` (`claude/.claude/hooks/_lib.sh`) to recompute the current diff for comparison. A gate pass makes at most two `gh pr view` calls either way — the `--staged` invocation adds none, since it skips the `gh pr view`/merge-base block and the key read entirely. Bare invocation is read-only; stdout is unchanged by any flag below. An empty cumulative diff prints a `DIFF_EMPTY:` line on stderr and exits 0; the script header gives its exact text.

  - `--record` additionally writes that diff to `<config-dir>/cumulative-review-subject-markers/<repo-hash>.<session-id>` for `marker.sh write cumulative-review` to consume (see `docs/design-decisions.md` §50). It still writes the subject when the diff is empty.
  - `--diff-file` additionally writes the diff to `<config-dir>/cumulative-review-diff-markers/<repo-hash>.<session-id>` and announces the path on stderr as `DIFF_FILE: <path>`, for a reviewer with no `Bash` to `Read` directly. On an empty cumulative diff it still writes the artifact, with `DIFF_FILE:` announced after the `DIFF_EMPTY:` line.
  - `--staged` prints `git diff --cached` instead, skipping the `gh pr view`/merge-base resolution entirely. Three outcomes:
    - staged changes exist: stdout carries the diff, then `--diff-file` above writes its artifact
    - nothing staged: `DIFF_EMPTY: no staged changes` on stderr, exit 0, nothing on stdout, no file written
    - `git diff --cached` itself fails: `pr-diff-against-base.sh: --staged could not compute the staged diff` on stderr, exit 1

    Combined with `--diff-file`, it writes to `<config-dir>/code-review-diff-markers/<repo-hash>.<session-id>` instead of the directory above, so a staged artifact never shares a fixed path with a cumulative one within the same session. Rejected in combination with `--record`, exit 2, before any git call — the `cumulative-review` marker's subject must be the cumulative diff, not a staged one. The diff it computes, `git diff --cached`, is the same invocation `marker.sh`'s `write code-review` arm hashes, so the artifact a reviewer reads is byte-identical to the subject the `code-review` completion marker attests.
  - Both flags' own resolution runs only after the diff has already reached stdout, so a failure recording either artifact is reported on stderr without changing the script's exit code or withholding the diff.
  - A gate run abandoned before step 9 never calls `marker.sh deactivate ready-for-review`, so both artifacts persist until the same session id deactivates again, which may never happen — `clear-stale` cannot reach either directory, nor `--staged`'s `code-review-diff-markers`.
- **`branch-divergence-status.sh`** — prints the current branch's behind-count and `git merge-tree` trial-merge verdict against its base to stdout, led by a `Default branch: <name>` line or, when it measures a stack base or an open PR's other base, a `Base branch: <name>` line. It exits 1 when it cannot measure. The script header lists the base order, the notices and the stops, and `docs/design-decisions/ready-for-review-stacked-pr-base.md` records the stack-base design.

- **`review-pr-acquire.sh`** — `/review-pr` Step 1's single call. Fetches the PR's metadata, `author_association`, whether the account `gh` runs as authored the PR, the reconciled full file and commit lists, the check results, existing review bodies, existing inline review comments, and `baseStack` (see `claude-skills/skills/review-pr/REFERENCES.md` "The stacked-target gate"), and prints them as one JSON document. Exits 0 with the document on stdout, and 2 on every abort its usage text lists, with no partial document written. A `gh` failure in the check-status fetch or the `gh api user` lookup degrades the document instead. A stack with an unreviewed ancestor is never a refusal here. The check-status fetch optionally uses `CI_CHECKS_GH_TOKEN` (see the `ci-watch.sh` entry below). It applies neither `ci-watch.sh`'s direnv resync nor its cross-host mismatch gate: it gates on the PR's `url` instead, and its usage text owns that host rule. The value it reads is the session's ambient, un-resynced one, so it may belong to a different account than the PR's repo.

- **`review-pr-checkout.sh`** — the only code path `/review-pr` Step 2's trusted branch may use to audit and check out a PR. It self-derives the repo identity, trust classification, file list, and `headRefOid` rather than accepting them as arguments, so nothing upstream, including a compromised PR-body read, can hand it a doctored file list. When the PR's base branch is not the base repository's default branch, it also audits every path the head changes from the default branch before creating the worktree. On success it prints the worktree path, the diff file's path, the base commit, and a `BASE_IS_DEFAULT_BRANCH` line when that applies. When the base is not the default branch, it walks the ancestor PRs and exits 4 while one has no submitted review, before any file listing or fetch of the PR's ref. The script's usage text owns the exact stdout lines, the step order, and the exit statuses, including which refusals exit 3 and name `review-pr-diff.sh` as the alternative.

- **`review-pr-diff.sh`** — the no-checkout path `/review-pr` Step 2 routes to once `review-pr-checkout.sh`'s trust block refuses a PR, or for a PR already known to be restricted. It mirrors `review-pr-checkout.sh`'s self-derivation discipline minus everything that only matters once a PR is checked out. Exits 0 and prints the diff file's path, followed by the base commit and a `BASE_IS_DEFAULT_BRANCH` line when they apply. A base commit it cannot fetch degrades the base only: the run still exits 0 and writes `review-pr-diff.sh: BASE_UNAVAILABLE <token>` on stderr. Exits 4 when the base is not the default branch and an ancestor PR has no submitted review, as `review-pr-checkout.sh` does. It exits 2 on every other refusal or failure, including a PR over 300 changed files. The script's usage text owns the exact stdout lines, the step order, the exit statuses, and the `BASE_UNAVAILABLE` tokens.

- **`review-pr-findings-path.sh`** — prints `<config-dir>/.review-pr-active.d/<session_id>.body`, the fixed findings-body path `/review-pr` Step 7's `Write` call declares, so the model gets it from a script rather than transcribing `$CONFIG_DIR`/`$SESSION_ID` by hand. Zero arguments. Exits 2, printing nothing, when this session has no provenance file (Step 1 has not run).

- **`review-pr-reviewer-findings-dir.sh`** — creates `/tmp/review-pr-reviewer-findings-<session_id>` and prints its path, the directory `/review-pr` swaps in for `agent-reviews/` in each reviewer's `findings_path`. The root is a literal `/tmp`, never `$TMPDIR`. The `_lib_review_pr_reviewer_findings_dir` comment in `claude/.claude/hooks/_lib.sh` gives the reason. A re-run prints the same path, and `review-pr-finish.sh` removes the directory. Zero arguments (any argument exits 2). Every other failure exits 1 with nothing on stdout.

- **`review-pr-post.sh`** — the only code path `/review-pr` Step 8 may use to post a `gh pr review`; takes two arguments, the verdict `comment` or `request-changes` (a two-element `case`) and the target `<owner>/<repo>#<N>`, so `--approve` is not a reachable invocation. Exits 0 once the review posted, and 2 on any failed verification or failed post. The script's usage text owns the verification list.

- **`review-pr-finish.sh`** — the single cleanup call `/review-pr` Step 8 runs on every exit path (posted, declined, or aborted). Zero arguments, idempotent, and exits 0 on every runtime path, whether or not anything was in flight. Any argument exits 2 with the usage text. The script's usage text owns the removal sequence.

- **`review-pr-scan-findings-body.sh`** — mechanical secret scan `/review-pr`'s synthesize-and-record step runs over the findings-body file before the deliver step posts it, using `_LIB_CREDENTIAL_VALUE_REGEX` (`claude/.claude/hooks/_lib.sh`). Exits 0 on no hit, 1 on a hit, and 2 on a usage error or a scan that did not complete. `marker.sh`'s `write review-pr` arm calls it before writing the completion marker and refuses the write on a non-zero exit. The script's usage text owns the rest.

- **`review-pr-check-attribution.sh`** — mechanical attribution check `/review-pr`'s synthesize-and-record step runs over the findings-body file and the mode (`checkout`/`diff-only`) before the deliver step posts it. Exits 0 when the attribution prefix, the attribution trailer, balanced `<details>` tags (outside single-backtick code spans), and (in `diff-only` mode) the disclosure line are all present, 1 on any missing piece, and 2 on a usage error, an unreadable file, or a details check that did not complete. `marker.sh`'s `write review-pr` arm calls it before writing the completion marker and refuses the write on a non-zero exit. The script's usage text owns the rest.

- **`review-pr-check-audit-paths.sh`** — mechanical presence check `/review-pr`'s synthesize-and-record step runs over the findings-body file in `diff-only` mode before the deliver step posts it. Reads the audit-matched paths `review-pr-diff.sh` recorded in provenance as one JSON array on stdin. Exits 0 when the body holds every path's inline-code span, 1 on a missing span, and 2 when the check cannot complete. `marker.sh`'s `write review-pr` arm calls it in `diff-only` mode before writing the completion marker and refuses the write on a non-zero exit. The script's usage text owns the rest.

- **`ci-watch.sh`** — launches a background CI-status watch for one PR and reports a single machine-parseable terminal result line. Invoked by `/ready-for-review`'s "CI watch (out-of-band)" step via `Bash` `run_in_background`, once the branch's commits are pushed to the PR. Never run it in the foreground for a real PR — `gh pr checks --watch` blocks until every check reaches a terminal state, which can take hours:

  - Prints `LAUNCH_SHA: <oid>` once at start.
  - Reports exactly one terminal `CI_RESULT` line. The script header lists the tokens and their reasons.
  - Repeats `gh pr checks --watch` for the window the script's `POLL_INTERVAL_SECONDS` and `WATCH_ATTEMPTS` set, while it reports zero checks, so a PR whose checks have not registered yet is not reported as having none immediately. A `none` result after that window means only that this checkout's `HEAD` has no workflow file, not that the PR has no checks.
  - Reads the optional `CI_CHECKS_GH_TOKEN` environment variable and, when set, uses it (as `GH_TOKEN`) for every `gh pr checks` call — unless the cross-host mismatch gate below withholds it first. `review-pr-acquire.sh` also reads it; see its entry above.

  Fine-grained PATs cannot read the Checks API at all — a documented GitHub CLI limitation, not a scoping mistake fixable by granting a permission ([cli/cli#12597](https://github.com/cli/cli/issues/12597)). A `gh` session authenticated with one 403s on every `gh pr checks` call.

  - Most users' `gh` auth doesn't need this: leave it unset unless you hit that 403.
  - If you do, provision a classic PAT — scoped to the narrowest set of repos you actually watch CI on, never the account-wide default.
  - Export it as `CI_CHECKS_GH_TOKEN` from a direnv `.envrc` (or a keychain-backed shell function), not a plaintext shell rc file. A keychain-backed function never resolves via direnv, so the cross-host mismatch gate below withholds it whenever the destination host is a `*.ghe.com` tenant — still fine as guidance, but expect it to go unused there.
  - The script is launched via `Bash` `run_in_background` (`/ready-for-review`'s "CI watch (out-of-band)" step), a non-interactive, tool-spawned shell that never fires direnv's `cd` hook. An ambient `CI_CHECKS_GH_TOKEN` can therefore reflect a different container than the one it's actually running in. Before its first use, the script resolves `CI_CHECKS_GH_TOKEN` via `direnv export bash` for the current directory. That call is `_direnv-lib.sh`'s `direnv_export_bash`, shared with `cleanup-merged-branches.sh`. Resolution happens inside a subshell, so no other var an `.envrc` exports (`GH_TOKEN`, `PATH`, ...) reaches the running script's own environment. direnv's answer wins even when it clears the value, since that value may be a stale token inherited from a different container's interactive session or a different directory's `.envrc`. An ambient value survives when direnv is absent, its resolution fails, or direnv has nothing to say about this directory. It is cleared when direnv's own payload clears it, including when a prior directory's `.envrc` exported it and this directory's `.envrc` does not. This resync covers only `CI_CHECKS_GH_TOKEN`. The primary ambient `GH_TOKEN` is never resynced, even though the same non-interactive-shell staleness rationale applies to it too. It reaches two call sites unresynced:
    - unwrapped, for `gh pr view`
    - as the fallback for every `gh pr checks` call, when `CI_CHECKS_GH_TOKEN` is unset
  - The script only ever reads it, never writes or logs it.

  - `GH_HOST` gets the same non-interactive-shell resync as `CI_CHECKS_GH_TOKEN`, for a different reason.
    - Without it, a GHE host supplied only via `.envrc` (never registered via `gh auth login`) has no `hosts.yml` entry, and every `gh` call fails with "none of the git remotes configured for this repository point to a known GitHub host."
    - It resolves via its own per-directory `direnv export bash` invocation, the same mechanism `CI_CHECKS_GH_TOKEN` uses, before the first `gh` call.
    - Unlike `CI_CHECKS_GH_TOKEN` (passed per-call as `GH_TOKEN`), a non-empty result is exported, because `gh` reads `GH_HOST` straight from the environment.
    - An empty result is left unexported, leaving the script's blanket `unset GH_REPO GH_HOST` standing.
    - `GH_REPO` gets no equivalent resync: no `gh` call in the script passes `--repo`, so `gh` resolves the target repo from whichever `$PWD` git remote matches the resynced `GH_HOST`.
    - `GH_TOKEN` only authenticates against `github.com` and `*.ghe.com` subdomains (`gh help environment`, gh v2.97.0), so resolving `GH_HOST` for a self-hosted GitHub Enterprise Server host doesn't make `CI_CHECKS_GH_TOKEN` usable against it.
    - GHES needs `GH_ENTERPRISE_TOKEN` instead, which `ci-watch.sh` never touches.
    - A directory's `.envrc` that supplies `GH_HOST` for a GHE host should also supply `CI_CHECKS_GH_TOKEN` in that same file, or explicitly leave it unset:
      - The two resolvers still run independently. `ci-watch.sh` withholds `CI_CHECKS_GH_TOKEN` outright (`unset`, not just a warning) when it detects this mismatch: the destination host — `GH_HOST` when set, else a host parsed from this repo's git remote URLs (`candidate_gh_hosts` in `ci-watch.sh`) — is a `*.ghe.com` candidate, but `CI_CHECKS_GH_TOKEN`'s own resolution did not follow via direnv.
      - The gate is scoped to a `*.ghe.com` candidate host — a self-hosted GHE Server host never receives `GH_TOKEN` at all, so there's nothing to withhold there.
      - The comparison is case-insensitive, so a mixed-case candidate host (e.g. `Octocat.GHE.com`) still trips the gate.
      - The rule deliberately doesn't replicate `gh`'s own exact host-resolution preference order: any `*.ghe.com` candidate is enough to withhold, even when `gh` wouldn't actually end up targeting that particular remote. Over-withholding only costs a 403 (with its own dedicated hint, below); under-withholding leaks a credential — so the gate errs toward withholding.
      - `resolve_ci_checks_gh_token` makes two independent `direnv export bash` calls for `CI_CHECKS_GH_TOKEN`, one to decide its resolved value and one to decide whether direnv named it at all. If the first call fails (direnv exits 0 but emits a syntactically invalid export payload, so `eval` aborts partway through) while the second succeeds, `CI_CHECKS_GH_TOKEN_RESOLVED_VIA_DIRENV` latches to 1 even though `CI_CHECKS_GH_TOKEN` itself stayed at its stale ambient value — the gate also treats a failed first call as equivalent to "did not resolve via direnv", so this case still withholds the token rather than fail open. The same ordering also discards a token that resolved correctly when only the second call fails, by design, since the gate treats either probe's failure as equivalent to "did not resolve via direnv".
      - When the gate fires, the subsequent `gh pr checks --json` 403 hint names the withholding explicitly, distinct from the "no usable token found" hint shown when `CI_CHECKS_GH_TOKEN` was never set at all.
      - **Known residual gap, deliberately out of scope for this gate:** withholding `CI_CHECKS_GH_TOKEN` narrows but does not fully close the cross-host exposure. `gh pr view` (called before any Checks-API call) and the unwrapped `gh` fallback inside `gh_with_checks_token` (used when `CI_CHECKS_GH_TOKEN` is unset) both still authenticate with the ambient `GH_TOKEN`. This script never resyncs, withholds, or unsets `GH_TOKEN` for any host. A stale ambient `GH_TOKEN` scoped to a different host can still reach the newly-resolved `*.ghe.com` host through either of those two call sites.
      - **Known residual gap, the reverse direction:** an untracked, ambient, or keychain-provisioned `CI_CHECKS_GH_TOKEN` scoped to a GHE tenant is not withheld when the script's current directory resolves to plain `github.com`. The script cannot determine what host such a token was originally scoped for without making an authenticated call, and that call would itself constitute the exposure the gate exists to prevent.

- **`merge-watch.sh`** — watches one PR and exits when it merges, closes, has review feedback while open, or the watch gives up, and that exit wakes the session. Started via `Bash` `run_in_background` by `/ready-for-review`'s "CI watch (out-of-band)" section, and by the line a handoff's §3 carries while a PR is open. Usage: `merge-watch.sh [--once | --after <YYYY-MM-DDTHH:MM:SSZ>] <pr-url>`. `/post-merge` uses `--once` for a single lookup in any kind of session.

  - Review feedback sends the session to `/respond-pr`. With `--after`, only feedback later than that time ends the watch. A new watch, started without it, wakes once on feedback that is already there.
  - Feedback ends the watch only on a PR opened by the account that `gh` runs as in the session.
  - On such a PR, a comment from any account, other than the session's own marked replies, makes the session answer, and possibly push, under your account and unasked. With auto-merge on, such a push can merge before anyone reads it.
  - Such a comment can steer the session into running commands and into posting what it can read in a public reply. No hook checks who wrote a comment, and nothing limits how many runs comments start.
  - This repository has no guardrails for projects that let any contributor in, and an account that is not a contributor may be able to comment too.
  - The watch can miss a comment posted less than one poll before the merge.
  - It polls every 60 seconds and gives up after 60 polls in a row with a failed lookup. A lookup that keeps failing therefore takes about an hour to be reported.
  - It watches only in a `cli` session (`CLAUDE_CODE_ENTRYPOINT`).
  - It ends with its session. A quit followed by `--resume`, or a crash, leaves no watch that can wake the session ([a resumed session does not restore background tasks](https://code.claude.com/docs/en/sessions#what-a-resumed-session-restores)). Without one, run `/post-merge <pr-url>` after the merge.
  - A handoff does not stop the old session's watch. An old session that is still open also wakes at the merge, and both sessions can answer a comment.
  - A session resumed from a handoff may ask before it posts a reply, because the handoff file tells it to.
  - It takes only a `github.com` PR URL, so a PR on another host gets no watch and no report.
  - The gate's summary says whether the PR is watched. Without that line, do not count on a watch.
  - A wake costs at least one turn that reads the session's whole context again, at the uncached rate if the prompt cache has expired by then ([prompt caching](https://code.claude.com/docs/en/prompt-caching)). A feedback wake can run a whole fix round.
  - No switch turns the watch off. Asking the session to stop the background command ends it for one PR, until the gate runs again for that PR or a handoff that carries it is resumed.

- **`plan-push-preflight.py`** — prints the facts `/plan-it` Step 7's push question needs, plus the exact push and share commands, for one repo-relative plan path. It reads git state locally, sends `gh` requests only to the push URL's host when that is `github.com` or `GH_HOST`, and never pushes. Usage: `plan-push-preflight.py .claude/plans/<name>.md`. The script's module docstring owns the output format, the stop reasons, and the exit status.

- **`plan-shape.py`** — checks a `/plan-it` plan file's heading structure for Step 5. `prepare` appends the four-heading scaffold to a file holding only its title and Context, and writes nothing to any other file. It opens every file for reading and appending, so it needs write access to the plan file. `check` only reads. Both accept only a file directly under a `.claude/plans/` directory. Both also check the plan's `Series:` list, against the format that `plan_series.py` defines. Usage: `plan-shape.py prepare|check <absolute plan path>`. The script's module docstring owns the path, heading-line and fence rules, each condition, the output keys, the reason codes, and the exit status.

- **`plan_series.py`** — reads a plan's `Series:` list and says from GitHub which PR of the series is next. `/post-merge` runs it. It looks the listed branches up in order and stops at the first PR that has not merged. It counts only PRs whose branch belongs to the merged PR's account. Usage: `plan_series.py <pr-url> <plan path>`. The script's module docstring defines the list's format and the states.

- **`pr-create-preflight.py`** — derives `/ready-for-review`'s `<TICKET-ID>` from the current branch, builds the PR title, and checks the PR body file before the PR opens. `ticket` prints the branch's `<TICKET-ID>` for step 1. `create` prints the title for step 8, built from the summary step 8 passes, or from the branch when none is passed, and prefixed with the branch's `<TICKET-ID>` when it has one. Step 8 chains it ahead of the PR-creation command, so a stop ends that call. Usage: `pr-create-preflight.py ticket` or `pr-create-preflight.py create <body path> [<summary>]`. The script's module docstring owns the branch, TICKET-ID, slug, summary, title and sink rules, each condition, the output keys, the reason codes, and the exit status.

- **`ready-for-review-run.py`** — tracks which step one `/ready-for-review` run is on, and refuses a step reported out of order. It advises only: no hook or gate reads its run file. Usage: `ready-for-review-run.py start`, `next` or `report <state> <event>`. The script's module docstring owns the output keys, the reason codes, the exit statuses, the run-file fields and the move back to `verify` on a new commit. `docs/design-decisions/ready-for-review-state-machine.md` records the design.

- **`cleanup-merged-branches.sh`** — discovers local branches that are safe to delete and cleans them up: removes the worktree, force-deletes the local branch, prunes the remote tracking ref, deletes the remote branch if not auto-deleted, and fast-forwards the default branch. Before classifying a branch as merged, `classify_branch()` first checks for an open PR on that head-branch name — if one exists, the branch is never deleted, since a name can be reused (an old PR merged, then a new PR opened on the same head branch) and neither reachability nor a same-named merged PR alone proves the current tip was part of that merge. A branch is deleted once any of three signals confirms it is merged: `gh pr list --head <branch> --state all` returning a merged row whose `headRefOid` matches the branch's current tip (confirmed merged PR for this exact branch name and commit, basis `tip-match`); the branch's tip being a strict ancestor of that merged PR's `headRefOid` (basis `pr-head-ancestor`) — fetched via the PR's own `refs/pull/<n>/head` (one `git fetch` per merged row whose object isn't already local, each capped at 15s) when the object isn't already present, falling back to today's stale-name skip if the fetch or the ancestry test doesn't confirm containment; or `git merge-base --is-ancestor` showing the branch's commits are all already reachable from `origin/<default>` — which also catches a direct merge with no PR at all. A same-named merged PR whose tip doesn't match is skipped rather than deleted (fails closed) and reported with the reason. If the tip is instead a strict descendant of that merge — real commits sitting unmerged on top of it — it draws a Tier B prompt rather than a skip. A `gh` lookup failure is also skipped and reported with the reason. The destructive invocation forces a Claude Code permission prompt via `permissions.ask`; only the single-repo `--dry-run` is auto-approved via `permissions.allow` — `--all-projects` (dry-run or not) always requires confirmation, since even its dry-run preview enumerates every repo under every configured root and prints their paths, branch names, and PR numbers. `--dry-run` doesn't mutate branches or worktrees, but `classify_branch()` runs unconditionally before the dry-run branch, so it still runs `git fetch origin <default> --quiet` per repo, when `origin/HEAD` is unset a local `git remote set-head origin --auto`, and — for any candidate branch needing a `pr-head-ancestor` check — the same per-row `refs/pull/<n>/head` fetches a real run would make. Before removing a worktree, the script skips any that a live process is working inside — it checks process working directories via `/proc` (or `lsof` where there is no `/proc`) — so a session active in a worktree is not deleted out from under it. That check sees a process's cwd only: it does not catch a worktree held open indirectly (e.g. a container bind-mounted in, whose owning session has already exited) or by another user's process, so still prefer to run cleanup when other Claude Code sessions are idle. With the `agent_branch_records` key on, the script checks each worktree again for a live process after each successful archive and before its removal, and skips it when it is in use or cannot be verified idle. `--list-removable` is a mode for scripts that removes nothing, but it still runs the same `git fetch` and `git remote set-head` as `--dry-run` and, unlike `--dry-run`, is not auto-approved. It cannot be combined with `--dry-run`. Stdout is only one tab-separated `<main worktree path> <branch> <worktree path>` line per Tier A worktree the real run would remove, and everything else goes to stderr. Discard the list on a nonzero exit. The script's header comment owns the listing rules, the cases that exit 1, the cases where exit 0 still omits a branch, why a listed worktree can still fail to remove, a lock holder this user cannot signal, and the unsupported newline path. A real run skips a branch checked out in the main worktree whole: it removes neither the worktree nor the local or remote branch. Under `--all-projects` any failing repo makes the overall exit 1, and with `--list-removable` each repo's banner goes to stderr. `--all-projects` sweeps this same cleanup across every git repo found under a set of user-configured root directories, instead of just the current repo — unlike `update-claude-config-plugins.sh`'s `--all-projects`, there's no existing registry of installed entries to filter, so the roots come from a user-populated config file: `~/.claude/cleanup-merged-branches-roots`, one absolute directory path per line, blank lines and `#` comments ignored, and a leading `~`/`~/` expanded to `$HOME`. Repos are discovered under each root with a depth-bounded `find -type d -name .git -prune` (BSD/macOS-compatible), which stops descending the instant it finds a repo root — so it never mistakes a matched repo's own `.claude/worktrees/<branch>/` subdirectory (a linked-worktree `.git` *file*, not a directory) for a second repo. A configured root that isn't a directory is warned to stderr and skipped; two roots that both reach the same repo contribute it only once (deduplicated by resolved absolute path). Every invocation — a plain single-repo run included, not only `--all-projects` — loads that repo's own environment before querying `gh`: when `direnv` is installed, the script evals `direnv export bash` from that repo's directory (the same substitution direnv's own shell hook applies on an interactive `cd`, which a script's own `cd` never triggers), so a sweep queries every repo with that repo's own credentials rather than the invoking shell's, and a single-repo run picks up whatever that repo's own `.envrc` provides even if it differs from the invoking shell's current state; without direnv, every repo is queried with the invoking shell's environment. Skip reasons (`gh` lookup failure, open PR, stale name) are aggregated by identical message text into one line per distinct reason, with a count and the branch names, rather than one line per skipped branch. Under `--all-projects` with direnv present, an unauthenticated invoking-shell `gh` is downgraded to a warning rather than aborting the sweep, since each repo's own `gh auth` state is what actually governs that repo; without direnv, or in single-repo mode, an unauthenticated `gh` still hard-exits 1. With the `agent_branch_records` key on, the real run first copies each worktree's session transcripts and its `agent-reviews/` into the archive and keeps a worktree whose copy fails. It exits 1 when the archive is unavailable or a worktree was kept. `docs/agent-branch-records.md` owns the setup, the output lines and the refusal reasons.

  - Tier A (gh-confirmed, by `tip-match` or `pr-head-ancestor`) deletes without an internal per-branch prompt; `--dry-run`'s preview names which basis qualified each branch. `pr-head-ancestor` covers a tip left behind by extra commits landed on the PR's head branch after the local checkout last fetched it, or by GitHub's "Update branch" button adding a merge from the base branch onto the head branch.
  - Tier B covers two bases: reachability from `origin/<default>` with no merged PR match, and a same-named merged PR whose head is a strict ancestor of the tip (`pr-head-descendant`). Either basis prompts per-branch before deleting: `[y/N]` on a TTY, skipped with a warning when stdin is not a TTY. Neither basis alone proves no active work exists. The `pr-head-descendant` prompt and its `--dry-run` line name the PR, the merge date, and the count of the tip's commits reachable from neither that PR's merged head nor `origin/<default>` — the commits a `y` would discard.
  - Each repo's cleanup runs in its own subshell, so one repo's early exit or unhandled error doesn't end the sweep; a per-repo failure is warned to stderr with a nonzero exit at the end if anything failed.
  - Finding zero repos across every configured root is a no-op (exit 0), not an error.
  - When `git worktree remove` refuses a worktree, the script also prints that worktree's `git --no-optional-locks status --porcelain` output alongside git's own refusal message, so the operator sees what is dirty without a separate manual inspection step.

  ```bash
  cleanup-merged-branches                             # run cleanup
  cleanup-merged-branches --dry-run                   # preview without acting
  cleanup-merged-branches --list-removable            # tab-separated <main worktree path> <branch> <worktree> per Tier A worktree a real run would remove
  cleanup-merged-branches --all-projects --dry-run    # preview across every repo under your configured roots
  cleanup-merged-branches --all-projects              # sweep and clean up merged branches across every configured repo
  ```

- **`cleanup-idle-open-pr-worktrees.sh`** — reclaims disk space from git worktrees for open PRs that are ready for review but not currently being worked on, without touching the branch, the remote, or the PR itself. Uses one bulk `gh pr list --state open --limit 100 --json headRefName,number,isDraft,updatedAt` call per repo, rather than a per-branch query, since an idle-worktree sweep is exactly the case where a repo has many open-PR worktrees at once. Classifies each local branch in order:

  - No open PR: skipped silently (a candidate for `cleanup-merged-branches.sh` instead).
  - Draft PR: always skipped.
  - `updatedAt` newer than `--idle-hours` (default 4): skipped as "still active" — a conservative proxy, since GitHub bumps it on any PR metadata change, not just owner activity.
  - A worktree a live process is working inside: skipped and reported, using the same process-cwd detection `cleanup-merged-branches.sh` uses.
  - No removable local worktree for the branch: skipped silently rather than erroring. The script's header comment lists which worktrees that covers.

  Survivors are removed with `git worktree remove` (no `--force` — a dirty working tree makes git itself refuse the removal), with each removal's success or failure captured individually so one refusal doesn't abort the batch. The branch ref lives in the main repo's `refs/`, not inside the worktree, so removal never risks losing committed-but-unpushed work — the commits stay reachable via the branch ref and the worktree comes back with `git worktree add <path> <branch>`. No interactive prompt (unlike `cleanup-merged-branches.sh`'s Tier B): once a worktree passes every check, there's no comparable judgment call to make, and the cost of a wrong call is a `git worktree add` + reinstall, not lost committed work. The destructive invocation forces a Claude Code permission prompt via `permissions.ask`; only `--dry-run` is auto-approved via `permissions.allow`. `--idle-hours=N` invocations are not pre-authorized either, since this repo's no-globs permissions rule means a non-default threshold prompts for approval on first use. With the `agent_branch_records` key on, each candidate's session transcripts and `agent-reviews/` are copied into the archive first, and a candidate whose copy fails is kept. The script then exits 1. The script checks each candidate for live processes again after each successful archive and before its removal, and skips it when it is in use or cannot be verified idle. The gitignored `agent-reviews/` directory survives a removal only as that snapshot, and a recreated worktree does not get it back. `docs/agent-branch-records.md` owns the setup, the output lines and the refusal reasons.

  ```bash
  cleanup-idle-open-pr-worktrees                    # run cleanup, default 4-hour idle threshold
  cleanup-idle-open-pr-worktrees --dry-run          # preview without acting
  cleanup-idle-open-pr-worktrees --idle-hours=8     # use an 8-hour idle threshold
  ```

- **`setup-branch-records-archive.py`** — sets up the branch-records archive for one account per run, the account `CLAUDE_CONFIG_DIR` names or `~/.claude` when it is unset. `--check` reports whether that account's archive is ready and writes nothing. The real form creates the archive root when none exists and turns the account's `agent_branch_records` key on. `docs/agent-branch-records.md` § "Setup" owns the procedure, including who may run which form. The script's module docstring owns the usage lines, the argument-less default, the output lines, the refusal reasons, and the exit status.

- **`worktree-removal-status.sh`** — read-only report, per linked worktree (the main worktree is excluded), of whether `git worktree remove` (no `--force`) would succeed, and why not when it wouldn't. Never mutates git state: every working-tree check runs `git --no-optional-locks status --porcelain --ignore-submodules=none`, so a concurrent session in the same worktree is never blocked or has its index touched. Per `git worktree remove --help`, a plain `remove` refuses a worktree that is dirty, locked, or has populated submodules (a leftover `modules` directory in its git dir counts too; an uninitialized submodule alone does not) — this script checks all three and reports the exact reason(s) in its `Verdict` line, rather than only dirty/locked. The report can read "Submodules: no / would succeed" for two states git still refuses; the comments on `worktree_is_clean` and `worktree_has_populated_submodules` in `_worktree-lib.sh` describe both. It also checks for a live process cwd'd into the worktree (the same `/proc`/`lsof` detection `cleanup-merged-branches.sh` uses) and folds that into the verdict: a worktree a live process is working inside is reported "do not remove" even when otherwise clean, since `--force` does not itself check for this. A worktree whose directory was deleted out from under git (not via `git worktree remove`) shows up as prunable — its remedy is `git worktree prune`, not `--force`, and is reported as its own distinct verdict. Positional arguments filter the report:

  - No arguments: every linked worktree is reported.
  - An argument matching a worktree by exact branch name or exact path: only matching worktrees are reported.
  - An argument matching neither: a trailing `No worktree found for: <args>` line is produced.

  The worktree the script is invoked from, if it's one of the ones being reported on, is tagged `(current)`. A one-line tally closes the report. No `--porcelain`/JSON output mode and no flag that itself invokes `--force` — this script only ever reports, it never removes anything. Only the bare, no-argument invocation is auto-approved via `permissions.allow`; a filtered invocation prompts, matching `cleanup-idle-open-pr-worktrees --idle-hours=N`'s precedent above.

  ```bash
  worktree-removal-status                                    # report on every linked worktree
  worktree-removal-status feat/my-branch                     # report on the worktree checked out to this branch
  worktree-removal-status ~/repo/.claude/worktrees/my-branch  # report on the worktree at this path
  ```

- **`worktree-ensure.sh`** — finds the worktree for a branch, or creates one under the main checkout from the freshly fetched default-branch tip, and prints the one next step: an `EnterWorktree` call, or `next: none` when the working directory already is that worktree. Called by `branch-management` (§ "Anchor the session in the worktree") and by the worktree gate's main-tree deny message. The script's header owns the checks, the writes, the stdout grammar, the exit codes and the supported layout. The `branch-management` skill owns the agent-facing failure rule. An argument-bearing call prompts under the default permission mode; no wildcard allow rule covers it. Hooks and text-matched permission rules judge only the outer call, so a consumer's own deny rule on `git fetch` or `git worktree add` does not apply inside the script.

  ```bash
  worktree-ensure.sh 'GH-1234/checkout-redesign'   # find or create that branch's worktree
  ```

  A refusal can leave state that only the engineer clears. Each item below says what to check first and which command clears it. `<main-checkout>`, `<branch>`, `<worktree-path>` and `<default-branch>` are placeholders for you to fill in and quote.

  - `branch-without-worktree`: the branch exists and no worktree holds it. First run `git worktree list` for a worktree rebasing or bisecting the branch, and for a create still in flight. Then either attach the branch with `git -C <main-checkout> worktree add <main-checkout>/.claude/worktrees/<branch> <branch>`, which skips the script's path checks, or delete the branch with `git branch -D <branch>`, which discards any commits that exist on no other branch, so first check the branch holds none absent from the remote default branch, for example with `git log origin/<default-branch>..<branch>`. Which one is the engineer's call.
  - `add-unfinished`: a worktree is registered with a lock reason of `initializing`. First confirm no `git worktree add` for that path is still running. Then run `git worktree unlock <worktree-path>`, then `git worktree remove --force <worktree-path>`, which discards the partial checkout. A plain `remove` may refuse after the unlock. The branch remains, so the next run reports `branch-without-worktree`, which the item above covers.
    - When even `remove --force` refuses with `validation failed` because the worktree directory has no `.git` file, which a kill before git wrote it leaves, run `git worktree prune` instead. It removes the record but leaves the empty directory, which `target-not-empty` does not count.
  - `missing` with a locked record whose directory is gone: run `git worktree unlock <worktree-path>`, then `git worktree prune`. The branch remains, so the next run reports `branch-without-worktree`.
  - `path-in-use` for a directory with a `.git` entry that no registered worktree claims: below `.claude/worktrees/`, read what a `.git` file points at, or inspect a `.git` directory, then move the directory aside. No git command clears it. At `.claude` or `.claude/worktrees` itself, the directory is a repository of its own, which the script does not support.
  - `no-origin-head`: the local clone does not record the remote's default branch. Run `git -C <main-checkout> fetch origin`, then `git -C <main-checkout> remote set-head origin -a`, which asks the remote for its default branch and records it as `origin/HEAD`. The `set-head` step fails with `Not a valid ref` until the fetch has brought that branch in.
  - `fetch-failed` with git's `couldn't find remote ref` line above it: `origin/HEAD` still names a default branch the remote has renamed or removed. Clear it with the `fetch` and `remote set-head origin -a` pair from the `no-origin-head` item.
  - `fetch-failed`: if the network and credentials check out, look recursively for `*.lock` under `refs/remotes/origin/` in the git common directory, which `git rev-parse --git-common-dir` prints. If one is there, first confirm no git process is running in that repository, then remove it. A killed fetch may leave such a lock, and it blocks the fetch only once the remote's default branch has advanced.

- **`import-peer-worktrees.sh`** — imports the worktrees of a second clone of this repository (the peer) into the live checkout, so two clones can merge into one. Run it from any tree of the live checkout. For each clean peer worktree whose branch no live worktree holds, it fetches the branch, carries its upstream when that is on `origin`, adds a worktree at `<live>/.claude/worktrees/<branch>`, and copies the worktree's `agent-reviews/`. A branch a live worktree already holds also receives that copy when the live worktree sits at the import path, is not reported as unfinished, and has no entry at `agent-reviews`, a link included. This write never replaces an entry that exists when the run checks for one. It neither carries nor reports local tags or notes, or ignored files other than `agent-reviews/`. The script's own git calls write nothing in the peer, but git may run commands the peer's attributes and config name, so import only from a clone you trust. The script's header says which.

  ```bash
  ~/.claude/scripts/import-peer-worktrees.sh ~/old-clone   # import that clone's worktrees into this checkout
  ```

  It skips and reports:
  - a peer worktree that git marks prunable;
  - a peer worktree with a detached HEAD;
  - a peer worktree whose directory is missing;
  - a peer worktree whose branch has no commit;
  - a peer worktree whose status check cannot run;
  - a peer worktree holding uncommitted changes, untracked files included;
  - a branch name `worktree-ensure.sh` would refuse;
  - a branch name with more than one `/`;
  - a blocked import target;
  - a failed fetch, such as one where the live branch has diverged;
  - a failed upstream write;
  - a failed add.

  The report also names each peer worktree outside the peer. It names an upstream it does not carry to a live branch that has none:
  - one on a remote other than `origin`;
  - for a branch a live worktree already holds, one on `origin` with a merge ref set.

  For each branch a live worktree already holds, it says whether the peer worktree holds uncommitted changes or commits the live branch lacks. It names each peer branch whose tip the live branch of that name does not contain and that holds a commit no remote-tracking ref of the peer contains. It also reports the peer's stash count.

  Only the two origin reads, one of the live checkout and one of the peer, are time-capped. Each is capped at 5 seconds, with 2 more before a kill, and only when `timeout` or `gtimeout` is on `PATH`. A cap kill reads as the refusal for an origin that is unset or does not parse as owner/repo. Every other call is uncapped, so a stalled peer volume hangs the run until it is interrupted.

  A run with no refusal or failure ends with `Import: complete, <n> items`, and exits 0 when `<n>` is 0 and 1 otherwise. Every line before it is an item except these:
  - `stashes 0`;
  - an `imported` line;
  - a `held` line answering `no` twice.

  An `imported` or `held` line is an item anyway when it carries any note other than `; agent-reviews copied`. A refusal, or a failure that ends the run, prints no `Import:` line and exits 1. Bad arguments exit 2.

  A rerun finishes a partial import, such as a branch fetched with no worktree added, apart from these cases:
  - `; live worktree unfinished`: a killed add left the live worktree locked `initializing`. Clear it as the `add-unfinished` item under `worktree-ensure.sh` says, and a rerun then imports the branch again.
  - The copy of `agent-reviews/` is not compared again after a run. Before deleting or moving the peer, run `diff -r <peer worktree>/agent-reviews <live worktree>/agent-reviews` for each `imported` or `held` branch, and carry over by hand anything only the peer holds or holds differently. This catches a review the peer wrote after the import. `Only in <live worktree>` lines are live sessions' own reviews.
  - `; agent-reviews not copied (destination not created)` on an `imported` line: an `agent-reviews` entry was already at the import target, such as one the branch tracks. A rerun's `held` line for that branch carries no `agent-reviews` note, so the `diff -r` check above is what still shows the peer's reviews.
  - A run killed during a fetch or an upstream write can leave `*.lock` files in the live git common directory. A stale `refs/heads/<branch>.lock` or `config.lock` makes each rerun report `fetch failed` or `upstream not written`. Remove the locks as the `fetch-failed` item under `worktree-ensure.sh` says, looking recursively for any `*.lock` under the common directory instead.

  Before the peer is moved, deleted, or has branches deleted or pruned, check the live checkout's `.git/objects/info/alternates`. A clone made with `--shared` or `--reference` names the peer's object store there and borrows objects from it. Run `git repack -a` in the live checkout, which git-clone(1) says breaks a `--shared` clone's dependency on its source. Then remove the peer's line from that file, a step no git man page states (unverified), and run `git fsck --full` to confirm nothing is missing.

- **`claude-auto.sh`** — starts an interactive Claude Code session in auto mode on a model auto mode accepts. Auto mode anchors a session to one concrete model for its whole lifetime, so `opusplan` (a plan-mode/execution pair) is not a valid session model for it — resolving that mismatch, for whoever has `opusplan` set as their own default, is the script's job; a configured `sonnet` is already valid. It takes the same `--model` flag as `claude` and passes a caller-supplied one through untouched rather than injecting a competing second flag; with no flag it uses `ANTHROPIC_MODEL`, and with neither it falls back to `sonnet`, whose alias resolves to a model every provider accepts for auto mode. That final fallback is flat rather than a compatibility check — the script cannot read which model the user's settings resolve to, so it also fires when the configured default was already eligible. Scanning stops at a literal `--`, since everything after it is positional text rather than a flag to defer to. See [`docs/auto-mode.md`](auto-mode.md) for the eligible-model set and the rest of auto mode's setup.

  ```bash
  claude-auto                       # auto mode on Sonnet
  claude-auto --model opus          # auto mode on Opus
  claude-auto "summarize open PRs"  # positional prompt passes through
  ```

- **`claude-enable-tool.sh`** — launches Claude Code with one tool re-enabled for the session, via CLI-scope `--settings`. Takes `artifact` or `workflow` as its first argument and maps it to `{"disableArtifact": false}`/`{"disableWorkflows": false}` respectively; any other token exits non-zero. Refuses to launch (non-zero exit, no `claude` invocation) if a caller-supplied `--settings`/`--settings=*` appears before a literal `--`, since it can't be merged with the script's own JSON automatically. The error message names the merged-by-hand form as the escape hatch. Scanning stops at a literal `--`, since everything after it is positional text rather than a flag to inspect. `claude-workflow` and `claude-artifact` are thin `~/.local/bin` wrappers over this script.

  ```bash
  claude-workflow                       # Workflow enabled, Artifact still off
  claude-artifact "draft an artifact"   # Artifact enabled, prompt passes through
  ```

- **`update-claude-config-plugins.sh`** — updates `@claude-config` plugins. It offers to update each outdated copied install. Plugins that load straight from the marketplace folder need no update. Instead, the script runs `git pull --ff-only` there without prompting, if the checked-out branch tracks the remote's default branch. That pull brings in the whole checkout, hooks and settings included. Copied project- and local-scope installs are limited to the current worktree unless you pass `--all-projects`.

  ```bash
  update-claude-config-plugins                       # interactive update
  update-claude-config-plugins --yes                  # update all outdated plugins without prompting
  update-claude-config-plugins --dry-run              # preview outdated plugins without updating
  update-claude-config-plugins --all-projects --yes   # sweep and update this account's project- and local-scope copies in every repo
  ```

- **`relocate-claude-config.sh`** — the single supported command to relocate this claude-config checkout, or to repair `~/.claude` after it was already moved outside any Claude Code session (an out-of-band `mv`, a Finder drag, a sync-tool restore). Installed as a **real file copy** to `~/.local/bin/relocate-claude-config` by `install.sh` (`install -m 755`, not stow) — unlike every other `~/.local/bin/*` wrapper, its whole purpose is to keep working when the exact symlink chain it repairs has already failed, so it cannot itself be a stow-managed symlink into the checkout it may need to fix. Does not source `_lib.sh` or otherwise depend on `~/.claude/` being intact, for the same reason. Both modes also re-link `claude-skills`, re-point links in each config dir listed in `~/.claude/transcript-config-dirs`, and run `git worktree repair` for the checkout's linked worktrees. Either mode exits 3 when any of them fails after the checkout moved, or after `--repair` linked `claude`. The primary form refuses to run while a `claude` process of yours is running. Each run appends a record to `~/.claude-config-relocate.log`, described in `docs/repo-relocation.md` § "Run log". See [`docs/repo-relocation.md`](repo-relocation.md) for the full walkthrough, including the destination-validation security model and the optional `chflags uchg` hardening note.

  ```bash
  relocate-claude-config <new-path>              # repo hasn't moved yet: unstow, mv, re-stow
  relocate-claude-config --repair <new-path>      # repo already moved outside a Claude Code session
  relocate-claude-config --allow-outside-home <new-path>   # permit a destination outside $HOME
  ```

- **`render-settings.sh`** — generates `<config-dir>/settings.json` (`$CLAUDE_CONFIG_DIR`, else `~/.claude`) from the tracked `settings.base.json`, an optional untracked `settings.overlay.json`, and the prior `settings.json`. [`docs/auto-mode.md`](auto-mode.md#what-to-put-in-settingsoverlayjson) states the contract: which keys base owns, which the overlay owns, what carries forward, what the stderr disclosure names, and what the render refuses.

  - The render first writes `settings.overlay.json` from the prior `settings.json` when all of these hold: `settings.base.json` registers `render-settings-at-session-start.sh`, the prior file is one JSON object that does not register it, and nothing is at `settings.overlay.json`, not even a dangling link. It copies only values the overlay accepts, and one stderr line names the copied keys, never a value. A copy that cannot be written stops the render before it replaces `settings.json`.
  - A prior `settings.json` the render cannot read as one JSON object counts as no prior state and gets a stderr warning. A dangling symlink gets a stderr warning, and a missing file gets none. [`docs/auto-mode.md`](auto-mode.md#what-to-put-in-settingsoverlayjson) lists the individual cases.
  - The file's mode depends on render history. An unchanged render leaves the existing mode alone. A changed render writes the mode-600 file `mktemp` creates.
  - A refusal or failure before the write leaves the previous `settings.json` in place, so an overlay defect holds back base changes until it is fixed.
  - A base that sets an overlay-owned key the overlay does not override is also refused, so it holds back base changes the same way. [`docs/auto-mode.md`](auto-mode.md#what-to-put-in-settingsoverlayjson) lists the overlay-owned keys.
  - `install.sh` renders `~/.claude` only. A new shell or a session start renders only the profile it resolves; the `ensure-settings-render.sh` entry below states which.
  - A profile's `settings.base.json` comes from whatever stows claude-config into it, an out-of-repo mechanism that consumes `stow-packages.sh`'s rows. `install.sh` stows only into `$HOME`.
  - Whatever stows claude-config into another profile should run the command below for it after each stow, and after each pull that changes `settings.base.json`. When nothing does, run it by hand at those times.
  - A profile with no `settings.base.json` makes the command exit with a "settings.base.json not found" message that points at the stow.
  - Whatever stows claude-config into a profile must not register or launch it until a render of it exits 0, because `register-marketplace.sh` exits 0 on a missing `settings.json` (see its entry below).

  ```bash
  CLAUDE_CONFIG_DIR=<absolute dir> ~/.claude/scripts/render-settings.sh   # render a non-default profile
  ```

  A profile whose `settings.json` is a dangling symlink at its first render loses every key base does not ship, and the render prints one stderr warning. Re-enable that profile's plugins and set its other lost keys again. Render a profile before registering it, because `register-marketplace.sh` does nothing until the profile has a `settings.json`.

  A profile whose `settings.json` lacks base's `permissions.deny` and `hooks` runs without them; [`docs/security-hardening.md`](security-hardening.md#limitations)'s Limitations section states the requirement on whatever stows a profile.

- **`ensure-settings-render.sh`** — runs `render-settings.sh` for two callers: every new bash or zsh shell that reads `~/.bashrc` or `~/.zshrc`, and the `render-settings-at-session-start.sh` hook at each session start or resume. The shell caller repairs a missing, dangling, or corrupted `settings.json` without a Claude Code session. The hook is registered in the rendered `settings.json`, so it reaches only a profile that has rendered once, and it shows what the script prints on stderr as a system message. A `settings.base.json` change therefore reaches `settings.json` at the next such session start or shell, or the next `./install.sh` or `render-settings.sh` run, not on `git pull`. A change that a session start renders may first apply in the session after that one. The Cursor adapter does not run this session-start render, so under Cursor a `settings.base.json` change reaches `settings.json` at the next new shell or `./install.sh`. A profile that has not rendered yet never renders on its own in these cases, and a case not listed, such as zsh with `ZDOTDIR` set (which reads `$ZDOTDIR/.zshrc`, not `~/.zshrc`) or an IDE or desktop launch, may not render it either:

  - fish, which `install.sh` does not wire.
  - An rc file that is a symlink with no already-sourced `.local` companion, where `install.sh` warns instead of writing the block.
  - A bash login shell whose profile does not source `~/.bashrc`.
  - A non-interactive launch that reads no rc file (cron, a launchd or systemd unit, or a headless `claude -p` under one).
  - A shell installed after `install.sh` ran, since `install.sh` writes no block for a shell that is absent.
  - A profile selected after the rc file ran, by direnv or a `CLAUDE_CONFIG_DIR=<dir> claude` prefix.

  In those cases run `~/.claude/scripts/render-settings.sh` by hand, prefixed with `CLAUDE_CONFIG_DIR=<dir>` for a non-default profile. When it changes `settings.json` it prints a line naming any key it carried forward, dropped, or applied from the overlay.

  - `install.sh` wires the block with the same rc-file handling as the `~/.local/bin` PATH export.
  - The rc block carries no interactivity guard of its own. A non-interactive bash runs it when the user's `~/.bashrc` lacks an early return for non-interactive shells:
    - `ssh host cmd`, for a bash built to source `~/.bashrc` under sshd, as Ubuntu's is. This is unverified for Homebrew or source builds.
    - A `BASH_ENV` pointing at the rc file.
    - A `bash -lc` whose profile sources `~/.bashrc`.
  - These shells skip the block:
    - A bash whose distro skeleton `~/.bashrc` returns early for non-interactive shells (Debian's does).
    - A non-interactive zsh, which reads no `~/.zshrc`.
  - Each non-interactive run costs one render pass and can print a failed-render hint on stderr. The render's own stderr, its warnings included, passes through unredirected.
  - The block exports `CLAUDE_ENSURE_SETTINGS_RENDER_ACTIVE` to the script only, and skips itself when that variable is already set to a non-empty value. The script is itself a bash that sources `BASH_ENV` before its body, so a `BASH_ENV` naming an rc file that carries the block runs the script once instead of re-entering without bound.
  - The block ends with status 0 whether the script is present, absent, or failing, so sourcing the rc file never fails the caller.
  - The script renders only the profile its caller's environment resolves, `$CLAUDE_CONFIG_DIR` else `~/.claude`. It renders `~/.claude` without checking for a `settings.base.json`. It renders any other profile only when that profile holds one, and stays silent otherwise.
  - A failed render prints a hint on stderr that names the profile directory and the command that re-renders it, and says an existing `settings.json` keeps its previous deny rules and hooks, or that no deny rules or hooks are active when `settings.json` is missing or dangling.
  - A render killed by its cap says so instead of pointing at an error, since it printed none.
  - With neither `timeout` nor `gtimeout` on PATH the render runs uncapped and prints no note.

- **`register-marketplace.sh`** — registers the `claude-config` marketplace and installs the user-scope plugins declared in `enabledPlugins`, for one Claude Code config profile at a time. Resolves `<config-dir>/settings.json` through `_lib_config_dir()` in `claude/.claude/hooks/_lib.sh`, the same helper `marker.sh` uses — `CLAUDE_CONFIG_DIR` replaces the whole `~/.claude` directory, not just `$HOME` — exiting 0 with an explanatory message if that profile has no `settings.json` yet, rather than erroring. A **relative** `CLAUDE_CONFIG_DIR` is refused (non-zero exit) — unlike the `claude` CLI, which accepts one — because it resolves against the invocation cwd, so a caller needing a cwd-relative profile path must expand it to absolute before invoking. An unset-or-empty `$HOME` with no `CLAUDE_CONFIG_DIR` override is refused the same way, by its own message. Refuses to proceed if its resolved checkout root has no `.claude-plugin/marketplace.json`, rather than registering the wrong directory. `install.sh` calls this script once, unparameterized, so it registers the profile an inherited `CLAUDE_CONFIG_DIR` names, else `~/.claude`; a machine running multiple Claude Code config profiles can invoke it again per profile via `CLAUDE_CONFIG_DIR`. Each of its three registration steps (self-registration, `extraKnownMarketplaces`, `enabledPlugins` install) is independently idempotent, but the whole invocation aborts on the first failing step — `set -euo pipefail` (stricter than `install.sh`'s plain `set -e`: a `claude ... | jq ...` pipeline stage failing now aborts immediately too, not just the pipeline's last stage) — a caller retrying a failed profile from the top is safe, not merely convenient.

  ```bash
  register-marketplace                                        # register the profile an inherited CLAUDE_CONFIG_DIR names, else ~/.claude
  CLAUDE_CONFIG_DIR=~/.claude-work register-marketplace        # register for a different profile
  ```

- **`reconcile-project-plugins.sh`** — installs a repo's still-missing `enabledPlugins` into the per-account plugin registry, so a repo whose settings enable a plugin doesn't wait on the CLI's own slow background reconciliation for the first session to see its skills. A hook is the only intended caller. It passes the repo root as `$1`, because a detached child inherits the launcher's cwd, not the session's `.cwd`. The script re-derives the missing ids through `_lib_missing_plugin_ids_for_content` (`claude/.claude/hooks/_lib.sh`) from the repo's `.claude/settings.json`, read once, and from the registry, instead of trusting an id list over argv. Ids that the repo's `.claude/settings.local.json` sets to exactly `false` are dropped. The local opt-out is read once per run, so a `false` added mid-run does not stop installs already in flight. An unreadable or wrong-shaped local file, including a symlink, suppresses installs for that repo. Ids dropped by a local `false` are not written to the audit log.
  - **Local filters first.** Each id is re-validated against the `<name>@<marketplace>` shape `_lib_validate_plugin_id` enforces, which rejects the reserved `npm` pseudo-marketplace. It is then checked against a credential-bearing denylist and against the failure stamp. One `claude plugin marketplace list --json` call follows only when at least one id survives.
  - **Per surviving id.** The marketplace must be registered on the account with a `github`, `directory`, or `git` source type. A `url` source, an unrecognized value, and a missing field all fail closed. The repo's `.claude/settings.local.json` must be git-ignored and untracked. `check-ignore` alone already refuses a tracked path, and `ls-files` runs first only to log the specific `m6_already_tracked` decision.
  - **The install.** It runs `claude plugin install -s local -- <id>` from the repo root, because the command has no cwd-override flag. It never uses `-s project`, `-y`, `--yes`, or `--accept-command`. Its stdin is `/dev/null`. Both `claude` calls, the marketplace listing and the install, run under the umask the reconciler was launched with.
  - **Caps.** Every `claude` call is capped at 30 s, a repo-precedent figure and not a measured install time, so a slow cold install can hit it on every session. The 600 s ceiling is measured from a start-time marker file and checked only before each id. Reaching that ceiling logs one `wall_clock_ceiling_reached` line and ends the run.
  - **Lock.** One lock per config dir serializes concurrent runs against the account. It is an exclusive, non-blocking `flock` on `<config-dir>/plugin-bootstrap/reconciler.lock`, and the kernel releases it however the process ends, so no stale lock needs clearing. On a network home directory, whether runs on different hosts exclude each other depends on the network filesystem. The lock needs `python3` on `PATH`. A `claude` call still in flight when the reconciler is killed keeps the lock until that call ends, which takes about 32 s at most (the 30 s cap plus the 2 s kill grace). A run that finds the lock held logs `lock_held` and skips. A run that cannot attempt the lock, because `python3` is missing or fails or the lock file cannot be opened, logs `lock_unavailable` and skips. The comments above `_reconciler_acquire_lock` in `reconcile-project-plugins.sh` explain how the lock is taken and held.
  - **Audit log and files.** Every decision is appended to the JSON-lines log at `<config-dir>/plugin-bootstrap/audit.log`. `docs/hooks.md` § Utility hooks lists each decision with its cause and remedy, and its Failure stamp bullet covers failed installs.
  - **Preflight.** The script exits 0 when `claude`, both `timeout` and `gtimeout`, or `sha256sum` are missing from `PATH`, since the caps and the stamp keys depend on them. It writes one `preflight_failed` audit line first when the bootstrap directory is writable.

- **`stow-packages.sh`** — prints this repo's stow packages, one tab-separated row per package: `<repo-relative package directory>` then `<stow target, relative to $HOME>`. Self-locates its repo root the same way `register-marketplace.sh` does (`readlink -f` on `$0` plus three `dirname`/`cd` levels). Refuses (non-zero exit, stderr message) if a listed package directory is absent under that resolved root, rather than printing a row for a package that doesn't exist. `install.sh` iterates its output rather than hardcoding the package list, attaching its `--ignore` args only to the row named `claude`. `relocate-claude-config.sh` keeps a copy of the rows other than `claude`, which a test keeps equal to this list. A consumer installing this repo's content into a non-`$HOME` config directory reads these rows to discover a newly-added package instead of hardcoding the list. A tool that stows the `claude` package into another profile must ignore `settings.json`, which is a tracked file in the package, not a render's output. It must also render the profile before its first launch, as the `render-settings.sh` entry above states.

  ```bash
  ~/.claude/scripts/stow-packages.sh
  ```

- **`ensure-account-dir.sh`** — creates the active account's `handoffs/` or `briefs/` directory, taking exactly one argument (`handoffs` or `briefs`; anything else, including empty, exits non-zero). Resolves the config dir via `_lib_config_dir()` (same helper `register-marketplace.sh` uses) and `mkdir -p`'s the resolved, hardcoded target — never interpolates the argument into a path, so a traversal-shaped or unrecognized argument is rejected outright rather than building an arbitrary path. Exits non-zero, creating nothing, on a resolution failure (unset `$HOME` with no `CLAUDE_CONFIG_DIR` override, or a relative `CLAUDE_CONFIG_DIR`) — unlike `handoff-record-conversion.sh`'s best-effort telemetry, this script's caller is about to write into the directory, so a silent no-op on failure would leave the write with nowhere to land. Called by `/handoff` and `/brief` before each writes its continuity file.

  ```bash
  ~/.claude/scripts/ensure-account-dir.sh handoffs
  ~/.claude/scripts/ensure-account-dir.sh briefs
  ```

- **`config-set.sh`** — writes one `claude-config.toml` key (`config-set.sh <key> <value>`, value passed bare) and reads it back; `config-get.sh` is its read counterpart. The four `permissions.ask` entries in `claude/.claude/settings.base.json` name the permissive command for each enforcement-critical key. See `docs/config-file.md` § "Writing a value".

  ```bash
  ~/.claude/scripts/config-set.sh commit_stall_block false
  ```

- **`resume-context.sh`** — resumes a `/handoff` or `/brief` continuity file: moves it from `<config-dir>/handoffs/` or `<config-dir>/briefs/` to a fresh `mktemp`-created path under `${RESUME_CONTEXT_TMPDIR:-${TMPDIR:-/tmp}}` (the source is narrowed to `600` before the move and re-asserted via an explicit `chmod` after it — a same-filesystem `mv` inherits the source file's permissions via `rename(2)`, not `mktemp`'s own mode, so these `chmod`s are what actually enforce owner-only, with no window in which another uid could open the destination), then launches a new interactive `claude` session with the moved file loaded via `--append-system-prompt-file`. Refuses to move a symlink source, since `chmod`'s default dereferencing would otherwise narrow permissions on whatever file the symlink points to. `--cwd <dir>` launches the new session with `<dir>` as its working directory instead of inheriting the invoking shell's — the writing skill embeds the target directory in the command itself rather than relying on the invoker running a separate `cd` first, so `set-session-title-from-branch.sh` (see [`docs/hooks.md`](hooks.md)) sees the right branch regardless of where `resume-context` is actually run from. `--model <value>` forwards to the launcher as `--model <value>`, so a resume can pick the new session's model the same way `claude --model <value>` would. No validation happens on this script's side. `claude` owns model alias resolution, so a bad value fails after the move, not before it. Composing `--model` with the `RESUME_CONTEXT_LAUNCHER=claude-auto` seam below does not duplicate the flag: that wrapper drops its own default model when it detects a caller-supplied `--model` in argv. `--consume-only` performs the move only, without launching anything — used by `consume-durable-continuity-file-on-read.sh` (see [`docs/hooks.md`](hooks.md)) to consume a continuity file read directly in the same session (e.g. after `/clear`), and by `resume-context-same-session.sh` below, without going through this script's launch path; not valid together with `--cwd` or `--model`, since that mode never launches a session. Every successful move also appends a `<timestamp, destination, source>` row to a per-uid index (`find-consumed-continuity-file.sh` below), best-effort and guarded the same way `track-permission-prompts.sh`'s log append is (`umask 077` plus idempotent `chmod 600`). The index's own parent directory gets one addition: it's created at `mkdir`-atomic `0700` and refused if it turns out to be a symlink or not owned by `$EUID`, since its path is predictable (unlike every `mktemp` destination) and `/tmp` itself is world-writable. Rows land in one file per UTC day (`consumed.<YYYY-MM-DD>.tsv`). After every append, whole day-files older than 30 days are swept by mtime, the same retention idiom this repo's other self-managed state directories use. Splitting by day is what makes that sweep a whole-file delete instead of a rewrite of a file a concurrent writer might still be appending to. Three env-var seams exist: `RESUME_CONTEXT_LAUNCHER` (command to exec instead of `claude`) is used by tests to avoid the real `claude` binary, and doubles as a production seam for fronting `claude` with a wrapper — e.g. `RESUME_CONTEXT_LAUNCHER=claude-auto` resumes in auto mode; `RESUME_CONTEXT_TMPDIR` (temp-dir root override) is tests-only, never touching the real shared `/tmp` otherwise; `RESUME_CONTEXT_EXACT_SOURCE` (when non-empty, skips the legacy-location fallback so the file moved is exactly the path given) is set only by `resume-context-same-session.sh`. No kill-switch of its own — the kill-switch lives in the consuming hook, since this script only ever runs when explicitly invoked.

  ```bash
  resume-context --cwd <worktree-path> <config-dir>/handoffs/<slug>-handoff.md  # from a linked worktree
  resume-context <config-dir>/handoffs/<slug>-handoff.md   # move + launch (main checkout)
  resume-context --model opus <config-dir>/handoffs/<slug>-handoff.md  # move + launch on a chosen model
  resume-context --consume-only <path>                  # move only, no launch
  ```

- **`resume-context-same-session.sh`** — backs the `/resume-context` skill (see [`docs/skills.md`](skills.md) for when the slash and shell resume paths each apply): loads a pending `/handoff` or `/brief` file into the current session when the file's own text names this session's worktree, instead of launching a new process. Takes at most one argument: a slug, a file name, or an absolute path. An argument matches a pending file only by exact equality with its full path, its file name, or, when it ends in neither `-handoff.md` nor `-task.md`, `<arg>-handoff.md` or `<arg>-task.md`; the script never builds a path from the argument or treats it as a pattern. The script strips leading and trailing ASCII whitespace from a sole argument, and runs one left empty as no argument, the form a bare `/resume-context` passes. An argument that starts with `-` (including `--cwd`) or has a character outside `[A-Za-z0-9._/@+-]`, such as a space inside a name, is refused.

  The skill runs it as a Claude Code `!` injected command, with the engineer's typed text substituted between single quotes before the shell parses it. That text is the engineer's own input, which no repo layer checks before substitution. On the routes the override residual below lists, the model's text takes its place. A `'` in the substituted text ends the quoting. A typed apostrophe is therefore outside the accepted forms: `/resume-context don't` reaches the shell as `'don't'`, and the quoting breaks before the script starts. What the engineer sees then was not observed on Claude Code 2.1.345.

  The pending set is the regular, non-symlink files matching `<config-dir>/handoffs/*-handoff.md` and `<config-dir>/briefs/*-task.md`. The script's flat directory enumeration skips leading-dot names and nested paths, which the hooks' `case` patterns do match, so the script answers `not-pending` for them. The enumeration is `_lib_collect_pending_continuity_files` in `_resume-continuity-lib.sh`, and `announce-resume-command.sh` consults it through `_lib_is_pending_continuity_file`. The script's argument gate refuses a leading-dash file name, which the hooks' `case` patterns also match, with `STOP_REASON: argument-not-allowed`. A name with a character outside the allowlist is dropped and counted in one `SKIPPED_UNPRINTABLE: <n>` line. That line prints beside `nothing-pending` or with the no-argument candidate list, which an argument that matches no pending file also prints.

  Stdout is the token contract, one `<KEY>: <value>` per line. The script's header comment states each key and the exit rule. The `STOP_REASON:` codes are `config-dir-unresolved`, `config-dir-unprintable`, `argument-not-allowed`, `nothing-pending`, `not-pending`, `tmpdir-unprintable`, `consume-failed` and `consumed-elsewhere-or-partial`.

  When Claude Code aborts or times out the injected run:
  - A non-zero exit, which happens only before a verdict prints, makes Claude Code abort the skill. Its abort message carried the script's stdout and stderr, and the model did not run (observed headless on Claude Code 2.1.345).
  - A typed `'` is another possible trigger, because the shell cannot parse the injected command.
  - A run that outlasted Claude Code's wall-clock cap, under 150 seconds, was moved to the background and ran to completion. The model then ran with a timeout notice in place of the output (observed headless on Claude Code 2.1.345). So a slow run can still move the file after Claude Code dropped its output.

  Cancelling the injected run, its `PATH`, and what a terminal session shows for an abort or a timeout were not observed.

  The recovery:
  - While the file is still pending, the shell `resume-context` with the file's full path, adding `--cwd <that worktree>` when the file's resume command names a worktree.
  - Once a killed or timed-out run moved the file, `find-consumed-continuity-file.sh` looks it up.
  - The shell `resume-context` shares `_lib.sh`, `_resume-continuity-lib.sh` and the bash-version floor with this script, so after a pre-verdict failure from any of those, the fix is the install or the `PATH`, not the shell route.

  The session target comes from `_lib_linked_worktree_root` on the directory the injected command runs in. After `EnterWorktree`, that directory was the entered worktree, before and after a `/clear` (observed on Claude Code 2.1.345). The target takes one of three states:
  - `linked`: a linked worktree, printed as its symlink-resolved root.
  - `not-linked`: a main checkout or a directory outside any repository, printed as `none`.
  - `unknown`: git could not say, or the root has a character outside the allowlist, printed as `unknown`.

  The file target is the `--cwd` of the file's own `resume-context` commands (`_lib_continuity_file_resume_cwd`), and it has three values. The header of that function in `claude/.claude/hooks/_resume-continuity-lib.sh` defines an own command and the cases behind each value.
  - `none` means the file holds no `--cwd` text.
  - A path means every own command that carries a `--cwd` names that one absolute path, which the script symlink-resolves.
  - `unknown` means the script could not resolve one directory from the file.

  A file-sourced `--cwd` may name any directory made of allowlisted bytes, and the command printed on the `SHELL_COMMAND:` and `CANDIDATE:` lines carries it without this script having checked the directory.

  The script parses each pending file at most once per run. With no argument, or with an argument that matches no pending file, a linked session parses every pending file, because the target decides selection and order. Nothing sweeps pending files, so that cost grows with the pending count. A `not-linked` or `unknown` session parses only the at most 5 files it lists.

  `_lib_resume_context_verdict` decides `load` or `shell` by session state:
  - A `linked` session loads only a file whose target equals its root.
  - A `not-linked` session loads only a file with target `none`.
  - An `unknown` session never loads.

  A file whose target is `unknown` gets `SHELL_COMMAND` (without `--cwd`) in every session state, and `FILE_TARGET: unknown`. A main-checkout file whose command carries `--cwd <main root>` therefore gets `SHELL_COMMAND`.

  `not-linked` is reported when `git rev-parse --git-dir` exits 128, which is also git's status for a dubious-ownership refusal, a working directory that no longer exists, and a linked worktree whose gitdir entry was pruned. Such a session loads a file whose target is `none`. That residual is accepted.

  With no argument, the script loads a pending file only when exactly one pending file targets this worktree and is under 7 days old. Stale matches do not count toward "exactly one". Otherwise it lists up to 5 candidates, target matches first and each group newest first.

  Age buckets are `<1d`, `1-7d` and `>7d`. They are computed with `find -mtime -1` and `-mtime -7` on the pending path, so a failing `find` reads as not fresh and `>7d`.

  An explicit argument loads a file of any age. When at least one listable file is pending, an argument that matches none of them prints `STOP_REASON: not-pending`, then the candidate list a no-argument run prints. It loads none of the listed files, a unique fresh match included. When no listable file is pending, any accepted argument stops with `nothing-pending` before matching. A slug shared by a handoff and a brief lists both and moves neither.

  The load path requires the temp-dir root to be an absolute path that passes the allowlist, then runs `resume-context.sh --consume-only <file>`. It sets `RESUME_CONTEXT_EXACT_SOURCE` so the consumer skips its legacy-location fallback and moves exactly the enumerated path. It accepts the result only when the exit status is 0 and stdout is one line naming a regular, non-symlink file directly under the temp-dir root, owned by the caller with mode 0600. Any other result is a failure: the file still being pending reads `consume-failed`, and the file being gone reads `consumed-elsewhere-or-partial`. It never loads another candidate after a failure. The consume runs whether or not the `consume_durable_continuity` kill switch is set, as the shell `resume-context` does. A direct `Read` of a pending path stays covered by `consume-durable-continuity-file-on-read.sh`.

  Accepted residual: with no argument, one fresh file whose own text names this worktree loads without a further choice. That text is model-written and unauthenticated, so a file planted in the shared directory can be selected this way, and the loaded file's instructions then govern the session that ran the skill. Any writer running as the same uid can plant such a file, including a content-steered session. An explicit argument avoids it. The announce hook gives the no-argument form when all of these hold, so that route's default command carries this residual:
  - The session is in a linked worktree.
  - The session writes a handoff that targets the session's own worktree.
  - The handoff has a name the hook accepts for the slash form.
  - The hook expects `/clear` to keep the session in that worktree.

  The skill's comparison of `SESSION_TARGET:` with the anchored worktree is prose, because the script has no mechanical source for the anchor. The announce hook's binding reader needs a hook payload's `transcript_path`, which the script does not receive, so the script cannot apply the hook's post-`/clear` check. On a temp root (`RESUME_CONTEXT_TMPDIR` or `TMPDIR`) that another uid can write without the sticky bit, that uid can swap the moved file before the model's `Read`, as for the shell `resume-context` and the Read hook. The default `/tmp` is 1777.

  Accepted residual: with no argument, when the injected command runs in another linked worktree, the script selects that worktree's single fresh match. The script consumes it before the skill compares `SESSION_TARGET:` with the anchored worktree, so that comparison stops only the `Read`. The consumed copy stays recoverable while its index row and file both remain. An argument naming a file whose target is not the worktree the injected command runs in, such as the anchored worktree's own handoff, gets `SHELL_COMMAND:` instead and moves nothing.

  Residual: the model can still run the script itself through Bash. The skill tells it not to. No hook blocks it. The skill's `allowed-tools` grants `Bash(~/.claude/scripts/resume-context-same-session.sh *)` for its injected command. In the `default` mode, such a run in the turn that loaded the skill got no permission prompt, and one in the next message did (observed on Claude Code 2.1.345). When the skill loads a file, that turn covers everything the model does from the loaded file before the engineer's next message. In that mode the grant approved a plain call of the script and rejected, without running them, calls with an environment-variable prefix such as `FOO=1` or `BASH_ENV=`, with a `$(…)` substitution, or with a second command after `;` (observed headless on Claude Code 2.1.345). No other shape was checked, including output redirection, a backtick substitution, a `$VAR` expansion, a newline, `&`, `&&` or `||`, a pipe, and a process substitution. Treat an unchecked shape as approved by the grant until a probe shows otherwise. In auto mode the classifier, not the grant, decides: it accepted a plain call in the loading turn, and whether it accepts one without the grant was not checked. A run with a listed name consumes that file.

  Residual: the candidate list, after a failed lookup as with no argument, draws on every pending file in the config dir, so it can show other worktrees' and other projects' file names and `--cwd` paths. Those names and paths are text the files' writers chose, and they reach the model's context.

  Residual: no repo Bash gate is expected to see the injected run. A `PreToolUse` hook declared in a skill's frontmatter logged the model's Bash call and no line for the injected command (observed on Claude Code 2.1.345), and Claude Code's skills page says `PreToolUse` hooks do not fire for injected commands. Claude Code's `PreSkillShellCommand` hook event runs before an injected command and can block it, and this repo registers none. The `PostToolUse` redaction hook is not known to see the injected command's output, and whether the transcript records the run as a tool call was not checked. A file the run moves gets a best-effort row in the per-uid consumed index that `find-consumed-continuity-file.sh` reads, as a shell `resume-context` move does. The run's output reaches the model as skill text, and the names and paths it prints pass the allowlist. See Claude Code's [skills](https://code.claude.com/docs/en/skills.md) and [hooks](https://code.claude.com/docs/en/hooks.md) pages.

  Residual: `skillOverrides: user-invocable-only` and the skill's `disable-model-invocation: true` keep the model from causing a run of the skill, bare or with an argument of its own. A route on the list below can also run the bare form, which can consume a worktree's single fresh pending file with no typed command. On Claude Code 2.1.345 the model's Skill tool, a scheduled prompt naming a skill the override hid and a subagent preloading that skill did not run it. A repository's own `skillOverrides` `on` re-exposed a skill hidden by the override alone to the Skill tool, and the flag still refused that call. The known cases where the model may still invoke it:
  - a repository's own settings that set `resume-context` to `name-only`, which was not checked with the flag;
  - a repository's own settings that set `resume-context` to `on` with any route other than the Skill tool, such as a scheduled prompt or a subagent preload, none of which was checked with the flag;
  - a session started before the `git pull` that brought the override, until it restarts;
  - Claude Code below v2.1.129, which ignores the override;
  - other clients, such as the Cursor adapter.

  Outside Claude Code the slash route may load nothing, because the skill's only call to the script is Claude Code's `!` injection, and the shell command in the skill's step 5 is the route there. This was not observed on the Cursor adapter.

  One env-var seam exists beyond those `resume-context.sh` honors: `RESUME_CONTEXT_CONSUMER` (command to run instead of the sibling `resume-context.sh`), tests-only, mirroring `RESUME_CONTEXT_LAUNCHER`. The `RESUME_CONTEXT_EXACT_SOURCE` seam this script sets is described under `resume-context.sh` above.

  ```bash
  ~/.claude/scripts/resume-context-same-session.sh              # unique fresh match for this worktree, else candidates
  ~/.claude/scripts/resume-context-same-session.sh <slug>       # by slug, file name, or absolute path
  ```

- **`find-consumed-continuity-file.sh`** — resolves a consumed `/handoff` or `/brief` continuity file's `/tmp` destination for a session other than the one that consumed it, by reading the per-uid index `resume-context.sh` appends to (see this script's own header for why that beats grepping every `resume-context.*` file in `/tmp` by content). Reads every `consumed.*.tsv` day-file in the index directory, in glob order. That order is chronological, since day-file names are fixed-width ASCII dates, so rows from an older day-file print before rows from a newer one. With no argument, prints every still-live row; with a slug substring, matches it against each row's source-path field only, never the timestamp or destination. Each printed row (`<stamp>\t<dest>\t<src>`) is filtered to a destination that:
  - still exists
  - is a regular file
  - is not a symlink
  - is owned by `$EUID`

  This is both a truthfulness control (age-based tmp cleanup can reap an individual destination independently of the index's own 30-day day-file sweep) and an integrity control on a surface whose output may be fed straight into `claude --append-system-prompt-file`. A row's `$src` field is also sanitized before printing (`_lib_sanitize_for_terminal` in `_resume-continuity-lib.sh`), since it is printed to a different session's terminal: raw control bytes are stripped, since a crafted continuity-file path must not carry a raw OSC/CSI escape that corrupts an adjacent trusted value's rendering. The row still surfaces with the stripped field rather than being dropped. Two vectors stay explicitly out of that sanitizer's scope: the C1 control range (0x80-0x9f), the 8-bit single-byte encoding ECMA-48 defines as equivalent to a 7-bit `ESC` introducer, and the Unicode bidi-override/isolate/zero-width code points (U+202A-U+202E, U+2066-U+2069, U+200B, U+200C, U+200D, U+FEFF) that can reorder or hide adjacent display text. Stripping either would need UTF-8-validity-aware multi-byte matching this byte-oriented helper doesn't carry, since a raw strip risks corrupting a legitimate multi-byte UTF-8 path. Both are accepted residuals for the same underlying reason — see [`docs/design-decisions.md`](design-decisions.md) §57 for the full dominance argument and the scope it actually holds to (once a real file's content has been loaded, not for a path argument echoed before any file exists).

  With no argument, this command also surfaces rows written by any other process at this uid, not only the calling session's own: the index is keyed per-`$EUID` with no `$CLAUDE_CONFIG_DIR` dimension, so a second Claude account running under the same uid reads and writes the same index. Accepted, scoped tradeoff, not an oversight — see [`docs/design-decisions.md`](design-decisions.md) §56.

  Prints the reload hint for the newest matching row to stderr on success. On failure, exits 1 with a distinct stderr diagnosis for:
  - no index exists yet
  - no row matched the given substring
  - rows matched, but every destination has already been cleaned up

  ```bash
  find-consumed-continuity-file <slug>   # resolve a consumed continuity file's /tmp destination
  find-consumed-continuity-file          # list every still-live consumed destination
  ```

- **`cursor-adapter/`** — the translation core and the installer that let this repo's hooks run under Cursor's local IDE, with no file in a consuming repo. `docs/cursor-adapter.md` describes the installer's commands, its prerequisites, the Recovery steps every shim deny points to and the limits. Its files:
  - `cursor-adapter.py` has the subcommands `generate`, `install`, `uninstall`, `check`, `status` and `self-check`. Its code is the `cursor_adapter` package beside it, which it imports from its own real directory, and the generated command grammar is in `cursor_adapter/hooks_json.py`. The package imports only the standard library and loads `hook-shim.py` for the contract version, the log-field table, the session-id grammar, the tool-path predicates, the hooks' environment and the self-check. `uninstall` loads it for the strict JSON parse, the error names and the comparison of the entries it removes with what `generate` emits. When it does not load, `uninstall` falls back to a lenient parse and class names, reports the failure when `hooks.json` holds an adapter entry to compare, and goes on either way, because it holds its own copy of the tool-path rule to read the install record.
    - `generate` emits one `~/.cursor/hooks.json` entry per `settings.base.json` registration Cursor can fire, or two for a `PreToolUse` registration that selects `Read`, plus the `classify`, `pin` and `pin-check` entries, the `gate`-mode entries (`self-protection`, `credential-read`, `credential-shell`, `credential-grep`, `permissions-deny`, `credential-mcp` and `credential-output`), the informational subagentStart and subagentStop `attribution` entries and a sessionStart `check --hook-env` entry. It fails on a registration that drops without a `parity-exceptions.json` listing.
    - Each command is a POSIX `sh` launch guard around one call of the recorded python3 with `-I -S`. When the call ends with no output document, the guard prints the entry's deny document and exits 2 for a fail-closed entry, and prints `{}` for an informational one.
    - `install` takes the routed config dir and refuses, with nothing written, on a failed prerequisite, an unusable `hooks.json`, a failed self-check or a run from adapter files that are not the stowed ones. It saves the original `hooks.json` bytes first, merges the adapter's entries around the engineer's own, records the tool paths with python3 first, and writes the manifest last. `uninstall` restores the saved bytes when nothing else changed, and removes the rest in the order `docs/cursor-adapter.md` § "Commands" gives.
    - `check` and `status` compare the installed entries with what `generate` emits now, and `check --hook-env` is the sessionStart entry's report.
  - `hook-shim.py` runs one unchanged hook on a Cursor payload and prints Cursor's hook output. The adapter supports python3 3.14 or later, the version CI runs. The shim imports only the standard library. A generated command runs it as `python3 -I -S hook-shim.py` with the recorded python3, so no `PYTHON*` variable, user site directory, `.pth` file or neighbouring module reaches it. The shim has a command-line contract, a record it reads and a set of faults it hands to its caller:
    - Arguments:
      - An argument the parser rejects, an abbreviated flag included, ends the run with exit 1 and no output.
      - `--claude-event` (the Claude Code event) is required, and so is `--script` in `hook` and `gate` mode, where it is an absolute path with no `:`, newline, NUL or `..` component.
      - Every generated command carries `--contract-version` equal to the shim's `CONTRACT_VERSION`. An absent or different value, and a record of a different version, deny as `stale-install`.
      - `--mode` is `hook`, `gate`, `pin`, `pin-check`, `classify` or `attribution`. `gate` takes every branch `hook` takes. It hands the script the translated payload with two keys added, `cursor` and `protected_paths`, each replacing a payload key of that name. `cursor` is the payload as Cursor sent it. `protected_paths` is the paths `gate-self-protection.sh` guards, and that script's header states its shape.
      - `--matcher` is a Claude matcher the shim re-checks.
      - `--label` names the registration in the log and takes characters of `[0-9A-Za-z._:+-]` only. Any other label is logged as `unlabeled`.
      - `--deadline` is a whole number of seconds from 2 to 60 (10 by default).
      - `--fail-closed` (the default) or `--fail-open` picks the entry kind.
    - Record: `$HOME/.cursor/cursor-adapter/install.json` holds `routed_config_dir` (an absolute path), `contract_version`, `tool_paths` and `tool_map`, the content of `tool-map.json` at install. Every tool path is absolute with no `:`, newline, NUL or `..` component, and the record names `timeout` or `gtimeout` for a `hook`- or `gate`-mode entry. A record that is missing or unreadable denies as `install-record` on a fail-closed entry.
    - Input: the payload arrives on stdin under an 8 MiB cap and the deadline, and must be a strict UTF-8 JSON object. These each take the `payload-malformed` outcome:
      - invalid UTF-8 or a top level that is not an object;
      - `NaN`, `Infinity` or a float past the range;
      - an integer past Python's digit limit;
      - nesting past the recursion limit;
      - a lone surrogate.

      A NUL, U+001F or U+001E inside a payload string reaches the hook as the JSON escape.
    - Hook run:
      - The shim runs the hook under the recorded `timeout` wrapper in the resolved directory, with the translated payload on stdin.
      - The hook gets `CLAUDE_CONFIG_DIR` set to the routed dir, `CLAUDE_CONFIG_ADAPTER_SESSION_ID` set to the call's session id, `CLAUDECODE`, `CLAUDE_CODE_ENTRYPOINT` and `CLAUDE_PID` removed, and a `PATH` of the recorded tool directories followed by `/usr/bin`, `/bin`, `/usr/sbin` and `/sbin`.
      - The hook never receives `CLAUDE_CONFIG_ADAPTER_HOST_PID`, because it walks to its own host.
      - The shim opens no file the agent names.
      - Under Cursor, a whole-file overwrite of an existing plan file reaches the plan-writer gate as `Edit` and passes it. Claude Code names it a Write and denies it.
      - A hook output stream past 1 MiB takes the output-cap refusal at once. The hook keeps running until it ends or its time left runs out.
    - Output: exit 0 with one JSON document on stdout. A hook's allow maps to `{}`, so Cursor's own approval flow decides. A fail-closed entry denies on a crash, a timeout, a missing or non-executable script, a non-zero exit other than 2, unusable output and the shim's own refusals, and an informational entry (`--fail-open`) prints `{}` for those.
    - Faults: a fault of any kind ends the run with exit 1 and empty stderr. The generated launch guard around the interpreter call turns that into the entry's deny document or `{}`.
    - Timing: `worst_case_wall_seconds` and `entry_timeout_seconds` in `hook-shim.py` define the entry timeout. The sequential runs of a call that carries `parent_agent_id` share one deadline.
  - `tool-map.json`, `field-table.json` and `parity-exceptions.json` are the data the shim and the generator read. `tool-map.json` is the source of the `tool_map` in the install record, and the shim maps only from the record.
    - `field-table.json` holds the payload fields and required key paths. Each carries a `status`: `observed` (seen in a recorded Cursor payload), `doc-only` (listed in Cursor's hooks documentation and not yet seen in a recorded payload) or `unverified` (neither).
    - `parity-exceptions.json` lists each `settings.base.json` registration, permission deny, adapter gate or Cursor tool name that the adapter does not carry, declines, or delivers later, with a reason (`unsupported`, `declined`, `pending-phase` or `withheld-premise`).
    - A `pending-phase` row also names a `phase` of `.claude/plans/cursor-adapter.md`.
  - The modes other than `hook`:
    - `classify`:
      - A Cursor tool name that neither the recorded tool map (its `MCP:` prefix class included) nor a `cursor-tool` entry in `parity-exceptions.json` lists is denied.
      - A call that carries no `parent_agent_id` is classified and goes no further.
      - For a call that carries `parent_agent_id`, it reads the parent conversation's active set. An empty set or an unreadable entry passes only Read and Grep, denies every other call and does not run the `--script`.
      - Otherwise it runs the entry's `--script`, `gate-agent-tools.sh`, once with every entry's type and id and the recorded allowlist table.
    - `attribution` adds a subagentStart's entry to its parent conversation's active set, and removes it at the subagentStop.
    - `pin` rewrites an agent Shell command to start with an environment line (`unset CLAUDECODE`, then the routed `CLAUDE_CONFIG_DIR` and `CLAUDE_CONFIG_ADAPTER_SESSION_ID` exports, and the host-PID export or unset) and then `builtin cd -- '<dir>' || exit 1`, so every Shell call starts in the directory the gates evaluate.
    - `pin-check` denies a command that lacks that two-line prefix or whose environment line differs in routed dir or session id.
  - `gate-agent-tools.sh` is the `classify` entry's `--script`. Its input is the Claude-shaped payload plus `agents`, the parent conversation's active-set entries each with an `agent_type` and `agent_id`, and `agent_tools`, the allowlist table `install` recorded. It prints nothing and exits 0 to allow. It exits 0 with a deny document when the table denies the call and when it cannot read `agents` or `agent_tools`. It exits 2 with the reason on stderr when it cannot source `_lib.sh` and when jq is missing, fails or times out, so the deny cannot be encoded as JSON. A deny from the table points to the Recovery entry "A stale active-set entry" in `docs/cursor-adapter.md`, and the unattributed and unreadable-set denies the shim itself makes point to that entry and to "An unattributed-subagent deny".
  - `gate-self-protection.sh`, `gate-credential-exposure.sh`, `gate-credential-output.sh` and `gate-settings-permissions.sh` run under the shim's `gate` mode. Their headers and `docs/cursor-adapter.md` § "Self-protection and credential exposure" are the home of their contract, and § "Settings permissions" is the home of `gate-settings-permissions.sh`'s.
  - Log: each call with a usable `cursor-adapter-state` directory in the routed config dir appends one line to `shim.log`. The line grammar and the field maxima are the log-field table in `hook-shim.py`. A call writes no line when the state directory is missing, a link or unwritable, and the `install-record` deny is always such a call. The call that wins the conversation's first-call mark also records the interpreter's `major.minor` in a `py` field, and a subagent's calls find their parent's mark.
    - The sessionStart check entry owns the 16 MiB log rotation and the 7-day sweep of first-call marks. The shim does neither.
  - Limitations:
    - The subagent bars of `enforce-marker-script-shape.sh`, `deny-reviewer-tree-mutation.sh` and `deny-plan-writer-off-plan-writes.sh` key on `agent_type` (and, for the first, `agent_id`). The roster bar of `require-diff-size-prompt.sh` also keys on `agent_type`. The shim supplies both only for a call that carries `parent_agent_id`, running each of these hooks once per distinct subagent type in the parent conversation's active set. A CLI subagent's calls carry no `parent_agent_id`, so those bars do not reach it, and `docs/cursor-adapter.md` § "Limitations" states the attribution's other limits.
    - Engineer-facing `systemMessage` text is dropped on every event, and so is `hookSpecificOutput.sessionTitle`.
    - Context with no Cursor channel (any event other than `postToolUse` and `sessionStart`) is dropped until the Cursor-side hooks of Phase 5b carry it.
    - Output replacement (`updatedToolOutput`) is delivered for `MCP:` tools only, so `redact-credential-values.sh` does not redact tools' output under Cursor. The dropped replacement shows in the log's `drop` count.
    - A hook whose stdout or stderr exceeds 1 MiB takes the `hook-output-cap` outcome, which prints `{}` on a `postToolUse` entry. A replacement tool output larger than that cap is therefore not applied, the original output reaches the model, and the log records `out=hook-output-cap`.
    - A hook's deny, block or ask on an event with no channel for it delivers nothing. On `stop` and `subagentStop`, `continue: false` wins over a block decision, so no follow-up is sent.
    - A `--fail-open` entry prints `{}` on every refusal, including `payload-malformed` and `payload-over-cap`, which a payload's author can cause, for example with a lone-surrogate escape in a Write's `content`. A Cursor entry that turns a hook's ask into a deny on a write tool must therefore be wired `--fail-closed`, or its targets covered by an independent fail-closed gate. The generator wires `ask-review-permissions` and `ask-new-dependency-disclosure` that way.
    - A fail-closed deny reaches Cursor only on an event with a block channel: `preToolUse`, `beforeShellExecution`, `beforeReadFile`, `beforeSubmitPrompt` and `subagentStart`. Cursor does not enforce `subagentStart`'s deny. Every other event prints `{}`.
    - A child that a hook leaves in its process group when it exits gets no signal from the wrapper, and a child outside the group gets none either. Each runs on until it exits. A call whose pipes such a child holds open ends at the shim's bound with the timeout outcome.
    - A workspace root of `/` makes the leading-`cd` exception accept every existing directory, because nothing lies outside `/`.
    - Under a C locale the interpreter gives the hook a UTF-8 `LC_CTYPE` that a hook run directly would not see.
    - Every shim deny ends with a pointer to the Recovery section of `docs/cursor-adapter.md`.
  - Tests: `claude/.claude/scripts/tests/test_cursor_adapter_translate.py`, the `test_cursor_adapter_shim_*.py` files with their shared `_cursor_shim_helpers.py`, `test_cursor_adapter_generate.py` and the `test_cursor_adapter_install_*.py` files with their shared `_cursor_install_helpers.py`, and under `claude/.claude/hooks/tests/` the shared payload builder `_cursor_payloads.py`, the `test_cursor_adapter_gate_matrix_*.py` files, five of which share `_cursor_gate_matrix_helpers.py`, and `test_cursor_adapter_lib_parity.py`. All run without Cursor.
