"""Tests for the review-marks runner. A fake `direnv` and a fake `claude` on a `tmp_path`-only `PATH` stand in for
the real ones, so no test launches either.
"""
from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest
import run_review_marks
from replay_bench import account
from review_marks_test_helpers import (
    PATCH_NEAR_AND_FAR,
    case_dir,
    key_path,
    result_path,
    results_root,
    use_two_roots,
    write_case,
    write_key,
)

RULE_TEXT = "SYNTHETIC-RULE: fix what matters.\n"

# The settings an account can need to reach its provider.
ROUTE_EXPORTS = {
    "ANTHROPIC_SYNTHETIC_ROUTE": "/nonexistent/route.sock",
    "HTTPS_PROXY": "http://proxy.invalid:8080",
    "NODE_EXTRA_CA_CERTS": "/nonexistent/ca.pem",
}

# The fake handles `exec DIR COMMAND...` only, with COMMAND's first word an absolute path. It adds the plan's exports
# for DIR in place of loading an `.envrc`, and first reads all of its stdin, as a command in one can.
_FAKE_DIRENV = """\
import json, os, pathlib, sys, time
here = pathlib.Path(__file__).resolve().parent
plan = json.loads((here / "direnv.json").read_text())
if sys.argv[1] != "exec":
    sys.exit("fake direnv: only exec is supported")
repo, command = sys.argv[2], sys.argv[3:]
with open(here / "events.jsonl", "a") as events:
    events.write(json.dumps({"program": "direnv", "env": dict(os.environ), "cwd": os.getcwd()}) + "\\n")
sys.stdin.read()
behavior = plan["behaviors"].get(repo, {})
time.sleep(behavior.get("sleep_s", 0))
if "exit" in behavior:
    print("SECRET-ENVRC-ERROR", file=sys.stderr)
    sys.exit(behavior["exit"])
if "output" in behavior:
    print(behavior["output"])
    sys.exit(0)
os.execve(command[0], command, {**os.environ, **plan["exports"].get(repo, {})})
"""

# The fake writes its stdin's hash wherever a planned event holds `@STDIN-SHA@`, which ties a reply to its prompt.
_FAKE_CLAUDE = """\
import hashlib, json, os, pathlib, sys, time
here = pathlib.Path(__file__).resolve().parent
plan = json.loads((here / "plan.json").read_text())
def log(**fields):
    with open(here / "events.jsonl", "a") as events:
        events.write(json.dumps({**fields, "env": dict(os.environ), "cwd": os.getcwd()}) + "\\n")
if sys.argv[1:] == ["--version"]:
    log(program="claude-version")
    print(plan["version_output"])
    sys.exit(plan["version_exit"])
stdin = sys.stdin.read()
log(program="claude", argv=sys.argv[1:], stdin=stdin, cwd_entries=os.listdir())
time.sleep(plan["sleep_s"])
print(plan["stderr"], file=sys.stderr)
for event in plan["events"]:
    print(json.dumps(event).replace("@STDIN-SHA@", hashlib.sha256(stdin.encode()).hexdigest()))
sys.exit(plan["exit"])
"""


def reply_events(text: str, *, tools: tuple[str, ...] = (), used_tool: str | None = None) -> list[dict]:
    """The stream-json shapes the Agent SDK reference documents for `system`/`init`, assistant and `result`."""
    content = [{"type": "text", "text": text}]
    if used_tool is not None:
        content.append({"type": "tool_use", "name": used_tool, "input": {}})
    return [
        {"type": "system", "subtype": "init", "tools": list(tools), "mcp_servers": [], "model": "model-resolved"},
        {"type": "assistant", "message": {"content": content}},
        {"type": "result", "subtype": "success", "is_error": False, "result": text},
    ]


def write_program(path: Path, script: str) -> None:
    path.write_text(f"#!{sys.executable} -I\n{script}")
    path.chmod(0o755)


class Bench:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path = tmp_path
        self.root, self.other_root = use_two_roots(monkeypatch, tmp_path)
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        for name, script in (("claude", _FAKE_CLAUDE), ("direnv", _FAKE_DIRENV)):
            write_program(self.bin / name, script)
        # Only the fakes' directory is on PATH, so a broken fake cannot fall through to an installed program.
        monkeypatch.setenv("PATH", str(self.bin))
        self.respond(reply_events("Reasoning.\nVerdict: fix"))
        self.rule_file = tmp_path / "rule.md"
        self.rule_file.write_text(RULE_TEXT)
        # Each repo's `.envrc` exports its account's config dir, unless the repo is absent here.
        self.account_of_repo: dict[str, Path] = {}
        self.envrc_exports: dict[str, dict[str, str]] = {}
        self.direnv_behaviors: dict[str, dict] = {}

    def add_case(
        self, item: str = "item-01", *, root: Path | None = None, repo_dir: str = "repo-dir", account_root: Path | None = None,
        key_fields: dict | None = None, **case_fields,
    ) -> Path:
        root = root or self.root
        repo = self.tmp_path / "checkouts" / repo_dir
        write_case(root, repo_dir, item, **case_fields)
        write_key(root, repo_dir, item, repo=str(repo), **(key_fields or {}))
        self.account_of_repo[str(repo)] = account_root or root
        return repo

    def respond(
        self, events: list[dict], *, exit_status: int = 0, sleep_s: float = 0, stderr: str = "",
        version_output: str = "999.0.0 (Claude Code)", version_exit: int = 0,
    ) -> None:
        (self.bin / "plan.json").write_text(json.dumps({
            "events": events, "exit": exit_status, "sleep_s": sleep_s, "stderr": stderr,
            "version_output": version_output, "version_exit": version_exit,
        }))

    def events(self) -> list[dict]:
        """Every launch of a fake, in order."""
        log = self.bin / "events.jsonl"
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    def launches(self, program: str) -> list[dict]:
        return [event for event in self.events() if event["program"] == program]

    def calls(self) -> list[dict]:
        return self.launches("claude")

    def run(self, *extra: str, arm: str = "arm-a") -> int:
        exports = {
            repo: {"CLAUDE_CONFIG_DIR": str(config_dir)} for repo, config_dir in self.account_of_repo.items()
        }
        for repo, repo_exports in self.envrc_exports.items():
            exports[repo] = {**exports.get(repo, {}), **repo_exports}
        (self.bin / "direnv.json").write_text(json.dumps({"exports": exports, "behaviors": self.direnv_behaviors}))
        return run_review_marks.main(["--arm", arm, "--rule-file", str(self.rule_file), "--model", "model-x", *extra])

    def record(self, *, root: Path | None = None, repo_dir: str = "repo-dir", item: str = "item-01", rep: int = 1,
               arm: str = "arm-a") -> dict:
        return json.loads(result_path(root or self.root, arm, repo_dir, item, rep).read_text())


@pytest.fixture
def bench(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Bench:
    return Bench(tmp_path, monkeypatch)


class TestDryRun:
    def test_the_default_run_launches_no_process_and_prints_only_counts(self, bench, capsys):
        repo = bench.add_case(
            repo_dir="SECRET-REPO-DIR", finding="SECRET-FINDING",
            key_fields={"cluster": "SECRET-CLUSTER", "project": "SECRET-PROJECT"},
        )

        assert bench.run("--reps", "3") == 0

        output = capsys.readouterr()
        assert bench.events() == []
        assert not results_root(bench.root).exists()
        assert "cases selected: 1" in output.out
        assert "model calls planned: 3" in output.out
        for private in ("SECRET-FINDING", "SECRET-CLUSTER", str(repo), "SECRET-REPO-DIR", "SECRET-PROJECT"):
            assert private not in output.out + output.err

    def test_an_unreadable_case_is_counted_and_not_named(self, bench, capsys):
        bench.add_case("item-01")
        bench.add_case("item-02", repo_dir="SECRET-REPO-DIR", source="no-line-range")

        assert bench.run() == 0

        output = capsys.readouterr()
        assert "cases selected: 1" in output.out
        assert "cases skipped as unreadable: 1" in output.out
        assert "SECRET-REPO-DIR" not in output.out + output.err

    def test_project_limits_the_run_to_that_projects_cases(self, bench, capsys):
        bench.add_case("item-01", key_fields={"project": "project-alpha"})
        bench.add_case("item-02", key_fields={"project": "project-beta"})

        assert bench.run("--project", "project-beta", "--execute") == 0

        assert len(bench.calls()) == 1
        assert result_path(bench.root, "arm-a", "repo-dir", "item-02", 1).is_file()
        assert not result_path(bench.root, "arm-a", "repo-dir", "item-01", 1).exists()

    def test_a_project_value_that_matches_no_case_is_refused(self, bench, capsys):
        bench.add_case(key_fields={"project": "project-alpha"})

        assert bench.run("--project", "project-mistyped", "--execute") == 2

        assert bench.calls() == []
        assert "1 --project value(s) matched no case" in capsys.readouterr().err


class TestExecute:
    def test_a_verdict_is_recorded_owner_only_under_the_cases_own_root(self, bench, capsys):
        repo = bench.add_case(
            root=bench.other_root, repo_dir="SECRET-REPO-DIR", finding="SECRET-FINDING",
            key_fields={"project": "SECRET-PROJECT"},
        )
        bench.respond(reply_events("SECRET-REASONING\nVerdict: not"))

        assert bench.run("--execute", "--model", "model-x") == 0

        record = bench.record(root=bench.other_root, repo_dir="SECRET-REPO-DIR")
        assert record["status"] == "ok"
        assert record["verdict"] == "not"
        assert record["model"] == "model-x"
        assert record["resolved_model"] == "model-resolved"
        assert record["arm"] == "arm-a"
        assert record["rule_sha256"] == hashlib.sha256(RULE_TEXT.encode()).hexdigest()
        assert "SECRET-REASONING" in record["output"]
        path = result_path(bench.other_root, "arm-a", "SECRET-REPO-DIR", "item-01", 1)
        assert stat.S_IMODE(path.stat().st_mode) == 0o600
        for directory in (path.parent, path.parent.parent, results_root(bench.other_root)):
            assert stat.S_IMODE(directory.stat().st_mode) == 0o700
        assert not results_root(bench.root).exists()
        printed = "".join(capsys.readouterr())
        for private in ("SECRET-FINDING", "SECRET-REASONING", str(repo), "SECRET-REPO-DIR", "SECRET-PROJECT"):
            assert private not in printed

    def test_each_call_launches_under_its_own_cases_account_and_files_the_reply_there(self, bench):
        bench.add_case("item-01", repo_dir="repo-one", finding="FINDING-ONE")
        bench.add_case("item-02", root=bench.other_root, repo_dir="repo-two", finding="FINDING-TWO")
        bench.respond(reply_events("@STDIN-SHA@\nVerdict: fix"))

        assert bench.run("--execute") == 0

        calls = bench.calls()
        assert len(calls) == 2
        for root, repo_dir, item, finding in (
            (bench.root, "repo-one", "item-01", "FINDING-ONE"),
            (bench.other_root, "repo-two", "item-02", "FINDING-TWO"),
        ):
            (call,) = [call for call in calls if finding in call["stdin"]]
            assert call["env"]["CLAUDE_CONFIG_DIR"] == str(root)
            record = bench.record(root=root, repo_dir=repo_dir, item=item)
            assert record["output"] == f"{hashlib.sha256(call['stdin'].encode()).hexdigest()}\nVerdict: fix"

    def test_the_model_gets_case_and_rule_on_stdin_and_nothing_from_the_key(self, bench):
        repo = bench.add_case(
            finding="SYNTHETIC-FINDING", source="src/widget.py:10-11", excerpt="10: SYNTHETIC-EXCERPT\n",
            hunks=PATCH_NEAR_AND_FAR,
            key_fields={
                "mark": "not", "tier": "not-fyi", "label_flags": ["KEY-FLAG"], "stratum": "KEY-STRATUM",
                "logged_disposition": "DEFER", "project": "KEY-PROJECT", "cluster": "KEY-CLUSTER",
            },
        )

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        for allowed in ("SYNTHETIC-FINDING", "src/widget.py:10-11", "SYNTHETIC-EXCERPT", "added_near", "SYNTHETIC-RULE"):
            assert allowed in call["stdin"]
        assert "added_far" not in call["stdin"]
        sent = call["stdin"] + json.dumps(call["argv"])
        for from_key in ("KEY-FLAG", "KEY-STRATUM", "KEY-PROJECT", "KEY-CLUSTER", "not-fyi", "DEFER", str(repo)):
            assert from_key not in sent
        assert "SYNTHETIC-FINDING" not in json.dumps(call["argv"])

    def test_no_key_field_but_the_repo_changes_what_the_model_gets(self, bench):
        bench.add_case()
        assert bench.run("--execute") == 0
        path = key_path(bench.root, "repo-dir", "item-01")
        changed = {
            "item": 9, "mark": "not", "tier": "other-tier", "label_flags": ["other-flag"], "stratum": "other-stratum",
            "logged_disposition": "DEFER", "project": "other-project", "cluster": "other-cluster",
        }
        path.write_text(json.dumps({**json.loads(path.read_text()), **changed}))

        assert bench.run("--execute", arm="arm-b") == 0

        first, second = bench.calls()
        assert (first["stdin"], first["argv"]) == (second["stdin"], second["argv"])

    def test_an_undeclared_case_field_or_file_never_reaches_the_model(self, bench):
        bench.add_case()
        directory = case_dir(bench.root, "repo-dir", "item-01")
        (directory / "finding.json").write_text(json.dumps(
            {"finding": "SYNTHETIC-FINDING", "source": "src/widget.py:10-11", "mark": "DECOY-FIELD"},
        ))
        (directory / "notes.txt").write_text("DECOY-FILE")

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        sent = call["stdin"] + json.dumps(call["argv"])
        assert "DECOY-FIELD" not in sent
        assert "DECOY-FILE" not in sent

    def test_the_model_process_has_tools_customizations_and_file_mentions_off(self, bench):
        bench.add_case(root=bench.other_root)

        assert bench.run("--execute", "--model", "model-x") == 0

        (call,) = bench.calls()
        argv = call["argv"]
        assert argv[argv.index("-p") + 1] == "Do the task described in the piped text."
        assert argv[argv.index("--system-prompt") + 1] == (
            "You judge one code-review finding at a time. You have no tools. Use only the text you are given."
        )
        assert argv[argv.index("--output-format") + 1] == "stream-json"
        assert "--verbose" in argv
        assert argv[argv.index("--tools") + 1:] == [""]
        assert argv[argv.index("--disallowedTools") + 1] == "*"
        assert argv[argv.index("--permission-mode") + 1] == "dontAsk"
        for flag in ("-p", "--safe-mode", "--strict-mcp-config", "--no-session-persistence", "--disable-slash-commands"):
            assert flag in argv
        assert argv[argv.index("--model") + 1] == "model-x"
        assert argv[argv.index("--effort") + 1] == "high"
        assert call["env"]["CLAUDE_CONFIG_DIR"] == str(bench.other_root)
        assert call["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"] == "1"
        assert "TRANSCRIPT_CONFIG_DIRS_FILE" not in call["env"]
        assert call["cwd_entries"] == []
        for config_dir in (bench.root, bench.other_root):
            assert not Path(call["cwd"]).resolve().is_relative_to(config_dir.resolve())

    def test_truncated_hunks_are_recorded_on_the_result(self, bench):
        long_lines = "".join(f"+{'x' * 200}{number}\n" for number in range(400))
        bench.add_case(hunks=f"@@ -10,0 +10,400 @@\n{long_lines}", source="src/widget.py:10-11")

        assert bench.run("--execute") == 0

        assert bench.record()["hunks"] == {"total": 1, "near": 1, "sent": 1, "truncated": True}

    def test_a_reply_without_a_verdict_line_is_recorded_as_unparsed_and_not_retried(self, bench, capsys):
        bench.add_case()
        bench.respond(reply_events("I cannot decide."))

        assert bench.run("--execute") == 0
        assert bench.run("--execute") == 0

        assert bench.record()["status"] == "unparsed"
        assert bench.record()["verdict"] is None
        assert len(bench.calls()) == 1
        assert "unparsed: 1" in capsys.readouterr().out

    def test_a_rerun_skips_answered_reps_and_adds_only_the_missing_ones(self, bench):
        bench.add_case()

        assert bench.run("--execute") == 0
        assert bench.run("--execute", "--reps", "2") == 0

        assert len(bench.calls()) == 2
        assert bench.record(rep=2)["verdict"] == "fix"

    def test_a_rerun_that_resolves_to_another_model_stops_after_one_call(self, bench, capsys):
        bench.add_case("item-01")
        assert bench.run("--execute") == 0
        earlier = bench.record()
        bench.add_case("item-02")
        bench.add_case("item-03")
        events = reply_events("Verdict: fix")
        events[0]["model"] = "model-resolved-later"
        bench.respond(events)

        assert bench.run("--execute") == 2

        assert len(bench.calls()) == 2
        assert bench.record() == earlier
        record = bench.record(item="item-02")
        assert (record["status"], record["verdict"]) == ("failed", None)
        assert not result_path(bench.root, "arm-a", "repo-dir", "item-03", 1).exists()
        output = capsys.readouterr()
        assert "stopped at r1/p1/item-02 rep 1: " in output.err
        assert "model-resolved" not in output.out + output.err

    @pytest.mark.parametrize(
        ("events", "exit_status"),
        [
            (reply_events("Verdict: fix"), 1),
            ([{"type": "system", "subtype": "init", "tools": [], "mcp_servers": []}], 0),
            (reply_events("Verdict: fix")[1:], 0),
            (reply_events(""), 0),
            (reply_events(" \n"), 0),
        ],
        ids=["nonzero-exit", "no-result-event", "no-init-event", "empty-result", "blank-result"],
    )
    def test_a_failed_call_is_recorded_as_failed_and_retried(self, bench, events, exit_status):
        bench.add_case()
        bench.respond(events, exit_status=exit_status)

        assert bench.run("--execute") == 1
        assert bench.record()["status"] == "failed"
        assert bench.record()["verdict"] is None

        bench.respond(reply_events("Verdict: fix"))
        assert bench.run("--execute") == 0
        assert bench.record()["status"] == "ok"

    def test_an_error_result_is_failed_and_keeps_the_clis_text_off_stdout(self, bench, capsys):
        bench.add_case()
        events = reply_events("SECRET-API-ERROR\nVerdict: fix")
        events[-1]["is_error"] = True
        bench.respond(events)

        assert bench.run("--execute") == 1

        record = bench.record()
        assert (record["status"], record["verdict"]) == ("failed", None)
        assert "SECRET-API-ERROR" in record["output"]
        assert "SECRET-API-ERROR" not in "".join(capsys.readouterr())

    def test_a_call_past_the_timeout_is_recorded_as_timeout_and_retried(self, bench, capsys):
        bench.add_case()
        bench.respond(reply_events("Verdict: fix"), sleep_s=60)

        assert bench.run("--execute", "--timeout-s", "1") == 1
        assert bench.record()["status"] == "timeout"
        capsys.readouterr()

        bench.respond(reply_events("Verdict: fix"))
        assert bench.run("--execute") == 0

        # The fake's call log is no measure here: the timeout can kill it before it writes its first entry.
        assert "model calls made: 1" in capsys.readouterr().out
        assert bench.record()["status"] == "ok"

    def test_the_hash_of_what_is_sent_apart_from_the_rule_changes_with_the_case_only(self, bench):
        bench.add_case()
        assert bench.run("--execute") == 0
        bench.rule_file.write_text("another rule\n")
        assert bench.run("--execute", arm="arm-b") == 0
        bench.add_case(finding="ANOTHER-FINDING")
        assert bench.run("--execute", arm="arm-c") == 0

        first, other_rule, other_case = (bench.record(arm=arm) for arm in ("arm-a", "arm-b", "arm-c"))

        assert first["prompt_sha256"] != other_rule["prompt_sha256"]
        assert first["unruled_prompt_sha256"] == other_rule["unruled_prompt_sha256"]
        assert other_case["unruled_prompt_sha256"] != other_rule["unruled_prompt_sha256"]

    def test_calls_go_rep_by_rep(self, bench):
        bench.add_case("item-01", finding="FINDING-ONE")
        bench.add_case("item-02", finding="FINDING-TWO")

        assert bench.run("--execute", "--reps", "2") == 0

        sent = ["FINDING-ONE" if "FINDING-ONE" in call["stdin"] else "FINDING-TWO" for call in bench.calls()]
        assert sent == ["FINDING-ONE", "FINDING-TWO", "FINDING-ONE", "FINDING-TWO"]

    def test_a_failed_record_keeps_the_clis_stderr_and_stdout_does_not(self, bench, capsys):
        bench.add_case()
        bench.respond([], exit_status=1, stderr="SECRET-CLI-STDERR")

        assert bench.run("--execute") == 1

        assert "SECRET-CLI-STDERR" in bench.record()["stderr_tail"]
        assert "SECRET-CLI-STDERR" not in "".join(capsys.readouterr())

    def test_an_unreadable_rule_file_is_refused_without_printing_its_path(self, bench, capsys):
        bench.add_case()
        bench.rule_file = bench.tmp_path / "SECRET-DIRECTORY" / "rule.md"

        assert bench.run("--execute") == 2

        output = capsys.readouterr()
        assert "--rule-file is unreadable" in output.err
        assert "SECRET-DIRECTORY" not in output.out + output.err
        assert bench.events() == []

    @pytest.mark.parametrize("value", ["0", "-1", "nan", "inf"])
    def test_a_direnv_timeout_that_is_not_a_positive_finite_number_is_refused(self, bench, capsys, value):
        bench.add_case()

        with pytest.raises(SystemExit) as raised:
            bench.run("--execute", "--direnv-timeout-s", value)

        assert raised.value.code == 2
        assert "must be a finite number > 0" in capsys.readouterr().err


class TestLaunchEnvironment:
    def test_route_proxy_and_ca_settings_from_the_repos_envrc_reach_its_call_unchanged(self, bench):
        repo = bench.add_case(root=bench.other_root)
        bench.envrc_exports[str(repo)] = ROUTE_EXPORTS

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        assert {name: call["env"].get(name) for name in ROUTE_EXPORTS} == ROUTE_EXPORTS

    def test_route_proxy_and_ca_settings_in_the_runners_shell_reach_no_call(self, bench, monkeypatch):
        for name, value in ROUTE_EXPORTS.items():
            monkeypatch.setenv(name, value)
        bench.add_case(repo_dir="repo-own")
        bench.add_case(root=bench.other_root, repo_dir="repo-other")

        assert bench.run("--execute") == 0

        calls = bench.calls()
        assert len(calls) == 2
        for call in calls:
            assert not ROUTE_EXPORTS.keys() & call["env"].keys()

    def test_each_repos_call_gets_only_its_own_envrcs_exports(self, bench):
        first_repo = bench.add_case(repo_dir="repo-one", finding="FINDING-ONE")
        second_repo = bench.add_case(repo_dir="repo-two", finding="FINDING-TWO")
        bench.envrc_exports[str(first_repo)] = {"SYNTHETIC_ONE": "first"}
        bench.envrc_exports[str(second_repo)] = {"SYNTHETIC_TWO": "second"}

        assert bench.run("--execute") == 0

        calls = bench.calls()
        assert len(calls) == 2
        for finding, own, other in (
            ("FINDING-ONE", ("SYNTHETIC_ONE", "first"), "SYNTHETIC_TWO"),
            ("FINDING-TWO", ("SYNTHETIC_TWO", "second"), "SYNTHETIC_ONE"),
        ):
            (call,) = [call for call in calls if finding in call["stdin"]]
            assert call["env"][own[0]] == own[1]
            assert other not in call["env"]

    def test_an_envrc_cannot_turn_attachments_on(self, bench):
        repo = bench.add_case()
        bench.envrc_exports[str(repo)] = {"CLAUDE_CODE_DISABLE_ATTACHMENTS": "0"}

        assert bench.run("--execute") == 0

        (version_check,) = bench.launches("claude-version")
        (call,) = bench.calls()
        assert version_check["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"] == "1"
        assert call["env"]["CLAUDE_CODE_DISABLE_ATTACHMENTS"] == "1"

    def test_an_envrcs_effort_level_reaches_no_call(self, bench):
        repo = bench.add_case()
        bench.envrc_exports[str(repo)] = {"CLAUDE_CODE_EFFORT_LEVEL": "low"}

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        assert "CLAUDE_CODE_EFFORT_LEVEL" not in call["env"]

    @pytest.mark.parametrize("exported", [{}, {"CLAUDE_CONFIG_DIR": ""}], ids=["unset", "empty"])
    def test_a_repo_with_no_config_dir_runs_the_cases_stored_under_the_home_default(self, bench, monkeypatch, exported):
        default_root = bench.tmp_path / "home" / ".claude"
        default_root.mkdir()
        monkeypatch.setenv("CLAUDE_CONFIG_DIR", str(default_root))  # the runner's own, so the store is discovered
        repo = bench.add_case(root=default_root)
        del bench.account_of_repo[str(repo)]
        bench.envrc_exports[str(repo)] = exported

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        assert "CLAUDE_CONFIG_DIR" not in call["env"]

    def test_the_version_check_and_the_call_get_the_same_environment(self, bench):
        repo = bench.add_case()
        bench.envrc_exports[str(repo)] = ROUTE_EXPORTS

        assert bench.run("--execute") == 0

        (version_check,) = bench.launches("claude-version")
        (call,) = bench.calls()
        assert version_check["env"] == call["env"]

    def test_each_listed_shell_variable_reaches_the_capture_and_the_call(self, bench, monkeypatch):
        shell_temporary_directory = bench.tmp_path / "shell-tmp"
        shell_temporary_directory.mkdir()
        shell = {
            "PATH": str(bench.bin), "HOME": str(bench.tmp_path / "home"), "USER": "synthetic-user",
            "LOGNAME": "synthetic-logname", "SHELL": "/nonexistent/shell", "TMPDIR": str(shell_temporary_directory),
            "LANG": "en_US.UTF-8", "LC_ALL": "en_GB.UTF-8", "LC_CTYPE": "C.UTF-8",
        }
        for name, value in shell.items():
            monkeypatch.setenv(name, value)
        bench.add_case()

        assert bench.run("--execute") == 0

        (capture,) = bench.launches("direnv")
        (call,) = bench.calls()
        assert {name: capture["env"].get(name) for name in shell} == shell
        assert {name: call["env"].get(name) for name in shell} == shell

    def test_one_repo_is_captured_once_before_its_first_call(self, bench):
        bench.add_case("item-01")
        bench.add_case("item-02")

        assert bench.run("--execute", "--reps", "2") == 0

        events = bench.events()
        assert [event["program"] for event in events] == ["direnv", "claude-version", *["claude"] * 4]
        assert len({event["cwd"] for event in events}) == 1

    def test_what_an_envrc_reads_from_stdin_is_not_the_prompt(self, bench):
        bench.add_case()
        bench.respond(reply_events("@STDIN-SHA@\nVerdict: fix"))

        assert bench.run("--execute") == 0

        record = bench.record()
        assert record["output"] == f"{record['prompt_sha256']}\nVerdict: fix"

    def test_a_claude_on_a_path_entry_the_envrc_adds_never_runs(self, bench):
        repo = bench.add_case()
        project_bin = bench.tmp_path / "project-bin"
        project_bin.mkdir()
        marker = bench.tmp_path / "project-claude-ran"
        write_program(project_bin / "claude", f"import pathlib\npathlib.Path({str(marker)!r}).touch()\n")
        bench.envrc_exports[str(repo)] = {"PATH": f"{project_bin}{os.pathsep}{bench.bin}"}

        assert bench.run("--execute") == 0

        assert not marker.exists()
        assert len(bench.launches("claude-version")) == 1
        assert len(bench.calls()) == 1

    def test_a_secret_from_the_envrc_is_neither_printed_nor_recorded(self, bench, capsys):
        repo = bench.add_case()
        bench.envrc_exports[str(repo)] = {"SYNTHETIC_TOKEN": "SECRET-TOKEN"}

        assert bench.run("--execute") == 0

        (call,) = bench.calls()
        assert call["env"]["SYNTHETIC_TOKEN"] == "SECRET-TOKEN"
        assert "SECRET-TOKEN" not in json.dumps(call["argv"])
        assert "SECRET-TOKEN" not in "".join(capsys.readouterr())
        records = [path for path in results_root(bench.root).rglob("*") if path.is_file()]
        assert records
        assert not any("SECRET-TOKEN" in path.read_text() for path in records)

    def test_a_version_at_the_minimum_is_accepted(self, bench):
        bench.add_case()
        bench.respond(reply_events("Verdict: fix"), version_output=".".join(map(str, account.MIN_CLI_VERSION)))

        assert bench.run("--execute") == 0

        assert len(bench.calls()) == 1


class TestRefusals:
    def assert_refused_without_a_call(self, bench, capsys, repo: Path, reason: str) -> None:
        assert bench.run("--execute") == 2

        output = capsys.readouterr()
        assert f"refused r1/p1/item-01: {reason}" in output.err
        assert "cases refused: 1" in output.out
        assert "SECRET" not in output.out + output.err
        assert str(repo) not in output.out + output.err
        assert bench.calls() == []
        assert not results_root(bench.root).exists()

    @pytest.mark.parametrize(
        ("behavior", "reason"),
        [
            ({"exit": 1}, "the repo's environment capture failed with exit 1"),
            ({"output": "SECRET-NOT-JSON"}, "the repo's environment capture did not parse"),
            ({"output": '["SECRET-LIST"]'}, "the repo's environment capture did not parse"),
            ({"output": '{"SECRET_NAME": 1}'}, "the repo's environment capture did not parse"),
        ],
        ids=["blocked-envrc", "not-json", "not-an-object", "value-not-text"],
    )
    def test_a_failed_capture_is_refused_as_a_failure_class(self, bench, capsys, behavior, reason):
        repo = bench.add_case()
        bench.direnv_behaviors[str(repo)] = behavior

        self.assert_refused_without_a_call(bench, capsys, repo, reason)

    def test_a_capture_past_the_direnv_timeout_is_refused(self, bench, capsys):
        repo = bench.add_case()
        # Shorter than the default timeout, so the capture succeeds if the option is ignored.
        bench.direnv_behaviors[str(repo)] = {"sleep_s": 5}

        assert bench.run("--execute", "--direnv-timeout-s", "1") == 2

        assert "the repo's environment capture timed out" in capsys.readouterr().err
        assert bench.calls() == []

    def test_a_direnv_that_cannot_start_is_refused(self, bench, capsys):
        repo = bench.add_case()
        (bench.bin / "direnv").unlink()

        self.assert_refused_without_a_call(
            bench, capsys, repo, "the repo's environment capture could not run: FileNotFoundError",
        )

    @pytest.mark.parametrize(
        ("version_output", "version_exit", "reason"),
        [
            ("2.0.0 SECRET", 0, "claude on PATH is older than"),
            ("SECRET-NOT-A-VERSION", 0, "claude --version printed a version this runner cannot parse"),
            ("999.0.0 SECRET", 1, "claude --version failed with exit 1"),
        ],
        ids=["old", "unparseable", "failed"],
    )
    def test_an_unusable_claude_version_is_refused(self, bench, capsys, version_output, version_exit, reason):
        repo = bench.add_case()
        bench.respond(reply_events("Verdict: fix"), version_output=version_output, version_exit=version_exit)

        self.assert_refused_without_a_call(bench, capsys, repo, reason)

    @pytest.mark.parametrize(
        ("config_dir_value", "reason"),
        [
            ("other-root", "its repo launches under a config dir other than the one that stores it"),
            # Relative, and from the runner's working directory it names the storing root.
            ("config-one", "its repo's CLAUDE_CONFIG_DIR is not an absolute path"),
            (None, "its repo launches under a config dir other than the one that stores it"),
        ],
        ids=["another-config-dir", "relative", "unset"],
    )
    def test_an_envrc_that_does_not_name_the_storing_config_dir_is_refused(
        self, bench, capsys, monkeypatch, config_dir_value, reason,
    ):
        monkeypatch.chdir(bench.tmp_path)
        repo = bench.add_case()
        if config_dir_value is None:
            del bench.account_of_repo[str(repo)]
        else:
            value = str(bench.other_root) if config_dir_value == "other-root" else config_dir_value
            bench.envrc_exports[str(repo)] = {"CLAUDE_CONFIG_DIR": value}

        self.assert_refused_without_a_call(bench, capsys, repo, reason)

    @pytest.mark.parametrize(
        ("path_suffix", "message"),
        [(None, "claude is not on PATH"), (f"{os.pathsep}relative", "PATH holds an empty or relative entry")],
        ids=["no-claude", "relative-entry"],
    )
    def test_a_runner_path_that_cannot_name_claude_is_refused_before_any_launch(
        self, bench, capsys, monkeypatch, path_suffix, message,
    ):
        bench.add_case()
        if path_suffix is None:
            (bench.bin / "claude").unlink()
        else:
            monkeypatch.setenv("PATH", f"{bench.bin}{path_suffix}")

        assert bench.run("--execute") == 2

        assert message in capsys.readouterr().err
        assert bench.events() == []

    def test_a_case_whose_account_is_not_its_stores_root_is_refused_without_a_call(self, bench, capsys):
        bench.add_case("item-01", repo_dir="repo-mine")
        repo = bench.add_case("item-01", repo_dir="repo-theirs", account_root=bench.other_root)

        assert bench.run("--execute") == 2

        assert len(bench.calls()) == 1
        assert not (results_root(bench.root) / "arm-a" / "repo-theirs").exists()
        output = capsys.readouterr()
        assert "cases refused: 1" in output.out
        assert str(repo) not in output.out + output.err

    def test_one_repo_named_under_two_config_dirs_runs_only_for_the_one_it_launches_under(self, bench, capsys):
        bench.add_case(repo_dir="repo-shared")
        bench.add_case(root=bench.other_root, repo_dir="repo-shared", account_root=bench.root)

        assert bench.run("--execute") == 2

        (call,) = bench.calls()
        assert call["env"]["CLAUDE_CONFIG_DIR"] == str(bench.root)
        assert not results_root(bench.other_root).exists()
        assert "cases refused: 1" in capsys.readouterr().out

    @pytest.mark.parametrize("changed", ["rule", "model", "case", "system-prompt", "argument-prompt"])
    def test_an_arm_label_reused_with_another_input_is_refused_before_any_call(self, bench, monkeypatch, changed):
        bench.add_case()
        assert bench.run("--execute") == 0
        extra = []
        if changed == "rule":
            bench.rule_file.write_text("another rule\n")
        elif changed == "model":
            extra = ["--model", "model-y"]  # argparse keeps the last --model
        elif changed == "case":
            bench.add_case(finding="ANOTHER-FINDING")
        elif changed == "system-prompt":
            monkeypatch.setattr(run_review_marks, "SYSTEM_PROMPT", "another system prompt")
        else:
            monkeypatch.setattr(run_review_marks, "ARGV_PROMPT", "another argument prompt")

        assert bench.run("--execute", "--reps", "2", *extra) == 2

        assert len(bench.calls()) == 1

    def test_a_project_limited_rerun_with_a_changed_rule_is_refused_before_any_call(self, bench):
        bench.add_case("item-01", key_fields={"project": "project-alpha"})
        bench.add_case("item-02", key_fields={"project": "project-beta"})
        assert bench.run("--execute", "--project", "project-alpha") == 0
        bench.rule_file.write_text("another rule\n")

        assert bench.run("--execute", "--project", "project-beta") == 2

        assert len(bench.calls()) == 1

    @pytest.mark.parametrize(
        ("events", "tools"),
        [
            (reply_events("Verdict: fix", tools=("mcp__SECRET__lookup",)), ["mcp__SECRET__lookup"]),
            (reply_events("Verdict: fix", used_tool="mcp__SECRET__lookup"), ["mcp__SECRET__lookup"]),
            ([{"type": "system", "subtype": "init", "mcp_servers": []}, *reply_events("Verdict: fix")[1:]], []),
        ],
        ids=["tool-offered", "tool-used", "tool-list-missing"],
    )
    def test_a_session_with_tool_access_stops_the_run_and_records_a_failed_call(self, bench, capsys, events, tools):
        bench.add_case("item-01")
        bench.add_case("item-02")
        bench.respond(events)

        assert bench.run("--execute") == 2

        assert len(bench.calls()) == 1
        record = bench.record()
        assert (record["status"], record["verdict"], record["tools"]) == ("failed", None, tools)
        assert stat.S_IMODE(result_path(bench.root, "arm-a", "repo-dir", "item-01", 1).stat().st_mode) == 0o600
        assert not result_path(bench.root, "arm-a", "repo-dir", "item-02", 1).exists()
        output = capsys.readouterr()
        assert "stopped at r1/p1/item-01 rep 1: the model session offered or used a tool" in output.err
        assert "SECRET" not in output.out + output.err

        bench.respond(reply_events("Verdict: fix"))
        assert bench.run("--execute") == 0
        assert bench.record()["status"] == "ok"

    def test_the_end_conversation_tool_alone_is_allowed(self, bench):
        bench.add_case()
        bench.respond(reply_events("Verdict: fix", tools=("EndConversation",)))

        assert bench.run("--execute") == 0

    def test_a_hook_blocked_prompt_stops_the_run_and_names_the_case(self, bench, capsys):
        bench.add_case()
        bench.respond([{"type": "system", "prompt_submit_outcome": {"kind": "blocked_by_hook", "reason": "no"}}])

        assert bench.run("--execute") == 2

        assert not results_root(bench.root).exists()
        assert "stopped at r1/p1/item-01 rep 1: a hook blocked the claude -p prompt" in capsys.readouterr().err

    def test_a_filesystem_error_is_reported_without_the_path(self, bench, capsys):
        bench.add_case(repo_dir="SECRET-REPO-DIR")
        blocker = results_root(bench.root) / "arm-a" / "SECRET-REPO-DIR"
        blocker.parent.mkdir(parents=True)
        blocker.write_text("a file where the results directory belongs")

        assert bench.run("--execute") == 2

        output = capsys.readouterr()
        assert "stopped: FileExistsError" in output.err
        assert "SECRET-REPO-DIR" not in output.out + output.err

    @pytest.mark.parametrize("arm", ["../escape", "", ".hidden", "a/b"])
    def test_an_arm_label_that_is_not_a_plain_directory_name_is_refused(self, bench, arm):
        bench.add_case()

        with pytest.raises(SystemExit) as raised:
            bench.run("--execute", arm=arm)

        assert raised.value.code == 2
        assert bench.calls() == []
