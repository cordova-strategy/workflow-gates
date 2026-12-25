# Private-project redaction

This repo is public, so any project codename, organization name, or tracker-ID
that lands in a commit or PR description ships to the world. The repo-root
[`CLAUDE.md`](../CLAUDE.md) "Redact private-project-identifying content" rule
defines what to keep out; `deny-private-project-refs.sh` is the mechanical
enforcement. For the high-level three-tier overview, see the
[README](../README.md#private-project-redaction).

## The three scans

The hook runs its content scans only in a repo that has opted in; see
[Opting in another repository](#opting-in-another-repository).

Each gated operation's scan target reaches beyond the content a reviewer
would think to check. For `git commit`, the target is the staged diff's
added lines plus the commit message (an inline `-m` value or a `-F`/`--file`
path's contents) and the invoking Bash command's own text — the message and
the command text only when the commit stages a change. For `gh pr create`/`gh pr edit`
and a mutating `gh api` call, the target is the command's own text plus any
referenced-file contents: `--body-file`/`--template` (or `-F`/`-T`) for
`gh pr`, `--input` or a `-f`/`-F key=@path` field value for `gh api`. For
`gh issue create`/`gh issue comment`/`gh issue edit`, the target is the
command's own text plus any `--body-file` (or `-F`) referenced-file
contents — the same extractor `gh pr` uses, since `gh issue` shares that
flag shape but has no `--template`/`-T` flag. Because the command's own
text is in scope, a `cd`-into-a-home-rooted-path prefix chained into the same
Bash call as the gated command self-matches the home-rooted-path detector
below even when the diff and message are clean — run the `cd` as its own
earlier call and issue the gated command alone.

`gh pr`/`gh issue` surface detection resolves positional words through gh's
own cobra-based subcommand grammar, so a flag interposed before the
subcommand cannot separate a surface word from it; see
`deny-private-project-refs.sh`'s own `fragment_gh_gated_surface` header
comment for that grammar's one residual rather than restating it here.

`deny-private-project-refs.sh` runs three scans, in order:

1. **Tracker-ID scan (always on in every gated repo, no setup).** Matches `[A-Z]{2,}-\d+` tokens
   not on the OSS allowlist. The allowlist also reserves two placeholder
   prefixes — `PROJ-` and `TICKET-` — so skill examples and commit messages can
   use a realistic-looking tracker shape (`PROJ-<digits>`, `TICKET-<digits>`)
   without obfuscating the digits to defeat the scan.
2. **Structural-shape scan (always on in every gated repo, no setup).** Five independent detectors
   for shapes that can identify a specific machine, person, or private
   project without naming it directly — see "The five structural detectors"
   below.
3. **Private-projects blocklist (opt-in).** Reads `<config-dir>/private-projects.md`
   at hook runtime when that file exists, else the same-named file in the
   default `~/.claude` directory. `<config-dir>` means `$CLAUDE_CONFIG_DIR`
   when set, else `~/.claude`.
   The scan blocks commits/PRs whose content contains any
   non-comment, non-blank line from the file as a case-insensitive whole-word
   match.

## The five structural detectors

Unlike the blocklist, these run in every gated repo — no `<config-dir>/private-projects.md`
setup required. Each is checked independently, in the table's order, so the
deny message names the first one that matches. Regexes live in `_lib.sh` as
`_LIB_IPV4_LITERAL_REGEX` and its four siblings, shared with any future
consumer that needs the same definitions.

| Detector | Catches | Does NOT catch |
|---|---|---|
| IPv4 literal | an RFC 1918 private-range (`10.0.0.0/8`, `172.16.0.0/12`, `192.168.0.0/16`) or RFC 1122 §3.2.1.3 loopback (`127.0.0.0/8`) address, zero-padded octets included | a public IPv4 address, or an IPv6 address |
| SSH key path reference | a path segment naming the SSH configuration directory, or a filename following the `id_<algorithm>` convention (rsa/dsa/ecdsa/ed25519) | a custom-named key file with no `id_<algorithm>` shape |
| Home-rooted path | a path rooted at `/Users/<username>/` or `/home/<username>/` | a relative or repo-rooted path |
| Long hex identifier | a 32+ character contiguous hex run, or a UUID-shaped four-hyphen-group hex sequence | a shorter hex run (e.g. a short git SHA) |
| Internal hostname | a hostname ending in `.internal`, `.corp`, `.local`, `.lan`, `.intranet`, or `.private` — for `.internal`/`.corp`/`.lan`/`.intranet`/`.private`, also an FQDN shape like `host[.]corp[.]example[.]com` where the TLD word is a subdomain label, not the string end | a hostname on any other TLD, or a filename convention like `settings.local.json` (only `.local`'s boundary excludes a following dot-segment — `.local` doubles as a common per-machine-override filename convention, e.g. `[.]env[.]local`, that the other five words don't) |

Every example above is deliberately non-matching — e.g. the `<username>`
placeholder uses `<`, which falls outside the detector's `[A-Za-z0-9_.-]`
charset — so committing this table doesn't trip its own detectors.

Slack channel names have no structural detector. Only the blocklist covers them, when `<config-dir>/private-projects.md` is populated.

List a channel without its leading `#`, because the hook skips blocklist lines starting with `#` as comments and matches each entry as a whole word. Coverage limits:

- A distinctive name is covered when listed as a bare word.
- A common-word name has no mechanical coverage, because listing it would match every ordinary mention.
- An underscore-joined or concatenated form needs its own entry (see the "Concatenated identifiers" bullet under the blocklist guidance below).

## Publishing a tooling measurement

This is the tier-3 companion to the two mechanical tiers above. It is
reviewer discipline, not a hook. A measurement's safety depends on
which corpus produced it, not what string it contains, and a hook
can't see that. The repo-root
[`CLAUDE.md`](../CLAUDE.md) "Also redact structural fingerprints and
provenance" rule states the bar this section gates.

### This repository, one account

A measurement of this repo's own tooling in use is publishable when it
is computed over this repository's own corpus on a single
`CLAUDE_CONFIG_DIR` account. Work on this repository holds no
private-engagement record, so a figure drawn from it carries no
engagement's fingerprint to redact. A command that selects that work by
directory path does not see which repository each turn worked on, so
it can admit another repository's work. Under `--this-repo` that includes
the over-inclusions listed in
`docs/transcript-analysis.md` § "Scoping to this repo: `--this-repo`",
so the premise holds only while none of them belongs to another
repository.

Scope it with a command that *refuses* a wider corpus, and cite that
command beside the figure. Avoiding a wider corpus by choosing flags
carefully is not the same thing: the refusal is what a reader can
re-run and check.

- `transcript-analysis.py cost --this-repo --summary` is the worked
  case. `--summary` requires `--this-repo`, refuses every other scope
  flag, resolves to the active config dir alone, and exits 2 if more
  than one root is ever in scope. It also reads sessions filed above
  the repository. Its figures can include another repository's context
  and work, as the `cwd` limits in the `pr-cost-section.sh`
  pre-clearance below describe.
- `pr-cost --record` refuses differently, to the same effect. It
  unions every declared root, then exits 2 rather than write or report
  a blended total when more than one resolves. `--all-accounts` opts
  into a per-account loop, whose output publishes nothing — see the
  next section. Read mode's listing, its per-skill round counts
  included, is not a publication instrument, because read mode prints
  every repository's rows in the ledger.
- `transcript-analysis.py period-cost` reads one account only, but its
  output is never publishable. It covers every repository that account
  worked in, so every figure is per-account and per-project, even on this
  repository's own account. It is built for private delivery to the owner
  of the projects that account works on.
- `transcript-analysis.py review-cost-by-size --this-repo` is not a
  publication instrument.
  - Route a figure from it to "The owner can authorize one figure, case
    by case" below.
  - A proposal for a default-mode figure quotes the report's
    scope-unverified notice.
  - A proposal for a default-mode figure states that the output cannot
    show whether a round came from another repository.
  - A proposal for a default-mode figure states which checkout's
    `origin` the command ran from, because the report cannot identify
    its repository itself.
  - Its `--all-accounts` output is never proposed for publication — see
    the next section.
  - The reason: it selects ledger rows by this checkout's origin
    repository, applies no filter on the capture scope a row records,
    and refuses no wider project-directory scope
    for the reads behind its rows.
- `transcript-analysis.py read-cost --this-repo`, run from this
  repository's checkout, refuses `--projects` and a top-level
  `--config-dir` and reads the active config directory alone, without
  consulting `~/.claude/transcript-config-dirs`. It prints aggregates
  only. A new figure from it still takes the check under "New figures
  against the grandfathered set" below.
- `transcript-analysis.py reviewer-reads --this-repo`, run from this
  repository's checkout with an explicit `--since` and `--until`,
  refuses `--projects` and a top-level `--config-dir` and reads the
  active config directory alone, without consulting
  `~/.claude/transcript-config-dirs`. It prints aggregates only.
  - Its ledger section opens only regular files in
    `<config-dir>/review-narrative-ledger/` named for one of this
    checkout's worktree paths, by a point-in-time `lstat` that refuses
    a symlink or named pipe unopened but detects neither a hard link
    nor a swap between the check and the open.
  - Both halves of its scope rest on path identity, not repository
    identity. It does not exclude a live worktree path of this
    checkout that another repository's checkout occupied earlier (that
    checkout's sessions and ledger files then match as this
    repository's), ledger rows appended from this checkout about work
    elsewhere, a checkout of any
    repository whose path maps to the same project-directory slug as one
    of this checkout's worktrees, or a subagent file under an in-scope
    session, whatever repository the subagent worked in.
  - A new figure from it still takes the check under "New figures
    against the grandfathered set" below.
- `transcript-analysis.py skill-reinjection --this-repo`, run from this
  repository's checkout, refuses `--projects` and a top-level
  `--config-dir` and reads the active config directory alone, without
  consulting `~/.claude/transcript-config-dirs`. It prints aggregates
  only, and names a skill only when this repository tracks it.
  - Beside any figure, cite:
    - the command;
    - the printed first and last compaction dates;
    - the parsed `origin` owner/name, never a raw remote URL, of both
      the working directory and the checkout whose
      `transcript-analysis.py` ran.

    Both must be this repository (see `docs/transcript-analysis.md` § "skill-reinjection").
    The report cannot identify its repository.
  - A run that reports `sessions=0` is no measurement.
  - Publish a skill name only if it is on `origin`'s default branch, and
    the cut-length range only if every named skill with `truncated`
    above 0 is.
  - Its scope rests on path identity, so its figures can include another
    repository's work and another account's sessions.
  - A new figure from it still takes the check under "New figures
    against the grandfathered set" below.
- A subcommand with no scope refusal of its own is not a publication
  instrument. Route it through the next section instead.

`pr-cost-section.sh` is a standing pre-cleared instance of this bar,
not a per-publication judgment call. Gated by the opt-in
`<config-dir>/pr-cost-disclosure` sentinel, off by default so a fork
contributor publishes nothing until they enable it. It embeds two
scope-fixed-by-construction blocks in every merged PR's body: a dollar
total from `cost --this-repo --branches <branch> --summary`. The other
is a review-round/subagent-spawn count from `cost-counts --this-repo
--branches <branch>`, which always resolves to a single hardcoded root
regardless of any flag. Neither call can be pointed at a wider corpus,
so there is nothing for a reviewer to approve per PR — the review
question is answered once, here, rather than re-litigated on every
merge. The dollar block's `Scope:` caption echoes the branch name the
wrapper passes; the `--branches` echo note in `docs/transcript-analysis.md`
lists what that echo can carry.

The dollar block can also print either of two fixed lines, and neither
names a branch or a count:

- `NO PRICED TURNS`, when it prices no turn and the `--branches` filter
  left turns out.
  It tells a reader that the scanned sessions hold turns outside the filter.
  It also says that a zero review-round or subagent-spawn count does not
  show that none ran.
- `TURNS ON NO BRANCH`, when a session counted in its totals also has turns
  tagged `HEAD` that the "Detached-`HEAD` attribution" block of
  `docs/transcript-analysis.md` leaves on no branch.
  It tells a reader that such a session exists.

The pre-clearance
covers the wrapper path only, and a change to what the block prints
reopens this bar. A diff that widens either call's scope, or weakens a
refusal a publication instrument depends on, is a P1 finding.

Both calls also read the active account's branch-records archive, only
under the project slugs that `--this-repo` admits, which include removed
worktrees' (see `docs/transcript-analysis.md` § "Archived transcripts" and
the over-inclusions it lists). That corpus is the
same account's own, and this pre-clearance covers it.
Nothing prunes the archive (see `docs/agent-branch-records.md` § "Known limits"),
so the block can count a session of any age filed under one of those slugs.
That covers a worktree re-created at its old path.
The match is by slug, not by repository, so it also covers another checkout
whose path maps to the same slug.
That checkout may once have used the same path, or use a path that differs
only in a character the slug replaces, as `a.b` and `a-b` do
(`scope._path_to_project_slug`).
The `cost` call's "Transcript files scanned" cell, and its "Of those,
unreadable" cell when that prints, count every live session file under those
slugs and every archived session that no opened live copy shadows, with no
branch or age filter.
The block's other figures count only records attributed to the PR's branch.
Sessions filed under those slugs, live or archived, are read whole, with a
`cwd` test on one kind of record only, a main-thread record tagged `HEAD`.
Every other record counts even when `cwd` is outside every one of these
worktrees, a dispatched subagent's included.
A session started above the repository is assumed to be filed under a
worktree's slug while it is inside that worktree (see
`docs/transcript-analysis.md` § "Terms"), so it too is read whole.

Both calls also read the active account's live project directories named for
an ancestor directory of those worktrees, which hold the sessions filed
above the repository.
This pre-clearance covers them.
The calls parse every transcript there, but count a record, main thread or
subagent, only when its `cwd` is at or under one of those worktrees.
The `cost` call's files-scanned cell adds each session there that keeps at
least one record.
The `cwd` test reads a record's directory, not the repository the record
worked on, so it does not exclude:

- A session that works across several repositories carries context from one
  into the next, so this repository's token counts and dollars can include
  context loaded from another.
- Work on another repository done while `cwd` stays inside one of those
  worktrees counts in full: its turns, tokens, dollars, review rounds and
  subagent spawns.
  That covers work reached by absolute path, by `git -C`, or through a
  dispatched subagent.
- Another repository checked out inside one of those worktrees counts,
  because the test is by path.
- Another repository's checkout counts if it occupied a listed worktree
  path before this worktree did.
  So does one that reuses a deleted worktree's path while
  `git worktree list` still lists it.

Both calls apply the "Detached-`HEAD` attribution" block of
`docs/transcript-analysis.md`, which counts some `HEAD`-tagged records
toward the PR's branch.
This `HEAD` rule changes which records the calls count and not which sessions
they parse.
This pre-clearance covers what it counts:

- A main-thread `HEAD` turn that the `HEAD` rule places on the branch, in either
  of its two ways, only when its `cwd` is at or under a listed worktree, the
  main checkout included. It adds to the dollars, tokens, models, turn and
  session counts, review rounds and subagent spawns.
- A subagent record written while such a turn is the latest main-thread turn
  among the records the call keeps. The match is by time, so a background
  subagent started during an uncounted turn can be counted.
  - In a session read whole, the call keeps every main-thread turn, and no test
    covers a subagent's `cwd`, so that subagent can have worked in another
    repository. The listed-worktree test in the first bullet covers main-thread
    `HEAD` turns only.
  - In a session filed above the repository, the call keeps only records whose
    `cwd` is at or under a listed worktree, a subagent's included. A subagent
    record can therefore count even when the latest main-thread turn before it
    ran outside those worktrees.
- The `TURNS ON NO BRANCH` line above, which names no branch and no count.

Under `.claude/worktrees/`, a `HEAD` turn counts in the branch's own worktree.
Below, "first recorded" means first recorded in the turn's own session, so a
worktree left out in one session can count in another.
The branch's own worktree is one of these:

- The worktree where the branch was first recorded. A subfolder beside the one
  where it was first recorded is left out.
- The folder `.claude/worktrees/<branch>`, when the branch was first recorded in
  the main checkout. Turns there count whenever in the session they ran, before
  the branch was checked out there included.

A `HEAD` turn stays uncounted in these cases:

- It ran outside every listed worktree (the main checkout is one), in another
  repository or in a parent directory.
- It ran in any other worktree under `.claude/worktrees/`, except one nested
  with a directory that counts, as below. That includes two that can hold the
  branch:
  - A worktree of a branch first recorded in the main checkout, in a folder that
    is not named for it.
  - A second worktree of a branch first recorded in another worktree under
    `.claude/worktrees/`, or in a linked worktree outside the main checkout,
    whatever its folder is named.
- Its session's main thread recorded a second branch, in this repository or
  another, and the PR's branch is not recorded both just before and just after
  the turn in the turn's own directory. `main`, `master`, `develop` and a
  `worktree-agent-*` name are never that second branch. "Just before" and "just
  after" mean the nearest records in that directory that name a branch. The two
  can be any time apart, and work in other directories between them, another
  repository's included, does not stop the turn from counting.

Some `HEAD` work that was not for the PR's branch is counted with no warning:

- Work on another branch whose name the session never recorded, or on `main`,
  `master` or `develop` even when it did, when the `HEAD` rule places it on the
  PR's branch in one of these places:
  - the main checkout;
  - the worktree where the branch was first recorded;
  - the folder `.claude/worktrees/<branch>`, when the branch was first recorded
    in the main checkout. That includes a detached look at another ref there,
    and work done while the folder held something else;
  - another worktree inside the main checkout but outside `.claude/worktrees/`.
- Work in another worktree whose directory is in one of these places, a further
  `.claude/worktrees/` inside them excepted:
  - below the folder `.claude/worktrees/<branch>`, when the branch was first
    recorded in the main checkout;
  - below the directory under `.claude/worktrees/` where the branch was first
    recorded;
  - holding that directory, under the same `.claude/worktrees/`.
- Work on any other ref, a branch the session recorded elsewhere included, when
  it passes the `HEAD` rule's directory test. In a session whose main thread
  recorded a second branch, the work must also sit between two stretches of the
  PR's branch in the same directory.

The limits of the `cwd` test above apply to these turns too.

`claude/.claude/scripts/tests/test_transcript_analysis_pr_cost_block_corpus.py`
pins the sessions the two calls parse, so a change that lets either call
parse an unrelated slug's or another account's sessions, live or
archived, fails that test.
It also pins that an ancestor directory's sessions count only their in-repo
records.
Such a change still reopens this bar, as the `pr-cost-section.sh` paragraph
above says.
The test does not pin the files-scanned count for the worktree slugs, because
the probe behind that count opens files without parsing them.
Near-miss slugs, such as the main slug plus a suffix, are pinned by the
matcher's own test table in `test_transcript_scope_worktree_admission.py`.

Within that scope nothing further is withheld, with one exception. The
permission in this section does not cover a per-day series, a `--since`
window figure or a before/after split from `cost` or `cost-counts`,
because those two commands also read sessions filed above the
repository, which can span several repositories. A calendar figure from
`reviewer-reads` or `skill-reinjection` stays covered, with the path
limits their bullets above state. Otherwise a total, a rate, a median,
a share, a pool size, a per-day series and a before/after split at any
pivot are all publishable. This repository's own commit and PR history
is already public, so neither a calendar axis nor a volume count over
its own work discloses anything the repository does not already
disclose, and the dollars are the owner's own spend.

Doubt about whether a given repository or account genuinely carries no
private-engagement record goes to the owner. Doubt is never a reason
to publish anyway.

### A wider corpus goes to the owner, never into a public artifact

Machine-wide, multi-account, and cross-machine questions are worth
asking. They are not worth publishing. Measure them with the same
tools at their wider scope — `cost` without `--summary` (add
`--share-only` to keep raw absolutes out of the agent's context),
`pr-cost --all-accounts`, any narrowed `transcript-analysis` command
under `--all-accounts`, or under `--this-repo` over more than one
declared root (the list is in `docs/transcript-analysis.md` under
"Corpus scope: the declared-roots file"), or any other subcommand at
its default machine-wide scope. `--this-repo` together with a single
top-level `--config-dir` reads one account, but no narrowed run is a
publication instrument, that one included.
Report the figures to the owner in session or through another
non-public channel.

Publish nothing computed from such a read: no total, no rate, no
share, no count, no bounded range, in any artifact — commit message,
PR body, issue, decision record, case study, or illustrative example.
A public artifact may record that the read happened and what it
decided: which lever was adopted or declined, and which way the
reading pointed. It names no figure from it. The withholding sites in
`docs/cost-levers-considered.md` and `docs/design-decisions/` are the
worked shape. Two sections below make exceptions to this bar: the next one, figure by figure, and "Pooled review-ledger ratios", for one class of ratio.

### The owner can authorize one figure, case by case

The bar above holds by default: a wider read stays with the owner
and publishes nothing. The owner can release it for one specific
figure. Propose the figure, the exact command that produced it, and
the artifact it would appear in. Publish only after an explicit,
in-session yes. Cite that authorization beside the figure, naming
what was proposed and the timestamp of the yes. A bare claim that
approval occurred, with nothing to check it against, is not a
citation. A recalled yes from another transcript or artifact does
not count; only a live answer in the current session does. This
matches the standard set by "New figures against the grandfathered
set" below. The command is cited so a reader can re-run the
measurement. Unlike the single-account case above, authorization
guarantees nothing about scope by itself; it is the whole control.
That is why it is granted per figure and left as a citable trace.
The mechanical backstop is this repository's own human-only merge
gate: the owner reviews every PR before it merges and can catch a
citation for a yes that was never given.

`review-round-cost --pooled` prints a publication pointer and refusals; it checks no authorization. `docs/transcript-analysis.md` § "review-round-cost" holds its refusal list, withholding floors, and sample output.

An authorization covers the figure, the command, and the artifact it
named. The following each count as a fresh ask:

- a second figure
- the same figure published a second time in a different artifact
- a re-run of the same figure over a grown corpus

Cite each authorized figure on its own — one citation spanning
several figures does not establish that each was individually
proposed and approved.

A report printed by one command invocation, shown to the owner as a
whole and approved together, is not "several figures" in this rule's
sense. Every value the report contains shares the same proposal and
the same yes. Cite the whole report's approval once, beside the
artifact that reproduces it, rather than restating each contained
figure as its own ask. That one citation must still enumerate every
figure category the report contains. It must also name any category
the report printed but withheld rather than approved (e.g. a
per-account breakdown). Enumerating keeps the check each figure still
needs against the bars below from silently dropping out just
because the ask was made once — see
[`docs/case-studies/rearm-spacing-deep-tail.md`](case-studies/rearm-spacing-deep-tail.md)'s
own citation for the pattern.

Before citing an authorized figure, check
whether it composes with an already-published rate or count to
reconstruct a calendar-time series or narrow a boundary. That
comparison source can be the grandfathered set below or an earlier
authorization under this section. If it composes, name that
composition in the proposal. "New figures against the grandfathered
set" below is the mechanical half of that check. It does not, on its
own, cover composition against a prior authorization.

An authorization releases the corpus-scope bar and nothing else. Five
things stay barred alongside it:

- A figure carrying a per-project, per-account, or per-engagement
  dimension — barred absolutely by the repo-root `CLAUDE.md`, since
  this section only relaxes scope, not dimension.
- A count of accounts or declared config-dir roots — see "Account
  cardinality" below.
- `--share-only` output — it keeps a wider read's absolutes out of
  the agent's context, not a publication instrument.
- A figure with its own calendar-time axis (per-week, per-month, or a
  two-point before/after split) drawn from a wider corpus — barred
  even as a single authorized figure, since no split mechanism
  exists here to sanction one.
- `review-round-cost --pooled --show-withheld` output. It shows
  whoever runs it a figure the dominance-precision floor withholds from a
  plain `--pooled` run. It is barred outright and is never a candidate
  for owner authorization. A floor breach means the figure is
  functionally a single-account disclosure
  (`docs/transcript-analysis.md` § "review-round-cost").

### Own-history counts were never inside this class

The test is the scope's content, not the account or machine count, and
not the quantity's type. Two classes fall outside the wider-corpus bar
rather than being exceptions to it:

- A count whose scope holds no private-engagement record anywhere —
  this repo's own history, or the owner's other personal, non-client
  repositories. Examples: branch, PR, review-finding, hook-denial, and
  log-line counts. This holds however many accounts or machines the
  scope unions, for a count with no per-account or per-machine
  decomposition: unioning more roots discloses more of the same thing,
  not a new one.
- It does not extend to a `transcript-analysis.py` Cost, Duration, or
  activity measurement — tool calls, sessions, dispatches, dollars, or
  wall-clock — at a scope wider than the bar above. Those read
  whatever private work the roots in scope contain, which is what the
  bar keeps out of a published figure.

This exemption covers what a figure is, not what it combines with —
see "New figures against the grandfathered set" below for the
composition check every new figure clears, own-history or not.

### Pooled review-ledger ratios

A ratio read from the review ledger's whole directory is a standing exception to the corpus-scope bar above: it needs no per-figure authorization. Every other bar in this document still applies to it, including the dimension bar, the calendar-time axis bar and "Account cardinality".

The exception covers:

- a share of findings, rounds or reviews read from ledger rows, a review being the rounds of one ledger file;
- a labeler-agreement statistic;
- a split of either by review length, class or labeler.

It does not cover:

- any `transcript-analysis.py`, `--share-only` or `review-round-cost --pooled` output;
- a ratio of dollars or tokens;
- a ratio of rounds that overlaps a grandfathered share, which takes the check in "New figures against the grandfathered set".

The owner accepted what such a ratio can reveal about the size of the account's review work.

Publish a share as a whole percent. Publish agreement as a whole percent or a coefficient at two decimals. Name the corpus as the unfiltered ledger directory, and the run date, in the artifact's scope paragraph and under every table of such ratios. A published ratio stands as published; the next measurement goes to the owner privately.

Before publishing, have the script that computes a ratio check that no one ledger file supplies more than half of the ratio's denominator, per stratum when the ratio is split. Withhold the ratio if one does. The artifact's Sources must record that this check ran and passed.

Five things stay out of the artifact, whatever the ratio:

- a count or a denominator from the pooled read;
- a project, account, or engagement name, or a split by any of them;
- finding text, a quoted rationale, or a file name from the read;
- the account cardinality barred below;
- a second run of a ratio the repository already published, or two runs side by side, in a later artifact. A before/after split stays barred under the calendar-time bullet in the list under "The owner can authorize one figure, case by case".

### Scrubbed fixtures derived from private material

A test or eval fixture may carry a real finding from private material, scrubbed to the limits below. A scrubbed finding keeps the weight of the real example. This section accepts the risk that costs: a free-text finding can leak through its meaning, and no check proves a scrub complete.

`check_description_provenance` in `evals/review_bench/defects.py` documents the same limit for a phrase-reuse check. The controls below therefore rest on the owner reading each record, not on a tool.

A finding here means a reviewer's recorded finding on a diff. A log line, transcript snippet, or schema is not one.

Keep the unscrubbed findings and their labels in `~/.local/share/review-bench-data/`, as `.claude/rules/local-bench-data.md` describes, outside every checkout and worktree.

A fixture record may carry:

- the label a person gave the finding, from the fixed label set the test defines;
- a record ID, an opaque random string generated fresh and shorter than 32 characters;
- a defect class, which is a reviewer lens name from `KNOWN_LENSES` in `evals/review_bench/defects.py`;
- the finding's description and code excerpt, scrubbed as below.

Scrub a record this way:

- Replace every project, organization, person and product name, path, file name, identifier (function, table, column, route, environment variable, error code), tracker ID, URL, and plan-internal label with a neutral placeholder. Choose placeholders fresh per record, so no two records share one. A placeholder is unrelated to the token it replaces in meaning, spelling, length and casing, and is chosen without reference to it.
- Replace or remove by default every string literal, comment, log and error message text, configuration key, numeric business constant, vendor and dependency name and version, date, and email or host string.
- Generalize structure that identifies a project on its own, such as a directory layout, a schema shape, an error-code namespace, or the product's domain vocabulary. Keep only what the defect needs.
- Replace or remove line numbers, hunk headers, offsets, and commit or blob SHAs.
- Carry nothing computed from the source: no ID, date, timestamp, labeler, ordinal, hash, or source order. Generate IDs fresh and shuffle the set independently of the source.

Drop a finding outright, never scrub it, in two cases:

- It accurately describes an exploitable security weakness in a private product, whatever its label. Authentication, authorization, injection, cryptography, secret handling, rate-limiting, timing, and data exposure are examples, not a closed list.
- Scrubbing leaves nothing of the defect, because it makes sense only against the project's own design.

The fixture set is a curated sample, not a measurement of the source:

- Fix each cell's target count, one cell per class and label pair, from the test's need before reading the source. Never revise a target after reading it.
- Omit a cell that cannot reach its target, whole, instead of publishing it short.
- Targets live only in the test, never in a plan or other text. A test's own fixed targets are the only counts the set may state. Any count presented as read from the source is a barred figure under "The owner can authorize one figure, case by case" and "Pooled review-ledger ratios".
- Do not choose records in proportion to the source.
- No public artifact states how many findings were dropped, why, or which cell fell short, including the fixture file, a commit message and a PR body. The owner's ask does not state them either.
- Report drops to the owner in a separate in-session message.
- The test's cell list names only the cells the set holds. An absent cell is still observable against the closed label and class sets, which bounds the source weakly, and this section accepts that.

Complete steps 1 to 4 before the first push of the set. Make no commit holding any byte of the set before the owner's yes at step 3. A push carries every earlier commit.

1. Scan the fixture file directly.
   - Fail a record on any identifier-shaped token, path, or hex or numeric run it shares with its source finding, unless the token is on a fixed common-word list of the text's natural language. Fix that list before reading the source, and never add a token to it for a record.
   - A failure means re-scrub and re-run.
   - Run the scan only after the blocklist file the commit-time hook reads for the committing account names the source project. The owner adds the name, because an agent must not edit that file.
   - Do not place a fixture under a path the commit-time redaction hooks exclude, such as `claude/.claude/hooks/tests/`.
   - The scan and its token lists are not committed.
   - The scan is a best-effort aid, not a control. It does not see a paraphrase or a synonym, so it does not replace step 2.
2. The owner reads each scrubbed record alone and drops it on any doubt that someone who knows the private project would recognize it. An agent cannot make that call, because only the owner knows the project.
3. Show the owner the whole set as the raw file bytes the digest below covers, every record in full with its label and class.
   - Ask whether the set together identifies the project, and whether the owner has authority to publish derived excerpts of that engagement's material.
   - A set draws on exactly one engagement. The owner confirms for that engagement that the set does not identify the project, and that no record accurately describes an exploitable security weakness in a private product, fixed or not.
   - Get an explicit in-session yes, as "The owner can authorize one figure, case by case" describes.
   - The yes quotes a SHA-256 digest over the set's files concatenated byte for byte in path order, computed at ask time over uncommitted files. Write the digest as four groups of 16 hex digits separated by spaces, in the yes, the PR body and the test, so the commit-time scan for long hex runs accepts it.
   - Any change to any record, including an edit, a relabel, or an added record, is a fresh ask.
   - Cite the yes in the PR body by its timestamp and digest only. That text, and every other public text that mentions the set (commit message, branch name, PR title, plan file, test names and comments, docs, fixture paths), carries no name, domain, period, size or stack of the engagement.
   - The merge reviewer compares the digest quoted in the owner's yes, the one cited in the PR body, and the one the test pins.
   - For a fork contributor's own engagement, the contributor is the owner here, and the upstream owner is shown nothing.
4. Commit a test that loads the set and rejects each of the following:
   - a field outside the carry list;
   - a label outside the test's label set;
   - a class outside `KNOWN_LENSES`;
   - an ID that is not a string shorter than 32 characters;
   - a digest that differs from the approved one;
   - a fixture path under a path the commit-time redaction hooks exclude, such as `claude/.claude/hooks/tests/`;
   - any file in the fixture directory outside the approved set.

### Account cardinality

How many accounts or declared config-dir roots exist is never
published as a digit or a bounded range, at any pooling breadth. An
account can correspond to a single private engagement, so its
cardinality is the per-account dimension the repo-root `CLAUDE.md`
bars absolutely. `docs/transcript-analysis.md`'s sample outputs elide
the root count for this reason.

How many machines exist may be stated as a digit. A machine is the
operator's own hardware and partitions no engagement. This repository
states its own machine count in ordinary prose. Doubt about whether an
operator's own machine boundary correlates with an engagement boundary
— as it could for a fork contributor running client-dedicated hardware
— goes to that operator, the same as every other content-purity
judgment call in this section.

### New figures against the grandfathered set

Figures published before this bar stay published (see "Remediation"
below). A new figure — own-history, drawn from this repository on one
account, a pooled review-ledger ratio, or an owner-authorized
wider-corpus figure — can still newly
disclose something private if it lets a reader subtract it from one of
those down to its non-this-repo remainder. Before publishing, check
the new figure against Remediation's named list. If it could narrow
one of those figures' residual, tell the owner what the combination
would newly disclose and ask in session; an uncited in-session answer
settles it.

This check runs once per new figure, forward from here. It does not
require re-auditing the grandfathered set against this repository's
own accumulating totals — the owner has weighed that once (see
"Remediation") and it is not re-litigated per publication.

### Remediation

Content published before this bar took effect stays as published. The
grandfathered set, computed over a machine-wide, multi-account corpus,
predates this section's current single-account bar:

- `docs/case-studies/handoff-threshold-impact.md`, entirely
- `docs/case-studies/handoff-hard-block-position.md`, entirely
- `docs/case-studies/cold-cache-attribution.md`, entirely
- `docs/case-studies/check-runner.md`'s Retirement section, entirely —
  its 649-session corpus window, byte-size distribution, dispatch
  count, and percentage breakdown all derive from the same pooled
  measurement
- `docs/case-studies/check-runner.md`'s "Re-grounding: verdict quality,
  not context cost" section, for its "median of roughly 100 tokens"
  inline-test-run figure, drawn from an unscoped local-transcript-corpus
  measurement
- `docs/case-studies/worktree-enforcement.md`'s "The general
  philosophy" section, for its 785-session/387-denial/243-session
  `review-trace` corpus measurement
- `docs/cost-levers-considered.md`'s machine-wide pooled review-round
  share and machine-wide rows
- `docs/case-studies.md`'s index blurbs
- `docs/case-studies/effort-estimation-review-surface.md`,
  `hashline-edit-format.md`, `targeted-read-discipline.md`,
  `delegate-instrument-authoring.md`, `plan-mode-model-resolution.md`,
  `opus-frontload-review-rounds.md`, `markdown-context-ingestion.md`,
  and `review-vs-babysitting.md`

The bar above governs what ships next, not what already shipped:
rewriting a published figure is not a retraction once a public repo's
history can be cloned, forked, or cached — it only adds a second
version.

Whether this repository's own now-accumulating single-account totals
(`pr-cost-section.sh`'s per-PR figures) already compose against this
grandfathered set closely enough to matter is the owner's call, made
once here: no further action. The grandfathered figures predate this
bar and their relevance decays as the corpus ages; this is not
re-audited per PR.

A wrongly-scoped figure discovered already published is the owner's
call, not the agent's. Stop and report what was published and where —
do not rewrite history yourself, even if told to.

## Account and seat ownership

Never write whether a private project or a personal account runs or
pays for something. Name an account or seat by its role instead, such
as "the Cursor seat the run uses" or "the Claude account the session
runs under". Word the option labels you write the same way, since a
selected label is quoted verbatim. The owner's own spend on this
repository's work, as "This repository, one account" above states it,
is outside this rule.

## Why the blocklist can't be armed by default

The blocklist *mechanism* is complete and correct; what's missing by default
is data only the user can supply, so `install.sh`'s
`check_private_projects_file` prints a TIP pointing at this doc rather than
populating `<config-dir>/private-projects.md` itself. Four mechanical
alternatives were considered and rejected, each for reducing to the same
missing-data problem or making a security-relevant choice without user
review:

1. **Widen the always-on structural detectors** — the five above cover the
   shapes matchable at a tolerable false-positive rate. Others, such as a
   hash-prefixed word, need a name list (the blocklist) or deny ordinary PR
   prose constantly.
2. **Auto-derive a starter blocklist** from SSH config hosts, sibling repo
   names, or shell history — always incomplete, and arms a security-relevant
   list without user review.
3. **Force population at install time** — `install.sh` has no way to know a
   user's private projects, so a forced placeholder only reproduces the
   empty-file state the TIP already reports.
4. **Escalate the install-time nudge** — raises the odds the user arms the
   tier themselves, but doesn't arm anything by default on its own.

No mechanical fix closes this without user-specific data, so the tier stays
opt-in: reachable only through the setup below, never through a hook change.

## Opt-in: enable the blocklist

`install-dev.sh` refuses to run until this file exists (a comment-only file
is enough), so contributor setup enforces the opt-in rather than leaving it
silently skippable.

```bash
# Create the file with a header pointing at this doc for usage
# rules (the hook ignores `#` lines, so the header doesn't affect
# matching):
cat > "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/private-projects.md" <<'EOF'
# Project names blocked only where claude-config's redaction hook runs,
# and only on the surfaces it scans.
# Match semantics + limits +
# what to put in this file: see docs/private-project-redaction.md in the
# claude-config repo.

EOF

# Append your project names, one per line:
echo "Acme Corp" >> "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/private-projects.md"
echo "Project Bluebird" >> "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/private-projects.md"
```

## File format

- One project name per line.
- Lines starting with `#` are comments; ignored.
- Blank lines ignored.
- Leading and trailing whitespace stripped.
- Names can contain spaces.
- Match is case-insensitive whole-word literal. No regex. No globs.

## What to put in the file (and what NOT to)

The match is **case-insensitive whole-word**, which is narrower than substring
match — `AcmeCorp` matches `AcmeCorp`, `acmecorp`, `ACMECORP` (any casing as a
standalone word), but NOT `AcmeCorpService` (concatenated — `S` is a word
character so the boundary fails), and NOT `acme` inside `acmebrand` (substring
within a word).

**Worked example.** Suppose your private project is `AcmeCorporation` with
tracker prefix `ACME`:

✅ **Add `AcmeCorporation`** — catches the project name as a standalone word in
commits, PR bodies, or added diff lines. Case variants (`acmecorporation`,
`ACMECORPORATION`) match too — you don't need separate entries.

❌ **Don't add `ACME` alone** — the tracker-ID regex already catches
`ACME-<digits>` patterns automatically; bare `ACME` adds nothing the regex
doesn't already cover, while introducing a small false-positive surface for
legitimate standalone uses of the word.

✅ **Do add the bare prefix when it equals an allowlisted one** — the tracker-ID
tier drops any token whose prefix is in the hook's `OSS_ALLOWLIST` (the
`OSS_ALLOWLIST` value in the hook is the authoritative list), so for a project
key such as `UTC` the blocklist is the only backstop. Enter the bare word,
because a trailing hyphen (`UTC-`) never matches `UTC-<digits>` under
whole-word matching. The bare entry also denies every standalone use of the
word, including legitimate ones like a UTC offset written with a hyphen. This
advice applies only to allowlisted prefixes that are rare in ordinary prose.
Under whole-word matching, a bare entry for a short or common prefix such as
`MD`, `GH`, or `BUG` would match ordinary text (`.md` paths, the word `bug`,
`gh` commands) and over-deny widely, so do not add those. For such a key, rely
on reviewer discipline instead of mechanical match.

❌ **Avoid very short or common-word codenames as bare entries.** Whole-word
matching shrinks the false-positive surface compared to substring match, but a
3-letter codename like `ART` would still match commits mentioning the word
`art` or `ART` standalone (`ART department review`, `the art of war`). If your
codename is a common standalone word, use a multi-word form (`ART pipeline`
instead of `ART` alone) — the longer phrase is more selective — or rely on
reviewer discipline instead of mechanical match.

❌ **Don't add a word that is part of your home-directory username.** Every
non-word character except an underscore is a word boundary, including a hyphen
and a dot. An entry equal to one word of a username split by such a character
therefore matches that username everywhere it appears. The structural scan
already denies home-rooted paths. The additional denials land on remote URLs,
handles, and author lines naming `<username>`.

**Rule of thumb:**

- **Tracker prefixes** (`[A-Z]{2,}` + dash + digits): trust the tracker-ID
  regex; don't blocklist the bare prefix. Exception: a prefix that equals an
  `OSS_ALLOWLIST` entry bypasses that tier, so for prefixes rare in ordinary
  prose, blocklist the bare word (see the worked example above for the limits).
- **Distinctive project names** (full names, codenames ≥ 5 chars and not common
  English words): blocklist them. Whole-word + case-insensitive handles casing
  variants automatically.
- **Concatenated identifiers** (`AcmeCorpService`, `acmecorp_client`,
  `acme-corp-api`): NOT caught by whole-word match against `AcmeCorp`. If a
  project name commonly appears concatenated AND the concatenated form is
  sensitive to leak, add the concatenated form as its own entry.

## Why user-local, not committed

A committed list of private-project names in this public repo would itself be
the leak — it would hardcode in cleartext the exact strings the rule prevents
from shipping. The file lives at `<config-dir>/private-projects.md` directly,
**not** inside `claude-config/claude/.claude/` (which `stow` symlinks into
`$HOME/`). Creating it in the wrong place risks accidental commit; the
repo-root `.gitignore` has a belt-and-suspenders entry for
`claude/.claude/private-projects.md` as a safety net.

## What the deny message reports

When the blocklist or tracker-ID scan blocks a commit or PR, the deny
message names each matched blocklist entry or tracker-ID token. A blocklist
deny also quotes the offending line(s) from the gated content, which lets the
agent fix the match in one pass instead of bisecting the diff. A blocklist entry can reach
the session through this echo even when the session never read the matched
content; the hook header's Known-gaps bullet on the blocklist echo states the
scope.

Structural-scan denials name only the detector label, not the matched text,
because a structural match (e.g. a hex ID or hostname) can itself be
sensitive and echoing it would leak it into the session transcript.

## Performance

Measured per-fire wall-clock cost of the full hook (tracker-ID scan, the
structural detectors, private-projects blocklist scan) against a
`gh api -X POST ... -F body=@<file>` call with a representative body file,
run directly against `deny-private-project-refs.sh` with a synthetic
`tool_input` payload on stdin, 5 runs at each size on a loaded development
machine (other concurrent sessions were running on the same machine at
measurement time, which the wide ranges below partly reflect):

| Body size | Median | Range observed |
|---|---|---|
| 5 KB | 640ms | 563–751ms |
| 50 KB | 697ms | 562–1,312ms |
| 500 KB | 894ms | 837–1,017ms |

The table was measured when the hook ran six structural detectors and scanned one copy of the input. The hook now scans the raw input plus a quote-stripped copy, and the fast-path pattern has lost one alternative, so absolute figures are approximate.

This still exceeds this repo's stated hook performance budget (<100ms per
fire). The five structural detectors run as one combined-pattern fast-path
spawn. The hook falls through to the per-detector loop only when the fast path
matches. On content that matches no detector, a here-string bash materializes
to a temp file before exec once per fire instead of up to five times. The fast
path itself, plus the pre-existing tracker-ID and blocklist scans' own
subprocess calls, remain unchanged. Subprocess-spawn overhead still dominates
over byte-scanning cost, which is why cost still does not scale cleanly with
body size. At commit/PR-authoring time (a human-interactive action, not a hot
path), this is tolerable in absolute terms but is still a measured budget
overrun, not a clean pass — a future revision that needs more headroom should look at
collapsing the remaining tracker-ID and blocklist `grep` spawns into the same
fast-path treatment. An unbroken run of letters, digits, `.` and `-` makes the
combined pattern scan super-linearly, well beyond the figures above (see the
Known-gaps comment in `claude/.claude/hooks/deny-private-project-refs.sh`,
GH-1371).

## Opting in another repository

In a repo without `.claude/private-projects-optin` at its toplevel, the content
scans are silent. claude-config commits the marker itself. Committing it in
another repo runs the whole hook there: all three scans, with no per-scan
switch. The gate keys on the hook process's working directory (the session's
cwd when the command starts) and on the marker in that directory's checked-out
tree, so an in-command `cd`, `git -C` or `-R`/`--repo` does not change which
repo is gated.

**What denies there.**

- Any off-allowlist tracker-ID token, including the repo's own, in an added
  diff line, in PR/issue text, or in a commit message whose commit stages a
  change. The scan covers the text typed into the gated command, so a
  tracker-shaped branch name or path typed there denies too, and dropping it
  from the command is the only remedy. This scan does not deny a repo whose
  own tracker key equals an `OSS_ALLOWLIST` prefix. A bare-word blocklist entry
  backstops that key only for a prefix the worked example in
  [What to put in the file (and what NOT to)](#what-to-put-in-the-file-and-what-not-to)
  allows. For any other allowlisted prefix, no mechanical control remains, and
  reviewer discipline is the only control.
- Every structural detector over added diff lines and command text. Long-hex
  hits include SHA-pinned workflow actions, image digests, lockfile hashes,
  full commit SHAs quoted in a PR body, and UUID fixtures. See
  [The five structural detectors](#the-five-structural-detectors).
- Every entry in `<config-dir>/private-projects.md`.

The hook has two limits:

- No per-repo exclusion and no bypass.
- One path exclusion, `claude/.claude/hooks/tests/`, where claude-config's hook
  fixtures live. It applies in every armed repo and covers staged content only,
  so the commit message is still scanned.

For content that cannot be reworded, such as a lockfile, the agent stops and
asks the human. The agent never removes the marker to get past a deny; see
[Opt out](#opting-in-another-repository) below.

**When git refuses the repo.** The hook denies a gated command in every
repository, opted in or not, when `git rev-parse --show-toplevel` fails, unless
git reports no repository at or above the cwd. The deny text states the remedy
for the cause. A few cases still pass where a repository is nearby but git
words the failure as "no repository", such as a corrupt `.git` directory. The
header of `_lib_git_reports_no_repository` in `claude/.claude/hooks/_lib.sh`
lists them.

**Suitability.** Opt in only a repo whose commits and PRs don't cite its own
tracker IDs or carry hex digests, unless you accept rewording them. The tracker
scan also denies ordinary technical terms shaped like uppercase letters, a
hyphen, and digits, such as cipher, encoding, and time-zone names, when their
prefix is not on the hook's allowlist. Those false positives go to the human,
who extends the allowlist upstream in claude-config. Before opting in, and again
whenever the hook's allowlist changes, compare the repo's own tracker key
against `OSS_ALLOWLIST`. A key equal to an allowlisted prefix passes the
tracker-ID scan, and "What denies there" lists the remaining controls. On
macOS, scanned text holding a byte invalid in the active UTF-8 locale also
denies, because BSD sed aborts the quote-strip, and the remedy is to re-encode
the file; the hook header's Known gaps has the rest.

**Coverage.** The gate catches a cooperative agent's honest mistakes. It is not
a confidentiality control. The marker is a per-machine control, not a
repo-level one: it works only in Claude Code sessions on machines with
claude-config's hooks installed, and the blocklist scan depends on each
contributor's own file. Wrapper forms, `$(...)`, `--fill`, and
`git -C` or `cd` into another checkout evade it; the hook header's Known gaps
lists them. The hook scans only the surfaces its header's Gate and Dispatch
paragraphs list. It is wired only to the Bash tool, so content another tool
publishes is never screened. Surfaces it never scans include `gh pr comment`, `gh pr review`,
`gh release create`, `gh gist create`, `gh issue|pr close --comment`,
`gh repo create|edit --description`, annotated tag messages, a conflict-free
`git merge -m` message, writing files, and any file git
classifies as binary or a `.gitattributes` rule marks `-diff`. A later commit
scans a written file's added lines, never its path. The hook never reads the
current branch name, so `git push` and a `gh pr create` without `--head`
publish it unscanned. A `gh pr create` without `--base` likewise publishes
the `branch.<branch>.gh-merge-base` value unscanned; the hook header's Known
gaps list states the conditions. The backstop is a repo-owned pre-commit or
server-side check; see [Limitations](security-hardening.md#limitations).
The hook never reads a commit's configured author or committer identity from
git config or environment variables. When the commit stages a change, an
identity typed into the command, such as `--author=` or `-c user.name=`, is
scanned as ordinary command text. Checking the configured identity is reviewer
discipline.

Four narrower gaps also leave content unscanned: the message of a commit whose
index matches HEAD, a binary file that a textconv driver maps to text, an
added line that begins with `++`, and an added line holding a byte invalid in
the active locale. The hook header's Known gaps states each.

**Opt in.** From the repo's toplevel, write a short self-describing comment
into the marker and commit it. The hook reads the marker only at the
toplevel, so a marker committed from a subdirectory never arms the gate.
Keep tracker-shaped, hex, path, and IP content out of the comment.

```bash
mkdir -p .claude
cat > .claude/private-projects-optin <<'EOF'
# Arms claude-config's private-project redaction gate in this repo.
# Presence of this file is the whole switch.
# Not a repo-level check: it screens only Claude Code sessions on machines with claude-config's hooks installed.
EOF

git add -f .claude/private-projects-optin
git commit -m "Opt in to the private-project redaction gate"
git ls-files --error-unmatch .claude/private-projects-optin
```

Run each git command as its own call: in a Claude Code session,
`deny-invisible-commit-content.sh` denies a `git add` chained ahead of
`git commit`. `-f` stages the marker even where `.claude/` is gitignored. An
unstaged marker never reaches other clones. `git ls-files --error-unmatch`
fails unless the marker is tracked. Presence alone counts. A
regular file or a symlink to one counts; a directory does not.

**Activation.** The gate is armed only while the marker is in the checked-out
tree of the worktree you work in. A branch created before the marker commit
stays ungated until it is rebased onto a commit that has the marker. The hook
header's Known gaps lists the other shapes that leave it silent. A claude-config
checkout whose hook predates marker support leaves committed markers silently
inert. The positive signal is a content-match deny whose message names
`.claude/private-projects-optin`. To list each registered worktree whose tree
lacks the marker, run this from inside the repo. It also lists a registered
worktree whose directory was deleted.

```bash
git worktree list --porcelain | sed -n 's/^worktree //p' | while IFS= read -r worktree_path; do [ -f "$worktree_path/.claude/private-projects-optin" ] || printf '%s\n' "$worktree_path"; done
```

**Remedies.** Reword the content. If it cannot be reworded, stop and ask the
human. Never add a tracker prefix to `OSS_ALLOWLIST` to get past a deny, because
the file ships in the public repo. Only the human extends `OSS_ALLOWLIST`,
upstream in claude-config. Every armed repo, claude-config included, gets the
same deny message, which carries these prohibitions.

**Blocklist.** `<config-dir>/private-projects.md` is one user-wide file, and an
entry naming the opted-in repo's own project blocks that repo from naming
itself. The exits are: do not opt in that repo, or reword. Never edit the file
to get past a deny: deleting or shortening an entry also drops claude-config's
protection. For entries that collide with your username, see
[What to put in the file (and what NOT to)](#what-to-put-in-the-file-and-what-not-to).

**Why it fires.** A collaborator who sees these denies finds
`.claude/private-projects-optin` at the toplevel, and the deny names it. The
repo controls activation. Activation can only add denies. Activation also
exposes blocklist entries through the deny echo, and the hook header's
Known-gaps bullet on the blocklist echo states its scope.

**Opt out.** Removing the marker disarms every scan, so opting out is the
human's decision, never an agent's remedy for a deny, in any armed repo,
claude-config included. `git rm` the marker and commit. The change reaches each checkout
when it pulls or rebases. A local-only delete disarms that checkout too.
It is an unsupported shape, not a per-user disable.
The hook header's Known-gaps bullet on the marker needing to be present at that
exact path covers it.
Removing `.claude/claude-config-identity` likewise turns off each reader that
file's own comment lists. `/memory-store-audit` Step 4 reads the marker at HEAD,
so only a committed removal turns Step 4 off.
That removal is also the human's decision, never an agent's remedy for a deny.

**Deny pointer.** The deny messages cite the repo's CLAUDE.md section
"Redact private-project-identifying content". Add a section with exactly that
heading to the opted-in repo's own CLAUDE.md, ideally in the PR that adds the
marker.

## For fork contributors

Forks of `claude-config` inherit its committed `.claude/private-projects-optin`
and `.claude/claude-config-identity` markers, so both hooks run in a fork
whatever its name, with the same `claude/.claude/hooks/tests/` exclusion. A
checkout of a commit that predates the markers is unscanned until it is
rebased. A fork that contributes back keeps the markers; removing one is
covered by [Opt out](#opting-in-another-repository).
A fork user can drop their own `<config-dir>/private-projects.md` and
contribute back without their project names ever ending up in a PR they open
against the upstream. `install-dev.sh` requires that file to exist before it
will set up a contributor's `.venv`.
