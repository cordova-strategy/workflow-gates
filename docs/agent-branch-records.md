# Agent branch records

With the `agent_branch_records` key on, `cleanup-merged-branches.sh` and `cleanup-idle-open-pr-worktrees.sh` copy a worktree's gitignored `agent-reviews/` directory into an archive before `git worktree remove` deletes it. The review-ledger retention sweep in `review-ledger.sh` is the archive's third writer: it copies each stale `review-narrative-ledger/*.jsonl` file before it deletes the file. The key is a per-account `bool` in `claude-config.toml` and defaults to `false`. The archive root is `~/.local/state/agent-branch-records/`, fixed in code.

## Setup

`~/.claude/scripts/setup-branch-records-archive.py` sets up one account's archive per run. Its module docstring owns the output lines, the refusal reasons and the exit status. Moving an existing root to another volume is manual and not covered here.

- Every command below spells the installed path, `~/.claude/scripts/setup-branch-records-archive.py`. With `CLAUDE_CONFIG_DIR` unset it acts on `~/.claude`. From a shell that sets the variable, the prefix `env -u CLAUDE_CONFIG_DIR` reaches `~/.claude`, and `CLAUDE_CONFIG_DIR='<absolute config dir>'` names another account.
- An agent session runs the real form only when the engineer's own message in this session asks for that account's change, because the real form writes the key through `config-set.sh` (`docs/config-file.md` § "Writing a value"). Approval for one account covers that account only.
  - An answer to the agent's question counts as asking only when the question named all three of these:
    - that account's `Account:` line from its `--check`;
    - that the real form turns that account's archive setting on, and that turning it off later lets the next ledger sweep delete due ledger files with no copy (see "Ledger copies");
    - on `Root: ready`, the resolved root that `--check`'s `Root:` line names, which the real form uses as the archive.
  - The agent runs the real form with the same account prefix as the `--check` whose `Account:` line it showed, because the script does not compare the account with that approval.
- An agent passes a folder option or `--confirm-disk` only on the engineer's own message:
  - a folder option, only when the engineer's own message names that choice;
  - `--confirm-disk`, only after the engineer's own message confirms the mount point on a `Folder:` line the agent showed;
  - relayed or quoted text counts as neither.
- After a disk mismatch or a `Folder: refused`, an agent follows the refusal's next step and never takes a mount point from a refusal.
- An agent never creates, removes or renames anything at the root path, and never creates the readiness file, except through the script's real form.
- An agent single-quotes every path it spells in a command, the account prefix, `--folder` and `--confirm-disk` included. A volume's name, and so its mount point, can hold shell syntax.
  - When a value holds a single quote, the agent stops and tells the engineer which account and folder it concerns.
  - The agent shows the value only as plain text.
  - The agent never writes the value inside a runnable command.
  - The engineer then types that account's commands in their own terminal, quoting the values themselves.

The review-ledger sweep writes the archive from whichever process runs `review-ledger.sh append` or `clear-stale`, so that process needs write access to the archive root until the account directory exists, write access to the account directory once it does, and write and search access to the account directory's `review-narrative-ledger/` subdirectory.

1. Run `~/.claude/scripts/setup-branch-records-archive.py --check`, and check that the `Account:` line names the account the engineer meant. Its exit 1 is normal before setup, so read its lines. `Archive: ready` with exit 0 means the account is already set up. An agent shows the engineer that check's `Account:` and `Archive:` lines. The flow for that account then ends, and the next account starts from step 1.
2. On `Root: none`, before offering the default folder, run both checks:
   - `ls -ld ~/.local ~/.local/state` shows that neither is a link.
   - `df -P ~ ~/.local ~/.local/state` shows the same `Mounted on` value on all three lines, so neither `~/.local` nor `~/.local/state` is a mount point.
   - An `ls` or `df` error saying a path does not exist passes for that path, because the real form creates it. `df` still prints a line for each path that exists, so a mount at `~/.local` shows whether or not `state` exists.

   The engineer chooses one of two folders. The script shows no disk for the default folder, which lands wherever those paths resolve. Nothing prunes the archive (see "Known limits").
   - The default folder, `~/.local/state/agent-branch-records`, only when neither is a link or a mount point. Go to step 3.
   - Their own folder, the only choice when either is a link or a mount point:
     1. The engineer creates it empty with `mkdir -m 700` while the volume is mounted. The script does not check that the engineer owns it or that group and other are shut out, but it refuses a folder the running user cannot read, write and search.
        The engineer does not name `~/.local/state` itself, because the archive root would then link to the folder that holds it.
        An entry Finder adds, such as `.DS_Store`, counts as an entry.
     2. Run `~/.claude/scripts/setup-branch-records-archive.py --check --folder '<dir>'`, with `<dir>` an absolute path because a `~` does not expand inside the single quotes, and show the `Folder:` line. Read that line, not the exit status, because the check exits 1 while the root is absent.
     3. The engineer confirms that the line names the mount point they expect.
        - For a folder meant to be on another volume, that is the volume's own mount point.
        - A parent folder or `/` means the folder is not on it, usually because the volume is unmounted.
        - For a folder on the main disk, that disk's mount point, `/` or a separate home partition, is the expected answer.
        - On macOS the internal disk previews as `/` even though `df` shows `/System/Volumes/Data`.
3. Before any real run, the engineer excludes the chosen folder from every sync or backup client that copies off the machine, or says none does.
   - The folder to exclude:
     - the named folder, and also the root path `~/.local/state/agent-branch-records`, which links to it, so a client that matches exclusions against the unresolved path does not walk `~/.local/state` and follow the link;
     - on `Root: ready`, the resolved root the line names, and also the root path `~/.local/state/agent-branch-records` when it is a link;
     - for the default folder, `~/.local/state/agent-branch-records`.
   - A client that can exclude only an existing folder needs a named folder, so the engineer goes back to step 2 and chooses their own. Excluding `~/.local/state` instead would also exclude every other tool's state there.
   - A client that can exclude only an existing path excludes the root link as soon as the real run creates it.
   - An agent goes on only after the engineer's own message says so.
4. Run the real form, never with `sudo` (step 5 says what that leaves behind):
   - On `Root: none`, `~/.claude/scripts/setup-branch-records-archive.py --default-folder`, or `~/.claude/scripts/setup-branch-records-archive.py --folder '<dir>' --confirm-disk '<mount point>'`, with `<dir>` an absolute path and the mount point the engineer confirmed, copied unchanged from the `Folder:` line.
   - On `Root: ready`, `~/.claude/scripts/setup-branch-records-archive.py` with no folder option. For a root built by hand that already has its readiness file and was never smoke-tested, the engineer runs the smoke-test block on it before this step.
   - Whatever the exit status, check that any `Account:` or `Archive: ready` line names the account the engineer approved, and on `Root: ready` that the run's `Root:` line names the resolved root the engineer approved. If a line differs:
     - An agent reports the lines and stops.
     - The setting of the account the run named may now be on, and turning it off goes through `docs/config-file.md` § "Writing a value".
     - The approved account still needs its own run from step 1.
   - An `Archive: unavailable` line's reason is in "When a script refuses".
   - After `Archive: ready`, the engineer runs the smoke-test block on the resolved root from their own terminal, to check that terminal's own access. Then repeat from step 1 for the next account.
5. On `Root: unusable`, or a refusal whose next step names step 5, an agent reports the line and stops. Never rerun the script with `sudo`, because a root-owned `~/.local/state` and a root-owned account config file follow. The rest of this step is the engineer's, from their own terminal:
   - Inspect first, with `ls -ld` on the root path and `ls -lA` on what it holds or links to.
   - A link to an unmounted volume: mount it and rerun step 1.
   - A folder above the root that is not a directory, a dangling link included: fix that entry, which other tools may use, then rerun step 1.
   - A link or an empty directory no longer needed: remove a link with plain `rm` on the root path, with no `-r` and no trailing slash, and an empty directory with `rmdir ~/.local/state/agent-branch-records`. Then rerun from step 1, so the script smoke-tests the new root.
   - A directory that holds anything: never delete it while it holds account directories, because it may hold the only copies of archived records (see "Ledger copies").
   - A root built by hand on the intended, mounted volume, from the engineer's own terminal and never from an agent session:
     1. Run the smoke-test block on it.
     2. Confirm the volume is mounted, because a readiness file on a bare mountpoint passes the check while the volume is absent.
     3. Create the readiness file with `touch ~/.local/state/agent-branch-records/.agent-branch-records-root`.
     4. Rerun this section's step 1, so `Root: ready` leads to step 3 and step 4's real form.
   - Any other reason: fix the entry the reason names, then rerun step 1.
     - For a permission error, restore search and write access to the folder the failed step names, and to `~/.local/state` and `~/.local`, owner included, from the engineer's own terminal and never with `sudo`.
     - For an I/O error, check that the volume grants access to the process that ran the script.
6. After an interrupted run of the script or of the smoke-test block, a stderr line about a failed undo step, or a refusal that says to follow step 6, an agent reruns `--check` and reports its lines. It removes nothing. Every removal below is the engineer's, from their own terminal:
   - Every removal below, `rm` and `rmdir` included, follows `ls -lA '<folder>'`, with the folder an absolute path in single quotes as in the smoke-test block. Each `rm -r` names only the entries that listing showed, each spelled in full, so no glob reaches `rm -r`.
   - `Root: none`: with the volume mounted, remove each listed `.agent-branch-records-setup.*` scratch directory from `~/.local/state` or the named folder with `rm -r '<folder>/.agent-branch-records-setup.<suffix>'`, and any readiness file left in the named folder with plain `rm '<folder>/.agent-branch-records-root'`, then rerun from step 1.
   - `Root: unusable` for an empty root directory, or one holding only `.agent-branch-records-setup.*` entries: remove the listed entries with `rm -r '<folder>/.agent-branch-records-setup.<suffix>'`, then the directory with `rmdir ~/.local/state/agent-branch-records`, and rerun from step 1. Never complete it with `touch`.
   - `Root: ready`: remove any listed `.agent-branch-records-setup.*` scratch directory left in the root with `rm -r '<folder>/.agent-branch-records-setup.<suffix>'`, then rerun from step 1.
   - After a stderr line saying the archive setting may be on, or a killed run, `--check` prints an `Archive:` line unless the setting reads off or `clear-stale` failed.
   - To turn the setting off, follow `docs/config-file.md` § "Writing a value". The next sweep then deletes due ledger files with no copy (see "Ledger copies").

The engineer runs the smoke-test block from their own terminal as their own user, because `Archive: ready` does not check that `cp -RPp`, `diff -r` and `mv` work there:

- on the resolved root after step 4's `Archive: ready`, to show their terminal's own access;
- on a root built by hand, before its `touch`, or before step 4 when its readiness file already exists;
- after a smoke-test refusal, on the folder that failed, `~/.local/state` for the default folder or the named folder, to see the tool's own message.

The smoke-test block is the hand form of the script's own smoke test. It takes a target folder, written as an absolute path because `~` does not expand inside the quotes. It creates nothing when the folder does not exist and never creates the root.

```bash
folder='<folder to test>'
scratch="$folder/.agent-branch-records-setup.hand"
mkdir -m 700 "$scratch" && {
  mkdir "$scratch/sample" "$scratch/sample/dir" && printf 'text\n' > "$scratch/sample/file" &&
    chmod 644 "$scratch/sample/file" && chmod 755 "$scratch/sample/dir" &&
    cp -RPp "$scratch/sample" "$scratch/copy" && diff -r "$scratch/sample" "$scratch/copy" &&
    mv "$scratch/copy/file" "$scratch/copy/renamed"
  rm -r "$scratch"
}
```

Reading the block's result:

- A block that prints nothing passed, provided no shell alias or function shadows `cp`, `mv`, `rm` or `diff`.
- A failing command's message names the cause. It does not show that the volume cannot hold the archive.
- A pass in the engineer's terminal beside the script's smoke-test failure points at the agent session's own access, which the ledger sweep also runs with, or at a different `cp`, `diff` or `mv` on the agent's PATH. The engineer then chooses another folder or gives the agent session's processes that access or tool.
- The script's smoke test shows only the access and tool choice of its own process, because it runs the `cp -RPp`, `diff -r` and `mv` its PATH finds, as the archive writers do.

## What a run prints

These bullets cover the worktree cleanup scripts. The review-ledger sweep's output is under "Ledger copies".

- `Archive: ready (<account directory>)` means the key is on and the root passed its checks. It does not promise that a copy will succeed.
- `Archive: unavailable (<reason>)` on `--dry-run` previews the refusal and exits 0.
- A real run that finds the archive unavailable prints the reason on stderr and exits 1 before removing anything in that repo. Under `--all-projects`, the sweep continues with the next repo and the overall exit is 1.
- A worktree whose copy fails prints `kept (archive failed: <reason>)` and stays, and the script exits 1 after its summary. `cleanup-merged-branches.sh` also keeps that worktree's local and remote branch.
- `cleanup-merged-branches.sh --list-removable` prints no `Archive:` line. When the archive is unavailable, it prints no list line for that repo, names the reason on stderr and exits 1.

## When a script refuses

A cleanup script that cannot archive a worktree keeps it and exits 1. The review-ledger sweep that cannot archive a ledger file keeps the file and does not change the trigger's exit status. The first column is the printed reason. Every fix in the second column is the engineer's act from their own terminal, and an agent reports the printed reason and changes nothing beyond the steps that § "Setup" lets it run.

| Reason | Fix |
|---|---|
| `the config directory or the archive setting could not be resolved` | Use an absolute `CLAUDE_CONFIG_DIR`, set `HOME`, or repair the install: the config schema is unreadable, lacks the key's row, or the config directory cannot be canonicalized. |
| `the archive root is missing its readiness marker` | Run § "Setup" from step 1.<br>If the root is a dangling link, mount the volume first.<br>If `HOME` is unset, set it. |
| `a filesystem call under the archive root did not answer in time` | A call hit the 5-second cap, usually a stalled mount: check the volume and rerun.<br>A ledger copy that outlives the cap also shows it, and it ends archiving for that sweep. |
| `the archive root is not writable` | Fix the root's mode, or remount it writable. |
| `this account's archive directory is not writable` | Fix its mode, or remount the volume writable. |
| `the worktree's repository root or ledger key could not be resolved` | Repair the worktree so `git rev-parse --show-toplevel` succeeds, then rerun. |
| `agent-reviews is not a plain directory, or holds an entry that is neither a regular file nor a directory` | Remove or replace each entry that `find agent-reviews ! -type f ! -type d` lists, and make `agent-reviews` itself a plain directory. |
| `an archive directory could not be created` | Check the volume's space and permissions. |
| `the snapshot directory could not be created` | Check the key directory's permissions. |
| `copying agent-reviews failed` | Free space, fix an unreadable file, or rerun § "Setup"'s smoke test. |
| `the snapshot copy of agent-reviews differs from the original` | Rerun, and if it repeats, run § "Setup"'s smoke test. |
| `the snapshot manifest could not be written` | Check the volume's space and permissions, then rerun. |
| `copying a review ledger file failed` | Free space, or fix ownership or permissions so the running user can read the ledger file and write and search the account directory's `review-narrative-ledger/` subdirectory. Do not widen group or other permission bits. The next sweep retries. |
| `the archived copy of a review ledger file differs from the original` | The volume returned different bytes than were written: run § "Setup"'s smoke test. The next sweep retries. |
| `the archive setting in claude-config.toml could not be read as true or false` | A `_config.sh: warning: skipping malformed line` on stderr names the line.<br>A line that mentions the key but does not parse, or whose value is not bare `true` or `false`: the engineer fixes that line and restores the value they set.<br>`claude-config.toml` is unreadable: restore read permission.<br>A directory on its path is not searchable: restore search permission.<br>A regular file sits where a directory belongs on its path: replace it with a directory.<br>A dangling or looping link sits on its path: repair the link or fix `CLAUDE_CONFIG_DIR`.<br>A directory or FIFO sits at its path: replace it with a regular file. |

## Fail direction

- Key off: the cleanup scripts and `review-ledger.sh clear-stale` print no `Archive:` line and refuse nothing, though `_config.sh` still warns on stderr about any bad line in `claude-config.toml`. That warning can also appear on an `append` with a due ledger file. A config directory or schema that cannot be resolved is the exception and refuses regardless of the key (the first table row, except its canonicalization cause, which refuses only with the key on). For the ledger sweep, a config schema that is unreadable or lacks the key's row keeps the due ledger files and warns. An unresolvable config directory makes `review-ledger.sh` exit 2 before any sweep.
- A key that cannot be read as on or off refuses: a malformed or non-boolean `agent_branch_records` line, or a `claude-config.toml` that cannot be read (see the last table row).
- Some failures read as off and remove worktrees with no snapshot, and a missing `Archive: ready` line is the sign of each. The cases:
  - A misspelled key name, including `agent-branch-records`, is not detected, and only `_config.sh`'s stderr warning marks the line.
  - A transient read failure inside the config reader reads as off.
  - A stat error such as EIO, ESTALE or ETIMEDOUT under a searchable parent directory reads as off.
- The same three cases also delete due ledger files with no copy:
  - The `append` sweep prints no `Archive:` line, so for the misspelled key only `_config.sh`'s stderr warning marks it.
  - `review-ledger.sh clear-stale --dry-run` detects only a persistent cause, such as the misspelled key.
  - A transient config-reader or stat failure leaves no sign for `append`.
- The snapshot copy steps are not time-capped. A stalled volume hangs the run but never reaches removal.
- A ledger copy's calls on the archive are capped at 5 seconds where `timeout` or `gtimeout` is on PATH. A stall ends archiving for that sweep and keeps the due files. The cap bounds each call, not the sweep, so a volume that answers slowly within it has no sweep-level bound. A kept file is due again on every later `append`, which pays a stalled call's cap again. Some calls stay uncapped. A call blocked in uninterruptible I/O ignores the cap. Either can hang `append` while it holds its ledger lock.
- An `unavailable` archive keeps every due ledger file. A file the sweep can never copy stays and warns on every `append` until someone removes it.

## Snapshots

- Account directory: `<root>/<account>/`, where `<account>` is the config directory's canonical path with `%` written as `%25` and `/` as `%2F`.
- Snapshot: `<account directory>/branches/<repo-hash>.<branch-hash>/<UTC stamp>.<pid>.<n>/`, holding `agent-reviews/` (absent when the worktree had none) and `manifest.json`.
- A snapshot is complete only once its `manifest.json` exists, because the manifest is written last.

To find one, search `<account directory>/branches/*/*/manifest.json`, using the directory the `Archive: ready (...)` line prints, for the `branch` and `main_worktree_path` fields. No script restores a snapshot, so restoring is a manual `cp -R` of its `agent-reviews/`.

Account directories are not an access boundary, because every account runs as the same OS user. Snapshots and ledger copies are created owner-only, which a volume that ignores POSIX modes does not enforce. The manifest is a plain JSON file that any process of the same OS user can write.

## Ledger copies

With the key on, the retention sweep copies each stale regular `review-narrative-ledger/*.jsonl` file into the archive before it removes the file. Both `review-ledger.sh append` (at the end of each successful call, with the fixed 30-day floor) and `review-ledger.sh clear-stale` run it. It covers every repo hash in the ledger directory. A file whose copy fails stays. `.lock` files and `*.jsonl` symlinks and FIFOs are removed without a copy.

- Layout: `<account directory>/review-narrative-ledger/<stem>.<UTC stamp>.jsonl`. `<stem>` is the ledger file's name without `.jsonl`, and the stamp is the file's last write.
- A repeat sweep of an unchanged file rewrites the same copy.
- A stem's copies are segments. A sweep that removes a file leaves the next `append` to start a new one, so one stem's copies can hold disjoint rows.
- To read a stem's full history, concatenate its copies in stamp order, skipping each copy that is a byte prefix of the next.
- No script restores a ledger copy, and this doc gives no procedure for writing rows back into the live ledger.
- Read the stem before deleting the ledger file, which the Reset bullet in `docs/scripts.md` has the reader do. Find the stem in one of these places:
  - The file name after `files=` in `show`'s header, minus `.jsonl`. The Reset bullet covers a header with one path.
  - After a sweep has removed the branch file, `show` prints `review-ledger.sh: no ledger for this branch (<path>).` with an empty `files=` header. The file name of `<path>`, minus `.jsonl`, is the stem.
  - A real `clear-stale` prints `archive and evict: <name>` for each file it copied and removed. `<name>` minus `.jsonl` is the stem.
- `<ledger_key>.*.jsonl` finds a branch's copies from a snapshot manifest's `ledger_key`.
- Failure: `append` prints at most one stderr line per sweep, `review-ledger.sh: retention sweep kept <N> ledger file(s) past retention because they could not be archived: <reason> (see docs/agent-branch-records.md)`, and its exit status does not change. `<N>` counts every kept file, but `<reason>` is the first kept file's, so other kept files can carry different reasons. The line repeats on every `append` until the cause is fixed.
- A kept file remains the branch's ledger file, and the next `append` for that branch writes onto it.
- A real `clear-stale` reports the sweep as follows:
  - It names each kept file with the reason it was kept (`keep: <name> (<reason>)`).
  - After a stall or a directory failure ends archiving, `clear-stale` gives later files that reason without a copy attempt.
  - `clear-stale` also prints the stderr line above.
  - `clear-stale` prints `Archive: ready (<account directory>)` or `Archive: unavailable (<reason>)` first, even before any ledger directory exists.
  - Its exit status does not change.
- `append` sweeps at a fixed 30 days, and `clear-stale` sweeps at Claude Code's `cleanupPeriodDays` setting, floored at 30. When the setting is above 30, `clear-stale` lists only files older than that window. To list the files `append` is keeping, run `find <config-dir>/review-narrative-ledger -name '*.jsonl' -mtime +30`.
- `--dry-run` copies nothing and prints no stderr line. It previews the archive state and the files due, not whether each copy will succeed.
- A copy holds every field of each ledger row, including the finding text, the rationale and the engineer's verbatim decision quote, for every repo on the account. A copy has no 30-day deletion bound. Once the sweep removes a source, the archive holds the only copy, and only a hand removal clears it.
- To stop ledger copies, set `agent_branch_records` to false. There is no ledger-only switch, and the same key stops worktree snapshots. Copies already made stay until removed by hand. With the key false, the next sweep deletes every due ledger file with no copy, including files kept because the archive was unavailable, so fix the archive instead if those rows matter.
- See "Fail direction" for how the key is read.

## Known limits

- The ledger sweep checks that a copy matches its source and that the source is still stale, then removes it. An `append` that lands between that staleness check and the removal is lost with the file.
- Two sweeps can run on one file at once. If one sweep's `cp` rewrites a copy in place and fails partway after the other has removed the source, the archive keeps a truncated copy.
- A failed or cap-killed `cp`, or a `cmp` mismatch, leaves the incomplete or differing file at the copy's final name, because the sweep's copy step removes nothing under the archive. Once the source is gone, nothing can prove a copy complete, and the sweep prints nothing about a truncated one. A truncated copy can be empty, cut mid-row or cut at a row boundary.
- The archive is not crash-consistent, because nothing flushes the copy to disk before removal. A power loss, a kernel panic or an unflushed volume unplugged without ejecting it, soon after a run, can leave empty files in a snapshot or ledger copy that reads as complete. Eject the volume only while no review or cleanup runs.
- A worktree removed by other means gets no snapshot, such as a `--list-removable` consumer or a manual `git worktree remove`.
- `cleanup-merged-branches.sh` reads the key and account from each repo's own environment, so a repo on a key-off account is removed with no snapshot and no output.
- Nothing prunes the archive. Delete old snapshot directories and ledger copies by hand.
