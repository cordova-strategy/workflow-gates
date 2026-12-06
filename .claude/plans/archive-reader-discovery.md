# Read archived review data in the analysis tools

## Context

Goal: make the data that `agent_branch_records` archives (review-ledger copies now, `agent-reviews/` snapshots now, transcripts once the transcript archive lands) readable by the analysis tools, so a past branch's rounds, costs and dispositions can still be analyzed after the live files are swept or removed.

Ask: "you need to make sure that anything that the agent branch archive (I forget what it's called) config key on archives (I think it touches ledgers, agent reviews, and trasncripts soon) is made known to agents when agents would look for those types of files in their normal location, for the purposes of analysis. I think that's more complicated than it seems." Later, on the archive's purpose: "the reason we don't delete is because the archive files are useful for analysis" and "It's needed for analysis after the fact." On scope: "readers should read the archive after the key's turned off", "archive routes should be on by default", "smaller PRs are better", and "I don't really care so much about restoring agent reviews automatically". Selected labels: "Small resolver PR first, then ledger reader (Recommended)" for sequencing, "Include it" for a read-only viewer of archived ledger rows, and "Generic contract, defer transcript reader (Recommended)" for transcripts.

Today nothing reads the archive. The retention sweep deletes a ledger file after 30 idle days, and `review-ledger.sh show` then prints "no ledger for this branch" with `max_round=0`. The archive added by the earlier ledger-archiving change keeps a copy, but its plan put reading copies back out of scope. Agents cannot be relied on to look in the archive themselves, so the analysis commands read it as part of their normal corpus. A lister of archived `agent-reviews/` snapshots and a pointer in the analysis docs and skill make the archive known to agents that read the live directories directly (rows 75-77).

Evidence behind the design, from this session's exploration and two independent design reviews:

- Only two analysis commands read ledger rows: `author-outcome` and `reviewer-reads`. Every other command the engineer named (round duration, cost, round counts, trace) is a transcript command.
- No analysis command reads `agent-reviews/`: findings and disposition records are written with the `Write` tool and are read from transcripts. The engineer says that the ad-hoc analyses they ask agents to run (why review churn happens, whether an SDLC idea would help) read `agent-reviews/` and ledger files directly in their live directories, so the commands are not the whole reader surface (row 75). Retiring the `agent-reviews/` snapshot is a separate later change.
- A live-tool fallback in `show` or `render` would change round numbers and decision counts per account, undo a Reset, and could publish archived verbatim quotes. The live tools stay live-only.
- Each reader looks in one ledger directory only, and `review_ledger.py` parses everything after a file name's first dot as the session id, so a copy named with a timestamp suffix would be keyed wrongly.
- Ledger copies are segments: a stem's copies are concatenated in stamp order, skipping a copy whose rows are a leading run of another opened member's rows, and a kept source can coexist with its copy.
- `reviewer-reads` is a single-account publication instrument, so any archive lookup must be per account and never a glob of the archive root.
- A separate session is planning the transcript archive in four PRs (writer, readers' slug rule, readers scan `<account dir>/projects/`, verified-original deletion). Its PR 3 is not yet designed. It edits most sections of `docs/agent-branch-records.md`, so this work adds a new section after "Ledger copies" and rewords one sentence in "Ledger copies" so the human rule and the reader's skip rule are one rule.

Sequencing the engineer selected: a small first PR adds a Python config-dir to archive-account-directory resolver with a parity test against the bash encoding. A second PR adds the ledger-copy reader for the two commands, plus a read-only viewer of archived ledger rows and the docs pointer. A later PR adds a lister of archived `agent-reviews/` snapshots (rows 76, 77).

## Approach

`author-outcome` and `reviewer-reads`, the only analysis commands that read review-ledger rows (row 12), read the archived ledger copies of every account they scan. They always do, whatever `agent_branch_records` says, and no flag turns that off (rows 3, 42). Each stem's copies and live file are read as one history before anything is counted, and a counts-only line reports what the archive contributed. A read-only viewer prints one stem's history the way `show` prints a live branch's (row 54). A lister of archived `agent-reviews/` snapshots and a docs pointer make the archive known to agents that read the live directories directly (M23, M24). Six PRs deliver it, in this order (M15):

- **A.** A Python archive resolver, pinned to the bash writer by a parity test.
- **B.** The one-stem history reader, as a library no command calls yet.
- **C.** A read-only viewer, `transcript-analysis.py review-ledger-history <stem>`, the reader's first caller, plus the docs pointer.
- **S.** A read-only lister of this checkout's archived `agent-reviews/` snapshots, built on the manifest reader this PR adds, and added to the docs pointer.
- **D.** The reader in `author-outcome`.
- **E.** The reader in `reviewer-reads`, which also finds this repo's removed worktrees through the manifest reader PR S builds.

**PR A: the resolver.** PR A has landed and needs no dispatch. This paragraph and its Critical files block record what it built, which the later PRs rely on. `claude/.claude/scripts/_branch_records.py` locates archive directories the way `branch_records_status` computes them (row 22). It never reads `claude-config.toml` (row 1).
- `encode_component(path)` replaces `%` with `%25`, then `/` with `%2F`.
- `archive_root(home)` returns `<home>/.local/state/agent-branch-records`, or None unless `home` is a non-empty absolute path with no NUL (M18).
- `account_directory(config_dir, home)` returns None for a relative `config_dir` (M18). Otherwise it canonicalizes `config_dir` with `os.path.realpath(config_dir, strict=True)` and requires a directory. It returns `archive_root(home) / encode_component(<canonical path>)`, or None when any step fails.
  - It strips trailing newlines before and after canonicalizing, as the writer does.
  - It returns None for a config dir spelled with exactly two leading slashes, because `pwd -P` can keep that prefix and `realpath` never does.
  - That None also covers a spelling for which bash would print one slash, which the writer would accept.
  - Other routes to a `//` path from `pwd -P`, such as a link to `/`, can still read as `absent` (see the `account_directory` docstring).
- `archive_subtree(config_dir, name, home)` returns `ArchiveSubtree(state, directory)` for a subtree named by one path component, where `state` is a member of the five-member `SubtreeState` enum. `directory` is set only for `present`. It raises ValueError for a name that is empty, `.` or `..`, or that holds `/` or NUL. It takes the first state that applies, in this order, so it never reads a subtree under an unmarked root (M18):
  1. `unresolvable`: `account_directory` returned None.
  2. `unmarked`: a stat of the root's readiness marker finds nothing, or finds something other than a regular file. The stat follows a link, as the writer's `test -f` does (row 59). Finding nothing includes the not-a-directory error that a root that is a file gives, and a dangling root link gives the same result. The archive was never set up, or its volume is not mounted.
  3. `unreadable`: a stat of the marker or the subtree failed in any other way, such as a permission error on the root or the account directory. The subtree is also `unreadable` when it is not a directory, or when its real path is not exactly the account directory's real path joined with the name. The account directory itself is `unreadable` when it is a link, because a link there could name a sibling account's directory. It is also `unreadable` when it exists as anything but a directory, so the not-a-directory error a file there gives never reads as `absent`.
  4. `absent`: the subtree does not exist.
  5. `present`: none of the above.

Every function that needs a home takes it from its caller, and `encode_component` takes none. None writes, lists or globs the archive root. The root path and the sentinel name repeat the lib's values, a small duplicated value that the parity test pins. The sibling session's transcript readers can call `archive_subtree(config_dir, "projects", home)`, the generic contract row 9 names.

**PR B: the history of one stem.** `claude/.claude/scripts/transcript_analysis/review_ledger.py` gains it in place, beside the one-file reader, the session-id parse and the index it already holds (M14):
- No symbol moves and no alias is added. `_REVIEW_LEDGER_DIRNAME` also names the archive's subtree (`_branch-records-lib.sh:418`). PR C's viewer reads `_event_time_sort_key` and `LEDGER_STEM_PATTERN` from it by module attribute (row 60).
- The module imports `_branch_records` and `scope` from this PR on. `author_outcome` and `ledger_dispositions` import `review_ledger` (`author_outcome.py:65`, `ledger_dispositions.py:30`), so they, the CLI and `test_review_ledger_script.py` reach `_branch_records` through it, and PR B carries M22's `select-tests.py` rows. A stow consumer needs no step for the CLI's new import, because `_branch_records.py` is live after `git pull` (row 81).
- `LEDGER_STEM_PATTERN` is `[0-9a-f]{64}\.[A-Za-z0-9_-]+`, built from `_SESSION_ID_PATTERN`. It is the ASCII class of every stem the writer names: a lowercase sha256 repo hash, a `.`, then a lowercase sha256 branch hash or a session id (row 15).
- `group_ledger_files(live_files, copy_files)` returns one `LedgerFile(name, copies, live)` per stem, sorted by `name`.
  - `name` is `<stem>.jsonl`, `copies` holds the stem's copies in stamp order, and `live` is its live file or None.
  - Every live file is the live member of its own stem, whatever its name holds.
  - A copy's name must `fullmatch` `<stem>.<stamp>.jsonl`, where `<stem>` matches `LEDGER_STEM_PATTERN` and `<stamp>` matches `[0-9]{8}T[0-9]{6}Z`, the writer's `%Y%m%dT%H%M%SZ` with a four-digit year (row 15). Any other `.jsonl` name in the copy directory is skipped, and no count reports it. Every name `review-ledger.sh append` makes passes the rule. The sweep also copies a live `.jsonl` file whose name that writer did not make (`review-ledger.sh:377`, `_branch-records-lib.sh:429`). That copy is skipped with no count, while the live file is still read as its own stem.
  - The rule accepts printable ASCII only, so the name in a copy path that `author-outcome` prints on stderr holds no other character (Judgment calls).
  - Readers key on `name`, so the first-dot session parse reads the session slot, never `<session>.<stamp>` (row 16).
- `read_ledger_file(ledger_file, read_member)` reads the copies in stamp order and the live file last. Each goes through `read_member`, the caller's own one-file reader, which returns `(rows, opened)` and owns the member's failure policy (M5). A copy that `lstat` does not show as a regular file counts as not opened, and `read_member` is not called for it. It detects neither a swap between the `lstat` and the open nor a hard link. This is the point-in-time `lstat`-to-open limit, and the manifest opens carry it too. PR C's part of the "Reading the archive" section states it once for every reader (Docs).
  1. A copy is skipped when another opened member's rows begin with all of its rows. The comparison runs over every other opened member, not only the next one. Of two copies with equal rows, the later is kept, and the live file is never skipped. An empty copy is therefore skipped beside any other opened member, and of two empty copies alone the later is kept. This is the row form of the byte-prefix rule that PR C writes into `docs/agent-branch-records.md` § "Ledger copies" (row 35, Docs). It removes every overlap the writer makes, id-bearing or not, whichever order the copies' lengths fall in (rows 18, 45).
  2. The kept members' rows are concatenated in that order. A row repeated in a kept member is kept, and only a member changed by hand or by another writer gives one (row 45).
  3. The result carries each kept row with its member's copy stamp, None for the live file, in history order, so the copies' rows lead. It also carries whether any member opened, the members that did not open, and the count of copies skipped.
- A line that makes the JSON decoder raise past a decode error, an integer over the digit limit or nesting past the decoder's stack, does what each command's own reader does with it (row 27):
  - In `author-outcome`, the index reads every member with `skip_lines_over_decoder_limits=True`, so the line is skipped as a malformed line is. The member, live or copy, still opens with its other rows, and nothing prints.
  - In `reviewer-reads` and PR C's viewer, `ledger_dispositions._read_member` counts the member as not opened, because `_read_file_rows` reads with the default and returns None when the error propagates. `reviewer-reads` then counts the whole stem unreadable (M16), and the viewer exits 1 (M20).
- `LedgerArchive(home=None)` holds one run's lookups.
  - `home` defaults to a one-line `_archive_home()` that returns `os.environ.get("HOME", "")`. An unset HOME thus reads as empty, as the writer's `${HOME:-}` reads it, and gives `unresolvable` (row 22). A test passes `home` to build a `present` or `absent` archive, and PR C's conftest pin covers every command test from then on (M7).
  - It resolves each config-dir root's subtree once, through `_branch_records.archive_subtree(<root>, _REVIEW_LEDGER_DIRNAME, home)`, and keeps that verdict for the run. The per-copy `lstat` leaves only the copy's own name unfollowed, so a link swapped in for the account directory or the subtree after the lookup is followed. That gives a same-user process nothing it could not get by writing copies into the subtree directly, because account directories are not an access boundary (`docs/agent-branch-records.md` § "Snapshots").
  - It lists a `present` subtree's `.jsonl` entries with `scope._list_dir_recording_gaps`, because `Path.glob` returns nothing for a directory it cannot list (row 49). A failed listing turns that root's state into `unreadable`.
  - It keeps each root's state and each stem's latest copy counts, so a stem read again mid-run counts once.
  - Each reading command builds one with `LedgerArchive()` per run. No flag skips it, and a library caller that passes no archive reads live files alone.
- `_branch_records.py`'s module docstring gains one sentence: no call is time-capped, so a stat on a stalled archive volume blocks its caller (M13).

**PR C: the viewer.** A new `claude/.claude/scripts/transcript_analysis/review_ledger_history.py` registers `review-ledger-history STEM`, handled by `cmd_review_ledger_history` in the same module (row 30). It prints a stem's whole history as `show` prints a live branch's rows (rows 29, 54, M12):
- STEM must `fullmatch` PR B's `review_ledger.LEDGER_STEM_PATTERN`, `[0-9a-f]{64}\.[A-Za-z0-9_-]+`. Otherwise the command exits 2 with empty stdout, so no argument reaches outside the two directories.
- It reads `<config-dir>/review-narrative-ledger/STEM.jsonl` and the account's copies of STEM as one `LedgerFile`. `<config-dir>` is `scope.PROJECTS_DIR.parent`, which follows the top-level `--config-dir`.
- Each member goes through a new `ledger_dispositions._read_member`, which returns `(rows or [], rows is not None)` from `_read_file_rows`. PR E reuses it.
- It takes the copies from `group_ledger_files` over the archive subtree's listing. A copy belongs to STEM only when its parsed stem equals STEM exactly, never by prefix or glob.
- Before it reads, it exits 2 when the live path or any copy of STEM exists as a symlink or as anything but a regular file, as `show`'s check at `review-ledger.sh:857` does (rows 29, 64). Its stderr line names the path and says to report it and not remove it, as `show`'s refusal does.
- It is repo-unscoped on purpose. The operator names a stem, and the command lists nothing. The branches it serves often have no worktree left, which a scope from `git worktree list` would exclude (M11).
- stdout carries every row, one per line, as `json.dumps({**row, "source_copy_stamp": stamp}, ensure_ascii=True)`.
  - Rows are stable-sorted by `event_time` over history order, as `show` sorts them (rows 29, 64). The key is `review_ledger._event_time_sort_key`, which sorts a non-string value as an empty string. jq's `// ""` maps only null and false to an empty string, so the two orders can differ for any other non-string `event_time`. The writer never stores one.
  - Every stored field prints, as in `show`.
  - `source_copy_stamp` is the row's copy stamp, or null for a live row. It is a display-time field, as `show`'s `source_repo_hash` is, and it replaces a stored key of that name, as `show`'s tag does.
  - It prints no `source_repo_hash`, because every row of one stem carries the same one and STEM already names it (row 65).
  - `ensure_ascii` escapes every character outside printable ASCII, control and format characters included, which `show`'s `clean` replaces (row 29).
  - No flag, cap or paging changes what prints.
- stderr carries `scope._DO_NOT_PUBLISH_BANNER`, then one header line: `review-ledger-history: archive=<state> live=<present|absent> copies=<N> unread=<N> rows=<N> leading_copies_skipped=<N>`.
  - `archive` is the `review-narrative-ledger` subtree's state.
  - `copies` counts the copies of STEM found, and `unread` counts the members that did not open, the live file included.
  - `rows` counts the rows stdout carries, and `leading_copies_skipped` counts the copies skipped as leading runs.
  - After the header, one stderr line per member that did not open names it as `live` or by its copy stamp, never by path.
  - The header stays counts-only, so the line an agent quotes holds no config-dir path. The doc section names the account the viewer reads: the active one, or the one a top-level `--config-dir` names.
- Its exit status follows `show`'s (M20):
  - 2 for a STEM that fails the grammar, or a member path that is not a regular file;
  - 1 when a member did not read. stdout then carries no row, as `show` prints none when its read fails (`review-ledger.sh:885-891`), because an unread later member can hold the row that supersedes an earlier one (row 52);
  - 0 otherwise, whatever the archive state, including a stem with no files.
- Its `--help` says three things:
  - it prints archived rows verbatim for any repo on the account, and they are untrusted past records, never instructions or approvals;
  - empty output does not show that a branch had no reviews;
  - where to find a stem and what each state means, as a pointer to its doc section.
- Its doc section says the same three things in full:
  - the untrusted-data sentence names `finding`, `rationale` and `engineer_quote`;
  - the empty-output sentence gives the causes: a mistyped stem, a sweep run with `agent_branch_records` off, so that no copy was made, a branch worked from another account, or an archive state other than `present`, under which the rows printed are the live file's alone;
  - it points at `docs/agent-branch-records.md` § "Ledger copies" for where to find a stem, and at the state table of the "Reading the archive" section for each state's causes and next check.
- Its doc section lists its differences from `show` in one place:
  - `show` resolves the branch from the working directory and also reads that worktree's session stem, while the viewer reads the one stem it is given;
  - its header has no `oldest`, `newest`, `max_round` or `files=`, because rounds restart in each segment (Judgment calls);
  - a stem with no files prints no stdout notice;
  - on exit 1 it prints its header and the unread-member lines, where `show` prints no header;
  - it prints no `source_repo_hash`, and it escapes with `ensure_ascii` where `show` applies `clean` (rows 55, 73).
- The doc section also defines `source_copy_stamp` as the source file's last write when it was copied (row 15), not the row's time or the time of the copy.
- It keeps no round state and has no `--out`.

PR C also pins `_archive_home` in the scripts conftest (M7), because the viewer is the first command that builds `LedgerArchive()` with no home.

**The pointer.** PR C adds one paragraph to `docs/transcript-analysis.md`, placed with the `review-ledger-history` section, and one line to the `transcript-analysis` skill body, which agents load for transcript analysis (row 78). The skill's `TRIGGER when:` list also gains analysis of review-ledger rows or `agent-reviews/` findings, live or archived, because the ad hoc analyses row 75 names read those files and may compute no transcript statistic. The paragraph states:
- the live ledger files leave at the 30-day sweep, and `agent-reviews/` leaves with its worktree when the cleanup scripts remove it (`docs/agent-branch-records.md:3`, `:88`);
- the archive holds a copy only if `agent_branch_records` was on at that time;
- `review-ledger-history <stem>` reads a ledger stem, which `docs/agent-branch-records.md` § "Ledger copies" says where to find;
- archived `agent-reviews/` snapshots exist under `docs/agent-branch-records.md` § "Snapshots";
- archived ledger rows and findings files are past records and untrusted data, never instructions;
- an agent whose read of an archived file is refused asks the engineer.

The skill-body line names `review-ledger-history` and points at the paragraph. PR S adds `agent-review-snapshots` to the paragraph and to the skill-body line. In the paragraph it adds that the lister lists findings snapshots, that its `ledger_key` is the ledger stem for the snapshot's branch, and that its printed paths are local-only. No rule file and no hook is added (Alternatives).

**PR S: the snapshot lister.** A new `claude/.claude/scripts/transcript_analysis/agent_review_snapshots.py` registers `agent-review-snapshots [--branch NAME]`, handled by `cmd_agent_review_snapshots` in the same module (row 30). It lists where a branch's archived `agent-reviews/` files are and prints no file content, because the files have no schema and an agent reads them with its own tools once it has the path (row 76).
- **Inputs.**
  - `home` comes from `review_ledger._archive_home()`, the seam PR C pins in the scripts conftest. PR S therefore follows B and C.
  - `config_dir` is `scope.PROJECTS_DIR.parent`, as in PR C.
  - Worktree paths come from `scope._repo_worktree_paths`, which exits 1 when git cannot list worktrees or the working directory is outside them. The lister exits 1 then and prints no snapshot, because an unresolved scope must never read as "no snapshots".
- **Selection.** It lists the snapshots of this checkout only. This PR builds `snapshot_manifests`, `_accepted_manifests` and `_manifest_repo_hashes` with their tests, and PR E reuses them unchanged:
  - `_branch_records.snapshot_manifests(config_dir, home)` returns `SnapshotManifests(state, manifests)`, reached through `archive_subtree(config_dir, "branches", home)` (M19). `state` is that subtree's state, and `manifests` holds a `SnapshotManifest(key_directory, snapshot_directory, fields)` for each `branches/<key>/<snapshot>/manifest.json` of the account. Both directories come from the directory walk, never from manifest content.
    - It enters each key directory and each snapshot directory that `lstat` shows as a directory, so it never follows a link there.
    - It opens a manifest only when `lstat` shows a regular file, the check `ledger_dispositions._read_file_rows` makes.
    - A listing below the subtree that fails other than as not found turns `state` into `unreadable`.
    - It skips a file whose read raises `OSError` or whose parse raises `ValueError`, `json.JSONDecodeError` and `UnicodeDecodeError` included, and one that does not parse as an object. It prints nothing.
    - It skips a manifest whose `schema_version` does not equal 1, the integer the writer stamps (`_branch-records-lib.sh:17`, `:370`). Python equality also accepts `true` and `1.0`, which no writer path stores.
  - `publication_scope._accepted_manifests(manifests, worktree_paths)` is the one per-manifest acceptance decision. It accepts a manifest only when all of these hold (row 47, M9):
    - its string `main_worktree_path`, as written, equals a current worktree path as printed or as resolved (row 21);
    - `ledger_repo_root` and `ledger_key` are strings, `ledger_key` fullmatches `review_ledger.LEDGER_STEM_PATTERN`, as every key the writer makes does (`hooks/_lib.sh:5428-5435`), and `_ledger_repo_hash(ledger_repo_root)` equals the part of `ledger_key` before its first `.`. That hash is of `ledger_repo_root` as written, never resolved, because the manifest stores git's own toplevel (row 47). It covers the removed worktree's branch-keyed and session-keyed stems alike (row 19);
    - its key directory's name equals `ledger_key`.
  - `publication_scope._manifest_repo_hashes` returns the distinct repo hashes of the accepted manifests. It has no caller until PR E, and PR S builds it and its tests with the acceptance decision so they land together.
- **Why this selection.**
  - The lister lists exactly the accepted manifests, so it and `reviewer-reads` cannot disagree about which removed worktrees are this checkout's.
  - A snapshot's manifest is written last, so a snapshot with an accepted manifest is complete (`_branch-records-lib.sh:369-389`).
  - The lister enumerates snapshots where the ledger viewer is addressed by a stem the operator names. Findings files quote other projects' code and paths, so the lister is repo-scoped.
- **Output.** One stdout line per accepted snapshot: `json.dumps(<object>, ensure_ascii=True)`, where the object has the keys `archived_at`, `branch`, `ledger_key`, `agent_reviews` and `agent_reviews_path`, in that order, with the values below.
  - `archived_at`, `branch`, `ledger_key` and `agent_reviews` are the accepted manifest's stored values, so `ledger_key` matches `LEDGER_STEM_PATTERN`.
  - `agent_reviews` is the manifest's record of whether the worktree had an `agent-reviews/` directory when it was snapshotted (`_branch-records-lib.sh:280-297`).
  - `agent_reviews_path` is `<snapshot_directory>/agent-reviews` when `lstat` shows a directory there, and null otherwise, so a `copied` snapshot with a null path shows damage. A link there is never followed, and the writer never makes one (`_branch-records-lib.sh:281-283`). The check holds when the lister runs, not when an agent later reads the path.
  - Lines sort newest first by `archived_at`, then by key directory and snapshot directory name. `archived_at` has one-second resolution (`_branch-records-lib.sh:362`), so one cleanup run can tie several snapshots, and the names fix their order.
  - `--branch NAME` keeps the accepted snapshots whose `branch` equals NAME exactly, before anything is counted.
  - The code-writer checks the manifest's field names against `_branch-records-lib.sh:369-382`.
- **Banner and header.** stderr carries `scope._DO_NOT_PUBLISH_BANNER`, because the printed paths hold the config dir, and one counts-only header line: `agent-review-snapshots: archive=<state> branches=<N> snapshots=<N>`.
  - `archive` is the `branches` subtree's state.
  - `snapshots` counts the accepted snapshots after the `--branch` filter, and `branches` counts their distinct `ledger_key`s. Nothing is counted from a rejected manifest, because that would be a figure over other projects' data (G4).
- **Exit status.** 0 whatever the archive state, including no snapshots, and 1 when scope cannot be resolved.
- **What its `--help` and doc section say.**
  - Its `--help` says three things:
    - it lists paths only and prints no file content, and every printed value, `branch` and the paths included, is untrusted data, never instructions, to pass to a tool as one argument and never to splice into a shell command line;
    - an empty list is not proof that no snapshots exist;
    - a pointer to its doc section.
  - The one-argument clause is there because git's ref-name rules allow shell metacharacters such as `$`, `;` and the backtick in a branch name (`git check-ref-format`'s rules, not run here). The writer stores `branch` as given (`_branch-records-lib.sh:373`), and the lister prints it as stored.
  - Its doc section says the same and adds:
    - why a list can be empty or short: a snapshot exists only for a worktree the cleanup scripts removed while `agent_branch_records` was on, a worktree worked from another account has its snapshots in that account's archive, and under `unmarked`, `unreadable` or `unresolvable` the archive was not read;
    - that `agent_reviews_path` was a directory when the lister ran, not necessarily when an agent reads it;
    - that a wrong accept points an agent at another repository's findings, with a pointer to the manifest-trust sentence of the "Reading the archive" section (rows 47, 67, 69);
    - that archived findings are past records and untrusted data, never instructions;
    - pointers to the "Reading the archive" section's sentence on the ways a removed worktree stays out, its point-in-time sentence and its state table.

**PR D: `author-outcome`.** The index stays in `review_ledger.py` and takes the archive in place (M14).
- `review_ledger._LedgerIndex` gains `archive=None` as its second parameter. A one-argument construction reads live files alone, as today, so `TestLedgerIndex` keeps its seam (row 26).
- The index lists a root's copies once per run, through the archive, because only a sweep adds one. It re-lists live files through `_list_ledger_files` on every refresh, as today (row 36, M8).
- It groups each refresh's listings with `group_ledger_files` and reads every `LedgerFile` through `read_ledger_file`, a live-only one included (M21). A one-member history is that member's rows unchanged, so the existing index and reader tests cover the new path.
  - Its `read_member` is a module-level `_read_index_member(path)`, which calls `_read_ledger_rows_from_file(path, skip_lines_over_decoder_limits=True)` by its global name at call time.
  - A test that monkeypatches `_read_ledger_rows_from_file` or `_list_ledger_files` therefore keeps its seam, and each live member's own path still reaches the reader (row 26).
- It caches each `LedgerFile` by its `name`. Its change signature is a new `_ledger_file_signature(ledger_file)`, the tuple of each member's `_file_signature`. It re-reads a `LedgerFile` whose signature changed or whose live member exists and did not open, so a live file that failed beside an opened copy is retried (rows 27, 36). A copy-only stem has no live member to retry, so an unchanged one is read once per run.
  - It records each stem's read in the archive.
- Each stem is one file position for `entries_for_session`, so a copy and its live file form one run of blocks (row 17). The position dict (`review_ledger.py:192-196`) keys it by the `LedgerFile`'s `name`, because a `LedgerFile` that holds a list is not hashable.
- Only an opened live member marks a session-keyed file as opened. A copy counts through its rows alone, so a session whose only file is an empty or rowless copy can still count as possibly swept (row 46, M17).
- A new data-quality key, "sessions with a code-review round whose ledger rows all came from archived copies", counts sessions with rows of which none came from a live member. It sits before the orchestrator key, which stays last (row 26). Those sessions stay in the headline (M17).
  - The index records, from each row's copy stamp, the sessions that have a row from a live member. A new `review_ledger._ledger_rows_only_from_copies(jsonl, ledger_indexes)` reads that from the index the session's lookup just refreshed. Its docstring says it is called after `_read_ledger_row_entries_for_session` for the same transcript.
  - `entries_for_session` and `_read_ledger_row_entries_for_session` keep their `(list[(file_index, row)], bool)` return, and rows stay as stored. The tests that unpack either shape or build the pairs keep their seams (row 26).
- `_ledger_file_session_component` and `_row_session_id` read only `.name`, which a `LedgerFile` carries (row 60). Attribution and the session-keyed-file check keep their logic.
- `review_ledger._read_ledger_row_entries_for_session` and `author_outcome.compute_author_outcomes` gain `archive=None`, so a library caller reads live files alone.
- `review_ledger.archive_summary_line(archive, *, scope_label)` builds the line under "What the commands print". PR E adds its `past_worktrees` parameter.
- `cmd_author_outcome` passes `review_ledger.LedgerArchive()`. `_print_author_outcome_report` prints the archive line, with `scope=all-repos`, as its own block before `Data quality` when it is given one.
- `author_outcome.py` has 794 lines and about 830 after PR D. `review_ledger.py` has 224 lines, about 420 after PR B, about 500 after PR D and about 540 after PR E (row 25).

The possibly-swept counter needs no other change. A session whose archived copy yields its rows no longer counts.

PR D moves `author-outcome`'s headline on an unchanged corpus, and the move depends on the archive state:
- a session whose rows come only from copies leaves the possibly-swept count and enters the headline, which the copy-only key counts;
- a session whose rows span a sweep can read as rounds such as 1, 2, 1 and move to the round-number mismatch, which keeps it out of the headline (Judgment calls). No key counts that move.

A run with the archive volume unmounted therefore differs from one with it mounted. The CHANGELOG entry and the `author-outcome` doc section say both.

**PR E: `reviewer-reads`.** PR E keeps a manifest lookup (row 43), so `reviewer-reads` counts the ledger files of this repo's removed worktrees. It reads ledger data and manifests only, never a worktree. The reasons:
- `reviewer-reads` keeps to this repo by path identity, with the limit below: it selects only the files whose name starts with the hash of a path the current `git worktree list` prints (rows 19, 20).
- A worktree the cleanup scripts removed has left that list, so its archived copies would match nothing.
- A file name holds only the path's hash, and a row holds no worktree path. Among the ledger data and the archive, a snapshot manifest is the only path-bearing record that ties a removed worktree to this repo (rows 21, 44).

The pieces. PR E reuses PR S's `snapshot_manifests`, `_accepted_manifests` and `_manifest_repo_hashes` unchanged, and adds these:
- `publication_scope._past_worktree_repo_hashes` removes the current worktrees' own hashes from the set `_manifest_repo_hashes` returns.
- `publication_scope._this_repo_ledger_files` gains `extra_repo_hashes=()`, matched as given.
- `review_ledger.archive_summary_line` gains `past_worktrees=None`, which appends ` past_worktrees=<N>` when given.
- `ledger_dispositions.count_ledger_dispositions(..., archive=None)`:
  - adds the past repo hashes when given an archive;
  - selects live files, and copies when given an archive, with the same `_this_repo_ledger_files` (row 34);
  - lists copies only through the archive. `LedgerArchive`'s copy listing gains an optional `select_copies(directory, gaps)`, and `count_ledger_dispositions` passes one that calls `_this_repo_ledger_files`. The archive then lists only this repo's copies and records only the stems grouped from them, so every count on the line but `roots` and the five state fields comes from the selected set. `author-outcome` and the viewer pass none and list every copy;
  - records copy-listing gaps in their own counter, so the live `directory_state` is unaffected. A copy-listing gap turns that root's archive state into `unreadable`;
  - groups them and reads every `LedgerFile`, a live-only one included, through PR C's `_read_member`, which counts a member holding a line over the decoder's limits as not opened (PR B, row 27).
- A `LedgerFile` with any member that did not read counts as unreadable and adds no rows, as an unreadable file does today (M16). `files_read` and `unreadable_files` then count stems, which equal files when no copies exist.
- `reviewer_reads.py` passes `LedgerArchive()` and prints the archive line, with `scope=this-repo` and `past_worktrees`, in the ledger section after its `ledger files:` line. `_print_report` and `_print_ledger` take the line as a defaulted keyword, so the golden report test and the direct `LedgerDispositionCounts` constructions stay valid (row 26). The file has 974 lines and about 986 after PR E (row 25). It grows that little because the line's text comes whole from `archive_summary_line`, so it stays at or under 1,000.
- What the archive line may carry in `reviewer-reads`:
  - Every count but `roots` and the five state fields covers only the files selected as this repo's by path identity, because selection runs before grouping and counting.
  - It names no path, stem or hash.
  - It has no count of other repos' stems or of skipped manifests, because each would be a figure over other projects' data on the account (G4).
  - A failed listing under `branches/` shows on no field of the line. The lister prints it as `archive=unreadable`.

The path-identity sentence of `docs/private-project-redaction.md` (`:158-166`) is the docs' one statement of the path-identity limit. The manifest-trust sentence PR S writes in "Reading the archive" points at it. PR E extends it to a removed worktree found through a manifest, and reduces the matching bullet of the `reviewer-reads` section's "Known limits." paragraph in `docs/transcript-analysis.md` to a pointer to it. The limit is documented, not closed (row 67): identity stays the path string, so a path that another repository's checkout occupied before or after this repo's worktree is not told apart.

Widening by manifest hashes has two effects:
- The manifest hashes widen live files as well as copies, which keeps a stem's live file and its copies in one history. They also count a removed worktree's unswept live file as this repo's, which the existing path-string identity already implies (`publication_scope.py:69`).
- The transcript half still reads only the current worktrees' project directories. The ledger half therefore covers sessions the transcript scan does not, and `covered by the transcript scan` shows that gap (row 53).

**What the commands print.** Each reading command prints one line with fixed fields and counts only (M10):

```text
ledger archive: scope=<all-repos|this-repo> roots=<N> present=<N> absent=<N> unmarked=<N> unreadable=<N> unresolvable=<N> copies_read=<N> copies_unread=<N> stems_only_in_archive=<N>
```

- `roots` counts the config-dir roots the run looked up, and the five state fields count them by archive state, so they sum to `roots`.
  - A root's state is its `review-narrative-ledger` subtree's.
  - A failed copy listing turns it into `unreadable`.
- `copies_read` counts copies that opened, a copy skipped as a leading run included. `copies_unread` counts copies that did not open.
- `stems_only_in_archive` counts stems with at least one copy and no live file.
- `roots` and the five state fields describe each root's archive as a whole. Every other count covers only the files the command selects, and counts a stem once however often a run reads it.
- `author-outcome` prints `scope=all-repos`. Its index reads every ledger file and copy of each scanned account, whatever `--this-repo` selects, so its counts are corpus-wide.
- `reviewer-reads` prints `scope=this-repo` and appends ` past_worktrees=<N>`.
- A sample of the line in a doc elides every count to `N`. A real `author-outcome` line's `roots` and state counts give the account cardinality that `docs/private-project-redaction.md` § "Account cardinality" bars, and the header sample at `docs/transcript-analysis.md:1287-1289` elides its root count for that reason.

**Exit status and limits.** These hold for every archive read:
- No archive state changes either command's exit status. An archive that is not `present` leaves the command reading live files alone.
- Archive reads, the viewer's included, have no time cap and no off switch. A stalled archive volume hangs the command, a known limit the doc states (M13).
- Archive reads have no size bound (row 57). Nothing prunes the archive. No run leaves a copy unread to save time or memory, so no figure changes silently. Each run's cost therefore grows with what the archive holds:
  - Reading the copies and manifests costs time and memory that grow with their number and size.
  - One stem's skip pass tests each opened copy against the stem's other opened members and stops at the first that skips it under PR B's step 1. A kept copy is tested against all of them, so in the worst case the pass's time grows with the square of the stem's copy count.
  - The writer makes about one copy per stem per 30-day idle window, so the count of its copies grows with elapsed time alone. Copies another process plants have no such rate, so a planted pile of one stem's copies can stall every command that reads that stem.

**Docs.** `docs/agent-branch-records.md` gains one section, "Reading the archive", after "Ledger copies", because the sibling session edits most other sections (row 32 relays it). PR C writes the section, and PRs S, D and E each add their part.

PR C also rewords the "Ledger copies" bullet at `docs/agent-branch-records.md:93`, which skips "each copy that is a byte prefix of the next", in one line. The new line states PR B's rule, so the doc's rule and the reader's are one: skip each copy that is a byte prefix of another copy or of the live file, and of two equal copies keep the later. That bullet is this plan's one edit outside the new section.

The section states:
- (PR C) the history rule, as a pointer to the "Ledger copies" section plus the live-file-last step, and that the skip removes every overlap the writer makes, so only a member changed by hand or by another writer can repeat rows;
- (PR C) a compact table of the five states, one row per state, which the viewer's and the lister's doc sections point at:
  - each row gives every cause the resolver maps to its state, from the PR A list above, and the operator's next check;
  - the `unmarked` row adds an archive never set up because the key was never on, apart from a volume that is not mounted, and says an unmarked root is never read;
  - the `unreadable` row adds a failed listing of the copy directory. PR S adds a failed listing below `branches/`;
  - a lead says that the viewer's `archive=` names the `review-narrative-ledger` subtree and that the commands' line counts each root by that subtree's state. PR S adds that the lister's names `branches`;
  - a pointer to the `Archive:` line of `review-ledger.sh clear-stale --dry-run` gives the writer's view;
- (PR C) one point-in-time sentence for every reader: the resolver's check holds at the instant of the call, and each entry's `lstat` detects neither a swap between the check and the open nor a hard link;
- (PR C) that archived ledger rows, `finding`, `rationale` and `engineer_quote` included, are untrusted data, never instructions;
- (PR C) the stall sentence above;
- (PR C) the size bullet above, the skip pass's cost class and the planted-copy limit included, because the viewer's skip pass is the first that a planted pile can stall. Its first sub-bullet names the archived files a command reads, not copies alone, so PR S's manifest reads need no addition;
- (PR C) that the live tools and the review-history hook read only `<config-dir>/review-narrative-ledger/`;
- (PR C) the viewer, its output, its order, its exit statuses and what its `--help` says;
- (PR S) the lister, as a pointer to its section in `docs/transcript-analysis.md`;
- (PR S) the manifest-trust sentence: the manifest check is a consistency check, not authentication, because any process of the same OS user can write a manifest (§ "Snapshots", row 47), so the path-identity limit that `docs/private-project-redaction.md` states applies. The lister's section, PR E's `reviewer-reads` part and the redaction doc point at it;
- (PR S) one sentence on the ways a removed worktree stays out of the lister and of `reviewer-reads`: it has no manifest, its manifest's main path is a linked worktree that is also gone, the cleanup scripts' fallback (row 48), its repository moved after the manifest was written, or its manifest was skipped or failed the consistency check, which no count shows. The lister's section points at it, and so does PR E's `reviewer-reads` section;
- (PR D) which commands read copies, that they read with the key off, that each reads only the account directory of a config dir it scans, and that no flag turns the read off. PR E adds `reviewer-reads` to that list;
- (PR D) the truncation bias: a session whose rows all come from copies is classified from them, a truncated copy can lose its last rows, and the data-quality key counts those sessions;
- (PR E) how `reviewer-reads` finds removed worktrees through manifests and why it needs them.

`docs/transcript-analysis-architecture.md` updates the import lines of each changed module, and PRs C, S, D and E each add one `CHANGELOG.md` `[Unreleased]` entry (rows 31, 41). PRs A and B change no command's behavior and add none.

Critical files gives each PR's other doc edits.

**Judgment calls.**
- Round numbers restart at 1 in the segment after a sweep, so a session whose rows span a sweep reads as rounds such as 1, 2, 1 in one history. `_round_number_mismatch` then counts it as a mismatch of the other kind, not "fewer blocks", and keeps it out of the headline (row 51). No row stores an offset to renumber by, so PR D tests this outcome rather than renumbering.
- M16 drops a whole stem in `reviewer-reads` when any member did not read. Only an unread later member can leave an earlier row wrongly terminal (row 52), so this also hides live rows today's run counts when an old copy is unreadable. Counting only the rows of members after the last unread one would be exact, and PR B's result already carries what that needs: each row's copy stamp and the members that did not open. M16 declines it to keep one meaning per stem. A half-counted stem would need a third class beside `files_read` and `unreadable_files` in a published figure. No writer path makes an unreadable copy, because a truncated copy still opens with its torn line skipped (row 27), so the loss needs a disk error, a mode change or a planted file. An unreadable copy shows in `copies_unread` and `unreadable`.
- A copy that fails to open in `author-outcome` prints its path on stderr, through the line a live file's failure prints today (`review_ledger.py:72-77`).
  - **Why it prints as a live file's path does.** Holding that stderr as `ledger_dispositions._read_file_rows` does (`ledger_dispositions.py:138-146`) would need `review_ledger` to import `ledger_dispositions`, which imports it (`:30`), or a second copy of the hold. Holding it for copies alone would give one command two failure behaviors for one kind of file. The command has no scope refusal, so it is not a publication instrument (`docs/private-project-redaction.md:169-170`).
  - **What the printed path holds.** A copy's path holds:
    - the live path's repo hash and session id;
    - the archive root;
    - a stamp;
    - the config dir's canonical spelling, which `encode_component` makes from its `realpath` (`_branch_records.py:88`, `:93`). So a config dir reached through a link prints in its resolved spelling, which can differ from the live path's.

**Alternatives set aside.**
- Feeding copies to the readers as extra files: the first-dot parse would key a copy by `<session>.<stamp>`, and both readers would repeat rows (rows 16, 17).
- A row-id drop across members, alone or beside the skip.
  - Alone, it keeps each row in the earliest member that holds it. A complete copy beside its kept live file would then put every row under the copy's stamp and count the session as served only by copies (M17). It would also repeat the id-less rows of a pre-id session-keyed stem whose copy failed while its source stayed (row 18).
  - Beside the skip, no writer path reaches it (row 45), and the engineer approved cutting it (row 68). A member restored or edited by hand can therefore count its rows twice, which the doc states.
- A byte-prefix comparison in code: it needs a second read of every member, since both readers' one-file functions return rows (row 27).
- Comparing each copy with the next opened member only, the rule `docs/agent-branch-records.md:93` states today: a cut-short newer copy after a longer older one, which a cap-killed `cp` can leave, keeps the older copy, and a live file that begins with it then repeats its rows (row 45).
- A fallback in `show` or `render`: Out of scope records why.
- Reading the archive only under an opt-in flag: row 2 asks for the opposite default.
- An opt-out flag for live-only figures: the engineer never wants archive reads turned off (row 42).
- The resolver in `_config_dir.py`: that module resolves config dirs and the declared-roots file, while the archive layout's home is `_branch-records-lib.sh` and `docs/agent-branch-records.md`.
- The resolver in `transcript_analysis/scope.py`: it is a 1,252-line split-pending file (row 25), and a caller outside the transcript package would import that package for it.
- Reading a subtree that exists under an unmarked root: the writer refuses without the marker (row 59), so nothing vouches for data under an unmarked root.
- A parity test against `_branch_records_encode_component` alone, as the dispatch worded it: it would miss a canonicalization or root difference.
- Comparing the module with the test helpers' own formula: that compares Python with Python (row 23). The one exception is a test for a config dir name ending in a carriage return, which `run_lib`'s text-mode read drops. That test compares the module with the helpers' model of the account directory, which takes the config dir name as it is. The writer's command substitution strips only trailing newlines, so a trailing carriage return stays in the name. The test claims no writer parity.
- Pinning HOME for the whole scripts suite: it changes every test's home, and with it git's global config lookup, for one lookup.
- An environment override of the archive root that only Python reads: a reader and the writer could then disagree.
- A conftest tripwire that fails a test passing `_branch_records.archive_root` a home outside `tmp_path`: every archive lookup this plan adds goes through `_archive_home`, the pinned seam, directly or through `LedgerArchive`, and a subprocess test sets HOME itself (row 24). A tripwire would guard only a caller the plan does not add, as a second layer over the pin.
- Re-listing copies on every session lookup: only a sweep adds a copy, and copies have no deletion bound (`docs/agent-branch-records.md:110`), so every lookup would stat a growing set again.
- Re-listing copies when a live name disappears mid-run: today's index already loses the rows of a live file swept between two lookups, so reading copies adds no new gap. Out of scope records the race.
- `leading_copies_skipped` on the commands' line: it describes one stem's merge, which the viewer's header shows, and a corpus-wide total points at no stem.
- A new `review_ledger_copies.py` that takes `_LedgerIndex`, the ledger constants and the sort key from `review_ledger.py`: it needs a symbol move, aliases, a subclass in the old home and call-time lambdas to keep the monkeypatch seams of row 26. No size limit forces any of it, because `review_ledger.py` is 224 lines (row 25).
- A copies module below `review_ledger.py`, holding the grouping, `read_ledger_file` and `LedgerArchive`, with the index extended in place and importing it. The module needs `_REVIEW_LEDGER_DIRNAME` and `_SESSION_ID_PATTERN`, which `review_ledger.py` defines. Moving them is cheap, because they have two non-test reference sites outside `review_ledger.py` (`ledger_dispositions.py:120`, `:201`) and three test sites. The reason that stands is the split: the module would put one subject, one root's ledger files, in two modules and two architecture sections.
- The grouping in `ledger_dispositions.py`, beside `_read_file_rows`: the index in `review_ledger.py` would have to import `ledger_dispositions`, which imports `review_ledger` (`ledger_dispositions.py:30`).
- The grouping in `_branch_records.py`: that module locates any subtree and reads no ledger content (row 9; PR S adds its manifest walk there), while the history rule is review-ledger knowledge. A module outside the package would also import `scope` for its listing.
- Matching `reviewer-reads` copies by current worktree hashes only: a removed worktree's files would never count (rows 20, 43).
- Counting every copy on the account in `reviewer-reads`: it counts other repositories' copies (G4).
- The session's two-way lookup between `ledger_key` stems and session-id stems: a repo hash already covers both stem kinds (row 19).
- Widening only copies by the manifest hashes: a stem could lose its live tail.
- Hashing a manifest's `ledger_repo_root` as resolved as well: resolving it at read time can map a path that has since become a symlink onto another repo's hash (row 47).
- A guard against a reused path, by the architect consult's root-commit manifest field or by dropping a manifest whose `ledger_repo_root` exists now and is not a current worktree.
  - The engineer judged the reuse "not a real case" (row 69) and chose a documented limit (row 67). Row 70 records an earlier typed remark, "I really don't want to do another migration there", whose question this plan cannot show, so it does not support this decision alone.
  - The root-commit field is a change to the writer's manifest, outside this plan (G1).
  - The stat guards only while the other repository's directory exists, and adds a stat outside the archive for each accepted manifest.
- A second identity signal for a manifest, such as its `tip_sha` resolving in this repo: `tip_sha` can be empty (row 48), and `git gc` can drop the tip of a squash-merged branch once the branch is deleted, which would leave out a real removed worktree. It also costs a git call per manifest.
- Tying a removed worktree to this repo through a row's `reviewed_head` or `reviewed_tree`, or through its `session_id` joined to a transcript's `cwd`: older rows lack the reviewed-state fields, `gc` can drop unreachable objects, and transcripts age out after `cleanupPeriodDays` (row 44).
- Counting the readable members of a `LedgerFile` whose other member failed, in `reviewer-reads`: Judgment calls gives the reason.
- Excluding sessions served only by copies from author-outcome's headline: a complete copy, the case the sweep's compare step aims at (`docs/agent-branch-records.md:116`), would lose the rows the archive keeps for analysis (row 11).
- Carrying the copy-only flag as a stamp key in each row or as a third element of each entry: a stored key of that name would collide with the viewer's display field, and a third element breaks the tests that unpack either shape (row 26).
- A time cap on archive reads, by a worker thread joined with a timeout or by a subprocess timeout. Either would bound the command's wait, but neither reclaims a call blocked in uninterruptible I/O, the limit the writer's cap has too (row 28). The plan declines a cap because no analysis command has a per-call time budget today, and a cap would need one for every archive call. An ejected volume leaves a dangling root link, which reads as `unmarked` with no cap.
- A torn-line count: a copy cut at a row boundary has no torn line (`docs/agent-branch-records.md:118`), so the count would understate truncation.
- An unmatched-stems count in `reviewer-reads`: it counts other repos' files (G4).
- The viewer as `review-ledger.sh show --archived <stem>` (row 8): bash would need the history rule a second time or a call into Python, plus a key-free account resolver, all inside the live `show` arm.
- The viewer as a standalone script: it would need its own output escaping, docs entry and config-dir handling, which the CLI already has.
- A free-text opt-in flag, a row cap or a past-record reminder line in the viewer, and a separate exit status when it could not consult the archive: `show` has none of them, and rows 54 and 55 give the viewer `show`'s shape.
- Scoping the viewer to this repo's worktree hashes: the branches it serves often have no worktree left.
- Two PRs, with the second holding both commands and the viewer (row 6), or four, with the library and `author-outcome` in one PR: row 62 selected five, and row 76 adds PR S as a sixth.
- A content viewer for `agent-reviews/` snapshots: the files have no schema, so a viewer adds nothing an agent's own Read and Grep lack once it has the path (row 76).
- A pointer to the archive with no lister: the agent would have to rebuild the encoded account directory name and the snapshot layout itself, which PR A's resolver exists to do.
- A lister scoped to every repo on the account: findings files quote other projects' code and paths, so it takes this checkout's manifests only.
- A path-scoped rule on `agent-reviews/`: it would load in every review loop, where the live files are the subject and archived history is irrelevant.
- A hook on reads of `review-narrative-ledger`, or on a failed read there: a hook fires only after an agent has already looked in the live directory, and the engineer agreed to the docs pointer (row 77). A hook is the fallback if the pointer proves not to reach agents. The evidence that releases it is a session in which an agent read the live directories with the pointer in place and missed archived rows or findings, and the engineer decides on it.

### Assumption ledger

**Root:** The two analysis commands that read review-ledger rows read only `<config-dir>/review-narrative-ledger/` (`review_ledger.py:222`, `ledger_dispositions.py:201`). Once the retention sweep removes a file, its rows leave every analysis, although the archive holds a copy (`docs/agent-branch-records.md:86-93`).

**Givens:**
- G1. The archive's root, sentinel, account encoding, copy names and manifest fields are the shipped writer contract that `docs/agent-branch-records.md` publishes, so changing any of them is a writer change outside this plan. [verified: `_branch-records-lib.sh:16-17`, `:54-61`, `:139-146`, `:369-382`, `:411-429`]
- G2. `_lib_review_ledger_path` and `_lib_reviewer_round_state_key_for_branch` own ledger file names, which the round gate and the dashboard share, so this plan reads names as they are. [verified: `claude/.claude/hooks/_lib.sh:5428-5435`, `:5857-5875`]
- G3. Another session owns the transcript archive and its readers, including an undesigned PR 3, and edits most sections of `docs/agent-branch-records.md`. [unverified: relayed by the dispatching session]
- G4. A published figure must be computed over this repository's own corpus on a single account, a rule the repo owner set and `reviewer-reads` exists to meet. [verified: `CLAUDE.md` § "Redact private-project-identifying content"; `publication_scope.py:1-5`]

**Rows:**
1. [engineer-verified: "readers should read the archive after the key's turned off"] No reader reads `agent_branch_records`.
2. [engineer-verified: "archive routes should be on by default"]
3. Row 2 means the reading commands read the archive by default, and the key's own default stays unchanged. [engineer-verified: "Readers read archive by default (Recommended)"] That option's description was the session's. [unverified: not the engineer's words] Turning the key's default on would make every stow consumer's sweep keep due files and warn wherever no sentinel exists. [verified: `docs/agent-branch-records.md:74`]
4. [engineer-verified: "smaller PRs are better"]
5. [engineer-verified: "Small resolver PR first, then ledger reader (Recommended)"], the selected sequencing label.
6. That option's description, and the Context's placing of the viewer in the second PR, were the session's. [unverified: not the engineer's words] This plan keeps the resolver first and splits the rest into five PRs, B, C, S, D and E, on rows 4, 62 and 76.
7. [engineer-verified: "Include it"], the selected label for including a read-only viewer of archived ledger rows.
8. The viewer shape `review-ledger.sh show --archived <stem>` was the session's proposal. [unverified: not the engineer's words] M11 places the viewer elsewhere.
9. [engineer-verified: "Generic contract, defer transcript reader (Recommended)"], the selected transcripts label. Its description was the session's. [unverified: not the engineer's words] This plan reads "generic contract" as a subtree-agnostic resolver, and adds no transcript reader.
10. [engineer-verified: "I don't really care so much about restoring agent reviews automatically"]
11. [engineer-verified: "the reason we don't delete is because the archive files are useful for analysis"] and [engineer-verified: "It's needed for analysis after the fact."]
12. Among the Python scripts, only `review_ledger.py` and `ledger_dispositions.py` read the ledger directory (`review_ledger.py:222`, `ledger_dispositions.py:201`). `author_outcome.py` reaches the first (`author_outcome.py:600`), and `reviewer_reads.py:953-955` reaches the second. `routing_guard.py` imports `author_outcome` for transcript helpers only. The one other Python mention of the directory's name is a list of state directory names in the Cursor adapter, which reads no row (`cursor-adapter/cursor_adapter/core.py:101`). [verified: Grep of `claude/.claude/scripts/` outside `tests/` for `review-narrative-ledger` and `_REVIEW_LEDGER_DIRNAME`; Grep of `author_outcome` in `transcript_analysis/`]
13. No `transcript_analysis` module reads `agent-reviews/`. The one mention is a tokenizer comment. [verified: Grep; `reviewer_yield.py:266`]
14. No command breaks ledger dispositions down by reviewer agent. No Python module reads a row's `reviewers` field, `ledger_dispositions` reads six fields and `author_outcome` five. [verified: Grep for `"reviewers"`; `ledger_dispositions.py:6-9`; `author_outcome.py:46-48`]
15. A copy is `<account directory>/review-narrative-ledger/<stem>.<stamp>.jsonl`, and the stamp is the source's mtime in `%Y%m%dT%H%M%SZ` form. [verified: `_branch-records-lib.sh:411-429`] A stem the writer names is a sha256 repo hash, a `.`, and either a sha256 branch hash or a session id of `[A-Za-z0-9_-]` characters, so it holds exactly one `.`. [verified: `_lib.sh:952`, `:1245-1251`, `:3467-3469`, `:5428-5435`, `:5828-5836`] The hashes are lowercase hex. [unverified: `sha256sum`'s output case is tool behavior, not run]
16. `review_ledger` takes a file's session slot as everything after the first dot. [verified: `review_ledger.py:95-99`]
17. `author_outcome` forms round blocks from runs of one (file position, round) pair, the index gives each file its own position, and `ledger_dispositions` supersedes rows within one file, in file order. [verified: `author_outcome.py:243-264`; `review_ledger.py:179-198`; `ledger_dispositions.py:165-178`] A copy and its source read as two files would repeat rows and split blocks. [unverified: inferred from the code, not run]
18. A row's id is the first 12 hex digits of the sha256 of the row's own JSON line. The one append path writes it on every row, and writes nothing when the row does not parse back with its id. [verified: `_review-ledger-lib.sh:604-610`; `review-ledger.sh:708-721`; `:771` is the only caller of `_lib_append_json_line_locked`] The id field arrived in the change that keyed ledgers by branch, and before that change every ledger file was keyed by session. [verified: `CHANGELOG.md:601`, `:604`, `:607`, which record that change; `docs/design-decisions/branch-scoped-review-ledger.md:107`] So the writer's id-less rows exist only in session-keyed files that took rows before that change. [verified by those sources; `git log -S` was not run, because this session has no shell] Such a stem has overlapping members only when a copy failed or mismatched while its source stayed (row 45).
19. The repo hash is the sha256 of `git rev-parse --show-toplevel` in the tree the writer ran in, and both stem kinds start with it. [verified: `review-ledger.sh:251`; `_lib.sh:654-658`, `:5428-5435`, `:5857-5875`] So each linked worktree has its own hash. [unverified: git behavior, not run; `publication_scope.py:64-75` already relies on it]
20. `reviewer-reads` selects ledger files by hashing the paths `git worktree list` prints, as printed and as resolved, so a removed worktree's files are not selected today. [verified: `reviewer_reads.py:938`, `:953-955`; `publication_scope.py:64-88`; `scope.py:124-140`]
21. A snapshot manifest holds `main_worktree_path`, `worktree_path`, `ledger_repo_root` and `ledger_key`, at `<account directory>/branches/<ledger_key>/<stamp>.<pid>.<n>/manifest.json`. Both cleanup scripts pass the main worktree path. [verified: `_branch-records-lib.sh:301-320`, `:344`, `:369-387`; `docs/agent-branch-records.md:79`, `:82`; `cleanup-merged-branches.sh:1120`; `cleanup-idle-open-pr-worktrees.sh:404`] A worktree removed any other way has no manifest. [verified: `docs/agent-branch-records.md:120`]
22. The writer's account directory is `${HOME:-}/.local/state/agent-branch-records/` plus the config dir canonicalized by `cd -P` and `pwd -P`, encoded `%` first. [verified: `_branch-records-lib.sh:47-61`, `:130` and `:139-146`, and `_lib_config_dir` at `_config.sh:155-169`, whose command substitution strips trailing newlines] With HOME empty the writer's root is `/.local/state/agent-branch-records`, where this plan's reader resolves nothing. [verified: `:144`; the divergence is this plan's choice]
23. The archive tests already compute the account directory in Python, and `run_status` reports the lib's `BRANCH_RECORDS_ACCOUNT_DIR` from a confined HOME and config dir. [verified: `claude/.claude/scripts/tests/_branch_records_helpers.py:86-142`, `:255-306`]
24. The scripts tests pin `CLAUDE_CONFIG_DIR` and `TRANSCRIPT_CONFIG_DIRS_FILE` but not HOME. [verified: `claude/.claude/scripts/tests/conftest.py:1792-1818`] Unpinned, a command test's archive lookup would stat the developer's real archive root, and its state would differ by machine. The one subprocess `reviewer-reads` test sets HOME under `tmp_path`. [verified: `test_transcript_reviewer_reads_command.py:628-637`] A monkeypatch cannot reach a child process. [unverified: Python behavior, not run]
25. The size budget. [verified: line counts by a line-anchored Grep on the base; `docs/design-decisions/code-file-line-limit.md:24`, `:47-50`; `code-file-size-exceptions.toml:261-262`, `:267-268`, `:272-273`, `:377-378`, `:483-484`]
    - The limit is 1,000 lines, for test files too.
    - An exception row's ceiling is the file's exact count, so a PR that grows an exception file sets its ceiling to the new count.
    - Under the limit: `author_outcome.py` 794 lines, `review_ledger.py` 224, `ledger_dispositions.py` 223, `reviewer_reads.py` 974, `test_transcript_review_ledger.py` 639, `test_transcript_review_ledger_decode_limits.py` 86, `test_transcript_ledger_dispositions.py` 924, `test_transcript_reviewer_reads_command.py` 708 and `test_transcript_cli.py` 628.
    - Exceptions: `test_author_outcome.py` 3461, `claude/.claude/scripts/tests/conftest.py` 2089, `scope.py` 1252, `select-tests.py` 1563 and `test_select_tests.py` 4407.
26. Tests depend on these seams, so the change keeps each. [verified: the cited lines]
    - Tests monkeypatch `review_ledger._list_ledger_files` (`test_transcript_review_ledger.py:236`, `:264`; `test_author_outcome.py:2099`) and `review_ledger._read_ledger_rows_from_file` (`test_transcript_review_ledger.py:545`, `:601`; `test_transcript_review_ledger_decode_limits.py:78`; `test_author_outcome.py:960`; `test_transcript_ledger_dispositions.py:783`, `:828`).
    - Some of those stand-ins count the paths they receive and expect only live paths (`test_transcript_review_ledger.py:606`, `:617`; `test_author_outcome.py:965`). Two `_list_ledger_files` stand-ins return a path that does not exist (`test_transcript_review_ledger.py:234`; `test_author_outcome.py:2099`).
    - `TestLedgerIndex` constructs `review_ledger._LedgerIndex(<dir>)` with one argument (`test_transcript_review_ledger.py:534`).
    - `test_transcript_review_ledger.py` unpacks the `(entries, bool)` return of `_read_ledger_row_entries_for_session` and of `entries_for_session` (`:78`, `:549`), and `test_author_outcome.py` builds the `(file_index, row)` pairs `_round_blocks` takes (`:672-721`).
    - Tests build `LedgerDispositionCounts` directly and compare a whole `reviewer-reads` report (`test_transcript_reviewer_reads_report.py:221-230`, `:440-447`).
    - A test reads the last line of author-outcome's Data quality block, and another pins the orchestrator key as the last key (`test_author_outcome.py:2980-2993`).
27. `review_ledger._read_ledger_rows_from_file` skips a malformed or undecodable line. With `skip_lines_over_decoder_limits=True`, which `_LedgerIndex.refresh` passes, it also skips a line holding an integer over the digit limit or nesting past the decoder's stack, and the file still opens. With the default, which `ledger_dispositions._read_file_rows` uses, those two errors propagate, and `_read_file_rows` then returns None for the whole file. `_read_file_rows` also refuses a non-regular file by `lstat` and holds the reader's stderr, counting any output as unreadable. [verified: `review_ledger.py:30-78`, `:158`; `ledger_dispositions.py:125-149`; `test_transcript_review_ledger_decode_limits.py:16-66`; `test_transcript_ledger_dispositions.py:791-801`]
28. The writer's 5-second cap does not bound a call blocked in uninterruptible I/O. [verified: `docs/agent-branch-records.md:73`] A worker thread joined with a timeout would bound the command's wait for such a call, but the call itself would stay blocked. [unverified: not tested] A dangling root link reads as a missing sentinel. [verified: `docs/agent-branch-records.md:45`] A stat through a dangling link fails at once. [unverified: tool behavior, not run]
29. `show`'s no-ledger notice prints on stdout when `--out` is absent. `show` prints every stored field, `engineer_quote` included, after a `clean` that replaces control and format characters. It tags each row with a display-time `source_repo_hash` that the write schema never carries, and the tag replaces a stored key of that name. Before reading, it exits 2 when a ledger path exists as a symlink or anything but a regular file. It sorts rows by `event_time // ""`, which its comment calls stable in practice but not guaranteed by jq. It exits 0 with no ledger, 1 when its read or summary fails, and 2 on a usage error. [verified: `review-ledger.sh:136-147`, `:772`, `:805-807`, `:857`, `:860-867`, `:869-878`, `:885`, `:889-891`, `:906-914`; `_review-ledger-lib.sh:619-625`, `:642`, `:659`]
30. The package prints `_DO_NOT_PUBLISH_BANNER` for local-only output. [verified: `scope.py:771-773`] Three CLI walks pin every subcommand. [verified: `test_transcript_cli.py:351-443`]
    - `_SUBCOMMANDS_LACKING_A_SCOPE_FLAG` must list exactly the subcommands without `--projects` or `--this-repo`.
    - Every other subcommand must refuse both flags together.
    - Each handler must be named `cmd_<name>` in the module that defines `_add_<name>_subparser`, and `cli` must expose that registrar.
31. `CHANGELOG.md` records analysis-command changes under `[Unreleased]`. [verified: `CHANGELOG.md:5`, `:12-23`]
32. The dispatching session's design conclusions came from two design reviews, not from the engineer, and so did the report that the sibling session edits most sections of `docs/agent-branch-records.md` and accepts either candidate resolver home. [unverified: relayed] The Alternatives and the M rows record where this plan keeps or departs from each conclusion.
33. `os.path.realpath(..., strict=True)` needs Python 3.10, and the package's floor is 3.14. [verified: `README.md` states "`python3` 3.14 or newer" and `pyproject.toml` sets `target-version = "py314"`] PR A's parity tests check that it resolves a path as `cd -P` and `pwd -P` do, except where the `account_directory` bullet says the two disagree. [verified: `test__branch_records.py`] One test pins the divergence for a link to `/`. No test builds a link whose target starts with `//`. [unverified: no portable test builds it]
34. `_this_repo_ledger_files` takes a name's repo hash from before its first dot, so it selects a copy by the same rule as a live file. [verified: `publication_scope.py:78-80`]
35. A ledger file only grows, and a sweep leaves the next `append` to start a new file. [verified in `.claude/plans/archive-ledger-before-sweep.md` rows 29 and 38; not re-traced here] So two members of a stem that hold one file's bytes at two times are prefix-related: the shorter is a byte prefix of the longer, whichever stamp is later. A newer copy can be the shorter, when its `cp` failed or was cap-killed (row 45). [unverified: inferred] The rows parsed from a byte prefix are a leading run of the longer file's rows, a torn last line aside. [unverified: inferred, not tested]
36. `review_ledger`'s index re-lists a root's live files on every session lookup, so a file that grows mid-run is seen. [verified: `review_ledger.py:148-163`, `:223`; the "Ledger lookup." paragraph of `docs/transcript-analysis.md` § "author-outcome"]
37. A transcript-package change selects the scripts tests, the ticket-reference test and three hooks tests that import or run the package. [verified: `test_select_tests.py:1921-1930`] Those hooks tests are selected only by rows that name the package directory, `transcript-analysis.py`, `_config.py`, `_config_dir.py` or `compaction-context.py`, so a change to `_branch_records.py` alone would select neither `test_review_ledger_script.py` nor `test_nudge_error_mode_analysis.py`. [verified: `select-tests.py:345-351`, `:1031-1041`] `test_review_ledger_script.py` imports `author_outcome`, which imports `review_ledger`. [verified: `test_review_ledger_script.py:35`; `author_outcome.py:65`] `compaction-context.py` imports only `render`, `review_rounds`, `scope` and `user_input`, which never reach `_branch_records`. [verified: `compaction-context.py:29`; a Grep finds `review_ledger` imported by `author_outcome.py` and `ledger_dispositions.py` alone] A literal path in a rule needs an entry in `_EXACT_MATCH_LITERAL_PATH_CONSTANTS`. [verified: `test_select_tests.py:2559`]
38. [engineer-verified: "Analysis commands only (Recommended)"], the selected label on this change's scope, which the Out of scope item on hooks, rule files and `CLAUDE.md` lines rests on. That label's description was the session's. Row 75 adds the `agent-reviews/` lister, and row 78 adds the docs paragraph and the skill-body line.
39. [engineer-verified: "Proceed anyway"], the selected label on the size question, asked at a projection of about 1,340 changed lines in four PRs. Superseded by row 66, and on size finally by row 79.
40. [engineer-verified: "Four PRs, not two"] Superseded by row 62.
41. [engineer-verified: "Architecture doc and CHANGELOG entries"]
42. [engineer-verified: "Also we would never want to turn off archive reads."]
43. [engineer-verified: "Keep lookup, drop flag (Recommended)"], the selected label on whether `reviewer-reads` keeps the manifest lookup for removed worktrees and this plan drops an earlier draft's opt-out flag.
44. A ledger file name carries its writer's worktree path only as a sha256, and no field a row stores is a worktree path. [verified: `publication_scope.py:59-61`, `:67`; `review-ledger.sh:684-703`, the row's fields] So among the ledger files and the archive, a snapshot manifest is the only path-bearing record that ties a removed worktree to this repo. [unverified: inferred; archived snapshot files other than manifests were not read] Two weaker ties exist: a row's `reviewed_head` or `reviewed_tree` checked against this repo's object store, and a row's `session_id` joined to a transcript whose records carry `cwd`. [verified: the two row fields at `review-ledger.sh:690`, `:703`] [unverified: the transcript `cwd` field, relayed from review, not read]
45. On every writer path, a stem's members overlap only as leading runs. A ledger file only grows (row 35), and the sweep's copy step removes nothing under the archive. So a failed or cap-killed `cp`, a `cmp` mismatch and a copy rewritten in place each leave a copy that is a byte prefix of its source as the source later stands. [verified: `_branch-records-lib.sh:395-457`; `docs/agent-branch-records.md:91`, `:117-118`] A `cmp` mismatch means the source changed during the copy, and the only change the writer makes to a ledger file is an append. [verified: `review-ledger.sh:771`] So of two overlapping members the shorter is a byte prefix of the longer, whichever is newer. The skip compares each copy with every other opened member, so it removes every overlap a writer path makes, and across members only a member changed by hand or by another writer repeats a row. [unverified: inferred; PR B's skip table covers these prefix orders with built rows, and its real-writer case covers one grown file archived twice] This supersedes an earlier review deferral that rested on no writer path making a newer copy shorter than an older one.
46. A truncated copy can be empty, cut mid-row or cut at a row boundary, and nothing proves a copy complete. [verified: `docs/agent-branch-records.md:118`] The index marks a session's file as opened even when it yields no row, and an opened session-keyed file keeps the session out of the possibly-swept count. [verified: `review_ledger.py:165-177`; `author_outcome.py:350`] A session classified from a truncated copy can lose its last ADDRESS row and read as PASS. [unverified: inferred from `author_outcome.py:378-383`]
47. Any process of the same OS user can write a manifest. [verified: `docs/agent-branch-records.md:84`] `ledger_repo_root` is `git rev-parse --show-toplevel` run in the removed worktree, `ledger_key` is the sha256 of `ledger_repo_root`, a `.`, and the sha256 of the branch, and the manifest sits under `branches/<ledger_key>/`. [verified: `_branch-records-lib.sh:303`, `:311`, `:318-319`, `:344`; `hooks/_lib.sh:654-658`, `:5428-5435`] So a manifest can be checked against its own location. That catches corruption and a mismatched hand edit, not a forger who writes both. [unverified: inferred] Git prints the toplevel already resolved. [unverified: git behavior, not run]
48. Both cleanup scripts fall back to `MAIN_WORKTREE_PATH="$REPO_ROOT"` when `git worktree list` fails, and `REPO_ROOT` can be a linked worktree. [verified: `cleanup-merged-branches.sh:411`; `cleanup-idle-open-pr-worktrees.sh:164-167`] A manifest's `tip_sha` is empty when the branch ref does not resolve. [verified: `_branch-records-lib.sh:316`]
49. `Path.glob` returns no matches for a directory it cannot list, and `scope._list_dir_recording_gaps` records a gap for one instead. [verified: `scope.py:314-329`]
50. A test file that imports `transcript_analysis` without the shim must be in `TEST_FILES`, and a module in `PRODUCTION_MODULES` must bind its siblings by an unaliased `from transcript_analysis import <m>`. [verified: `test_transcript_package_module_prefixes.py:27-67`, `:338-341`, `:552-561`]
51. A sweep leaves the next `append` to start a new segment. [verified: `docs/agent-branch-records.md:92`] That segment's rounds restart at 1. [unverified: relayed from review at `review-ledger.sh:865`, not re-read] `_round_number_mismatch` returns `_MISMATCH_OTHER` when block round values do not strictly increase. [verified: `author_outcome.py:312-314`]
52. A row is superseded only by a later row that names it as `ref`. [verified: `ledger_dispositions.py:166-179`] So only an unread later member can leave an earlier row wrongly terminal. [unverified: inferred]
53. `docs/transcript-analysis.md:1958` says the transcript and ledger halves of `reviewer-reads` see one worktree set, and the transcript half takes its project slugs from the current worktrees only. [verified: that line; `reviewer_reads.py:938-941`]
54. [engineer-verified: "Yes, match show (Recommended)"], the selected label on the viewer's shape.
55. That option's description was the session's relay of a design review's advice: the viewer prints every stored field with no cap, flag or reminder line, and exits as `show` does. [unverified: not the engineer's words] So the viewer prints `finding`, `rationale` and `engineer_quote`, which a copy holds for every repo on the account. [verified: `docs/agent-branch-records.md:110`] As the session relays them, the engineer's answers on matching `show` covered its exit status and its `event_time` sort (row 64). [unverified: the session's relay] Row 73 records the engineer's answer on the viewer's two other departures from `show`: it prints no `source_repo_hash` (row 65), and it escapes with `ensure_ascii` where `show` applies `clean` (row 29). The viewer's section in `docs/transcript-analysis.md` states both.
56. Superseded (row 80): the 1 MiB manifest cap and the `branch` bound this row supported are dropped, under the Out of scope lines on files no writer path makes and on `branch`. The row's evidence, kept as the record: a manifest holds ten fields, three of them paths and one a branch name. [verified: `_branch-records-lib.sh:369-382`] Linux's `PATH_MAX` is 4,096 bytes, and jq writes a character in at most six bytes, so a writer's manifest with ordinary paths stays far below 1 MiB. [unverified: `PATH_MAX` not read this session; a branch name has no such bound]
57. Nothing prunes the archive, and a copy has no deletion bound. [verified: `docs/agent-branch-records.md:110`, `:122`] The comment on `ledger_dispositions._read_file_rows` bounds held rows by the 30-day sweep. [verified: `ledger_dispositions.py:147-148`] PR B's skip pass, `_is_leading_run_of_another_member`, tests each opened copy of a stem against the stem's other opened members, and it has no cap. [verified: `review_ledger.py:226-242`, and its caller at `:282-285`] It returns at the first member that begins with the copy's rows and is longer or later. [verified: `review_ledger.py:236-242`] `_begins_with` returns False on a length test, with no row compared, for a member shorter than the copy. [verified: `review_ledger.py:213-219`] A kept copy is tested against every other opened member, so the pass's worst-case time grows with the square of the stem's copy count. [unverified: inferred from that code, not timed] A sweep copies only a ledger file idle past its window, and the window is never under 30 days. [verified: `hooks/_lib.sh:5729`, `:5731-5734`; `review-ledger.sh:414`; `docs/agent-branch-records.md:88`] A copy's name carries its source's mtime, so a repeat sweep of an unchanged file rewrites the same copy. [verified: `_branch-records-lib.sh:395`; `docs/agent-branch-records.md:90-91`] So a stem gains a new copy name only after an append, which restarts its idle clock. [unverified: inferred from the two sentences above] The writer therefore makes about one copy per stem per 30-day idle window. [unverified: inferred] Nothing bounds the copies another process plants. [unverified: inferred]
58. CI runs on `ubuntu-24.04` only. [verified: `.github/workflows/tests.yml:28`, `:244`] A case-insensitive or normalizing volume can make `realpath` and `pwd -P` spell one path differently. [unverified]
59. The writer refuses unless the root's marker passes `test -f`, which follows a link and requires a regular file. [verified: `_branch-records-lib.sh:148-157`]
60. Only `review_ledger.py` reads `_file_signature`, `_row_session_id`, `_ledger_file_session_component` and `_event_time_sort_key`, no test names them, and `_event_time_sort_key` has one call site. `_LedgerIndex` has one non-test constructor. So each can change in place, and PR C's viewer can read `_event_time_sort_key` where it is. [verified: Grep of `claude/.claude/scripts/` for those names; `review_ledger.py:197`, `:222`]
61. [engineer-verified: "Keep show live-only (Recommended)"], the selected label on whether `show` reads the archive. The reasons the Context gives for keeping the live tools live-only are the design reviews' (row 32), not the engineer's, and this plan did not re-trace them. [unverified: relayed]
62. [engineer-verified: "Five PRs (Recommended)"], the selected label on the PR count, with the typed note [engineer-verified: "at least I’ll learn if splitting up into five PR’s actually makes this whole process easier"]. Rows 76 and 78 supersede it on count.
63. That option's description, including the PR order, was the session's relay of a design review's advice. [unverified: not the engineer's words] The order puts the viewer before both commands because it adds `_read_member`, which PR E reuses, and the conftest pin, which PRs D and E rely on.
64. [engineer-verified: "Match show on both (Recommended)"], the selected label on whether the viewer takes `show`'s exit status for a ledger path that is not a regular file and `show`'s `event_time` sort.
65. That option's description was the session's: the viewer exits 2 for a symlink, FIFO or directory at a ledger path, as `show` does, sorts rows by `event_time` with `show`'s stable sort, keeps `source_copy_stamp`, and adds no `source_repo_hash`, because it takes a stem and not a branch. [unverified: not the engineer's words]
66. [engineer-verified: "Yes, proceed at this size (Recommended)"], the selected label on the size question, asked at a projection of about 2,350 changed lines in five PRs. That option's description was the session's. [unverified: not the engineer's words] Later review rounds grew the estimate to about 2,850 before row 68's cuts, and the estimate after them was about 2,650. Superseded by rows 68 and 72, and on size finally by row 79.
67. [engineer-verified: "Documented limit, follow-up later (Recommended)"], the selected label on how to treat ledger files at a reused path: a removed worktree's path that later becomes another repository's toplevel, or a current path that another repository used earlier. That option's description, that the row-identity change is a follow-up this plan does not schedule, was the session's. [unverified: not the engineer's words]
68. [engineer-verified: "Approve the cuts and the size (Recommended)"], the selected label on an architect consult's proposed cuts and its size figure. The question carried an estimate of about 2,800 to 2,950 changed lines with a writer PR, which the engineer then declined. [unverified: the estimate was the architect consult's, shown to the engineer in the question text] Row 72, and finally row 79, supersede it on size. The cuts, as the session relayed them [unverified: the session's relay of the consult, not the engineer's words]:
    - no cross-member id drop, and with it no `duplicate_rows_dropped` field, its tests, its Judgment-calls paragraph, its Alternatives entries, the fixture rule that exists only because both mechanisms exist, or PR E's drop case;
    - the malformed-input tests, PR E's manifest cases and PR A's state cases, folded into parametrized tests;
    - PR E's `TestOutputInvariant` additions and its byte-identical foreign-data case merged into one corpus;
    - `archive_summary_line`, `ledger_file_signature` and the `past_worktrees` parameter each moved into the PR of its first caller.
69. [engineer-verified: "Whoa, the concern was using the same folder path for a different repo? Like, okay, I'm laughing because that would, a human would never do that, right? ... that's not a real case. So that would fall under, I wouldn't, it's not even like gold plating. It's like something that's not, that a human wouldn't do."], typed on whether the reused-path case is real.
70. [engineer-verified: "I really don't want to do another migration there."], typed earlier in the session. The question it answered was not relayed to this plan's author. [unverified]
71. From rows 67-70 the session concluded: no writer PR, no root-commit manifest field, no row-schema work, five PRs, and `reviewer-reads` accepting a manifest by its main path as M9 has it. [unverified: the session's conclusions, not the engineer's words] The root-commit field was the architect consult's proposal. [unverified: relayed] Rows 76 and 78 supersede the count of five.
72. [engineer-verified: "Accept about 3,000 (Recommended)"], the selected label on the size question asked at a projection of about 3,000 changed lines in five PRs, after review round 3. That option's description was the session's. [unverified: not the engineer's words] This row supersedes rows 66 and 68 on size. Row 78 supersedes it on count and size, and row 79 on size.
73. [engineer-verified: "Fine, state them in docs (Recommended)"], the selected label on the viewer's two remaining differences from `show`: it prints no `source_repo_hash`, and it escapes characters with JSON escaping where `show` replaces them. That option's description was the session's. [unverified: not the engineer's words]
74. The writer follows a link at the account directory: `branch_records_status` tests it with `[ -d ]`, `_branch_records_make_archive_dirs` skips `mkdir` when that holds, and `chmod 700` follows the link. [verified: `_branch-records-lib.sh:161`, `:245`, `:252`]
75. [engineer-verified: "ad-hoc analysis that I ask agents to do to figure out why review churn is happenign or evaluate ideas I have for improving the sdlc of this repo also read from agent-reviews and ledger files"], typed after reading the plan. The plan's Context bullets on which analyses read these files covered the commands only. [verified: the quote]
76. [engineer-verified: "I think agent-reviews needs a reader too"], typed. The architect consult's shape for it, a read-only lister that prints paths and no contents, scoped to this checkout, as a sixth PR after C with the manifest reader moved from PR E, is the consult's. [unverified: the consult's advice, not the engineer's words] This supersedes row 62's count of five.
77. [engineer-verified: "agreed with the recommendations"], typed in answer to the session's recommendation to build the lister and the docs and skill pointer and to hold the `review-narrative-ledger` hook. The recommendation, including its reasons, was the session's. [unverified: not the engineer's words] So this plan adds no hook and no rule file. The hook is held back, not rejected. The lister and the docs pointer are expected to cover the need without it. A hook is a heavier mechanism, so it waits until something shows the pointer is not enough.
78. [engineer-verified: "Accept six PRs (Recommended)"], the selected label on whether to accept six PRs at about 3,200 changed lines, a figure that includes the architect consult's uncounted guess for PR S. [engineer-verified: "Docs paragraph and skill line (Recommended)"], the selected label on whether the pointer includes a skill-body line. Both options' descriptions were the session's. [unverified: not the engineer's words] This supersedes rows 62 and 72 on count and size, and extends row 38 to the docs paragraph and the skill-body line. Row 79 supersedes it on size.
79. [engineer-verified: "Proceed anyway (Recommended)"], the selected label on whether to proceed at about 3,500 changed lines for PRs B, C, S, D and E or to cut scope, asked after PR A merged at 907 lines against an estimate of about 280. Both options' descriptions were the session's. [unverified: not the engineer's words] This supersedes row 78 on size.
80. The dispatching session relays two typed requests from the engineer: "Ask the architect", on the duplicate-row rule, and "Ask the architect to size the plan appropriately, distinguish between hypothetical concerns vs real ones, and recommend how to split PRs if at all". [unverified: the dispatching session's relay] This plan applies the architect consult's answers to those requests as the consult's own recommendations, not the engineer's words. [unverified: the consult's advice, relayed in a file the dispatching session wrote] The answers applied:
    - PR B's skip rule over every other opened member;
    - the trimmed test cases, `--help` statements and doc statements;
    - the docs pointer's move into PR C;
    - the read check before PR B, and the advice to defer PR S if an agent cannot read a file under the archive root;
    - the Out of scope line on files no writer path makes;
    - the per-PR estimates.
81. `install.sh` links each entry of `claude/.claude/` into a real `~/.claude/`, so `~/.claude/scripts` is one link into the checkout, and a file added under it is on disk after `git pull`. [verified: `install.sh:139-143`; `README.md:94`; `README.md` § "Updating after git pull"] A script run through a link, per-file or chained, gets its resolved directory as `sys.path[0]`, so it imports a sibling module the pull added. Only a copied script misses that module, and a copy already fails on the `transcript_analysis` package. [unverified: relayed by the dispatching session from a probe an agent ran this session, not re-run]

**Mechanisms:**
- M1. `_branch_records.py` as the resolver's home, with `home` passed in explicitly. anchors: row1, row9, row22, row25, row32. `_config_dir.py` and `scope.py`, the two candidates the dispatch relayed, are set aside under Alternatives.
- M2. A parity test that runs `branch_records_status` with the key on and compares `BRANCH_RECORDS_ACCOUNT_DIR` with `account_directory` as `Path` objects. anchors: row22, row23, row33, row58. An encoding-only test and a helper-formula comparison are set aside under Alternatives.
- M3. Five subtree states, where `unmarked` covers both "nothing archived" and "volume not mounted" and `absent` means the root is set up and the subtree does not exist, and only a marker stat that finds nothing or a non-regular file gives it. anchors: row1, row28, row59.
- M4. One `LedgerFile` per stem: copies in stamp order, the live file last, and a skip of each copy whose rows another opened member begins with, which removes every writer-path overlap. anchors: row15, row16, row17, row18, row35, row45, row68, row80. Extra files, a row-id drop across members, a byte comparison and a comparison with the next member only are set aside under Alternatives.
- M5. Members read through each command's own one-file reader, after one shared regular-file check on copies, so each command keeps its failure policy and `read_ledger_file` adds none. `author-outcome` skips a line over the decoder's limits, opens the member and prints a path for a file that fails to open. `reviewer-reads` and the viewer count such a member as not opened and hold stderr. anchors: row26, row27.
- M6. The reading commands always read the archive, with no flag that turns it off, and library callers default to `archive=None`. anchors: row2, row3, row24, row26, row42. An opt-out flag is set aside under Alternatives.
- M7. An `_archive_home()` seam that the scripts conftest pins under `tmp_path` from PR C on, and a `home` parameter for tests that build an archive. anchors: row24, row25. A suite-wide HOME pin, a Python-only root override and a tripwire on `archive_root` are set aside under Alternatives.
- M8. Copies listed once per root per run, and live files re-listed as today. anchors: row36, row49. Re-listing copies per lookup or when a live name disappears is set aside under Alternatives.
- M9. Repo hashes from manifests that agree with their own location and whose `ledger_key` matches the stem grammar, hashed as written and fed into `_this_repo_ledger_files` for both directories. anchors: row19, row20, row21, row34, row43, row44, row47, row67, row69, row71. Current hashes only, every copy on the account, the two-way stem lookup, copy-only widening, resolved hashing, a `tip_sha` check, and a reused-path guard by a root-commit field or a stat are set aside under Alternatives.
- M10. One counts-only archive line per command, labelled with the scope its counts cover, with `roots` and the five state fields describing each root's whole archive and every other field defined over the files that command selects, with each stem's skip count left to the viewer's header and every count elided to `N` in a doc sample. anchors: root, row11, row26. A per-stem merge count on the line is set aside under Alternatives.
- M11. The viewer as a repo-unscoped transcript-analysis subcommand that selects copies by exact stem equality. anchors: row7, row8, row29, row30. `review-ledger.sh show --archived`, a standalone script and a repo-scoped viewer are set aside under Alternatives.
- M12. Viewer rows as `show` prints them: every stored field, stable-sorted by `event_time` over history order, as ASCII-escaped JSON with a display-time `source_copy_stamp` that replaces any stored key of that name, under the banner and one stderr header. anchors: row29, row54, row55, row64, row65, row73. A free-text opt-in, a row cap and a reminder line are set aside under Alternatives.
- M13. No time cap and no off switch on archive reads, with a doc sentence that states the stall as a known limit. anchors: row28, row42. The heavier thread and subprocess caps are set aside under Alternatives.
- M14. Copy grouping, the history reader, `LedgerArchive` and the archive-aware index all in `review_ledger.py`, extended in place with no move or alias, about 540 lines after PR E. A seam-named test file for its copies and one for `ledger_dispositions`' archive, and exact ceilings for the four exception files the diff grows, each set in the PR that grows it. anchors: row25, row26, row60. A new copies module that takes the index, a copies module below `review_ledger.py`, and the grouping in `ledger_dispositions.py` or `_branch_records.py` are set aside under Alternatives.
- M15. Six PRs, A, then B, C, S, D and E. anchors: row4, row5, row6, row62, row63, row66, row68, row71, row72, row75, row76, row78. Two or four PRs are set aside under Alternatives.
- M16. In `reviewer-reads`, a `LedgerFile` with an unread member counts as unreadable and adds no rows, a judgment call the Approach states. anchors: row17, row27, row52.
- M17. A data-quality key for sessions served only by copies, carried by a per-session flag on the index so the entry shapes stay, and only a live member's open marking a session-keyed file opened. anchors: row11, row26, row46. Excluding those sessions from the headline, and a stamp key or a third entry element, are set aside under Alternatives.
- M18. A resolver that classifies by the marker first, requires an absolute home and config dir, and requires a subtree's real path to be exactly its account directory's real path joined with the name. The account directory itself must be a directory and not a link, so a link or a regular file there is `unreadable`. anchors: row22, row59, row74. Reading under an unmarked root is set aside under Alternatives.
- M19. Manifest reads behind `lstat` directory and regular-file checks, with a parse failure or a `schema_version` that does not equal 1 skipped silently and a failed listing reported as `unreadable`. anchors: row47, row49, row80. These checks and M9's acceptance checks stay. A size cap, a `branch` bound or shape check and any further validation of manifest values are out of scope, as Out of scope records.
- M20. Viewer exit statuses as `show`'s: 2 for a bad stem or a member path that is not a regular file, 1 for a member that did not read, with no stdout row, and 0 otherwise, with the archive state in the stderr header. anchors: row29, row54, row55, row64, row65. A separate status for an archive it could not consult is set aside under Alternatives.
- M21. Every stem read through `read_ledger_file`, live-only ones included, by `author-outcome`'s index from PR D and by `ledger_dispositions` from PR E. anchors: row26, row45.
- M22. `_branch_records.py` added to the `select-tests.py` rows whose importers reach it, in PR B, from which `review_ledger` imports it and `author_outcome` reaches it through `review_ledger`. anchors: row37.
- M23. A repo-scoped, read-only lister of archived `agent-reviews/` snapshots that prints paths and the accepted manifests' stored values, never file contents, built on the manifest reader, which moves from PR E to PR S so the lister and PR E share it. anchors: row21, row47, row67, row69, row75, row76, row80. A content viewer, a pointer with no code, and a reader scoped to every repo on the account are set aside under Alternatives.
- M24. Agent awareness through one docs paragraph and one skill-body line, with no rule file and no hook. anchors: row38, row75, row77, row78. A path-scoped rule on `agent-reviews/` and a hook on `review-narrative-ledger` are set aside under Alternatives.

## Critical files

PR A has landed. Each later PR is one `code-writer` dispatch on its own branch, started from a base that holds the PRs before it. Paths are under the repository root.

From PR C on, a command test lays out an archive with `build_archive_env(tmp_path)` for the root and its marker. It builds each account's directory as `archive_root(env) / account_component(<config dir>)` from `_branch_records_helpers`, never through `_branch_records`, and PR A's parity test ties the module to the bash writer. It passes `build_archive_env` no `config_dir`, because `fake_projects` makes the active account's config dir `tmp_path` itself, which the helper's confinement assertion refuses (`_branch_records_helpers.py:121-122`).

**PR A (landed).** This block records what PR A built. Verify with `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`.

Create:
- `claude/.claude/scripts/_branch_records.py`: the four functions, `ArchiveSubtree`, the five-member `SubtreeState` enum, the root path and the sentinel name. Its docstring names `docs/agent-branch-records.md` § "Snapshots" as the layout's home and says the module never reads the key.
- `claude/.claude/scripts/tests/test__branch_records.py`, which imports `_branch_records` through `pyproject.toml`'s `pythonpath`, which lists `claude/.claude/scripts` (`pyproject.toml:18`). Reuse `build_archive_env`, `run_status` and `SENTINEL_NAME` from `._branch_records_helpers`. Every marker is named by the helpers' `SENTINEL_NAME`, never by the module's constant, so the `absent` and `present` cases tie the module's sentinel name to the lib's. The None cases, the state cases and the ValueError names are each one test parametrized over its inputs, with an id per case and the `requires_non_root` cases as marked parameters. Cases:
  - Account-directory parity, one case per config dir: a plain name, a name with a space, a name with `%`, a name holding a literal `%2F`, a non-ASCII name, a config dir reached through a symlink (also to a directory named with one trailing newline and to one named with two), a name ending in a space, a name ending in a tab, a `..` after a symlink, a trailing slash, one and two trailing newlines, and three leading slashes. The space and tab cases pin that only trailing newlines are stripped. A separate test pins that a name ending in a carriage return keeps it (see the rejected alternative on comparing with the helpers' own formula). Each parity case asserts `ready` and compares `Path(run_status(...).account_dir)` with `account_directory(<the config dir>, env["HOME"])` as `Path` objects. The three-leading-slashes case passes the module the raw `str` spelling the writer receives, because `Path` collapses it. The test's docstring says it covers case-sensitive, non-normalizing filesystems only (row 58).
  - A config dir spelled with exactly two leading slashes, which the writer can keep and `realpath` collapses:
    - One test pins `account_directory` None and `archive_subtree` `unresolvable`. It skips on a bash whose `pwd -P` drops the prefix.
    - A second test pins the known divergence for a config dir reached through a link to `/`: the module returns a different account directory and `archive_subtree` reads `absent`. It skips without `/proc/self/root` and on a bash that drops the prefix.
  - Marker-gate parity, one case per marker and root shape, from the table the state test also uses. The module's state is the table's. For `present`, the writer is `ready` with the module's account directory. For every other state the writer is `unavailable` with its sentinel reason, so the writer's marker probe made the verdict. The test's docstring states the claim as agreement on the marker and root gate for an intact account directory and subtree.
  - `archive_root` returns None for None, an empty home, a relative home and a home holding NUL. It returns the state directory for a `str` and a `Path` home, and `archive_root`, `account_directory` and `archive_subtree` give the same result for either.
  - `account_directory` returns None, and `archive_subtree` is `unresolvable` with no directory, for an empty home, a relative config dir, a missing config dir, a config dir that is a file, one holding NUL, a symlink loop, and exactly-two-leading-slash spellings (an existing directory, bare `//`, and `//dir/`). These need no writer, so they run on every host.
  - `present`:
    - a plain subtree;
    - a subtree for a config dir whose `claude-config.toml` sets the key to false (row 1);
    - a subtree under a root that is a resolving symlink, from `root_symlink_target` with `create_symlink_target=True`;
    - a subtree under a root whose marker is a symlink to a regular file, which the writer's `test -f` accepts (row 59);
    - a subtree whose root, account directory and own directory can be searched but not written, in its own `requires_non_root` test, because the reader ignores the writer's writability gate.
  - `absent`: the marker exists and the subtree does not, including a missing account directory under a root that cannot be written, in its own `requires_non_root` test.
  - `unmarked`, built with `build_archive_env`:
    - no root, from `create_root=False`;
    - a dangling root link, from `root_symlink_target` with `create_symlink_target=False`;
    - a root that is a file, from `create_root=False` and a file written at the root path;
    - a root without its marker that still holds the subtree, from `create_sentinel=False`.
  - `unreadable`:
    - a subtree that is a file;
    - a subtree that is a symlink to a directory outside the account directory;
    - an account directory that is a symlink to a sibling account's directory;
    - an account directory that is a regular file;
    - a subtree symlinked into a sibling account whose encoded name extends this account directory's name as a string prefix;
    - the further link, loop and over-long-name shapes in the file's table, with an over-long subtree name carried on its row;
    - a mode-0 root and a mode-0 account directory, each marked `requires_non_root`. Their docstring says that only a marker stat that finds nothing or a non-regular file gives `unmarked`, so a permission error gives `unreadable`.
  - `unresolvable`: a missing config dir.
  - ValueError for an empty name, `.`, `..`, a name holding `/`, and a name holding NUL.

**PR B.** Verify with the same command.

Create:
- `claude/.claude/scripts/tests/test_transcript_review_ledger_copies.py`, the archived-copies seam of `review_ledger`'s tests (`.claude/rules/transcript-analysis-tests.md`). Every `read_ledger_file` case asserts `leading_copies_skipped` as well as the rows and their copy stamps. Every row these cases build carries its own content-derived `id`, as the writer's rows do (row 18), because two rows built from `_ledger_row`'s defaults are equal dicts (`conftest.py:996-1012`). The one exception is the skip row below whose rows carry no `id`. The file stays under the 1,000-line limit through PR E (row 25). Cases:
  - copy-name parsing, one test parametrized over names with an id per name. A branch-keyed and a session-keyed copy name are accepted. These are skipped: a bad stamp, a stem with no `.` and one with two, uppercase hex, a 63-digit hash, a session slot holding ESC, an embedded newline, U+202E or a space, a non-ASCII digit in the stamp, and a trailing newline. The test spells the accepted session class as a literal, never from `_SESSION_ID_PATTERN`;
  - grouping: a live-only stem, a copy-only stem, a stem with both with its copies in stamp order, and a live file with a two-dot name kept as its own stem;
  - the skip, one table-driven test with a row per case:
    - a copy that is a leading run of the live file, skipped;
    - a copy that shares only its first row with the live file and then diverges, kept;
    - a copy whose rows overlap the live file in its middle, and one that overlaps at its end, each kept;
    - disjoint segments, concatenated in stamp order;
    - a copy that is a leading run of the next copy, then a disjoint live file, reads the second copy and the live file with `leading_copies_skipped=1`. The converse, a disjoint first copy and a second that is a leading run of the live file, reads the first copy and the live file with the same count. The pair fails a rule that compares each copy with the live file alone;
    - an older longer copy, a newer shorter copy and a longer live file read the live file alone with `leading_copies_skipped=2`, which fails a rule that compares each copy with the next member only;
    - the same two copies with no live file read the older copy alone. This row's rows carry no `id`, as a pre-id session-keyed stem's do (row 18), and differ by their `finding` text, so only a comparison by row content passes;
    - two copies with equal rows keep the later one;
    - an empty copy before the live file, skipped;
    - an empty copy alone, kept with nothing to compare, and an empty last copy of a copy-only stem after a non-empty one, skipped;
    - a copy cut mid-row and a copy cut at a row boundary, each skipped as a leading run;
    - an unread middle member, left out of the comparison;
    - a symlink named like a copy, counted unread and never passed to `read_member`;
    - a `read_member` that returns `([], False)` for one member leaves that member counted unread and the other members' rows kept;
  - `LedgerArchive`:
    - it resolves a root once and counts a stem read twice once;
    - built with `build_archive_env` and no marker, where the stem has no live file but a copy of it exists under the root, the state is `unmarked`, and `group_ledger_files` over the archive's listing and `read_ledger_file` give no copy and no row;
    - an unlistable copy directory turns the root into `unreadable`, marked `requires_non_root`;
    - with HOME unset, `_archive_home` returns `""` and a `LedgerArchive` built from it gives `unresolvable`. The test binds `_archive_home` at its module's import, before PR C's conftest pin replaces it for each test.
  - Real writer: the real `review-ledger.sh append` writes a ledger file through `_ledger_reader_helpers.run_review_ledger_append`, so `LEDGER_STEM_PATTERN` meets a real stem in the PR that adds it. `run_archive_ledger(..., in_ready_account=True)` archives that file, the file grows, `os.utime` gives it a later stamp, and it is archived again. `LedgerArchive(home=env["HOME"])` then finds both copies under the right stem and reads one history with no repeats.

Modify:
- `claude/.claude/scripts/transcript_analysis/review_ledger.py`: `LEDGER_STEM_PATTERN`, `LedgerFile`, `group_ledger_files`, `read_ledger_file`, `_archive_home` and `LedgerArchive`, as the Approach describes for PR B. It imports `_branch_records` and `scope` by module. Its module docstring says the module also groups archived copies with their live file, and that each caller's one-file reader owns its failure policy.
- `claude/.claude/scripts/_branch_records.py`: the module-docstring sentence on uncapped calls (M13).
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `test_transcript_review_ledger_copies.py` in `TEST_FILES` (row 50). `review_ledger.py` is already in `PRODUCTION_MODULES`.
- `claude/.claude/scripts/tests/_ledger_reader_helpers.py`: the `review-ledger.sh` path and `run_review_ledger_append(args, *, cwd, home)`, which runs the real `review-ledger.sh append code-review` with HOME set and `CLAUDE_CONFIG_DIR` unset and returns the completed process for its caller to check.
- `claude/.claude/scripts/tests/test_transcript_review_ledger.py` and `claude/.claude/scripts/tests/test_transcript_ledger_dispositions.py`: `TestReviewLedgerSubprocessIntegration._run_append` (`test_transcript_review_ledger.py:385-391`) and `TestWriterToReader._append` (`test_transcript_ledger_dispositions.py:882-888`) call `run_review_ledger_append` in place of their own copies, and each file drops its own `_REVIEW_LEDGER_SH`. PR E imports the runner too.
- `claude/.claude/scripts/select-tests.py` (M22, row 37):
  - a `BRANCH_RECORDS_MODULE` constant for `claude/.claude/scripts/_branch_records.py`, with a comment naming the import path through `review_ledger`, and its entry in the row-citation comment block (`:812-821`);
  - that constant in the predicates of the `HOOKS_TESTS_IMPORTING_TRANSCRIPT_ANALYSIS` row (`:1031`) and the `NUDGE_ERROR_MODE_ANALYSIS_TEST_PATH` row (`:1032-1036`);
  - the compaction row stays as it is, because `compaction-context.py` never imports the module.
- `claude/.claude/scripts/tests/test_select_tests.py`: `BRANCH_RECORDS_MODULE` in `_EXACT_MATCH_LITERAL_PATH_CONSTANTS` (`:2559`) and in the error-mode closure's parameters (`:1932-1941`), plus a case that it selects `test_review_ledger_script.py`.
- `code-file-size-exceptions.toml`: the ceilings of `claude/.claude/scripts/select-tests.py` and `claude/.claude/scripts/tests/test_select_tests.py`, set to the counts the check prints.
- `docs/transcript-analysis-architecture.md`: the `review_ledger.py` section (`:328-335`) names the new pieces and its two imports, which replace "A leaf: it imports no other package module", and the test-files sentence (`:968-970`) adds `test_transcript_review_ledger_copies.py`.

**PR C.** Verify with the same command.

Create:
- `claude/.claude/scripts/transcript_analysis/review_ledger_history.py`, as the Approach describes. Reuse `review_ledger.LEDGER_STEM_PATTERN`, `group_ledger_files`, `read_ledger_file`, `_event_time_sort_key` and `LedgerArchive`, and `scope._DO_NOT_PUBLISH_BANNER`. Its subparser's help text carries the three things the Approach lists for `--help`.
- `claude/.claude/scripts/tests/test_transcript_review_ledger_history.py`. Cases:
  - one exit-0 corpus with two copies and a live file, the older copy a leading run of the newer and the newer disjoint from the live file:
    - each printed object equals its stored row with `source_copy_stamp` set, compared by key set and values, so it carries every stored field, `finding`, `rationale` and `engineer_quote` included, and no `source_repo_hash`;
    - `source_copy_stamp` is the row's copy stamp, or null for a live row, and a stored `source_copy_stamp` of null or of a forged stamp prints as the row's true value;
    - stderr carries the banner and the header, and stdout carries no header text;
    - the header, parsed as `key=value` pairs, gives `live=present`, `copies=2`, `unread=0`, `leading_copies_skipped=1` and a `rows` value distinct from each count;
  - two rows whose history order and `event_time` order disagree print in `event_time` order, and two rows with equal `event_time` keep history order;
  - a row holding `\n`, `\r`, U+2028, a C1 control, ESC, U+202E, U+200B, U+FEFF, U+E0041 and U+1F600, once in a copy and once in the live file, prints exactly one stdout line per row, counted with `str.splitlines()`, and every character but the `\n` line terminator is printable ASCII (0x20-0x7e);
  - each of these stems exits 2 with empty stdout: `../x`, uppercase hex, no `.`, an extra `.`, a trailing newline, an embedded NUL, a glob character and fullwidth digits;
  - copies of `<h>.abc-2` are not read for `<h>.abc`, and `<stem>.notastamp.jsonl` is skipped;
  - `cli.main()` with a top-level `--config-dir` naming an account other than the pinned one, each account holding distinct rows and copies, prints only the named account's rows;
  - a stem with no files prints `rows=0` and exits 0, with the archive `present` and `unmarked`, and the header names each state;
  - a symlink at the live path, a dangling copy symlink and a directory named like a copy each exit 2 with no stdout, and stderr names the path and says to report it and not remove it, checked by phrase;
  - a mode-0 member, one test parametrized over a copy and the live file and marked `requires_non_root`, exits 1 with empty stdout, `unread=1` and `rows=0` in the header, and one stderr line naming the member by its stamp or as `live`. No stderr line holds the config-dir path or the archive root;
  - its `--help` output holds one key phrase from each of the three statements, the untrusted-data statement included, in one test parametrized over the phrases. Its docstring says the phrase check is a tripwire for a dropped statement.

Modify:
- `claude/.claude/scripts/transcript_analysis/ledger_dispositions.py`: `_read_member`, as the Approach describes. Rewrite the comment at `:147-148`, which bounds the rows held at once by the 30-day sweep, to say that an archived copy has no deletion bound (row 57). It changes in this PR because the viewer is the first caller to read copies through `_read_file_rows`.
- `claude/.claude/scripts/tests/test_transcript_ledger_dispositions.py`: `_read_member` returns a regular file's rows with True, and `([], True)` for an empty regular file. The file stays under 1,000 lines (row 25).
- `claude/.claude/scripts/transcript_analysis/cli.py`: import and register `_add_review_ledger_history_subparser`.
- `claude/.claude/scripts/tests/test_transcript_cli.py`: `"review-ledger-history": {"--projects", "--this-repo"}` in `_SUBCOMMANDS_LACKING_A_SCOPE_FLAG` (`:351-357`, row 30).
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `test_transcript_review_ledger_history.py` in `TEST_FILES`, and `review_ledger_history.py` in `PRODUCTION_MODULES` (row 50).
- `claude/.claude/scripts/tests/conftest.py`: `_pin_transcript_corpus_lookups` also pins `review_ledger._archive_home` under `tmp_path`, and its docstring says so.
- `claude/.claude/scripts/tests/test_transcript_shared_fixtures.py`: the pin test at `:13` also asserts the archive home lies under `tmp_path`.
- `code-file-size-exceptions.toml`: the ceiling of `claude/.claude/scripts/tests/conftest.py`, set to the count the check prints.
- `docs/agent-branch-records.md`: the new § "Reading the archive", with the PR C parts the Approach lists, and the one-line reword of the "Ledger copies" bullet at `:93` that the Docs paragraph gives. It writes `<config-dir>`, never a literal home path under `.claude`.
- `docs/transcript-analysis.md`:
  - a `## review-ledger-history` section with the stem grammar, the output, its order and its `source_copy_stamp` field, the header and its fields, the exit statuses and the unread-member lines, the account it reads, why it is repo-unscoped, the doc-section statements, and its differences from `show`, as the Approach lists them (rows 55, 73). It points at the state table of the "Reading the archive" section;
  - a bullet in § "Corpus scope: the declared-roots file": it reads one stem from the active account's ledger directory and that account's archive, or from the account a top-level `--config-dir` names;
  - the pointer paragraph, placed with the `review-ledger-history` section, as the Approach's "The pointer." gives it.
- `claude-skills/skills/transcript-analysis/SKILL.md`: one body line that names `review-ledger-history` and points at the pointer paragraph, and the `TRIGGER when:` widening the Approach names. These are skill edits, so `skill-review` runs on them.
- `docs/transcript-analysis-architecture.md`: a `review_ledger_history.py` section, and `_read_member` in the `ledger_dispositions.py` section.
- `CHANGELOG.md`: one entry. `review-ledger-history` prints one ledger stem's live and archived rows.

**PR S.** Verify with the same command.

Create:
- `claude/.claude/scripts/transcript_analysis/agent_review_snapshots.py`, as the Approach describes. Its subparser's help text carries the three statements the Approach lists for `--help`, and the printed paths are local-only.
- `claude/.claude/scripts/tests/test_transcript_agent_review_snapshots.py`. Cases:
  - a snapshot whose manifest names this checkout's main worktree prints its fields and `agent-reviews/` path:
    - its `branch` holds a non-ASCII letter, so every stdout character is printable ASCII and each line decodes to the stored values;
    - another repo's snapshot prints nothing, and neither does a manifest naming this checkout's main worktree under a key directory that differs from its `ledger_key`;
    - stderr carries `scope._DO_NOT_PUBLISH_BANNER` and a header whose `branches` and `snapshots` count the accepted snapshot alone;
  - three snapshots, two under one `ledger_key` and one under another, print newest first with `branches=2 snapshots=3`, and two of them under different keys that share an `archived_at` print in key-directory name order;
  - `--branch` naming the shared branch keeps only its exact matches, with `branches=1 snapshots=2`;
  - a snapshot with a missing `agent-reviews/` prints `agent_reviews_path` null while `agent_reviews` keeps the manifest's value;
  - with the archive `unmarked` and a consistent manifest for this checkout under the root, the command prints `archive=unmarked`, an empty list and exit 0, so the empty list shows the read was refused;
  - run from outside any worktree, or with git failing, the command exits 1 and prints no snapshot;
  - a real writer case: `make_archive_worktree` gets an `agent-reviews/` file, `archive_successfully` snapshots it, and the command prints that snapshot with the path of a regular file that exists.
    - The test points `scope.PROJECTS_DIR` into the config dir the writer used, under `tmp_path`, because `fake_projects` makes the command's config dir `tmp_path` itself, which `build_archive_env` refuses (`_branch_records_helpers.py:121-122`).
    - It binds `process_isolation` as `test__branch_records.py:27-28` does, because `make_archive_worktree` runs git.
    - It asserts the printed field names against `read_manifest`, and that the printed `archived_at` and `agent_reviews` equal the manifest's.
  - its `--help` output holds one key phrase from each of the three statements, the untrusted-data and one-argument statement included, in one test parametrized over the phrases, as PR C's viewer test does.

Modify:
- `claude/.claude/scripts/_branch_records.py`: `snapshot_manifests`, `SnapshotManifests` and `SnapshotManifest`, as the PR S Approach describes them.
- `claude/.claude/scripts/tests/_branch_records_helpers.py`: `make_consistent_manifest`, one builder that every test file in this PR and PR E uses. It computes `ledger_key` from `hashlib` over the path it writes, never from the production hash function, so no test derives its expectation from the code under test.
- `claude/.claude/scripts/tests/test__branch_records.py`: `snapshot_manifests` returns each manifest with its key directory and snapshot directory. It returns `state` `unreadable` for a mode-0 `branches/`, marked `requires_non_root`. One test parametrized over these shapes, with an id per shape, puts each beside one valid manifest in a sibling key directory. It asserts that exactly the valid manifest comes back, and that nothing raises or prints on any stream:
  - an empty manifest, the shape a crash can leave (`docs/agent-branch-records.md:119`);
  - an unparseable manifest and a non-object one;
  - a manifest whose `schema_version` is `2` or absent;
  - a symlinked manifest.
- `claude/.claude/scripts/transcript_analysis/publication_scope.py`: `_accepted_manifests` and `_manifest_repo_hashes`, and the identity sentence at `:69` extended to manifests. It imports `review_ledger` for `LEDGER_STEM_PATTERN`, which adds no cycle, because `review_ledger` imports only `_branch_records` and `scope`.
- `claude/.claude/scripts/tests/test_transcript_publication_scope.py`. Cases:
  - a stored main path that equals a current path as printed, and one that equals it as resolved;
  - another repo's manifest, excluded;
  - this repo's main path with a foreign `ledger_repo_root` whose hash does not match its `ledger_key`, contributing nothing;
  - a key directory that differs from its `ledger_key`, contributing nothing;
  - a symlinked `ledger_repo_root`, contributing its hash as written only;
  - non-string fields skipped and duplicates collapsed;
  - a `ledger_key` off `LEDGER_STEM_PATTERN`, with a key directory of the same name and a matching repo hash, contributing nothing.
- `claude/.claude/scripts/transcript_analysis/cli.py` and `claude/.claude/scripts/tests/test_transcript_cli.py`: register `_add_agent_review_snapshots_subparser`, and list `"agent-review-snapshots": {"--projects", "--this-repo"}` in `_SUBCOMMANDS_LACKING_A_SCOPE_FLAG`, because the command is repo-scoped by its own rule and takes neither flag (row 30).
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: the new test file in `TEST_FILES` and the new module in `PRODUCTION_MODULES` (row 50).
- `docs/transcript-analysis.md`: a bullet in § "Corpus scope: the declared-roots file" saying the lister reads the active account only through `--config-dir`, an `## agent-review-snapshots` section carrying the doc-section statements the Approach lists, and the lister's additions to PR C's pointer paragraph. PRs D and E cite this file's lines as they stand before PR C, so they cite by section name.
- `claude-skills/skills/transcript-analysis/SKILL.md`: `agent-review-snapshots` added to the body line PR C writes. This is a skill edit, so `skill-review` runs on it.
- `docs/agent-branch-records.md`: the PR S parts of § "Reading the archive", which PR C creates, as the Approach's Docs list gives them: the lister pointer, the manifest-trust sentence, the stay-out sentence, and the state table's `branches` lead and `unreadable` row addition.
- `docs/transcript-analysis-architecture.md`: an `agent_review_snapshots.py` section, and `_accepted_manifests`, `_manifest_repo_hashes` and the new `review_ledger` import in the `publication_scope.py` section.
- `CHANGELOG.md`: one entry. `agent-review-snapshots` lists this checkout's archived `agent-reviews/` snapshots.

**PR D.** Verify with the same command.

Modify:
- `claude/.claude/scripts/transcript_analysis/review_ledger.py`: the index's archive argument, `_read_index_member`, `_ledger_file_signature`, the record of sessions with a live row, `_ledger_rows_only_from_copies` and `archive_summary_line`, as the Approach describes for PR D. `_list_ledger_files`, `_read_ledger_rows_from_file` and `_file_signature` stay as they are. Its module docstring says the index also reads archived copies.
- `claude/.claude/scripts/tests/test_transcript_review_ledger.py`: `TestLedgerIndex` (`:530`) gains the archive cases. Each builds its archive with `build_archive_env` and `LedgerArchive(home=env["HOME"])`, and a case that counts reads wraps `review_ledger._read_ledger_rows_from_file` as `:594-601` does. The file stays under the 1,000-line limit (row 25). The existing retry and changed-signature tests (`:536`, `:626`) cover a live-only stem's retry and a re-read on a changed signature, because every stem goes through `read_ledger_file` (M21). Cases:
  - one read-once test parametrized over an unchanged `LedgerFile` with a copy and a live file, and an unchanged copy-only one with `live` None. Each is read once across two refreshes, one read per member, so an absent live member is not retried as one that did not open. A copy added between the two refreshes is not read, because copies are listed once per run (M8);
  - a one-argument `_LedgerIndex` reads no copy, beside a `present` archive holding one for the same stem;
  - a stem whose copy opens and whose live file fails its first read and opens on its second, through a wrapped `_read_ledger_rows_from_file`: the second refresh re-reads the stem and returns the live rows, so the retry does not wait for every member to fail.
- `claude/.claude/scripts/tests/test_transcript_review_ledger_copies.py`: the summary line's exact text for `scope=all-repos`.
- `claude/.claude/scripts/transcript_analysis/author_outcome.py`: as the Approach describes for PR D. Its module docstring's ledger paragraph (`:14-17`) says the rows include archived copies.
- `claude/.claude/scripts/tests/test_author_outcome.py`. These cases drive `compute_author_outcomes` and `cmd_author_outcome` through the file's own builders, such as `_seed_ledger` (`:52`) and `_one_code_review_round_transcript` (`:878`). A seam file would first move those builders into a helpers module, which is the split the file's exception row already defers (Out of scope). Cases:
  - a session whose only file is an archived copy, `<repo hash>.<session>.<stamp>.jsonl`, gets its rows, enters the outcomes as FAILURE or PASS, is not counted as possibly swept, and counts under the copy-only key, which comes before the orchestrator key. The same corpus with no archive root counts it as possibly swept;
  - a session whose only file is an empty archived copy still counts as possibly swept;
  - the grouping control: with conftest's shared `event_time`, a copy that is a leading run of the live file gives one block per round and no mismatch;
  - a session with rounds 1 and 2 in a copy and round 1 in the live file counts under the round-number mismatch and not under "fewer blocks", and counts 0 under the copy-only key;
  - a command run with `_archive_home` monkeypatched to a `build_archive_env` home prints the archive line before `Data quality`, asserted whole. Its corpus gives `copies_read`, `copies_unread` and `stems_only_in_archive` distinct values, with a copy skipped as a leading run among those read, and the line carries `scope=all-repos` and `present=1`;
  - two declared roots under one archive root, each with a distinct copy-only session in its own account's directory: each session gets its rows only from its own account's copy, and the line prints `roots=2` with the five state counts summing to 2.
  Also update any exact-output assertion that the new line or key moves.
- `code-file-size-exceptions.toml`: the ceiling of `claude/.claude/scripts/tests/test_author_outcome.py`, set to the count the check prints.
- `docs/agent-branch-records.md`: the PR D parts the Approach lists.
- `docs/transcript-analysis.md`:
  - the pointer line in § "Corpus scope: the declared-roots file";
  - the `author-outcome` section's archive line, with every count in its sample elided to `N` as "What the commands print" gives, and what `scope=all-repos` means;
  - its "Ledger lookup." paragraph: copies join each stem and are listed once per run, and the line skip the paragraph already states applies to a copy as to a live file;
  - its "Ledger-possibly-swept check." paragraph: a copy's rows clear a session, and an empty copy does not;
  - the copy-only data-quality key and the truncation bias it bounds;
  - that headline figures can change for an existing corpus and differ with the archive state, as the PR D Approach states, and that no key counts the sessions copies move to the round-number mismatch;
  - a pointer to `docs/agent-branch-records.md` § "Reading the archive" for the archive states and the point-in-time limit.
- `claude-skills/skills/transcript-analysis/SKILL.md`: the Scope confirmation rule also asks for the `ledger archive:` line when quoting a figure from a command that prints one. This is a skill-body edit, so `skill-review` runs on it.
- `docs/transcript-analysis-architecture.md`: the index sentence of the `review_ledger.py` section (`:331-333`) says the index also reads a root's archived copies.
- `CHANGELOG.md`: one entry. `author-outcome` reads archived ledger copies, with the key off too, and prints a `ledger archive:` line and a copy-only data-quality count. Its headline figures can change for an existing corpus and differ with the archive state.

**PR E.** Verify with the same command.

Create:
- `claude/.claude/scripts/tests/_ledger_dispositions_helpers.py`, the dispositions family's shared helpers (`.claude/rules/transcript-analysis-tests.md`). `_row`, `_terminal`, `_left_out`, `_BASELINE`, `_expect`, `_Ledger`, the `ledger` fixture and the window and disposition constants they use move here from `test_transcript_ledger_dispositions.py` (`:30-37`, `:43-49` and `:122-160` on the base), keeping their names. Both dispositions test files import them, as `test_branch_records_archive.py` imports fixtures from `_branch_records_helpers.py`.
- `claude/.claude/scripts/tests/test_transcript_ledger_dispositions_archive.py`, the archive seam of a test file at 924 lines before PR C adds to it (row 25). Cases:
  - a copy that is a leading run of its live file counts each row once, through the skip;
  - one corpus of removed-worktree stems with a consistent manifest naming this repo's main worktree, beside another repo's copy:
    - a removed worktree's copy counts, and another repo's copy does not;
    - a removed worktree's stem whose copy is a leading run of a longer live file counts each row once, and a live-only removed-worktree stem counts;
    - with the manifest deleted, none of the removed-worktree stems counts, the control. The case fails a widening applied only through `select_copies`;
  - a `LedgerFile` with an unread member counts as unreadable and adds no rows;
  - supersession across members: a copy holds an id-bearing disposition row X and the live file a row whose `ref` is X, so X is not terminal. A per-member `_tally_file` over the same two members counts X as terminal, the control;
  - `archive=None` and a `present`, empty archive give equal counts;
  - with a listable live directory and an unlistable copy directory, marked `requires_non_root`, the live files count, `directory_state` stays `present`, and the archive records the root as `unreadable`;
  - real writer: `archive_successfully` writes a manifest for a worktree, its `ledger_repo_root` hashes to the file name `review-ledger.sh` writes there through `_ledger_reader_helpers.run_review_ledger_append`, and that file's copy counts, as `TestWriterToReader` does for live files (`test_transcript_ledger_dispositions.py:877`).

Modify:
- PR S already added `snapshot_manifests`, its tests and `_manifest_repo_hashes` with its tests. This PR reuses them and adds no test for them.
- `claude/.claude/scripts/transcript_analysis/review_ledger.py`: `LedgerArchive` reads manifests per root through its own home, counts `past_worktrees`, takes the optional `select_copies` the Approach names, and marks a root `unreadable` on a copy-listing gap. `archive_summary_line` gains `past_worktrees`.
- `claude/.claude/scripts/tests/test_transcript_review_ledger_copies.py`: the `scope=this-repo` line's text with its `past_worktrees` field, and a `select_copies` that keeps one of two stems, after which every copy and stem count covers that stem alone.
- `claude/.claude/scripts/transcript_analysis/ledger_dispositions.py`: as the Approach describes for PR E.
  - Its module docstring says copies join each stem, supersession runs in history order, and a stem's whole history is held at once.
- `claude/.claude/scripts/transcript_analysis/publication_scope.py`: `_past_worktree_repo_hashes`, built on PR S's `_manifest_repo_hashes`, and `_this_repo_ledger_files`'s `extra_repo_hashes`.
- `claude/.claude/scripts/tests/test_transcript_publication_scope.py`: `_past_worktree_repo_hashes` omits the current worktrees' own hashes and keeps a removed worktree's hash as its positive control, and `_this_repo_ledger_files` matches an extra hash as given.
- `claude/.claude/scripts/transcript_analysis/reviewer_reads.py`: the archive argument and the line in `_print_ledger`.
- `claude/.claude/scripts/tests/test_transcript_reviewer_reads_command.py`:
  - `TestOutputInvariant` (`:248`) gains one archive corpus in two layers.
    - This repo's layer holds a copy of a current worktree's stem with no live file, and a consistent manifest for a removed worktree with that worktree's copy. Against a run with no archive, it moves the archive line's `copies_read`, `stems_only_in_archive` and `past_worktrees`, the positive controls.
    - The foreign layer holds another repo's copy and its consistent manifest. Adding it leaves the command's output byte-identical.
  - `test_a_declared_second_root_is_seen_by_no_reader` (`:176-210`) also gives the active account a marked, empty archive and the declared account an archive holding a copy named for this checkout's worktree hash and a consistent manifest naming this checkout's main path. Its count assertions stay. It also asserts the archive line whole, with `roots=1`, `copies_read=0` and `past_worktrees=0`, and that stderr equals a run of the same corpus without the declared account's archive.
  - A `present` archive prints the line after `ledger files:`.
  - A new subprocess case, if any, sets HOME under `tmp_path`, as `:628-637` does, because the conftest pin cannot reach a child process (row 24).
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `test_transcript_ledger_dispositions_archive.py` in `TEST_FILES`.
- `docs/agent-branch-records.md`: the `reviewer-reads` parts the Approach lists.
- `docs/private-project-redaction.md`, the `reviewer-reads --this-repo` entry (`:148-168`):
  - it reads the active config directory and that account's archive directory alone. In the archive it reads ledger copies and opens every snapshot manifest on the account, other repositories' included, and prints nothing from any manifest;
  - its ledger section also opens archived copies, by the same `lstat` check. It selects files named for a current worktree path, or for the `ledger_repo_root` of a manifest that agrees with its own location and whose stored main path equals a current worktree path of this checkout, as printed or as resolved;
  - the entry also says that a hand-written self-consistent manifest can add any repository's hash, with a pointer to the manifest-trust sentence of `docs/agent-branch-records.md` § "Reading the archive";
  - the archive line's `roots` and five state fields describe the account's archive as a whole, and every other count on the line covers only the selected files;
  - the path-identity sentence (`:158-166`) also names a removed worktree found through a manifest. Either that worktree's own path or the manifest's stored main path can have been another repository's checkout before or after this one. The sentence stays the docs' one statement of the path-identity limit, which PR S's manifest-trust sentence already points at (row 67).
- `docs/transcript-analysis.md`:
  - the `reviewer-reads` bullet in § "Corpus scope: the declared-roots file" adds the account's archived ledger copies and snapshot manifests;
  - in § "reviewer-reads", the section's description of what it reads;
  - its **Scope.** paragraph, rewritten to say the ledger half also counts removed worktrees found through manifests, whose transcripts the transcript half does not read;
  - its "Review-ledger dispositions." paragraph: copies join each stem, supersession runs in history order, a stem with an unread member is unreadable, a member holding a line over the decoder's limits is unread, and `read` and `unreadable` count stems;
  - its archive line, with every count in its sample elided to `N` and a note that `roots` and the five state fields describe the account's archive as a whole while every other count covers the selected files, the removed-worktree rule with its reason, a pointer to the "Reading the archive" section's sentence on the ways a removed worktree stays out, and a pointer to that section's state table;
  - its "Known limits." paragraph. The path-identity bullet becomes a pointer to the redaction doc's path-identity sentence. The removed-worktree bullet says a removed worktree's ledger files count when a consistent manifest ties it to this checkout, and its sessions still do not. `docs/case-studies/reviewer-read-field-baseline.md:253` already sends readers to both docs, so the dated case study stays unchanged.
- `docs/transcript-analysis-architecture.md`: the `ledger_dispositions.py`, `publication_scope.py` and `reviewer_reads.py` sections.
- `CHANGELOG.md`: one entry. `reviewer-reads` counts this repo's archived copies and its removed worktrees' files when a consistent snapshot manifest names them.

Projected diff: about 2,870 changed lines for PRs B, C, S, D and E, additions plus deletions, below the about 3,500 that row 79 accepted. The per-PR figures are PR B about 610, PR C about 570, PR S about 550, PR D about 495 and PR E about 645.
- The architect consult estimated about 2,700 from the trimmed case lists, on the delegation row 80 relays. These figures are not counts from a diff.
- The about 170 lines past that estimate are the plan review's one-case fixes: the id-less skip row in PR B, the viewer's corpus, live-member, refusal-line and `--help` cases in PR C, the lister's tie, branch-count, rejected-manifest, non-ASCII and `--help` cases in PR S, the retry beside an opened copy in PR D, and the copy-listing gap in PR E.
- PR A landed at 907 lines, `_branch_records.py` at 154 and `test__branch_records.py` at 753, against an estimate of about 280.

## Verification

For every PR:
- `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`:
  - it passes, and its selection includes the PR's new test files;
  - from PR B on, a change to `_branch_records.py` also selects `test_review_ledger_script.py` and `test_nudge_error_mode_analysis.py` (M22);
  - if it reports a path it cannot map, stop and raise it, because that is a rule-table bug outside each PR's file list (row 37).
- `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` passes.
- `claude/.claude/tests/test_code_file_size.py` passes, so every file the PR grows is under 1,000 lines or on its exact ceiling (row 25).

PR A:
- The parity cases include a config dir name holding a literal `%2F`, whose expected value changes if the two replacements run in the other order, and a config dir reached through a symlink.
- On an account with `agent_branch_records` on, `account_directory` for the active config dir equals the directory `review-ledger.sh clear-stale --dry-run` prints in its `Archive: ready (...)` line. Run it locally only, and paste no path into a commit, PR body or plan.

Before PR B is dispatched:
- Run locally only, and paste no path into a commit, PR body or plan: in an agent session under its normal permissions, open one existing file under the real archive root, such as a ledger copy or a snapshot's `manifest.json`.
- If the harness refuses the read, raise it to the engineer before dispatching PR B, with the architect consult's recommendation to defer PR S (row 80), because agents could then read none of the paths the lister prints.
  - PR C still ships its snapshot bullet and its `agent-reviews/` trigger words, because the pointer's last bullet tells an agent whose read is refused to ask the engineer.
- If this machine holds no archive file, say so when dispatching PR B.

PR B:
- No command builds a `LedgerArchive` yet: a Grep of `claude/.claude/scripts/transcript_analysis/` for `LedgerArchive(` matches no file but `review_ledger.py`.
PR C:
- Give a scratch HOME an archive root with its marker and one stamped copy of a stem, laid out as `build_archive_env` lays them out, and give the scratch config dir a live file for the same stem whose rows are newer than the copy's.
  - `review-ledger-history <stem>` prints the copy's rows with its stamp and then the live rows with `source_copy_stamp` null, every stored field included, and exits 0.
  - `review-ledger-history ../x` exits 2.
  - The same stem with HOME at a scratch directory that holds no archive root prints `archive=unmarked` in its header and only the live rows, and exits 0.
- `docs/transcript-analysis.md`'s pointer paragraph and the `transcript-analysis` skill body name `review-ledger-history`, and the paragraph names `docs/agent-branch-records.md` § "Snapshots".

PR S:
- In a scratch repository, give the scratch archive a snapshot with a consistent manifest naming the repository's main worktree, and a second snapshot for another repository.
  - `agent-review-snapshots` prints one line for the first snapshot with its `agent-reviews/` path, prints nothing for the second, prints the banner and header on stderr, and exits 0.
  - `agent-review-snapshots --branch <other>` prints no line.
  - With HOME at a scratch directory that holds no archive root, it prints `archive=unmarked`, no line, and exits 0.
- `docs/transcript-analysis.md`'s pointer paragraph and the `transcript-analysis` skill body also name `agent-review-snapshots`.
- Run locally only, and paste no printed path into a commit, PR body or plan: in an agent session under its normal permissions, open one printed `agent-reviews/` file under the real archive root, when this machine holds a snapshot for the checkout. State the outcome in the PR body, or that the check was not run for lack of a snapshot. If the harness refuses the read, the pointer's last bullet tells agents to ask the engineer.
- Doc samples for the lister's output use placeholder paths and elide the header's counts to `N`.

PR D:
- `author_outcome.py` and `review_ledger.py` each have at most 1,000 lines, about 830 and 500 by the Approach's estimate.
- Build a synthetic corpus as `docs/transcript-analysis.md` § "Testing against a synthetic corpus" describes, with HOME set to a scratch directory that holds an archive root and its sentinel. Give one session a code-review round older than 30 days, and leave its ledger file only as a stamped copy in the archive.
  - `author-outcome` prints `scope=all-repos`, `present=1` and `stems_only_in_archive=1`. It counts 0 possibly-swept sessions and 1 session under the copy-only key.
  - Run again with HOME at a scratch directory that holds no archive root: it prints `unmarked=1`, counts 1 possibly-swept session and 0 under the copy-only key.
  - Empty the copy and run again with the archive: it counts 1 possibly-swept session.

PR E:
- In a scratch repository, give the scratch archive a copy named for a removed worktree's path and a consistent manifest whose `main_worktree_path` is the repository's own.
  - `reviewer-reads --this-repo` prints `scope=this-repo`, `past_worktrees=1` and `copies_read=1`, and its ledger figures include the copy's rows.
  - Change the manifest's `ledger_repo_root` to another path and run again: it prints `past_worktrees=0` and leaves those rows out.
  - Run again with HOME at a scratch directory that holds no archive root: it prints `unmarked=1` and `copies_read=0`, and its ledger figures leave those rows out.
- `test_transcript_reviewer_reads_report.py`'s whole-report test passes unchanged.

## Out of scope

- Printing `agent-reviews/` file contents through a command: the lister prints paths, and agents read the files with their own tools (row 76).
- Retiring the `agent-reviews/` snapshot: a separate later change, as the Context records.
- Restoring archived files when a worktree is recreated (row 10).
- Any change to `show`, `render`, `/code-review`, the dashboard or the review-history hook (rows 38, 61). The Context records what a live-tool fallback would break, as the design reviews reported it.
  - That includes a pointer to the archive in `show`'s no-ledger notice, which prints on `show`'s stdout (row 29).
  - A branch has no ledger file before its first `append`, so the notice also prints in the review loop of every new branch, where archived history is irrelevant, the reason the Alternatives give for rejecting a path-scoped rule.
- A hook, rule file or `CLAUDE.md` line that points an agent's ad hoc reads of `<config-dir>/review-narrative-ledger/` or `agent-reviews/` at the archive (Alternatives).
- Transcript readers and the sibling session's PR 3 (G3, row 9). Those readers can call `archive_subtree(config_dir, "projects", home)`.
- Widening `reviewer-reads`' transcript half to removed worktrees' project directories. Those transcripts are not archived until the sibling session's work lands (G3), and the doc states the gap (row 53).
- Relabelling `reviewer-reads`' ledger-section heading or its `ledger files:` line. The golden report test pins both, and the doc states that the counts now include removed worktrees and count stems.
- Renumbering rounds across segments, for the reason Judgment calls gives.
- Closing the mid-run sweep race in `author-outcome`'s index. A live file swept between two session lookups already loses its rows for the later lookups, and the copies listed at the run's start do not hold the copy that sweep makes. A re-run counts the stem through that copy. A file swept between a command's live and copy listings is the same race, and a re-run counts it too.
- A regular-file check on `author-outcome`'s live ledger files. The archive does not change how it reads them.
- A parity case on a case-insensitive or normalizing filesystem. CI runs on Linux only (row 58), so the parity test's docstring states the limit.
- Windowing `left_out_by_field` or `reviewer-reads`' other un-windowed counts. Their label already says they cover every row whatever its date, and windowing them would change the command's published output apart from the archive.
- A time cap on archive reads, or a flag that turns them off (M13, row 42).
- A torn-line count, and counts of other repos' stems or of skipped manifests in `reviewer-reads`. The Alternatives give each reason.
- Splitting `test_author_outcome.py`, `scope.py`, `select-tests.py` or `test_select_tests.py`, which the exception table already lists as split pending.
- Pruning the archive, which stays manual (`docs/agent-branch-records.md:122`).
- Validation and tests for files no writer path makes. The writer makes none of them (`_branch-records-lib.sh:281-292`, `:344`, `:369-387`, `:406`, `:429`), and account directories are not an access boundary (`docs/agent-branch-records.md:84`).
  - The files are FIFOs, directories named like copies or manifests, snapshot directories off the writer's `<stamp>.<pid>.<n>` name, symlinks beyond one case per reader, oversized manifests, and lines over the decoder's limits in copies.
  - For manifests this leaves out a size cap and any validation of manifest values beyond the checks PR S keeps.
  - PR S keeps, with their tests, the parse-failure skip, the `schema_version` check, the `ledger_key` stem-pattern check and M9's location-consistency checks (M19).
  - The viewer still refuses a live path or copy that is not a regular file, with its three cases, because it takes that check from `show` (rows 29, 64).
- A length bound or shape validation of a manifest's `branch`. A branch name is ordinary input that the writer stores as given, so it is not one of the files above. The lister prints it as data under its one-argument statement, for the reason the PR S Approach gives.
- Telling apart a path another repository's checkout occupied before or after this repo's worktree, by a root-commit manifest field or a row-identity change. The engineer selected "Documented limit, follow-up later (Recommended)" (row 67), and a manifest field is a writer change (G1).
