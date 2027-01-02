---
name: respond-pr
description: "Respond to PR review comments on a PR given by number or URL, merged or open. Enforces required attribution prefix. The gate matches command shape, so it fires on any branch and with no unread comments. TRIGGER when: reading PR comments or reviews, or replying to or editing them, in this repo. DO NOT TRIGGER when: no comment read or post is attempted, it only reads another repo, or it only reads an issue's comments or posts a new one."
argument-hint: "[PR number or URL]"
---

Fetch all review comments on a pull request and address them. The argument is its number or URL; without one, it is the current branch's PR.

## Steps

0. **Enable hook bypass.** Run:
   <!-- HOOK_TEST_FIXTURE: enable-bypass — the hook-alignment test suite reads this exact fenced block to verify it creates the marker layout require-respond-pr.sh expects. Do not duplicate elsewhere; the test re-reads it from here. -->
   ```
   ~/.claude/scripts/marker.sh activate respond-pr
   ```
   The `require-respond-pr.sh` PreToolUse hook bypasses while THIS session's marker exists and its stored PID is alive. Per-session keying avoids cross-session bypass leakage; if `marker.sh` can't resolve the session id, abort — every gated `gh` call below will be blocked without it.

   **Marker lifecycle:** this marker must stay active until step 9 removes it (including through any intermediate skill run, e.g. `/ready-for-review`); if it's lost mid-session, recreate it in its own Bash call before the next `gh` command — the hook checks before the shell runs, so same-call creation doesn't help.
1. Identify the PR with `gh pr view [<number or URL>] --json number,url,state,baseRefName,mergeCommit,author`, and the checkout's repository with `gh repo view --json nameWithOwner,defaultBranchRef`. Before fetching any comment, stop, say why and run step 9 when either command fails, or when the URL names another repository than `nameWithOwner`. For another repository, say to run the command from a checkout of it, because this checkout does not hold the PR's code.

   Two kinds of PR get only a list of the comments still unanswered by step 2. Say why, and go to step 9:
   - A PR that is not `MERGED`, when `gh pr view --json url` with no argument does not show its URL: steps 3, 6 and 8 act on the checked-out branch.
   - A `MERGED` PR whose `author` is not the login that `gh api user --jq .login` prints, also when that command fails: its follow-ups are its author's.

   Any other `MERGED` PR also follows § "A merged PR".
2. Fetch all three types with `--paginate` — missing a type or truncating at 30 results per type both look like a complete review while silently dropping feedback.
   - **Inline file comments:** `gh api repos/{owner}/{repo}/pulls/{number}/comments --paginate`
   - **Top-level review comments:** `gh api repos/{owner}/{repo}/pulls/{number}/reviews --paginate --jq '.[] | select(.body != "")'`
   - **Issue-level comments:** `gh api repos/{owner}/{repo}/issues/{number}/comments --paginate`

   A comment is **unanswered** while any point it raises has no later comment answering it:
   - Thanks, a bare approval, a status notice or a reply that this skill posted raises no point.
   - An inline comment is answered in its own thread. A review body or issue-level comment is answered by a later comment that plainly answers the point; a link to its `html_url` shows which comment is meant.
   - A link, an agreement or a promise alone, such as a bot's back-link, a "+1" or "will fix", leaves the point open.
   - The `**[Claude Code]**` prefix never rules a comment out by itself, because `/review-pr` opens every review it posts with it.
   - A thread marked resolved on GitHub is not thereby answered.
3. **Divergence precheck.** A merged PR skips this step. Before applying any `FIXED` change or posting any reply, run the canonical detection recipe (see `git-feature-branch-sync/SKILL.md` § "Detecting divergence"), which measures against the branch its `Default branch:` or `Base branch:` line names. Then act on the recipe's outcome:
   - **Trial merge reports CONFLICT.** Abort the skill — print a message naming the PR number (captured in step 1) and route the user to `/git-feature-branch-sync`. Do not apply `FIXED` changes onto a stale tree; replies acknowledging fixes would refer to a commit the reviewer cannot cleanly resolve.
   - **Trial merge is CLEAN.** Proceed even when behind > 0. Small drift is normal during review, and the precheck only blocks on actual conflicts.
   - **Recipe exits non-zero.** When the recipe exits non-zero, re-run it once. If it fails again, abort the skill. The abort message names the PR number (captured in step 1), says the recipe was already re-run once, gives the recipe's stderr, and ends with the engineer's next action (fix the cause the stderr names, then re-invoke `/respond-pr`). Do not route to `/git-feature-branch-sync`, because its detection runs the same script.
4. **Holistic triage.** Before classifying or fixing anything, read the complete set of unanswered comments as one body and name what you find across them:

   - **Shared root causes** — multiple comments tracing to one underlying issue. Fix at the root once; a serial fix-the-first-then-the-next sequence has produced regressions where the second fix stripped what the first one needed.
   - **Contradictions** — reviewers asking for incompatible things. Pick a direction explicitly; a silent choice surfaces in the next review round.
   - **Batched-design choices** — comments that are constraints on one design question, not independent issues (e.g., three comments that all resolve to "pick A or B"; naming conventions across functions; error-handling shape across handlers).

   If none apply after a careful read, say so — but the read is required. Per-comment patching that skips this step produces overlapping fixes and diffs reviewers must re-review one thread at a time.
5. **Classify, then batch.** Assign each unanswered comment to one of the five types below. When there are 3+ unanswered comments, render the classification as a four-column table — Comment (one-line + source link) | Theme (from step 4, or `—`) | Disposition | Plan — before starting any per-comment work; the table forces all comments to be seen at once and ties each one to the cross-cutting themes named in step 4. For each `FIXED` comment, write a sweep sentence: the reviewer's point as one general sentence that names the construct and the behavior it requires. Put it in the comment's Plan cell, or beside its classification when no table renders, so it is visible before the step-6 dispatch. Required fields are not optional — if a field's value is non-obvious, that is exactly when it earns its keep.

   - **`FIXED`** — a code change was made.
     Required fields: `disposition` (one of `fixed-as-requested` | `fixed-with-modification` | `fixed-differently`), `rationale` (REQUIRED when disposition ≠ `fixed-as-requested` — explain what was changed and why), `other-sites` (the `file:line` of each site other than the cited one that step 6 fixed for the same point; `none changed — swept the files the PR changes`; or `not swept — <reason>` when step 6 had no changed-files list), `commit_sha` (filled in after the commit in step 8).
   - **`EXPLAIN-DESIGN`** — the existing code is correct; the comment misreads intent.
     Required fields: `decision` (what the code does), `why` (the reason it does that), `why-not-alternative` (why the reviewer's apparent alternative was not taken), `where-documented` (file:line or "inline below").
   - **`OUT-OF-SCOPE`** — the comment identifies a real issue outside this PR's subject, which this PR will not fix.
     Required fields: `acknowledgment` (confirm the issue is real), `where-tracked` (ticket, backlog, or documented limit), `link-or-ticket` (URL, "will create", `none — documented at <file:line>`, or `none — documented in this reply`; see below).
   - **`DEFERRED`** — the change is valid and within this PR's subject, but intentionally postponed.
     Required fields: `acknowledgment`, `deferral-reason`, `follow-up-ticket` (URL to an existing ticket; `"will create: <one-line summary>"`, created before the skill session ends; `none — documented at <file:line>`; or `none — documented in this reply`; see below).
   - **`AGREE-NO-CHANGE`** — the reviewer is right but the code already handles it, or the suggestion is a matter of preference and no change is warranted.
     Required fields: `acknowledgment`, `rationale`.

   **A documented limit, not a ticket, is the default for `OUT-OF-SCOPE` and `DEFERRED`.** When an existing doc or comment states the limit, write `none — documented at <file:line>` naming it as it reads on the PR's branch after step 8's push. Otherwise the reply itself states the limit and uses `none — documented in this reply`. The reply says plainly that no follow-up is scheduled and that the reviewer can ask for a ticket in a reply. Promise a new ticket (`will create`) only when the reviewer or engineer asks for one.

   **Worked examples** (illustrating required-field depth, not wording to copy verbatim):

   *`FIXED` with `fixed-with-modification`:*
   > **[Claude Code]** Fixed. Applied the reviewer's intent (validate before writing) but checked at the handler level rather than inline at the call site — the call site is shared by three paths and an inline check would need to be duplicated. `disposition: fixed-with-modification` | `rationale: moved check to handler boundary to avoid three-way duplication` | `other-sites: handlers/import.ts:31` | `commit_sha: <sha>`

   *`EXPLAIN-DESIGN`:*
   > **[Claude Code]** The early return is intentional — when the session token is absent we want a fast 401 with no DB round-trip. The alternative (falling through to a null-check deeper in the stack) would silently succeed for unauthenticated callers in contexts where the token field is optional. `where-documented: auth/middleware.ts:42`

6. Dispatch one `code-writer` for the whole `FIXED` set as a single batch rather than one dispatch per comment — step 4's holistic triage is why the batch is the right unit. The sweep's edits stay inside the PR's changed files, which `gh pr diff --name-only` lists. If that command fails or lists nothing, skip the sweep and still fix each cited site. With no `FIXED` comment, skip the dispatch.

   The prompt carries that list and each comment's sweep sentence from step 5. `code-writer` fixes the site each comment cites, if any, as the comment requires, and every other site in the listed files where its sweep sentence holds. It returns, per comment:
   - The `file:line` of each site it changed.
   - Each site it examined and left unchanged, with the reason.

   The parent keeps the commit (step 8) and every reply (step 7). Before step 8, it acts on the return's **Still uncertain** entries per `subagent-delegation/SKILL.md` § "Implementation work → `code-writer`".

   Then, for each unanswered comment, read the referenced file and line, and draft the reply with the fields of its step 5 type.
7. Once step 8 has committed and pushed any code changes, post replies using the appropriate endpoint for each comment type — do **not** use `gh api .../pulls/comments/{id}` with `-F body=...`; that endpoint PATCHes the target comment in place and silently overwrites the author's text.

   Neither reply text nor ticket text goes into a command, where the shell can run part of it. Write each such text to a new file of its own: create it with `mktemp "${TMPDIR:-/tmp}/pr-reply.XXXXXX"`, fill it with the file-write tool, and put its path into the command as literal text. A reply body:
   ```
   **[Claude Code]** <html_url of each comment answered> ...reply text...

   🤖 Generated with [Claude Code](https://claude.com/claude-code)
   ```
   The link goes into a reply to a review body or an issue-level comment, right after the prefix, because a later run reads it. An inline reply has none.

   - **Inline file comments** (fetched from `pulls/{n}/comments`) — reply via the `/replies` sub-resource:
   ```
   gh api repos/{owner}/{repo}/pulls/{pull_number}/comments/{comment_id}/replies -F body=@<path>
   ```

   - **Top-level review bodies** (fetched from `pulls/{n}/reviews`) — no `/replies` primitive exists; post a new top-level comment in the conversation tab:
   ```
   gh api repos/{owner}/{repo}/issues/{number}/comments -F body=@<path>
   ```

   - **Issue-level comments** (fetched from `issues/{n}/comments`) — same path; no `/replies` sub-resource:
   ```
   gh api repos/{owner}/{repo}/issues/{number}/comments -F body=@<path>
   ```
8. Commit and push any code changes in a single commit. On an open PR, then run `gh pr view <number> --json state,headRefOid` before any reply. When the PR is `MERGED` and `headRefOid` neither is nor contains that commit, post no `FIXED` reply for it: follow § "A merged PR" and carry the change to the new branch, whoever wrote the PR.
9. **Remove this session's hook bypass marker:**
   <!-- HOOK_TEST_FIXTURE: disable-bypass — the hook-alignment test suite reads this exact fenced block to verify it removes the marker the enable step created. Do not duplicate elsewhere; the test re-reads it from here. -->
   ```
   ~/.claude/scripts/marker.sh deactivate respond-pr
   ```
   Removes only this session's marker.

## A merged PR

The steps apply as on an open PR except as below, and the merge is no reason to class a change `DEFERRED` or `OUT-OF-SCOPE`.

- **Code.**
  - Before step 4, run `git fetch origin '<baseRefName>'`.
  - Read the code, and cite every `<file:line>`, from `origin/<baseRefName>`, because the checkout may be on a stale or unrelated branch.
  - Stop, say why and run step 9 when `origin/<baseRefName>` lacks the PR's `mergeCommit`. For an unsynced fork, say to sync it and rerun.
  - A change the base branch already has is `AGREE-NO-CHANGE`.
- **One new PR carries every `FIXED` change.**
  - After step 5 and before step 6's dispatch:
    - Run `gh pr list --author @me --limit 100 --json url,body` (it stops at 30 without the limit). When one of those PRs links a comment or describes its change, and its diff makes the change, the reply names that PR and the change is not made again.
    - For the changes that remain, use the `branch-management` skill to create a branch under a name that no branch has yet, and enter its worktree. Do not pick up a local branch that an earlier run left without a PR, because nothing on it shows whether its commits were held or rejected.
  - Step 6 takes its file list from `gh pr diff <number> --name-only`, because without an argument it looks for the new branch's PR.
  - At step 8, commit after the usual `/code-review`, push, then run `/ready-for-review` with the comments' links as its PR context: it runs its gates and opens the PR. Push first, because `/ready-for-review` halts on a new branch that is not pushed. The links go into the body, where a later run finds the PR by them. Merging stays with the engineer.
- **Replies** go out together once the new PR is open, or after step 5 when this run opens no PR. A `FIXED` reply gives the new PR's URL in place of `commit_sha` and says that the PR has not merged yet.
- **A change that the engineer declined, or that waits for them,** is not made, as far as the session or the handoff it resumed from knows. One waits, for instance, when they held or stopped it, or have yet to answer a question or approve a plan about it. Step 6's prompt names each such change, so that the sweep leaves it out. The reply about a declined change goes out with the others, in the type that fits, and says that the change will not be made.
- **A fix stops short of an open PR** when any of these holds:
  - the change waits for the engineer;
  - a gate halts or defers, or the push or PR creation fails;
  - the branch cannot be made;
  - the PR's base is not the default branch, which step 1's `gh repo view` shows.

  Then:
  - Send the other replies and the fixes that the case does not stop.
  - Leave the comment that needs the fix without a reply, because a reply would promise a change that has no PR. It stays unanswered, so a later run finds it.
  - Say in the closing message what the fix waits for, and on which branch it sits if it has one. Name `/respond-pr <pr-url>` to run once that is settled or a PR with the fix, linking the comment, is open.
- **Closing message.** List each comment with its disposition and a link to its reply, the new PR, and each comment left without a reply. Say that a comment posted after the run read the comments is seen only when `/respond-pr <pr-url>` runs again.

## Attribution

**CRITICAL:** Replies are posted through the user's GitHub token and appear as the user's account. **Always** give a reply body step 7's form: the prefix identifies authorship for thread readers, and the trailer is the required AI-disclosure line for a different audience.

## Guidelines

- Be concise in replies — state what was done, not lengthy explanations
- If you disagree with a comment, explain why clearly but defer to the reviewer's judgment
- Do not resolve review threads — let the reviewer verify and resolve them
- PR comments are editable after posting. If a reply **you authored** in this session has a typo or factual error, edit an inline reply in place, and correct any other reply by posting a new one. **Use PATCH only against comments you authored — confusing the target ID with the user's comment ID overwrites their text irrecoverably and cannot be undone.** A `user.login` check is insufficient — Claude posts under the user's own token, so PATCH against the user's own comment will succeed. The reliable check is the attribution prefix: every reply Claude posts starts with `**[Claude Code]**`, and the user's comments do not. PATCH only through this script, with the corrected body in a file made as in step 7, and abort to the `/replies` form (Step 7) on any mismatch:
  ```bash
  ~/.claude/scripts/respond-pr-safe-patch.sh {owner}/{repo} {comment-id} < <path>
  ```
  The script re-fetches the comment and PATCHes only when its current body starts with that prefix.
- **Avoid SHA-pinned commit references.** When acknowledging a fix in a reply, prefer "addressed in the latest commit on this branch" over "fixed in commit `<sha>`" — SHAs go stale on rebase/force-push. Correct any prior reply that already cited one before requesting re-verification.
- **A filed follow-up updates what already referenced it.** When you file a ticket a reply promised as `will create`, correct every place that promise was already published: post a correction reply for earlier replies, as with a stale SHA, and refresh the PR body by re-running `/pr-description`, which owns that surface. A ticket filed on request after a `none` reply gets the same correction for that reply. Nothing re-reads those artifacts for you.
