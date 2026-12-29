"""Contract tests for helpers.installed_locale_where: the locale it returns and its fail-or-skip policy when none matches."""
from __future__ import annotations

import sys
from collections.abc import Callable

# module object for monkeypatch.setattr: installed_locale_where reads _installed_utf8_locale_names from it at call time
import helpers
import pytest
from helpers import (
    installed_locale_where,
    locale_that_counts_ideographic_space_as_space,
    locale_that_folds_ascii_capital_i_to_a_non_ascii_letter,
    locale_that_widens_ascii_ranges,
)

_ALWAYS_HOLDS = "true"
_NEVER_HOLDS = "false"


def test_installed_locale_where_returns_the_first_installed_locale_whose_condition_holds(monkeypatch) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["first.UTF-8", "second.UTF-8"])

    assert installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="unused") == "first.UTF-8"


def test_installed_locale_where_passes_the_probe_argument_to_the_condition_as_dollar_one(monkeypatch) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["only.UTF-8"])

    assert installed_locale_where('[ "$1" = "wanted" ]', "wanted", absent_message="unused") == "only.UTF-8"


def test_installed_locale_where_sets_lc_all_per_candidate_and_skips_a_candidate_whose_condition_fails(monkeypatch) -> None:
    monkeypatch.setenv("CI", "true")
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["plain.UTF-8", "wanted.UTF-8"])

    assert installed_locale_where('[ "$LC_ALL" = "wanted.UTF-8" ]', "x", absent_message="unused") == "wanted.UTF-8"


def _assert_locale_search_ends_in(expected_outcome: type[BaseException], search: Callable[[], str], match: str) -> None:
    """A search that skips where a failure is expected would report this test as skipped, so both outcomes are caught."""
    with pytest.raises((pytest.skip.Exception, pytest.fail.Exception), match=match) as outcome:
        search()

    assert outcome.type is expected_outcome


def test_installed_locale_where_fails_under_ci_when_no_installed_locale_matches(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", list)
    monkeypatch.setenv("CI", "true")

    _assert_locale_search_ends_in(
        pytest.fail.Exception,
        lambda: installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="no locale for the probe"),
        match="no locale for the probe; CI must provide one",
    )


def test_installed_locale_where_fails_under_ci_when_installed_locales_all_fail_the_condition(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["only.UTF-8"])
    monkeypatch.setenv("CI", "true")

    _assert_locale_search_ends_in(
        pytest.fail.Exception,
        lambda: installed_locale_where(_NEVER_HOLDS, "x", absent_message="no locale for the probe"),
        match="CI must provide one",
    )


def test_installed_locale_where_skips_under_ci_on_macos_for_a_behaviour_declared_absent_there(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["only.UTF-8"])
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("CI", "true")

    with pytest.raises(pytest.skip.Exception, match="no locale for the probe"):
        installed_locale_where(_NEVER_HOLDS, "x", absent_message="no locale for the probe", absent_on_macos=True)


@pytest.mark.parametrize(
    ("platform", "installed_names", "absent_on_macos"),
    [
        pytest.param("darwin", ["only.UTF-8"], False, id="macos-behaviour-not-declared-absent"),
        pytest.param("darwin", [], True, id="macos-declared-behaviour-with-no-installed-locale"),
        pytest.param("linux", ["only.UTF-8"], True, id="linux-behaviour-declared-absent-on-macos"),
    ],
)
def test_installed_locale_where_still_fails_under_ci_outside_the_declared_macos_case(
    monkeypatch, platform: str, installed_names: list[str], absent_on_macos: bool
) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: installed_names)
    monkeypatch.setattr(sys, "platform", platform)
    monkeypatch.setenv("CI", "true")

    _assert_locale_search_ends_in(
        pytest.fail.Exception,
        lambda: installed_locale_where(
            _NEVER_HOLDS, "x", absent_message="no locale for the probe", absent_on_macos=absent_on_macos
        ),
        match="CI must provide one",
    )


@pytest.mark.parametrize(
    ("find_locale", "expected_outcome"),
    [
        pytest.param(locale_that_widens_ascii_ranges, pytest.skip.Exception, id="widened-range-skips"),
        pytest.param(
            locale_that_folds_ascii_capital_i_to_a_non_ascii_letter, pytest.skip.Exception, id="folded-capital-i-skips"
        ),
        pytest.param(locale_that_counts_ideographic_space_as_space, pytest.fail.Exception, id="ideographic-space-fails"),
    ],
)
def test_each_locale_helper_skips_under_ci_on_macos_only_for_a_behaviour_macos_lacks(
    monkeypatch, find_locale: Callable[[], str], expected_outcome: type[BaseException]
) -> None:
    # The C locale shows none of the three behaviours, so each helper reaches its absent path.
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", lambda: ["C"])
    monkeypatch.setattr(sys, "platform", "darwin")
    monkeypatch.setenv("CI", "true")

    _assert_locale_search_ends_in(expected_outcome, find_locale, match="no installed locale")


def test_installed_locale_where_skips_outside_ci_when_no_installed_locale_matches(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", list)
    monkeypatch.delenv("CI", raising=False)

    with pytest.raises(pytest.skip.Exception, match="no locale for the probe"):
        installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="no locale for the probe")


def test_installed_locale_where_does_not_search_a_non_utf8_locale_by_default(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_locale_names", lambda: ["legacy.eucJP"])
    monkeypatch.delenv("CI", raising=False)

    with pytest.raises(pytest.skip.Exception, match="no locale for the probe"):
        installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="no locale for the probe")


def test_installed_locale_where_with_every_locale_returns_a_non_utf8_locale(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_locale_names", lambda: ["legacy.eucJP"])
    monkeypatch.delenv("CI", raising=False)

    assert installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="unused", every_locale=True) == "legacy.eucJP"


def test_installed_locale_where_with_skip_under_ci_skips_under_ci_when_no_installed_locale_matches(monkeypatch) -> None:
    monkeypatch.setattr(helpers, "_installed_utf8_locale_names", list)
    monkeypatch.setenv("CI", "true")

    # A `fail` would raise another exception type, so it cannot satisfy this.
    with pytest.raises(pytest.skip.Exception, match="no locale for the probe"):
        installed_locale_where(_ALWAYS_HOLDS, "x", absent_message="no locale for the probe", skip_under_ci=True)
