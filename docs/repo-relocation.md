# Repo relocation

Moving or renaming this checkout (`mv ~/current-location/claude-config ~/somewhere-else`) breaks every stow symlink under `~/.claude/` and `~/.local/bin/` at once — the symlinks stow created encode the checkout's location, and since `~/.claude/hooks/`, `~/.claude/skills/`, and the `~/.local/bin/*` wrappers are themselves part of what breaks, nothing is left running inside the checkout that could detect or explain the failure. Two guardrails address this:

1. **`deny-repo-relocation.sh`** (always on, no opt-in) stops Claude Code itself from performing an unsupported `mv`/`rsync --remove-source-files` of this checkout's root (or an ancestor of it) and points at `relocate-claude-config` instead. It's a best-effort guard against the common literal-path case, not a hard security boundary: a source argument reached only through a shell variable, command substitution, or a preceding `cd` fails open (allow) rather than deny. In that case the command never invokes `relocate-claude-config`, so its destination-side validation never runs either — the repo, and every hook symlink under `~/.claude/hooks/`, can land anywhere, unchecked, not merely broken stow symlinks. See [`docs/hooks.md`](hooks.md) for the full documented known gaps.
2. **`relocate-claude-config`** is the single supported command for both deliberate relocation and after-the-fact repair:

   ```bash
   relocate-claude-config <new-path>          # repo hasn't moved yet: unstows, mv's, re-stows
   relocate-claude-config --repair <new-path> # repo already moved outside a Claude Code session
   ```

   The primary form unstows the current checkout, moves it, and re-stows at the new location. It refuses to run while a `claude` process of yours is running, since every hook under `~/.claude/hooks/` is briefly absent between the unstow and re-stow steps, and a concurrent session's tool call in that window gets a hard deny. `--repair` is for when the checkout was already moved outside any Claude Code session (a manual `mv`, a Finder drag, a sync-tool restore, or a crash mid-relocation). It quarantines every dangling symlink directly under `~/.claude` or `~/.local/bin`, plus a dangling tree-folded `~/.claude`. It never deletes a file or directory. Names that start with a dot are skipped. It then re-stows at the location you give it. Both modes canonicalize the destination and refuse one outside `$HOME` unless you pass `--allow-outside-home`.

   - Run `./install.sh` after pulling and before relocating, because the installed copy is the one that runs.
   - The running-`claude` refusal matches only a process named `claude`, and no flag skips it. When `pgrep` is missing or fails, the run warns and goes on. `--repair` is not checked, because it removes only links that already dangle.

## Per-machine procedure

`/repo-relocation` walks one machine through the ordered checklist, and this doc is its reference. Its archive step follows `docs/agent-branch-records.md` § "Setup". When the registered marketplace path differs, the move adds the marketplace at the new path, which repoints the registration in place, and the CLI reports that plugins already installed from it now update from the new source. If the move could not register it, its output names the command to run. The checklist also checks every account dir's registration, `~/.claude` included, and offers `register-marketplace` where it differs, or where `~/.claude` has none.

- The first machine is the canary: correct the runbook for any step that misfired before the next machine runs it. A correction uses placeholder paths and names, and quotes no path, branch name or output from the run.
- Run the move hand-over `/repo-relocation` gives only while no git command runs in either checkout or any of their worktrees, a pager or an editor's git integration included. Many git commands start a background maintenance run that detaches by default (git-config(1), `gc.autoDetach`), and it can still be writing the checkout when the move runs. Also wait:
  - after the engineer's own commits, merges and fetches in either checkout;
  - after a session start there on a non-default branch, whose divergence check fetches;
  - while a scheduled run that `git maintenance start` registered may be active.

## Re-linking and recovery

These rules govern every relocate command, whether `/repo-relocation` hands it over, a run prints it, or a bullet below names it in its bare form. Run each from a plain terminal with every Claude Code session quit, as `env -u CLAUDE_CONFIG_DIR '<home>/.local/bin/relocate-claude-config' <arguments>`, so neither the terminal's `PATH` nor its `CLAUDE_CONFIG_DIR` picks the copy or the account.

1. End the command on the same line with the start tail: ` && ` followed by the gate `[ -e '<account dir>/settings.json' ] && [ -e '<account dir>/skills/repo-relocation/SKILL.md' ] && cd '<dir>' && <account form> claude '/repo-relocation'`. `<dir>` is the checkout the command leaves live. `<account dir>` is the account dir the session runs under, written as literal text. `<account form>` is `env -u CLAUDE_CONFIG_DIR` for `<home>/.claude` and `CLAUDE_CONFIG_DIR='<account dir>'` for any other account dir.
2. Once every session is quit, start the next one, under any account, only through a relocate command's start tail or through the gate on its own in three cases. The start tail starts a session only after `Done.`, because a failed run can leave `~/.claude/hooks` unstowed. The gate tests only that `settings.json` and `skills/repo-relocation/SKILL.md` exist. A rendered `settings.json` is a regular file that passes whatever state the `hooks` link is in, so the gate does not show that `hooks` is linked. An account whose `settings.json` is still a legacy symlink that does not resolve loads no hooks or deny rules. The cases:
   - where `/repo-relocation` or `docs/repo-relocation.md` § "Undoing a move" hands it over that way, with the `<dir>` that hand-over names;
   - when nothing changed since the quit, because no relocate command ran or a primary-form run's output shows that nothing changed, with `<dir>` the path `~/.claude-config-source` names. Such output holds no `unstowing`, `moving` or `mv failed` line, as the exit-1 bullet below says;
   - when a run exited 3, its output holds the `re-linking failed for:` line, and the engineer has read the whole output, with `<dir>` that same path.
3. The gate passes `/repo-relocation` as the first prompt of the session it starts, because a name-only skill runs only when named (`docs/skills.md` § "Skills available by name (no description budget cost)"). After a finished move without `--repair`, until `./install.sh` or `relocate-claude-config` next runs, it takes the path `~/.claude-config-source` names as the destination, and you can name another. If it asks for the destination after a finished move, continue by answering with the path `~/.claude-config-source` names.
4. That session keeps the launching terminal's environment, apart from `CLAUDE_CONFIG_DIR` and whatever a shell hook that runs on `cd` changes. direnv's zsh hook is one, so under zsh the session takes `<dir>`'s direnv scope.

- Unless it is killed, a run that does not finish ends with a next-step message on stderr. A failed re-link ends with its own closing text instead.
- Both modes also re-link the `claude-skills` package at `~/.claude/skills`, with a stow that passes no `--adopt`. A link at one of its top-level paths that no longer resolves moves to `~/.claude-config-relocate-backup/<name>.<suffix>` first, a name unique to each move, and the output names each move. A real directory at `~/.claude/skills` is left alone and reported, as `install.sh` does.
- Both modes also re-point links in each config dir listed in `~/.claude/transcript-config-dirs`, other than `~/.claude` and any dir inside the checkout. With no such file in `~/.claude` when this step runs, it does nothing.
  - A link at one of this repo's package paths in that dir, nested ones included, now points to that path in the new checkout when it no longer resolves and its text ends in `/claude/.claude/<path>` or `/claude-skills/<path>` for its own `<path>`. The new text is relative, as Stow writes it.
  - This holds whichever checkout the old text named, one on a volume not mounted during the run included. The backup copy keeps the old link text.
  - A copy of each old link goes to `~/.claude-config-relocate-backup/<name>.L<line>.<suffix>` first. A failed replacement leaves the old link in place. One that fails because it changed during the run, or at its rename, also leaves its backup copy, and each retry before the fix can add another.
  - Nothing else in the dir changes, so an entry tracked since that account was last installed stays unlinked until its own installer runs.
  - Output names a listed dir only by its line number. One line per dir gives how many links it re-pointed, could not re-point, and left alone, and how many directories it could not search. Each link left alone is named on its own line. This command did not touch it, so re-link or remove it yourself.
  - This step runs after the relocation's own steps. Interrupting a run that blocks on a listed dir, such as one on an unreachable mount, leaves those steps done. An error printed earlier for a package that failed is not repeated in a closing line.
  - The run prints `checking line <N> of ~/.claude/transcript-config-dirs` before it first probes a listed dir, and `walking the dir on line <N> …` before it walks one. The last such line an interrupted run printed names the line to take out of the list or make reachable.
  - If Ctrl-C does not stop a run blocked on a listed dir, take the pid from the run log's last start line and run `ps -o pid,tty,lstart -p <pid>`. Run `kill -9 <pid>` only when the terminal and start time shown are this run's, because a run that could not write the log leaves an older run's start line last. If the run survives that, make the listed dir reachable.
  - After an interrupted run, follow its next-step message.
    - A killed run prints none:
      - If the killed run had printed `re-stowing at` or `stowing at`, or only `<new-path>` exists, run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the first run passed it. When that succeeds it prints `Done.` and the manual steps.
      - If the killed run had printed neither line and both paths exist, first compare them with `diff -rq` and move the incomplete one aside. Then follow whichever of the other two cases now applies.
      - If only the old path exists, run the same command again.
    - An interrupted run prints no closing text: no `Done.` line, reminders or manual steps.
    - After an interrupted primary-form run, reopen open shells and Claude Code sessions, because a `--repair` retry does not print the primary form's reminder that they still hold the old path.
  - An interrupted run can leave a `.<name>.relocate-claude-config.<pid>` link beside the link it was replacing. It is safe to delete. It can also leave an empty file in `~/.claude-config-relocate-backup`, which is safe to delete too.
  - `--repair <new-path>` re-points every listed account's matching links into `<new-path>`, so that destination is trusted for every listed account, not only `~/.claude`.
  - Listing a dir in the file gives this command write access to its links. Taking it out of the list keeps the command away from it, and also drops it from the transcript tools' scan (`docs/transcript-analysis.md` § "Corpus scope: the declared-roots file"). This command accepts any existing absolute directory in the file, including one the transcript tools skip.
- Both modes also run `git worktree repair` for the checkout's linked worktrees, as their last step.
  - It runs only when the checkout's `.git` is a directory, and it names each real directory holding a `.git` file at `<new-path>/.claude/worktrees/<name>` or `<new-path>/.claude/worktrees/<ticket>/<name>`, the two shapes this repo's branch-naming convention produces. Each of those worktrees and the checkout link to each other again, a locked or dirty one included. One nested deeper is reported as not repaired.
  - The same repair reaches every other existing linked worktree the checkout records, such as an unmoved one outside it. A `--repair` destination's worktree records choose which existing directories `git worktree repair` may write a `.git` file in, and the run names each one it does not pass to git, before the repair. To link one back to another checkout, run `git -C <other checkout> worktree repair <path>`. When such a directory held no `.git`, git creates one that makes it a worktree of this checkout.
  - A checkout whose `.git` is a symbolic link or a file is reported, and no worktree is repaired.
  - After the repair, the output names each linked worktree the checkout records at a path that does not exist, such as one outside the checkout that moved, one on an unmounted volume, or one deleted by hand. The run still exits 0, and nothing is pruned or deleted.
  - If the run stalls after the `repairing linked worktrees of <path>` line, interrupt it. git reads every recorded worktree's path, so one on an unreachable mount can block it. Then recover:
    - Make that mount reachable.
    - Or, once you know that directory no longer exists, such as on a volume that was wiped or retired, remove that worktree's record yourself. A directory on an unreachable mount is not gone, so never conclude that by reading its path.
    - Then follow the interrupted-run steps above.
- Exit 3 means the checkout has already moved, or `--repair` already linked the `claude` package, and re-linking a package, re-pointing a listed config dir, or repairing the checkout's linked worktrees, named on stderr, failed.
  - The common causes are:
    - Something in the way at `~/.claude/skills`, such as a real file or directory, or a live symlink that is not this checkout's `claude-skills` link. Move it aside.
    - A checkout with no `claude-skills/` directory. Update the checkout to a commit that has it, then run `./install.sh` from it. The failed run already replaced the installed script with the checkout's own, so a retry before then links nothing.
    - `--repair` run while `~/.claude` is a live symlink into the checkout. Replace the symlink as the output describes.
    - A listed config dir, shown as `transcript-config-dirs:line-<N>`. The error lines above name the step that failed, which points to one of these:
      - a dir this command cannot search;
      - an unwritable listed dir, or an unwritable dir under it, when one of its links needs re-pointing there (a dir with nothing to re-point is not written);
      - an unwritable backup dir, when some listed dir holds a link that needs re-pointing;
      - a link it cannot re-point for another reason.
    - The linked worktrees, shown as `linked-worktrees`: an error git reports for a linked worktree or a failed listing, such as an ownership mismatch git reports or a `.git` directory git does not open as a repository. Confirm the checkout's owner is trusted before overriding git's ownership check, and scope any override to that checkout.
  - The output names the cause and, for the symlinked `~/.claude`, the fix.
  - Fix the cause, then run the `--repair` command the output ends with. That run moves every dangling entry `--repair` finds, as described above, not only those the move broke. The primary form must not be re-run. For a listed dir, the other way out is to delete its line from `~/.claude/transcript-config-dirs`.
- Exit 1 from the primary form depends on the last of the `unstowing <old>`, `moving <old> -> <new>` and `mv failed` lines it printed, since an error line or Stow's own output always follows one:
  - With none of them, a precondition failed and nothing changed.
  - With `unstowing <old>` and no `moving <old> -> <new>`, the unstow itself failed, so some `claude` links may be absent. Stow 2.3.1 aborts on a real file where the package has an entry before it removes any link. The exit status is Stow's own, which can be 2. Fix the error and re-run the primary form.
  - With `mv failed`, follow the next-step message. The restore stow after that line can itself fail. It then exits with Stow's own status, which need not be 1, and the `claude` links may be absent.
  - With `moving <old> -> <new>` and no `mv failed` line, the checkout moved. That covers a failed `mkdir` before `re-stowing at <new-path>` and any failure after it, with the exit status the failing command's own, as the status bullet below says. Fix the error, then run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the primary run passed it.
- After an exit 1 from `--repair`, fix the error and re-run the same command. When the cause is a failed move of a dangling link into `~/.claude-config-relocate-backup` (`could not move ... into ...`), entries moved before the failure stay in that directory, and the output names each.
- After a failed `claude` stow, or a failed manifest or installed-copy write, whatever the exit status, read the last `re-stowing at` or `stowing at` line the run printed.
  - After `re-stowing at`, the checkout moved and the arguments were not bad, so the retry is the `--repair` command above.
  - After `--repair`'s `stowing at`, the retry is re-running the same command, since only the primary form prints `re-stowing at`.
  - The exit status is the failing command's own, so it can be 1 or 2, or any other the command returns, 3 included. It does not identify the cause, and the output lines are the contract.
  - Stow 2.4.1 was observed to return 1 for a conflict and 2 for a missing package directory.
  - Neither code is defined by this script or documented by Stow, whose error is a bare die.
- Both modes exit 1 before changing anything when `~/.claude-config-relocate-backup` exists and is a symlink or is not a directory, a symlink made on purpose to another volume included.
- The script does not do the following, which stay manual:
  - Config dirs not listed in `~/.claude/transcript-config-dirs`, or listed there and reported as not re-linked, keep their links into the old location. To have this command re-link one, list its absolute path in that file, or correct the line a warning names, or make its dir reachable, then run `relocate-claude-config --repair [--allow-outside-home] <new-path>`, with the flag when the first run passed it.
    - A profile whose `settings.json` is a rendered regular file keeps loading its last render and its registrations until it is re-rendered.
    - Every other link into the old checkout dangles there, among them `CLAUDE.md`, `agents`, `rules`, `scripts`, `hooks`, `skills` and `settings.base.json`.
    - A hook that reads the account's own `scripts` link, such as `activate-handoff-bypass.sh`, cannot run what it needs until the dir is re-linked.
    - A profile whose `settings.json` is still a stow symlink dangles with those links and has no deny rules or hooks.
    - A re-link leaves a render of that profile undone, so run `CLAUDE_CONFIG_DIR=<dir> ~/.claude/scripts/render-settings.sh` after it.
    - Listing a dir there also adds it to the transcript tools' scan when it holds `projects/`.
    - A link reported as left alone is not touched, so re-link or remove it yourself.
  - Any other account that registered this repo's marketplace, listed or not, still records it at the old location. `CLAUDE_CONFIG_DIR=<dir> register-marketplace` re-points its marketplace registration. `register-marketplace` registers from that account's last render until it is re-rendered, and exits 0 with "nothing to register" when that account's `settings.json` does not resolve.
  - A linked worktree reported as not repaired, or every one when the run said it repaired none, is not linked to the checkout. Run `git -C <new-path> worktree repair <path>` with its current path once it is reachable. Remove a listed path's record yourself only after you confirm its directory is gone, because it may be a worktree that moved, or one on a volume that is not mounted, and still exists.
  - Anything outside this repo that names the old path, such as a scheduled job or a shell startup file, still names it.

A one-line manifest, `~/.claude-config-source`, records the checkout's current absolute path — `install.sh` writes it, and `relocate-claude-config` reads and rewrites it — so the command can find the checkout even when the `~/.claude` symlinks it depends on for everything else are the very thing it's asked to fix. `relocate-claude-config` is installed as a **real file copy** (`install -m 755`), not a stow symlink, since a stow-managed wrapper would inherit the exact failure it exists to repair.

**Optional, manual, macOS-only hardening:** `chflags uchg <repo-root>` (clear with `chflags nouchg <repo-root>`) makes macOS refuse to rename or delete the checkout's top-level directory entry, even for the owner, without an explicit `nouchg` first. It is not wired into `install.sh` and never will be by default: Linux's equivalent (`chattr +i`) needs root, so the mechanism would silently cover macOS only; and even on macOS, the flag also blocks creating, removing, or renaming any entry *directly inside* the flagged directory — a `git pull` or `git checkout` that adds or removes a top-level file in this repo would fail outright. If you want the extra defense-in-depth and accept that tradeoff, set it yourself; it is not something any script here toggles automatically.

## Run log

Each run appends to `~/.claude-config-relocate.log`.

- A run opens with `<time> start pid=<pid> <arguments>` and closes with `<time> end pid=<pid> exit=<status> state=<state>`. Each argument is shell-quoted.
- A run finished only when its end line shows both `exit=0` and `state=done`.
- The state is one of:
  - `done`: the run printed its closing `Done.` text.
  - `unchanged`: the run ended before its first change, a refusal included.
  - `not-moved`: the unstow had started and only the old path exists.
  - `moved`: a primary-form run moved the checkout and did not finish linking.
  - `repair-incomplete`: a `--repair` run reached its first change and did not finish.
  - `unclear`: the unstow had started, and both paths exist or neither does.
- Between those two lines are the run's error and warning lines, and its notice that `git worktree repair` also reaches a directory the run did not pass to it.
- The log leaves out the output of Stow, git and `claude`, and the `--repair` and `ps` commands the run prints.
- A run that cannot write the log prints no warning. A start line with no end line therefore means the run is still going, was killed, or could not write the log.

## Importing a peer clone's worktrees

- The import runs before the move, so the move carries the new worktrees. The peer is renamed aside only when the destination is its path, and the `--repair` trigger in `/repo-relocation` decides whether `--repair` follows. The import entry in [`docs/scripts.md`](scripts.md) says what the script imports, carries and skips.
- A dangling entry at a name the `claude` package ships blocks the primary form's re-stow. The run exits 1 at `re-stowing at` with Stow's `existing target is not owned by stow` conflicts and `All operations aborted.`, and never reaches the listed-dir step. `--repair` quarantines such an entry first. A real file at a name where the package tracks a file also makes Stow refuse, and `--repair` does not move it. Move it aside, then retry as the bullets for the last progress line say: Stow 2.4.1 refuses at `re-stowing at`, and Stow 2.3.1 can refuse at `unstowing` before anything moves.
- After the rename, never run `git` in a linked worktree the peer recorded, inside the aside copy or outside it. Its `.git` file names a record under the survivor's `.git/worktrees/`, so git there acts on the survivor's record of any worktree with the same name. Copy files out instead.
- Before the rename, carry the work each report item holds, one route per item, each keyed by the report's own words:
  - `skipped <path>: uncommitted changes`: commit it in the peer and rerun. A stash leaves the work behind.
  - `stashes <n>` with `<n>` above 0, `skipped <path>: detached HEAD`, or a `skipped` line on the branch name: put the work on a branch with a name the import accepts, commit it in a peer worktree, and rerun.
  - Any `skipped` line not named above, `fetch failed` included: fix the cause it names, leave no stale lock, and rerun.
  - A `held` line answering `yes` or `unknown`, or a `skipped` line the rerun repeats: for `unknown` or a repeated `skipped` line, first check the peer worktree's status by hand, because a worktree whose status check cannot run may hold uncommitted work. Then bring the commits or changes into the live branch by hand.
  - `unpushed <branch>`: fetch it into the live checkout, or push it from the peer, which publishes its commits to `origin`.
- Work left behind stays only in the old copy. Copy files out of its linked worktrees, and read commits and stashes from its main tree with read-only commands.
- When the import refuses two clones of one repository over their origins, such as after the repository was renamed or transferred, set one clone's `origin` URL to match with `git remote set-url` and rerun. The comparison ignores the host, so an SSH host alias alone is not a cause.

## Keeping the old copy

- The runbook keeps the old copy, `<peer>.aside` or a `<peer>` left in place. Deleting it is the reader's own later choice.
- Deleting it loses everything the import did not carry, which the `docs/scripts.md` import entry lists. The report's test for unpushed commits is only as current as the peer's last fetch.
- Before deleting it, run that entry's `diff -r` check for each imported or held branch, with the peer worktree's path under `<peer>.aside` after a rename. The import never compares its `agent-reviews/` copy again after a run.
- Deleting it is unsafe while the live checkout's `.git/objects/info/alternates` names a path in it, because the live checkout then borrows objects from it. The import entry's alternates paragraph gives the repack route.
- Deleting it is unsafe while a link in `~/.claude`, `~/.local/bin` or any account dir resolves into it, because that account then loses the hook scripts, `settings.base.json` and skills those links supply. A rendered profile keeps its settings and deny rules in its regular-file `settings.json`, and an account whose `settings.json` is still a legacy symlink loses them as well. `/repo-relocation`'s account check reads only each account dir's `settings.base.json`, `hooks` and legacy-symlink `settings.json`, so it names an account only when one of them resolves into the old copy. Re-link a `settings.base.json` or `hooks` link from the live checkout with whatever linked it first, because listing it and running `--repair` re-points only a link that dangles. A rendered `settings.json` is not a link, so it needs no re-link. A legacy-symlink `settings.json` is replaced by a render, because no stow links it.
- It is also unsafe while `git -C <copy> --no-optional-locks -c core.fsmonitor=false status --ignored --untracked-files=normal --short` names any per-user path `.gitignore` lists, inside or outside its "Claude Code CLI-managed runtime state" block, such as `claude/.claude/private-projects.md`, because that path holds an account's own state. `--no-optional-locks` keeps the check from writing the old copy's index. `--untracked-files=normal` keeps a user's `status.showUntrackedFiles=no` from emptying the listing, and `-c core.fsmonitor=false` pins the input the import also pins.

## Undoing a move

1. Run the primary form with the old path as the destination, in the form `docs/repo-relocation.md` § "Re-linking and recovery" gives a relocate command but with no start tail, and give a retry of it none either.
2. When the peer was renamed, rename `<peer>.aside` back only after step 1's run printed `Done.`, with `[ -e '<peer>' ] || mv '<peer>.aside' '<peer>'`, so a misread result never moves the aside copy inside the checkout.
3. Start the next session with the gate on its own, with `<dir>` the old path. In it, if `/repo-relocation` asks for `<destination>`, answer with the old path, because the manifest now names it. The skill then runs the after-move checks, with `--repair` only on its trigger. Its account check names an unlisted dir that ran from the peer and resolves into `<peer>` again. Leave that dir as it is, and re-link only the listed ones, as step 4 says.
4. After a rename, re-link into `<peer>` each listed account dir that ran from the peer, because step 1's move re-points its dangling links into the old live path.

- Markers and ledger rows keyed to the intermediate path stay dropped whatever the engineer does, and any archive copies are kept, though no script restores them. Undoing leaves the `agent_branch_records` key on wherever the checklist's archive step turned it on, and `docs/agent-branch-records.md` § "Ledger copies" says what turning it off does.

## State keyed by path

- Review markers, the branch ledger, round state and the diff-size override are keyed by a tree's own path, and all but the markers by its branch too:
  - With the destination at the peer's path, these trees pick up the peer's keyed state: the root, an imported worktree that kept its peer name, and a live worktree on a path-and-branch pair the peer used.
  - Markers match only the content they reviewed, so they pass nothing unreviewed.
  - The diff-size override is not bound to content, so a "Proceed anyway" given on the peer's branch also releases the live tree's next commit on that branch.
  - Read a tree's inherited ledger rows with `review-ledger.sh render` before its next review.
  - Every other live-checkout tree loses its keyed state, so its next commit and push need fresh `/code-review` and `/ready-for-review`, and its earlier ledger rows no longer show.
- Claude Code's per-project directories, auto-memory and transcripts, and each account's trust record for the root path:
  - If Claude Code keys the directory by path, the survivor takes the one at the peer's former path.
  - Copying the live checkout's own directory over under `<config-dir>/projects/` is the engineer's manual step.
  - Keep a copy of the existing directory first, and merge same-named files such as `MEMORY.md` by hand rather than replacing them.
- Place nothing at the old live path while any account's trust record for it, its entry for that path in the account's `.claude.json`, stands. The record stays after the move. The plugin bootstrap hook then treats anything later placed at that path, such as a fresh clone of a fork, as trusted, and installs the plugins its checked-in settings enable.
- An account dir that itself resolves into either checkout keeps its runtime state there, credentials and `claude-config.toml` included:
  - After a rename and move, one resolving into the peer reaches whatever the survivor holds at that position, another account's state included.
  - A tree-folded `~/.claude` resolving into the live checkout can start without its state, every key at its default.
  - `/repo-relocation` stops before the move while an account dir's canonical form is at or under the canonical live or peer checkout, and each such dir must first be a real directory outside both checkouts whose `settings.base.json` and `hooks` resolve into the live checkout and whose `settings.json` exists, a legacy-symlink `settings.json` resolving into it too.
- The move gives each of the live checkout's in-flight branches a new ledger key, so their old ledger files all stop taking rows at once. The retention sweep that already runs on each `review-ledger.sh append` (30 days) and `clear-stale` (`cleanupPeriodDays`, floored at 30) then treats each like any other stale file. With the `agent_branch_records` key off, its default, the sweep deletes the file with no copy. With it on, the sweep copies the file first, and the copy has no age bound.
- Pending handoff and brief files naming an old worktree path name a path the move changed, and those naming the peer's path now start sessions in the survivor.
