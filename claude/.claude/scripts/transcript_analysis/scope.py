"""Scan-root and project-scope resolution -- PROJECTS_DIR, the scan roots, and the
--projects/--this-repo scope. No dependency on any cmd_* subcommand.

PROJECTS_DIR is the one reassignable global this package exposes; every
reader outside this module must access it as `scope.PROJECTS_DIR` (attribute
access on this module), never `from transcript_analysis.scope import
PROJECTS_DIR` -- the latter binds a reference at import time that a later
`scope.PROJECTS_DIR = ...` reassignment (main()'s --config-dir handling, or a
test's monkeypatch.setattr(scope, "PROJECTS_DIR", ...)) would never reach.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import time
from collections import Counter
from collections.abc import Iterator, Sequence, Set
from datetime import datetime
from pathlib import Path

from _config_dir import (
    TRANSCRIPT_CONFIG_DIRS_LABEL,
    config_dir,
    declared_roots_file_state,
    declared_transcript_roots,
)
from transcript_analysis import archived_sessions, session_scan
from transcript_analysis.corpus import _parse_ts
from transcript_analysis.cwd_scope import ancestor_cwd_scope


def __getattr__(name: str) -> Path:
    """PEP 562 lazy module attribute: resolves config_dir()/"projects" on
    first access of PROJECTS_DIR, not at import time, so importing this
    module never pays for a $HOME-unset resolution failure before any
    caller actually needs a scan root. Mirrors analyze-context.py's own
    CLAUDE_DIR/PROJECTS_DIR/SESSION_META_DIR lazy-attribute convention.
    """
    if name != "PROJECTS_DIR":
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    return _projects_dir()


def _projects_dir() -> Path:
    """Resolve PROJECTS_DIR for this module's own internal callers.

    A bare `PROJECTS_DIR` reference inside one of this module's own function
    bodies reads the module's global namespace directly and never reaches
    __getattr__ above -- only external `scope.PROJECTS_DIR` attribute access
    does. Caching the resolved value as a real module global (rather than in
    a private variable) means a bare internal reference resolves once this
    has run, and a direct `scope.PROJECTS_DIR = ...` reassignment (main()'s
    --config-dir handling, or a test's monkeypatch.setattr(scope,
    "PROJECTS_DIR", ...)) -- which sets that same module global directly and
    bypasses __getattr__ -- is honored here exactly as it already is for
    external attribute access, without a separate override check.
    """
    if "PROJECTS_DIR" not in globals():
        try:
            globals()["PROJECTS_DIR"] = config_dir() / "projects"
        except ValueError as exc:
            # Every cmd_* handler reaches this transitively via
            # resolve_scan_roots/_resolve_project_scope with no try/except of
            # its own -- catch here, once, rather than at ~25 call sites,
            # matching token-analyzer.py's own _projects_dir print-and-exit
            # convention for the same $HOME-unset failure.
            print(f"_projects_dir: {exc}", file=sys.stderr)
            sys.exit(2)
    return globals()["PROJECTS_DIR"]


def _path_to_project_slug(path: str) -> str:
    """The name Claude Code gives the project directory of a session started in `path`.

    `_branch-records-lib.sh` writes the same rule for an ASCII path, and for a non-ASCII path in a UTF-8 locale.
    `test_transcript_scope.py` and the transcript-archive tests pin this function and that writer to one set of shared names.
    The `--projects` fallback recipe in the "Scoping to this repo" section of `docs/transcript-analysis.md`
    computes the rule a third time, and no test pins it.
    Claude Code shortens a name past 200 characters with a suffix this function does not compute.
    """
    return re.sub(r"[^A-Za-z0-9]", "-", path)


def _repo_scoped_project_slugs(command_label: str = "skill-invocation") -> list[str]:
    """Project-dir slugs for this repo's own worktrees (main + linked), the first being the first worktree git lists.

    That first worktree is the main checkout, or the bare repository's directory in a bare layout. A removed
    worktree's directory carries no live slug, so `session_scan._RepoProjectDirMatcher`, built from these slugs, also admits the
    names that extend the first slug with `session_scan._WORKTREE_SLUG_INFIX`.

    It bounds projects, not accounts: a caller that reads every declared account still pools them, so its output is
    local-only.

    A subagent file under an in-repo session is read regardless of the repo the subagent worked in, so scoping alone
    does not bound skill names under `--include-subagents`.
    The scope is deliberately not a `<slug>*` path glob: that scopes by where a dir sits in the path string, which a
    sibling `<repo>-fork` and every main-checkout subdirectory defeat.

    A session started in a subdirectory of the main checkout is excluded.
    A session started in a subdirectory of a worktree outside `<main>/.claude/worktrees/` is excluded.
    Each such session's project dir is slugged from the subdirectory path, so no live slug or prefix matches it.

    The match is on the directory name, not on the repository: a checkout whose path maps to the same name as one of
    this repo's worktrees is read as this repo's (see the "Other clones of this repo" bullet under "What `--this-repo`
    does not cover" in `docs/transcript-analysis.md`).

    Fails closed (SystemExit) rather than returning a machine-wide scope whenever
    the environment is not a recognizable git worktree of this repo — a silent
    fallback to "*" would reintroduce the cross-project read this exists to
    prevent.
    """
    return [_path_to_project_slug(p) for p in _repo_worktree_paths(command_label)]


def _repo_worktree_paths(command_label: str) -> list[str]:
    """This repo's worktree paths as `git worktree list` prints them, failing closed as `_repo_scoped_project_slugs` does."""
    try:
        # timeout guards the fail-closed posture: a hung local git (stale lock,
        # network-mounted .git) would otherwise block the whole CLI with no exit.
        # 10s is generous for a local `worktree list` (no network/credential work)
        # while still bounding a wedged invocation.
        proc = subprocess.run(
            ["git", "worktree", "list", "--porcelain"],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(
            f"{command_label}: cannot determine repo scope (git worktree list failed: {exc}); "
            "refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    prefix = "worktree "
    worktree_paths = [
        line[len(prefix):] for line in proc.stdout.splitlines() if line.startswith(prefix)
    ]
    if not worktree_paths:
        print(
            f"{command_label}: git listed no worktrees; refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    resolved_worktrees = [Path(p).resolve() for p in worktree_paths]

    # Containment guard: cwd must sit at or under one of the resolved worktree
    # roots. Path-segment based, not str.startswith — a sibling sharing a bare
    # string prefix (<repo>-fork) must not be wrongly accepted as "within".
    cwd = Path(os.getcwd()).resolve()
    if not any(cwd == wt or wt in cwd.parents for wt in resolved_worktrees):
        print(
            f"{command_label}: working directory is not within the resolved repo worktrees; "
            "refusing to emit a scope that may not be this repo's",
            file=sys.stderr,
        )
        sys.exit(1)

    # Identity guard: containment alone is not posture-neutral — it would accept
    # a cwd whose own repo resolves elsewhere under an environment override (e.g.
    # GIT_WORK_TREE decoupling toplevel reporting from the worktree-list
    # enumeration) but which happens to sit under one of the paths above.
    # Confirm cwd's own git root is genuinely one of the worktrees: containment
    # then governs *where under the root* the caller stands, this governs
    # *which root* was resolved.
    try:
        # Same local-git timeout rationale as the `worktree list` call above:
        # no network/credential work, so 10s only bounds a wedged invocation.
        toplevel_proc = subprocess.run(
            ["git", "rev-parse", "--show-toplevel"],
            capture_output=True, text=True, check=True, timeout=10,
        )
    except (
        subprocess.CalledProcessError,
        subprocess.TimeoutExpired,
        FileNotFoundError,
        OSError,
    ) as exc:
        print(
            f"{command_label}: cannot determine repo identity (git rev-parse failed: {exc}); "
            "refusing machine-wide scope",
            file=sys.stderr,
        )
        sys.exit(1)

    cwd_repo_root = Path(toplevel_proc.stdout.strip()).resolve()
    if cwd_repo_root not in resolved_worktrees:
        print(
            f"{command_label}: working directory's repo root is not among the resolved worktrees; "
            "refusing to emit a scope that may not be this repo's",
            file=sys.stderr,
        )
        sys.exit(1)

    return worktree_paths


def _narrows_to_active_account(args: argparse.Namespace) -> bool:
    """True when none of --this-repo, --all-accounts and the top-level --config-dir
    is set, so a narrowed command reads the active account alone.
    """
    return not (
        getattr(args, "this_repo", False)
        or getattr(args, "all_accounts", False)
        or getattr(args, "config_dir", None)
    )


def _refuse_no_redact_above_one_root(args: argparse.Namespace, roots: Sequence[Path], subcommand: str) -> None:
    """Exit 2 on stderr when `--no-redact` meets more than one scan root.

    Raw project names and session IDs from several roots would put one
    account's names into a report that carries another's. `no_redact` is
    read via getattr, since hand-built test namespaces lack it.
    """
    if len(roots) > 1 and getattr(args, "no_redact", False):
        print(
            f"{subcommand}: --no-redact is refused when more than one root is in scope; drop --no-redact",
            file=sys.stderr,
        )
        sys.exit(2)


def resolve_redaction(args: argparse.Namespace, roots: Sequence[Path], subcommand: str) -> bool:
    """Return whether a subcommand redacts, refusing `--no-redact` above one root first."""
    _refuse_no_redact_above_one_root(args, roots, subcommand)
    return not getattr(args, "no_redact", False)


def resolve_scan_roots(parsed: argparse.Namespace, *, active_account_only: bool = False) -> list[Path]:
    """Resolve one invocation's scan roots -- the single funnel every
    _resolve_project_scope caller threads `roots` through, replacing the
    default single-root PROJECTS_DIR scope everywhere except cost and
    context-distribution's own --config-dir extras (_resolve_cost_roots).

    An explicit top-level --config-dir overrides everything else, returning
    that one directory's projects/ subdirectory alone. Absent that, the base
    is PROJECTS_DIR (this module's own global -- lazily config_dir()/"projects"
    on first access, still reassignable via monkeypatch.setattr(scope, "PROJECTS_DIR",
    ...)) plus each of declared_transcript_roots()'s own projects/
    subdirectory, deduped by resolved real path. PROJECTS_DIR is listed
    first, so the active profile is always scanned first -- the "active
    profile first" convention analyze-context.py's session lookup also
    relies on. `active_account_only=True` returns PROJECTS_DIR alone, without
    reading the declared-roots file. More than one returned root with
    `--no-redact` exits 2 through _refuse_no_redact_above_one_root, labelled
    with the parsed subcommand name.

    config_dir is read via getattr, not attribute access, matching
    _resolve_project_scope's own rationale below: this file's many
    hand-built test `args` fixtures predate the top-level --config-dir flag,
    so its absence means "not passed," not a wiring bug.
    """
    config_dir_arg = getattr(parsed, "config_dir", None)
    if config_dir_arg:
        return [Path(config_dir_arg) / "projects"]
    if active_account_only:
        return [_projects_dir()]

    roots = [_projects_dir()]
    seen_resolved = {_projects_dir().resolve()}
    for declared_root in declared_transcript_roots():
        candidate = declared_root / "projects"
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        roots.append(candidate)
    _refuse_no_redact_above_one_root(parsed, roots, getattr(parsed, "subcommand", None) or "transcript-analysis")
    return roots


# The one-sentence statement of the --this-repo scope that every --help text describing that scope reuses.
_THIS_REPO_SCOPE_HELP = (
    "the project dirs of this repo's live worktrees, and of removed worktrees under the main "
    "checkout's .claude/worktrees/ (see docs/transcript-analysis.md for what else it admits)"
)


def _add_project_scope_args(
    parser: argparse.ArgumentParser, *, this_repo_help: str | None = None,
    repo_scope_default: bool = False, projects_help: str | None = None,
) -> None:
    """Add the shared --projects/--this-repo scope flags to a subparser.

    The flags are mutually exclusive. For a caller that routes through _resolve_project_scope,
    --this-repo is bounded by session_scan._RepoProjectDirMatcher, a minimization control built from
    _repo_scoped_project_slugs(). --projects defaults to the glob "*", which matches every project directory
    under each scanned root, unless repo_scope_default is set.
    this_repo_help replaces the --this-repo help for a caller whose --this-repo means something else.

    A caller that sets repo_scope_default must set args.this_repo before resolving.
    With repo_scope_default set, args.projects is None when no flag is given.
    _resolve_project_scope reads None as the glob "*", so skipping that step scans every project directory.
    """
    group = parser.add_mutually_exclusive_group()
    group.add_argument(
        "--projects", default=None if repo_scope_default else "*", metavar="GLOB", help=projects_help,
    )
    group.add_argument(
        "--this-repo", action="store_true",
        help=this_repo_help or f"Scope to {_THIS_REPO_SCOPE_HELP}.",
    )


# The narrowed commands' --this-repo help: unlike the shared default, it says the read spans every declared account.
_POOLED_THIS_REPO_HELP = (
    f"Scope to {_THIS_REPO_SCOPE_HELP}, read from every declared account unless a top-level --config-dir names one."
)


def _add_all_accounts_arg(parser: argparse.ArgumentParser) -> None:
    """Register --all-accounts outside the --projects/--this-repo group, so it
    combines with either. pr-cost and review-cost-by-size keep their own
    registrations, whose help is specific to their ledger."""
    parser.add_argument(
        "--all-accounts", action="store_true",
        help=(
            "Read every account ~/.claude/transcript-config-dirs declares, not the active account's"
            " alone. It adds no repository bound; --this-repo bounds the run to this repo."
            " The output is not for publication"
            " (see docs/private-project-redaction.md)."
        ),
    )


def _resolve_project_scope(
    args: argparse.Namespace,
    subcommand: str,
    include_subagents: bool = False,
    roots: Sequence[Path] | None = None,
    *,
    scan_gaps: Counter[str] | None = None,
    branch_prefilter: Set[str] | None = None,
    include_ancestor_sessions: bool = False,
) -> tuple[Iterator[tuple[Path, list[dict]]], str]:
    """Resolve --projects/--this-repo into a fresh session iterator and a scope label.

    A plain function, not a generator: a generator would defer
    _repo_scoped_project_slugs' fail-closed sys.exit(1) to the caller's first
    next() instead of raising at scope-resolution time, unlike every other
    scope decision in this file. Reads args.this_repo unguarded so a subparser
    wired without _add_project_scope_args raises AttributeError rather than
    silently falling through to machine-wide scope. `subcommand` is the CLI
    subcommand name (e.g. "buckets"); it labels _repo_scoped_project_slugs'
    fail-closed messages and, uppercased, the caller's resolved-scope header.
    The resolved slug list is cached on `args` so a caller needing two
    independent iterators over the same scope triggers one `git worktree
    list` call, not two — reviewer-reads does this, by pre-seeding
    `args._this_repo_slugs` before its first iterator. This caching relies on
    main()'s single-Namespace-per-process, single-subcommand-dispatch invariant — an
    `args` object reused across two different subcommand invocations would
    silently reuse the first's resolved slugs instead of re-resolving for the
    second.

    `roots` defaults to (PROJECTS_DIR,) when a caller passes none, but every
    cmd_* entry point in this file now threads its own resolve_scan_roots(args)
    result through (cost, context-distribution, edit-format, subagents, and
    subagent-mix instead thread their own _resolve_cost_roots(args) result,
    which unions the same declared_transcript_roots() plus their own
    repeatable --config-dir extras), so the default only ever fires for a
    caller that predates that threading (this module's own single-root test
    fixtures). --this-repo and multi-root are no longer mutually exclusive: a
    populated ~/.claude/transcript-config-dirs makes --this-repo multi-root by
    default with no --config-dir flag at all, so the this_repo branch below
    unions across every root in `roots` via session_scan._iter_scoped_sessions' own
    admission rule.

    Under an explicit top-level --config-dir (a different flag from cost's
    and context-distribution's own --config-dir above — see main()), no
    directory under ANY resolved root being admitted by session_scan._RepoProjectDirMatcher
    fails closed (sys.exit(1)) instead of returning an iterator that silently
    yields nothing — this is the original reported symptom (declaring no
    sessions exist for a container that has them), so an empty --this-repo
    scope here is far more likely a wrong --config-dir than a genuinely
    session-less repo. Without --config-dir, an empty scope stays silent,
    matching every other subcommand's long-standing behavior. Under --config-dir, a root that
    cannot be listed fails closed with its own cannot-list message, not the
    zero-match one. config_dir is
    read via getattr (unlike this_repo above): it's a top-level parser flag
    rather than something _add_project_scope_args wires per subparser, and
    this file's many hand-built test `args` fixtures predate it, so its
    absence means "not passed" (the real default), not a wiring bug. Under
    resolve_scan_roots' own precedence (an explicit top-level --config-dir
    overrides declared roots entirely), that flag makes `roots` a
    single-element list equal to the reassigned PROJECTS_DIR, so this check
    checking every root in `roots` rather than PROJECTS_DIR alone is a
    robustness improvement against a future precedence change, not a fix for
    a divergence reachable today.

    `scan_gaps`, when given, records one level tag per unreadable directory
    or transcript the returned iterator skips. The single-root glob branch
    cannot record gaps, so it raises ValueError rather than ignore the
    counter. See session_scan._iter_project_dir_sessions's own docstring for the
    subagent-level drops this counter cannot see even off that branch.

    `branch_prefilter`, the branch names of a `--branches` filter, skips a --this-repo session unparsed only when no
    `gitBranch` field of its files holds one of them.
    The glob arms ignore it, so they only run slower.
    A caller passes it only when a skip changes no figure it prints, except that `cost --summary`'s
    `PRICING INTEGRITY` banner can print less (`docs/transcript-analysis.md` § "cost").

    `include_ancestor_sessions` adds the --this-repo arm for sessions filed above a worktree
    (see cwd_scope.py). Only cost and cost-counts pass it, so every other caller misses such a session.
    Its scope is built from the same worktree listing as the slugs and cached on
    `args._this_repo_ancestor_scope`, which cost's transcript-file count reads. A caller that pre-seeds
    `args._this_repo_slugs` without that scope therefore gets no ancestor arm. The zero-match refusal above
    does not check ancestor directories. The flag has no effect on the glob arm.

    The --this-repo arm resolves the transcript archives first, so a refusing archive exits before any listing.
    The zero-match refusal above counts on-disk directories only, so it stands when the archive alone holds a
    matching slug. The returned label counts archived slugs too.
    """
    if roots is None:
        roots = (_projects_dir(),)
    if args.this_repo:
        slugs = getattr(args, "_this_repo_slugs", None)
        if slugs is None:
            if include_ancestor_sessions:
                worktree_paths = _repo_worktree_paths(subcommand)
                slugs = [_path_to_project_slug(path) for path in worktree_paths]
                args._this_repo_ancestor_scope = ancestor_cwd_scope(worktree_paths, _path_to_project_slug)
            else:
                slugs = _repo_scoped_project_slugs(subcommand)
            args._this_repo_slugs = slugs
        ancestor_scope = getattr(args, "_this_repo_ancestor_scope", None) if include_ancestor_sessions else None
        # Resolved before any listing, so a refusing archive exits first. The iterator below reads the kept result.
        archives = session_scan.resolve_transcript_archives(roots)
        # A private counter, not `scan_gaps`: the iterator below records an unlistable root into `scan_gaps` itself.
        listing_gaps: Counter[str] = Counter()
        counts = session_scan._repo_project_dir_counts(slugs, roots, archives, scan_gaps=listing_gaps)
        config_dir_arg = getattr(args, "config_dir", None)
        if config_dir_arg and counts.on_disk == 0:
            if listing_gaps[session_scan._SCAN_GAP_ROOT]:
                print(
                    f"{subcommand}: --this-repo cannot list a --config-dir projects directory, so it "
                    "cannot tell whether any project directory matches — refusing to report an empty "
                    "scope silently.",
                    file=sys.stderr,
                )
                sys.exit(1)
            print(
                f"{subcommand}: --this-repo matched zero project directories under "
                f"--config-dir (checked {len(slugs)} live worktree slug(s) and the main checkout's "
                "worktrees-directory prefix) — refusing to report an empty scope silently; confirm "
                "--config-dir points at the account these sessions actually live in. Only project directories on "
                "disk were checked, not those of ancestor directories. The refusal stands even when this "
                f"account's transcript archive holds the slug; {archived_sessions.DOC_POINTER}",
                file=sys.stderr,
            )
            sys.exit(1)
        return (
            session_scan._iter_scoped_sessions(
                slugs, include_subagents, roots=roots, scan_gaps=scan_gaps, branch_prefilter=branch_prefilter,
                ancestor_scope=ancestor_scope,
            ),
            f"this repo ({counts.live + counts.unlisted} project dirs: {counts.live} live, {counts.unlisted} unlisted)",
        )
    glob = getattr(args, "projects", None) or "*"
    _refuse_absolute_projects_glob(glob, subcommand)
    if len(roots) == 1:
        if scan_gaps is not None:
            raise ValueError(
                "_resolve_project_scope: scan_gaps is not supported on the single-root glob"
                " branch -- corpus.iter_sessions has no per-directory listing to record"
                " gaps against"
            )
        # Single-root scope reads corpus.iter_sessions, whose Path.glob
        # supports a nested-directory pattern ('/', '**') on its own terms --
        # the one-level restriction below is not needed, and must not apply,
        # here. iter_sessions itself yields nothing for a '..' component in
        # `glob`, so it cannot walk out of the scan root.
        return session_scan.iter_root_sessions(roots[0], glob, include_subagents), glob
    # Runtime-only, multi-root-only check; see _single_level_projects_glob's
    # own docstring for why.
    try:
        glob = _single_level_projects_glob(glob)
    except argparse.ArgumentTypeError as exc:
        print(f"{subcommand}: --projects: {exc}", file=sys.stderr)
        sys.exit(2)
    return session_scan._iter_glob_scoped_sessions(roots, glob, include_subagents, scan_gaps=scan_gaps), glob


def _root_count_desc(roots: Sequence[Path], *, active_account_only: bool = False) -> str:
    """Render the root-count clause of the resolved-scope header (e.g. "1 root
    (no ~/.claude/transcript-config-dirs declared)" or "3 roots").

    At one root, the wording branches on declared_roots_file_state(): "absent"
    is the only state where "no ... declared" is accurate. "unreadable" (a
    permissions problem, not a missing file) gets its own wording rather than
    folding into "present" -- collapsing the two would claim a failed read
    "declared" a root, masking exactly the problem the tri-state exists to
    surface. "present" (the file contributed a root, or contributed nothing
    because every entry failed validation) says "declared but contributed no
    additional root" -- claiming "no ... declared" about a file that exists
    would misrepresent it. The >1-root branch never names the file: extra
    roots may come from --config-dir, not only a declared-roots file.

    `active_account_only` marks a narrowed command's default run. At one root
    it replaces the "present" wording with a clause naming the flags that read
    the declared roots, whether or not the file lists any.
    """
    if len(roots) != 1:
        return f"{len(roots)} roots"
    state = declared_roots_file_state()
    if state == "absent":
        return f"1 root (no {TRANSCRIPT_CONFIG_DIRS_LABEL} declared)"
    if state == "unreadable":
        return f"1 root ({TRANSCRIPT_CONFIG_DIRS_LABEL} present but unreadable)"
    if active_account_only:
        return f"1 root (active account only; --this-repo or --all-accounts also reads {TRANSCRIPT_CONFIG_DIRS_LABEL})"
    return f"1 root ({TRANSCRIPT_CONFIG_DIRS_LABEL} declared but contributed no additional root)"


def _resolved_scope_header(
    subcommand: str, scope_label: str, roots: Sequence[Path], *, active_account_only: bool = False,
) -> str:
    """Build the one-line resolved-scope header text, shared by print_resolved_scope
    and any caller (e.g. judgment-pair's --out file) that needs the header written
    somewhere other than a live print call.

    `roots` is required, not defaulted: a call site that forgets to pass it is a
    TypeError at implementation and test time, not a silently-wrong "1 root" line
    printed while the subcommand actually scanned N. The root count is stated
    unconditionally -- even at one root -- so the header discloses scope in the
    exact zero-declared-roots state that produced the corpus-undercount this
    exists to prevent, not only once an operator has already declared a second
    account. A root skipped by index (a stale declared-roots line) is not named
    here; that detail is a separate stderr warning from declared_transcript_roots()
    itself, keeping this return value the single line judgment-pair's --out file
    contract requires.
    """
    root_count = _root_count_desc(roots, active_account_only=active_account_only)
    return f"{subcommand.upper().replace('-', ' ')} SOURCES ({scope_label}; {root_count})"


def print_resolved_scope(
    subcommand: str, scope_label: str, roots: Sequence[Path], *, file=None, active_account_only: bool = False,
) -> None:
    """Print the one-line resolved-scope header cmd_skill_invocation already uses,
    so machine-wide vs. --this-repo output is never scope-ambiguous. `file` defaults
    to stdout (resolved at call time, not import time — a `sys.stdout` default
    value would bind the stream object process startup captured, bypassing test
    capture and any later reassignment); audit-routing-samples routes it to stderr
    instead, since its stdout is a JSON (or curation-markdown) data stream a header
    line would corrupt."""
    print(
        _resolved_scope_header(subcommand, scope_label, roots, active_account_only=active_account_only),
        file=file or sys.stdout,
    )


_DO_NOT_PUBLISH_BANNER = (
    "DO NOT PUBLISH — this output contains real project names and session IDs."
)

# Subcommands for which main() refuses a top-level --config-dir outright,
# so the flag can never validate against a different account than the one
# the subcommand itself resolves. Most members resolve their own multi-root
# scan via their own subcommand-level --config-dir (_resolve_cost_roots).
# The exceptions register no --config-dir flag of their own:
# - cost-counts, period-cost, read-cost, reviewer-reads, skill-reinjection and correction-labels build their own single root.
# - review-cost-by-size builds its own single root by default and calls
#   resolve_scan_roots under --all-accounts.
# - routing-study calls resolve_scan_roots itself, because a run covers the active account and every declared account.
_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR = (
    "cost", "context-distribution", "context-composition", "edit-format", "read-scope", "cache-efficiency",
    "subagents", "subagent-mix", "cost-trend", "cache-rebuild", "plan-boundary",
    "instrument-authoring", "pr-cost", "cost-counts", "rearm-backtest",
    "pr-cost-export", "period-cost", "review-cost-by-size", "read-cost", "reviewer-reads",
    "skill-reinjection", "routing-study", "correction-labels",
)

# Describes the --config-dir checks that _resolve_cost_roots enforces.
_EXTRA_CONFIG_DIRS_HELP_PREAMBLE = (
    "Additional Claude Code config directory to scan (repeatable). The default resolved"
    " config dir is always scanned first. Each supplied directory must contain a projects/"
    " subdirectory, or it is rejected."
)


def _add_extra_config_dirs_arg(parser: argparse.ArgumentParser, help_text: str) -> None:
    """A subcommand calling this must also be in _SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR."""
    parser.add_argument("--config-dir", action="append", dest="extra_config_dirs", metavar="DIR", help=help_text)


def _resolve_cost_roots(args: argparse.Namespace, subcommand: str = "cost") -> list[Path]:
    """Assemble a subcommand's scan roots from the default config dir, every
    declared_transcript_roots() entry, and any --config-dir extras, in that
    order, deduped by resolved path.

    Mirrors post-crash-sessions.py:1067-1111's --config-dir contract: exit 2
    on a --config-dir extra that is not a directory or lacks a projects/
    subdirectory. A declared_transcript_roots() entry never exits 2 on the
    same defect -- that function already validated and skipped it (see its
    own docstring) rather than exiting, since a stale roots-file line must not
    break every invocation the way a bad command-line flag should.
    --this-repo unions across every resolved root here, including
    --config-dir extras: session_scan._iter_scoped_sessions admits a directory by its name
    (a live slug or the worktrees-directory prefix), and
    _path_to_project_slug derives slugs from `git worktree list` alone, so
    one checkout's slugs are root-independent. --no-redact on more than one
    root exits 2 here through _refuse_no_redact_above_one_root, rather than
    silently scoping to the wrong thing. Returns each root's projects/
    subdirectory, ready for _resolve_project_scope's roots parameter.

    `subcommand` labels the printed refusal messages (default "cost", cost's
    own long-standing call sites and tests); context-distribution passes its
    own name so a refusal is attributed to the subcommand the caller actually
    invoked, not always "cost".

    When `subcommand == "cost"` and args.summary is set, this returns
    [config_dir() / "projects"] alone, skipping the declared-roots union
    entirely -- --summary is a single-account, aggregate-only mode, and
    unioning declared_transcript_roots() here would publish another
    account's spend inside a PR authored under this one. Gated on
    `subcommand` too, not just the flag, since only `cost`'s argparser
    defines `--summary` today -- a bare `summary` check would silently
    narrow a future subcommand adding a same-named flag. This function is
    shared by every `_SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR` member
    except the members that bypass it and build their own roots; the
    comment above that tuple names them.
    """
    try:
        resolved_config_dir = config_dir()
    except ValueError as exc:
        # Every _SUBCOMMANDS_REFUSING_TOP_LEVEL_CONFIG_DIR member that does not build its
        # own root reaches this transitively with no try/except of its own -- catch
        # here, once, matching this function's own --config-dir-extra
        # refusals' stderr+exit(2) convention above.
        print(f"{subcommand}: {exc}", file=sys.stderr)
        sys.exit(2)

    if subcommand == "cost" and bool(getattr(args, "summary", False)):
        return [resolved_config_dir / "projects"]

    extra_config_dirs: list[str] = getattr(args, "extra_config_dirs", None) or []

    config_dirs: list[Path] = []
    seen_resolved: set[Path] = set()
    for candidate in (resolved_config_dir, *declared_transcript_roots()):
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        config_dirs.append(candidate)
    for raw in extra_config_dirs:
        candidate = Path(raw)
        if not candidate.is_dir():
            print(f"{subcommand}: --config-dir {raw!r} is not a directory", file=sys.stderr)
            sys.exit(2)
        if not (candidate / "projects").is_dir():
            print(
                f"{subcommand}: --config-dir {raw!r} rejected: no projects/ subdirectory found",
                file=sys.stderr,
            )
            sys.exit(2)
        resolved = candidate.resolve()
        if resolved in seen_resolved:
            continue
        seen_resolved.add(resolved)
        config_dirs.append(candidate)

    _refuse_no_redact_above_one_root(args, config_dirs, subcommand)

    return [d / "projects" for d in config_dirs]


def _projects_glob(args: argparse.Namespace) -> str:
    return getattr(args, "projects", None) or "*"


def _single_level_projects_glob(value: str) -> str:
    """Runtime validator for --projects in each multi-root branch that
    matches the value against one directory name with fnmatch.

    Its callers are _resolve_project_scope and skill_invocation.py's
    cmd_skill_invocation, which inlines the equivalent branch.
    It is not an argparse type=, because whether the one-level restriction
    applies depends on how many roots the invocation resolves, not on the
    flag's syntax alone.
    It rejects '/', '**', '.', and '..', since each would silently match
    nothing or match something else against a single directory name.
    An empty value passes, since no consumer of --projects hands it to a
    matcher.
    """
    if "/" in value or "**" in value or value in (".", ".."):
        raise argparse.ArgumentTypeError(
            "must match one project-directory name: no '/' or '**', and not '.' or '..'"
        )
    return value


def _refuse_absolute_projects_glob(projects_glob: str, subcommand: str) -> None:
    """Exit 2 on an absolute --projects value, at every root count.

    Path.glob raises NotImplementedError on an absolute pattern, and
    corpus.iter_sessions is a generator, so that raise would surface on the
    caller's first next(), after any scan or redact-map build it had started.
    """
    if Path(projects_glob).anchor:
        print(
            f"{subcommand}: --projects: must be a glob under each root's projects/ directory,"
            " not an absolute path; --this-repo scopes to this repository;"
            " pass the project directory name, e.g. --projects='-home-user-repo*'",
            file=sys.stderr,
        )
        sys.exit(2)


def _branch_filter(args: argparse.Namespace) -> set[str] | None:
    raw: str | None = getattr(args, "branches", None)
    return {b for b in raw.split(",") if b} if raw else None


def _parse_since_nd_arg(args: argparse.Namespace, subcommand: str) -> tuple[float | None, str | None]:
    """Parse the shared --since Nd flag (e.g. "35d") into (since_ts, since_raw).

    since_ts is None when --since is absent; since_raw is the raw flag value
    (or None) so callers can derive their own display label. Exits 1 on a
    malformed value, embedding `subcommand` in the error text to match each
    subcommand's own --since error message.
    """
    since_raw: str | None = getattr(args, "since", None) or None
    since_ts: float | None = None
    if since_raw:
        try:
            days = float(since_raw.rstrip("d"))
            since_ts = time.time() - days * 86400
        except ValueError:
            print(f"{subcommand}: --since: expected Nd like '35d', got {since_raw!r}", file=sys.stderr)
            sys.exit(1)
    return since_ts, since_raw


def _iso_date(s: str) -> str:
    """argparse type: validate a YYYY-MM-DD date string."""
    try:
        datetime.strptime(s, "%Y-%m-%d")
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a valid YYYY-MM-DD date: {s!r}") from None
    return s


def _parse_absolute_window_args(
    args: argparse.Namespace,
    subcommand: str,
    since_attr: str = "since",
    until_attr: str = "until",
) -> tuple[float | None, float | None]:
    """Parse a pair of inclusive-day absolute --since/--until DATE flags into (since_ts, until_epoch).

    since_attr/until_attr name the args.Namespace attributes to read, since
    not every caller's argparse dest matches the "since"/"until" default
    (e.g. cmd_subagent_mix's since_date/until_date). subcommand is accepted
    for signature symmetry with _parse_since_nd_arg but is otherwise unused
    here: this helper has no malformed-value error path of its own to label.
    That relies on argparse's own type=_iso_date having already validated
    whichever attr the caller both declares that way on its own
    argparse.add_argument and actually consumes from this function's return.
    cmd_reviewer_yield is the one exception: its --since is the untyped
    Nd-relative flag _parse_since_nd_arg parses separately, and its call
    discards this function's since_ts half of the return entirely.
    Both bounds default to None when their flag is absent.
    """
    since_str: str | None = getattr(args, since_attr, None) or None
    until_str: str | None = getattr(args, until_attr, None) or None
    since_ts: float | None = _parse_ts(f"{since_str}T00:00:00Z") if since_str else None
    # Inclusive-day boundary: compute start of the *next* day and compare with strict <.
    # Adding 86400 seconds covers the entire until-day at any sub-second precision.
    until_epoch: float | None = None
    if until_str:
        day_start = _parse_ts(f"{until_str}T00:00:00Z")
        if day_start is not None:
            until_epoch = day_start + 86400
    return since_ts, until_epoch
