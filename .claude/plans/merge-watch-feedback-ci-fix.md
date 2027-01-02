# Wake the session on PR review feedback, and fix CI failures without asking

## Context

The goal is that, while a PR is open, a CI failure starts a fix round without the engineer's permission, and new review comments wake the session to be analyzed and answered.

Ask: "if there are failures, that needs to trigger a fix round and not ask my permission. If there are comments, they need to be analyzed, fixes considered and responded to per sdlc" (carried from a handoff) "I think those should be handled in one or two new sessions distinct from yours." (carried from a handoff)

Why now: on PR #1868 a reviewer left a top-level review after CI had passed, and the PR merged six seconds later. `ci-watch.sh` reads only the head commit and check results, and `merge-watch.sh` reads only the PR state, so the comment was found only when the engineer asked about it. Today's CI watch text also offers a fix and waits instead of making one.

This plan covers `merge-watch.sh`, `ready-for-review`'s CI watch section, and their tests and docs. A separate session (branch `post-merge-answers-open-comments`) owns `/respond-pr` and `/post-merge`, and neither branch waits for the other.

## Approach

`merge-watch.sh` gains one more ending, `feedback`. It fires when an open PR has review feedback, and its printed line sends the session to `/respond-pr`. In `/ready-for-review`, a CI failure on an open PR goes from diagnosis to a fix with no question to the engineer, except in four named cases.

**M1 — What ends the watch.** Each poll first makes today's lookup of the PR's state, and `merged` and `closed` end the watch as today. When the state is `OPEN`, a second lookup reads the feedback. It is one GraphQL request to github.com, whatever `GH_HOST` holds, through `_lib_gh` and under the same 10-second cap. It asks whether the account `gh` runs as opened the PR, for the last 100 reviews with the first inline comment of each, and for the last 100 issue-level comments. For each review and comment it also asks whether that account wrote it. `--once` keeps its one lookup.

- **Own PRs only.** The PR's own `viewerDidAuthor` field decides. On any other PR the watch reports only the merge or the close, as today.
- **What counts,** from any account, person or bot (row 35):
  - a submitted review with a body;
  - a submitted review without a body whose inline comment is not an own reply;
  - an issue-level comment that is not an own reply.
- **An own reply is a comment that the account `gh` runs as wrote and that starts with the `**[Claude Code]**` prefix.** It must not wake the session. Another account's comment counts whatever it starts with. A review body counts even with the prefix, because `/review-pr` opens its reviews with it.
- **The newest item that counts decides,** wherever it stands in either list.
  - A review's time is its `submittedAt`.
  - An inline comment takes its review's time.
  - An issue-level comment's time is its `createdAt`.
  - An unsent review has no time and is skipped.
- **A feedback lookup that fails or cannot be read is a failed lookup.** It counts toward the existing limit of 60 in a row, and only a poll whose lookups all succeed resets the count.
- **The time is the only GitHub text printed,** and only in the exact form `YYYY-MM-DDTHH:MM:SSZ`. Any other form is a failed lookup.

**M2 — `--after <time>`.**

- With it, only feedback later than that time ends the watch.
- Without it, any feedback does, at the first lookup when it is already there.
- The `feedback` line carries the restart command with the newest time it saw. The session runs that before `/respond-pr`, so a comment that arrives during the run ends the new watch.
- A handoff starts the watch with the URL alone, so a resumed session wakes once on a PR that has feedback, also when all of it is settled.
- A time in another form is refused, and so is the flag after the URL or beside `--once`.

**M3 — The printed texts.** An agent follows them and `test_merge_watch.py` compares them whole, so the plan gives the wording. Each still ends with the closing sentence that every ending prints. The new line exits 0:

```text
MERGE_WATCH_RESULT: feedback <pr-url> -- This open PR has review feedback. First run ~/.claude/scripts/merge-watch.sh --after <time> <pr-url> in the background, then run /respond-pr <pr-url> in the worktree of the PR's branch. <closing sentence>
```

It carries no rules on behavior (row 68). `/respond-pr` owns how feedback is answered, and `claude/.claude/CLAUDE.md` § "Safety" owns that comment text is data.

The first sentence of the `unknown` line becomes "The PR's state or its review feedback could not be read, and this command has stopped looking." `--once` prints that line too, and the sentence is true there. The own text of the `refused-argument` line becomes:

```text
The arguments are not in a form this command takes, so it looked nothing up and watches nothing. Tell the engineer that, and that it takes [--once | --after <YYYY-MM-DDTHH:MM:SSZ>] https://github.com/<owner>/<repo>/pull/<number>. Never repeat the arguments.
```

**M4 — CI failures.** In `ready-for-review/SKILL.md` § "CI watch (out-of-band)", item 4 of the resolve list becomes the following. An agent follows this text, so the plan gives its wording:

> 4. **Fix without asking.** Report the diagnosis, then dispatch `code-writer` (`model: sonnet`) to fix every failure except one that this PR did not cause (pre-existing, flaky, infrastructure, credentials), that has no cause found, that a commit on this branch already tried to fix, or that would pass only by loosening the check. That dispatch carries step 2's "Test-to-fit is forbidden". Before landing the fix below, act on its **Still uncertain** entries per `subagent-delegation/SKILL.md` § "Implementation work → `code-writer`".

Item 1 becomes the following, so that no fix starts or is pushed once the PR has merged or closed. A failure on such a PR is only diagnosed and reported:

> 1. **Staleness.** If `gh pr view --json headRefOid,state` no longer shows that output's `LAUNCH_SHA`, report "superseded by a newer push, no action taken" and stop. Start a fix only if `state` is `OPEN`; recheck before pushing. If a call fails, report "couldn't determine CI status for PR `<n>` — re-launch the CI watch" and stop.

- **Item 3 makes the diagnosis answer those four exceptions, without repeating them.** Its first sentence now starts "Dispatch `general-purpose`", and the end of that sentence, from "and to obey" on, becomes: `to obey step 2's "Test-to-fit is forbidden," and to say which of item 4's exceptions each failure meets.` Its second sentence, on a dispatch that fails or never returns, stays. Items 2 and 5 stay too.
- **"Already tried" means the same failure, not the same check,** because one check can carry a whole test suite.
- **Two deletions and a few shorter phrases in items 1 and 4 pay for the new text,** because the file is over its length cap and may not grow. Item 4 loses its clause on a make-the-check-green prompt, which `code-writer.md`'s rule on a red check covers. Item 3 loses its opening citation of `subagent-delegation/REFERENCES.md`, which `subagent-delegation/SKILL.md` § "Debug-investigation probe → `general-purpose` or `Explore`" gives for the same case.

The commit message and the PR body say that M4 reverses a recorded decision (row 10) and is not a bug fix.

**M5 — Tests.** A function in a new `_merge-watch-lib.sh` takes a feedback reply and gives the newest time, `none` or a failure. Its direct cases, in a new `test_merge_watch_lib.py`:

- a time for a review body, an inline-only review and an issue-level comment, the last two also when the session's account wrote them without the prefix;
- `none` for the session's own inline and issue-level replies, an approval with no text, an unsent review, and a PR that the account did not open;
- a time for a review body that starts with the prefix, and for a comment that only quotes the prefix after its start, both written by the session's account;
- a time for another account's inline-only review and issue-level comment that start with the prefix;
- the newest time when that item is not the last in its list and a session reply is newer;
- the newer time when a review and an issue-level comment both count, whichever of the two lists holds it;
- a failure for a reply that is not JSON, one without the PR, a time in another form, and a valid time with text before it or after it.

Cases through the script, in `test_merge_watch.py`:

- the expected feedback call holds `--hostname github.com`, the PR number with `-F`, and the owner and the name with `-f`;
- feedback at the first lookup ends the watch without `--after`;
- with `--after`, feedback at that very time does not end it and later feedback does;
- 60 feedback lookups that fail end it as `unknown` with `gh`'s status, and 60 unreadable replies end it with 0;
- each refused use of `--after` prints the new refusal line;
- existing cases gain a feedback reply after each `OPEN` in the watch loop, and the `merged`, `closed` and `--once` cases keep their one call.

**Alternatives set aside**

- **Detection in `ci-watch.sh`.** It ends when CI does, and most reviews come later.
- **The state and the feedback in one request.** A feedback half that cannot be read would then hide a merge.
- **The session's newest own reply, or a state file, as the starting point.** `/respond-pr` posts its replies last, so a comment that came in during its run would be older than the reply and lost. A file would only save the one extra wake of a new watch.

**Assumption ledger**

Root: while a PR is open, nothing wakes the session on review feedback, and a CI failure waits for the engineer's permission, so both sit until the engineer notices.

Givens:

- Any GitHub account can comment on a public PR. GitHub's product sets this.
- Replies are posted with the engineer's own token and appear under their account. How `gh` signs in sets this.
- An over-cap `SKILL.md` may not grow. The cap comes from where the harness cuts a skill after compaction (`docs/design-decisions/skill-character-cap-for-compaction-reinjection.md`).
- `/respond-pr` and `/post-merge` belong to another session's plan.

Rows:

1. [mechanism] M1, the `feedback` ending and its one GraphQL request — anchors: root, row2, row35, row64 — this watch already runs for the life of the PR and already wakes the session. Two lighter lookups fail. `gh pr view --json reviews,comments` cannot tell the session's inline reply from a reviewer's inline-only review (row 2). REST needs three lists, each read page by page to its end. — superseded by row71: why `gh pr view` fails
2. [assumption] `gh pr view --json reviews` carries no inline comments. An inline reply creates its own `COMMENTED` review with an empty body and one comment. An inline comment's `createdAt` can be minutes older than its review's `submittedAt`, which is when it became visible. [verified: GraphQL and REST reads of this repository's PRs #1863 and #1868 by the dispatching session] — anchors: root
3. [assumption] GitHub accepts the two full-size lists in one request, at a cost of one point. [verified: an earlier form of the query, run on PRs #1863 and #1868 by the `staff-backend-engineer` reviewer in `/plan-review` round 1] — anchors: row1
4. [assumption] `viewerDidAuthor` on the PR itself reads true when the account `gh` runs as opened the PR. [unverified] — anchors: row1, row64 — Verification step 3 checks it. If it fails, the same request compares the PR's `author.login` with `viewer.login` instead.
5. [assumption] `/respond-pr` starts every reply with the `**[Claude Code]**` prefix and posts only inline and issue-level comments. `/review-pr` starts a review body with the same prefix. [verified: `claude-skills/skills/respond-pr/SKILL.md:71-106`; `claude/.claude/scripts/review-pr-check-attribution.sh:56`; `claude/.claude/scripts/review-pr-post.sh:213`] — anchors: root
6. [mechanism] M1's own-reply test, by the prefix alone — anchors: row1, row5 — without a test, each reply would wake the session on itself. The account alone cannot be the test, because the engineer's own comments come from the same account. — superseded by row71: the prefix alone as the test
7. [assumption] `/respond-pr` takes the PR from the checked-out branch, reads the comments once and posts its replies last. [verified: `claude-skills/skills/respond-pr/SKILL.md:19-23` and `:71`, unchanged on `origin/main` as of 2027-01-01] — anchors: root
8. [mechanism] M2, `--after` or no starting point at all — anchors: row1, row7 — a comment that arrives between two watches or during a run still wakes the session, and the script needs neither a state file nor a guess at what has been answered.
9. [mechanism] M3, a wake line without rules on behavior — anchors: row7, row68 — it names the worktree of the PR's branch, so it works with today's `/respond-pr` and also with one that takes the URL. This branch therefore waits for no other.
10. [assumption] An earlier plan decided that a CI fix starts only after the engineer confirms, and this plan reverses that. [verified: `.claude/plans/defer-ci-check-to-end.md:252-255`] — anchors: root
11. [mechanism] M4, the automatic fix and its four exceptions — anchors: root, row10, row33, row68 — the diagnosis stays a separate dispatch, and the fix still passes the gate's fix loop.
12. [assumption] With M4's edits, `ready-for-review/SKILL.md` goes from 29,784 characters to 29,754. No test pins the changed or deleted text. [verified: a read-only script applied each edit as worded here and counted characters; `grep` for a fragment of each across the repository's tests] — anchors: row11 — superseded by row72: the count
13. [mechanism] M5, a sourced file with direct tests — anchors: row1, row6, row8 — in the watch loop, a filter that breaks looks the same as one that finds nothing. `claude/.claude/rules/shell-script-conventions.md` also puts the input matrix in direct tests of a sourced `_<topic>-lib.sh`.
32. [assumption] The two quotes on the `Ask:` line are the engineer's ask. [engineer-verified: "Yes, that's the ask"] — anchors: root
33. [assumption] M4's stops stay in this plan's scope. [engineer-verified: "Keep the stops (Recommended)"] — anchors: root — superseded by row68: which stops M4 has, now its four exceptions
34. [assumption] This plan goes ahead at its `Projected diff:` without a split. [engineer-verified: "Proceed anyway"] — anchors: root
35. [assumption] The watch filters no comment by author, so any account, human or bot, wakes the session. The question said that the repository is public, that any GitHub account could then start an unattended session with the engineer's credentials that may edit and push code, and that treating comments as data would be the only guard. [engineer-verified: "Wake for anyone, risk accepted"] — anchors: root
64. [assumption] The session answers comments only on PRs that the account `gh` runs as opened. [engineer-verified: "Only my own PRs (Recommended)"] — anchors: root
65. [assumption] Unprompted comment answering is on by default for everyone who installs this repository. [engineer-verified: "On for everyone (Recommended)"] — anchors: root
66. [assumption] Written instructions only guard a run that a stranger's comment started, with no hook checks. [engineer-verified: "Instructions only, risks accepted"] — anchors: root
67. [assumption] The plan must stay free of over-engineering. [engineer-verified: "I don’t want to overengineer this. We are in danger of doing so, of adding gold plating."] — anchors: root
68. [assumption] The slim design replaces the plan: the watch only detects comments and points at `/respond-pr`; a CI failure is fixed without asking unless the PR did not cause it, no cause is found, a fix was already tried, or only loosening a check would pass it; there is no auto-merge stop and no security-specific stop; with auto-merge on, a fix can merge unread, and two open sessions on one PR can both reply. [engineer-verified: "Yes, slim it (Recommended)"] — anchors: root
69. [assumption] Dropped form of M1's own-reply test (`/plan-review` round 2): the prefix alone. Another person's session also starts its replies with the prefix, so its comment would not wake this one, although row 35 says that any account does. [verified: `claude-skills/skills/respond-pr/SKILL.md:106`, read against row 35] — anchors: root
70. [assumption] The request can also read `viewerDidAuthor` on each review and each issue-level comment. [verified: a live GraphQL read by the `staff-backend-engineer` reviewer in `/plan-review` round 2] — anchors: row1
71. [mechanism] M1's own-reply test, by the account and the prefix together — anchors: row5, row35, row69, row70 — neither is enough alone: the engineer's own comments come from the same account, and other people's sessions use the same prefix. `gh pr view` still fails for M1, because it cannot tell the session's inline reply from the engineer's own inline-only review (row 2).
72. [assumption] With M4's edits as they now stand, `ready-for-review/SKILL.md` goes from 29,784 characters to 29,781, and no test pins item 1's changed text either. [verified: a read-only script applied each edit as worded here and counted characters; `grep` for fragments of item 1 across the skills, scripts, hooks, plugins and evals] — anchors: row11
73. [assumption] A comment from any account still starts a run, this plan adds no guard, and the docs say that the repository has no guardrails for projects that let any contributor in. The question was which comments should start a run. It said that `/respond-pr` makes the change a comment asks for without checking who wrote it, that no hook stops it, and that on a public repository a stranger's comment could get commands run on the installer's machine and have what the session can read posted in a public reply. The answer points to an earlier one, which the engineer typed on 2027-01-01 in the session that plans `/respond-pr` and `/post-merge`, when asked whether a change that only a stranger asked for should wait for them: "DUDE. You need to consider altitude of the security measures. You can’t just do defense in depth everywhere. What’s the simplest way to restrict bad actors? It’s to restrict contributors. Just say this repo doesn’t have guardrails for projects that let any contributor in!" [engineer-verified: "I think I’m repeating myself. I already answered this concern by talking about altitude and defense in depth. Find my response in transcripts please."] — anchors: root
74. [assumption] The automatic CI fix also runs on a PR that another account opened. The question said that output from that account's failing check then leads to a fix and a push without asking. [engineer-verified: "Keep it (Recommended)"] — anchors: root
75. [assumption] Nothing limits how many runs comments can start. The question said that a bot that answers every reply keeps the exchange going until the engineer stops it. [engineer-verified: "No limit (Recommended)"] — anchors: root
76. [assumption] `code-file-size-exceptions.toml` joins this plan's Critical files. The question said that the shared test constant adds two lines to `claude/.claude/tests/helpers.py`, which is already at its limit of 4899 lines on main, and that the fix is to raise that limit to 4901. [engineer-verified: "Raise it by 2 (Recommended)"] — anchors: root

## Critical files

One `code-writer` dispatch covers every file, because the script, its tests, the skill and the docs describe one behavior.

- `claude/.claude/scripts/merge-watch.sh` — M1, M2 and M3. Reuse `_lib_parse_pr_identity` for the query's variables. Correct the header where the new ending, `--after`, the printed time and the second lookup make it wrong.
- `claude/.claude/scripts/_merge-watch-lib.sh` — new, beside the script as `.claude/rules/bash-unit-test-seams.md` places it. It holds three functions: one sends the feedback request, so that Verification step 3 can send it exactly as the script does, one reads the reply, and one checks a time for both the reply and `--after`.
  - Reuse `_lib_gh`, `_lib_jq`, and `RESPOND_PR_OWNERSHIP_MARKER` from `_respond-pr-lib.sh`.
  - Pass `--hostname github.com`, as `transcript_analysis/gh_cli.py:451` pins its host, because `gh api` otherwise follows `GH_HOST`.
  - Pass the PR number with `-F`, because GitHub refuses a string for an `Int!`. Pass the owner and the name with `-f`, because `-F` turns an all-digit name into a number.
  - Keep the query on one line, because the tests' call log holds one argument per line.
- `claude/.claude/scripts/_respond-pr-lib.sh` — its header names only `respond-pr-safe-patch.sh` as a user. Correct that.
- `claude/.claude/scripts/tests/test_merge_watch_lib.py` — new. M5's direct cases.
- `claude/.claude/scripts/tests/test_merge_watch.py` — M5's cases through the script. The lookup list must leave out the `jq` calls, which also pass through the `timeout` stub.
- `claude/.claude/tests/helpers.py`, `claude/.claude/hooks/tests/conftest.py` and `claude/.claude/scripts/tests/test_respond_pr_lib.py` — the `**[Claude Code]**` prefix is spelled out once, in `helpers.py`. The other two and the new test file import it.
- `code-file-size-exceptions.toml` — the ceiling for `claude/.claude/tests/helpers.py` goes from 4899 to 4901 (row 76).
- `claude-skills/skills/ready-for-review/SKILL.md` — M4.
- `claude-skills/skills/subagent-delegation/REFERENCES.md` — the bullet at line 46 gives "offer-don't-act" as a reason for the separate diagnosis. Correct it to say that the parent passes the diagnosis on to a `code-writer` dispatch.
- `docs/scripts.md` — the `merge-watch.sh` entry. It must say:
  - that feedback also ends the watch and sends the session to `/respond-pr`, and the usage with `--after`;
  - that feedback does this only on a PR opened by the account that `gh` runs as in the session;
  - that on such a PR a comment from any account makes the session answer, and possibly push, under your account and unasked, and that with auto-merge on such a push can merge before anyone reads it;
  - that such a comment can steer the session into running commands and into posting what it can read in a public reply, that no hook guards this, and that nothing limits how many runs comments start;
  - in one sentence, that this repository has no guardrails for projects that let any contributor in, and that an account that is not a contributor may be able to comment too. The other session's plan states this limit in full in `SECURITY.md`;
  - that the watch can miss a comment posted less than one poll before the merge;
  - that a new watch wakes once on feedback that is already there;
  - in its line that says "A wake costs one turn", which is false for a feedback wake, that such a wake can run a whole fix round;
  - that a session resumed from a handoff may ask before it posts a reply, because the handoff file tells it to;
  - in its line on the old session after a handoff, that both sessions can answer a comment.
- `CHANGELOG.md` — one entry under `[Unreleased]` § "Changed". Its lead says that a `cli` session now answers review feedback on an open PR, and that a session fixes CI failures, both without asking. Its sub-bullets say:
  - whose comments start a run, on whose PRs, and under which account the session answers;
  - that the CI fix has no own-PR limit, so it also runs on a PR that another account opened;
  - that a comment from any account can steer the session, that no hook guards this, and that this repository has no guardrails for projects that let any contributor in, and that an account that is not a contributor may be able to comment too;
  - that the watch can miss a comment posted less than one poll before the merge;
  - that a new watch also acts on comments that are already there, and that a session resumed from a handoff may ask before it posts a reply;
  - when a CI failure is only reported, that a handoff starts no CI watch, and that a session may have lost the CI rule after a compaction;
  - that with auto-merge on, a CI fix or a change that a comment asked for can merge before anyone reads it.

Projected diff: about 300 changed lines, about 190 of them in tests.

## Verification

1. `scripts/venv-run.sh python3 claude/.claude/scripts/select-tests.py` passes, with its output sent to a file. `test_ci_and_merge_watch_skills.py` passes unedited.
2. `scripts/venv-run.sh ruff check claude/.claude/ claude-skills/ plugins/ evals/` and `scripts/list-shell-files.sh | xargs -0 scripts/venv-run.sh shellcheck` pass.
3. Source the new file, call its request function on PR #1868, and give the reply to its reading function. Run this in the session's own environment with no override of the `gh` account, because the installed watch gets none.
   - Print only the answer, the PR's `viewerDidAuthor` and the reply's key names.
   - Expect a true `viewerDidAuthor`, the time of the last feedback there that is not an own reply, and the keys that the tests' fixture replies have.
   - If `viewerDidAuthor` is false because the session's account is not the one that opened the PR, tell the engineer that feedback wakes no session under that account.
4. `wc -m` reports no more for `ready-for-review/SKILL.md` than for the file at the merge base with `origin/main`.
5. After the merge, report two results to the engineer. They hold up no PR.
   - At the first real feedback, the session restarts the watch with `--after` and answers, and its own replies do not end the new watch.
   - At the first real CI failure, the session pushes a fix or names one of item 4's exceptions, and asks for no permission.

## Out of scope

- **The text of `/respond-pr` and `/post-merge`, and feedback that arrives with the merge or after it.** The other session owns both skills. Until its branch lands, two limits stand:
  - This change can miss a review that arrives within one poll before the merge. PR #1868 is such a case: its checks ended at 22:10:52Z, the review came at 22:28:35Z, and the merge at 22:28:41Z. The PR body says so.
  - A wake on settled feedback can post a repeat reply, because today's `/respond-pr` does not say which comments are already answered.
- **More stops and checks:** for a security-related fix, for auto-merge, or for two sessions on one PR. The engineer chose the plan without them (row 68). Two more are left out by the engineer's choice:
  - a condition that limits the CI fix to the account's own PRs (row 74);
  - a limit on the runs that comments start (row 75), so a bot that answers every reply can keep the exchange going until someone stops it.
- **A guard on who can steer a run.** `/respond-pr` makes the change a comment asks for without checking its author. A run that a stranger's comment starts can therefore run commands and post what the session can read in a public reply, and written instructions are the only guard (row 66). The engineer's answer is to restrict contributors and to say that this repository has no guardrails for projects that let any contributor in (row 73).
- **A CI fix and a comment run at the same time.** Both can write the worktree of the PR's branch, so one commit can carry half of the other's edit. This has not been seen.
- **An edit to an existing comment, and a comment pushed out of the last 100 between two lookups.**
- **A CI result after a handoff or a compaction.** A handoff starts no CI watch, and a compaction can cut the CI watch section from the session's context, both as today. Revisit if a compacted session asks for permission to fix.
