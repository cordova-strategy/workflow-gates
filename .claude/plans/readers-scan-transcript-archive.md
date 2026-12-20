# Make transcript readers scan the archived transcripts

## Context

Goal: make the `transcript-analysis.py` commands, `period-cost`, `pr-cost`, `cost` and `cost-ledger` read the session transcripts that the branch-records archive copies under `<account directory>/projects/`, so a removed worktree's sessions stay countable after the harness's retention sweep deletes the originals.

Ask: "Start PR 3". This is the third of the four changes in `.claude/plans/archive-transcripts-with-branch-records.md`: the writer shipped as #1667, the readers' slug rule as #1702, this PR makes readers scan the archive, and a fourth deletes an original once its archive copy verifies.

Why now: both earlier changes are merged. The writer copies a removed worktree's transcripts into the archive and the slug rule is shared, but no reader reads the archive yet, so the copies are invisible to every analysis command.

Intended outcome: the readers see archived transcripts without counting a session twice, refuse or label an unreadable archive the way the sequence plan's row 31 commits (`Refuse the same way as period-cost`, `Same account label`), and the `cleanupPeriodDays` coverage notes in the docs say what is now true. Deleting an original stays in the fourth PR.

## Approach

Every session enumeration in `scope.py`, and with it `period-cost`'s, also reads each scanned account's own archive.
- Where: for a scan root `<config dir>/projects`, the archive is the `<account directory>/projects/` subtree the writer fills for that config dir.
- Which copy: an archived session is skipped when the run already yielded that session id under the same project directory for that account. Any other archived session is read from its newest generation.
- Yielded path: an archived session is yielded at its plain archive path `<account directory>/projects/<slug>/<id>.jsonl`. That path keeps every path-derived session id, project label, subagent lookup and `account-N` working.
- Removed worktrees: `routing-guard --capture` and `pr-cost`'s repo scope also take orphaned-worktree slug names from the archive, so both read a removed worktree's archived sessions (row 111).
- Refusal: an archive that exists but cannot be read, or cannot be located, ends the command with a `period-cost`-style refusal before any session is read.
- The one exception: `pr-cost --all-accounts --record` skips a refusing account it would otherwise record, and exits 1 after its summary.
- No archive: an account whose archive root path has nothing at it, or whose marked root holds no directory for it, reads exactly what it reads today, given an absolute HOME.
- Trust: the readers trust the archive as they trust live transcripts. They defend only against what a cooperative operator, the writer or this PR's own code path can produce (row 60).

**One account's archive: new module `transcript_analysis/archived_sessions.py`.** It imports only `_branch_records` and `corpus`.
- `classify_root_archives(roots, home)` resolves each root's archive once per process. It returns the kept `RootArchive`s in root order and never exits.
  - Each result is kept in a module dict keyed by the config dir's resolved path, the key `_resolve_cost_roots` dedups config dirs by (`scope.py:859-866`). A later call returns the kept result, whatever `home` it passes.
  - The key is not the root's resolved path, because under `_resolve_cost_roots` two config dirs whose `projects` resolve to one directory are two roots, each with its own archive (row 51).
- `resolve_root_archives(roots, home)` calls it, then exits with the refusal of the first refusing root, or returns its result.
- A kept `RootArchive` holds the outcome, the config dir (`root.parent` made absolute), the root's resolved path, the `projects/` path `archive_subtree` returned, that path's real path, and `slug_dirs`. The outcome is the first that applies:
  - An `os.stat` of the config dir decides first. It follows a link, as `Path.is_dir` does. The step never raises.
    - `none` when the stat raises `FileNotFoundError` or `NotADirectoryError`, or shows no directory. The writer keys an account by its config dir's canonical path, so a missing config dir has no archive, and its live root reads nothing either.
    - `unreadable` when it raises any other `OSError`. A failed marker stat gives `unreadable` the same way (row 87).
  - From `_branch_records.archive_subtree(config_dir, "projects", home)`, passed that absolute config dir: `unresolvable` gives `unresolvable`, `absent` gives `none`, and `unreadable` gives `unreadable`. A relative one would give `unresolvable` (`_branch_records.py:83`), and `--config-dir` keeps the path as typed (`scope.py:539`, `:868`).
  - On `unmarked`, an `lstat` of `_branch_records.archive_root(home)` decides, by row 7:
    - `none` when it raises `FileNotFoundError` or `NotADirectoryError`, because no archive was ever set up there;
    - `unmounted` when anything is at that path, such as a dangling link or an empty directory;
    - `unmounted` when it raises any other error.
  - On `present`, the subtree is listed once. `slug_dirs` maps each entry whose `lstat` shows a directory to its path. An `OSError` from the listing or from an entry's `lstat` gives `unreadable`, as a failed ledger-copy listing does in `LedgerArchive._resolve` (`review_ledger.py:342-345`). It refuses rather than recording a gap because classification runs once per process and its kept result serves every later enumeration (row 82).
- Names follow the live readers. A session is each name ending `.jsonl`, and its id is the name's stem, as the 16 `jsonl.stem` sites take it (row 74). A beside generation is `<name>.<stamp>` (`_branch-records-lib.sh:285-290`), where the stamp fully matches eight ASCII digits, `T`, six ASCII digits and `Z`.
- `archived_sessions_in(slug_dir)` lists the slug directory once and returns `None` when that raises `OSError`. Otherwise it maps each session id to an `ArchivedSession` or to `GAP`.
- The entries it checks for a session, each with one `lstat`, are those a reader opens or a reader's pattern matches:
  - `<id>.jsonl` and its beside generations;
  - `<id>/` and `<id>/subagents/`, when the slug listing names `<id>`. `<id>/subagents/` is absent when its `lstat` raises `FileNotFoundError`;
  - every entry of `<id>/subagents/` whose name ends `.jsonl` or `.meta.json` (`corpus.py:75`, `corpus.py:155`, `read_cost.py:562-563`, `sessions.py:52`), and each beside generation of a subagent `.jsonl` file.
- A session maps to `GAP` when any of these holds (row 114):
  - one of those files is not a regular file;
  - `<id>/` or `<id>/subagents/` is not a directory;
  - the listing of `<id>/subagents/`, or any `lstat` other than the absence check above, raises `OSError`.
- A link therefore maps its session to `GAP`, where the live readers follow a linked `*.jsonl` (`scope.py:388-392`). The writer never makes a link (row 61).
- Otherwise its `ArchivedSession` holds the plain path and the newest generation of the main file and of each subagent `.jsonl` file. A `.meta.json` file is read at its plain name.
- Newest is the largest `lstat` `st_mtime_ns`, because the writer sets every copy's mtime to its original's (`:387-388`). The `lstat` that checks a generation's kind also gives its mtime.
  - On equal `st_mtime_ns`, a beside generation beats the plain name, and among beside generations the lexicographically greatest stamp wins (row 100).
- The check runs whatever `include_subagents` is, because `subagent-mix` and others read a session's subagent files through `corpus._index_subagent_dispatches` after an enumeration without them (`subagent_mix.py:177`).
- `scanned_archive_for(path)` returns the kept `RootArchive` with outcome `present` whose `projects/` path, as spelled or as its real path, is an ancestor of `path` by whole components, or `None`.
- Each refusing outcome's cause, exit code and refusal line are module constants here, each with one home. Each refusal line is built from its cause at import as `transcript-analysis: <cause> -- no report written; see docs/transcript-analysis.md § "Archived transcripts"`. It names no path, command or account (rows 25, 39).
  - `unresolvable`, exit 2: `the transcript archive could not be located, because HOME is not an absolute path or the config directory does not resolve`.
  - `unmounted`, exit 1: `the transcript archive root has no readiness marker, so its volume may be unmounted or its setup unfinished`.
  - `unreadable`, exit 1: `a scanned account's transcript archive could not be read`.

**Where it hooks in: `scope.py`.**
- `_archive_home()` moves here from `review_ledger.py:292-294` unchanged, as the one HOME seam for every archive lookup. `review_ledger.LedgerArchive` defaults to `scope._archive_home()`.
- `resolve_transcript_archives(roots)` calls `archived_sessions.resolve_root_archives(roots, _archive_home())`, and `classify_transcript_archives(roots)` calls `classify_root_archives` the same way.
- `_iter_scoped_sessions` and `_iter_glob_scoped_sessions` become plain functions that call it and then return their generator. Their signatures stay as they are.
- A new plain function `iter_root_sessions(root, projects_glob, include_subagents)` does the same around `iter_sessions`. It replaces the four direct `iter_sessions` calls: `_resolve_project_scope`'s single-root branch (`scope.py:694`), `skill_invocation.py:111`, `redaction.py:95` and `user_input.py:162`. A parse-based test fails any other `iter_sessions` call in the package.
- Every entry point row 15 lists therefore resolves all of its roots' archives before its first session or `scanning root` line, whichever module calls it.
- `_resolve_project_scope`'s `include_removed_worktrees` arm, which only `pr-cost` passes (`pr_cost.py:539-545`, after merging `main`), resolves every root's archive before it lists a live root (row 111).
  - It passes `_with_removed_worktree_slugs` (`scope.py:224-231`, after merging `main`) each root's live directory names and its kept archive's `slug_dirs` names together. `routing_guard._capture_scope` takes its orphan names the same way.
  - It reads the resulting slugs through the exact-name merge with those kept archives.
  - Its `project dirs found` count counts a slug held live and archived twice, as `routing-guard`'s `project_dir_count` does.
  - `--this-repo`'s zero-match refusal under a top-level `--config-dir`, which runs before either arm, still checks live directories only (Out of scope). Its line ends `Only live project directories were checked. The refusal stands even when this account's transcript archive holds the slug; see docs/transcript-analysis.md § "Archived transcripts"`, whose last clause is `archived_sessions.DOC_POINTER`.
- In all three, each root yields its live sessions as today, then `_iter_archived_root_sessions` over that root's `slug_dirs`, whether or not its live `projects/` exists or can be listed. The exact-name branch's two `continue`s for a root (`scope.py:424-425`, `:428-437`) therefore skip only its live listing, as the glob branches' empty listing does (`:474`):
  - A slug is read when the live side would read a directory of that name: `--this-repo`'s exact names (row 23), the removed-worktree names `pr-cost`'s repo scope adds to them (row 111), or `fnmatchcase` against the `--projects` glob. A glob holding `/` matches no archived slug.
  - A session whose project directory and id were already yielded for this root's `account-N`, live or archived, is skipped, whether this root or an earlier root of the same resolved path yielded it (rows 4, 51, 65). The same id under another project directory is read, as the live side reads both (row 64).
    - The skip takes the whole archived session, subagent files included, even when the yielded copy holds fewer files (row 101).
    - A yielded session's project directory is its file's parent relative to the scan root or the archive's `projects/` path, so an archived session's is its slug.
    - One dict per enumeration call maps each resolved root path, the key `_redaction_ordinals` numbers `account-N` by (`scope.py:306`), to the (project directory, id) pairs yielded under it.
    - The set spans roots because a root whose `projects` resolves to an earlier root's reads none of the live directories that root read (`scope.py:281-283`).
    - `_unyielded_archived_sessions` drops every entry of a slug's `archived_sessions_in` map whose (project directory, id) pair is in a given set, a `GAP` entry included, before either caller counts that entry as a gap or as scanned. It is the key's one home, and `_scan_root_transcripts` calls it too.
  - For each kept entry that is an `ArchivedSession`, each newest generation is registered with `corpus._register_archived_generation(plain path, generation)`. `_read_session_file_partitioned(plain path, include_subagents)` then reads the session, and a non-empty result yields `(plain path, records)`.
  - A root's archived sessions follow its live ones, sorted by slug and then id.
- Failures, by level, each gap counted only where the caller counts gaps, as the live rule counts them (row 44):
  - an account archive with a refusing outcome: the refusal above, or `pr-cost`'s skip under `--all-accounts --record`;
  - a slug directory that `archived_sessions_in` maps to `None`: a `project-dir` gap;
  - a kept session mapped to `GAP`, or one whose read returns no group while `_failed_transcript_read_is_gap` (`scope.py:354-364`, called for a live file at `:394`) holds for its newest main generation: a `session-file` gap.
    - `GAP` takes the whole session, main file included.
    - A caller that passes no `scan_gaps`, such as `pr-cost` and `cost-ledger --record`, drops such a session silently, so a row either writes can understate it (row 105);
  - a session entry of a kind the writer does not make: its session maps to `GAP` (row 114). So one hand-placed link below a slug, in a session no live copy wins for, makes `review-round-cost --pooled` and `routing-guard --capture` refuse on every run whose scope holds that session, until someone removes or replaces that entry by hand. This plan accepts that consequence (row 115);
  - a slug-level entry of a kind the writer does not make: left out of `slug_dirs` at classification with no gap, so every session under it goes unread (rows 116, 117);
  - `_resolve_project_scope`'s single-root branch counts no gaps (`scope.py:683-688`), as for an unreadable live directory (`docs/transcript-analysis.md:43`).
- `_root_index_for_path` (`:948`), on finding no live root, returns the position of the root of the archive `scanned_archive_for(resolved)` returns, so an archived session takes its live root's position and `account-N` (row 5). It resolves the plain path, which shares its directory with the picked generation.
  - A path under no kept archive still raises its hash-only `AssertionError` (`scope.py:972-982`).
  - Its nine call sites stay unchanged.
- `_scan_root_transcripts` (`:889`) calls `classify_transcript_archives([root])`, which returns the kept result, or classifies on demand, and never exits.
  - For a `present` outcome it also counts, as scanned, each entry of a matching slug that `_unyielded_archived_sessions` keeps against the (slug, id) pairs of the live files its readability probe (`scope.py:938-944`) opened.
    - A kept `GAP` entry also counts as skipped, as a live file that fails to open does.
    - The probe opens each kept `ArchivedSession`'s newest main generation, and a failed open counts as skipped, as for a live file.
    - A live file that opens but holds no record therefore hides its archived copy from this count.
    - The merge still reads that copy, because the merge keys on yielded sessions and the empty live file yields none.
    - The probe opens and discards each file and parses none, so the count stays one per session.
  - The per-root `scanned N transcripts, M skipped (unreadable)` line and `no transcripts found` warning of each of its four callers, `cost` (`cost.py:699`), `cost-trend` (`cost.py:1231`), `context-composition` (`context_composition.py:339`) and `context-distribution` (`context_distribution.py:97`), then count archived sessions. A root whose live `projects/` is missing or fails the `os.access` check (`scope.py:923-924`) still raises before its archive is counted, a state Out of scope sets aside.

**Readers outside `scope.py`.**
- `corpus.py`:
  - `_register_archived_generation` fills `_ARCHIVED_GENERATIONS`, a module dict from a plain archived path to the generation the enumeration picked.
  - `generation_path(path)` returns `_ARCHIVED_GENERATIONS.get(path, path)`, and `_parse_jsonl_records` opens it.
  - Every later read of that path in the process therefore reads the same generation, including the six commands that re-read the yielded path (row 10).
- `sessions.py:48` and `:53` print `corpus.generation_path(...)`. `sessions --paths` is the file set the `transcript-narrative` skill reads, so it then names the bytes the run read (row 10). Because a printed subagent path can then end in a stamp, the `--include-subagents` help (`sessions.py:72`) reads `Also emit split subagent transcript paths under <session>/subagents/.`
- `review_trace.py:861` prints `corpus.generation_path(jsonl)` on its `###` line, so the `line` numbers under it index the file it names (row 71).
- `review_ledger._config_dir_root_for_session` (`:29`) returns the config dir of `scanned_archive_for(jsonl)` when that is not `None`.
  - Every other path keeps the three-parents rule (`:38`), which would otherwise map an archived path to its account directory and the ledger copies there.
  - Every archived path an enumeration yields lies under a kept `present` archive, so `scanned_archive_for` holds it.
  - `author-outcome` (`author_outcome.py:604`) therefore reads an archived session's rows from its config dir's live `review-narrative-ledger/`, never from the archive's ledger copies.
  - An archived session whose live ledger file was swept therefore has no rows. When its first round-open is older than 30 days, it counts under the data-quality line (`author_outcome.py:105-108`) that the doc's "Ledger-possibly-swept check" paragraph describes, and leaves the headline (`author_outcome.py:126`, `:616-621`).
- `period_cost.py`:
  - `_contained_sessions` (`:612`) also accepts a resolved path that `scanned_archive_for` holds. It still drops and counts any other path.
  - It counts project directories by `jsonl.parent.name`, so a slug read both live and from the archive counts once.
  - `_period_stream_totals` leaves archived sessions out of `earliest_ts`, so COVERAGE WARNING still fires when the live corpus does not reach the window start (row 29). It tells an archived session by `archived_sessions.scanned_archive_for(jsonl) is not None`, so it reads the kept archives as well as `sessions`.
  - `_coverage_gap_date` keeps its one-day threshold over `earliest_ts` (`:1504`).
    - It gains one case: no live record is dated and `dated_usage_in_period` (`:550`) holds. That usage then came from the archive.
    - In that case it returns the exclusive window end's date, the day after `--until` (row 73).
    - It returns that date for any window length.
    - Both call sites (`:1665`, `:1775`) pass it the window end and `dated_usage_in_period`.
    - An account with no live dated record therefore gets the warning when an archived record falls in the window (row 46). With no dated usage in the window it gets `NO ACTIVITY` (`:1672`) and no warning, as today.
  - Each coverage text uses one clause that is true with or without an archive (row 70).
  - COVERAGE WARNING (`:1669-1670`) reads `no live Claude Code record was found before {date}; before that date, only sessions in the branch-records archive, if one is set up, are included; either retention deleted older transcripts or the account was quiet`.
  - The report note (`:1337-1338`) reads `_Note: no live Claude Code record was found before {date}; before that date, only sessions in the branch-records archive, if one is set up, are included._`.
- `cost.py`:
  - `:823-830` leaves archived sessions out of each account's earliest turn, for the same reason and by the same predicate, and records each account that has an archived dated turn.
  - Its warning (`:933-935`) reads `WARNING: cost: {label}: earliest live turn found is {date}, more than 1 day after the requested --since window start ({since}) — before {date}, only sessions in the branch-records archive, if one is set up, are counted.`.
  - Under `--since`, an account with an archived dated turn and no live one gets `WARNING: cost: {label}: no live turn found — only sessions in the branch-records archive, if one is set up, are counted.` (row 46).
- `cost_ledger.py`'s read mode lists each week of `_resolve_project_scope`'s sessions that has no ledger row (`:377`, `:389-395`). Those sessions now include archived ones, so its three "live corpus" strings name the scanned transcripts instead (row 69). Each edit replaces one line:
  - read mode's heading (`:393`) prints `Weeks present in the scanned transcripts with no ledger row yet:`;
  - the subparser help's second sentence (`:714`) reads `Default: print existing rows plus any weeks in the scanned transcripts not yet recorded.`;
  - `_print_cost_ledger_read`'s docstring (`:374`) reads "present in the scanned transcripts" in place of "present in the live corpus", and keeps the rest of its sentence.
- `pr_cost.py` resolves every root's archive before its `gh` calls (`:791`) and its account loop (`:808`).
  - Under `--all-accounts --record` it calls `scope.classify_transcript_archives(roots)` (row 33). The loop's first step for each account reads its kept outcome. A refusing account skips the scan (`:812-823`), whose `_resolve_project_scope` call would otherwise exit.
  - The archive skip sits just before the machine identity is resolved (`:951-961`), the account's first write. Under `--record`, nothing before it reads the scan, because `:827-839` runs only without `--record`.
  - The opt-in check (`:841-930`) and the git-tracked check (`:931-949`) run first, and neither reads the scan. A refusing account that is not opted in therefore:
    - takes the existing `not opted in` skip;
    - counts in `skipped_no_sentinel`;
    - leaves the exit status alone, as `docs/pr-cost.md:212` states.
  - Only an account the run would otherwise record reaches the archive skip (row 75).
  - At the archive skip, the account prints `pr-cost: account-<N>: <cause> -- skipped, see docs/transcript-analysis.md § "Archived transcripts"` (row 34).
  - The line is built inline from the cause constant.
  - It sits beside the loop's three other skip prints (`:893-897`, `:916-920`, `:937-941`) and takes their shape.
  - The account counts in `skipped_other` and sets `archive_refused`, then is skipped as an unresolvable config dir is (`:892-899`).
  - The run's final exit 1 (`:1240-1241`) also fires on `archive_refused`, as it does on `force_refused`, so it follows the summary.
  - Every other `pr-cost` run calls `scope.resolve_transcript_archives(roots)`, so no account is read or recorded before a refusal (row 24).
  - Its help's default-mode sentence keeps the merged wording, `Default: list uncaptured merged PRs with activity in this repo's worktrees, removed ones included.` (`pr_cost.py:1383`, after merging `main`), which already covers a PR whose sessions only the archive holds (row 111).
- `routing_guard._capture_scope` (`:940-957`) calls `scope.resolve_transcript_archives([root])` before it lists the live root (row 32).
  - Its orphan-prefix test runs over the live listing's names and the kept archive's `slug_dirs` names together. `_iter_scoped_sessions`' exact-name merge then reads each archived slug in the list.
  - `project_dir_count` counts wanted names in both, because `_scan_sessions` announces a live and an archived directory of one slug separately (`:1143-1146`).
- The scan-gap refusals of `review-round-cost --pooled` (`review_rounds.py`) and `routing-guard --capture` each end with `archived_sessions.ARCHIVE_GAP_NOTE` (rows 102, 104).
  - Both refuse on any gap (row 44), and each refusal's own advice checks only live `projects/` directories.
  - The note follows the refusal's text after a space. It reads `A gap can also sit in the transcript archive; see docs/transcript-analysis.md § "Archived transcripts".`
  - It is built from the refusal lines' doc pointer.
- `redaction.py`:
  - `_sorted_distinct_proj_labels` reads through `iter_root_sessions`, so an archived-only project gets a label and `cost`'s redact-map assertion (`cost.py:898-909`) does not fire.
  - Whether a slug's archived sessions are read turns only on files under that slug. So any slug a narrower `--projects` or `--this-repo` run reads an archived session under is already labelled by the label scan's `*` scan, which needs no pass of its own (rows 64, 66).
  - `_build_redact_map`'s multi-root branch numbers `private-project-N` once per `account-N`, over the sorted union of the labels of every root with that ordinal, in place of restarting at 1 for each root (`redaction.py:154-165`).
  - Two roots that share an ordinal (row 51) read different archives, so their label lists differ. Numbered root by root, the second root's pass would renumber labels the first root had numbered, and two projects could share one placeholder.

**Trust boundary.** The archive holds the operator's own transcripts, copied by the operator's own writer script, and the readers trust it as they trust live transcripts (rows 27, 60).
- Only the `projects/` subtree that `archive_subtree` returned as `present` is read, so the writer's `<account directory>/.archiving.*` staging leftovers never are. `archive_subtree` refuses a linked account directory or `projects/` (`_branch_records.py:136-154`) when the archive is classified.
- `_branch_records.py:10-11` asks a reader to re-validate each archive entry it opens. `archived_sessions_in`'s kind check does so when a session is listed. The writer never makes a link or non-regular entry there (row 61), so only a hand-made one maps its session to `GAP` (row 114).
- Nothing is re-checked after listing. The writer changes a listed entry only by renaming over it a longer regular copy whose bytes begin with the old ones (`_branch-records-lib.sh:332-334`, `:432`), so the entry stays a regular file.
- A link swapped in after listing needs a second writer of the archive. So does a planted regular file, which a reader counts as a session. Row 60 sets that writer aside.
- The module docstring says in one line that each entry is checked when its session is listed, not when it is opened.

**Docs.** `docs/transcript-analysis.md` gains an `## Archived transcripts` section after "Corpus scope: the declared-roots file". It is the one home for the reader-side behavior, one bullet per topic, as Critical files lists them. Other docs point at it and change only the claims this PR makes false. `docs/private-project-redaction.md` gains one paragraph recording that its pre-clearance of the PR cost block covers the archive the block's two calls read, and one test pins the sessions those calls parse (rows 118 to 120).

**Alternatives set aside.**
- Adding each archive subtree as a further scan root. It would give archived sessions their own `account-N`, against row 5, and the roots' dedup by resolved path cannot apply live wins per project directory and session id.
- Keying the already-yielded test by session id alone. A session that moves with `EnterWorktree` writes under the worktree's project directory too (row 64), so the worktree slug's archived file would go unread while the first slug's live file lasts. Whether a slug's archived sessions are read would then turn on other slugs, so the redact-map label scan would need a pass that skips no id (row 65).
- Yielding the newest generation's own path. A beside name makes `jsonl.stem` read `<id>.jsonl` at the 16 sites that take a session id from it, and points the four `jsonl.parent / jsonl.stem / "subagents"` lookups at a missing directory. A session-id helper at each site is 20 edits across 14 files (rows 10, 74).
- Resolving generations at read time in `corpus`. `corpus` would then need the archive root and HOME, plus a listing per read or a cache, which is the registry with a second place deciding.
- Decoding an archived path's account component back to its config dir. The run's kept archives answer attribution with no decoding and no `realpath` per session.
- Resolving the archive lazily inside the generators, which would exit after a header or `scanning root` line.
- Resolving only in `_resolve_project_scope`, which misses the direct callers, `period-cost` among them.
- Resolving without keeping the result, which costs attribution a filesystem call per session (`scope.py:951-954`).
- Reporting a slug-level entry of a kind the writer does not make, as a scan gap, a stderr count or a refusal. Row 116 gives why each is set aside for a regular file there, and keeps a FIFO or socket there as its own call. For a link there, row 117 records the engineer's answer to keep it silent and documented.
- Defending against a second writer of the archive: a re-check before each listing or open, a no-follow open (row 54), an owner-or-mode refusal (row 59) or an `st_uid` match. Under rows 27 and 60 the only writer is the operator's own writer script. Where POSIX modes hold, that script already writes owner-only (`docs/agent-branch-records.md:125`, `:128`). Where they do not, the volume enforces no owner-only mode and exposes the copies to every local account that can read it (`:122`, `:130`). The architect infers that a volume's reported owner and modes then do not show who can write it (row 59).
- Keying the kept archives by the root's resolved path. Two config dirs whose `projects` resolve to one directory would share one kept archive, so the second's own archived sessions would go unread (row 51). Making `resolve_scan_roots` dedup by config dir instead changes every caller's roots, and makes `--no-redact` refuse (`scope.py:552`) where one root is scanned today.
- Keying the kept archives by HOME as well as the config dir. Outside tests, HOME is fixed for the process: `_archive_home()` reads it from the environment (`review_ledger.py:292-294`), and no Python module under `claude/.claude/scripts/` outside `tests/` sets it. Only tests vary HOME, and the `isolate_transcript_archive` call this plan puts in both test trees' autouse fixtures pins `scope._archive_home` and empties the generation registry before every test. A HOME key would remove only the kept-archive reset from that call, and would leave the call, its pin and its test in place.
- Refusing on every `unmarked`. A stow consumer who never set up the archive has nothing at the root path, because only setup creates it (`docs/agent-branch-records.md:3`, `:16-18`), so every analysis command would refuse for them.
- Putting the archive's filesystem code in `scope.py`, a split-pending file (row 16). Only the merge generator stays there, inside the scoped-session-iteration seam its size-table row already names.

**Assumption ledger.**

**Root:** Every transcript reader counts only live transcripts under each account's `<config dir>/projects/`. Claude Code's retention sweep deletes those transcripts (G2), so a removed worktree's sessions then drop out of every analysis. The branch-records archive holds copies of them (G1). This PR makes the shared scanner and `period-cost` read those copies once each, attributed to their live account, and refuse when an archive that should be readable is not.

**Givens:**
- G1. The writer's layout and beside-name contract: `<account directory>/projects/<slug>/<id>.jsonl`, `<id>/subagents/*.jsonl` and `*.meta.json`, and `<name>.<UTC stamp>` beside copies whose mtime is the original's. The merged writer fixed it as an on-disk contract for this PR (`.claude/plans/archive-transcripts-with-branch-records.md:82`), so changing it is outside this plan. [verified: `_branch-records-lib.sh:285-290`, `:387-388`, `:453`; `docs/agent-branch-records.md:136-143`]
- G2. Claude Code deletes session transcripts after `cleanupPeriodDays`. Anthropic owns that sweep. [verified: `docs/pr-cost.md:3` states it; the vendor documentation was not read]
- G3. `archive_subtree`'s five states and the order it takes them in (`_branch_records.py:96-155`). `.claude/plans/archive-reader-discovery.md` fixes them for every archive reader (its M3 and M18), so changing them is that plan's decision. [verified]

1. [engineer-verified: "Refuse like period-cost (Recommended)"], the option label selected on what a reader does when it cannot read the archive. Covers: such a reader refuses as `period-cost` refuses.
   - The option's description, an exit with a message and no report when the archive is unresolvable or unreadable and nothing read when it is absent, was the dispatching session's proposal. [unverified: not the engineer's words]
   - The question named HOME unusable, config dir unresolvable, archive volume unmounted and subtree unreadable as the cases. [unverified: relayed by the dispatching session]
2. [engineer-verified: "Shared scanner + period-cost (Recommended)"], the option label selected on which readers scan the archive. Covers: the shared scanner and `period-cost` read it.
   - The description, which named the scanner's modules and kept the standalone scripts and hooks live-only, was the dispatching session's proposal. [unverified: not the engineer's words]
   - This plan reads "the shared scanner" as every session enumeration in `scope.py` plus `corpus.iter_sessions`, so the direct callers in row 15 read the archive too. [unverified: the architect's reading]
3. [engineer-verified: "Newest generation only (Recommended)"], the option label selected on how to count a session rewritten rather than appended. Covers: such a session is read once, from its newest generation. — superseded by row53: "from its newest generation", for a session two archives of one `account-N` both hold
4. [engineer-verified: "Live wins (Recommended)"], the option label selected on a session in both the live corpus and the archive for one account and session id. Covers: the live file is read and the archived copy is not. — superseded by row65: "for one account and session id", now one account, project directory and session id
5. Row 31 of the sequence plan carries two labels to this PR, "Refuse the same way as period-cost (Recommended)" and "Same account label (Recommended)", selected in an earlier session whose question text is in no file. [unverified: an earlier session's labels] This plan reads "Same account label" as: an archived session carries its live account's `account-N`, which is the dispatching session's reading. [unverified]
6. The archive is read whether or not `agent_branch_records` is on, so copies stay countable after the key is turned off. [unverified: the dispatching session's default, with no engineer answer] It matches `_branch_records.py:5-6`, which reads no key for that reason. [verified]
7. Nothing at the archive root path means no archive was set up, and it reads nothing. Anything there without a readiness marker refuses as `unmounted`. [unverified: the architect's reading of row 1, whose question named an unmounted volume]
   - Setup's own-folder form links the whole root (`docs/agent-branch-records.md:170`), so an unmounted volume behind it leaves a dangling link at the root path, which refuses.
   - A `~/.local/state` that is itself a link to an unmounted volume reads as no archive, and the new doc section says so.
   - An empty root that an interrupted setup left (`docs/agent-branch-records.md:31`) also refuses, on an account with the key off too. [unverified: whether row 1's question covered it]
     — superseded by row43: the open question whether row 1's question covered an empty root
     — superseded by row58: the `:31` cite
8. Live wins keys on the session ids the run yielded live for that account. [unverified: the architect's reading of row 4]
   - A live file that is unreadable or holds no record does not block its archived copy, and neither does one outside the run's `--projects` or `--this-repo` scope.
   - The run still reads each session id at most once per account.
   — superseded by row65: "the session ids" as the key, now the project directory and session id pairs; the first bullet's clause on a live file outside the run's scope, since a live file and its archived copy now share a slug and so a scope; and "each session id at most once per account", now each project directory and session id
9. A file's newest generation is its regular-file generation with the latest mtime. The writer sets each copy's mtime to its original's (`_branch-records-lib.sh:387-388`). [verified]
   - The rule also picks among a subagent `.jsonl` file's generations. [unverified: whether Claude Code ever rewrites a subagent transcript] The shared reader finds a subagent file by its plain name, which the writer always places before any beside copy (sequence plan row 13). [verified: that plan's row 13]
   - A `.meta.json` file is read at its plain name only.
10. Readers derive a session's identity from the yielded path. [verified: grep under `transcript_analysis/`] So the yield must be the plain name, and its bytes must come from row 9's generation on every read (M3).
    - 17 sites take a session id from `jsonl.stem`, in 11 files.
    - 4 sites build `jsonl.parent / jsonl.stem / "subagents"`: `corpus.py:66`, `:149`, `read_cost.py:561` and `sessions.py:50`.
    - 6 commands re-read the yielded path through `corpus`: `read_scope.py:440`, `cache_efficiency.py:235`, `context_composition.py:365`, `cache_rebuild.py:257`, `review_trace.py:632` and `handoff_signal_response.py:357`.
    - `sessions --paths` prints yielded paths, which the `transcript-narrative` skill reads out of process (`sessions.py:47-53`).
    — superseded by row74: "17 sites", now 16
11. An archived path hits two crashes today. `_root_index_for_path` raises `AssertionError` for a path under no scan root (`scope.py:968-982`). `cost` raises on a project label missing from the redact map (`cost.py:898-909`), and that map is built from live sessions only (`redaction.py:95`). [verified]
12. `review_ledger._config_dir_root_for_session` takes a session's config dir as three parents up (`review_ledger.py:29-38`). For an archived path that is the account directory, whose `review-narrative-ledger/` holds ledger copies, not the live ledger (`docs/agent-branch-records.md:178`). [verified]
13. The scripts conftest pins `CLAUDE_CONFIG_DIR` and the declared-roots file but not HOME (`conftest.py:1844-1847`), and `evals/conftest.py` pins neither. [verified]
    - `evals/test_review_bench_mining.py` runs the real `scope._iter_scoped_sessions` in process, through `evals/review_bench/mine_review_rounds.py:65`. [verified: `:65`; the tests from a review finding, not reopened]
    - `test_transcript_cli_bootstrap.py`'s `_run` (`:34-46`) spawns the CLI with the inherited HOME, for about two dozen scanning runs. `test_transcript_review_rounds.py:5384-5392` and `test_author_outcome.py:658` do too. [verified: `_run`; the count and the other two from review findings, not reopened]
    - Such a run meets `unresolvable` when HOME is unusable, and a refusal when the machine's real archive root is unmarked or unreadable, whatever the code under test does.
    - Whether a test under `claude/.claude/hooks/tests/` spawns an enumerating command with the inherited HOME is unknown. [unverified] — superseded by row40: `test_author_outcome.py:658` as a spawn of the CLI
14. `archive_subtree` reads a `projects/` subtree that is a link as `unreadable` (`_branch_records.py:147-154`). [verified] Under row 1, every reader then refuses for an account whose `<account directory>/projects` is a link. The writer doc describes that layout (`docs/agent-branch-records.md:130`) and steers away from it (`:170`). Whether row 1's question covered this layout is unrecorded. [unverified] — superseded by row43: the closing sentence that row 1's question's coverage of this layout is unrecorded
15. The enumeration entry points are the direct `iter_sessions` calls at `scope.py:694`, `skill_invocation.py:111`, `redaction.py:95` and `user_input.py:162`, and the direct scope-iterator calls at `period_cost.py:1760`, `routing_guard.py:1142`, `skill_invocation.py:109`, `:113` and `evals/review_bench/mine_review_rounds.py:65`. Every other command reaches `_resolve_project_scope`. [verified: grep for `iter_sessions(`, both iterator names, `.glob(`, `iterdir(`, `scandir`, `listdir`, `walk` and `_list_dir_recording_gaps(`]
    - One other module lists a projects root. `routing_guard._capture_scope` lists the live root for orphan worktree slugs (`routing_guard.py:951-957`) and reads no archived slug name (row 23).
    - The other `_list_dir_recording_gaps` callers list a ledger directory (`publication_scope.py:77`, `review_ledger.py:343`) or a session's `subagents/` (`read_cost.py:562`). — superseded by row32: "reads no archived slug name" in the `routing_guard._capture_scope` bullet
16. `scope.py` is a split-pending file whose ceiling equals its length (`code-file-size-exceptions.toml:483-486`). [verified]
17. `.claude/plans/archive-reader-discovery.md` names `review_ledger._archive_home` as the seam its later PR pins in conftest (`:69`, `:117`, `:598`). [verified] This PR moves that seam to `scope._archive_home` and pins it, so that plan's pin exists under the new name. `LedgerArchive` has no caller outside tests. [verified: grep]
18. The writer's staging leftovers sit at `<account directory>/.archiving.*`, outside `projects/` (`docs/agent-branch-records.md:163-164`), so this reader never reads them. [verified] Whether that is the reader-side cut row 5 of the sequence plan assigns to this PR is unknown, because no file records that cut. [unverified]
19. FIFO-safe file opens (`corpus._open_regular_file`, its call sites and the `read_cost.py` edit) leave this plan's scope. anchors: root. [engineer-verified: "I think the fifo is gold plating."]
20. Moving `_archive_home` into `scope.py`, with `review_ledger._config_dir_root_for_session`'s archived branch, stays in this plan's scope. anchors: root. [engineer-verified: "Move _archive_home"]
21. The direct callers `skill_invocation.py`, `user_input.py` and `redaction.py` reading the archive stays in this plan's scope. anchors: root. [engineer-verified: "Direct callers read archive"]
22. This plan goes ahead at its `Projected diff:` without a split. anchors: root. [engineer-verified: "Proceed anyway"]
23. `--this-repo` reads an archived slug only when `git worktree list` names it, so it reaches the archive only for a worktree re-created at its old path (`scope.py:97-127`, `docs/transcript-analysis.md:101`). `routing-guard --capture` reads one only under a name its live listing found (row 15). A removed worktree's archived sessions are therefore read through the default scope and `--projects`, and `pr-cost`, the PR cost section and `mine-rounds` do not see them. [unverified: the architect's reading, pending the engineer's answer on which scopes read a removed worktree's slugs]
    — superseded by row32: the `routing-guard --capture` sentence, and the pending-answer note
    — superseded by row41: `pr-cost` in the closing sentence's list of readers that do not see them
    — superseded by row77: "the default scope" in the closing sentence, for `skill-invocation`, whose default scope reads exact names
    — superseded by row111: the first sentence's exact-name rule, for `pr-cost`'s own `--this-repo`, which also reads archived slugs under the main checkout's `--claude-worktrees-` prefix; and `pr-cost` in the closing sentence's list, whose default scope and `--this-repo` now read a removed worktree's archived sessions
24. An archive refusal exits before any session is read and before any report line or durable write.
    - The account loop at `pr_cost.py:808` is the one loop that resolves a scope per root: at `:813`, and at `:511` through `round_scan.ensure_run()` (built `:998`, run `:1060`). [verified: grep for `roots=[root]`] It resolves every root first under this plan. Under `--all-accounts --record`, a refusing account reaches neither site, because the scan bypass skips `:813` and the archive skip precedes `round_scan.ensure_run()`.
    - Three commands print a DO NOT PUBLISH banner before resolving their scope, so the banner precedes the refusal: `cost --no-redact` (`cost.py:644-655`), `routing-guard --capture` (`routing_guard.py:1554-1571`) and non-pooled `review-round-cost` (`review_rounds.py:1403`). [verified: the first two; the third from a review finding, not reopened]
    - A refusal overrides each command's own exit-code table and the scan-gap rule `docs/transcript-analysis.md:42` states for five commands. [unverified: whether row 1's question covered those commands]
      — superseded by row33: the first sentence, for `pr-cost --all-accounts --record`, which skips a refusing account and goes on
      — superseded by row42: the second bullet's list of three banner-first commands
      — superseded by row43: the third bullet's open question whether row 1's question covered those commands
      — superseded by row67: "before any ... durable write", for `cost-ledger --record`'s machine-identity file
25. A refusal prints `parsed.subcommand` (`cli.py:121`, `:223`) and no account label. [verified: `cli.py`]
    - It therefore keeps `routing_guard.py`'s rule that no line names an account label (`:10`). [verified]
    - It keeps `review-round-cost --pooled`'s rule against printing the root count (`review_rounds.py:1311-1317`). [unverified: from a review finding, not reopened]
    - `mine-rounds` runs outside `cli.main`, so its refusal prints `transcript-analysis`. — superseded by row38: `parsed.subcommand` (`cli.py:121`, `:223`) as the printed prefix, and this `mine-rounds` sentence
26. Three scripted consumers meet a refusal this way. [verified: `skill-fidelity-report.sh:15-30`, `pr-cost-section.sh:39-44`, `ready-for-review/SKILL.md:95-107`]
    - `skill-fidelity-report.sh` passes the refusal line through on stderr and exits 1.
    - `pr-cost-section.sh` discards stderr, exits 3 and names the command to re-run, which prints the refusal.
    - `ready-for-review` step 4 defines no outcome for a failed `skill-fidelity-report.sh`, which `--this-repo`'s existing fail-closed exit already reaches.
27. Only the operator's own user writes the archive volume. [unverified: Setup allows an own-folder volume, and a volume that ignores POSIX modes is open to every local account (`docs/agent-branch-records.md:130`)] On a volume others can write, every reader counts a planted regular-file session, and a planted link below the slug level only makes its session unread. — superseded by row114: "only makes its session unread", since such a link now also maps its session to `GAP`
28. The archive is never pruned, so every full-corpus scan reads all of it, the redact-map label scan and `period-cost` included. [unverified: from a review finding citing `docs/agent-branch-records.md` § "Known limits", not reopened]
    - That costs what keeping the same transcripts past `cleanupPeriodDays` would cost.
    - `period-cost`'s scan runs inside its 480-second run deadline (`period_cost.py:34`, `:1825`). A larger archive leaves less of it for the repository checks, which the report then lists as not checked. [unverified: any machine's archive size]
    - `pr-cost-section.sh` and `skill-fidelity-report.sh`, which `/ready-for-review` runs (row 26), classify each scanned account's archive on every run, so a stalled archive volume stalls them, and the review gate with them, with no bound.
    - No archive call is time-capped:
      - the writer's own 5-second cap does not bound a call blocked in uninterruptible I/O (`docs/agent-branch-records.md:109`, `:111`);
      - a cap here would add a timed-out outcome row 33's answer does not name, and would still leave that stall unbounded.
29. COVERAGE WARNING and `cost`'s earliest-turn warning say spend before a date is missing (`period_cost.py:1502-1506`, `cost.py:929-933`). The archive holds only worktrees a cleanup script removed with the key on, so an archived record does not show that the rest of that spend survived. [verified] — superseded by row86: "only worktrees a cleanup script removed with the key on", now any worktree a cleanup script archived with the key on, whether or not it then removed it
30. The ledger-copy readers in `.claude/plans/archive-reader-discovery.md` label the same archive states and exit 0, while these readers refuse (row 1). `author-outcome` reads both, so it meets the transcript refusal first. [unverified: from a review finding citing that plan, not reopened]
31. `mine-rounds` reads the archive, because it calls the shared iterator (row 15). [unverified: the architect's reading of row 21's label]
32. `routing-guard --capture` reading archive slug names in its orphan-prefix match stays in this plan's scope, and the default scope and `--projects` read removed worktrees' archived sessions. anchors: root. [engineer-verified: "Add routing-guard capture (Recommended)"]
    — superseded by row77: "the default scope", for `skill-invocation`, whose default scope reads exact names
33. A refusal covers every archive state in the plan, and `pr-cost --all-accounts --record` skips the refusing account with its message and exits 1 after the summary. anchors: root. [engineer-verified: "Refuse, skip bad account (Recommended)"]
34. `pr-cost`'s archive skip line names the account as `account-N`, as its other `--all-accounts` skip lines do, while a refusal names none (row 25). [verified: `pr_cost.py:893-897`, `:916-920`, `:937-941`] It carries the refusal's cause without its `no report written` tail, which is the architect's reading of "with its message" in row 33's claim. [unverified: that wording is the dispatching session's description, not the engineer's]
35. The coverage-warning exclusion of archived records in `period_cost.py` and `cost.py` stays in this plan's scope. anchors: root. [engineer-verified: "Coverage warnings ignore archive"]
36. `sessions --paths` printing the newest generation stays in this plan's scope. anchors: root. [engineer-verified: "sessions --paths prints newest"]
37. `mine-rounds` reading the archive stays in this plan's scope. anchors: root. [engineer-verified: "mine-rounds reads archive"]
38. Every archive refusal line starts with the fixed prefix `transcript-analysis:`, whichever command refuses, so it names no command. Row 25's two kept rules still hold, because the prefix carries no account label or root count. [unverified: the dispatching session's relay of an architect consult's cut, not an engineer decision]
    - The package's other refusals name their command, which `scope.py` takes as a parameter (`scope.py:147`, `:669`, `:700`). The one prefix of this form today is `scope.py:552`'s fallback to `transcript-analysis` when no subcommand was parsed, which `cli.main` never reaches because its subcommand is required (`cli.py:121`). [verified: grep for `transcript-analysis` under `transcript_analysis/`, and `test_transcript_scope_no_redact.py:59`]
    - `pr-cost`'s archive skip line keeps the `pr-cost:` prefix of the loop's three other skip lines. [verified: `pr_cost.py:893-897`, `:916-920`, `:937-941`]
39. Every archive refusal starts with the fixed `transcript-analysis:` prefix, `period-cost`'s own included, and names no command. anchors: root. [engineer-verified: "Fixed prefix is fine (Recommended)"]
40. `test_author_outcome.py:658` runs `bash -c` to source `_lib.sh` and spawns no `transcript-analysis.py`. The CLI spawns that inherit HOME are therefore `_run` and `test_transcript_review_rounds.py:5386-5390`. [verified: `test_author_outcome.py:658-663`, `test_transcript_review_rounds.py:5380-5390`]
41. `pr-cost`'s default scope is `--projects '*'` (`pr_cost.py:1254`, `scope.py:564`), so it reads a removed worktree's archived sessions unless it runs with `--this-repo`. [verified]
    - The runs scoped to `--this-repo` by design reach only a re-created worktree's archived sessions: the PR cost block (`pr-cost-section.sh:39`), `mine-rounds` (`mine_review_rounds.py:64-65`) and `skill-fidelity-report.sh`'s `review-trace` (`:23`). [verified: the last two; the first from a review finding, not reopened]
    — superseded by row111: the first sentence, `pr-cost`'s default scope as `--projects '*'` and its reach into a removed worktree's archived sessions only without `--this-repo`
42. A refusal precedes every session read, report line and durable write. A DO NOT PUBLISH banner can precede it, because some commands print the banner before resolving their scope.
    - `cost --no-redact` (`cost.py:644-655`), `routing-guard --capture` (`routing_guard.py:1554-1571`) and `plan-boundary --no-redact` (`plan_boundary.py:130-132`, its scope resolved at `:148`) do. [verified]
    - Non-pooled `review-round-cost` (`review_rounds.py:1403-1411`), `subagents`, `subagent-mix`, `cache-efficiency`, `cache-rebuild`, `context-composition`, `edit-format`, `read-scope`, `rearm-backtest`, `handoff-signal-response` and `context-distribution` do too. [unverified: from review findings, not reopened]
    — superseded by row67: "every ... durable write", for `cost-ledger --record`'s machine-identity file
43. The question the engineer answered for row 33 listed HOME unset or relative, a linked `<account directory>/projects`, an archive root with no readiness marker, and the five gap-recording commands. [unverified: the dispatching session's relay of that question's text]
44. The live scan-gap rule counts a failed transcript read only while the path is still a regular file, or when its stat fails with an error other than not-found. A missing or non-directory listing target is an empty scope. [verified: `scope.py:342-347`, `:354-364`]
    - `review-round-cost --pooled` and `routing-guard --capture` refuse on any `session-file` gap, and their refusal text names neither the archive nor a link. [unverified: from a review finding citing `review_rounds.py:732-749` and `routing_guard.py:1572-1577`, not reopened]
    — superseded by row104: "their refusal text names neither the archive", since both refusals now end with a note naming it
45. Only some archive states refuse one account of several. [verified: `_branch_records.py:115-155`]
    - `archive_subtree` checks the root's marker before any account, so a root with no marker, or one whose marker stat fails, refuses every account under one HOME.
    - A linked or non-directory account directory or `projects/`, or a failed `lstat`, `realpath` or listing below the root, refuses one account.
    - A config dir that does not exist reads as `none` before `archive_subtree` can return `unresolvable` for it.
    — superseded by row82: the row's `[verified]` cite to `_branch_records.py`, for the second bullet's failed listing and for a failed `lstat` of a slug entry, which this plan's classification adds
    — superseded by row87: the first bullet's "a root with no marker ... refuses every account", which holds only when something is at the root path
46. Archived records are priced with live ones (`period_cost.py:546-551`). [verified]
    - The coverage texts at `period_cost.py:1337-1338` and `:1669-1670` say spend before the date is not included, and `cost.py:933-935` names the earliest turn found. Archived spend before that date makes each false. [verified]
    - `_coverage_gap_date` gives no date when `earliest_ts` is `None` (`period_cost.py:1502-1506`), and `cost` warns only for an account in `root_earliest_ts` (`cost.py:928-936`). With archived records left out, an account whose only dated records are archived would get no warning. [verified]
47. An `evals/` test cannot import `_transcript_archive_helpers`. [verified]
    - `pyproject.toml:18`'s `pythonpath` holds `claude/.claude/tests` and `claude/.claude/scripts` but not `claude/.claude/scripts/tests`.
    - Modules there import one another as a package (`test_transcript_cli_bootstrap.py:26-29`).
    - `evals/test_review_bench_mining.py` imports `helpers` and `transcript_analysis` only (`:26-30`).
48. `_assert_citation_resolves_to_heading` finds only a citation whose target is in backticks (`claude-skills/skills/tests/_skill_md_helpers.py:235`, `:350-355`). The refusal line names its doc without backticks, as `cost.py:612-613` does. [verified]
49. This plan goes ahead at its revised `Projected diff:` of about 1,580 changed lines without a trim. anchors: root. [engineer-verified: "Proceed at 1,580"]
50. The rewritten coverage-warning sentences and the window-end warning for an account whose priced spend has no live dated record stay in this plan's scope. anchors: root. [engineer-verified: "Keep the extra change (Recommended)"]
51. Two config dirs whose `projects` resolve to one directory are two roots only under `_resolve_cost_roots`. There they share one `account-N` and have two archives, and the second root reads no live directory the first read. Under `resolve_scan_roots` the second config dir is no root, so its archive is not read. [verified: the citation on each item below]
    - Two roots under `_resolve_cost_roots`: it dedups config dirs by their resolved path (`scope.py:859-866`, `:878-882`).
    - No second root under `resolve_scan_roots`: it dedups by the resolved `<config dir>/projects` path (`scope.py:543-551`).
    - One `account-N`: `_redaction_ordinals` numbers roots by their resolved path (`scope.py:306`).
    - No live directory read twice: live enumeration skips a project directory whose resolved path an earlier root yielded (`scope.py:281-283`), with one `visited_dirs` per call (`:411`, `:461`).
    - Two archives: the writer keys an archive by its config dir's canonical path (`_branch_records.py:88-93`).
52. This plan goes ahead at its revised `Projected diff:` of about 1,700 changed lines without a trim or a split. anchors: root. [engineer-verified: "Proceed at 1,700 (Recommended)"]
53. When two archives under one `account-N` both hold a session and the second holds a newer generation, the first archive's newest generation is read. anchors: root. [engineer-verified: "First archive wins (Recommended)"]
54. A no-follow open of archived files, apart from the FIFO-safe opens row 19 removes, was not put to the engineer. This plan leaves it out on Alternatives' reasons: it refuses only a link at the opened name, and under row 27's premise the operator's own user is the only writer it could guard against. [unverified: the architect's call, not an engineer decision]
55. This plan goes ahead at its revised `Projected diff:` of about 1,975 changed lines without a trim or a split. anchors: root. [engineer-verified: "Proceed at 1,975 (Recommended)"]
56. This plan goes ahead at its revised `Projected diff:` of about 2,080 changed lines without a trim or a split. anchors: root. [engineer-verified: "Proceed at 2,080 (Recommended)"]
57. A FIFO in a checked slot drops its session as `not-regular` in `archived_sessions_in`'s slot table, which makes only `lstat` calls and listings and opens no file. That case tests the `lstat` check and adds no FIFO-safe open, which row 19 removes. [unverified: the architect's reading of row 19's quote against the question it answered] — superseded by row62: the slot table and its FIFO case
58. An interrupted setup can leave an empty root, which `docs/agent-branch-records.md` step 6 removes (`:34`, `:37`). `:31` is step 5's removal of a link or an empty directory no longer needed. [verified: `docs/agent-branch-records.md:31`, `:34`, `:37`]
59. Refusing an archive directory the reader does not own, or whose mode grants group or other write, was not put to the engineer. This plan leaves it out on Alternatives' reasons: where POSIX modes hold, the writer already makes each directory owner-only, and where they do not, the owner and modes a volume reports do not show who can write it. Adopting it would add a refusal state beyond row 33's answer, so it would need the engineer's answer. [unverified: the architect's call, not an engineer decision]
60. A concern is real when a cooperative operator, an archive the writer produced or this PR's own code path reaches it. It is hypothetical when only a planted file, a racing swap, a volume that ignores POSIX modes or a name no writer produces reaches it. This plan defends only against real ones, under surface=production, agent=cooperative, caller=operator-only. anchors: root. [unverified: the dispatching session's definition, relayed with the engineer's request to trim hypothetical concerns]
61. The writer copies only regular files, and writes each copy as a regular file, so a link or other non-regular entry under an account's `projects/` comes only from a hand edit or a second writer. [verified: `_branch-records-lib.sh:453` lists sources with `find -type f` and no `-L`, and `:388` copies with plain `cp`]
62. `archived_sessions_in` checks each entry's kind with the `lstat` it takes when a session is listed. Its tests cover one non-regular entry and one failing `lstat`, not every slot. [unverified: the architect's call under rows 60 and 61]
63. This plan is trimmed where a defence answers a hypothetical concern, not a real one. anchors: root. [engineer-verified: "This seems way overengineered. Please ask the architect to trim where there are hypothetical concerns vs real ones"]
64. One session id can sit under two slugs of one account, because a session that moves with `EnterWorktree` goes on writing under the worktree's project directory. [verified: `docs/precompact-hook-behavior.md:118-119`; unverified: that the file under the slug it started in stays there] A project label is per slug (`cost.py:796`, `redaction.py:24-26`), and `cost` raises when a yielded label is missing from the redact map (`cost.py:896-909`), so the label scan skips no id. [verified] — superseded by row65: "so the label scan skips no id", since under row 65's key the label scan reads through the same merge as every enumeration (row 66)
65. A session read from the live files of one account is identified by its project directory and its session id, in place of its session id alone, when an archived copy is skipped as already yielded. anchors: root. [engineer-verified: "Project directory plus id (Recommended)"]
66. Under row 65's key, whether an archived session is read turns only on files under its own slug, in its account's live root and in earlier archives of that account. So under any `--projects` or `--this-repo` scope, a slug an archived session is read under is one the redact-map label scan's per-root `*` scan reads a session under too, and the label scan reads through `iter_root_sessions` with no pass of its own. [unverified: the architect's reading of the merge this plan specifies, which no code yet implements]
67. `cost-ledger --record` creates its machine-identity file when absent (`cost_ledger.py:593`, `ledger_common.py:147-173`) before its first archive resolution (`cost_ledger.py:606`), so on an account's first `--record` that file can precede a refusal. The create is idempotent and a later successful `--record` makes it anyway, so this plan states the exception rather than reordering the command. [verified: `cost_ledger.py:589-606`, `ledger_common.py:147-173`]
68. Row 19's parenthetical names `corpus._open_regular_file`, a helper an earlier revision proposed. No file in the tree defines it, so dispatch 1 has no such helper to remove or call. Row 19's quote names the FIFO case only, and a no-follow open is row 54's. [verified: grep for `_open_regular_file` finds only `plan-shape.py`'s unrelated function]
69. `claude/.claude/scripts/transcript_analysis/cost_ledger.py` and `claude/.claude/scripts/tests/test_transcript_cost_ledger.py` stay in this plan's scope, so the "live corpus" wording stops describing weeks that only the archive holds. anchors: root. [engineer-verified: "Add both files (Recommended)"]
70. The coverage warnings and report note use one sentence that is true whether or not an archive is set up, in place of the unconditional archive clause. anchors: root. [engineer-verified: "Wording true either way (Recommended)"]
71. `claude/.claude/scripts/transcript_analysis/review_trace.py` and `claude/.claude/scripts/tests/test_transcript_review_trace.py` stay in this plan's scope, so `review-trace` prints the generation path. anchors: root. [engineer-verified: "Add both files (Recommended)"]
72. The `cost` archive tests assert the redacted label absent, which covers the slug, and pin `account-<K>` in the warning tests under default redaction. anchors: root. [engineer-verified: "Apply the fix (Recommended)"]
73. `_coverage_gap_date` returns a date only when its start is more than 86400 seconds after the window start. A window's end is exclusive and a window spans at least one day, so a coverage start at the window end gives no date for a one-day window and the day after `--until` for a longer one. [verified: `period_cost.py:126`, `:146`, `:171`, `:1502-1506`; `cost.py:537`]
74. 16 sites take a session id from `jsonl.stem`, in 11 files, so a session-id helper there and at the four `subagents` lookups is 20 edits across 14 files. [verified: grep for `.stem` under `transcript_analysis/`, leaving out comments, docstrings, `pr_cost.py:148` and the four `subagents` lookups]
75. Under `pr-cost --all-accounts --record`, a refusing account in row 33's sense is one the run would otherwise record. An account the opt-in check or the git-tracked check skips takes that skip whatever its archive state, so a not-opted-in account never sets the run's exit 1. [verified: `pr_cost.py:812-961`; `docs/pr-cost.md:212` says that under `--all-accounts` an account that is not opted in is skipped and counted in the summary line] [unverified: the architect's reading of row 33's quote, which chose skipping one account over failing the whole run; row 43's relay of its question names no order between the archive check and the opt-in check]
76. The archived-count test gains a slug-selection case. anchors: root. [engineer-verified: "Apply the case (Recommended)"]
77. `skill-invocation`'s `--projects` defaults to none, where every other `--projects` defaults to `*` (`scope.py:564`, `user_input.py:359`). With none, it reads this repo's worktrees by exact name (`skill_invocation.py:113`), as `docs/transcript-analysis.md:101` says, so it reaches an archived slug only for a worktree re-created at its old path. `skill-fidelity-report.sh:16` runs it that way, beside row 41's `review-trace` call. [verified: `skill_invocation.py:93-113`, `:270-278`; `skill-fidelity-report.sh:16`]
78. The retention-claim qualifications use the narrower wording. anchors: root. [engineer-verified: "Apply narrower wording (Recommended)"]
79. The CHANGELOG's first bullet gains a scope clause. anchors: root. [engineer-verified: "Add scope clause (Recommended)"]
80. This plan goes ahead at its revised `Projected diff:` of up to about 2,200 changed lines without a trim or a split. anchors: root. [engineer-verified: "Raise to 2,200 (Recommended)"]
81. The architect judges whether the Scan gaps bullet and the new section's pointers at the run-deadline and `--this-repo` text need rewording. anchors: root. [engineer-verified: "Ask the architect"]
82. `archive_subtree` lists nothing. Its `unreadable` causes are a failed `stat`, `lstat` or `realpath` and a kind or real-path mismatch (`_branch_records.py:96-155`). A failed listing of an account's `projects/`, or a failed `lstat` of one of its slug entries, refusing as `unreadable` is this plan's classification, after `LedgerArchive._resolve`, which reads a failed ledger-copy listing as `unreadable` (`review_ledger.py:342-345`). [verified: both cites] Classification refuses rather than recording a gap because it runs once per process and its kept result serves every later enumeration, so no one enumeration's gap counter is in reach. [unverified: the architect's design reason]
83. `test_transcript_analysis_iter_sessions_callers.py` stays in this plan's scope and joins its Critical files. anchors: root. [engineer-verified: "Yes, add it (Recommended)"]
84. The note under row 32 carving out `skill-invocation`'s default scope stays. anchors: root. [engineer-verified: "Yes, note is fine (Recommended)"]
85. `test_transcript_cost_ledger_record_gates.py` stays in this plan's scope and joins its Critical files, hosting the `cost-ledger --record` refusal test. anchors: root. [engineer-verified: "Move to record_gates (Recommended)"]
86. The archive holds only transcripts a cleanup script copied with the key on. A script copies a worktree's transcripts when it archives that worktree, then checks the worktree again for a live process and skips removing it when it is in use or cannot be verified idle. A failed copy stops at the first file that fails and keeps the worktree. So a worktree skipped as in use, or kept after a failed copy, can have archived copies while it stays on disk, and an archived record still does not show that the rest of its account's spend before a date survived. [verified: `docs/agent-branch-records.md:60`, `:64-67`, `:70`; `_branch-records-lib.sh:447-452`]
87. `archive_subtree` checks the root's marker before any account, so the marker's state is the same for every account under one HOME whose config dir exists. A marker stat that fails with any error but not-found or not-a-directory gives `unreadable` for each of them. A missing or non-regular marker gives `unmarked`, which refuses each of them as `unmounted` when anything is at the root path, and reads as no archive for each when nothing is (row 7). [verified: `_branch_records.py:115-128`, for `archive_subtree`'s states; the split on the root path is row 7's]
88. The "Scan gaps" doc bullet points at "Terms" and "Archived transcripts" in place of listing commands. anchors: root. [engineer-verified: "Point, don't list (Recommended)"]
89. `docs/pr-cost.md:213` is qualified as `:210` is, and joins the `:3`/`:210` bullet. anchors: root. [engineer-verified: "Qualify like :210 (Recommended)"]
90. The Cost bullet's label-scan wording stays as it is, with no pointer to the "Redaction's ordinal fingerprint" bullet. anchors: root. [engineer-verified: "Keep current text (Recommended)"]
91. Re-derived from the 73 new test functions Critical files enumerates, `Projected diff:` is about 2,600 changed lines, above row 80's 2,200. Whether the plan goes ahead at that figure or splits is the engineer's open decision. The 21.5 lines per test function is the mean of three archive test files. [verified: `test_transcript_review_ledger_copies.py` 719 lines and 32 test functions, `test_branch_records_transcript_archive.py` 855 and 41, `test_branch_records_ledger_archive.py` 445 and 21] [unverified: the architect's count of the enumerated test functions, and every per-file and per-area line figure]
    — superseded by row94: the figure of about 2,600, the 73 test functions and the flat 21.5 lines per function, now re-derived after row 92's trim
92. The plan's test list is trimmed toward row 80's 2,200 changed lines before the plan goes ahead. anchors: root. [engineer-verified: "Trim the tests first"]
93. `test_transcript_pr_cost_archive.py` stays in this plan's scope and joins its Critical files, hosting the three `pr-cost` archive tests. anchors: root. [engineer-verified: "Yes, new archive file (Recommended)"]
94. After row 92's trim, `Projected diff:` is about 2,350 changed lines, re-derived per test function, still above row 80's 2,200. Whether the plan goes ahead at that figure, takes a further cut or splits is the engineer's open decision. anchors: root. [unverified: every line figure, each the architect's estimate]
    - Each test function is estimated by its shape against row 91's three archive test files: about 18 to 22 lines for a one-case test, 24 to 35 for a parametrized one and 40 to 55 for a multi-account or CLI test, plus 20 to 25 for a new file's header. Row 91's flat 21.5 lines counts a function that absorbs several parametrized cases as one ordinary test. This method puts the untrimmed list at about 2,800, so the trim removes about 450 lines. [unverified]
    - Cut as hypothetical (row 60), each item with its reason. [verified: `_branch-records-lib.sh:285-290`, `:379`]
      - `slug_dirs` skipping a slug-level link or file, which only a hand edit makes (row 61). Row 62's one non-regular entry therefore stays the session-level link.
      - A `<id>.jsonl.<suffix>` whose suffix is not a stamp, which the writer never makes, because it stages copies under `<account directory>/.archiving.*` and names a beside copy only by stamp.
      - `scanned_archive_for` under an unscanned or `unreadable` account's archive, below which no enumeration yields a path. That test checks a live path instead.
      - A nested `--projects` glob, which cannot match a slug, because a slug holds no `/`.
    - Cut as pinned by another layer, each item naming the layer that pins it. [verified: `test_transcript_review_ledger_copies.py:566-573`]
      - The merge's slug-listing and `GAP` gap cases, which the iterators' gap parametrization pins.
      - The merge's and the iterators' linked-file cases, whose session `archived_sessions_in`'s own skip case shows is left out before the merge sees it.
      - The HOME-unset `unresolvable` case, which `test_transcript_review_ledger_copies.py:566-573` and the `pr-cost` relative-HOME case pin.
      - `test_transcript_corpus.py`'s registry test, which the merge's yield and later-read assertions pin.
      - `period-cost`'s `_contained_sessions` case, which its window-end warning case pins.
      - `test_transcript_redaction.py`'s archived-only label case, which `cost`'s in-process run pins.
      - `_root_index_for_path`'s linked-root case, which the two-account parametrization's linked case pins.
    - Cut as restating code:
      - a second classification call not classifying again;
      - the multi-root branch's exit 2 on a nested glob, which this PR leaves unchanged;
      - the `period-cost --sample` control, which pins where resolution sits rather than a behavior the plan requires;
      - the evals test's stubbed refusal, which pins `mine_review_rounds.py:65`'s unchanged call.
    - Merged into parametrized functions:
      - classification's outcomes with the `unmarked` split;
      - classification's two I/O failures;
      - the two generation picks;
      - `archived_sessions_in`'s two failures;
      - the merge's two `include_subagents` cases and its two read outcomes;
      - the two-account cases with the linked root;
      - `_scan_root_transcripts`' two failed opens;
      - `cost --config-dir`'s two-root case, into the wiring parametrization;
      - `period-cost`'s directory count, into its coverage case;
      - `cost`'s two warnings;
      - the caller test's scanned-set control, into its main test.
    — superseded by row114: the linked-file cut's reason, that `archived_sessions_in`'s own skip case shows the session is left out before the merge sees it
95. This plan goes ahead at its revised `Projected diff:` of about 2,350 changed lines without a further trim or a split. anchors: root. [engineer-verified: "Proceed at about 2,350 (Recommended)"]
96. The plan adds no multi-root call-time-exit case to the iterator test table, answering the question that offered "Add the case (Recommended)", "Docstring line only" and "Keep current text". anchors: root. [engineer-verified: "Keep current text"]
97. The `archived_sessions.py` docstring and the doc's Trust bullet gain no reason for the check-once rule, answering the question that offered "Docstring sentence only (Recommended)", "Docstring and Trust bullet" and "Keep current text". anchors: root. [engineer-verified: "Keep current text"]
98. The planned isolation test in `test_transcript_shared_fixtures.py` stays as written, without first filling an archive, answering the question that offered "Fill it first (Recommended)" and "Keep current text". anchors: root. [engineer-verified: "Keep current text"]
99. The plan and CHANGELOG keep the wording "only for a worktree re-created at its old path", answering the question that offered "Widen it (Recommended)" and "Keep current text". anchors: root. [engineer-verified: "Keep current text"]
100. When two generations of one file have equal `st_mtime_ns`, as on a volume whose timestamps are coarser than the time between two writes of the original, a beside generation beats the plain name, and among beside generations the lexicographically greatest stamp wins. [unverified: the architect's order, since the writer defines none for a tie]
     - A stamp is the original's last-write time in UTC seconds at fixed width, so its lexicographic order is its time order. The stamp is part of the name, so no two beside generations of one file share one. [verified: `_branch-records-lib.sh:282-290`]
     - The writer makes a beside generation only when the plain name already holds other bytes, and replaces the plain copy only with a copy whose bytes extend it. On a tie the beside generation is therefore the later copy, unless a later version of the original again begins with the plain copy's bytes. [verified: `_branch-records-lib.sh:332-334`, `:353-364`, `:405-417`]
101. Skipping an archived session whose project directory and id were yielded, subagent files included, loses nothing only when the yielded copy holds every file the archived copy holds. That holds when Claude Code's retention sweep removes a session's files together. [unverified: the sweep is vendor behavior, and G2 records that its documentation was not read]
     - If the sweep removes each file once its own mtime ages out, a subagent file, which usually stops changing before its main transcript does, can go first. Until the main transcript follows, the live copy holds fewer files than the archived one and still wins, so a run in that window undercounts the session's subagent spend. [unverified: the architect's inference]
     - The architect reads rows 4 and 65 as standing either way. The live copy wins per project directory and session id even when it holds fewer files. The new doc section says so. Under a `cleanupPeriodDays` longer than a week, only a `pr-cost --record` capture inside that window carries the shortfall into a durable row. `cost-ledger --record` cannot, because it writes only the current week (`cost_ledger.py:600-604`). [unverified: the architect's reading of rows 4 and 65, not put to the engineer]
102. `review_rounds.py` stays in this plan's scope and joins its Critical files, with an archive-gap note on the `review-round-cost --pooled` refusal. anchors: root. [engineer-verified: "Add review_rounds.py (Recommended)"]
103. `period-cost-report/SKILL.md` stays in this plan's scope and joins its Critical files, edited at `:18` and `:55`, with a `/skill-review` pass before the commit. anchors: root. [engineer-verified: "Edit the skill (Recommended)"]
104. Both scan-gap refusals end with one note, `archived_sessions.ARCHIVE_GAP_NOTE`, saying a gap can also sit in the transcript archive and pointing at the new section. Each refusal's own advice checks only live `projects/` directories: the pooled refusal names `find <projects-dir> ! -readable` (`review_rounds.py:740-748`), and the capture refusal says "part of the scan root could not be read" of `account_dir / "projects"` (`routing_guard.py:1570-1577`). [verified: both refusals] Row 102's answer names the pooled refusal. The capture refusal's note extends it to the sibling refusal, in a file already in this plan's Critical files. [unverified: the architect's call, not put to the engineer]
105. A failed listing or `lstat` of any entry `archived_sessions_in` checks for a session maps the whole session to `GAP`, main file included, where a live session loses only the subagent files that fail to list or read (`scope.py:361-367`). A narrower `GAP`, over the failing entry alone, would let the readers' own subagent lookups find that file's plain name. That plain file can be older than a beside generation that went unchecked. [unverified: the architect's call] A caller that passes no `scan_gaps` drops such a session silently. `pr-cost` (`pr_cost.py:511`, `:812-814`) and `cost-ledger --record` (`cost_ledger.py:606`) are two such callers. A row either writes can therefore understate the session. [verified: none of those calls passes `scan_gaps`]
106. This plan goes ahead at its revised `Projected diff:` of about 2,460 changed lines without a further trim or a split. anchors: root. [engineer-verified: "Proceed at about 2,460 (Recommended)"]
107. Review rounds on this plan from round 18 on mark ADDRESS only a finding that would make an implementer build wrong code or a test that cannot fail, and log a wording or completeness finding as DEFER. anchors: root. [engineer-verified: "Narrow the review (Recommended)"]
108. `claude/.claude/scripts/tests/_period_cost_helpers.py` joins this plan's Critical files, holding the six helpers `test_transcript_period_cost_archive.py` and `test_transcript_period_cost.py` share. anchors: root. [engineer-verified: "Move them (Recommended)"]
109. `claude/.claude/scripts/tests/test_select_tests.py` joins this plan's Critical files, gaining cases for the `select-tests.py` import-edge mapping. anchors: root. [engineer-verified: "Add the cases (Recommended)"]
110. `claude/.claude/scripts/tests/_branch_records_helpers.py` joins this plan's Critical files, gaining the `root_ancestor_is_file` switch on `build_archive_env`. anchors: root. [engineer-verified: "Keep the helper edit"]
111. `pr-cost`'s default scope is its `--this-repo` arm with removed worktrees included, and so is its explicit `--this-repo`. Only an explicit `--projects` takes the glob arm. The removed-worktree arm adds to `git worktree list`'s slugs every slug name under the main worktree's `--claude-worktrees-` prefix, taken from each root's live listing. Under this plan it also takes those names from each root's kept archive's `slug_dirs`. So it reads a removed worktree's sessions even when only the archive holds them. [verified, after merging `main`: `pr_cost.py:797-798` sets `this_repo` when neither flag is given; `_resolve_pr_cost_scope` passes `include_removed_worktrees=True` (`pr_cost.py:539-545`); `scope.py:224-231`, `:855-871`]
     - Row 41 predates merging the `main` change that made this arm `pr-cost`'s default and widened it by live names only. [unverified: a review reports that change on `origin/main` and not an ancestor of the plan commit; the architect did not check it]
     - Taking the archived names too, as `routing-guard --capture`'s orphan-prefix test does (row 32), keeps the reach row 41 gave `pr-cost`'s default scope before the merge: a removed worktree's archived sessions. [unverified: the architect's call, extending row 32 by analogy, with no engineer answer on it recorded]
       - So the first `pr-cost --record` after updating can record merged PRs of any age whose sessions the archive holds, among the up to 1000 merged PRs `gh pr list` returns. [verified: `gh_cli.py:56`; `docs/pr-cost.md:266` after merging `main`]
       - A row recorded from a PR whose earlier sessions were swept before they were archived undercounts. No field marks it as an undercount, and its `earliest_surviving_activity_at` is the one field that bears on it. [verified, after merging `main`: `docs/pr-cost.md:95`, `:606`]
     - Every other command's `--this-repo`, `skill-invocation`'s default scope and the PR cost block's `cost --this-repo` still match exact names only, so row 99's wording stands for them. [verified: outside tests, `include_removed_worktrees=True` appears only at `pr_cost.py:544` after merging `main`; `pr-cost-section.sh:39`, `:47`]
     - `--this-repo`'s zero-match refusal under a top-level `--config-dir` runs before the widening and checks only live directories of `git worktree list`'s slugs, so it refuses a config dir holding only removed worktrees' sessions, live or archived. It sits in the `--this-repo` branch, so an explicit `--projects` glob does not reach it. [verified, after merging `main`: `scope.py:839-854`]
       - The `docs/pr-cost.md` sentence Critical files adds names this refusal for `pr-cost`'s repo scope, with an explicit `--projects` glob or `--all-accounts` as the way around it. [unverified: the `--all-accounts` workaround is relayed from a code review of this branch]
112. `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py` joins this plan's Critical files, switching its copies of the fixed `pr-cost` output text to the shared definitions in `_pr_cost_helpers.py`. anchors: root. [engineer-verified: "Add them to the plan (Recommended)"]
113. `claude/.claude/scripts/tests/test_transcript_pr_cost.py` joins this plan's Critical files, switching its copy of the recorded-accounts summary template to the shared definition in `_pr_cost_helpers.py`. anchors: root. [engineer-verified: "Add them to the plan (Recommended)"]
114. An archived session entry of a kind the writer does not make maps its session to `GAP`, as a failed `lstat` of that entry does. anchors: root. [engineer-verified: "Tick a gap (Recommended)"]
115. Row 114's scope and consequence beyond its quote. [unverified: the dispatching session's relay and reading, not the engineer's words]
     - The question, as the dispatching session relays it, asked about a wrong-kind archive entry that silently dropped its session with no gap tick. Its other options were "Document the silent drop" and "Decide later", and every option's text was agent wording.
     - A session entry is any entry Approach lists under "The entries it checks for a session". [verified: `archived_sessions.py:236-284`]
     - The live rule counts no gap for a non-regular `*.jsonl` (row 44; `_failed_transcript_read_is_gap`, `scope.py:354-364`), so the archive is stricter here than the live readers.
     - Whether the question named the consequence that Approach's Failures list gives for a session entry of a kind the writer does not make is unrecorded.
     - Row 94's linked-file cut stands on another reason: `archived_sessions_in`'s link case shows the session maps to `GAP`, and the iterators' `GAP` case pins what the merge does with one.
116. An entry directly under an account's `projects/` is a slug-level entry. One of a kind the writer does not make stays out of `slug_dirs` with no gap, and every session under it goes unread. [unverified: the dispatching session's call, not the engineer's]
     - Classification has no gap counter in reach, because it runs once per process and its kept result serves every later enumeration (row 82). Refusing there instead would end every reader over one stray non-directory file.
     - The lighter way to count a gap is for the kept `RootArchive` to carry the wrong-kind slug names, and for each enumeration whose scope names one to count a `project-dir` gap. It is set aside for a regular file at the slug level. [verified: `scope.py:342-347`, `archived_sessions.py:113-123`; the rest the architect's reasoning]
       - The live rule reads a non-directory project directory as an empty scope with no gap (`scope.py:342-347`).
       - A regular file at the slug level holds no session.
       - So under the default `--projects '*'` scope, a gap would make `review-round-cost --pooled` and `routing-guard --capture` refuse over a file that hides nothing.
     - A stderr count is set aside, as an archive line in the resolved-scope header is (Out of scope).
     - A slug-level FIFO or socket stays this row's call, not the engineer's, because row 117's question named only a link. [unverified: the architect's call]
     - A link to a directory there does hide the sessions behind it. Whether row 114's question covered that case is unrecorded. [unverified]
     — superseded by row117: the last bullet's "Whether row 114's question covered that case is unrecorded", for a link at the slug level
117. A slug-level link stays out of `slug_dirs` with no gap, and the plan and docs say so. anchors: root. [engineer-verified: "Keep it silent, documented (Recommended)"]
     - The question, as the dispatching session relays it, named only "a link sitting where a whole project folder belongs", which drops that slug's sessions with no gap. [unverified: the dispatching session's relay]
118. `docs/private-project-redaction.md` joins this plan's Critical files, recording that the pre-clearance of `pr-cost-section.sh` covers the archive its two calls now read. anchors: root. [engineer-verified: "Record re-clearance, add the doc (Recommended)"]
     - The question answered a review finding: the PR cost block's two calls read the account's never-pruned archive under each current worktree slug, while that pre-clearance (`docs/private-project-redaction.md:192-208`) says a diff that widens either call's scope reopens it. [unverified: the dispatching session's relay of the question]
     - The option's description was the dispatching session's proposal, not the engineer's words: add the doc to Critical files, record there that the archive corpus was reviewed for the wrapper's two calls, and add one test pinning which corpus the wrapper reads. [unverified]
119. `claude/.claude/scripts/tests/test_transcript_analysis_pr_cost_block_corpus.py` joins this plan's Critical files, holding the one test row 118's option description names. anchors: root. [engineer-verified: "Add the test file (Recommended)"]
     - The question asked whether this test file may join Critical files, and its other option was "Doc only, no test". The option's description was the dispatching session's proposal, not the engineer's words. [unverified: the dispatching session's relay]
     - A new file, because the test pins an invariant two modules share, `cost.py`'s and `subagent_mix.py`'s calls, which `.claude/rules/transcript-analysis-tests.md` files as `tests/test_transcript_analysis_<invariant>.py`. `test_transcript_analysis_archive_wiring.py` runs no healthy-archive case by its own docstring (`:3-4`), and `test_transcript_cost_archive.py` is `cost`'s seam alone. [verified]
     - A change to `pr-cost-section.sh` selects the scripts tests, this file included. [verified: `select-tests.py:797`]
120. Both PR cost block calls read only the active config dir's root, through the exact-name `--this-repo` branch, so they read that account's archive only under this checkout's current worktree slugs. Neither builds a redact map, whose label scan would parse every slug. [verified: `pr-cost-section.sh:39`, `:47`; `scope._resolve_cost_roots`' `--summary` root (`scope.py:1047-1048`); `subagent_mix.py:528-532`; `scope.py:869-872`; `cost.py:724-725`]
     - That no other parse in either command reaches a transcript outside that scope is the architect's reading, which row 119's test settles on its first run. [unverified]

**Mechanisms:**
- M1. `classify_root_archives` classifies one account's archive into five outcomes over G3's states, kept per config dir. anchors: row1, row6, row7, row14, row51.
- M2. Every entry point resolves all its roots' archives before its first read, and each result is kept for the process. anchors: row1, row15, row24, row42. It is heavier than resolving on demand, and Alternatives gives why lazy resolution, resolution only in `_resolve_project_scope` and resolution without keeping each fail.
- M3. A plain-path yield with a `corpus` registry from plain path to the picked generation, which `sessions --paths` and `review-trace`'s `###` line also print. anchors: row3, row9, row10, row71. It is heavier than yielding a generation's own path, and Alternatives gives why that and a read-time lookup in `corpus` fail.
- M4. A per-root merge: live sessions first, then the archived ones whose project directory and id that root's `account-N` has not yielded, with one set of those pairs per resolved root path. anchors: row4, row8, row51, row53, row65. A name-based live set needs the live listing, which `iter_sessions` does not expose, and a further scan root gives another `account-N` (row5).
- M5. Attribution and the ledger lookup match a path against the kept archives. anchors: row5, row11, row12. Decoding the account component accepts names no scanned account produced. Comparing encoded roots is wrong for a linked `projects` and costs a `realpath` per session.
- M6. An `lstat` kind check, when a session is listed, of each entry a reader opens or a reader's pattern matches for it, with the slug directory's kind taken at classification. anchors: row27, row60, row61, row62. It is the lightest form of the re-validation `_branch_records.py:10-11` asks of a reader, because the `lstat` that dates a generation also gives its kind. A re-check at open, a no-follow open and an owner check each guard only against the second writer row 60 sets aside.
- M7. `helpers.isolate_transcript_archive`, called from both test trees' conftests, plus the scripts conftest's `archive_free_env` at the two CLI spawns that inherit HOME. anchors: row13, row40. Two lighter primitives fail. An autouse HOME pin would also move every test's git global-config and `Path.home()` lookups [unverified: which tests rely on them]. A pin written in each conftest is a second copy of setup steps, which `CLAUDE.md`'s single-source rule bars. `helpers.py`'s size-table row bars only a helper one test tree uses (`code-file-size-exceptions.toml:491`), and both trees already import from it. `archive_free_env` serves only the scripts tree, so it goes in that tree's conftest, which its test files already import from.
- M8. The redact map, `_scan_root_transcripts`, `period-cost`'s containment and directory count, and both coverage warnings handle archived sessions. anchors: row11, row15, row29, row64, row66. Each is a sibling that would otherwise crash, refuse, miscount or fall silent when archived sessions are in scope.
- M9. A new module holds the archive's filesystem code. anchors: row16.
- M10. One canonical doc section, with elsewhere only the claims this PR makes false changed, `cost_ledger.py`'s three "live corpus" strings included. anchors: root, row69.
- M12. `_capture_scope`, and `_resolve_project_scope`'s `include_removed_worktrees` arm that `pr-cost`'s repo scope runs, take orphaned-worktree slug names from the kept archive as well as the live listing. anchors: row32, row111. Only the name source changes, because the exact-name merge already reads an archived slug the list names. Running capture through a `--projects`-style glob over the prefix would also change which live directories it reads.
- M13. Under `pr-cost --all-accounts --record`, a non-exiting classification before the `gh` calls. Each refusing account then skips its scan at the top of its loop step and takes the archive skip just before its machine identity is resolved, its line built inline as the loop's other skip lines are. anchors: row33, row34, row38, row75. Skipping at the top of the loop step would take a not-opted-in account out of the skip `docs/pr-cost.md:212` describes. Moving every account's scan below the opt-in check would change what a not-opted-in account prints today. Two lighter primitives fail. Catching `SystemExit` around each account's `_resolve_project_scope` would also swallow that call's other exits, after a refusal line that says no report was written. Resolving with exit, as every other run does, ends the whole run, which row 33 rules out.
- M14. An archived session records a `session-file` gap when its `lstat` or listing fails, or when one of its entries is of a kind the writer does not make. `_unyielded_archived_sessions` drops a session first when it was already yielded, so a live copy that wins records no gap. A slug-level entry of the wrong kind records no gap and prints nothing. anchors: row26, row44, row114, row116, row117. Reporting that slug-level entry fails as Alternatives states.
- M15. Both coverage warnings date the earliest live record, say in a clause true with or without an archive that archived sessions before it are counted, and fire for an account with no live dated record, `period-cost`'s for any window length when an archived record falls in the window. anchors: row35, row46, row70, row73.
- M16. Both scan-gap refusals end with one note from `archived_sessions.py` that names the archive. anchors: row44, row102, row104. A doc sentence alone fails, because the refusal's own advice, which checks only live `projects/` directories, is all an operator who meets it reads.
- M17. One test per PR cost block call, run in process through `cli.main` with the arguments read from `pr-cost-section.sh`, asserting the exact set of transcripts it parses. anchors: row118, row119, row120. Three lighter primitives fail.
  - Spelling the arguments out in the test makes a second copy of the arguments `test_pr_cost_section.py` asserts (`:64`, `:67`), which `CLAUDE.md`'s single-source rule bars, and it misses a widening made in the wrapper's own flags.
  - Asserting the printed figures instead ties the test to both output formats, and misses a read that adds nothing to a figure.
  - Running the real wrapper end to end needs a git checkout on the branch, the disclosure setting and a HOME per spawn, to prove what the in-process run with the wrapper's own arguments proves.

## Critical files

Code, all under `claude/.claude/scripts/` except where a path says otherwise:
- `transcript_analysis/archived_sessions.py` (new):
  - `RootArchive`, `ArchivedSession` and `GAP`;
  - `classify_root_archives` and `resolve_root_archives`, with their results kept per config dir;
  - the stamp pattern, and the newest-generation pick with its tie rule;
  - `archived_sessions_in` and `scanned_archive_for`;
  - each refusing outcome's cause, exit code and refusal line, as constants;
  - `ARCHIVE_GAP_NOTE`, built from the refusal lines' doc pointer.
  - Its module docstring says in one line when entries are checked.
- `transcript_analysis/scope.py`:
  - `_archive_home`, `resolve_transcript_archives`, `classify_transcript_archives` and `iter_root_sessions`;
  - `_iter_archived_root_sessions`, with its set of yielded project directory and id pairs per resolved root path;
  - `_unyielded_archived_sessions`;
  - the two iterators as plain functions;
  - the exact-name branch's archive read for a root it skips live;
  - `_resolve_project_scope`'s `include_removed_worktrees` arm with the archive's slug names (row 111);
  - the zero-match refusal's two-sentence tail, as Approach gives it (row 111);
  - the changes at `:694`, `:889` and `:948`.
  - Reuse `_list_dir_recording_gaps`, `_failed_transcript_read_is_gap` and the `_SCAN_GAP_*` tags.
  - Docstrings this change makes false:
    - `_iter_glob_scoped_sessions` drops its clause that every other single-root caller calls `iter_sessions` directly for its flat sort (`:450-452`).
    - `_scan_root_transcripts`' summary line (`:890`) also counts the root's archive.
    - `_root_index_for_path`'s summary line (`:949`) also names the root whose kept archive holds `jsonl`, and `:956` drops "`resolved.parents` alone covers every case".
    - `_resolve_project_scope`'s `include_removed_worktrees` paragraph says the arm also takes each root's archived slug names.
- `transcript_analysis/corpus.py`: `_ARCHIVED_GENERATIONS`, `_register_archived_generation` and `generation_path`, used at `:108`.
- `transcript_analysis/review_ledger.py`: `_archive_home` removed, `LedgerArchive` defaulting to `scope._archive_home()`, and `_config_dir_root_for_session`'s archived branch. Its docstring (`:32-36`) states the three-parents layout for a live path only, and gains one line: an archived path takes its kept archive's config dir, because three parents up is its account directory.
- `transcript_analysis/period_cost.py`: `_contained_sessions`' archived acceptance and directory count by name, `_period_stream_totals`' coverage exclusion and coverage start, `_coverage_gap_date`'s window-end date, and the coverage texts at `:1337-1338` and `:1669-1670`. Docstrings this change makes false:
  - `_period_stream_totals`' (`:578`) says it reads the kept archives as well as the records;
  - `_contained_sessions`' (`:615`) says it also yields a session under a scanned archive;
  - `_coverage_gap_date`'s (`:1503`) names the window-end date it gives when only archived records are dated.
- `transcript_analysis/cost.py`: the coverage exclusion at `:823-830`, its comment (`:823-825`) then naming the earliest live turn, the reworded warning at `:933-935`, and the warning for an account with no live dated turn.
- `transcript_analysis/cost_ledger.py`: the three "live corpus" strings at `:374`, `:393` and `:714`, reworded as Approach gives them.
- `transcript_analysis/pr_cost.py`: the archive classification or resolution before `:791`, a refusing account's scan bypass at the top of the account loop (`:808-823`), its archive skip just before `:951` with its line built inline beside the three at `:893-897`, `:916-920` and `:937-941`, and `archive_refused` in the exit at `:1240`. The help's default-mode sentence stays as merged (row 111).
- `transcript_analysis/routing_guard.py`: `_capture_scope` (`:940-957`) resolves the root's archive, adds its orphaned-worktree slug names and counts them. The scan-gap refusal (`:1573-1577`) ends `Nothing was published.` followed by `archived_sessions.ARCHIVE_GAP_NOTE` (row 104).
- `transcript_analysis/review_rounds.py` (row 102): `_POOLED_SCAN_GAP_REFUSAL` (`:740-748`) ends with `archived_sessions.ARCHIVE_GAP_NOTE`.
- `transcript_analysis/redaction.py`: `:95` through `scope.iter_root_sessions`, and its docstring at `:81` naming that call. `_build_redact_map`'s multi-root branch (`:154-165`) numbers the union of labels once per ordinal, and its docstring's sentence at `:130` says so.
- `transcript_analysis/skill_invocation.py`: `:111` through `scope.iter_root_sessions`.
- `transcript_analysis/user_input.py`: `:162` through `scope.iter_root_sessions`.
- `transcript_analysis/sessions.py`: `:48` and `:53` print `corpus.generation_path(...)`, and the `--include-subagents` help at `:72` drops `*.jsonl`, as Approach gives it.
- `transcript_analysis/review_trace.py`: `:861` prints `corpus.generation_path(jsonl)` (row 71).
- `select-tests.py`: `_REVIEW_BENCH_SCRIPTS_DEPENDENCIES` (`:150`) gains `transcript_analysis/archived_sessions.py` and `_branch_records.py`, as `test_select_tests.py:993-1056` requires once `scope.py` imports them.

Test support:
- `claude/.claude/tests/helpers.py`:
  - `ARCHIVE_FREE_HOME`, the absolute path `/nonexistent/archive-free-home`, which no test creates;
  - `isolate_transcript_archive(monkeypatch)`, which pins `scope._archive_home` to it and empties the kept archives and the generation registry.
- `claude/.claude/scripts/tests/conftest.py`:
  - `_pin_transcript_corpus_lookups` calls `isolate_transcript_archive`, and its docstring says so in one line;
  - `archive_free_env(env=None)`, which returns a copy of `env` (default `os.environ`) with HOME set to `helpers.ARCHIVE_FREE_HOME` when `env` has no HOME or the inherited one (`os.environ.get("HOME")`). A HOME the caller chose stays, as at `test_transcript_cli_bootstrap.py:1238` and in its `_routing_guard_env` (`:1358-1359`).
- `evals/conftest.py`: an autouse fixture calls `isolate_transcript_archive`.
- `claude/.claude/scripts/tests/_branch_records_helpers.py`: `build_archive_env` gains one keyword switch, `root_ancestor_is_file`, default False, and every existing caller keeps the default.
  - When set, it writes a regular file at the first component of the archive root's path under HOME, and it requires `create_root=False`.
  - `_transcript_archive_helpers.py`'s `beneath-a-file` root state sets it. `test_transcript_archived_sessions.py` uses that state in the outcomes parametrization's `regular-file-above-the-root` case and in `test_a_regular_file_above_the_root_is_no_archive_and_resolving_does_not_exit`. Both prove a regular file above the root gives `none`, not an `unmounted` refusal, which covers `_outcome_of_unmarked_root`'s `NotADirectoryError` arm.
- `claude/.claude/scripts/tests/_transcript_archive_helpers.py` (new): one builder, which every new test file seeds through.
  - It calls `_branch_records_helpers.build_archive_env` only for HOME and the archive root, over a scratch config dir of its own. A test's config dir never goes there, because that function requires one strictly below its base and rewrites its `claude-config.toml` (`_branch_records_helpers.py:166`, `:169`), where the `routing-guard` and `pr-cost` fixtures keep their `pr_cost_recording` line.
  - Each account is the directory `archive_root(env) / account_component(config_dir)` for a config dir the caller passes, such as `fake_projects`' `tmp_path`, or one the builder makes. It never writes a config dir's `claude-config.toml`, which the readers do not read (row 6).
  - It writes slugs, sessions, beside generations at explicit `os.utime(ns=...)` mtimes, and subagent files. A beside generation's stamp comes from `_branch_records_helpers` (`STAMP_DATE_FORMAT`, `TRANSCRIPT_STAMP`, `SECOND_MTIME_STAMP`), their one home, never from `archived_sessions.py`'s pattern.
  - It can build the archive root as a link, an account directory as a link, and a config dir whose `projects` links to another config dir's.
  - It pins `scope._archive_home` to its HOME.
  - It holds one errno injector, which both new archive test files use. It patches `os.lstat`, `os.stat`, the directory-listing primitive `archived_sessions.py` calls, the live root listings at `scope.py:328` and `:427`, and the `open`s at `corpus.py:108` and `scope.py:941`. It raises the named errno only for the paths a test names, and can return a named directory's listing in a stated order.
  - It holds the values more than one test file must keep equal, each spelled out from this plan's text and never imported from the code under test:
    - the three causes, the exit codes 2, 1 and 1, the doc path `docs/transcript-analysis.md` and the cited heading `Archived transcripts`;
    - the three refusal lines, each built from its cause, that doc path and that heading, and the archive-gap note built from that doc path and heading;
    - the COVERAGE WARNING sentence, the report-note sentence and `cost`'s two warnings, each with its placeholders;
    - the banner prefix `DO NOT PUBLISH`, never taken from `_correction_candidates_helpers.BANNER`, which is `scope`'s own constant.
  - It also holds the `pr-cost` archive skip-line builder, which only `test_transcript_pr_cost_archive.py` calls. It sits here because it builds its line from the causes, doc path and heading above.
- `claude/.claude/scripts/tests/test_transcript_cli_bootstrap.py`: `_run` (`:34-46`) builds its env through `archive_free_env`.
- `claude/.claude/scripts/tests/test_transcript_review_rounds.py`: the spawn's env at `:5386-5390` goes through `archive_free_env`, and the pooled scan-gap refusal test at `:5053-5068` also asserts stderr holds the shared helper's archive-gap note.
- `claude/.claude/scripts/tests/test_transcript_package_module_prefixes.py`: `TEST_FILES` gains each new test file that imports `transcript_analysis`, which is every new one but the `iter_sessions` caller test, and `PRODUCTION_MODULES` gains `archived_sessions.py`.
- `claude/.claude/scripts/tests/test_transcript_review_ledger_copies.py`: `:39-40` binds `scope._archive_home` at import, and `:567-568` patches `scope`.
- `claude/.claude/scripts/tests/test_transcript_analysis_multi_root_scope.py`: `:439-455` spies on `scope.iter_root_sessions` instead of `corpus.iter_sessions`.
- `claude/.claude/scripts/tests/test_transcript_period_cost.py` (`:2869`, `:3145`, `:5255`, `:5257`) and `claude/.claude/scripts/tests/test_transcript_cost.py` (`:1040`, `:1082`, `:1099`): the existing coverage assertions take the new wording from the shared helper's sentences.
- `claude/.claude/scripts/tests/test_transcript_cost_ledger.py`: the read-mode test's docstring (`:104`) and its heading assertion (`:117`) take `cost_ledger.py`'s new heading.
  - No other test file asserts that heading, so this file spells it out itself rather than through the shared helper.
  - The test's name keeps `live_week`, because the one session it writes is live.

Tests, each layer proving only what it owns. Every refusal line, cause, exit code and coverage sentence is spelled out once in `_transcript_archive_helpers.py`, never imported from the code under test. Every listing, `lstat` or read failure is injected by errno through that module's one injector, so it runs as root, and each injected errno reaches only the call it names.
- `claude/.claude/scripts/tests/test_transcript_shared_fixtures.py`: a class-scoped fixture fills one kept archive and one registry entry before the autouse fixture runs, as `TestAutouseIsolationAppliesTheCorpusPin` does (`:35-48`).
  - In the test body both are empty, and `scope._archive_home()` returns `helpers.ARCHIVE_FREE_HOME`.
  - One parametrized test, with HOME first set through `monkeypatch`: `archive_free_env` gives `ARCHIVE_FREE_HOME` for an env with no HOME, for one with the inherited HOME and for the default form, and keeps a HOME set to another path.
    - In every case the returned mapping is a different object, and the passed mapping equals its pre-call snapshot.
    - For the default form, `os.environ.get("HOME")` is unchanged after the call.
- `claude/.claude/scripts/tests/test_transcript_archived_sessions.py` (new, the module's own file):
  - One parametrization over the outcomes: one case per `archive_subtree` state, a missing config dir giving `none`, and the `unmarked` split, where nothing at the root gives `none` and a dangling link or an empty directory gives `unmounted`.
  - One parametrization over classification's three I/O failures: an injected `EACCES` on the config dir's `stat`, a failed subtree listing, and an injected `EIO` on one slug entry's `lstat` after a successful listing, each give `unreadable`.
  - A root spelled relative, `Path(<config dir name>) / "projects"`, with the cwd moved to the config dir's parent and the archive built for the config dir's absolute path. The outcome is `present`, not `unresolvable`, with the `projects/` path and `slug_dirs` the builder made, and the kept `RootArchive`'s config dir is that absolute path. It compares with the builder's paths, because a second call with the absolute spelling would return this kept result.
  - `archived_sessions_in`:
    - one parametrization over the generation picked: a newer beside generation over the plain file, a plain file newer than its beside copy, and, at one `st_mtime_ns` shared by the plain file and two beside generations, the beside generation whose stamp sorts last. The tie case runs with the slug listing in ascending and in descending name order, set through the injector, so a pick that keeps the first or the last tied name listed fails one order;
    - two sessions in one slug (row 114):
      - one whose plain `<id>.jsonl` is a link, with a newer regular beside generation of that same file, maps to `GAP`;
      - another, under its own id and with only regular entries, maps to an `ArchivedSession`;
    - one parametrization over its failures: an `lstat` of a subagent file raising `EIO` maps its session to `GAP`, and a failed slug listing gives `None`.
  - `classify_root_archives` returns a refusing root's outcome without exiting, and a later `resolve_root_archives` over that root exits with its refusal.
  - `scanned_archive_for` holds a path under a scanned archive, and gives `None` for a live path of the same account, which the coverage exclusions rely on.
  - One writer-agreement case through `_branch_records_helpers` (`build_archive_env`, `seed_transcripts`, `run_lib`). The real writer copies each file at its relative name (`_branch-records-lib.sh:351`, `:453`). Its steps, in order:
    1. Seed one session with a main file and, under `<id>/subagents/`, a `.jsonl` and a `.meta.json`.
    2. Archive the slug with the real writer.
    3. Append to the main file.
    4. Rewrite the subagent `.jsonl` with bytes that do not start with its old ones.
    5. Set the main file and the subagent `.jsonl` to `SECOND_MTIME`.
    6. Archive the slug again.
    7. Delete the originals.
    8. Then `archived_sessions_in` maps the session to an `ArchivedSession`, not `GAP`, with:
       - the main file's plain name as its newest generation, because the writer renamed the longer copy over it (`:332-334`);
       - the subagent file's beside copy, stamped `SECOND_MTIME_STAMP`, as that file's newest generation.
  - The three refusals as one table, with exit codes 2, 1 and 1, nothing on stdout, and stderr exactly the refusal line.
- `claude/.claude/scripts/tests/test_transcript_scope_archive.py` (new, `scope.py`'s archive seam):
  - The merge, through `_iter_archived_root_sessions` with explicit inputs. Live and archived copies hold different marker records.
    - One parametrization over `include_subagents`: a newer beside generation's records are yielded, `corpus.generation_path` returns the newer subagent beside generation for that subagent's plain path, and a later `corpus._read_session_file_partitioned(plain path, True)` returns both generations' records.
    - One parametrization over the newest main generation's read: a regular beside copy beside a readable plain file, whose `open` the injector fails naming only the beside path, is not yielded and records a `session-file` gap; a regular, readable newest generation that holds no record is not yielded and records no gap.
    - An archived session whose id was yielded live under another slug is yielded (row 65).
  - One parametrization over `_iter_scoped_sessions` and `_iter_glob_scoped_sessions`, each passed a `Counter` as `scan_gaps`, as `test_transcript_scope_scan.py:216-260` does for live gaps. Each case also holds a healthy archived session.
    - An archived slug listing that fails by injected errno gives exactly one `project-dir` gap.
    - A `GAP` session gives exactly one `session-file` gap.
    - A session held live and archived, whose archived copy maps to `GAP` by the same injection as the case above, gives no gap, and its live copy is yielded. Before the iterator runs, the case asserts that `archived_sessions_in` maps that id to `GAP`, so an injection that misses fails it.
    - A root whose live `projects/` is absent gives no gap.
    - A root whose live listing fails by injected errno gives exactly one `root` gap.
    - Each case yields the healthy archived session, and each case run with `scan_gaps=None` completes and yields it.
  - One parametrization through `_resolve_project_scope` over its `--this-repo`, single-root and multi-root branches, built by the shared builder, with one case each. The single-root and multi-root cases select by a `--projects` glob.
    - Each case's account holds a session live and archived with different records, a live file with no record beside its archived copy, and an archived-only session under a selected slug with no live directory.
    - Its archive also holds a slug the case's selection does not match, and an account outside the case's roots archives a session under a selected slug.
    - Each case asserts:
      - the live copy wins;
      - the empty live file does not block its archived copy;
      - the archived-only session is yielded at its plain path;
      - nothing from the unmatched slug or the unscanned account is yielded;
      - the yield order is live sessions first, then archived ones by slug and then id.
  - Per branch, only its slug selection:
    - `--this-repo` matches exact names, in the shape of a worktree re-created at its old path;
    - the single-root and multi-root branches use `fnmatchcase` against the glob.
  - `_resolve_project_scope`'s `include_removed_worktrees` arm and the `--this-repo` zero-match refusal (row 111):
    - an archived-only session under a removed worktree's slug, which `git worktree list` does not name, is yielded at its plain path, and the scope label counts its project directory;
    - over an unmarked archive root with one live session, the arm exits with the `unmounted` refusal before it lists a root or reads a session;
    - under a top-level `--config-dir` whose archive alone holds the worktree slug, `--this-repo` exits 1, and its line ends with the two sentences Approach gives for that refusal, then the shared helper's doc pointer.
  - One parametrization over a plain and a linked archive root, across two accounts: id X live in A and archived-only in B is read from B, and a slug and id both accounts archive is read from each. `_root_index_for_path` maps each archived path to its own account's root, so each attributes to its own `account-N`.
  - Two config dirs whose `projects` link to one directory, each with its own archive, with roots built by the real `_resolve_cost_roots`, parametrized over `_iter_glob_scoped_sessions` and `_iter_scoped_sessions`, the second with a slug list naming the shared slug. Each copy of each session holds its own marker record.
    - Session L is live there and in both archives, B is in both archives only, and S is in the second archive only, all under the shared slug.
    - The stream yields L, B and S once each: L with the live marker, B with the first archive's and S with the second archive's.
    - Each yielded path maps through `_root_index_for_path` and `_redaction_ordinals` to one ordinal.
  - `_scan_root_transcripts`:
    - counts an archived-only session once, and does not count the archived copy of a live file it opened that holds no record, which the merge would read;
    - one parametrization over an unreadable session, the injector naming one path:
      - a failed probe `open` of an archived session whose newest main generation is a beside copy beside a readable plain file, failing on the beside path, counts as skipped;
      - over a root holding one session, a failed probe `open` of a live file beside a readable archived copy, failing on the live path, counts as 2 scanned and 1 skipped;
      - over a root holding one session, a live file beside an archived copy mapped to `GAP` by an injected `EIO` on its subagent file's `lstat` counts as 1 scanned and 0 skipped;
      - over a root holding one session, an archived-only session mapped to `GAP` the same way counts as 1 scanned and 1 skipped.
    - One case is parametrized over a `slugs` list and a `projects_glob`, each selecting slugs A and B, over an archive that also holds a session under a slug C neither selects, with one id live under A and archived under B (rows 64, 76). It counts that id twice, once live and once archived, and nothing under C.
- `claude/.claude/scripts/tests/test_transcript_analysis_archive_wiring.py` (new, every entry point):
  - One parametrized test through `cli.main`, each case with one live session, so the spy below sees any read that precedes the refusal. Its cases:
    - `cost`, `period-cost`, `user-input` and `sessions`, and `skill-invocation` on each of its three branches, each over an unmarked root;
    - `cost --config-dir <second config dir>` over two roots, with the second-scanned root's account directory a link, so a root resolved only when its turn comes would print the first root's `scanning root` line before refusing.
  - Its assertions, for every case:
    - the exit code is 1;
    - stderr is exactly that case's refusal line, `unmounted` or `unreadable`;
    - stdout is empty;
    - a spy on `corpus._parse_jsonl_records` records no call.
  - `routing-guard --capture`, `pr-cost` and `cost-ledger --record` take their refusal cases in their own test files, beside the fixtures their runs need.
  - Reading the archive is tested per branch and per module, so this file runs no healthy-archive case.
  - `helpers.heading_texts` of the file the shared doc-path constant names holds the shared heading constant, the heading every refusal cites (row 48). Dispatch 2 adds this test with the section.
- `claude/.claude/scripts/tests/test_transcript_analysis_iter_sessions_callers.py` (new, a structural test over package source, in the shape of `test_transcript_analysis_cost_import_direction.py`): it parses each `transcript_analysis/*.py` with `ast`, and the set of (file, enclosing function) pairs of every `iter_sessions` call, by bare name or as an attribute, equals `{("scope.py", "iter_root_sessions")}` (M2). The parsed files include `skill_invocation.py`, `redaction.py` and `user_input.py`.
  - A seeded-violation control: a parsed snippet that calls `corpus.iter_sessions` and bare `iter_sessions` outside `iter_root_sessions` makes the detector report both.
  - Its docstring names the gap in one line: a raw `glob`, `iterdir` or `scandir` of a projects root is not modelled.
  - It imports no `transcript_analysis` module, so `TEST_FILES` leaves it out (`test_transcript_package_module_prefixes.py:556-567`). Listing it would fail that file's attribute-read check (`:505-515`).
- `claude/.claude/scripts/tests/test_transcript_pr_cost_archive.py` (new, `pr_cost.py`'s archive seam, row 93): one class of its own, `TestPrCostArchive`, holding three tests. It imports its fixtures from `_pr_cost_helpers.py` and the scripts conftest, as `test_transcript_pr_cost_gh.py:16-28` does.
  - Two tests under `--all-accounts --record`, each over two accounts built by the shared builder.
    - Both accounts opted in, parametrized over three refusals:
      - one account's archive account directory is a link;
      - the archive root is unmarked, which refuses both (row 87);
      - `scope._archive_home` is pinned to a relative path after the builder runs, which refuses both as `unresolvable`, the one outcome whose own exit code is 2.
      - Its assertions:
        - each account that does not refuse records its row, which holds vacuously for the two ids that refuse both;
        - each refusing account:
          - setup: it is opted in through `_opt_in_pr_cost` alone, which seeds no machine identity (`_pr_cost_helpers.py:320-321`);
          - assertions: after the run its ledger bytes are unchanged, and its config dir holds no machine-identity file;
          - the bug they catch: a skip placed after `_resolve_machine_identity` (`pr_cost.py:957`);
        - stderr holds each refusing account's skip line, spelled out with its `account-N` and its cause, `unreadable`, `unmounted` or `unresolvable`;
        - the summary counts each as skipped, and the run exits 1, not 2.
    - One opted-in account with a healthy archive, and a second account whose archive account directory is a link, parametrized over the second account's skip reason (row 75). In each case the run returns without exiting, the opted-in account records its row, and stderr holds no archive skip line.
      - Not opted in: stderr holds the `not opted in` line, and the summary reads `recorded 1 of 2 declared accounts (1 not opted in, 0 skipped)`.
      - Opted in with its ledger path inside a git working tree: `ledger_common._ledger_path_is_git_tracked` is patched through the module attribute, as `_correction_candidates_helpers.py:266` does, to return True only for the second account's ledger path. Stderr holds a line containing `ledger path is inside a git working tree`, and the summary reads `recorded 1 of 2 declared accounts (0 not opted in, 1 skipped)`.
  - One parametrization over single-account `pr-cost --record` and two-account `pr-cost --all-accounts` without `--record`, through `_pr_cost_helpers._fake_pr_cost_subprocess_run`, each with one live session and an unmarked root. Its assertions:
    - the exit code is 1;
    - stderr is exactly the `unmounted` refusal line;
    - stdout is empty;
    - the fake records no `gh` call;
    - a spy on `corpus._parse_jsonl_records` records no call;
    - the ledger's bytes are unchanged.
- `claude/.claude/scripts/tests/test_transcript_cost_ledger_record_gates.py` (row 85): one test in `TestCostLedgerSentinelGate`.
  - That class's `--record` refusal tests already run `_cost_ledger_report` over `cost_ledger_enabled` and `cost_ledger_file`. The module docstring's "every path where --record must refuse" therefore stays true unedited.
  - The test is one `--record` run through `_cost_ledger_report` over `cost_ledger_enabled` and an unmarked archive root built by the shared builder. That fixture's seeded machine identity leaves the run nothing to create before its scan (row 67).
  - A ledger seeded with one row sits at the patched ledger path.
  - One live priced turn in the run's week is seeded as `test_transcript_cost_ledger.py`'s `TestCostLedgerAutoCreate` seeds it (`:576-593`), timestamped `2026-06-01` with the run dated `date(2026, 6, 3)`, so a run with no refusal would append a row.
  - The run exits 1, stdout is empty, and stderr is exactly the `unmounted` refusal line.
  - The ledger's bytes are unchanged, and the paths under `tmp_path` match their pre-run snapshot, so no ledger write, lock file or directory precedes the refusal.
  - The file has 548 lines today, so with this test it stays under the 1,000-line limit and needs no size-table row.
- `claude/.claude/scripts/tests/test_transcript_routing_guard_capture.py`: `TestScope` gains two tests beside `:2382`, each over the `world` fixture (`:140`) with its config dir archived through `_transcript_archive_helpers`.
  - An orphaned worktree slug only the archive holds is captured, and a sibling fork slug only the archive holds reads `missing (no-records)`. A wanted slug both live and archived counts twice in `project_dir_count`, once per directory.
  - With the archive root unmarked, the exit code is 1, stdout starts with the shared helper's banner prefix, stderr is exactly the `unmounted` refusal line, and a spy on `corpus._parse_jsonl_records` records no call.
  - The existing scan-gap refusal test (`:2460-2473`) also asserts stderr holds the shared helper's archive-gap note.
- `claude/.claude/scripts/tests/test_transcript_period_cost_archive.py` (new, `period-cost`'s archive seam):
  - An archived record older than the window start, under a slug the live corpus also holds, leaves COVERAGE WARNING dated at the earliest live record. The warning and the report note read the shared helper's sentences exactly, and the slug counts as one project directory.
  - Parametrized over a one-day window and a window of several days, an account with no live dated record and an archived record in the window gets COVERAGE WARNING and the note, dated the day after `--until` (row 73). Only the longer window tells the day after `--until` from the window start plus one day. The warning needs that record's usage in the window, so this case also fails when `_contained_sessions` drops an archived session.
- `claude/.claude/scripts/tests/_period_cost_helpers.py` (new, row 108): the helpers `test_transcript_period_cost_archive.py` shares with `test_transcript_period_cost.py`, with the constants and functions they depend on, imported by both.
- `claude/.claude/scripts/tests/_pr_cost_helpers.py` (rows 112, 113): two line builders, after the file's other output-line builders and just before `_NO_ACTIVITY_ACCOUNT_SKIP_STEM` (`:297`).
  - `_not_opted_in_skip_line(ordinal)` returns `pr-cost: account-<ordinal> is not opted in (pr_cost_recording) -- skipped, see docs/pr-cost.md`, the `--all-accounts` skip line at `pr_cost.py:1009-1010`.
  - `_all_accounts_summary_line(recorded, declared, not_opted_in, skipped)` returns `pr-cost: recorded <recorded> of <declared> declared accounts (<not_opted_in> not opted in, <skipped> skipped)`, the summary at `pr_cost.py:1363-1364`.
  - Each spells its words out and imports nothing from `pr_cost`, per `test-conventions/SKILL.md` § "6. Test data".
  - Each is a two-line function with no docstring, as `_force_refusal_line` (`:279-280`) is. The file grows from 982 lines to about 990, so it needs no size-table row. A count over 1,000 stops dispatch 1, which reports the count to the main session rather than adding a row or splitting the file.
  - The ledger-path text gets no builder. Its two forms are separate lines: the per-account skip at `pr_cost.py:1030` and the single-root refusal at `:1037`. Each form has one asserting test file, `test_transcript_pr_cost_archive.py` and `test_transcript_pr_cost.py` respectively. Rewording one form would not have to reword the other, so they are not one fact, and each stays inline in its one file.
- `claude/.claude/scripts/tests/test_transcript_pr_cost_gh.py` (row 112), `claude/.claude/scripts/tests/test_transcript_pr_cost.py` (row 113) and `test_transcript_pr_cost_archive.py` import the two builders, and each assertion below switches to them, keeping its `in` check:
  - `test_transcript_pr_cost_gh.py`: the not-opted-in line at `:546`, and the summary at `:547`, `:562`, `:591`, `:619`, `:654`, `:731`, `:771`, `:803`, `:894` and `:1016`;
  - `test_transcript_pr_cost.py`: the summary at `:907`, `:1867` and `:3577`, and the not-opted-in line at `:2309`;
  - `test_transcript_pr_cost_archive.py`: the summary at `:99`, `:132` and `:135`, and the not-opted-in line at `:131`.
  - `:1867` and `:2309` assert a prefix today and move to the full line. An account that records a row adds only to `recorded` (`pr_cost.py:1352-1359`), so `:1867`'s two of two is `_all_accounts_summary_line(2, 2, 0, 0)`. `:2309` becomes `_not_opted_in_skip_line(2)`.
  - Row 113 names only the summary. `:2309` switches too, because `CLAUDE.md`'s single-source rule bars a third test file's copy of a line the other two take from the shared builder.
  - Not copies, so unchanged:
    - `test_transcript_pr_cost.py:1027` and `test_transcript_pr_cost_archive.py:134`, the two ledger-path forms above;
    - `test_transcript_pr_cost_export.py`'s asserts of `pr-cost-export`'s own not-opted-in line (`pr_cost_export.py:223`);
    - the capture tests' asserts of `routing-guard`'s own opt-in refusal (`routing_guard.py:576`).
- `claude/.claude/scripts/tests/test_select_tests.py` (row 109): cases for the `scope` to `archived_sessions` to `_branch_records` import edge that `select-tests.py` follows.
- `claude/.claude/scripts/tests/test_transcript_cost_archive.py` (new, `cost`'s archive seam):
  - one parametrization over its two warnings, each run under default redaction with the warning's `{label}` `account-<K>` (row 72): the earliest-turn warning ignores an archived record and reads the shared helper's sentence exactly, and under `--since` an account whose only dated turns are archived gets the shared helper's `no live turn found` warning;
  - one in-process `cost` run with default redaction over two accounts. Its fixture:
    - one account holds a project only its archive has, under a slug with no live directory;
    - that project's one session id is also live under another slug of the same account.
    - The run is parametrized over `--projects '*'` and `--projects <that slug>` (row 66).
    - Each run exits 0 and labels that project's row `account-<K>/private-project-<N>`, so `cost`'s own enumeration and the redact map agree.
    - Under `'*'`, the run also passes `--by-project`, and the project's raw label, which its slug contains, appears nowhere on stdout or stderr (row 72).
    - The narrowed run's scope header prints the glob its operator typed (`scope.py:702`, `:755`), so that run asserts only the label above.
- `claude/.claude/scripts/tests/test_transcript_analysis_pr_cost_block_corpus.py` (new, the PR cost block's corpus, rows 118 to 120): one test, parametrized over the two `transcript-analysis.py` calls `pr-cost-section.sh` makes.
  - It takes each call's arguments from the wrapper itself (`:39`, `:47`): the words between `transcript-analysis.py"` and `2>/dev/null`, split by `shlex.split`, with the `$branch` word replaced by the fixture's branch name. It fails unless it finds exactly two calls, one `cost` and one `cost-counts`. So a flag added to either call runs here too, and a third call fails it.
  - Each case runs `cli.main` in process with those arguments, set up as `test_transcript_analysis_archive_wiring.py` sets up its entry points:
    - `CLAUDE_CONFIG_DIR`, `scope.config_dir` and `scope.PROJECTS_DIR` name the active config dir;
    - `scope._repo_scoped_project_slugs` returns the main checkout's slug first, as `_with_removed_worktree_slugs` requires (`scope.py:229`), then one current worktree's slug, both from `scope._path_to_project_slug`.
  - Its fixture is built through `_transcript_archive_helpers.py`. Every session holds one assistant record on the fixture's branch, so only scope decides what is read:
    - read: a live session and an archived session, under the current worktree's slug;
    - not read: an archived session under a removed worktree's slug with the main checkout's `--claude-worktrees-` prefix, which only `pr-cost`'s repo scope reads (row 111);
    - not read: an archived session under an unrelated slug;
    - not read: a second account, declared through `TRANSCRIPT_CONFIG_DIRS_FILE`, with a live and an archived session under the current worktree's slug.
  - Each case asserts that `cli.main` returns, and that the set of paths `spy_on_parsed_reads` records is exactly the two read sessions' paths.
  - Its module docstring says in one line that it pins the sessions the wrapper's two calls parse, from the corpus `docs/private-project-redaction.md` § "This repository, one account" pre-clears for the wrapper.
  - `test_transcript_package_module_prefixes.py`'s `TEST_FILES` and the architecture doc's test-location paragraph take it under their entries above and below.
- `claude/.claude/scripts/tests/test_transcript_sessions.py`: `sessions --paths` prints the newer beside generation of an archived session and of its subagent file.
- `claude/.claude/scripts/tests/test_transcript_review_trace.py`: one test through `cmd_review_trace` over an archived session whose newer beside generation holds a skill event at a line where the plain file holds another record. The `###` line names the beside generation, and the event's `line` number indexes it (row 71).
- `claude/.claude/scripts/tests/test_transcript_redaction.py`: over the two roots the real `_resolve_cost_roots` builds for two config dirs whose `projects` link to one directory, each archive holding a project the other lacks: the placeholders run `account-<K>/private-project-1` to `-<N>` over the sorted union of labels, each used once.
- `claude/.claude/scripts/tests/test_transcript_review_ledger.py`: `_config_dir_root_for_session` maps a scanned account's archived path to its config dir, not to its account directory.
- `evals/test_review_bench_mining.py`: one test in whose body `scope._archive_home()` returns `helpers.ARCHIVE_FREE_HOME`, which shows the evals conftest's pin applies. Mining an archived session is `_iter_scoped_sessions`' property, which the `--this-repo` row of the scope parametrization pins (row 47).

Docs and tables:
- `docs/transcript-analysis.md`. A line number below locates text as it stands before dispatch 2 inserts the section, so dispatch 2 finds each by its content. Doc text it writes names a target by heading or bullet label, never by line number.
  - The new `## Archived transcripts` section, one bullet per topic:
    - Which commands read the archive: every command that enumerates sessions through `scope.py`, with `period-cost` and `mine-rounds`. `analyze-context.py`, `token-analyzer.py`, `post-crash-sessions.py` and the hooks stay live-only.
    - Scope:
      - The default `--projects '*'` scope and an explicit `--projects` reach a removed worktree's archived sessions.
      - So does `pr-cost`'s default scope, which is its `--this-repo` arm, pointing at the exception below (row 111).
      - A `--projects` glob reads archived slugs one directory level deep only.
      - `--this-repo` and `skill-invocation`'s default scope reach them only under a current worktree's name, pointing at "An orphaned project directory" under "What `--this-repo` does not cover" (row 77).
        - So the PR cost block, `mine-rounds` and `skill-fidelity-report.sh`'s `skill-invocation` and `review-trace` calls reach only a re-created worktree's.
        - Under a top-level `--config-dir`, `--this-repo` refuses with exit 1 when none of the repository's current worktree slugs has a live project directory in that config dir, even when that config dir's archive holds one.
      - `pr-cost`'s default scope and its own `--this-repo` are the exception to that name rule: they also read archived sessions under the main checkout's `--claude-worktrees-` name prefix, so they reach a removed worktree's (row 111).
        - The PR cost block's `cost --this-repo` call matches exact names only.
        - Under a top-level `--config-dir`, their zero-match refusal still checks only the current worktree slugs' live directories.
      - `routing-guard --capture` applies its two name tests (`:2441-2443`) to archived slugs too.
    - Which copy is read:
      - live wins per project directory and session id per account, even when the live copy holds fewer files than the archived one;
      - otherwise the newest generation in the first scanned archive that holds it is read. The newest generation is the copy with the latest modification time. On a tie, a copy whose name ends in a UTC stamp beats the plain name, and the latest stamp wins;
      - `sessions --paths` prints the file it read, whose name can end in a UTC stamp, for a main file or a subagent file. So a consumer opens each printed line and derives no session id or `<stem>/subagents` path from it.
      - `review-trace`'s `###` line names the main file it read the same way, and the `line` numbers under it index that file.
    - Labels: an archived session takes its live account's `account-N` and project label and follows the live sessions. A project only the archive holds takes a `private-project-N` label, so redacted ordinals can renumber once.
    - Coverage warnings: both date the earliest live record. Any archived spend before that date is counted. An account with no live dated record still gets a warning:
      - `period-cost` gives it when an archived record falls in the period, for any window length. It is dated the day after `--until`. With no dated usage in the period, it prints `NO ACTIVITY` instead.
      - `cost` gives it under `--since` for an archived dated turn of any date. It reads `no live turn found`.
    - `author-outcome` joins an archived session to its config directory's live `review-narrative-ledger/` only. So one whose ledger file was swept, with a first round-open older than 30 days, leaves the headline and counts under the data-quality line that the author-outcome section's Ledger-possibly-swept check describes.
    - Refusals, each with its fix. It opens with one sentence: every fix is the engineer's act from their own terminal, and an agent relays the refusal line and changes nothing under the archive or HOME, as `docs/agent-branch-records.md` § "When a script refuses" says of the writer's refusals.
      - `unresolvable`, exit 2: HOME selects the archive, so set HOME to an absolute path, and spell the config directory's path without exactly two leading slashes.
      - `unmounted`, exit 1: follow the row whose reason reads `the archive root is missing its readiness marker` in `docs/agent-branch-records.md` § "When a script refuses". A root path with nothing at it, including when `~/.local/state` itself links to an unmounted volume, reads as no archive, so every account under that HOME reads only its live transcripts.
      - `unreadable`, exit 1, from a link where an account directory or its `projects/` belongs: put the copies in a real directory at that path, on the account directory's volume. That is the one exit the "Links and durability" bullet of `docs/agent-branch-records.md` § "Transcript copies" gives.
        - When the link dangles, first mount the volume it points to, so the copies are reachable, then move them.
        - To hold the archive on another volume, link the whole archive root instead.
        - Never delete a root that holds account directories, and remove a link with plain `rm`, as § "Setup" step 5 says.
      - `unreadable`, exit 1, otherwise: restore read and search access for the user running the command, or inspect the entry by hand.
      - `ls -ld ~/.local/state/agent-branch-records/* ~/.local/state/agent-branch-records/*/projects` shows each link with `->` and each unreadable entry with an error. An account directory's name is its config directory's canonical path with each `%` written `%25` and each `/` written `%2F`.
    - Refusal order: a refusal ends a command before any session read, report line or durable write, with two exceptions. A DO NOT PUBLISH banner a command prints before resolving its scope can precede it (row 42), and so can the machine-identity file a first `cost-ledger --record` creates (row 67). It overrides the command's own exit-code table and scan-gap rule.
    - `pr-cost --all-accounts --record` instead skips each refusing account that is opted in to `pr_cost_recording`, with a line naming it as `account-N`, counts it as skipped and exits 1 after its summary. An account that is not opted in, or whose ledger path is inside a git working tree, takes its own skip whatever its archive state. Anything at the archive root path without a readiness marker refuses every account, so such a run records nothing (row 87).
    - Scan gaps, by level:
      - A failed check or listing of an account's `projects/`, or a failed check of one of its slug entries, refuses as `unreadable`.
      - A slug entry below `projects/` that is a link, or of a kind the writer does not make, is skipped with no gap, and every session under it goes unread (rows 116, 117).
      - Each of these counts as a scan gap in every command that records scan gaps (see "Terms"):
        - a failed listing of a slug directory;
        - a failed listing or check of a session's entries under one;
        - a session entry of a kind the writer does not make, such as a link, a FIFO, a directory where a file belongs or a file where a directory belongs, with the same weight as a failed check of that entry (row 114);
        - a failed read of a session's main file.
      - A session's listing, check or kind failure is not counted when its live copy wins (see "Which copy is read").
      - A failed check or wrong kind of any of a session's entries, a subagent file's included, leaves the whole session unread, where a live session loses only the failing file.
      - A session a failed check or wrong kind left unread, or one whose main file fails to open, also counts as unreadable in a per-root `scanned N transcripts` line, as a live file that fails to open does. Two config directories whose `projects` resolve to one directory each count the shared live files and their own archive's sessions, so their per-root lines can overlap (row 51). Each root's count dedups live directories within that root only and classifies only that root's archive (`scope.py:1120-1142`, `:1152`).
      - A command that records no scan gaps drops such a session silently, so a row `pr-cost --record` or `cost-ledger --record` writes can understate a session left unread.
      - A subagent file that fails to read is skipped silently, as for a live session.
      - `review-round-cost --pooled` and `routing-guard --capture` refuse on any scan gap. Their refusal ends with a pointer here, because the refusal's own advice checks only live `projects/` directories. Two GNU find recipes help:
        - `find ~/.local/state/agent-branch-records/*/projects ! -readable` lists each archive entry you cannot read.
        - `find ~/.local/state/agent-branch-records/*/projects -mindepth 2 ! -type f ! -type d` lists each entry below a slug that is neither a regular file nor a directory, which is the writer's own test for an entry it does not support (`_branch-records-lib.sh:205`). So it finds links and special files only, not a directory where a file belongs or a file where a directory belongs. Remove or replace each entry it lists by hand, as `docs/agent-branch-records.md` § "When a script refuses" says of the writer's own refusal over such an entry (`:85`).
      - The output of either recipe can name a private project, so keep it in your own session.
    - What the archive holds: only transcripts a cleanup script copied with the key on. A script copies a worktree's transcripts when it archives that worktree, whether or not that run then removes it. So a worktree skipped as in use, or kept after a failed copy, can have archived copies while it stays on disk, as `docs/agent-branch-records.md` § "What a run prints" says (row 86). Turning the key off does not stop the readers. The resolved-scope header does not name the archive. No line reports how many of the scanned sessions came from it.
    - Weekly outputs: `cost-ledger`, `cost-trend` and `spend-over-threshold` bucket archived sessions by ISO week as they do live ones. A week older than the account's earliest live record holds only archived sessions' spend, so it can understate that week. No label marks such a week. `cost-ledger`'s read mode keeps listing it as unrecorded. `--record` cannot record it, because it writes only the current week (`cost_ledger.py:600-604`).
    - Cost:
      - the archive is never pruned, so full-corpus scans read all of it, and so does the project-label scan behind `cost`'s default redaction and behind `--redact`;
      - `pr-cost`'s repo scope reads the archived sessions under every slug with the main checkout's `--claude-worktrees-` prefix, in both of its transcript passes, so its run time grows with the repository's removed-worktree history (row 111);
      - no archive call is time-capped, so a stalled archive volume blocks every command that reads the archive until the volume answers, `/ready-for-review`'s PR-cost and skill-fidelity steps included;
      - `period-cost`'s scan counts against its run deadline and is not itself time-bounded. A large archive can therefore leave more directories and repositories cut off by the time limit, which the report lists. It can also outlast the ceiling, so the run is killed with nothing written. This item points at "The run deadline" and "Wall time" under `period-cost`'s "gh behavior" rather than restating either.
    - Trust: the readers trust the archive as they trust live transcripts, so keep its volume writable by your own user only.
  - `:1506`: `cost-ledger`'s read output lists a week present in the scanned transcripts, archived ones included, in place of "the live corpus".
  - `:1523-1526`, `pr-cost`'s `--record` bullet's list of what makes a completed run exit 1, gains a fourth item: an `--all-accounts` run that skipped an opted-in account whose archive refused, with a pointer to the new section.
  - `:1019`: `cost`'s warning reads `earliest live turn found is …`, and an account with only archived dated turns gets `no live turn found`.
  - `:2658` and `:2682`, the two statements of when COVERAGE WARNING fires: the earliest live record is more than a day after the period starts, or no live record is dated and an archived record falls in the period, which dates it the day after `--until` for any window length. Any archived spend before its date is counted.
  - "Testing against a synthetic corpus" (`:156-162`): a synthetic run also needs HOME set to a scratch directory, or the real archive root's state applies.
  - `period-cost` "Fixed scope" (`:2573-2580`):
    - it says the account's archive is read too;
    - it says an unusable HOME exits 2 even with `CLAUDE_CONFIG_DIR` set;
    - `:2575`'s missing or non-directory root is "an empty live scope";
    - `:2576` drops a path that resolves "outside the resolved root and the account's archive".
  - `:2728`'s retention claim, qualified to sessions the archive does not hold, with a pointer, since `period-cost`'s fixed scope reads every archived slug. Its sentence on what silences COVERAGE WARNING reads `A single surviving live record from before the period silences COVERAGE WARNING, so no warning is not proof of complete coverage.`
  - `:1854`'s retention claim, stated over the capturing checkout (row 78): a row undercounts for a session retention removed before capture unless the archive held it and the capturing pass's scope read it. A row captured by a checkout that did not yet read the archive keeps its undercount whatever the archive holds, until a `--record --force --pr N` re-capture under `docs/pr-cost.md` § "The re-record contract" replaces it.
  - `:2724`'s "Run-time reads" list adds the account's archived transcripts, and `:1969`'s "reads the active config directory's `projects/` alone" adds that account's archived transcripts for a worktree re-created at its old path, each with a pointer to the new section.
  - `:2420` and `:2421`, the Capture cells for codes 1 and 2 in `routing-guard`'s exit-code table, each gain an archive refusal with a pointer to the "Refusal order" bullet under "Archived transcripts": code 1 the `unmounted` and `unreadable` refusals, and code 2 the `unresolvable` one. `cmd_routing_guard`'s handlers catch only `OSError` and `Exception` (`routing_guard.py:2034-2039`), so a refusal's `SystemExit` from `_capture_scope` keeps its own code.
- `claude-skills/skills/period-cost-report/SKILL.md` (row 103):
  - `:18` reads "A single surviving live record from before the period silences COVERAGE WARNING", as `docs/transcript-analysis.md:2728` does, and keeps the rest of its item, including the "no warning is not proof of complete coverage" clause the tripwire at `test_transcript_period_cost.py:6164-6167` pins.
  - `:55`'s "Anything before it is missing." reads "Before it, only sessions in the branch-records archive, if one is set up, are included.", and "the no-records-before-that-date note" reads "the note naming that date".
- `docs/transcript-analysis-architecture.md`: a section for `archived_sessions.py`, one sentence each under `corpus.py` and `scope.py` for the registry and the archive merge, and the new test files in the test-location paragraph (`:931-939`).
- `docs/agent-branch-records.md`:
  - `:172` says the `transcript-analysis.py` commands read the transcript copies, with a pointer to the new section.
  - The stop bullet at `:199` says the key does not stop them reading copies already made.
- `docs/scripts.md:196`, replaced by: "Retention: transcripts age out under Claude Code's `cleanupPeriodDays` setting. The branch-records archive keeps a transcript past it only when a cleanup script copied it while archiving its worktree with `agent_branch_records` on, whether or not that run then removed the worktree, and the `transcript-analysis.py` commands read those copies (`docs/transcript-analysis.md` § "Archived transcripts"). So a record whose transcript is in neither the live corpus nor the archive can rank stops but cannot justify removing one."
- `docs/pr-cost.md`:
  - `:3`, `:210` and `:213` qualify "unrecoverable", "loses each uncaptured PR" and "only while every session of the PR is still inside `cleanupPeriodDays`" to sessions the archive does not hold (row 89).
  - `:88` and `:507` qualify "older than `cleanupPeriodDays` at capture time" over the capturing checkout, as `docs/transcript-analysis.md:1854` is qualified above (row 78).
  - `:113` and `:170` qualify "until the offending record leaves `cleanupPeriodDays`" and "until the offending session ages out" to a session the archive does not hold, as `:3` and `:210` are qualified, with a pointer to the new section's Cost bullet.
  - The bullet starting "Both transcript passes", which lists the prefix match that keeps a removed worktree's sessions in scope, adds that this includes the sessions only the account's archive holds, with a pointer to the new section (row 111).
  - The repo scope's text in § "Capture scope, rounds absence and earliest activity" gains one sentence (row 111):
    - under a top-level `--config-dir`, the repo scope refuses with exit 1 when none of the checkout's current worktree slugs has a live project directory in that config dir, even when a removed worktree's directory or the account's archive holds the sessions;
    - it names an explicit `--projects` glob or `--all-accounts` as the way around the refusal.
  - § "Upgrading an existing ledger" gains a bullet (row 111):
    - the first `--record` after updating to the archive-reading scope can record merged PRs of any age whose sessions the archive holds, among the up to 1000 merged PRs `gh pr list` returns, not only recent ones;
    - a row recorded from a PR whose earlier sessions were swept before they were archived undercounts;
    - no field marks such a row as an undercount, and its `earliest_surviving_activity_at` is the one field that bears on it, with a pointer to "Capture scope, rounds absence and earliest activity".
  - `:155`'s count-line sentence reads: "A run that ends with the count line completed every branch of each account it did not skip and left rows to re-capture. Under `--all-accounts --record`, it may also have skipped an opted-in account whose archive refused, which that account's stderr skip line (`pr-cost: account-<N>: <cause> -- skipped, ...`) names." Its meanings of exit 1 without the count line gain an `--all-accounts --record` run that skipped an opted-in account whose archive refused, with a pointer to the new section.
- `docs/private-project-redaction.md` (rows 118 to 120): one new paragraph directly after the paragraph that pre-clears `pr-cost-section.sh` (`:192-208`), which states:
  - both calls also read the active account's branch-records archive, only under the slugs of this checkout's current worktrees, citing `docs/transcript-analysis.md` § "Archived transcripts" on one line, as `.claude/rules/citation-grammar.md` requires;
  - nothing prunes the archive (`docs/agent-branch-records.md` § "Known limits"), so the block can count a session of any age filed under a current worktree's slug. That covers a worktree re-created at its old path and, because the match is by slug and not by repository, another checkout whose path maps to that slug, whether it once used the same path or uses one that differs only in a character the slug replaces, as `a.b` and `a-b` do (`scope.py:95`). The `cost` call's "Transcript files scanned" cell, and its "Of those, unreadable" cell when that prints, count every live and archived session file under those slugs with no branch or age filter (`cost.py:337-345`, `scope.py:1122-1166`). The block's other figures count only records attributed to the PR's branch (`cost.py:339`, `subagent_mix.py:536-538`);
  - that corpus is the same account's own, and this pre-clearance covers it;
    - This plan does not claim the pre-clearance covers another checkout's sessions because the account is the same. The paragraph records the re-clearance the owner chose to record, row 118's engineer answer "Record re-clearance, add the doc (Recommended)".
  - `claude/.claude/scripts/tests/test_transcript_analysis_pr_cost_block_corpus.py` pins the sessions the two calls parse, so a change that lets either call parse another slug's or another account's sessions, live or archived, fails that test. Such a change still reopens this bar, as the paragraph before says. The test does not pin the files-scanned count, whose probe opens files without parsing them (`scope.py:1133-1136`, `:1166-1168`).
  - The paragraph adds text only. The three "reads the active config directory alone" sentences (`:141`, `:148`, `:168`) stay as they are, so Out of scope's entry on them stands unchanged.
- `CHANGELOG.md`, a new `[Unreleased]` "Changed" entry:
  - the readers read archived transcripts, and `routing-guard --capture` takes orphaned-worktree slugs from the archive too. The default `--projects '*'` scope and an explicit `--projects` reach a removed worktree's archived sessions. `--this-repo` and `skill-invocation`'s default scope reach them only for a worktree re-created at its old path, and `/ready-for-review`'s PR-cost and skill-fidelity steps use those scopes;
  - `pr-cost`'s default scope and its own `--this-repo` are the exception: they read archived sessions under the main checkout's `--claude-worktrees-` name prefix, so they reach a removed worktree's (row 111);
  - under a top-level `--config-dir`, `--this-repo`, which `pr-cost`'s default scope also runs, refuses with exit 1 when none of the repository's current worktree slugs has a live project directory in that config dir, even when that config dir's archive holds one;
  - the first `pr-cost --record` after updating can record merged PRs of any age whose sessions the archive holds, among the up to 1000 `gh pr list` returns. A row recorded from a PR whose earlier sessions were swept before archiving undercounts. No field marks it. Its `earliest_surviving_activity_at` is the one field that bears on it, as `docs/pr-cost.md` § "Upgrading an existing ledger" says;
  - no archive call is time-capped, so a stalled archive volume blocks every command that reads the archive, `/ready-for-review`'s PR-cost and skill-fidelity steps included;
  - `period-cost`'s scan counts against its run deadline and is not itself time-bounded. A large archive can therefore leave more of its repository lookup cut off by the time limit, or get the run killed with nothing written, as "The run deadline" and "Wall time" in `docs/transcript-analysis.md` § "period-cost" say;
  - `sessions --paths` and `review-trace`'s `###` line can print a transcript name ending in a UTC stamp;
  - HOME must now be an absolute path;
  - redacted project ordinals can renumber once;
  - the coverage warnings date the earliest live record. Any archived spend before that date is counted. `period-cost` now also warns for an account with no live dated record when an archived record falls in the period. `cost --since` now also warns for an account whose only dated turns are archived. `cost`'s warning now reads `earliest live turn found` or `no live turn found`;
  - `cost-ledger`, `cost-trend` and `spend-over-threshold` can list a week older than the earliest live record that holds only archived sessions' spend and so can understate that week, and `cost-ledger`'s read-mode heading says `scanned transcripts` in place of `live corpus`;
  - `author-outcome` joins an archived session to the live ledger only, so one whose ledger file was swept, with a first round-open older than 30 days, leaves the headline and counts under the data-quality line that the Ledger-possibly-swept check in `docs/transcript-analysis.md` § "author-outcome" describes;
  - anything at the archive root path that lacks a readiness marker, such as an empty directory or a dangling link, now ends every reader before its report. A root path with nothing at it still reads as no archive. While nothing is there, every account under that HOME reads what it did before, apart from the HOME requirement;
  - a link where an account directory or its `projects` belongs, or an account archive that cannot be read, ends any reader that scans that account before its report;
  - the new doc section gives each refusal's check and fix, and the `review-round-cost --pooled` and `routing-guard --capture` scan-gap refusals point at it, because a gap can now sit in the archive;
  - `pr-cost --all-accounts --record` instead skips each refusing account that is opted in to `pr_cost_recording` and exits 1 after its summary. An account that is not opted in, or whose ledger path is inside a git working tree, keeps its existing skip whatever its archive state.
- `code-file-size-exceptions.toml`: the ceiling of each touched file with a row whose line count changes, set to the count the check prints. Those files are `scope.py`, `period_cost.py`, `cost.py`, `pr_cost.py`, `routing_guard.py`, `review_rounds.py`, `select-tests.py`, `tests/conftest.py`, `tests/test_transcript_cli_bootstrap.py`, `tests/test_transcript_review_rounds.py`, `tests/test_transcript_routing_guard_capture.py`, `tests/test_transcript_period_cost.py`, `tests/test_transcript_cost.py`, `tests/test_transcript_pr_cost.py`, `tests/test_transcript_pr_cost_gh.py`, `evals/test_review_bench_mining.py` and `claude/.claude/tests/helpers.py`. `tests/_pr_cost_helpers.py` stays under the limit with no row, as its bullet above states.

Dispatch split: two sequenced `code-writer` dispatches. Each ends on a tree its named verification passes.
1. Every `.py` file above except the heading test, plus the size table and `docs/transcript-analysis-architecture.md`, verified by Verification steps 1 to 3, 6 and 7.
   - The table's ceilings are this dispatch's own final line counts, which `test_code_file_size.py`'s exact ceilings require.
   - The architecture doc's section for `archived_sessions.py` is the one `test_transcript_analysis_architecture_doc.py` requires for every package module.
   - It owns `review_trace.py` and `test_transcript_review_trace.py` together, because the test asserts the `###` line the code prints. Dispatch 2 owns the doc bullet that names that line (row 71).
   - It owns `cost_ledger.py` and `test_transcript_cost_ledger.py` together, because the test asserts the heading the code prints. Dispatch 2 owns `docs/transcript-analysis.md:1506`, which paraphrases that heading rather than quoting it.
2. After it, `docs/transcript-analysis.md`, the other docs but the architecture doc, `CHANGELOG.md`, `period-cost-report/SKILL.md` and the heading test in `test_transcript_analysis_archive_wiring.py`, verified by steps 1 and 5. The docs quote the messages dispatch 1 ships, and the heading test needs the section this dispatch writes.
   - Before the commit that holds `period-cost-report/SKILL.md`, the main session runs `/skill-review` on its diff (row 103), which `require-skill-review.sh` also requires.

Rows 118 to 120 arrive after both dispatches ran. Their test, with its `TEST_FILES` line and its architecture-doc sentence, follows dispatch 1's rules. Their `docs/private-project-redaction.md` paragraph follows dispatch 2's, after the test exists, because the paragraph names the test file.

The estimate the `Projected diff:` line below totals, each figure an estimate in changed lines:
- Code is about 220 for `archived_sessions.py`, 120 for `scope.py` and 150 across the other modules.
- Tests are about 41 new test functions in about 1,370 lines, plus about 285 for `_transcript_archive_helpers.py`, 45 for the other test-support edits and 65 for edits to existing tests.
- By file, the new test functions take about:
  - 390 lines in `test_transcript_scope_archive.py` (10 functions);
  - 280 in `test_transcript_archived_sessions.py` (10);
  - 150 in `test_transcript_pr_cost_archive.py` (3);
  - 100 in `test_transcript_cost_archive.py` (2);
  - 85 in `test_transcript_period_cost_archive.py` (2);
  - 80 in `test_transcript_analysis_archive_wiring.py` (2);
  - 50 in `test_transcript_analysis_iter_sessions_callers.py` (2);
  - 235 across the eight existing test files that gain one (10).
- Of the about 110 above row 95's 2,350:
  - about 50 is for the docstring edits under Code, the tie rule (row 100), and the tie case and the live-twin `GAP` case;
  - about 60 is for the config dir's `stat` rule, the archive-gap note on both scan-gap refusals (rows 102, 104), the skill edit (row 103), and the cases for the `_scan_root_transcripts` `GAP` entries, the tie's listing order, the config dir's failed `stat` and a root with no listable live `projects/`.
- Each new file sits under the 1,000-line limit, so none names a split seam.

Projected diff: about 2,460 changed lines, an estimate: about 490 code, 1,765 tests, 175 docs, changelog and skill, and 30 table, above row 80's 2,200 (row 94) and about 110 above row 95's 2,350. It predates rows 111 to 117. Row 111's arm, its three test cases and its doc text are not re-derived into it. Neither is rows 112 and 113's switch of 19 assertions to two builders, nor rows 114 to 117's change of a wrong-kind session entry from a silent drop to `GAP`, with its test and doc text, nor rows 118 to 120's corpus test, about 80 lines, and its doc paragraph and two one-line entries, about 15. A changed line counts additions plus deletions, as `plan-it/SKILL.md` § "Step 5 — Architecture design" defines a `Projected diff:` line. Whether each estimate above counted deletions on that basis is unverified.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`, after each dispatch. The `claude/.claude/tests/helpers.py` edit makes it select the full suite (`select-tests.py:577-580`). That run catches the plumbing checks this diff must satisfy, all of which dispatch 1 meets:
   - `test_select_tests.py`'s import-closure equality;
   - `test_transcript_package_module_prefixes.py`'s `TEST_FILES` check;
   - `test_code_file_size.py`'s exact ceilings;
   - `test_transcript_analysis_architecture_doc.py`'s section for each package module.
   - If this machine kills the run for memory, say so in the PR and rely on CI's full suite rather than narrowing by hand.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
3. The test spawns of the real CLI, once, after dispatch 1: `git grep -l --all-match -e 'subprocess' -e 'transcript-analysis\.py' -- 'claude/.claude/*tests/*.py' 'evals/*.py'`, which lists conftests and helper modules too.
   - Expected: each listed spawn of the real `transcript-analysis.py` whose env has no HOME or the inherited one builds that env through `archive_free_env`. Those are `_run` (`test_transcript_cli_bootstrap.py:34-46`) and `test_transcript_review_rounds.py:5386-5390` (row 40).
   - A spawn whose env sets HOME to another path needs no edit, such as `test_transcript_reviewer_reads_command.py:628-634`. `test_skill_fidelity_report.py` and `test_pr_cost_section.py` spawn a fake (each file's `:3`). A file that spawns something else and only names the CLI needs nothing.
   - Any other spawn of the real CLI that inherits HOME goes to the engineer before its file is edited.
4. Run `scripts/venv-run.sh python3 claude/.claude/scripts/transcript-analysis.py cost --this-repo --summary`. Expect exit 0 and no stderr line starting `transcript-analysis:`, which under `cli.main` only an archive refusal prints (rows 38, 39). [unverified until run]
   - It is a no-misfire smoke check, not coverage of archive reading.
   - The main session runs it, never a dispatched agent.
   - It runs once, after dispatch 1.
   - It runs in this worktree on this machine's real account.
   - Its figures go nowhere: not the PR, not a commit, not a ticket.
   - On a refusal, the main session reports the refusal line to the engineer and the step stops there. The run changes nothing under the archive root or HOME, and neither does the main session in response, because every refusal's fix is the engineer's own act, as the new section's Refusals bullet opens by saying.
   - Any other outcome, such as a non-zero exit with no refusal line or a traceback, the main session reports to the engineer in this session only. Its stderr can name a real path, so it is not copied into the PR, a commit, a ticket or this plan. The session may still debug it here or pass it to a dispatch.
   - `--this-repo` is required: `cost --summary` without it exits 2 before any archive is resolved (`cost.py:568-574`). It is the corpus-refusing form `docs/private-project-redaction.md` § "Publishing a tooling measurement" names.
5. After dispatch 2, the heading test in `test_transcript_analysis_archive_wiring.py` passes under step 1's run, so every refusal's cited section exists.
6. The `pr-cost` output-text switch (rows 112, 113), once, after dispatch 1:
   - `grep -rnE "declared accounts|is not opted in|inside a git working tree" claude/.claude/scripts/tests/ --include=*.py`. Expected: outside `_pr_cost_helpers.py`'s two builders, every hit is a "Not copies" entry under Critical files' `pr-cost` test-file switch, or a docstring or comment. Any other hit is a surviving copy. [unverified: the hits outside the three `pr-cost` test files come from a review's grep, which the architect did not re-run]
   - One mutation check: reword `declared accounts` at `pr_cost.py:1363`, then run `scripts/venv-run.sh pytest` on `test_transcript_pr_cost_gh.py`, `test_transcript_pr_cost.py` and `test_transcript_pr_cost_archive.py`. Expect a failure in each file.
   - Undo the reword with the inverse edit, never `git checkout`, because `pr_cost.py` also holds this PR's edits. Then confirm `git diff` of `pr_cost.py` shows what it showed before the reword.
7. The PR cost block's corpus test (rows 118 to 120), once, after the dispatch that adds it. Step 1's run covers it passing.
   - One mutation check: make `_resolve_project_scope` take its `include_removed_worktrees` arm on every `--this-repo` call (`scope.py:852`), then run `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_transcript_analysis_pr_cost_block_corpus.py`. Expect both cases to fail, each listing the removed worktree's archived session among the parsed paths.
   - Undo the edit with the inverse edit, never `git checkout`, because `scope.py` also holds this PR's edits. Then confirm `git diff` of `scope.py` shows what it showed before the edit.

## Out of scope

- Deleting a verified original, the fourth PR (sequence plan row 11).
- The ledger-copy readers in `.claude/plans/archive-reader-discovery.md`, which own `LedgerArchive`'s callers. This PR only moves `_archive_home` into `scope.py` (row 17).
- `analyze-context.py`, `token-analyzer.py`, `post-crash-sessions.py` and the hooks, which stay live-only (row 2).
- Archived sessions under a `--projects` glob that names more than one directory level. The writer writes only `projects/<slug>/`, so a nested glob would need a matching rule of its own.
- A newer beside generation of a `.meta.json` file (row 9).
- An archive line in the resolved-scope header, and any flag that skips the archive. Neither was asked for.
- Bounding archive reads by time or size, for row 28's reasons.
- Archived `tool-results/` and `memory/`, which the writer does not copy (`docs/agent-branch-records.md:138`).
- Reading a linked `projects/` subtree, which needs `archive_subtree` to change (G3, row 14).
- The procedural "inside `cleanupPeriodDays`" advice in `docs/pr-cost.md` other than `:213`, in `docs/transcript-analysis.md`'s capture steps (`:2345`, `:2400`, `:2411`), in `pr_cost.py:1237` and in `period-cost-report/SKILL.md:18` outside its COVERAGE WARNING sentence. It stays the safe rule, because the archive holds only transcripts a cleanup script copied with the key on, and both coverage warnings ignore archived records (rows 35, 86).
- Building an archive in the `evals/` tree to mine an archived session end to end. That tree cannot import the shared builder (row 47), and the scope parametrization's `--this-repo` row pins what mining reads.
- `docs/cost-ledger.md:5-8`, whose claim that a week not recorded in time cannot be recovered stays true, because `--record` writes only the current week (`cost_ledger.py:600-604`).
- `CHANGELOG.md:283`, a record of the writer's change. The new entry states what changed.
- `--this-repo`'s zero-match refusal under a top-level `--config-dir` counting archived slugs. Its test of live directories only predates this plan: under `pr-cost`'s removed-worktree widening, a config dir holding only a removed worktree's live directory already refuses (`scope.py:845-854`, after merging `main`). Counting archived slugs alone would treat an archived removed worktree unlike a live one, and changing both changes the merged refusal. The refusal line, the new section's Scope bullet and `docs/pr-cost.md`'s repo-scope sentence say only live directories were checked (row 111).
- A `ready-for-review` step-4 outcome for a failed `skill-fidelity-report.sh`, and archive wording in `pr-cost-section.sh`'s exit-3 message. Any refusal a `--this-repo` run makes today already reaches both (row 26).
- A decoder from an archived account name back to its config dir (Alternatives).
- Defences against a second writer of the archive: a planted regular file, a link swapped in after its check, a no-follow open (row 54), an owner-or-mode refusal (row 59) and an `st_uid` match. Alternatives sets them aside under row 60.
- An archive entry removed or swapped between its listing and its check or read. The archive is never pruned (row 28). The writer changes an archived file only by renaming over it a longer regular copy whose bytes begin with the old ones (`_branch-records-lib.sh:332-334`), so a listed entry stays a regular file. Any other change needs a second writer (row 60). An earlier revision handled each such window.
- Names no writer produces: a name rule over slugs, session ids and subagent names, control-character escaping in `sessions --paths`, `..` components in a matched path, and config dirs that differ only by a trailing newline. An earlier revision handled each, the escaping at a review's request (row 60).
- `_config_dir_root_for_session` returning `None` for an archived path under no scanned archive, which an earlier revision added. No path an enumeration yields reaches it.
- A check in `_root_index_for_path` and `_contained_sessions` that a kept archive's root is among the caller's roots, which an earlier revision added. An enumeration yields an archived path only under the archive of a root it scanned, and its caller passes that root, so no path this PR's code yields fails the check (row 60).
- `_scan_root_transcripts` counting the archive of a root whose live `projects/` is missing or fails its `os.access` check (`scope.py:923-924`). Each of its four callers catches that root's `PermissionError` and reports it as a root it cannot scan, as today (`cost.py:699-700`), and the report still reads the root's archive through the iterators (Approach). Only that per-root count line leaves the archived sessions out.
- A `subprocess.Popen` guard against a later test spawning the real CLI with the inherited HOME, which a review asked for. Verification step 3 checks today's spawns, and a later one meets a real archive only on a machine that has one.
- A per-slot, per-condition test table for `archived_sessions_in`, from a review finding. Row 62 covers one non-regular entry and one failing `lstat`, not every slot, under rows 60 and 61.
- A doc recipe for listing slug-level links, from a review finding.
  - Only a hand edit or a second writer puts a link at the slug level (row 61).
  - A slug-level link counts no gap (rows 116, 117), so no refusal sends anyone looking for one.
  - The `unreadable` fix's `ls -ld` recipe covers account directories and their `projects/`, a level at which the writer doc describes a link (`docs/agent-branch-records.md:130`, `:167`). The Scan gaps bullet's `find` recipes cover entries below a slug.
- A test that a regular file directly under an account's `projects/` stays out of `slug_dirs` with no gap. Row 94's cut of the slug-level cases stands, so this plan accepts that a change admitting such a file into `slug_dirs` goes unpinned. Its failed slug listing would then count a `project-dir` gap on every run whose scope matches its name.
- A doc warning that a corrupt archived file ends every run that reads it until someone removes it, which a review asked for. A corrupt live file already ends every run that reads it, and its archived copy only outlives it. Only the `docs/pr-cost.md` sentences that say such a failure ends at `cleanupPeriodDays` change (`:113`, `:170`).
- Making the two root builders agree where two config dirs' `projects` resolve to one directory. `resolve_scan_roots`' callers read only the first config dir's archive there, and Alternatives gives why neither builder changes (row 51).
- A refusal line that names the command refusing. Every archive refusal starts with the fixed `transcript-analysis:` prefix (row 39).
- Qualifying the retention sentences of `read-cost`, `skill-reinjection` and `reviewer-reads` (`docs/transcript-analysis.md:1971`, `:1999`, `:2132`). Each command requires `--this-repo` and refuses any `--projects` (`publication_scope.py:36`), so it reads archived sessions only for a worktree re-created at its old path. Each sentence stays true of every removed worktree, and for a re-created one it only overstates what is gone (row 78).
- The open-ended read statements at `docs/transcript-analysis.md:1927`, `:1980` and `:2015`, and "reads the active config directory alone" at `docs/private-project-redaction.md:141`, `:148` and `:168`, which sets one account against the declared-roots file's others. The archive those commands read is that same account's, and the new section names every command that reads it.
- A test that a first `cost-ledger --record` creates its machine-identity file before it refuses. Row 67 and the Refusal order bullet state that exception, and a reorder that moved the create after the refusal would leave them overstating, never understating, what a refusal leaves behind.
- The test cases row 94 cuts, each for the reason it gives there.
- A re-clearance record for the `read-cost`, `reviewer-reads` and `skill-reinjection` bullets of `docs/private-project-redaction.md`, which the review finding behind row 118 also named. None of them carries a standing pre-clearance: each says a new figure from it still takes the check under "New figures against the grandfathered set" (`:144-145`, `:165-166`, `:187-188`). Their archive reach is the re-created worktree's, which the entry above on their retention sentences sets aside (row 78).
