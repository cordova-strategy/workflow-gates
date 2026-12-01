# Archive transcripts with branch records

## Context

Goal: when a cleanup script removes a worktree, first copy that worktree's Claude Code session transcripts into the branch-records archive under the existing `agent_branch_records` key, so the harness's retention sweep no longer deletes them for good. No original is deleted, and a failed copy keeps the worktree.

Ask: "If a stowed user wants agent branch data archived... then all related data should be archived, no?" and "I don't want to over complicate the code" and "Yes copy must run before script's removal script" and "Git worktree remove is not something that an agent should do. It should use cleanup merged branches script" and "I am open to a multi step procedure that deletes the original ones the archive copy verifies and I agree that's follow up work".

Why now: the merged archive (#1470) and the ledger archive (#1551) preserve a removed worktree's branch records, but its transcripts are left to the harness's retention sweep, which deletes them for good. Every cleanup run before this ships removes more worktrees whose transcripts get no copy.

Intended outcome: this is the first of four changes. This PR ships the writer only. A second PR fixes the transcript readers' slug rule, a third makes readers scan the archive, and a fourth deletes an original once its archive copy verifies. Copying frees no space on `/`, because every original stays in place. The fourth PR, not this one, is what returns space.

## Approach

With the `agent_branch_records` key on, `branch_records_archive_worktree` copies every regular file under the worktree's `<config dir>/projects/<slug>/`, except its `memory/` notes and every `tool-results/` directory (row 32), into `<account directory>/projects/<slug>/`, one file at a time, before either cleanup script runs `git worktree remove`. A failed copy returns 1 into the scripts' existing `kept (archive failed: <reason>)` arm, so the worktree stays and the next cleanup run retries it (row 24).

No `transcript-analysis.py` command reads an archived transcript until the third PR. A worktree removed before this ships gets no transcript copy, and no backfill is in scope.

**Where it runs.**
- `branch_records_archive_worktree` calls a new lib-private `_branch_records_archive_transcripts WORKTREE CONFIG_DIR ACCOUNT_DIR` right after `_branch_records_make_archive_dirs` (`_branch-records-lib.sh:320`) and before the snapshot reuse lookup, whose match returns early (:326-328). So a reused snapshot never skips the copy, and a copy failure leaves no new snapshot (row 14).
- Two new outputs are declared at the lib's top beside :37-40, so a `set -u` caller can read them after any call:
  - `BRANCH_RECORDS_CONFIG_DIR`: `branch_records_status` sets it to the canonical config dir it already computes (:139) when it reports `ready`, and resets it with its other outputs.
  - `BRANCH_RECORDS_TRANSCRIPTS`: `branch_records_archive_worktree` resets it on entry. When the step returns 0 after listing at least one file, it holds the destination directory.
- Each script prints one more line when `BRANCH_RECORDS_TRANSCRIPTS` is non-empty, ending with the fixed suffix `(persists regardless of cleanupPeriodDays)` (row 33):
  - `cleanup-merged-branches.sh`: `    transcripts:    <dir> (persists regardless of cleanupPeriodDays)`, after its `archive:` line (:1125-1127);
  - `cleanup-idle-open-pr-worktrees.sh`: `  <branch>: transcripts archived to <dir> (persists regardless of cleanupPeriodDays)`, after its `archived to` line (:409-411).
- After those lines, each script checks the worktree again for a live process before removal, but only when `BRANCH_RECORDS_SNAPSHOT` or `BRANCH_RECORDS_TRANSCRIPTS` is set, so never with the key off. It skips and keeps a worktree in use or one whose idle state cannot be verified (row 10).
- Both scripts print the suffix from one lib constant, `BRANCH_RECORDS_TRANSCRIPTS_SUFFIX`, declared after the reason values (:20-34), so its wording has one home instead of a literal in each script.
  - It reuses the doc's and the CHANGELOG's "persists regardless of `cleanupPeriodDays`" and avoids "kept", the word both scripts' failure line uses for a worktree left in place (`cleanup-merged-branches.sh:1121`, `cleanup-idle-open-pr-worktrees.sh:405`).
  - Two sites carry the SC2034 directive the lib puts on script-only outputs (:261, :400): the constant's assignment, and `_branch_records_archive_transcripts` for the script-only `BRANCH_RECORDS_REASON` and `BRANCH_RECORDS_TRANSCRIPTS` it sets. The directive reads `# shellcheck disable=SC2034 # read by the sourcing scripts, not by this lib; a lib-side reader would exist only to quiet this check.`
  - :261's comment adds `BRANCH_RECORDS_TRANSCRIPTS`.
  - Verification step 4 confirms no other site needs the directive.
- Each script's header paragraph on the archive (`cleanup-merged-branches.sh:60-63`, `cleanup-idle-open-pr-worktrees.sh:61-65`) names the transcript copy. It says a first run can outlast a Bash tool call, so start it in the background or from a terminal, and that an interrupted run is safe to rerun (row 30). Each one's live-process window paragraph (`cleanup-merged-branches.sh:54-58`, `cleanup-idle-open-pr-worktrees.sh:51-53`) says each worktree is checked again after a successful archive and before its removal, and that transcript writes made during the run may not be copied (row 10).

**What it copies.**
- The source is `<CONFIG_DIR>/projects/<slug>`, where `<slug>` is WORKTREE with every character other than an ASCII letter or digit replaced by `-`, as `${worktree//[^A-Za-z0-9]/-}` (rows 6, 7). The destination is `<ACCOUNT_DIR>/projects/<slug>`.
- A source that is not a directory returns 0 after that one test, creating nothing and calling nothing else. So every existing case, none of which seeds `projects/`, runs as before, including those that shim `find`, `cp`, `mkdir` or `mv`.
- The list comes from `find <source> \( -path '*/projects/<slug>/memory' -o -type d -name tool-results \) -prune -o -type f -print0`, read as `while IFS= read -r -d '' -u 3 original; do …; done 3< <(find …)`, so no command in the loop can consume it.
  - The prune skips the slug directory's own `memory` entry (row 4) and every `tool-results` directory at any depth (row 32) without reading either, while a session's nested `memory/` is still copied. The `-path` pattern stays literal because `projects/<slug>` holds only letters, digits and `-`, and the slug's leading `-` keeps `-name` from pruning the source itself.
- `find` runs without `-L`. A slug directory that is a link therefore yields no file, and a link, FIFO or other non-regular entry below the source is not copied. Neither prints anything (row 8).
- Every listed regular file is copied whatever its name: each `<session>.jsonl` and each file under `<session>/` outside every `tool-results/` directory, subagent transcripts and their `.meta.json` included.
- Its destination `<name>` is `"$destination${original#"$source"}"`: the quoted source prefix stripped, then the destination prepended (see Shell traps).

**The staging directory.** Each call holds its in-flight copy in one private directory in the account directory, made only when a file needs copying (row 34).
- `_branch_records_archive_transcripts` declares `local staging=''`, with a one-line comment naming its setter.
- It calls the lib-private `_branch_records_archive_transcript_file` once per listed file, never inside `$( )` or a pipeline. So that function, which declares no `staging` of its own, sets the caller's `staging` through bash's dynamic scope (row 35).
- That assignment happens when step 3 of the first file needing a copy runs `_lib_capped mktemp -d "<ACCOUNT_DIR>/.archiving.XXXXXXXXXX"`, a full-path template with no `-p` or `-t`. A call where every file is already archived makes no directory.
- Every copy goes to the one fixed name `<staging>/copy`. Nothing is removed inside the loop. A copy that is not moved stays there until the next file's `cp` overwrites it or the cleanup removes it. Step 3 names the one case where that overwrite fails.
- After the loop ends, every return the outer function makes first runs the cleanup when `staging` is non-empty: `rm -f -- "<staging>/copy"`, then `rmdir -- "<staging>"`, each with its status ignored. `rmdir` refuses a directory that holds anything else, so the cleanup removes only the one name the step writes and the directory its own `mktemp -d` made.
- A killed run, a failed cleanup `rm` or `rmdir`, or a `mktemp -d` that made the directory and then exited nonzero each leaves an `.archiving.*` directory holding zero or one copy, whole, partial or differing, so killed reruns accumulate them. The doc's Leftovers bullet names all three causes and their removal.

**Per file.** `_branch_records_archive_transcript_file` runs these steps for one listed file. A regular file below means `-f`, which no link test qualifies, so a link to a regular file counts as one. Property 14's tests pin what a link at `<name>` does (row 22).
1. When `<name>` is a regular file that `cmp -s` finds equal to the original, the file counts as archived and nothing is written. When `<name>` is a regular file that differs, the step takes the stamp (step 5) and makes the same test at `<name>.<stamp>`, so an unchanged diverged session costs two `cmp`s and no copy.
2. Create `<name>`'s parent with `( umask 077; _lib_capped mkdir -p -- <dir> )`, re-testing `-d` after a failure as `_branch_records_make_archive_dirs` does. A parent still missing gives `DIRECTORY`, or `STALLED` when `mkdir` exited 124, 137 or 143 (row 29).
3. Copy the original into the staging directory and verify the copy.
   - The sequence:
     - Make the staging directory when `staging` is empty.
     - Copy with `( umask 077; cp -- <original> <staging>/copy )`, uncapped and with no `-p`, in the umask form of the ledger writer, `branch_records_archive_ledger_file`.
     - Restore the mtime with `touch -r` (see Shell traps).
     - Compare with `cmp -s -- <original> <staging>/copy`.
   - The reasons:
     - A failed `cp` or `touch` gives `TRANSCRIPT_COPY_FAILED`.
     - A failed `mktemp -d` gives `TRANSCRIPT_COPY_FAILED`, or `STALLED` when it exited 124, 137 or 143 (row 29).
     - A `cmp` status of 1 gives `TRANSCRIPT_COPY_MISMATCH`, and any other nonzero one gives `TRANSCRIPT_COPY_FAILED`, the ledger writer's `cmp` split.
   - A read-only copy an earlier equal file left in place makes the next file's `cp` fail once, and the next run succeeds. No code or test handles this limit. [unverified: relayed from probes on GNU `cp`; the decision is the dispatching session's, not the engineer's words]
4. Place the verified copy at `<name>`. What sits at `<name>` picks the move:
   - Absent (`! -e`): run `_lib_capped mv -n -- <staging>/copy <name>`.
   - A regular file holding the same bytes: the file counts as archived, and `<staging>/copy` stays for the next file or the cleanup.
   - A regular file whose bytes all begin the copy, as after a resumed session grew its original: run `_lib_capped mv -f -- <staging>/copy <name>` (row 9).
   - A regular file holding other bytes: go to step 5, with no move at `<name>`.
   - Anything else, such as a FIFO or a directory: `TRANSCRIPT_COPY_FAILED`, and it is never read or replaced. The `-f` test before any read keeps `cmp` off a FIFO, which would hang the run.

   After a move, what is on disk decides the outcome:
   - `<staging>/copy` gone and `<name>` a regular file: placed.
   - After `mv -n`, `<staging>/copy` still present and `<name>` now a regular file, as when a concurrent run placed it first: judge `<name>` once more by the three regular-file bullets above (row 18).
   - Every other state gives `TRANSCRIPT_COPY_FAILED`, or `STALLED` when that move's `mv` exited 124, 137 or 143 (row 29). It includes `<name>` still absent, the prefix copy still in place after `mv -f`, `<name>` not a regular file, and `<staging>/copy` gone with no regular file at `<name>`.
5. When step 4 finds a regular file holding other bytes at `<name>`, apply step 4 once more at `<name>.<stamp>`. There, a regular file holding other bytes gives `TRANSCRIPT_COPY_FAILED`, as a failed `date` does. So a copy goes beside only while `<name>` keeps a different archive copy, never while `<name>` is absent. The stamp is the UTC time of the original's last write, from the `date -u -r <file> +%Y%m%dT%H%M%SZ` call the ledger writer already makes (:412).
6. A failure returns 1 from `_branch_records_archive_transcript_file` with `BRANCH_RECORDS_REASON` set, and the loop stops there, because the kept worktree is retried whole on the next run. The failure arm leaves the loop with `break`, never `return`, so every exit reaches the cleanup after the loop.

The step returns 0 when every listed file is archived. It writes nothing under CONFIG_DIR, and under the account directory it removes only `<staging>/copy` and the staging directory itself (row 3). The one replacement is step 4's `mv -f`, which replaces a prefix archive file with the verified longer copy.

**The beside name is an on-disk contract.** The third PR must read beside copies without counting one session twice. `<name>.<stamp>`, as in `<id>.jsonl.<stamp>`, drops the `.jsonl` suffix, so a reader that matches `*.jsonl` over the archive never counts one session twice. Every current transcript reader matches `*.jsonl` (for example `scope.py:368`, `:932`, `corpus.py:214`). A session whose original was rewritten rather than appended gains one full beside copy at each changed re-archive, because only the current stamp is tested. Its newest bytes are only in the newest beside copy, so a reader that skips beside copies misses them. The doc's layout states the contract (row 25).

**Quiet form.** The step prints nothing on either stream.
- Every call's stderr goes to `/dev/null`, and its stdout is captured or sent to `/dev/null`.
- Every path operand is absolute.
- `--` precedes every path operand, `head`'s included, with three exceptions:
  - A file that is an option's own argument, as for `touch -r` and `date -u -r`.
  - `find <source>` and `mktemp -d <template>`, because their operands are absolute paths that cannot read as options.
  - Both operands of `cmp -s - SHORT`, because `--` before a `-` operand is unverified on BSD `cmp`.

**The byte-prefix test** is the lib-private `_branch_records_is_byte_prefix SHORT LONG`. It answers in this order:
- Yes for an empty SHORT, before any other call, so a copy of an empty original is replaced once it grows.
- No when `wc -c <` SHORT fails or prints anything but digits once blanks are stripped.
- Otherwise by `head -c <size> -- LONG | cmp -s - SHORT`, where a failed `head` means no with or without the caller's `pipefail` (:6, row 25).

**Shell traps.**
- `touch -r <original> -- <staging>/copy`: `-r` takes the next argument as its reference file, so `<original>` follows `-r` directly and `--` comes after it.
- No `${original/#…/…}`: bash 5.2 turns `patsub_replacement` on by default, so an `&` on the replacement side, in the account directory, would expand to the matched prefix and send every copy to a stray directory that verifies equal. [unverified: relayed from a probe on bash 5.2.21]
  - The account directory is derived from the config dir (`_branch-records-lib.sh:146`).
  - A direct call can pass an independent one, so property 1 puts the same four bytes in ACCOUNT_DIR.
- Only after the loop reaches the end of the list does `wait "$!"` return `find`'s status. A nonzero one, an unreadable subdirectory included, fails the step with `TRANSCRIPT_COPY_FAILED` (M5). [unverified: this bullet and its two sub-bullets relay a probe on bash 5.2.21]
  - After a file failure the status is not read, because a `find` still writing into the closed pipe returns 141.
  - No command in the loop starts a background job, so `$!` still names `find`.
- `mv`'s exit status never decides placement, because GNU and BSD `mv -n` report a refusal differently; placement is judged by what is on disk. The status is read only after a failed placement, to tell a cap kill apart (row 29).
- `staging` is assigned only after `mktemp -d` exits 0 and prints a non-empty path, so the cleanup never acts on a path a failed `mktemp -d` printed.

**Caps.**
- `find`, `cp`, `touch`, `cmp`, `wc`, `head` and `date` run uncapped, as the snapshot's `cp -RPp` and `diff -r` (:352-358) and the ledger writer's `date` (:412) do, because no source grounds a 5-second budget for a transcript of unknown size.
- A stalled volume therefore hangs the run before removal, the property `docs/agent-branch-records.md:72` already states for the snapshot copy.
- `mkdir`, `mktemp` and `mv` run under `_lib_capped`, as the snapshot's do (row 15). A cap kill of one gives `STALLED`, and any other failure of one gives that step's own reason (row 29).
- The cleanup's `rm` and `rmdir` run uncapped, as `_branch_records_abandon_snapshot`'s `rm -rf` does (:185).

**Reasons.** Two new values bring the causes to seventeen:
- `_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_FAILED='copying a session transcript into the archive failed'`;
- `_BRANCH_RECORDS_REASON_TRANSCRIPT_COPY_MISMATCH='the archived copy of a session transcript differs from the original'`.

`COPY_FAILED` and `COPY_MISMATCH` name `agent-reviews`, so reusing them would point the reader at the wrong fix. `DIRECTORY` covers the new `mkdir`, and the existing `STALLED` covers a cap kill (row 29).

**Alternatives set aside.**
- A public transcript function that each script calls after the snapshot restates one sequence at two call sites. Inside `branch_records_archive_worktree`, both scripts inherit it along with the one failure arm they already have.
- Copying after removal, with a retry command for a failed copy, is what row 1 reverses. With the copy before removal, the next cleanup run is the retry, so no command ships.
- Copying before removal but removing the worktree anyway after a failed copy keeps cleanup unblocked and loses that free retry. The engineer chose to keep the worktree (row 24).
- Raising `cleanupPeriodDays` needs no copy code, but it keeps every byte on `/`, so it cannot return space and does not fit the four-PR goal (row 11).
- Raising `cleanupPeriodDays` and also moving `<config dir>/projects/` onto a larger volume returns space with no copy code. It keeps every session of every worktree with no bound, and it needs a link or mount this repo cannot set up for a stow user.
- Copying a session as a unit, with `cp -RPp` and `diff -r` as the snapshot does, needs unit-level placement into a destination that may already hold the session: a half-placed unit, a tree-wide prefix test and a move-aside of the earlier copy. Per-file placement needs none of them, because each file is archived or not on its own and the next run fills any gap.
- A plain `cp` to the final name, the lighter primitive for step 3, truncates an archive copy that holds bytes the original no longer has.
- A temporary file per file needs a removal at each failure and equal arm inside the loop, each behind a guard that the path is that file's own. One staging directory per call, with one fixed copy name, is removed once after the loop, by the two names the call itself made (row 34).
- A `trap` that removes the staging directory on an interrupt is not set. The lib would install it in the sourcing script's shell, replacing any trap that script sets for the same signal, and no trap catches `SIGKILL`. So the doc names the leftover and its removal instead.
- Refusing every differing archive copy, the lighter primitive for step 5, keeps that worktree and exits 1 at every later run until someone reconciles it by hand. Replacing every differing copy loses archive bytes. Placing the new copy beside the old one keeps every archived byte and blocks nothing.
- Dropped:
  - Destination link checks and an observed owner-only check (rows 22, 23), which neither existing writer has (:352, :430).
  - A run-ending halt after a full drive, a stall or an uncreatable directory. It saves only later worktrees' failing time, while each is kept with its own `kept` line and `branch_records_status` re-probes the volume on every call (:267).
  - A success-line file count, which tells none of the silent causes apart.

**Assumption ledger.**

**Root:** With the `agent_branch_records` key on, both cleanup scripts snapshot a worktree's `agent-reviews/` before removing it, but the worktree's Claude Code session transcripts exist only under `<config dir>/projects/<slug>/`, where the harness's retention sweep later deletes them for good (G2). This PR copies them into the same account's archive before removal, verifies each copy, deletes no original, and keeps the worktree when a copy fails.

**Givens:**
- G1. Claude Code names a project directory from the session's working directory. Anthropic owns that rule.
  - `/` and `.` become `-`. [verified: `claude/.claude/scripts/transcript_analysis/scope.py:85-93`, whose docstring reports a check against real directories for those two characters]
  - Every other character other than an ASCII letter or digit also becomes `-`, and no path is shortened. [unverified: Verification step 1 checks it by hand] Where the rule is wrong, the step finds no source, so that worktree's sessions are not copied and nothing is printed.
  - Two paths that differ only in such characters share one slug, so removing one worktree also copies the other path's sessions. [unverified: follows from the rule if the harness applies it] The doc names this, and a fix is out of scope.
  - The path `git worktree list --porcelain` prints is the directory the harness named the slug from. [unverified: Verification step 1's read-only check tests it on real worktrees] If one side resolves a linked ancestor and the other does not, the step finds no source.
- G2. Claude Code deletes session transcripts older than `cleanupPeriodDays`, 30 days by default. Anthropic owns that sweep. [verified: `docs/pr-cost.md:3` states the window and its default; the vendor documentation was not read]
- G3. A resumed session appends to its `.jsonl` and leaves earlier bytes as they were. Anthropic owns the format. [unverified: relayed from one print-mode resume probe on Claude Code 2.1.325, not rerun for this plan] Only row 9's usefulness rests on it. If a resume rewrites earlier bytes, step 5 keeps both copies and loses nothing.
- G4. Claude Code writes a tool output over the harness's inline limit to a file under the session's `tool-results/` directory. Anthropic owns the format and the limit. [unverified: relayed from reviews of this plan, not rerun for it; the limit's size was not read]
  - A Bash overflow record in a transcript holds two parts of the output. Its model-visible content holds a pointer to the file and a preview of the first 2KB. Its `toolUseResult.stdout` holds about the first 30,000 characters. [unverified: relayed, not rerun for this plan. This branch's code-review findings file `agent-reviews/ciso-reviewer-1795981005-archive-transcripts-.md` (R1) found `stdout` a prefix of its file in 65 of 66 comparable records, at about 29,900 to 30,000 characters, with 1.9 to 2.3 KB of pointer plus preview. An earlier review measured 13 records in one session at 29,934 to 30,000 characters and found one record's field a prefix of its file. The dispatching session counted one record at 29,975 characters.]
  - A Grep overflow record, a subagent's included, holds all or nearly all of the output in its `toolUseResult.content`, for outputs up to about 35,500 characters. [unverified: relayed from the same findings file (R1), not rerun for this plan. Over this slug's session and subagent transcripts, it found the field byte-equal to its `tool-results/` file in 4 of 4 readable cases, at 22,835, 26,165, 25,954 and 30,333 characters. It found a fifth field a prefix of its file, at 35,471 of 35,519 characters, and two further fields of 37,488 and 39,397 characters with no file compared.] This session's count-only length probes over this slug's subagent transcripts found one record's field and file both 25,954 characters and another's both between 20,300 and 20,599. [verified: lengths only; bytes were not compared] What a transcript holds of other tools' over-limit output was not checked.
  - A subagent's overflow file lands under the parent session's `tool-results/` too, so the cut affects a subagent's over-limit output the same way. [unverified: relayed from earlier reviews of this plan]
  - So the archive keeps a Grep over-limit output whole or nearly whole in the sizes compared, and about the first 30,000 characters of a Bash one.
  - The sweep may delete the rest. [unverified: G2 covers transcripts, and nothing read shows the sweep deletes `tool-results/` files]

**Rows:**
1. [engineer-verified: "Yes copy must run before script's removal script"]. Covers: the copy runs before `git worktree remove`. What a failed copy does is row 24.
2. [engineer-verified: "Git worktree remove is not something that an agent should do. It should use cleanup merged branches script"]. Covers: the two cleanup scripts are the removal path this PR covers. A worktree removed any other way gets no copy.
3. [engineer-verified: "Verified copy, originals stay (Recommended)"], the option label selected on whether the step deletes originals. Covers: each copy is verified, and no original is deleted.
   - [engineer-verified: "I am open to a multi step procedure that deletes the original ones the archive copy verifies and I agree that's follow up work"]. Covers: deleting an original after its copy verifies is a later change.
4. [engineer-verified: "If a stowed user wants agent branch data archived... then all related data should be archived, no?"], relayed by the dispatching session as the engineer's typed words. Covers: transcripts ride the existing key and get no key of their own.
   - [engineer-verified: "One key, with disclosure (Recommended)"], the option label selected on whether one key covers snapshots and transcripts. Covers: one `agent_branch_records` key, with the change disclosed in `CHANGELOG.md` and `docs/agent-branch-records.md`.
   - [engineer-verified: "Why is memory even in scope."], typed in answer to whether the copy should include `memory/` files. Covers only that the engineer questioned including them.
   - The copy skips every file under `<slug>/memory/`, because nothing read shows the retention sweep deletes them. Reading "all related data" as every other regular file under the slug directory, less row 32's `tool-results/` cut, is this plan's reading. [unverified: the session's default responding to the engineer's question, not the engineer's words]
5. [engineer-verified: "Keep the branch-records root, apply the two cuts (Recommended)"], the option label selected on where archived transcripts live. Covers: they live under `<account directory>/projects/`.
   - The label's description, which named the two cuts, was the dispatching session's proposal. [unverified: not the engineer's words] Its writer-side cut keeps in-flight copies out of every slug directory, which the staging directory in the account directory satisfies. Its other cut is reader-side and belongs to the third PR.
6. [engineer-verified: "Exact slug only (Recommended)"], the option label selected on subdirectory slugs. Covers: only `projects/<worktree slug>/` is copied, so a session started in a subdirectory of the worktree is not.
7. [engineer-verified: "Yes, broad rule (Recommended)"], the option label selected on the slug rule. Covers: every character other than an ASCII letter or digit becomes `-`.
   - `scope._path_to_project_slug` still replaces only `/` and `.` (`scope.py:93`), and the second PR changes it. [verified]
   - The bash pattern `[^A-Za-z0-9]` matches ASCII ranges only under `globasciiranges`, which bash turns on by default from 5.0, below the 5.2 floor (`README.md:111`). [unverified: the bash manual was not read]
8. [engineer-verified: "I don't want to over complicate the code"]. Covers: the source side only. There is no code for a linked slug directory or a linked source entry. `find` without `-L` passes over both, and the doc says they are not copied. The destination-side link code is removed, per the engineer's "Drop it (Recommended)" (row 22).
9. [engineer-verified: "B+: copy, re-take when grown (Recommended)"], the option label selected on an archive copy that differs from its original. Covers: an archive copy whose bytes all begin the new verified copy is replaced by it.
10. [engineer-verified: "Reuse existing gates only (Recommended)"], the option label selected on live sessions, superseded by ledger decision `0b04a56a9d5b`. It had covered adding no liveness check beyond the existing gates.
    - [engineer-verified: "Keep the re-check (Recommended)"], the option label that decision records, selected on the review finding that both cleanup scripts re-scan for live processes after the copy, which this row had said they do not. Covers: the re-check ships.
    - What ships: the transcript step itself adds no liveness check. A worktree with a live process is still skipped before the archive call, by the `in-use` arm of the skip `case` in `cleanup-merged-branches.sh` and by the idle script's classification loop.
    - After a successful archive that sets `BRANCH_RECORDS_SNAPSHOT` or `BRANCH_RECORDS_TRANSCRIPTS`, each script runs `collect_process_cwds` and `worktree_in_use` again, after its success lines and before removal. A worktree in use, or one whose idle state cannot be verified, is skipped and kept, along with both branches in `cleanup-merged-branches.sh`, and a later run removes it.
    - A post-archive skip exits 0 in both scripts, as every other in-use skip does. Only a failed archive joins `SKIPPED_ARCHIVE_FAILED` or `ARCHIVE_KEPT_BRANCHES`, the lists that make either script exit 1 after its summary. Property 15's four cases assert exit 0. [verified: both scripts and their tests, read on this branch's working tree for this revision]
11. [engineer-verified: "Yes, four PRs (Recommended)"], the option label selected on the split. Covers: the writer, then the reader slug-rule fix, then archive-aware readers, then deletion of verified originals. The option's description, which gave the reason for writing the writer first, was the dispatching session's proposal. [unverified: not the engineer's words]
12. [engineer-verified: "should be trimmed"]. Covers: this plan is cut to the writer alone.
13. Choices this plan made. The first four bullets are defaults with no engineer answer. [unverified: the architect's defaults, not the engineer's words] The last bullet has one.
    - An archive copy that is a regular file holding bytes that neither equal nor begin the new copy stays, and the new copy goes beside it, instead of a refusal that keeps the worktree at every run. Any other state after a placement attempt fails the step: `<name>` still absent, a prefix copy left in place, or a `<name>` that is not a regular file. So no session lands only under a beside name.
    - The step stops at its first failed file.
    - A skipped link or non-regular entry prints nothing.
    - Each script prints one success line naming the destination, ending with row 33's suffix.
    - No retry command ships, because a failed copy keeps the worktree and the next cleanup run retries it. The engineer selected "Add the command (Recommended)" while the copy was to run after removal, and then selected "No command, rerun cleanup (Recommended)" once the copy ran before removal. [engineer-verified: "No command, rerun cleanup (Recommended)"] The option's description, which gave the reasons, was the dispatching session's proposal. [unverified: not the engineer's words]
14. The call sites and arms the design rests on. [verified]
    - `cleanup-merged-branches.sh` calls `branch_records_archive_worktree` at :1120. On failure it prints `kept (archive failed: <reason>)` and skips to the next branch, so it reaches neither the removal at :1136 nor the branch deletion.
    - `cleanup-idle-open-pr-worktrees.sh` calls it and handles a failure the same way at :404-408. It removes at :417. It exits 1 after its summary when it kept one (:443-444).
    - Inside the function, `_branch_records_make_archive_dirs` runs at :320 and a reused snapshot returns at :326-328.
    - The idle script takes its first live-process snapshot with `collect_process_cwds` before its classification loop, and that loop skips an in-use candidate before its archive call.
    - Both scripts take another snapshot after each archive's success lines, but only when `BRANCH_RECORDS_SNAPSHOT` or `BRANCH_RECORDS_TRANSCRIPTS` is set (row 10).
    - `cleanup-merged-branches.sh --all-projects` runs each repo in its own subshell (:1298).
15. `_lib_capped` caps a call at 5 seconds (`claude/.claude/hooks/_lib.sh:50-52`). The snapshot's `cp` and `diff` run uncapped (`_branch-records-lib.sh:352-358`), while its `mkdir`, `chmod` and `mv` run capped (:247, :252, :346, :385-386). [verified]
16. `test_branch_records_lib.py:56-59` pins the exact set of reason causes, and `:159-175` requires every value in the doc's reason table. [verified]
17. The README's macOS recipe puts GNU coreutils first on `PATH` (`README.md:123`), so `head`, `cp`, `touch`, `mv`, `mktemp`, `wc` and `date` are GNU there. It installs no diffutils or findutils, so `cmp` and `find` stay BSD. [verified for the README; that BSD `cmp` reads standard input for a `-` operand, and that BSD `find` takes `-path` and `-prune` as GNU `find` does, a `\( … -o -type d -name … \) -prune` group included, are unverified] `find -print0` already ships in `cleanup-merged-branches.sh:323`, `review-ledger.sh:414` and `_stow_migration_lib.sh:502`. [verified for the call sites; no macOS run of them is on record] Verification step 5 runs the new tests there.
18. Two runs that place one file at the same moment keep every byte the original still holds. [unverified: reasoning, not a test] Both copies come from one original.
    - `mv -n` refuses a name that exists when it runs, so the later run takes the equal, prefix or beside branch.
    - The tests' `mv` property pins that by writing the name just before `mv` runs.
    - Where `mv -n` cannot refuse atomically, the later rename can replace an equal copy.
    - It replaces a longer copy only if the original grew between the two copies.
    - That growth needs a live session, which row 10's check normally excludes.
19. `claude-skills/skills/period-cost-report/SKILL.md:17` says a run's report stays in its session's transcript until `cleanupPeriodDays` removes it. This PR makes that false for a worktree session on an account with the key on. [verified] The coverage notes in `docs/pr-cost.md`, `docs/cost-ledger.md` and `docs/transcript-analysis.md` stay true until a reader reads the archive. [verified only by grep for `cleanupPeriodDays`]
20. [engineer-verified: "Keep it here (Recommended)"], the option label selected on whether the `period-cost-report/SKILL.md:17` edit ships in this PR. Covers: the edit stays in this PR. The option's description, which gave the reason, was the dispatching session's proposal. [unverified: not the engineer's words]
21. [engineer-verified: "Proceed anyway"], the option label selected on the `Projected diff:` of about 650 changed lines, asked with a 400-line threshold. Covers: this PR proceeds at that estimate.
22. [engineer-verified: "Drop it (Recommended)"], the option label selected on whether to keep the destination-side link code. Covers: steps 1, 4 and 5 carry no destination-side link test, and the link-target test cases for that code are dropped.
    - Property 14's four cases pin what the step does with a link at `<name>` instead, and none writes through the link: `test_a_dangling_link_at_the_name_is_never_written_through` and the three-way parametrized `test_a_link_to_an_external_file_is_never_written_through` in `tests/test_branch_records_transcript_archive.py`. [verified: read for this revision] The engineer kept these tests (row 37).
    - Step 1's `-f` and `cmp` follow a link at `<name>`. So when an external-file link's target holds bytes equal to the original, the step returns 0 with the link left in place, and the `equal-bytes-read-as-archived` case asserts that as a pass. [verified: `_branch_records_archive_transcript_file` and that case, read for this revision]
    - That outcome counts a file outside the archive as the archived copy. Row 37 accepts it for this writer PR, and this row's label does not cover it.
    - The doc states only the general rule, that links under the account directory are followed (`docs/agent-branch-records.md:144`, the "Links and durability" bullet under "Transcript copies").
23. [engineer-verified: "Drop it, disclose it (Recommended)"], the option label selected on whether to drop the observed owner-only check on the archive copy. Covers: no run checks a copy's mode, and the docs disclose that.
    - The disclosed wording is the dispatching session's, revised by the architect for the staging directory (row 34): new directories under `projects/` are created 0700, a leftover staging directory rests on `mktemp -d`'s 0700 and the account directory's 0700, each copy is created with no group or other mode bit, and no run verifies any of them. [unverified: not the engineer's words]
24. [engineer-verified: "Keep worktree, disclose (Recommended)"], the option label selected on what a failed transcript copy does. Covers: a failed copy keeps the worktree, and the docs disclose it. The existing arm then makes the script exit 1 (row 14).
    - That the doc and the CHANGELOG say how to get out is the dispatching session's detail, not the label's. [unverified: not the engineer's words]
25. Defaults with no engineer answer. [unverified: the dispatching session's and the architect's defaults, not the engineer's words]
    - The beside name as an on-disk contract.
    - The `wait "$!"` process substitution, whose `find` status rests on a probe on bash 5.2.21 within the 5.2 floor (`README.md:111`).
    - The prefix-strip destination.
    - The quiet form, destination-confirmed placement and step 1's beside test.
    - The empty-SHORT yes.
    - The top-of-lib outputs and the full-path `mktemp -d` template.
    - The swap re-check and the slug-collision fix, both left out of scope, and Alternatives' two `cleanupPeriodDays` options.
    - Reading only the running account's config dir (M7), which narrows row 4's "all related data".
    - The Setup sentence on mode-ignoring volumes, with its by-hand check and no script readback.
    - Direct-call tests plus wiring cases, in two new files, one per seam.
    - The disclosures under Critical files.
26. [engineer-verified: "Proceed anyway"], the option label selected on the `Projected diff:` of about 1,050 changed lines, asked with a 400-line threshold after the engineer's typed "Consult the architect". Covers: this PR proceeds at that estimate. The recommendation to proceed, the finding that no split gives two safe parts under 400, and every later estimate are the architect's. [unverified: estimates, not measured]
27. [engineer-verified: "Trim further first (Recommended)"], the option label selected when the `Projected diff:` reached about 1,300 changed lines. Covers: the plan is trimmed before it goes back to review.
28. The trim's cuts, the dispatching session's proposal with two architect adjustments: no run-ending halt; no file count; tests kept for data-loss, residue and wiring paths; a CHANGELOG entry that links to the doc yet still states what changed for an account that pulls, as the ledger entry does (`CHANGELOG.md:68`, `:71`); merged ledger rows; and the nothing-to-copy case kept. [unverified: not the engineer's words]
29. [engineer-verified: "Drop it (Recommended)"], the option label selected at plan-review on whether to drop the `STALLED` reason for the transcript step's capped calls, superseded by ledger decision `fb630bce470c`. It had covered dropping the `STALLED` outcome, its test case and the stalled-row doc edit. The reason for dropping it, that the uncapped `cp` and `cmp` on the same volume usually hang first and that `mv`'s exit status then goes unread, was the architect's and no longer governs. [unverified: the architect's reasoning, not the engineer's words]
    - [engineer-verified: "Keep stalled outcome (Recommended)"], the option label that decision records, selected on the review finding that the transcript step reports a stalled-volume reason this row had dropped. Covers: the `STALLED` outcome ships.
    - What ships: when the transcript step's capped `mkdir`, `mktemp -d`, `mv -n` or `mv -f` fails with an exit status consistent with a cap kill (124, 137 or 143), the lib-private `_branch_records_set_failure_reason` sets `STALLED`. Any other status keeps that call's own reason, `DIRECTORY` for `mkdir` and `TRANSCRIPT_COPY_FAILED` for the rest. A `STALLED` test case for each of those calls and the stalled-row doc edit ship with it. [verified: `_branch-records-lib.sh:291-299`, `:319`, `:336`, `:369` and `:378` on this branch; `claude/.claude/hooks/_lib.sh:151-154`; `TestCapKilledCalls` in `tests/test_branch_records_transcript_archive.py`; `docs/agent-branch-records.md:57`]
30. [engineer-verified: "Allow agent, background it (Recommended)"], the option label selected on how a first copy runs. Covers only that an agent may run a long first cleanup, started in the background.
    - What that means for the text is the dispatching session's proposal: the two scripts' header paragraphs say a first run can outlast a Bash tool call, so start it in the background or from a terminal. They also say an interrupted run is safe to rerun. [unverified: not the engineer's words]
31. [engineer-verified: "Yes, superseded (Recommended)"], the option label selected on whether earlier-revision answers are superseded. Covers: "Yes, four PRs (Recommended)" (row 11) supersedes the earlier answers "Keep one PR (Recommended)", "Still one PR (Recommended)" and "Keep all three (Recommended)". The two reader-side commitments, "Refuse the same way as period-cost (Recommended)" and "Same account label (Recommended)", carry to the third PR as open items.
    - The row's list of which answer is which is the dispatching session's wording. [unverified: not the engineer's words]
32. [engineer-verified: "Skip memory/ and tool-results/ (Recommended)"], the option label selected on what the copy skips. Covers only that the copy skips `memory/` and `tool-results/`.
    - [engineer-verified: "I don't think those are useful to archive at all. I'm trying to think why they might be useful. What does the architect think?"], typed before that selection. Covers only that the engineer doubted the files' usefulness.
    - The option's description and these reasons are the session's and the architect's. [unverified: not the engineer's words]
      - No reader in the repo opens a `tool-results/` file, and nothing prunes the archive, so a copied one would keep its full size with no deletion bound.
      - Copying everything else, rather than listing what to copy, keeps file types the harness adds later.
    - When the selection above was made, G4 said a transcript records an over-limit output inline. [unverified: whether the selection rested on it is the session's inference, not the engineer's words]
    - [engineer-verified: "Keep the skip (Recommended)"], the option label selected on whether to keep the skip or also copy `tool-results/`. Covers only that the skip stays.
      - The question rested on the next G4, that a transcript holds only a preview and a pointer, which overstated the loss. [unverified: the dispatching session's wording, not the engineer's words]
      - The option's description, which limited the change to this plan's text, was the dispatching session's proposal. [unverified: not the engineer's words]
    - [engineer-verified: "Keep the skip, corrected (Recommended)"], the option label selected when the same choice was asked again on the corrected loss. Covers only that the skip stays, on the corrected loss.
      - The question, in the dispatching session's words, said skipping `tool-results/` "drops the tail beyond roughly 30,000 characters of each over-limit output and not the whole output". The option's description, which limited the change to this plan's text, was the dispatching session's proposal too. [unverified: not the engineer's words]
    - The current G4 gives the cut's loss as each over-limit output's text past what its transcript records. The first selection's G4 fails for Bash, whose transcript keeps about the first 30,000 characters. The third question's "each over-limit output" overstates the loss for Grep, whose transcript keeps all or nearly all of the output in the sizes compared. [unverified: the architect's reading of G4, not the engineer's words]
    - The copy reads the label's `memory/` as the slug directory's own, so a session's nested `<id>/memory/` is copied, while `tool-results/` is cut at any depth. The tests' faithful-copy property pins that reading. [unverified: the session's reading, not the engineer's words] Nothing read shows the harness writes a nested `memory/`.
33. [engineer-verified: "Add a fixed suffix (Recommended)"], the option label selected on whether the success lines carry an in-band notice. Covers only that a fixed suffix is added.
    - The option's description, which called the suffix stateless, one clause and shown on every run, was the dispatching session's proposal. [unverified: not the engineer's words]
    - The wording `(persists regardless of cleanupPeriodDays)` and its home in one lib constant are the architect's choice. It was chosen over the session's example `(kept regardless of cleanupPeriodDays)`, because both scripts' failure line already uses "kept" for a worktree left in place. [unverified: the architect's default, not the engineer's words]
    - The suffix adds to the disclosure row 4's "One key, with disclosure (Recommended)" covers. It replaces neither the `CHANGELOG.md` entry nor the doc.
34. [engineer-verified: "Use staging directory (Recommended)"], the option label selected when the dispatching session asked, in its own wording, whether to replace the per-file temporary file and its removal guard with one private staging directory per call, removed once after the loop. Covers only the choice to replace the per-file temporary file with a staging directory.
    - The specifics are the dispatching session's proposal, drawn from an architect consult. [unverified: not the engineer's words]
      - The directory is made by `mktemp -d` at the first file that needs a copy.
      - One fixed name, `<staging>/copy`, is written under `umask 077`.
      - Nothing is removed inside the loop.
      - `rm -f` of that name, then `rmdir`, runs once after the loop, only for a directory this call's `mktemp -d` made.
    - The cuts that follow from it, the per-file removal guard with its fixtures and temporary-file mode checks, and the seeded sibling `.archiving.*` directory the tests keep, are the dispatching session's too. [unverified: not the engineer's words]
35. What the staging directory rests on beyond row 34's choice:
    - `mktemp -d` creates its directory 0700.
    - A file `cp` creates with no `-p` takes its source's mode masked by the umask, while `cp` onto an existing file keeps that file's mode.
    - A function's assignment to a name its caller declared `local`, with no `local` of its own, sets the caller's variable.
    - [unverified: the `mktemp`, `cp` and bash manuals were not read. Row 17 makes `mktemp` and `cp` GNU under the README's macOS recipe.]
    - The tests check these in place of the manuals:
      - `TestStagingDirectoryModes` lists the staging directory and its `copy` with `ls -ld` from a `cmp` shim while the copy is verified, and asserts neither has a group or other bit.
      - The post-condition helper checks the same for placed copies under `projects/`.
      - Every placing test fails if the dynamic-scope bullet above does not hold.
36. [engineer-verified: "Raise the three rows (Recommended)"], the option label selected on the code-file-size question. Covers: `code-file-size-exceptions.toml` joins Critical files, with the ceilings raised for `cleanup-merged-branches.sh`, `tests/test_cleanup_idle_open_pr_worktrees.py` and `tests/test_cleanup_merged_branches.py`, each already marked `split pending`.
    - The option's description, and the reason that the new tests and wiring exceed the old ceilings, are the dispatching session's proposal. [unverified: not the engineer's words]
    - Each ceiling is an exact line count, not a cap. `evaluate` in `claude/.claude/tests/code_file_size.py` reports `OVER_CEILING` for a file above its ceiling and `UNDER_CEILING` for one below it, and `count_physical_lines` counts `\n` bytes. So the three rows must be rewritten after the last edit to those three files. [verified: read for this revision]
    - The old ceilings were 1310 for `cleanup-merged-branches.sh`, 1011 for `tests/test_cleanup_idle_open_pr_worktrees.py` and 4951 for `tests/test_cleanup_merged_branches.py`, each equal to that file's line count at `origin/main`. [verified: read from a checkout of `main` whose ref equals `origin/main`, not with `git show`, and that checkout's working tree was not checked for edits; the line counts are each file's last line number]
    - The working tree's ceilings are 1337, 1155 and 5119, each equal to that file's current line count. [verified: read for this revision]
37. [engineer-verified: "Keep tests, record the limit (Recommended)"], the option label selected on whether to keep the four link-at-name tests. Covers only: the link-at-name tests stay, and an equal-bytes link at an archive name counting as archived is accepted for this writer PR.
    - The option's description was the dispatching session's proposal. [unverified: not the engineer's words]
    - The fourth-PR deletion precondition under Out of scope that rests on this row is the dispatching session's, drawn from review findings. [unverified: not the engineer's words]

**Mechanisms:**
- M1. The copy runs inside `branch_records_archive_worktree`, before the snapshot reuse lookup, so both scripts' existing failure arm keeps the worktree. anchors: root, row1, row2, row14, row24.
- M2. Each file is copied into the call's one staging directory in the account directory, verified with `cmp`, renamed into place on one volume and confirmed at the destination, and the directory is removed once after the loop. anchors: root, row3, row5, row15, row25, row34, row35. The lighter primitives, a plain `cp` to the final name and a unit-level `cp -RPp`, fail as Alternatives says.
- M3. Placement accepts an absent name, an equal file or a byte-prefix file. It tries `<name>.<stamp>` only when `<name>` is a regular file holding other bytes, and any other state fails the step. So no archive byte is replaced unless the new copy holds it, and no session lands only under a beside name. anchors: row9, row13, row18, row22. The two lighter rules, refusing every difference and replacing every difference, fail as Alternatives says.
- M4. The byte-prefix test is `head -c` piped into `cmp -s -`. anchors: row9, row17, row25. POSIX `cmp` has no byte-count option [unverified: the POSIX page was not read], and reading `cmp`'s `EOF on` message depends on each implementation's wording and locale.
- M5. A `find -print0` process substitution, pruning the slug directory's `memory` entry and every `tool-results` directory in one `\( … -o … \) -prune` group, whose status `wait "$!"` returns after the loop. anchors: root, row4, row25, row32. A filter in the loop instead of the prune would still read both, so an unreadable subdirectory there would fail the step, which the tests' exclusion property pins. Two lighter forms of the listing fail:
  - The repo's `while read … done < <(find …)` form (the three call sites in row 17) never reads `find`'s status, so an unreadable subdirectory would read as a complete copy.
  - A listing file read after the status check needs a staging directory on every call, an all-matching one included, and a second name for the cleanup to remove.
- M6. Two new reason values in the existing `_BRANCH_RECORDS_REASON_*` scheme. anchors: row16.
- M7. `BRANCH_RECORDS_CONFIG_DIR` from `branch_records_status`, so the step reads the config dir that status already resolved and canonicalized. anchors: row14.

## Critical files

One `code-writer` dispatch takes the whole change, after Verification step 1, because the lib's contract, its tests and its docs share one context. Paths below `tests/` are under `claude/.claude/scripts/`. No row, G or M tag appears in a shipped file.

- `claude/.claude/scripts/_branch-records-lib.sh`
  - The two reason values, `BRANCH_RECORDS_TRANSCRIPTS_SUFFIX` after them with its SC2034 directive, and the two outputs declared beside :37-40.
  - `_branch_records_archive_transcripts` with its SC2034 directive, its `local staging=''` and the cleanup after the loop; `_branch_records_archive_transcript_file` for steps 1-6, which makes the staging directory at the first copy; one placement helper for steps 4 and 5; and `_branch_records_is_byte_prefix`.
  - The call between :320 and :322, the output resets, the `BRANCH_RECORDS_CONFIG_DIR` set in `branch_records_status`, `BRANCH_RECORDS_TRANSCRIPTS` added to the directive comment at :261, the header's first line, its `Provides` list and the function's own header comment.
  - Reuse: `_branch_records_make_archive_dirs`'s `mkdir` re-test pattern, the ledger writer's `date -u -r` stamp (:412) and its `cmp` status split (:440-457), and `_lib_capped`.
- `claude/.claude/scripts/cleanup-merged-branches.sh`:
  - The success line, ending with `BRANCH_RECORDS_TRANSCRIPTS_SUFFIX`, after its `archive:` line.
  - The post-archive re-check after those lines, run only when `BRANCH_RECORDS_SNAPSHOT` or `BRANCH_RECORDS_TRANSCRIPTS` is set (row 10). It reruns `collect_process_cwds` and `worktree_in_use`. It skips with the `skipped (in use by a live process)` and `skipped (cannot verify it is idle)` lines and skip reasons the classification arms already use, before the branch deletion.
  - The header's live-process window paragraph and its branch-records archive paragraph.
- `claude/.claude/scripts/cleanup-idle-open-pr-worktrees.sh`:
  - The success line, ending with `BRANCH_RECORDS_TRANSCRIPTS_SUFFIX`, after its `archived to` line.
  - The post-archive re-check after those lines, under the same condition (row 10). It reruns `collect_process_cwds` and `worktree_in_use`. It prints `  <branch>: skipped (in use or cannot be verified idle)` and adds the branch to `SKIPPED_IN_USE_BRANCHES`.
  - The header's live-worktree check window paragraph and its branch-records archive paragraph.
- `tests/_branch_records_helpers.py`: `report_call` prints `transcripts=` and `config_dir=` into two new `CallReport` fields; a driver `call_archive_transcripts` beside `call_archive` (:67-71) calls the step directly; one seeding helper writes under `<config dir>/projects/<slug>/` at mode 0644 with a fixed past mtime, computing the slug with `re.sub(r"[^A-Za-z0-9]", "-", path)`.
- The same file gains one post-condition helper, run after every call or shell in the two new files against a pre-call capture the test wrapper takes, tolerating a missing account directory. It asserts:
  - The account directory gains no top-level `.archiving.*` entry.
  - Every regular archive file present before keeps its bytes, inode and `st_mtime_ns`, unless the case expects it replaced.
  - Nothing under `<ACCOUNT_DIR>/projects/` has a group or other mode bit, read by `lstat` only, with fixtures and shims planting under `umask 077`.
  - Stderr is empty.
- Hoisted into it per `test-conventions` §6, and imported back by `tests/test_branch_records_ledger_archive.py` and `tests/test_branch_records_archive.py`:
  - `_assert_no_group_or_other_permission_bits` (`test_branch_records_ledger_archive.py:63`), generalized to take a `projects/` directory that may be absent.
  - `date_shim_body` (`test_branch_records_archive.py:67`).
  - One `find` shim that runs the real `find` for a `-print0` call and then exits 1, passing other `find` calls through.
  - A second `find` shim that emits a fixed NUL-delimited listing in a set order, or sorts the real `-print0` output with `sort -z`, so a test can place a failing file first and a succeeding file after it.
- Shims use `write_shim` (:432) and `real_binary_shim_env` (`claude/.claude/tests/helpers.py:3257`).
- The same file also gains these helpers, which the shipped tests use and the bullets above do not name:
  - `env_with_shims`, which writes one `real_binary_shim_env` shim per tool and puts the shim directory first on `PATH`.
  - `project_slug`, the `re.sub` slug rule the seeding helper computes with, and `seed_session_transcript`, which seeds the one session the cleanup-script and wiring cases share.
  - `plant_archive_file` and `plant_archive_directory`, which plant archive entries owner-only, and `archived_files`, which reads an archive directory back.
  - `capture_source_state`, which `run_lib_checked` compares before and after each direct call, so a call that changes anything under the config dir's `projects/` fails.
  - `session_opening_in_worktree_during_copy`, which starts a live process in the worktree at the transcript listing through the `find` shim `find_body_opening_a_session_in` writes, and stops it on exit through `stop_recorded_process`.
  - `env_with_process_scan_failing_after_listing`, whose `readlink` and `lsof` shims fail once the transcript listing has run. The scan before the archive therefore succeeds, and the scan after it cannot verify idleness.
  - The constants `TRANSCRIPTS_SUFFIX`, spelled out so a change to the lib's text fails the tests, `STAGING_DIRECTORY_PREFIX`, `TRANSCRIPT_MTIME_SECONDS` with its `TRANSCRIPT_STAMP`, `STAMP_DATE_FORMAT`, and `SEEDED_SESSION_FILE` with `SEEDED_SESSION_BYTES`.
- The test files:
  - `tests/test_branch_records_transcript_archive.py` (new) calls `_branch_records_archive_transcripts` and `_branch_records_is_byte_prefix` directly. It runs the shared fixture of properties 1 and 2 and the byte-prefix test under both `STATUS_SHELL_OPTIONS`.
  - `tests/test_branch_records_transcript_wiring.py` (new) goes through `branch_records_archive_worktree` and `branch_records_status`.
  - `tests/test_cleanup_merged_branches.py` and `tests/test_cleanup_idle_open_pr_worktrees.py` gain cases in `TestBranchRecordsArchive`.
  - `tests/test_branch_records_lib.py` adds the two causes to `_EXPECTED_REASON_CAUSES`, and says seventeen in `test_causes_are_the_documented_fifteen_with_distinct_neutral_documented_values`.
- Together the tests prove:
  1. Faithful copy, from one fixture:
     - The worktree is `/Ab.c d_e/w7`, at the literal slug `-Ab-c-d-e-w7`, so it also holds an uppercase letter and a digit the rule keeps. The case asserts that `project_slug` of the worktree equals that literal.
     - The config dir's path holds `*`, `[`, `&` and a backslash. An ACCOUNT_DIR set independently of it embeds the same four bytes, because the `patsub_replacement` trap in Shell traps bites on the destination side.
     - File names hold a space, a newline, a leading blank, `*`, `[a]` and a non-ASCII character.
     - Every regular file, subagent transcripts, their `.meta.json`, a nested `<id>/memory/` and a regular file named `tool-results` included, lands byte-equal with its `st_mtime_ns` under `<account directory>/projects/<slug>/`. The originals stay unchanged, and `transcripts` names the destination.
  2. Exclusions:
     - None of these is copied: the slug directory's own `memory/`, every `tool-results/` directory, a link to a file, a link to a directory, a FIFO, a `<slug>-sub` sibling and an unrelated slug.
     - The two links' targets' bytes appear nowhere in the archive.
     - Nothing is written outside the destination.
     - A `memory/` or `tool-results/` directory at mode 000 still lets the call return 0, because the prune never reads it (`requires_non_root`, the mode restored in a `finally`).
  3. Nothing to copy, from no source, an empty one or a linked slug directory, returns 0 with empty `transcripts` and leaves the account directory empty. In the linked case, the link's target still lists only its one file, and its bytes are not read back.
  4. A rerun on an unchanged source, with `cp` and `mktemp` shimmed to exit 1, returns 0, writes nothing and still names the destination.
  5. A grown original, non-empty or zero-byte at first, replaces the archive copy.
  6. Beside placement:
     - A differing original goes beside at the literal `<name>.<stamp>` from its fixed mtime, with `TZ` far from UTC, leaving the archive copy as it was.
     - So does an original whose longer archive copy holds it as a prefix.
     - A prefix copy already at `<name>.<stamp>` is replaced.
     - A further rerun adds nothing.
  7. An unplaceable name returns 1 with `TRANSCRIPT_COPY_FAILED` inside the subprocess timeout:
     - With other bytes at both `<name>` and `<name>.<stamp>`, both keep their bytes, and the post-condition helper finds their inode and `st_mtime_ns` unchanged.
     - A sibling file the same call placed before it keeps the bytes it placed, and no other name appears in the destination.
     - A FIFO or a directory at `<name>` is never read.
  8. Each failing command gives its reason and leaves no partial final file:
     - `TRANSCRIPT_COPY_FAILED` from each of these:
       - `cp`.
       - `touch`, whose recorded arguments put the original's absolute path right after `-r` and a staging `copy` last.
       - `mktemp -d` exiting 1 or printing nothing. These shims create no directory, so the post-condition helper's ban on a new top-level `.archiving.*` entry stays unconditional.
       - A `cmp` verify status of 2.
       - `date`, with a differing `<name>`.
       - The hoisted `find` shim that exits 1 after a real listing.
     - `TRANSCRIPT_COPY_MISMATCH` from a `cp` that writes other bytes, also over a listing past the pipe buffer.
     - `DIRECTORY` from a `mkdir` exiting 1 under `/projects/`, while one that made the directory before failing passes the re-test.
     - `STALLED` from each capped call stalled past the cap under the scaled `timeout` shim, with `assert_cap_engaged` around the call: `mkdir`, `mktemp`, `mv` into an absent name and `mv` over a prefix copy. After the cap kills the `mv` over a prefix copy, `<name>` still holds the prefix copy's bytes. The four cases are in `TestCapKilledCalls`. Each skips where neither `timeout` nor `gtimeout` is on PATH. No case uses 137 or 143.
  9. `mv`'s exit status never decides placement:
     - An `mv` that exits 0 without moving fails the step, with `<name>` absent or holding a prefix copy.
     - An `mv` that finds `<name>` planted just before it runs, exiting 0 or 1, judges what it finds. Other bytes go beside, the full original stays and a prefix is replaced, each returning 0, and a directory fails.
     - The status is read only after a failed placement, to tell a cap kill apart, which property 8's `STALLED` cases pin for both `mv` forms.
  10. No staging leftover on any return:
      - The post-condition helper finds no new `.archiving.*` entry.
      - A seeded sibling `.archiving.<x>/copy` keeps its bytes and inode.
      - A foreign directory a failing `mktemp` shim prints keeps its `copy`.
      - That directory is seeded before the wrapper's pre-call capture, as the seeded sibling is, and the shim only prints its path and exits 1. So the post-condition helper's ban on a new top-level `.archiving.*` entry stays unconditional.
  11. The byte-prefix test, under both `STATUS_SHELL_OPTIONS`:
      - It answers yes for equal files, a proper prefix and an empty SHORT, and for the empty SHORT even with a failing `head`.
      - It answers no for a SHORT longer than LONG, a last-byte difference, and a `head` that prints the right bytes and then fails, with a non-empty SHORT.
      - No case shims `wc`. So the blank strip and digit guard on `wc -c`'s output, and a failing `wc`, have no test.
  12. Wiring in both cleanup scripts:
      - The copy runs before removal, from `BRANCH_RECORDS_CONFIG_DIR`'s `projects/`.
      - `branch_records_status` sets `BRANCH_RECORDS_CONFIG_DIR` when ready and clears it otherwise.
      - The copy also runs while a snapshot is reused, and does not run with the key off.
      - A failed copy makes no snapshot.
      - Under the hoisted `find` shim that exits 1 after a real listing, `cleanup-merged-branches.sh` prints `kept (archive failed: <reason>)` and its `Skipped (archive failed)` line, keeps the worktree and both branches, and exits 1.
      - A rerun without the shim then archives and removes that worktree.
      - Each script prints its success line once, asserted whole with the suffix written out, for a seeded worktree whose branch sorts first, and none for an unseeded one after it, also across two calls in one shell.
  13. The step stops at its first failed file: with the second hoisted `find` shim printing a failing file first and a succeeding file after it, where the first file is an unplaceable name (the property 7 shape, other bytes at both `<name>` and `<name>.<stamp>`), the call returns 1 with `TRANSCRIPT_COPY_FAILED` and the later file is not copied.
  14. A link at `<name>` is never written through, and its target keeps its bytes:
      - A dangling link gives `TRANSCRIPT_COPY_FAILED` with the link in place where `mv -n` refuses it, or is replaced by the copy where `mv -n` replaces it. The test accepts either outcome.
      - The test's own comment says GNU `mv -n` refuses and BSD `mv -n` replaces. [unverified: row 17 makes `mv` GNU on macOS under the README recipe, so no environment this plan names runs BSD `mv`]
      - A link to a file outside the archive stays, and the copy goes beside, when the target holds other bytes.
      - It is replaced by a regular file holding the copy when the target holds a prefix.
      - It stays and reads as archived when the target holds equal bytes, the limit row 37 accepts.
  15. The post-archive re-check keeps a worktree a live process may still be using, in both cleanup scripts:
      - A session that opens in the worktree during the copy, from `session_opening_in_worktree_during_copy`, makes `cleanup-merged-branches.sh` print `    worktree:       skipped (in use by a live process)` and `cleanup-idle-open-pr-worktrees.sh` print `  <branch>: skipped (in use or cannot be verified idle)`.
      - A process scan that fails after the copy, from `env_with_process_scan_failing_after_listing`, makes `cleanup-merged-branches.sh` print `    worktree:       skipped (cannot verify it is idle)` and `cleanup-idle-open-pr-worktrees.sh` print the same skip line as above.
      - In each of the four cases the `transcripts` line still prints, the worktree stays, and the run exits 0. `cleanup-merged-branches.sh` also keeps the local and remote branch.
      - A rerun without the shim removes the worktree. In `cleanup-merged-branches.sh` it also deletes the local branch, and the failed-scan case asserts the remote branch is gone too.
      - Both helpers act at the transcript listing's `find -print0`, so these cases cover only a worktree with a transcript to copy.
- `docs/agent-branch-records.md`, carrying the disclosures rows 4, 23, 24, 30 and 33 chose:
  - The opening paragraph, "Fail direction" and "Known limits" name transcript copies beside snapshots and ledger copies.
  - "Fail direction" says the transcript copy's `mkdir`, `mktemp` and `mv` run under the 5-second cap where `timeout` or `gtimeout` is on PATH, and that a cap kill fails the copy with the stalled-call reason (row 29). Its next bullet says the copies' other calls, such as `cp`, `cmp`, `diff` and `find`, and a shell test, run uncapped.
  - The stop bullet under "Ledger copies" says the key also stops transcript copies, with no transcript-only switch, and that copies already made stay until removed by hand.
  - Setup's "Before step 5" paragraph (:9) says to enable the key only on a volume that stores POSIX modes, because one that ignores them exposes full transcript content. It gives the by-hand check: `chmod 600` and `ls -l` on a file on the volume that holds `<account directory>` and, when `<account directory>/projects/` is a link, on the volume it points to (row 25).
  - "What a run prints" gains the two success lines with row 33's suffix, and says that with the key on, a worktree with no `transcripts` line had nothing copied.
  - The post-archive re-check (row 10) appears in two places:
    - "What a run prints" says that with the key on, each worktree is checked again for a live process after each successful archive, and skipped when it is in use or its idle state cannot be verified. It gives each script's skip lines, and says the worktree's `archive` and `transcripts` lines still print and a later run removes it once it is idle.
    - Coverage, under "Transcript copies", says writes a session makes during the run may not be copied, and the worktree is still removed once the re-check finds no live process.
  - The reason table gains one row per new value, and the existing stalled-call row adds the transcript copy's capped `mkdir`, `mktemp` and `mv` (row 29).
    - Copy failure lists its causes: a full or dropped volume, an unreadable source file or unsearchable subdirectory, an archive `<name>` that is not a regular file, and other bytes at both `<name>` and `<name>.<stamp>`.
    - It points the reader at `<account directory>/projects/<slug>/` to inspect by hand.
    - It tells the reader to move a differing archive copy aside and never delete it, because that copy can hold bytes the original no longer has.
    - Mismatch tells the reader to rerun once no session runs, because a session wrote during the copy, possibly through a path sharing the slug.
    - A mismatch that repeats with no session running means the volume returned other bytes.
  - The "For transcript copies:" list under "Snapshots" states, one bullet each:
    - New `projects/` directories are 0700.
    - The staging directory is 0700 from `mktemp -d`.
    - The account directory's 0700 is best-effort, because its `chmod` ends `|| true`.
    - Each copy has no group or other bit.
    - No run verifies any of these (row 23).
    - A volume that ignores modes exposes transcripts to every local account that can read it and to anyone holding the drive. That volume is the one holding `<account directory>` or, when `<account directory>/projects/` is a link, the one it points to.
  - A new "Transcript copies" section after "Snapshots" states, one bullet each:
    - Layout and content:
      - The location, `<account directory>/projects/<slug>/`, and the slug rule.
      - The equal, grown and beside outcomes, with the beside-name contract. A reader treats a beside copy as a separate generation, and a rewritten session gains one full beside copy at each changed re-archive.
      - What is copied: every regular file except the slug directory's own `memory/` and every `tool-results/`.
      - What a copy holds: prompts, replies, the tool output a transcript records and anything pasted. It persists regardless of `cleanupPeriodDays`.
      - Tool output over the harness's inline limit is saved to a file under `tool-results/`, which the copy omits. Depending on the tool, a transcript records all or nearly all of it, or only part, and the sweep may delete the part the copy lacks (G4).
    - Coverage:
      - The copy reads only `<config dir>/projects/<slug>/`. A `transcripts` line means at least one file was found there, not that every session was.
      - Not copied: subdirectory sessions, a slug the harness spells differently, another account's sessions, swept sessions, links and non-regular entries.
      - Nothing is copied, and no `transcripts` line prints, for no sessions, a linked slug directory, an unsearchable `projects/`, and worktrees removed before this version.
      - A path sharing the slug is copied too (G1).
    - Space and cost:
      - Originals stay, so the archive volume grows.
      - `Archive: ready` checks no free space.
      - `--dry-run` previews no copy.
      - `du -sh` and `find … -type f | wc -l` on `<config dir>/projects/<slug>/` give an upper bound.
      - Run time grows with the file count.
      - A rerun reads both sides of every file.
    - Time (row 30):
      - A run prints nothing while copying, and `cleanup-merged-branches.sh` names the branch first.
      - A growing `copy` in an `.archiving.*` directory tells a running copy from a stalled one.
      - Start a first run in the background or from a terminal, because it can outlast a Bash tool call.
      - An interrupted run is safe to rerun.
    - Failure and ways out (row 24):
      - Fix the cause, or set the key false as the stop bullet under "Ledger copies" says.
      - A failed copy keeps the worktree, and for `cleanup-merged-branches.sh` its local and remote branch, and the script exits 1.
      - The next run retries.
      - A hand removal leaves no snapshot and no copy.
    - Leftovers:
      - An `.archiving.*` directory comes from a killed run, a failed cleanup `rm` or `rmdir`, or a `mktemp -d` that made its directory and then failed.
      - List them with `find <account directory> -maxdepth 1 -name '.archiving.*'`, and treat them as transcript content.
      - A leftover holding no `copy` holds no transcript bytes, and `rmdir` removes it.
      - Keep a leftover holding a `copy` until an archive file for that session equals the leftover `copy` or begins with it, and never place it over an existing archive file. A leftover records neither its session nor its file name, and it can hold the last copy once the `cleanupPeriodDays` sweep (G2) removes the original.
    - Links and durability:
      - Links under the account directory are followed, so a cross-volume `mv` is a copy and a removal. [unverified: reasoning from GNU `mv`'s cross-device fallback, not run]
        - A cap kill can leave a truncated file, which the next completed run repairs.
        - A transcript whose move takes over 5 seconds fails at every run.
      - "Verified" means read back equal right after writing, not durable on disk.
    - No script restores from or backfills the archive: restoring is a manual copy back, and no `transcript-analysis.py` command reads the location.
- `docs/scripts.md`: the sentences at :376 and :400 add the transcript copy, and each says the script checks a worktree again for a live process after a successful archive and before its removal (row 10).
- `CHANGELOG.md`: one entry under `## [Unreleased]`, `### Changed`, in the shape of the ledger entry (`CHANGELOG.md:64-72`). It says that with the key on, both cleanup scripts now copy a worktree's transcripts before removal and print one `transcripts` line for each copied worktree, ending with `(persists regardless of cleanupPeriodDays)`. It records only what changed for an account that pulls, and links to the "Transcript copies" section for space, run time, what is not copied, leftover `.archiving.*` directories and the rest:
  - An account that already has `agent_branch_records` on starts copying transcripts at its first cleanup run after the pull. The change is live on `git pull`.
  - A copy holds prompts, replies, tool output and anything pasted, persists regardless of `cleanupPeriodDays`, and has no deletion bound.
  - The archive volume grows by each removed worktree's transcript size.
  - Re-check the archive root's sync and backup exclusion before the next cleanup run, because it now covers transcript content.
  - On an archive root whose volume ignores POSIX modes, the transcript copy is readable by every local account that can read the volume and by anyone holding the drive, so set the key false before the next cleanup run.
  - A failed copy keeps the worktree, and for `cleanup-merged-branches.sh` its local and remote branch, and the script exits 1.
  - With the key on, each worktree is checked again for a live process after each successful archive, and is skipped when in use or when its idle state cannot be verified. Its `archive` and `transcripts` lines still print, and a later run removes it (row 10).
  - Setting the key false stops it, along with snapshots and ledger copies.
- `claude-skills/skills/period-cost-report/SKILL.md:17`: the first sentence adds a clause. On an account with `agent_branch_records` on, a cleanup script that removes this session's worktree first copies the transcript into an archive that nothing prunes. The second sentence's "avoids that" then covers the copy too. `/skill-review` runs on the edit through `/code-review`.
- `code-file-size-exceptions.toml`: the `ceiling` of three rows already marked `split pending` is raised, for `claude/.claude/scripts/cleanup-merged-branches.sh`, `tests/test_cleanup_idle_open_pr_worktrees.py` and `tests/test_cleanup_merged_branches.py`, because the new tests and wiring exceed their old ceilings (row 36).

Projected diff: about 1,050 changed lines (row 26).

## Verification

1. Slug rule, by hand, from your own terminal, before the `code-writer` dispatch. [unverified until run]
   - In a scratch `mktemp -d` directory, run `claude -p` with a one-word prompt in throwaway directories whose names hold `_`, a space, `@`, `+` and `~`, and in one whose `pwd -P` slug runs past 200 characters. Compare each new `projects/` name with `re.sub(r"[^A-Za-z0-9]", "-", <pwd -P output>)`.
     - A `_` mismatch contradicts row 7, so stop and ask the engineer.
     - Any other mismatch, or a shortened name, becomes one Known-limits line.
     - The scratch sessions are left to the sweep (G2).
   - Then run a read-only check that writes nothing and prints only to the terminal. For each `git worktree list --porcelain` path, classify `${path//[^A-Za-z0-9]/-}` under the real sessions' config dir as a non-link directory, a link or missing. [unverified: this check and its outcomes are the session's proposal, not the engineer's words]
     - A missing slug that matches a `projects/` entry once both drop every non-alphanumeric character contradicts G1, so stop and ask the engineer.
     - Pass only when some non-link slug directory's prune-and-list `find` is non-empty.
     - Otherwise record G1's real-worktree test as not confirmed, and keep the doc's unconfirmed-characters line.
   - The PR description records only these, never paths, names or counts:
     - The matched characters and `LC_CTYPE`.
     - Pass, fail or inconclusive.
     - Whether any porcelain path differs from its resolved path.
     - Layout shapes from the fixed set `<id>.jsonl`, `<id>/subagents/*.jsonl`, `*.meta.json` and `unrecognized entry kind`.
     - That the shipped copy was not run end to end against a real session.
   - Read the largest slug directory's size privately, and change the "first run can outlast a Bash tool call" wording if it understates it.
2. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. A change to `docs/agent-branch-records.md` selects all of `claude/.claude/scripts/tests/` (`select-tests.py:1040-1050`), which holds every new and changed test.
3. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`.
4. `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck`.
5. macOS, by hand, on a machine set up per `README.md` § "Requirements". [unverified until run]
   - Run `scripts/venv-run.sh pytest claude/.claude/scripts/tests/test_branch_records_transcript_archive.py claude/.claude/scripts/tests/test_branch_records_transcript_wiring.py`, which exercises BSD `cmp` and `find` with GNU `head`, `mv` and `date` (row 17).
   - Record the bash version.
   - Without a macOS machine, the PR description records the step as not run. It names three items as open: BSD `cmp` reading `-`, BSD `find`'s `\( … -o -type d -name … \) -prune` group, and `wait "$!"` returning `find`'s status on that bash.
6. The doc's leftover-listing and sizing commands, by hand. [unverified until run]
   - Run `find <account directory> -maxdepth 1 -name '.archiving.*'` on a scratch account directory seeded with one `.archiving.<x>/copy`. It must list that one directory, as the doc says.
   - Run `du -sh` and `find … -type f | wc -l` on a scratch `<config dir>/projects/<slug>/` holding transcript files plus one `memory/` file and one `tool-results/` file. Their counts must sit visibly above the copied set, as the doc's "upper bound" says.
   - The PR description records pass, fail or not run. A mismatch changes the doc, not the check.

## Out of scope

- Reading the archive: no `transcript-analysis.py`, `period-cost`, `pr-cost`, `cost` or `cost-ledger` path reads `<account directory>/projects/` until the third PR, which also changes the `cleanupPeriodDays` coverage docs and carries row 31's two reader-side commitments (rows 11, 19).
- The readers' slug rule (`scope._path_to_project_slug`, `analyze-context.py`'s `cwd_to_project_key`, and the `evals/` and `claude-skills/skills/tests/` spellings with `/` alone), which the second PR changes and pins against the bash rule (row 7).
- Deleting a verified original, the fourth PR (row 3). This step's exit 0 is not its verification. Before deleting, the fourth PR must:
  - Compare bytes at the final archive path.
  - Flush the copy.
  - Check that the archive copy is a non-link regular file inside the archive tree and is not the same file as the original. A deletion may only follow that check, because this PR counts an equal-bytes link at an archive name as archived (row 37).
  - Leave every `tool-results/` file in place, because it has no archive copy (row 32).
- Backfilling earlier-removed worktrees, and a retry or backfill command (row 13).
- Copying a linked slug directory or entry (row 8), `<slug>/memory/` (row 4) or any `tool-results/` directory (row 32).
- A copy-time re-check against a source file swapped to a link between `find` and `cp`, which needs a writer under the slug directory beyond the cooperative declaration this plan is reviewed under.
- Subdirectory sessions (row 6), another account's sessions (M7), and worktrees removed other than by the two cleanup scripts (row 2).
- Separating paths that share a slug (G1); the fourth PR must establish each original's ownership, or fix the slug, before deleting.
- A per-file path in a reason (reasons stay fixed one-line strings, `_branch-records-lib.sh:19`, and the doc's copy-failure row names each cause), a start-of-copy progress line, and a `--dry-run` or `--list-removable` preview of copies.
- A transcript-only switch (row 4), a run's check that the volume honors modes (row 23), and a script readback of a file's mode (row 25); Setup gives a by-hand check.
- Pruning the archive, and the harness's retention sweep (G2).
- Locale-independent slugs for a non-ASCII path: outside a UTF-8 locale bash writes one `-` per byte [unverified: relayed from a probe], and the doc names such paths as unconfirmed (G1).
