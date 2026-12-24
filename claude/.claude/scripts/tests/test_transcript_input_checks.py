"""The refusal exit and the not-bool integer checks the subcommands share."""
import pytest
from transcript_analysis import input_checks


class TestRefuse:
    def test_the_message_goes_to_stderr_as_given_and_the_exit_status_is_2(self, capsys):
        with pytest.raises(SystemExit) as exit_signal:
            input_checks.refuse("some-command: --page must be 1 or more")

        captured = capsys.readouterr()
        assert exit_signal.value.code == 2
        assert captured.err == "some-command: --page must be 1 or more\n"
        assert captured.out == ""

    def test_the_caller_may_give_another_exit_status(self, capsys):
        with pytest.raises(SystemExit) as exit_signal:
            input_checks.refuse("not usable", 1)

        assert exit_signal.value.code == 1
        assert capsys.readouterr().err == "not usable\n"


class TestIntegerChecks:
    @pytest.mark.parametrize(
        ("value", "expected_integer", "expected_non_negative"),
        [
            pytest.param(0, True, True, id="zero"),
            pytest.param(7, True, True, id="positive"),
            pytest.param(-1, True, False, id="negative"),
            pytest.param(True, False, False, id="true-is-not-1"),
            pytest.param(False, False, False, id="false-is-not-0"),
            pytest.param(1.0, False, False, id="float"),
            pytest.param("1", False, False, id="string"),
            pytest.param(None, False, False, id="null"),
            pytest.param([1], False, False, id="list"),
        ],
    )
    def test_a_bool_is_never_an_integer_and_only_a_non_negative_one_is_a_count(
        self, value, expected_integer, expected_non_negative,
    ):
        assert input_checks.is_integer(value) is expected_integer
        assert input_checks.is_non_negative_integer(value) is expected_non_negative
