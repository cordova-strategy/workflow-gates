# Branch-records archive setup script

## Context

Goal: let an agent set up the branch-records archive for one account per run with one script, as the archive step of the planned relocation runbook.

Ask: (carried from a handoff) "Yeah, start PR3 now." (carried from a handoff) "I'm moving all accounts." (carried from a handoff) "I need to take live work trees from both Claude config and workflow gates and merge them." (carried from a handoff) "I need to do it on 3 different machines, just me. So let's plan on doing that." (carried from a handoff) "I think that you should have a runbook for managing this, or if you already have one, you should update it. And like it needs steps basically, because I need to do this on every single machine, and I need to have this runbook for stowed users as well." (carried from a handoff) "Still the goal" (carried from a handoff) "For all machines, I want workflow-gates to ultimately end up at [the peer clone's current path]"

The bracket stands in for the path the engineer typed.

Why now: the relocation runbook ships as three pull requests. This is the first. The runbook's pull request merges last and calls this script by a fixed interface. Today setup is a list of manual steps in `docs/agent-branch-records.md` § "Setup", and that list bars an agent from creating the archive's sentinel file.

Intended outcome: `setup-branch-records-archive.py --check` reports whether one account's archive is ready, and the form without `--check` makes it ready. When no archive folder exists yet, the user chooses the default folder or names their own. The setup doc points at the script. A run that cannot safely finish says why, unless it is force-killed or interrupted again while stopping. If it has already turned the account's key on, it leaves the key on and says so.

## Approach

This PR adds `setup-branch-records-archive.py`, which sets up the branch-records archive for one account per run: the account `CLAUDE_CONFIG_DIR` names, or `~/.claude` when it is unset (row5). With no archive root yet, it takes the engineer's folder choice, smoke-tests that folder's filesystem (row54), and only then makes the archive live. It then turns the account's key on and confirms `Archive: ready`.

A failed run handles three stages:

- Before the archive goes live, it removes what the run created.
- After the archive goes live, it leaves it live, because another account may already have copied into it.
- Once the run has asked `config-set.sh` to turn the key on, it also leaves the key as it is and says on stderr that it may be on (row38).

`docs/agent-branch-records.md` § "Setup" becomes the procedure around the script. It gives the folder choice, a named folder's disk confirmation, every hand fix and every removal to the engineer, and bars an agent from creating anything at the root path except through the script.

The archive goes live when the root path first resolves to a directory holding the readiness file, because from then on every account whose key is on writes there (row33).

Forms:

- `setup-branch-records-archive.py --check [--folder <dir>]` changes nothing.
- `setup-branch-records-archive.py [--default-folder | --folder <dir> --confirm-disk <mount point>]` is the real form. A folder option matters only while nothing exists at the root path.

The folder choice (row6, row8):

- The script never picks a folder itself. A real run that finds no root and has no folder option refuses and changes nothing.
- `--default-folder` creates `~/.local/state/agent-branch-records` at mode 700.
- `--folder <dir>` names a folder the engineer has already created, empty, on the mounted volume, as row8's adopted proposal has it. The script links the root to it, and never creates or removes the folder itself.
- `--check --folder <dir>` prints the mount point of the disk `<dir>` is on. § "Setup" and PR 3's runbook put that line to the engineer, because the script cannot tell whether a person confirmed it. The real form refuses unless `--confirm-disk` equals the mount point it finds before its first write in the folder and again just before the archive goes live (M2).
- A root that exists with its readiness file, linked or not, is used as it is and never altered.
  - A folder option that contradicts it is refused.
  - A folder option that matches it is accepted, so an identical rerun succeeds.
- Anything else at the root path is refused, a dangling link included, and the engineer fixes it by hand (row2, row3).

What a run prints on stdout, in this order. The module docstring owns each reason's wording.

1. `Account: <canonical config directory>`: the account the run acts on, before any write.
2. `Root: none`, `Root: ready (<resolved root>)` or `Root: unusable (<reason>)`: the root as the run found it. Each `unusable` cause has its own reason (M2).
3. With `--folder` while the root is absent, `Folder: <canonical dir> (disk mounted at <mount point>)` or `Folder: refused (<reason>)`. A folder option that contradicts a ready root prints `Folder: refused (<reason>)`.
4. `Root: created (<resolved root>)`, once a real run has made the archive live.
5. The account's `Archive: ready (<account directory>)` or `Archive: unavailable (<reason>)` line, exactly as `review-ledger.sh clear-stale --dry-run` printed it, whatever `config-get.sh` reports (row11, row34). A run prints at most one: from its last `clear-stale` call, or from the key read when the run refuses there (M3).

Which runs print what:

- A usage error exits 2, and an environment refusal exits 1, each before line 1, so neither prints an `Account:` or `Root:` line. Every other run prints lines 1 and 2.
- A refusal ends a real run. `--check` prints every line it reaches.
- A refusal prints one stderr line: `setup-branch-records-archive.py: <reason>; <next step>. See docs/agent-branch-records.md § "Setup" and ask the engineer.` M3 lists each refusal's next step.
- A real run that called `config-set.sh` and does not end at `Archive: ready` also prints M3's key line on stderr.
- Every stderr line the script itself prints starts with `setup-branch-records-archive.py: `.
- No output line names the readiness file (row16).
- The exit is 0 only when the run printed `Archive: ready` and refused nothing, 1 otherwise, and 2 for bad arguments. A `--check --folder` reader takes the `Folder:` line, because that check exits 1 while the root is absent.
- A SIGINT, SIGTERM or SIGHUP ends the run with exit 1, after the key line when it is due, then any undo that is due, and then one stderr line saying the run was interrupted (M3).

Alternatives set aside:

- **Manual steps in the doc, as today.** The engineer asked that the agent do the archive setup (row9) and approved the script (row4).
- **Making the archive live first and undoing it after a later failure.** Once it is live, another account whose key is on may already have moved its only copies into it, so no undo can safely remove it.
- **Renaming a prepared directory onto the root path in one call.** `os.rename` replaces an empty directory that appears there, which breaks row2's create-only-if-absent, and the `os` module offers no rename that refuses an existing destination (row36).
- **A prompt inside the script, or a `--yes` flag, for the disk confirmation.** An agent's Bash call cannot answer a prompt. A `--yes` binds the confirmation to no disk, so it still passes when the volume was unmounted between the preview and the write.
- **Showing the disk or the account only in the real run's output.** The engineer would see them after the write, so `--check` shows the account, and a named folder's disk, first.
- **Binding the account at write time, as `--confirm-disk` binds the disk.** This set-aside is this plan's own judgment, not an engineer answer. A real run that resolves an account other than the approved one can write only that account's key, from off to on, because the root is the same for every account under one `HOME` (row33). Its own `Account:` and `Archive:` lines name that account. The key is not enforcement-critical (row14). Turning it back off restores the setting. The archive keeps any copies made meanwhile, since nothing prunes it. A root on an unconfirmed disk can instead take every key-on account's only copies before anyone reads a line. No one command undoes that. So § "Setup" asks for the same account prefix on both commands and a check of the real run's `Account:` line (M4), and the script takes no account option.
- **Creating the named folder in the script.** The engineer creates it, by their answer in row37, as row8's adopted proposal had it. The disk confirmation would guard a non-recursive create as well, so this choice rests on that answer, not on safety.
- **Leaving a failed run's not-yet-live root in place.** A rerun would refuse it as `unusable`, and choosing another folder would need a hand cleanup.
- **Restoring the key after a failed run.** It needs a second read and a second `config-set.sh` call, either of which can fail, and the restore can leave a `false` row where the file had none (row13). The engineer chose to leave the key on and report it (row38).
- **Covering every account in one run.** The engineer chose an account selector (row4), and one account per run replaces the old design notes' all-account run (row5).

**Interface changes PR 3's plan needs.** `relocation-runbook.md`'s "Interfaces PR 3 relies on" predates rows 6 to 8. Each change below is this plan's, and the session or PR 3's architect applies it there:

- The usage becomes the two forms above. `--check` alone stays the per-account check.
- Every run that passes the argument and environment checks prints `Account:` and then `Root:` first. A non-zero exit with no `Root:` line stops the archive step for every account. The runbook's own rules change with it:
  - It asks each account's consent question after that account's `--check`, unless that check showed the account finished (below), with the content its consent item cites (below).
  - Each account's real run carries the same account prefix as the `--check` whose `Account:` line went with that question. A real run whose `Account:` line differs, whatever its exit status, stops the archive step, because the script does not bind the account. The runbook shows both lines, says that account's setting may now be on, and points at § "Setup" step 4.
  - Its item saying the script prints that account's `Archive:` line becomes:
    - `--check` prints it unless the key reads off or `clear-stale` failed, whatever else the check refused.
    - A real run prints it only at its last step, or when it refuses an `unreadable` key.
    - A failed `clear-stale` prints none and refuses with its own stderr line.
  - When a check prints `Root: none`, it runs § "Setup" step 2's `ls -ld` and then `df -P`, with paths spelled by its own path rule. It then asks "Use the default folder, or one you name?" as step 2 allows.
  - Each chosen account's real run takes the folder options when the `--check` just before it printed `Root: none`, and none when it printed `Root: ready`. After a `Folder: refused`, a disk mismatch or a smoke-test failure, it follows the refusal's next step.
  - Its reason for running `--check` before the real form, that the real form reports only after it writes, becomes: the check's `Root:` line decides the folder options (row51).
- An account whose `--check` ends with `Archive: ready` and exits 0 is finished, as § "Setup" step 1 says. The runbook asks that account no question and runs no real form for it. It shows the engineer that check's `Account:` and `Archive:` lines, as a report rather than a question, and goes on to the next account's `--check`.
  - A finished account therefore reaches neither the exclusion confirmation below nor the hand smoke test, so a run where every account is finished reaches neither. That plan decides whether its relocation step asks the exclusion question before it relies on the archive.
- The named-folder branch, in order:
  1. The engineer creates the empty folder with the volume mounted.
  2. The agent runs `--check --folder '<dir>'` and shows the `Folder:` line. It reads that line, not the exit status, because the check exits 1 while the root is absent.
  3. The engineer's own message confirms that mount point.
  4. Only then does the agent run the real form with `--confirm-disk` set to the `Folder:` line's mount point, unchanged.
     - Its rule against a trailing slash on a path it hands over does not apply to this value, which can be `/` (row51).
     - If its rules refuse a path holding a single quote, that refusal still covers `--folder` and `--confirm-disk`. The engineer then runs that account's commands from their own terminal, quoting both values themselves.
- It keeps its confirmation that the sync and backup exclusion is in place, now for the chosen folder, or for the resolved root that `Root: ready` names, asked after the folder question and before the first real run.
- `Root: unusable` stops the archive step for every account, and so do a real run's refusal to create `~/.local/state` and a failed `clear-stale`. The runbook names § "Setup" for the engineer's hand fix, relays a failed `clear-stale`'s stderr, and reruns `--check` after the engineer acts.
- Its failure item, and any rule of its own that counts on a failed run leaving the key as it found it, become (row38):
  - A real run that exits non-zero after calling `config-set.sh` leaves the key as it is and prints the key line on stderr, saying the key may be on.
  - A killed run, or one a second signal cuts short, can leave the key on with no line.
  - Any other non-zero exit without that line never wrote the key.
  - A failed run may leave a live archive it created and smoke-tested.
  - A failed run may leave what a failed-undo line names, and a killed run may leave the leftovers § "Setup" step 6 names. The runbook shows any failed-undo line and points at step 6.
  - The runbook reruns `--check` after any non-zero or missing exit, and shows the engineer the key line, any failed-undo line and the check's lines before it asks again.
- Its consent item cites § "Setup"'s lead for what each account's consent question names, instead of restating it. That replaces its sentence saying that setting the key back to false stops further copies, which omits that the next ledger sweep then deletes due ledger files with no copy (§ "Ledger copies", row51).
- Its citations of `docs/agent-branch-records.md` by line number move with this PR's rewrite of § "Setup". That plan re-derives them after this PR merges, by heading where one fits, and rechecks its row citing § "Setup" step 5, which becomes the engineer's hand fix for an unusable root (row51).
- Its item saying that an account the run does not name cannot change its output or exit code becomes: another account's config cannot change them, but another account's real run can change the `Root:` line by creating the shared root.
- These change to the folder question:
  - its Approach's PR 1 bullet;
  - its step 3 bullet that shows the root path and § "Setup"'s route to another volume;
  - its Critical files' archive bullet.
- Its Verification step 5's § "Setup" check becomes: § "Setup" lets an agent run the script under the engineer-consent rule, and bars an agent from creating anything at the root path by hand.
- Its Verification step 6 probe runs only `--check`. That plan decides whether the probe also covers `--check --folder`, which names a path outside the session's worktree.
- Its Out of scope note "How the script treats a root linked to another volume is that plan's to decide" is settled by M2.
- The runbook runs the real form only for an account the engineer's own answer in that session chose (row15), because the real form writes the key through `config-set.sh` and `docs/config-file.md` § "Writing a value" governs that.
- That plan rechecks the skill's 125-line budget and its `Projected diff:`, which now absorb the folder question, the preview, the moved exclusion confirmation, the default-folder link and mount-point check and the account comparison.

**Root problem.** No command sets up one account's branch-records archive. PR 3's runbook would hand the engineer manual steps on every machine, and § "Setup" bars an agent session from creating the readiness file, the one step the engineer asked the agent to do (row9). This PR delivers the script and the § "Setup" that runs it.

**Givens:**

- **G1: the repo is public.** The plan, script, tests and docs use placeholder paths and name no private project. The owner sets this for every contribution. [verified: repo-root `CLAUDE.md` § "Redact private-project-identifying content"]
- **G3: an unprivileged script sees mounts, not drives.** The nearest mount point is the closest portable disk identity it can show, so two volumes with one name, mounted in turn at one path, look alike. The operating system imposes it. [unverified: no platform documentation read this session]

**Rows:**

1. Asked whether the seven `Ask:` quotes are their words and still the goal, the engineer chose "All mine, still the goal". [engineer-verified: "All mine, still the goal"] (anchors: root)
2. Asked which rule PR 1's script should follow, given that § "Setup" bars an agent from creating the readiness file and given their earlier sentence in row9, the engineer chose that the script create the root and its readiness file only when they are absent. [engineer-verified: "Create only if absent (Recommended)"] (anchors: root)
3. Row2's option description, which this plan adopts: nothing may exist at the root path, a broken link included, and when something is there without the readiness file the script refuses and the engineer fixes it by hand. [unverified: the session's description, not the engineer's words]
4. Asked whether "Archive setup script", "Add account selector (Recommended)" and "Opt-in, default skip (Recommended)" still stand, the engineer chose "All three stand". [engineer-verified: "All three stand"] (anchors: root)
5. The selector's shape, one account per run named by `CLAUDE_CONFIG_DIR`, is the session's design, as row4's question said. [unverified: the session's design; `relocation-runbook.md` row18 holds its grounds]
6. The engineer asked, unprompted: [engineer-verified: "Shouldn't the script ask what pathname the user wants for the archive folder if the sentinel file doesn't exist or is empty rather than assume?"] The tag covers getting the folder from the user rather than assuming one. That an empty readiness file counts as present is the lib's `test -f` (row10), which the session told the engineer. (anchors: root)
7. Asked whether to restart this plan with the session's chat proposal, the engineer typed [engineer-verified: "restart please"]. It covers the restart, and the proposal's text stays the session's (row8). (anchors: root)
8. The proposal row7 accepted, which this plan adopts, has the parts below. The argument names, the confirmation mechanism and the undo are this plan's (M2, M3). [unverified: the session's proposal, not the engineer's words]
   - The runbook asks "Use the default folder, or one you name?" and the script takes the answer as an argument.
   - With no folder yet and no choice, it refuses and changes nothing.
   - The default folder gets the folder and readiness file, and a named folder gets the link and readiness file.
   - An existing readiness file means no question.
   - Something there without one is refused, a broken link included.
   - A named folder must already exist and be empty.
   - The script shows its disk, and the engineer confirms before anything changes.
9. The earlier-session sentence row2's question quoted: "I'm not creating the archive root and sentinel that needs to be the agent". [unverified: carried from a handoff §6; `relocation-runbook.md` row3]
10. `branch_records_status` reads the key, and with it on runs a capped `test -f <root>/.agent-branch-records-root`. It then runs `test -w` on the account directory when that exists and on the root otherwise. It creates nothing, and builds the root from `${HOME:-}` unchecked. [verified: `_branch-records-lib.sh:120-179`]
11. `review-ledger.sh clear-stale --dry-run` prints `Archive: ready (<account directory>)` or `Archive: unavailable (<reason>)` first unless the key reads off, and copies and removes nothing. It needs no repository and exits 2 on an unresolvable config dir. Its stderr carries a `_ledger_sweep_window_days:` line when `settings.json` lacks a numeric `cleanupPeriodDays`. [verified: `review-ledger.sh:360-373, 386-388, 408-409, 441-446, 965-977`; `_lib.sh:5752-5760`]
12. `config-get.sh` exits 0 for enabled, 1 for disabled, 2 for an unknown key and 3 for an environment failure. [verified: `config-get.sh:7-14`]
13. `config-set.sh` exits 0 only when the key now resolves to the value. Its exits 1 and 3 do not imply an unchanged file, and its stderr names the file it wrote. `_config_set` runs `mkdir -p` on the config dir, so a mistyped `CLAUDE_CONFIG_DIR` would get a new directory. [verified: `config-set.sh:9-28, 127`; `_config.sh:1197, 1218`]
14. `agent_branch_records` is a `bool` with default `false` and `config-dir` resolution. It is not enforcement-critical, so it gets no notice and no ask rule. [verified: `config-keys.psv:106`; `docs/config-file.md:253`]
15. `docs/config-file.md` § "Writing a value": "An agent runs this command only when the engineer's own message in this session asks for the change." [verified: `docs/config-file.md:220`]
16. No lib reason names the root path, the readiness file, `touch`, `mkdir` or `ln`. The cleanup script's refusal test asserts that stderr holds neither the file name nor the root path. [verified: `test_branch_records_lib.py:61, 159-175`; `test_cleanup_merged_branches.py:4760-4776`]
17. § "Setup" is `docs/agent-branch-records.md:5-26`. Its step 3 agent bar is line 15, the smoke test is lines 16-24, and the reason-table cells that cite a step are lines 45, 53, 54 and 57. No file cites `agent-branch-records.md` § "Setup" or its anchor, and the scripts that cite the doc name no step. [verified: read and grep this session; `cleanup-merged-branches.sh:396`, `cleanup-idle-open-pr-worktrees.sh:136`, `review-ledger.sh:416`]
18. `test_branch_records_lib.py` requires each lib reason to appear backticked in that doc. [verified: `test_branch_records_lib.py:166-175`]
19. `test_config_set_doc_call_sites.py` pins every `~/.claude/scripts/config-set.sh <key> <value>` line in `docs/`, and `test_per_account_path_contracts.py` fails a literal `~/.claude/claude-config.toml` there. [verified: `test_config_set_doc_call_sites.py:1-12, 87-117`; `test_per_account_path_contracts.py:55-64`]
20. `_branch_records_helpers.py` provides `build_archive_env` (with its `key_line`, `create_root`, `create_sentinel`, `root_symlink_target` and `create_symlink_target` options), `assert_lib_env_confined`, `run_status`, `write_cp_shim`, `shim_path_env`, `read_only`, `requires_non_root`, `list_tree`, `SENTINEL_NAME`, `ARCHIVE_ROOT_RELATIVE_PATH` and the autouse `process_isolation` fixture. [verified: `_branch_records_helpers.py:34-36, 83, 98-142, 161-163, 210-223, 305-306, 414-439`]
21. `_config_dir.config_dir()` returns an absolute `CLAUDE_CONFIG_DIR`, else `$HOME/.claude`, and raises `ValueError` otherwise, as `_lib_config_dir` does. [verified: `_config_dir.py:22-41`]
22. `_config.py` duplicates `_config.sh`'s config reader under a test, `test_config_parser_parity.py`, and finds the hooks directory through `Path(__file__).resolve().parent`. [verified: `_config.py:1-5, 30`] `_config_dir.config_dir()` mirrors `_lib_config_dir` by its docstring, but neither `test__config_dir.py` nor `test_config_parser_parity.py` compares the directories the two return. The parity test reaches `config_dir()` only through `_config.py`'s key values, for an unset, relative or absolute `CLAUDE_CONFIG_DIR` and an empty `HOME`. The two differ at `CLAUDE_CONFIG_DIR=/`: `config_dir()` returns `/`, and `_lib_config_dir` strips it to an empty string. For `agent_branch_records`, whose resolution is `config-dir`, that empty directory makes `config-get.sh` exit 3. [verified: `_config_dir.py:22-38`; `_config.py:23, 402`; `test_config_parser_parity.py:389-414`; `_config.sh:155-168, 896, 969-991`; `config-keys.psv:106`; `config-get.sh:71-74`]
23. `~/.claude/scripts` links into the checkout, so a new script there is live on `git pull`. [verified: `README.md:94, 98-100`]
24. The Python floor is 3.14, and pytest's `pythonpath` holds `claude/.claude/scripts`. [verified: `README.md:116`; `pyproject.toml:18`]
25. All 4 Python-script entries checked in `docs/scripts.md` hand the output, the reasons and the exit status to the module docstring: `marker-clear-stale.py`, `plan-push-preflight.py`, `plan-shape.py` and `pr-create-preflight.py`. [verified: `docs/scripts.md:163, 370, 372, 374`]
26. `CHANGELOG.md`'s `[Unreleased]` holds, in order, `### Changed`, `### Removed`, `### Added`, `### Changed` and `### Fixed`, and older entries are records. [verified: `CHANGELOG.md:5, 7, 781, 821, 1023, 1033`; `.claude/rules/changelog-entries.md`]
27. The diff-size gate denies a commit that brings the branch to 400 or more changed lines until the engineer answers `Proceed anyway`. [verified: `require-diff-size-prompt.sh:4-11`]
28. `select-tests.py` maps `docs/agent-branch-records.md` to the scripts tests, any `docs/` file to the hooks and skills tests, and Python source to a hooks test. A Python file under the scripts tests also selects `claude/.claude/tests`, and a `test_*.py` file there selects `test_select_tests.py`. Every `.py` change adds `test_code_file_size.py`, which counts only staged files. [verified: `select-tests.py:200, 476, 707-713, 722-728, 1073-1084, 1098-1100, 1113-1116`] It hangs on the engineer's machine. [unverified: the dispatching session's report]
29. Walking up from a folder to the nearest path `os.path.ismount` accepts gives a different answer for a folder left on the parent filesystem while a volume is unmounted than for the same path with the volume mounted. On the macOS development host, a folder under the home directory reports `/`. [unverified: the platform reviewer's read-only probe on that host found `/Users`, `/Volumes`, `/private` and `/System/Volumes/Data` on `/`'s device and not reported as mounts; Verification step 5 tests both states]
30. The ledger sweep writes the archive from whichever process runs `review-ledger.sh`, and every account runs as the same OS user. A smoke test from an agent session therefore shows the access of that session's processes, which run the sweep and any cleanup script the agent starts. It does not show the access of the engineer's terminal, which runs any cleanup script the engineer starts there. [verified: `docs/agent-branch-records.md:3, 11, 84`] Whether the two can differ on an external volume, as under macOS per-app privacy permissions, was not checked. [unverified]
31. This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] (anchors: root)
32. Asked what the plan should do about row6's "or is empty", given that the plan treats an empty readiness file as ready and asks nothing, the engineer chose that an empty readiness file counts. [engineer-verified: "Empty counts (Recommended)"] (anchors: root)
33. The archive's readiness contract is `_branch-records-lib.sh`'s. The root is `${HOME:-}/.local/state/agent-branch-records`, readiness is a regular file `.agent-branch-records-root` in it, found by a `test -f` that follows links, and the key is `agent_branch_records`. Three shipped writers and their doc rest on it. [verified: `_branch-records-lib.sh:16, 144, 149`; `docs/agent-branch-records.md:3`]
34. `branch_records_status` reports `disabled` only when `_config_enabled` reads the key off and `_branch_records_toml_confirms_off` confirms it. A line that mentions the key but does not parse, a non-boolean value or an unreadable `claude-config.toml` gives `unavailable` with the key-unreadable reason instead. `clear-stale --dry-run` prints an `Archive:` line for every state but `disabled`. [verified: `_branch-records-lib.sh:69-137`; `review-ledger.sh:366-373`]
35. `config-get.sh` exits 1 for an unreadable `claude-config.toml` and for a key row whose value has the wrong type, as it does for a key that is off, because the reader then yields no row and the schema default `false` applies. [verified: `_config.sh:297-308, 382-390`; `config-get.sh:7-15, 93-94`]
36. Python's `os.rename` replaces an empty directory at its destination, and the `os` module offers no rename that refuses an existing destination. [unverified: recalled from the `os` module documentation, not read this session]
37. Asked whether the script should create a named folder that does not exist, where the plan has the engineer create it, the engineer chose to create it. [engineer-verified: "I create it (Recommended)"] (anchors: root)
38. Asked whether, after a failed run, a key the script turned on stays on, with the session recommending that it stay on and be reported, the engineer chose that. [engineer-verified: "Trim as recommended proceed"] (anchors: root)
39. Asked whether they accept dropping the extra same-folder proof, which the session said the security review tied to a safety rule, keeping one disk recheck before the archive goes live, the engineer accepted. [engineer-verified: "Trim as recommended proceed"] (anchors: root)
40. Asked whether this plan stays one PR at an estimated 1,075 to 1,340 changed lines, given that row31's answer was for 800 to 950, the engineer chose to proceed. [engineer-verified: "Trim as recommended proceed"] (anchors: root)
41. Asked whether to take the architect's other cuts, the folder owner and permission check among them and the test-file merge left out, the engineer chose to take them. [engineer-verified: "Trim as recommended proceed"] (anchors: root)
42. `os.makedirs(<path>, exist_ok=True)` raises unless `<path>` ends as a directory, links followed, and creates no dangling link's target, so a dangling link or a regular file at `~/.local` or `~/.local/state` makes it raise. [verified: `os.py:211-241` in CPython 3.14.7's standard library, read this session] The root's `lstat` fails with ENOENT when a dangling link sits above it and with ENOTDIR when a regular file does. [unverified: recalled POSIX path resolution; M5's dangling-link and regular-file `~/.local/state` cases test both]
43. Asked, in the session's words, "should I apply the architect's version as one PR at about 1,175–1,530 lines?", with the session's statement that this compares with the 1,075–1,340 row40 answered and its recommendation of yes, the engineer gave the reply the session had offered for taking that version. [engineer-verified: "Apply the architect's version"] (anchors: root)
44. Asked, in the session's words, "should the plan just describe this risk accurately, or also guard against it?", about the case M2 states where the drive drops and returns before the recheck, the engineer gave the reply below. The session had said, in its own words, that this reply takes both recommendations, "including that risk and the new size", and that adding "with the guard" would take the guard. The reply did not add it. So the plan describes the risk and adds no guard, and the engineer accepts what the session's describe-only option said: in this very unlikely case, archive copies could later go to the main disk. [engineer-verified: "Apply the architect's version"] (anchors: root)
45. pytest-xdist starts its workers under execnet's `main_thread_only` model, and an existing in-process test installs a signal handler and restores it. [verified: `xdist/workermanage.py:59, 75-76` in the repo's `.venv`; `test_transcript_reviewer_yield.py:1676-1682`] That the model runs each test on the main thread, where `signal.signal` works, is read from its name and that test, not from execnet's source. [unverified]
46. `subprocess.run` kills its child on any exception. `Popen.__exit__` then waits at most 0.25 s when the exception's type is exactly `KeyboardInterrupt`, and otherwise waits for the child with no timeout. [verified: `subprocess.py:555-575, 895, 1105-1130` in CPython 3.14.7's standard library, read this session]
47. `review-ledger.sh` exits 2 with no stdout when either sibling lib fails to load, and `clear-stale` otherwise ends on the sweep's unconditional `return 0`. So only its exit 0 shows the lib ran. [verified: `review-ledger.sh:14-23, 425, 965-977`]
48. `os.path.isfile` returns `False` on every `OSError`, so it cannot tell a missing readiness file from one the check cannot reach. [verified: `genericpath.py:36-42` in CPython 3.14.7's standard library, read this session]
49. `shutil.rmtree` with no error handler re-raises when its top path is missing. [verified: `shutil.py:796-799, 835-837` in CPython 3.14.7's standard library, read this session]
50. `build_archive_env(create_root=False)` creates only `HOME`, the config dir and its `claude-config.toml`, which holds the enabling key line unless `key_line=` says otherwise. `assert_lib_env_confined` fails on an empty or unset `HOME`. [verified: `_branch_records_helpers.py:103, 116-134, 204-216`]
51. PR 3's plan, as read this session, bars a trailing slash on every path it hands over, cites `docs/agent-branch-records.md` by line number, cites § "Setup" step 5 in a ledger row, keeps `--check` partly because "the real form reports only after it writes", and says setting the key back to false stops further copies. [verified: `relocation-runbook.md:38, 54, 147, 234, 250` in the `relocation-runbook` worktree; the file is uncommitted, so its lines can move]
52. Asked, in the session's words, "Proceed at the new size, or hold 1,530?", given that review round 3's accepted fixes raise the top estimate to about 1,575 changed lines against the 1,530 row43 answered, the engineer chose to proceed at the new size. [engineer-verified: "Proceed at 1,575 (Recommended)"] (anchors: root)
53. Asked, in the session's words, "Proceed at the new size?", given that the fixes from the code review of this plan raise the top estimate to about 1,585 changed lines against the 1,575 row52 answered, the engineer chose to proceed at the new size. [engineer-verified: "Proceed at 1,585 (Recommended)"] (anchors: root)
54. Asked, in the session's words, whether the script should keep its own smoke test, given that the code review said it forces the scratch folder, the cleanup logic, the second disk check and the risk row44 records, the engineer chose to keep it. [engineer-verified: "Keep it (Recommended)"] (anchors: root)
55. Asked, in the session's words, "Proceed at 1,589?", given that the fixes from the third code-review round of this plan put the top estimate at about 1,589 changed lines against the 1,585 row53 answered, the engineer chose to proceed at the new size. [engineer-verified: "Proceed at 1,589 (Recommended)"] (anchors: root)
56. Asked, in the session's words, "Split into smaller PRs now, or proceed?", given that the staged implementation measured 2,585 changed lines against the 1,589 row55 answered, the engineer chose to proceed at that count. [engineer-verified: "Proceed anyway"] (anchors: root)

**Mechanism justifications:**

- **M1: one Python script per account, which hands the key and the readiness verdict to the existing commands** (anchors: root, row4, row5, row10, row11, row12, row13, row21, row22, row23, row24, row33, row34, row35, row47).
  - It resolves the account with `_config_dir.config_dir()`. It reads the key state with `config-get.sh` and `review-ledger.sh clear-stale --dry-run` together (M3), writes the key with `config-set.sh` and takes the verdict from `clear-stale --dry-run`. So it parses no config line and restates no readiness check.
  - Every child command runs through one function, the seam the in-process tests patch. That covers the sibling scripts and the smoke-test tools.
  - The function finds the sibling scripts from `Path(__file__).resolve().parent`, as `_config.py:30` finds its siblings.
  - It passes the run's environment to every child, so each sibling resolves the same account. The one divergence row22 names, a `CLAUDE_CONFIG_DIR` of `/`, makes `config-get.sh` exit 3, so the real form refuses it at the key read, before any write (M3). M5's `config-get.sh` exit 3 case covers that refusal.
  - It duplicates two values from `_branch-records-lib.sh:16, 144` as module constants: the root's path below `HOME` and the readiness file name. That is CLAUDE.md's small-duplicated-value exception, held equal under a test, as row22's `_config.py` is. The script's own last step runs the lib, so a drift in either value ends a happy-path test's run at `Archive: unavailable` and fails it.
  - Set aside:
    - A bash script sourcing the lib. Its atomic creates and its mount walk need BSD-versus-GNU `stat` forms, or `df -P` parsing that breaks on a mount point holding a space. The Context and PR 3's interface also fix the `.py` name.
    - Reading both values from the lib at run time. That needs a production subprocess into a shell library plus a lib edit, where the repo's precedent is duplication under a test (row22's `_config.py`).
    - The parity-pinned `_config.config_enabled` for the read. `config-get.sh` keeps the read on the bash definition the writer and the lib share. Its exit 1 does not separate an off key from an unreadable one (row35), so the lib's verdict confirms off whichever reader runs (M3).
    - A `review-ledger.sh setup` subcommand, which puts root creation inside the ledger command.
    - An `install.sh` prompt, which the engineer answers once per install for one account and an agent cannot.
- **M2: the root states and the folder choice** (anchors: G3, row2, row3, row6, row8, row9, row10, row16, row29, row32, row33, row37, row39, row41, row42, row44, row48, row54).
  - Classification reads one `lstat` of the root path:
    - `none`: the `lstat` fails with "no such file".
    - `ready`: the readiness path is a regular file, links followed, as the lib's `test -f` reads it (row33). An empty file counts (row32). The check is an `os.stat` that tells "no such file" apart from other errors, not `os.path.isfile` (row48).
    - `unusable`: anything else, each cause with its own reason:
      - a dangling link;
      - a directory, or a link to one, without the readiness file;
      - a readiness path that is not a regular file;
      - a readiness check that fails with any error other than "no such file", with a reason that does not say the file is missing;
      - an entry that is neither a directory nor a link to one, a link to a regular file included;
      - any other `lstat` error, which covers a regular file at `~/.local` or `~/.local/state` (row42).
  - Given up (row41): a dangling link at `~/.local` or `~/.local/state` reads `none`, so `--check` does not flag it and the engineer may choose a folder first. The real run then refuses at its create of `~/.local/state`, before any other write (M3, row42).
  - The folder checks run only against a `none` root. Against a `ready` root the run writes nothing in the folder, so it only matches the option and does not compare `--confirm-disk`:
    - `--default-folder` matches an unlinked root.
    - `--folder <dir>` matches a link whose realpath is `<dir>`'s.
  - The named-folder checks run on `<dir>`'s realpath, in this order. The folder must be:
    - an existing directory the running user can list;
    - readable, writable and searchable by the running user, as `os.access` reports it;
    - without entries, dotfiles included. A leftover scratch directory (M3) is an entry like any other.
  - Each of those rules has one `Folder: refused` reason, with the `strerror` text of the `OSError` that failed it appended when one did. All three share one next step (M3).
  - Given up with those checks (row41):
    - No owner or mode check. A named folder other local users can list shows them the encoded account directory names, and § "Setup"'s `mkdir -m 700` is the remaining guard (M4).
    - No check that the folder is not the root path's parent or an ancestor of it. An empty `~/.local/state`, or an empty `~/.local`, passes, and the root then links to a folder that holds the root.
  - The folder's mount point is the nearest ancestor-or-self of its realpath that `os.path.ismount` accepts.
  - The real form compares that mount point with `--confirm-disk`, byte for byte and by path, twice: before its first write in the folder, and again after the readiness file exists there and before `os.symlink`. A mismatch refuses, and the second one takes the pre-live undo (M3).
  - Lighter primitives for the confirmation all fail: a `--yes` flag binds to no disk, a prompt cannot be answered from an agent's Bash call, and output after the write shows the disk too late. A value re-derived at write time is the lightest that binds the engineer's answer to the disk at that moment.
  - The default folder gets no disk preview and no check of what `~/.local` or `~/.local/state` is. That departs from row8's last bullet, as this plan's own judgment, not an engineer answer:
    - `--check` takes no `--default-folder` (M3), and the real form creates the root wherever `~/.local/state` resolves, links followed (row42).
    - § "Setup" step 2 instead checks `~/.local` and `~/.local/state` for a link with `ls -ld` and for a mount point with `df -P`, and sends an engineer whose `~/.local` or `~/.local/state` is either to a named folder, whose disk the script shows (M4).
    - A script refusal of either was set aside. This repo's `install.sh` never makes such a link, since it creates `~/.local/bin` with `mkdir -p` before stow runs (`install.sh:138-143`). The doc check costs no script or test lines, and PR 3's runbook only cites it.
  - Binding the readiness file to the confirmed disk:
    - Comparing mount points only around the link would leave the whole smoke test as a window. The recheck after the readiness file's create catches a volume that drops before the create and is still gone at the recheck. The undo's removal by path then reaches a file that landed on a leftover folder of the parent disk.
    - Given up (row39): binding by a directory descriptor, with a device and inode check and descriptor-relative creates and removals. Without it:
      - A volume that drops just after the create fails the recheck, but the removal by path misses the file. The undo prints the failed-undo line, the file stays in the named folder on the volume, the root stays `none` and the key unchanged, and § "Setup" step 6 removes the file by hand.
      - A volume that drops after the scratch removal and returns between the create and the recheck passes it, when a directory already sits at the folder's path on the parent disk. The file lands in that directory, and the root links to the remounted folder, which lacks it. The run ends at `Archive: unavailable` with the key on. Once the volume later unmounts, the root resolves to the parent-disk folder, reads ready, and every key-on account archives to the parent disk. The engineer accepted this without a guard (row44).
      - A same-disk swap of the folder path during the smoke test fails safe. The next smoke tool's start in the scratch directory, or the scratch removal by path (row49), raises, and the run refuses before the readiness file exists, with the failed-undo line for the scratch.
      - A same-disk swap after the folder checks and before the scratch directory's create, a window that spans the key read's two child runs, goes undetected. So does one between the scratch removal and the readiness file's create. The archive then goes live in a folder the run never checked for emptiness.
      - A same-disk swap after the readiness file's create and before the link leaves the root linked to a folder without the file. The archive never goes live, and the run ends at `Archive: unavailable` with the key on.
  - Lighter primitive for the `Account:` and `Root:` lines: inferring both from the `Archive:` line. That fails for a key-off account, which prints none (row11), and every account is key-off before its own setup.
- **M3: write order, going live and undo** (anchors: row2, row7, row8, row11, row12, row13, row30, row34, row35, row36, row38, row41, row42, row46, row47, row49, row54).
  - Arguments come first. Each of these combinations exits 2:
    - both folder options;
    - `--confirm-disk` without `--folder`;
    - `--folder` without `--confirm-disk` outside `--check`;
    - `--check` with `--default-folder` or `--confirm-disk`;
    - a relative `--folder`;
    - any positional argument;
    - `-h`, `--help` or an abbreviated option name.
  - A usage error prints one stderr line with the script's prefix and no usage block.
  - The environment comes next, in every mode. `HOME` must be set, absolute and a directory the running user can reach, and the script reads it from its environment only. `config_dir()` must resolve to a directory the running user can reach, so `config-set.sh` never creates a mistyped account (row13). Each of the two checks has one reason, whatever made it fail.
  - Every `clear-stale --dry-run` call must exit 0, because only exit 0 shows the lib ran (row47). A non-zero exit or a signal death is a refusal that names the command and its status, and its next step is the command's relayed stderr. That holds at the key read, under `--check` and in phase 3, and such a call yields no `Archive:` line.
  - The key state is one of three, read with both commands once `clear-stale` has exited 0 (row34, row35):
    - `on`: `config-get.sh` exits 0.
    - `off`: `config-get.sh` exits 1 and `clear-stale --dry-run` prints no `Archive:` line, so the lib has confirmed it.
    - `unreadable`: any other `config-get.sh` outcome, a signal death included, or its exit 1 beside an `Archive:` line.
  - `--check` prints `Account:`, classifies the root and runs the folder checks without `--confirm-disk`. It then runs `clear-stale --dry-run` and prints its `Archive:` line. It writes nothing.
  - The real form prints `Account:`, classifies the root, checks the folder option, compares the disk for `--folder` and reads the key state. Then:
    - It refuses, before any write, on an `unusable` root, a refused folder, a disk mismatch, a failed `clear-stale` at the key read or an `unreadable` key.
      - An `unreadable` key also prints the key read's `Archive:` line, which names its cause. No other run prints that line.
    - A `ready` root goes straight to phase 3.
    - A `none` root runs all three phases, with every create and removal by path:
      1. Prepare. Nothing this phase writes is live.
         1. Create `~/.local/state` with `os.makedirs(..., exist_ok=True)`, which raises without creating anything when it or `~/.local` is a dangling link or not a directory (row42). The undo leaves what it created.
         2. Take the staging folder: `~/.local/state` for `--default-folder`, or the named folder for `--folder`.
         3. Smoke-test the staging folder:
            - Create a scratch directory named `.agent-branch-records-setup.<random>`, mode 700, in the staging folder, as `tempfile.mkdtemp` does.
            - Run the smoke test there on the sample § "Setup" describes: `cp -RPp`, `diff -r` and `mv` from `PATH`, with the scratch directory as the working directory and relative operands.
            - Remove the scratch directory with `shutil.rmtree` in a `finally`. A failed removal prints the failed-undo line, and the run refuses if it had not already.
         4. For `--folder`, create the readiness file in the folder with `O_CREAT | O_EXCL | O_NOFOLLOW`, then recheck the folder's mount point (M2).
      2. Go live. Each create fails if anything appeared at its path.
         - For `--default-folder`, run `os.mkdir` for the root at mode 700, then create the readiness file in it as step 1.4 does. The second call makes the archive live. Until then the root is an empty directory that no writer uses.
         - For `--folder`, `os.symlink(<folder realpath>, root)` makes the archive live.
         - Then print `Root: created (<resolved root>)`.
      3. Turn the key on.
         1. Run `config-set.sh agent_branch_records true`, only when the key state was `off`.
         2. Run `clear-stale --dry-run` and print its `Archive:` line. Exit 0 needs `Archive: ready`.
  - The undo runs on a refusal, an exception or an interrupt after the first write, and the run then exits 1:
    - It reads from disk whether the archive went live, never from a flag set after the go-live call, which a signal or a failed `Root: created` print could skip:
      - Under `--folder` the archive is live when `os.readlink` of the root returns the exact string this run passed to `os.symlink`.
      - Under `--default-folder` it is live when `os.lstat` finds the readiness file in the root directory this run created.
      - Neither check follows the root link into the named folder. Both resolve `~/.local/state`, so they reach another volume only through a link or a mount at `~/.local` or `~/.local/state`.
      - Only "no such file", and "not a link" from `os.readlink`, mean not live. Any other error from a check leaves everything in place and prints the failed-undo line.
    - Before the archive goes live, it removes what this run created, in reverse and by path: the readiness file in the named folder, then the default folder's empty root with `os.rmdir`. The scratch directory is already gone.
      - An entry counts as this run's only once the call that created it has returned, so an entry that collided with a create is never removed.
      - It never removes the named folder or `~/.local/state`.
      - It removes nothing recursively except its own scratch directory.
    - After the archive goes live, it removes and alters nothing at the root path or in the archive, because a writer may already have copied into it. A later run reads `Root: ready` and needs no folder option.
    - An undo removal that raises, "no such file" included, prints the failed-undo line, which names what stayed by its role rather than its path. The later steps still run.
  - The key line (row38). The run records that it called `config-set.sh agent_branch_records true` just before it starts that child, so an interrupt during the call still counts. When it called it and does not end at `Archive: ready`, whether by a refusal, an exception or an interrupt, it prints one stderr line. It prints that line first in its `finally`, before any undo step. It never writes the key again. The docstring owns the line's wording, which says:
    - This run asked `config-set.sh` to turn the account's archive setting on, so it may now be on. That holds whatever `config-set.sh` returned (row13).
    - While the setting is on and the archive is unavailable, the cleanup scripts refuse and the ledger sweep keeps due files, except where `docs/agent-branch-records.md` § "Fail direction" says a failure reads the setting as off.
    - Turning it off goes through `docs/config-file.md` § "Writing a value", and the next ledger sweep then deletes due ledger files with no copy (`docs/agent-branch-records.md` § "Ledger copies").
  - Interrupts:
    - The key line and then the undo run from a `finally`. The SIGTERM and SIGHUP handlers raise `KeyboardInterrupt` itself, as Python's default SIGINT handler does, so all three reach it.
    - The exact class matters. `subprocess.run` kills its child on the exception, and only for `KeyboardInterrupt` does it then wait at most 0.25 s rather than until the child exits (row46). So a child stuck on a stalled volume does not hold the undo back.
    - `KeyboardInterrupt` is not an `Exception`, so no step-level handler catches it. `main` catches it once, outside the `finally`, prints one stderr line saying the run was interrupted, and returns 1 with no traceback.
    - The handlers are Python functions, so every child process starts with the default dispositions.
    - Given up (row41): a second signal during the key line or the undo raises again and cuts them short, leaving what a SIGKILL would leave at that point, an unreported key included.
    - A filesystem call of the script's own that is stuck in uninterruptible I/O runs no handler, and the undo's calls on that volume can stall too. A SIGKILL is then the way out. A due key line implies a live archive, because `config-set.sh` runs only in phase 3, so the undo after a key line makes only its live check.
    - Accepted as this plan's own judgment, not an engineer answer, and named neither in the key line nor in step 6: an interrupt that kills `config-set.sh` between its `mktemp` and its `mv` leaves a `.claude-config.*` temp file in the config dir (`_config.sh:1255-1269`). The window is one small file write, the file holds only config content, and `config-set.sh` leaves it for any caller killed there, so documenting it belongs to `docs/config-file.md`, which this PR does not edit.
    - A SIGKILL skips the undo and the key line. It can leave:
      - in phase 1, the scratch directory, and for `--folder` the readiness file in the folder, with the root still `none`;
      - between phase 2's two default-folder calls, an empty root that reads `unusable`;
      - in phase 3, the archive live with the key on.
    - § "Setup" step 6 gives the recovery for each SIGKILL leftover, and none skips the smoke test.
  - Output containment:
    - The one function that writes stdout passes `flush=True`, so a later SIGKILL loses no printed line.
    - The script captures all child stdout, and prints only the `Archive:` line it extracts.
    - `config-get.sh`'s and `config-set.sh`'s stderr passes through.
    - `clear-stale`'s stderr is relayed only when the run does not end at `Archive: ready`, so a missing `cleanupPeriodDays` does not mark a good run (row11).
    - Smoke-tool output, on both streams, is captured and replaced by a reason naming the tool and its exit status.
    - No reason the script derives from an exception carries a file name, and none prints a traceback:
      - An `OSError` in one of the script's own filesystem steps or in the smoke test, a missing smoke tool or working directory included, gives a reason naming the step's role, with the error's `strerror` text.
      - An `OSError` that fails a named-folder rule gives that rule's reason, which M2 says carries the `strerror` text.
      - An `OSError` while checking `HOME` or the config directory gives that check's one reason.
      - Any other exception, an `OSError` starting a sibling script included, prints only its type name.
    - Paths print as they are.
      - A folder or link target whose name holds a newline can split a `Folder:` or `Root:` line.
      - A misread line fails closed, through two guards:
        - the real form compares `--confirm-disk` with the mount point it derives itself (M2);
        - a real run with no folder option refuses a `none` root.
      - A refusal of control characters is set aside as this plan's own judgment, because it would cost a check and a case for that risk.
      - § "Setup"'s quoting rule keeps a shown path from running as shell syntax (M4).
  - Each refusal's next step, whose wording the docstring owns:
    - no root and no folder option, and a named folder that breaks any of M2's three rules: the engineer chooses the default folder or names one (§ "Setup" step 2);
    - `Root: unusable`: an agent stops, and the engineer's hand fix is § "Setup" step 5;
    - a disk mismatch at either comparison: preview again with `--check --folder` and ask the engineer;
    - a folder option that contradicts a ready root: rerun `--check`;
      - that check prints `Root: ready`, so the consent question names its resolved root (M4);
      - moving the archive stays manual;
    - a smoke-test failure: the smoke test failed in the staging folder, so run § "Setup"'s smoke-test block on it to see the tool's own message, or choose another folder;
    - an entry appearing at the root path or a readiness path: rerun `--check`;
    - an `unreadable` key, and a phase-3 `clear-stale` that exits 0 without printing `Archive: ready`, share one next step: that `Archive:` line's row in § "When a script refuses", or, when no `Archive:` line printed, the stderr the run printed, then rerun `--check`;
    - a failed `clear-stale`: the `review-ledger.sh` stderr relayed above it, then rerun `--check`;
    - a failed key write: `config-set.sh`'s own stderr and `docs/config-file.md` § "Writing a value";
    - an environment refusal: set `HOME`, use an absolute `CLAUDE_CONFIG_DIR`, name an existing config directory, or restore the running user's search access to that directory and its parents;
    - a failed create of `~/.local/state`: an agent stops, and the engineer's hand fix is § "Setup" step 5;
    - a sibling script that cannot start: repair the claude-config install or the `PATH` so it can run, then rerun `--check`;
    - a failed undo step, an interrupt, or any other unexpected exception: rerun `--check` and follow § "Setup" step 6. The key line carries its own next step.
  - The smoke test runs only when this run creates the archive, and every write is conditional, so a rerun after exit 0 writes nothing.
  - Set aside:
    - Smoke-testing on every run, which writes on a rerun.
    - Smoke-testing inside the new root, where a kill leaves a non-empty `unusable` root that stops every account.
    - Keeping a failed run's not-yet-live root, which the Alternatives list rejects.
    - Blocking the three signals during the undo, because a blocked mask leaves a hung undo stoppable only by SIGKILL.
- **M4: docs** (anchors: row14, row15, row17, row18, row19, row23, row25, row26, row30, row33, row38, row41).
  - `docs/agent-branch-records.md` § "Setup" is rewritten around the script. Its lead states:
    - The script runs once per account:
      - Every command spells its installed path, `~/.claude/scripts/setup-branch-records-archive.py`.
      - With `CLAUDE_CONFIG_DIR` unset it acts on `~/.claude`.
      - From a shell that sets the variable, the prefix `env -u CLAUDE_CONFIG_DIR` reaches `~/.claude`, and `CLAUDE_CONFIG_DIR='<absolute config dir>'` names another account.
    - An agent session runs the real form only when the engineer's own message in this session answers the agent's question for that account, because the real form writes the key through `config-set.sh` (row15).
      - Approval for one account covers that account only.
      - The question names all three of these, and an answer to a question missing any of them approves nothing:
        - that account's `Account:` line from its `--check`;
        - that the real form turns that account's archive setting on, and that turning it off later lets the next ledger sweep delete due ledger files with no copy (§ "Ledger copies");
        - on `Root: ready`, the resolved root that `--check`'s `Root:` line names, which the real form uses as the archive.
      - It runs the real form with the same account prefix as the `--check` whose `Account:` line it showed, because the script does not compare the account with that approval.
    - An agent passes a folder option or `--confirm-disk` only on the engineer's own message:
      - a folder option, only when the engineer's own message names that choice;
      - `--confirm-disk`, only after the engineer's own message confirms the mount point on a `Folder:` line the agent showed;
      - relayed or quoted text counts as neither.
    - After a disk mismatch or a `Folder: refused`, an agent follows the refusal's next step and never takes a mount point from a refusal.
    - An agent never creates, removes or renames anything at the root path, and never creates the readiness file, except through the script's real form.
    - The module docstring owns the output lines, the reasons and the exit status.
    - An agent single-quotes every path it spells in a command, the account prefix, `--folder` and `--confirm-disk` included, because a volume's name, and so its mount point, can hold shell syntax. When a value holds a single quote, the agent stops and gives the engineer that account's commands to run from their own terminal, quoting the values themselves.
    - The lead keeps line 11's write-access paragraph and the sentence saying that moving an existing root is manual. The quoting rule above takes the place of line 7's quoting note.
  - Its steps:
    1. Run `--check`, and check that the `Account:` line names the account you meant. Its exit 1 is normal before setup, so read its lines. When it ends with `Archive: ready` and exits 0, the account is already set up, so its flow ends there and the next account starts from step 1. An agent still shows the engineer that check's `Account:` and `Archive:` lines.
    2. On `Root: none`, before offering the default folder, run both checks:
       - `ls -ld ~/.local ~/.local/state` shows that neither is a link.
       - `df -P ~ ~/.local ~/.local/state` shows the same `Mounted on` value on all three lines, so neither `~/.local` nor `~/.local/state` is a mount point.
       - An `ls` or `df` error saying a path does not exist passes for that path, because the real form creates it. `df` still prints a line for each path that exists, so a mount at `~/.local` shows whether or not `state` exists.

       The script shows no disk for the default folder, which lands wherever those paths resolve. The archive is pruned by hand and grows with every removed worktree and swept ledger file (§ "Known limits"), so the choice is also one of capacity. Then the engineer chooses:
       - The default folder, only when neither is a link or a mount point. Go to step 3.
       - Their own folder, the only choice when either is a link or a mount point:
         1. The engineer creates it empty with `mkdir -m 700` while the volume is mounted. The script does not check its owner or mode. An entry Finder adds, such as `.DS_Store`, counts as an entry.
         2. Run `--check --folder '<dir>'` and show the `Folder:` line.
         3. The engineer confirms that the line names the mount point they expect. For a folder meant to be on another volume, that is the volume's own mount point, and a parent folder or `/` means the folder is not on it, usually because the volume is unmounted. For a folder on the main disk, that disk's mount point, `/` or a separate home partition, is the expected answer.
    3. Before any real run, the engineer excludes the chosen folder from every sync or backup client that copies off the machine, or says none does.
       - The folder to exclude:
         - the named folder;
         - on `Root: ready`, the resolved root the line names;
         - for the default folder, `~/.local/state/agent-branch-records`.
       - A client that can exclude only an existing folder needs a named folder, so the engineer goes back to step 2 and chooses their own. Excluding `~/.local/state` instead would also exclude every other tool's state there.
       - An agent goes on only after the engineer's own message says so.
    4. Run the real form:
       - A root built by hand that already has its readiness file but was never smoke-tested first gets the smoke-test block.
       - On `Root: none`: `--default-folder`, or `--folder '<dir>' --confirm-disk '<mount point>'`, with the mount point the engineer confirmed, copied unchanged from the `Folder:` line.
       - On `Root: ready`: no folder option.
       - Whatever the exit status, check that any `Account:` or `Archive: ready` line names the account the engineer approved. If either names another, an agent reports the lines and stops. That account's setting may now be on, and turning it off goes through `docs/config-file.md` § "Writing a value". The approved account still needs its own run from step 1.
       - An `Archive: unavailable` line's reason is in § "When a script refuses".
       - After `Archive: ready`, the engineer runs the smoke-test block on the resolved root from their own terminal, to check that terminal's own access (row30). Then repeat from step 1 for the next account.
    5. On `Root: unusable`, or a real run's refusal to create `~/.local/state`, an agent reports the line and stops. The rest of this step is the engineer's, from their own terminal:
       - Inspect first, with `ls -ld` on the root path and `ls -lA` on what it holds or links to.
       - A link to an unmounted volume: mount it and rerun step 1.
       - A folder above the root that is not a directory, a dangling link included: fix that entry, which other tools may use, then rerun step 1.
       - A link or an empty directory no longer needed: remove a link with plain `rm` on the root path, with no `-r` and no trailing slash, and an empty directory with `rmdir`. Then rerun from step 1, so the script smoke-tests the new root.
       - A directory that holds anything: never delete it while it holds account directories, because it may hold the only copies of archived records (§ "Ledger copies").
       - A root built by hand on the intended, mounted volume: run the smoke-test block on it from your own terminal, then create the readiness file with line 15's `touch` command, never from an agent session.
       - Any other reason: fix the entry the reason names. For a permission or I/O error, check that the volume grants access to the process that ran the script. Then rerun step 1.
    6. After an interrupted run of the script or of the smoke-test block, a stderr line about a failed undo step, or a refusal that says to follow step 6, an agent reruns `--check` and reports its lines. It removes nothing. Every removal below is the engineer's, from their own terminal:
       - Every removal below, `rm` and `rmdir` included, follows `ls -lA '<folder>'`, the folder an absolute path in single quotes as in the smoke-test block. Each `rm -r` names only the entries that listing showed, each spelled in full, so no glob reaches `rm -r`.
       - `Root: none`: with the volume mounted, remove each listed `.agent-branch-records-setup.*` scratch directory from `~/.local/state` or the named folder with `rm -r`, and any readiness file left in the named folder with plain `rm`, then rerun from step 1.
       - `Root: unusable` for an empty root directory, or one holding only `.agent-branch-records-setup.*` entries: remove the listed entries with `rm -r`, then the directory with `rmdir`, and rerun from step 1. Never complete it with `touch`.
       - `Root: ready`: remove any listed `.agent-branch-records-setup.*` scratch directory left in the root with `rm -r`, then rerun from step 1.
       - After a stderr line saying the archive setting may be on, or a killed run, `--check` prints an `Archive:` line unless the setting reads off or `clear-stale` failed. Turning it off goes through `docs/config-file.md` § "Writing a value", after which the next sweep deletes due ledger files with no copy (§ "Ledger copies").
  - Step 5's `touch` bullet keeps line 15's bare-mountpoint reason.
  - It keeps the smoke-test block as the hand form, rewritten to take a target folder:
    - The block sets `folder='<folder to test>'` and `scratch="$folder/.agent-branch-records-setup.hand"`, so step 6's prefix covers its leftovers. The folder is spelled as an absolute path, because `~` does not expand inside the quotes.
    - Its first command is a non-recursive `mkdir -m 700 "$scratch"`. Every later command runs only after that one succeeds, chained with `&&` rather than `set -e`, which would close an interactive shell. The sample directories use plain `mkdir`, with no `-p`, and the closing `rm -r "$scratch"` runs whether or not the test passed. So the block creates nothing when the folder does not exist, and it never creates the root.
    - The engineer runs it from their own terminal:
      - on the resolved root after step 4's `Archive: ready`, to show their terminal's own access (row30);
      - on a root built by hand, before its `touch`, or before step 4 when its readiness file already exists;
      - after a smoke-test refusal, on the folder that failed, `~/.local/state` for the default folder or the named folder, to see the tool's own message.
    - Its lead says a failing command's message names the cause. It does not claim the volume cannot hold the archive.
    - Its lead also says that a pass in the engineer's terminal beside the script's smoke-test failure points at the agent session's own access, which the ledger sweep also runs with (row30). The engineer then chooses another folder or gives the agent session's processes that access.
    - The script's smoke test is authoritative for the roots it creates. Both mirror the writers' `cp -RPp`, `diff -r` and `mv` (`_branch-records-lib.sh:233, 352, 357, 386`), and M5's recording shim pins the script's `cp` flags.
  - It spells no `config-set.sh <key> <value>` line and no literal per-account path (row19), and the table keeps every lib reason (row18).
  - Four table cells change (row17). Line 45's "Create the sentinel (step 3)." becomes "Run § "Setup" from step 1.", and the cell keeps its other two causes. Lines 53, 54 and 57 cite § "Setup"'s smoke test in place of "step 4".
  - `docs/scripts.md` gains one entry after `cleanup-idle-open-pr-worktrees.sh`. It says what the script does and gives both forms. It says that § "Setup" owns the procedure and that the module docstring owns the output, the reasons and the exit status (row25).
  - `CHANGELOG.md` gains one entry, first under `[Unreleased]`'s existing `### Added` heading (row26). It says:
    - what the script does;
    - that § "Setup" now runs it and lets an agent session run it under the engineer-consent rule;
    - that a root set up by hand with its readiness file is used as it is;
    - that the change is live on `git pull` (row23).
- **M5: tests, in two new files split at the subprocess seam, each under the 1,000-line cap of `docs/design-decisions/code-file-line-limit.md`** (anchors: row11, row16, row20, row21, row24, row29, row34, row35, row38, row41, row42, row45, row46, row47, row50). `test_setup_branch_records_archive.py` runs the script as a subprocess. `test_setup_branch_records_archive_faults.py` loads it in process for fault injection.
  - Shared test values go in `_branch_records_helpers.py`, spelled out per `test-conventions/SKILL.md` § "6. Test data":
    - the emitted stdout prefixes `Account: `, `Root: `, `Folder: `, `Archive: ready (` and `Archive: unavailable (`;
    - the stderr prefix `setup-branch-records-archive.py: `, markers taken from the key line's and the interrupt line's wordings, the scratch prefix and the doc's path;
    - a `snapshot_tree` helper recording each entry's relative name, type, mode, link target and bytes, as the no-write oracle.
  - The output contract, asserted by one shared helper on every run in both files, so no case restates it:
    - every stdout line starts with one of the shared stdout prefixes;
    - stdout holds at most one `Archive:` line;
    - no stream holds the readiness file name or `Traceback`;
    - the key-line marker is on stderr exactly when the case passes `key_line_expected=True`.
  - The subprocess helper calls `assert_lib_env_confined` first, runs the script under `umask` `CALLER_UMASK`, and then applies the output contract.
  - In-process loading:
    - One per-test fixture sets `HOME` and `CLAUDE_CONFIG_DIR` under `tmp_path` with `monkeypatch`, and only then loads the module with `importlib.util.spec_from_file_location`, so a path derived at import also lands under `tmp_path`. `test_plan_shape.py:533-539` loads its script in a `scope="module"` fixture, which would run before `monkeypatch`, so this file does not follow it there.
    - The fixture saves the SIGINT, SIGTERM and SIGHUP handlers and restores them after each test, as `test_transcript_reviewer_yield.py:1676-1682` restores its own (row45).
    - The in-process helper runs `assert_lib_env_confined(tmp_path, dict(os.environ), cwd)`, calls the entry point and applies the output contract to the captured streams. A `KeyboardInterrupt` escaping the entry point fails the test instead of stopping the pytest session.
  - A patched filesystem call fails only for its named target path and delegates otherwise, because `shutil.rmtree` in the scratch cleanup also calls it.
  - Fixtures:
    - Each case states its `claude-config.toml` fixture and expected after-bytes. `build_archive_env` writes the key on unless `key_line=` says otherwise (row50), so every key-off case passes it and asserts that its before-bytes leave the key off.
    - Refusal and `--check` cases compare `snapshot_tree` of the fake home, the config dir and any named folder, before and after.
    - Refusals before any write, the disk mismatch and the unmarked mount among them, start with no `~/.local` where the case's own root fixture allows, and assert it stays absent.
    - Refusals after the first write, the smoke-test failures, the interrupts and the changed mark among them, start with `~/.local/state` holding a seeded entry, which survives. `build_archive_env(create_root=False)` creates no `~/.local` (row50), so these cases add it.
  - Subprocess cases:
    - Usage: each bad combination exits 2, prints no `Account:` or `Root:` line, prints exactly one stderr line, which carries the script's prefix, and writes nothing, in a fixture where the valid form would write (root absent, key off).
    - Environment, under both forms: a relative `HOME`, a `HOME` that does not exist, a relative `CLAUDE_CONFIG_DIR` and a missing config dir each exit 1, print no `Root:` line and write nothing, and the missing config dir stays missing. With `CLAUDE_CONFIG_DIR` unset, `Account:` names `$HOME/.claude`.
    - `--check`, each asserting the full ordered stdout and the exit status:
      - root absent, key off: `Account:` and `Root: none`, no `Archive:` line, exit 1;
      - ready root, key on: `Archive: ready` naming this account's directory, exit 0;
      - ready root, key off: no `Archive:` line, exit 1;
      - a quoted non-boolean key row: the lib's key-unreadable `Archive: unavailable` line, although `config-get.sh` exits 1;
      - each `unusable` state with its own reason: a dangling link, a directory without the readiness file, a link to one, a link to a regular file, a regular file, a readiness path that is a directory, a `~/.local/state` that is a regular file, and a root directory this process cannot search (`requires_non_root`, its mode restored afterwards), whose reason does not say the readiness file is missing;
      - `--check --folder` with the root absent: a `Folder:` line, exit 1;
      - `--check --folder` contradicting a ready, key-on root: `Folder: refused`, then `Archive: ready`, exit 1;
      - a stale ledger file in the account's ledger directory: stdout holds only the documented lines;
      - with no `settings.json`, `clear-stale`'s stderr line relayed when the run ends short of `Archive: ready`, and absent when it ends there.
    - The real form against each shape below: its own `Root: unusable` reason, exit 1, the entry unchanged by `snapshot_tree`, no readiness file anywhere and the TOML bytes unchanged. Each starts with the key off, so the unchanged-TOML check fails if the run goes on to turn it on. Each asserts its full stdout: `Account:` and `Root: unusable`, with no `Archive:` line. The shapes:
      - each `unusable` state with no folder option;
      - the directory without the readiness file under `--default-folder`;
      - the dangling link under `--folder` with the correct `--confirm-disk`.
    - A `~/.local/state` that is a dangling link: `--check` prints `Root: none`, and the real form under `--default-folder` exits 1 with the link unchanged, its target still absent and the TOML bytes unchanged (row42). Its one refusal line names § "Setup" step 5 as its next step.
    - The real form with no root and no option refuses, its stderr names § "Setup" and "ask the engineer", and it writes nothing.
    - A quoted non-boolean key row, and a line that mentions the key but does not parse, each refuse under `--default-folder` before any write and print the key-unreadable `Archive:` line.
    - `--default-folder`, once with no `~/.local` and once with `~/.local/state` holding other content, each starting with the key off:
      - The first run leaves:
        - a mode-700 root holding only the readiness file;
        - the other content untouched;
        - no scratch directory;
        - `config-get.sh` exiting 0 and `run_status` reporting `ready`;
        - stdout prefixes, in order, `Account:`, `Root: none`, `Root: created` and `Archive: ready`, with `Archive: ready` naming this account;
        - exit 0.
      - A rerun exits 0, writes nothing, prints no `config-set.sh: wrote` line, runs the `cp` shim zero times and prints `Account:`, `Root: ready` and `Archive: ready`, in order.
    - Named folder:
      - The `--check --folder` mount point, passed back as `--confirm-disk`, links the root to the folder's realpath and ends ready, with the folder holding only the readiness file. Its stdout prefixes are, in order, `Account:`, `Root: none`, `Folder:`, `Root: created` and `Archive: ready`.
      - The same run through a symlinked alias of the folder links the realpath, and a rerun naming the alias matches the ready root.
      - A different `--confirm-disk` refuses and writes nothing.
    - Folder refusals, each fixture breaking exactly one rule and asserting that rule's reason, under `--check`: a missing folder; a regular file; an unwritable folder and an unsearchable one (`requires_non_root`); and one holding a single dotfile. The dotfile and unwritable fixtures also refuse under the real form with the correct `--confirm-disk`, and write nothing.
    - Ready root: a matching option with the key on exits 0 and writes nothing, and each contradicting option refuses and writes nothing.
    - Later account: a ready root, linked and unlinked, with the key confirmed off and no folder option, exits 0 with the key on, the root unchanged by `snapshot_tree`, `Archive: ready` naming this account and the `cp` shim run zero times. A rerun writes nothing.
    - One account per run: `CLAUDE_CONFIG_DIR` names account A while account B is `$HOME/.claude`, so an ignored selector would change B. A's run succeeds with A's key on and `Account:` and `Archive: ready` naming A, and B's TOML bytes stay unchanged.
    - Smoke test, through `PATH` shims:
      - A recording `cp` shim shows that its flags carry `-RPp`, its destination is inside a scratch directory under `~/.local/state` or the named folder whose name starts with the shared scratch prefix, and no readiness file exists anywhere at copy time.
      - A `cp` that exits 0 but adds an entry inside the copy's `dir` subdirectory makes the real `diff` refuse, which only `diff -r` catches.
      - A failing `mv` scoped to smoke operands, which hands any other call to the real `mv`, refuses.
      - A failing `cp` prints a marker unique to the case on both streams and exits with a distinctive status. Neither of the script's streams holds the marker, and the refusal names `cp` and that status.
      - Each refusal leaves no root, no scratch directory, the named folder empty, the seeded `~/.local/state` entry intact and the TOML bytes unchanged.
    - Interrupt, once with SIGTERM and once with SIGHUP: under `--folder`, a `cp` shim sends the signal to its parent and then `exec`s the real `cp`, so only the signal can fail the run and no grandchild outlives the shim's kill. The run exits 1 with the interrupt line, and leaves no root, no scratch directory, the named folder empty, the seeded `~/.local/state` entry intact and the key unchanged.
    - After the archive goes live, it stays:
      - A malformed line that does not mention the key keeps the key state `off` and makes `config-set.sh` refuse. Under each folder option, the run prints `Root: created` and the key line, exits 1 and leaves the root ready, with the TOML bytes unchanged. Its stderr holds exactly two lines with the script's prefix: the refusal and the key line.
      - A writable ready root, linked and unlinked, seeded with an account directory holding content, plus that malformed line: the root entry, the link target, the readiness file and the content survive. Its stderr holds exactly the refusal and the key line with the script's prefix.
      - A ready root whose account directory is read-only (`requires_non_root`), once with `agent_branch_records = false` in the TOML and once with `true`. With `false`, the key goes on, the run ends at `Archive: unavailable` with exit 1 and prints the key line, and `config-get.sh` then exits 0. With `true`, the run calls no `config-set.sh` and ends the same way without the key line. In both, the root and its content survive.
    - The doc keeps a `## Setup` heading line, which the refusals cite.
  - In-process cases:
    - An empty `HOME` and an unset one: each bypasses `assert_lib_env_confined` without changing it, uses an existing config dir under `tmp_path`, and runs `--default-folder` with the child function and filesystem writes stubbed to record their calls. Each asserts the `HOME` refusal's own reason, no `Account:` line and an empty call log. The unset case also patches `pwd.getpwuid` to return a home under `tmp_path`, so a fallback through the password database stays confined.
    - Key-read failures, each refusing before any write: a `config-get.sh` exit 3, and a `config-get.sh` exit 1 beside a `clear-stale` exit 2 with empty stdout, which refuses naming `clear-stale` and its status. A `--check` with the same failing `clear-stale` refuses the same way and prints no `Archive:` line.
    - Mount points, with `os.path.ismount` patched so that `/` and a chosen directory under `tmp_path` are mounts:
      - The walk returns the nearest marked directory, the input itself included.
      - Unmarking the directory between the preview and the real run makes the earlier `--confirm-disk` refuse, with nothing written.
      - A mark that changes once the readiness file exists, keyed to that file and not to an `ismount` call count, leaves no link, no readiness file in the folder, the folder empty and the key unchanged.
    - Faults, through a patched seam:
      - `KeyboardInterrupt` at the `ismount` recheck, once the readiness file exists: the readiness file is gone, no link exists, the folder is empty, the key is unchanged, and the run returns 1 with the interrupt line.
      - At the child seam, parametrized over `KeyboardInterrupt` at the `config-set.sh` call itself, `KeyboardInterrupt` at phase 3's `clear-stale` call, and `RuntimeError` at that `clear-stale` call:
        - the root stays live, the key line prints (`key_line_expected=True`), `config-set.sh` runs at most once, and the run returns 1;
        - in both `clear-stale` arms the key is on;
        - the `KeyboardInterrupt` arms print the interrupt line, and the `RuntimeError` arm's stderr names `RuntimeError`.
      - An `OSError(ENOSPC)` carrying the readiness path, from an `os.open` that fails only for the readiness file, under each folder option: the run returns 1 with a reason naming that step's role and the output contract passes. Under `--folder` no link exists and the folder is empty. Under `--default-folder` the undo's `os.rmdir` leaves no root.
    - Root-path collision: an empty directory created at the root path just before the `os.mkdir` or the `os.symlink` survives, still empty. The run refuses and leaves no scratch directory or readiness file of its own.
  - Given up (rows 39 and 41), with no dedicated case:
    - a failed undo step;
    - a collision at a readiness path, a swapped folder, a folder owned by another user, or a writer arriving mid-run;
    - SIGINT through the subprocess path. The SIGTERM and SIGHUP cases run the same `KeyboardInterrupt` path from their handlers;
    - a failing `diff` shim. The altering-`cp` case still reaches the `diff` refusal, and the seeded ready-root cases still cover an archive that holds content when a later step fails.
  - Also given up with no dedicated case, as this plan's own judgment that each costs more than its risk, not an engineer answer:
    - a live check that fails with an unexpected error;
    - a `CLAUDE_CONFIG_DIR` of `/`. It ends at the `config-get.sh` exit 3 refusal the key-read case covers (M1), and a case with the real siblings would need an account `assert_lib_env_confined` refuses (`_branch_records_helpers.py:216-218`);
    - an undo that removes a `~/.local/state` or `~/.local` this run created. Its `os.rmdir` of an empty directory the run made loses nothing;
    - a SIGTERM or SIGHUP handler that raises a subclass of `KeyboardInterrupt`. It passes the subprocess cases and differs only for a child stuck in uninterruptible I/O (row46);
    - a SIGKILL, and with it the `flush=True` claim. M3 lists its leftovers, and § "Setup" step 6 recovers them;
    - the key line's place before the undo. After a due key line the undo makes only its live check (M3), so the order shows only under a second signal (row41), a live check that fails with an unexpected error (above), or a live check stalled through a link or a mount at `~/.local` or `~/.local/state`.

## Critical files

One `code-writer` dispatch. The docs name the script's flags, lines and reasons, so a split would restate the interface in both prompts (`plan-it/SKILL.md` § "Step 5 — Architecture design").

- `claude/.claude/scripts/setup-branch-records-archive.py` (new), per M1 to M3:
  - Executable, with `#!/usr/bin/env python3`.
  - Reuse `_config_dir.config_dir()`, and run `config-get.sh`, `config-set.sh` and `review-ledger.sh` beside it rather than reimplementing them.
  - Its module docstring holds the usage, every output line, every refusal reason with its next step and the exit codes.
  - The docstring has one line saying that an agent follows `docs/agent-branch-records.md` § "Setup" before any real run, including before it passes a folder option or `--confirm-disk`. That line points to the rules and does not restate them.
  - The docstring states these known limits:
    - No call is time-capped, so a stalled volume hangs the run until it is interrupted. A call stuck in uninterruptible I/O can outlast all three signals, and § "Setup" step 6 recovers what a SIGKILL then leaves.
    - The disk check identifies a mount point, not a drive (G3). It does not prove the folder is the same directory at both comparisons (row39), and a volume that drops and returns between the readiness file's create and the recheck can pass it (row44).
    - A SIGKILL, or a second signal during the key line or the undo, can leave what M3 lists.
    - The named folder's owner and mode are not checked (row41).
    - The default folder's disk is neither shown nor confirmed, and a link or a mount point at `~/.local` or `~/.local/state` moves it (§ "Setup" step 2, which checks for both with `ls -ld` and `df -P`).
    - The real form does not compare the account with the engineer's approval (§ "Setup" step 4).
    - The smoke test shows only the running process's access (row30).
- `claude/.claude/scripts/tests/test_setup_branch_records_archive.py` (new), M5's subprocess cases. Reuse row20's helpers, and alias the autouse fixture as `test_branch_records_lib.py:49-53` does.
- `claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py` (new), M5's in-process cases and its per-test loading fixture, with the same autouse fixture alias.
- `claude/.claude/scripts/tests/_branch_records_helpers.py`: the shared prefixes, key-line and interrupt-line markers, scratch prefix, doc path, `snapshot_tree` and the output-contract helper, per M5.
- `docs/agent-branch-records.md`: rewrite § "Setup" (lines 5-26) and edit the four table cells, per M4.
- `docs/scripts.md`: one entry after `cleanup-idle-open-pr-worktrees.sh` (lines 392-406), per M4.
- `CHANGELOG.md`: one entry under `[Unreleased]`'s existing `### Added` (line 821), per M4.

Projected diff: 2,244 changed lines, 2,212 added and 32 deleted, measured, not estimated, with `git diff --cached --numstat <merge-base> -- . ':!.claude/plans'`. It is a snapshot of the staged tree, and it leaves out `.claude/plans/` as `require-diff-size-prompt.sh:13-14` does. The count exceeds row27's 400-line gate, and row56 records the engineer's answer at the earlier 2,585 count. The count has since fallen to 2,244 after the deletion pass, which is below row56's count. Rows 31, 40, 43, 52, 53 and 55 answered smaller estimates. Added lines by file, which sum to 2,212: the script 619, the subprocess tests 940, the in-process tests 425, `_branch_records_helpers.py` 134, `docs/agent-branch-records.md` 87, `docs/scripts.md` 2 and `CHANGELOG.md` 5. The 32 deleted lines are `_branch_records_helpers.py`'s 10 and `docs/agent-branch-records.md`'s 22. No smaller cut stays coherent, because the § "Setup" rule change has to ship with the script it authorizes, and tests ship with the code they test.

## Verification

1. Run `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py`. If it hangs (row28), record that, then stage the new files, because the size check counts only staged files. Run the directories its rule table maps this diff's paths to (row28), split as CI splits them (`.github/workflows/tests.yml:312, 317`; `pyproject.toml:31-32`):
   - `scripts/venv-run.sh pytest claude/.claude/scripts/tests/ claude/.claude/hooks/tests/ claude-skills/skills/tests/ claude/.claude/tests/ -m "not timing"`
   - `scripts/venv-run.sh pytest claude/.claude/scripts/tests/ claude/.claude/hooks/tests/ claude-skills/skills/tests/ claude/.claude/tests/ -m "timing and not saturates_cpu" -n0`
2. Run `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/`. No shell file changes, so shellcheck has nothing new to read.
3. Run `scripts/venv-run.sh pytest -n0 claude/.claude/scripts/tests/test_setup_branch_records_archive.py claude/.claude/scripts/tests/test_setup_branch_records_archive_faults.py claude/.claude/scripts/tests/test_branch_records_lib.py claude/.claude/hooks/tests/test_config_set_doc_call_sites.py claude-skills/skills/tests/test_per_account_path_contracts.py` and see each pass.
4. Negative controls, each reverted afterwards. Each must turn the named case red:
   - a wrong readiness file name constant: the `--default-folder` case, at `Archive: unavailable`;
   - a wrong root path constant: the same case;
   - a refusal that prints the readiness file name: the output contract, on a refusal case that reaches the edited refusal;
   - a directory without the readiness file classified as `none`: the real-form `unusable` matrix;
   - an `lstat` error other than "no such file" classified as `none`: the regular-file `~/.local/state` `--check` case;
   - the readiness check done with `os.path.isfile`: the unsearchable-root `--check` case;
   - an `Archive:` line gated on `config-get.sh`: the quoted non-boolean `--check` case;
   - an `off` key state that ignores `clear-stale`'s exit status: the failing-`clear-stale` key-read case;
   - a mount walk that always returns `/`: the mount-point walk case;
   - the first disk comparison deleted: the disk-mismatch and unmarked-mount cases, through `~/.local` appearing;
   - no mount-point recheck after the readiness file: the changed-mark case;
   - the readiness file created before the smoke test: the recording-`cp` case;
   - no `diff` step: the altering-`cp` case;
   - the undo's on-disk live check removed, so a live archive is undone as if not yet live: the `--folder` arm of the malformed-line after-live case, and the stderr line count of its `--default-folder` arm;
   - an undo that removes the root link or a readiness file this run did not create: the seeded ready-root case;
   - the undo and the key line moved out of the `finally` into the refusal path: the in-process `KeyboardInterrupt` cases;
   - the undo and the key line run only for a refusal or an interrupt: the `RuntimeError` arm;
   - the key line printed whenever `config-set.sh` was called: the `--default-folder` success case, through the output contract;
   - the key line's record set only after `config-set.sh` returns: the in-process `config-set.sh` interrupt arm;
   - an `OSError` reason that prints the error's file name: the `ENOSPC` case, through the output contract;
   - no key line after a run that turned the key on and ended short of `Archive: ready`: the read-only account directory case's `false` arm.
5. On the macOS development machine, with a throwaway `HOME` and config dir, record each mount point printed. The main session runs this step, not the `code-writer` dispatch, because it needs the engineer's own messages.
   - Every `HOME`, config dir, `--folder`, disk image and attach directory lies under one temporary directory the session creates for this step, except the real-home folder in the bullet that cites row29.
   - Before the first `hdiutil` command, the session names to the engineer the image path, the attach directory, the `attach`, `detach` and `detach -force` commands, the throwaway `HOME`s and config dirs the real runs act on, and the real-home folder. It goes on only on the engineer's own message.
   - The session shows each `Folder:` line and passes `--confirm-disk` only on the engineer's own message naming that value, as § "Setup" requires.
   - Each command sets both `HOME` and `CLAUDE_CONFIG_DIR` as prefix assignments, with literal paths, in its own invocation. One Bash call's exports do not reach the next, and a real run that loses `HOME` would link the engineer's real root to the image a later bullet detaches.
   - Each command runs the worktree's script by its repo path, so the run tests this branch's script.
   - Create a disk image with the built-in `hdiutil`, attach it at a directory under that temporary directory, and create an empty mode-700 folder in it. `--check --folder` on that folder passes when it prints the attach directory's realpath, which for a directory under `/var` starts `/private/var`. The real form with that value ends at `Archive: ready`.
   - With a second throwaway `HOME`, detach the image as the teardown bullet says, and create the same folder path as a plain empty mode-700 directory. `--check --folder` passes when it prints a different mount point, and the real form with the attach directory as `--confirm-disk` refuses and writes nothing.
   - `--check --folder` on a folder the engineer creates under the real home, and removes afterwards, prints `/` (row29). That command still sets the throwaway `HOME` and config dir, and no real form runs on that folder.
   - Teardown, on every exit path, a failed bullet's included: run `hdiutil detach` on the attach directory path the session created, never on a volume name or device node, and `hdiutil detach -force` on that path only when the plain detach reports the volume busy. Remove the temporary directory only once no image is attached under it.
   - If `hdiutil` cannot attach the image, row29 stays unverified.
6. In `docs/agent-branch-records.md`:
   - `git grep -n "engineer's own message" docs/agent-branch-records.md` lists the real-form, folder-choice, disk-confirmation and exclusion sentences, all in § "Setup".
   - `git grep -n -e 'reports the line and stops' -e 'except through the script' docs/agent-branch-records.md` lists the `Root: unusable` stop and the agent bar, both in § "Setup".
   - `git grep -n 'never from an agent session' docs/agent-branch-records.md` lists one line, in step 5's `touch` bullet.
   - `git grep -n -e 'step 4 smoke' -e 'Create the sentinel' docs/agent-branch-records.md` lists nothing.
   - `git grep -n 'scripts/setup-branch-records-archive.py' docs/agent-branch-records.md` lists § "Setup"'s commands, each with the installed path.
   - § "Setup" places the exclusion step before the real-form step.
   - § "Setup" step 6 gives every removal to the engineer and says an agent removes nothing.
   - Step 6's `ls -lA '<folder>'` line comes before every `rm`, `rm -r` and `rmdir` in it.
   - ``git grep -n -E '`rm -r [^`]*\*' docs/agent-branch-records.md`` lists nothing, so no `rm -r` command holds a `*`.
   - `git grep -n -F 'the account is already set up' docs/agent-branch-records.md` lists one line, in step 1.
   - `git grep -n -F 'ls -ld ~/.local ~/.local/state' docs/agent-branch-records.md` and `git grep -n -F 'df -P ~ ~/.local ~/.local/state' docs/agent-branch-records.md` each list one line, in step 2. ``git grep -n -F 'nor `~/.local/state` is a mount point' docs/agent-branch-records.md`` lists the `df -P` line.
   - `git grep -n -F -e "--confirm-disk '" docs/agent-branch-records.md` lists step 4's real-form command, and `git grep -n -F -e "--folder '" docs/agent-branch-records.md` lists steps 2 and 4.
   - `git grep -n -e 'same account prefix' -e 'names the account the engineer approved' docs/agent-branch-records.md` lists the lead's prefix rule and step 4's account check, both in § "Setup".
   - One read-through of § "Setup" and of this plan's Verification, whose result the PR body records, finds no step and no Verification item that directs an agent to do any of the acts below. Test runs on pytest's `tmp_path` fixture accounts, which `assert_lib_env_confined` confines (row50), are not such acts, and neither is step 5's removal of its own temporary directory.
     - running the real form without the engineer's own answer to a question naming all three things § "Setup"'s lead lists;
     - passing a folder option or `--confirm-disk` without the engineer's own message;
     - creating, removing or renaming anything at the engineer's root path, or creating its readiness file, other than through the script's real form;
     - making a step 6 removal.
   - The smoke-test block sets `folder=`, its first command is `mkdir -m 700 "$scratch"`, and every later command runs only after that one succeeds.
   - `git grep -n 'mkdir -p' docs/agent-branch-records.md` lists no line inside the smoke-test block.
   - `git grep -n 'agent-branch-records-setup\.' docs/agent-branch-records.md` lists the block's `scratch=` line and step 6's three `rm -r` bullets, each spelling the shared scratch prefix.
7. In the PR body, name the passing test for each item in "Interface changes PR 3's plan needs" that describes this script's behavior, and for each surviving item this script owns in `relocation-runbook.md`'s "Interfaces PR 3 relies on". Items that only edit PR 3's own text need none. An item stating a known limit, such as what a killed run or a second signal can leave, cites the docstring's limit instead of a test. The finished-account item's test is `test_ready_root_with_key_on_prints_the_archive_line_and_exits_0` in `test_setup_branch_records_archive.py`. PR 3's Verification step 5 reads them.
8. `/code-review`.

## Out of scope

- **Editing `relocation-runbook.md`.** It is uncommitted in another worktree. The session or PR 3's architect applies "Interface changes PR 3's plan needs".
- **Moving an existing root to another volume.** It stays manual, and § "Setup" keeps saying so.
- **A permission rule or a PreToolUse ask hook for the script.** This is the plan's own judgment, not an engineer answer.
  - Consent to the real form stays a § "Setup" rule, which Verification step 6's read-through checks, and it guards a cooperative agent's mistake. So does § "Setup"'s bar on creating anything at the root path by hand. No argument the script checks, `--confirm-disk` included, binds the engineer, because an agent can supply each one (the folder-choice list above).
  - No layer keyed on the script defends against an agent steered past § "Setup", because the script makes no write an agent's Bash tool could not already make. `docs/config-file.md:257` says the same of the key writer: `config-set.sh` "is a convention, not a gate, because it adds no write an agent's Bash tool could not already make". The key gets neither the notice nor an ask rule (`docs/config-file.md:253`, row14), and no hook under `claude/.claude/hooks/` names `agent-branch-records`.
  - A permission rule would gate the session's own `--default-folder` run at most. The sibling writers' real forms sit in `permissions.ask` and their `--dry-run` forms in `allow` (`claude/.claude/settings.json:29-32, 37-44`), but a rule of that kind falls short twice:
    - It matches only the unprefixed spelling, which acts on the session's own account. § "Setup" spells a `CLAUDE_CONFIG_DIR=` or `env -u CLAUDE_CONFIG_DIR` prefix for every other account, and a prefixed command "is a spelling no ask rule is shown to match" (`docs/config-file.md:224`; the env prefix is named at `:266`).
    - An exact rule cannot name the `--folder` form's per-run values.
  - A PreToolUse hook would still gate only the script's spelling of those writes, and it costs more:
    - It needs its own match for one prefix. `_lib_fragment_command_word` skips a `NAME=value` prefix (`claude/.claude/hooks/_lib.sh:2748`), but it resolves the `env -u CLAUDE_CONFIG_DIR` spelling to `CLAUDE_CONFIG_DIR`, because it skips `-u` but not its operand (`_lib.sh:2751-2767`).
    - It adds a gate, a `docs/hooks.md` entry, a README hooks-table row and tests on top of the measured `Projected diff:` count.
  - Accepted residual risk: an agent steered past § "Setup" can route every key-on account's later copies to a folder it chose, one a sync client copies off the machine included.
- **Time caps on the script's own filesystem calls.** The lib caps its unattended writers. An interrupt of this script raises `KeyboardInterrupt`, which runs the undo without waiting on a stuck child (M3, row46). A call of the script's own stuck in uninterruptible I/O can outlast every signal, and § "Setup" step 6 recovers what a SIGKILL then leaves. The docstring states the limit.
- **Changing the lib's readiness contract or the root path** (row33). This repo owns `_branch-records-lib.sh`, but three shipped writers and their doc rest on the contract, so a change needs its own design.
- **`docs/config-file.md`'s list of entry points to `_config_set`.** The script reaches it through `config-set.sh`, so the list stays true.
- **Pruning or restoring the archive.** § "Snapshots" and § "Known limits" already leave both manual.
- **A test pinning § "Setup"'s consent sentences.** Verification step 6 checks them before merge. A test that matches prose breaks on rewording without catching a weakened rule.
- **The existing tests' own copies of `Archive: ready (` and the doc path.** `test_branch_records_lib.py:55` and the two cleanup-script test files predate this change, so moving them is a separate cleanup. This PR's tests take both values from the helper module (M5).
- **The cuts the engineer took after review round 1** (rows 38, 39 and 41). Each states what it gives up beside its mechanism:
  - the key restore: M3's key line and the Alternatives;
  - the folder identity proof: M2's binding, whose drop-and-return case row44 accepts without a guard;
  - the folder owner, mode and ancestor checks, and the checks above the root: M2;
  - recording signals during the undo: M3's interrupts;
  - the dedicated tests M5 names as given up under rows 39 and 41.
