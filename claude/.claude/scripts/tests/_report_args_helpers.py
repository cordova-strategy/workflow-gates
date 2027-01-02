"""Builders for the args objects that tests pass to transcript-analysis command functions."""
from __future__ import annotations


def _cost_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    since: str | None = None,
    top: int = 20,
    no_redact: bool = False,
    extra_config_dirs: list[str] | None = None,
    by_project: bool = False,
    branches: str | None = None,
    summary: bool = False,
    share_only: bool = False,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
        "top": top,
        "no_redact": no_redact,
        "extra_config_dirs": extra_config_dirs,
        "by_project": by_project,
        "branches": branches,
        "summary": summary,
        "share_only": share_only,
    })()


def _cost_ledger_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    record: bool = False,
    force: str | None = None,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "record": record,
        "force": force,
    })()


def _cost_trend_args(
    *, projects: str = "*", this_repo: bool = False, extra_config_dirs: list[str] | None = None,
) -> object:
    return type("A", (), {
        "projects": projects, "this_repo": this_repo, "extra_config_dirs": extra_config_dirs,
    })()


def _context_distribution_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    since: str | None = None,
    no_redact: bool = False,
    extra_config_dirs: list[str] | None = None,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
        "no_redact": no_redact,
        "extra_config_dirs": extra_config_dirs,
    })()


def _scope_since_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    since: str | None = None,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
    })()


def _scope_no_redact_extra_dirs_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    no_redact: bool = False,
    extra_config_dirs: list[str] | None = None,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "no_redact": no_redact,
        "extra_config_dirs": extra_config_dirs,
    })()


def _correction_candidates_args(
    *,
    projects: str | None = "*",
    this_repo: bool = False,
    since: str | None = None,
    until: str | None = None,
    truncate_chars: int = 2000,
    out: str | None = None,
    preview: bool = False,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
        "until": until,
        "truncate_chars": truncate_chars,
        "out": out,
        "preview": preview,
    })()


def _audit_routing_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    since: str | None = None,
    top: int = 20,
    redact: bool = False,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
        "top": top,
        "redact": redact,
    })()


def _reviewer_yield_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    since: str | None = None,
    until: str | None = None,
    redact: bool = False,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "since": since,
        "until": until,
        "redact": redact,
    })()


def _review_trace_args(
    *,
    projects: str = "*",
    this_repo: bool = False,
    branches: str | None = None,
    since: str | None = None,
    until: str | None = None,
    deny_only: bool = False,
    deny_summary: bool = False,
    skill: str | None = None,
    omit_plan_review_spawns: bool = False,
) -> object:
    return type("A", (), {
        "projects": projects,
        "this_repo": this_repo,
        "branches": branches,
        "since": since,
        "until": until,
        "deny_only": deny_only,
        "deny_summary": deny_summary,
        "skill": skill,
        "omit_plan_review_spawns": omit_plan_review_spawns,
    })()
