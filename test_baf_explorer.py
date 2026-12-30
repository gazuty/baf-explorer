"""Tests for the explorer.  Every file here is invented by ``make_example``."""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

import baf_explorer as explorer
from make_example import EXAMPLE_RULES, example_lines
from make_example import main as make_example


def write(path: Path, lines: list[str], ending: str = "\r\n") -> Path:
    path.write_bytes((ending.join(lines) + ending).encode("utf-8"))
    return path


def by_label(entries: list[explorer.Entry]) -> dict[str, explorer.Entry]:
    return {entry.label: entry for entry in entries}


class TestWalk:
    def test_every_line_gets_one_address_in_file_order(self):
        lines = example_lines()
        entries = explorer.walk(lines)
        assert [entry.line for entry in entries] == list(range(1, len(lines) + 1))
        assert [entry.value for entry in entries] == lines
        assert len({entry.address for entry in entries}) == len(lines)

    def test_blocks_are_split_where_the_counts_say(self):
        found = by_label(explorer.walk(example_lines()))
        assert found["header line 1"].value == "34.0"
        assert found["header line 9"].value == "2"
        assert found["rule 1, settings line 1"].value == "r1-setting-1"
        assert found["rule 1, settings line 49"].value == "2"
        assert found["rule 1, condition 1, type"].value == "PLACEHOLDER_TYPE_1"
        assert found["rule 1, condition 1, parameter 2"].value == "r1-c1-parameter-2"
        assert found["rule 1, condition 2, parameter count"].value == "0"
        assert "rule 1, condition 2, parameter 1" not in found
        assert found["rule 1, trailing line 88"].value == "r1-trailing-88"
        assert found["rule 2, settings line 1"].value == "r2-setting-1"
        assert found["rule 2, condition 1, parameter 3"].value == "r2-c1-parameter-3"

    def test_a_file_with_no_rules_is_only_a_header(self):
        entries = explorer.walk(example_lines([]))
        assert [entry.address[0] for entry in entries] == ["header"] * 9

    def test_other_block_lengths_can_be_given(self):
        lines = ["34.0", "1", "a", "b", "0", "t"]
        layout = explorer.Layout(header_lines=2, settings_lines=3, trailer_lines=1)
        found = by_label(explorer.walk(lines, layout))
        assert found["rule 1, settings line 3"].value == "0"
        assert found["rule 1, trailing line 1"].value == "t"

    def test_a_count_that_is_not_a_number_stops_with_its_line(self):
        lines = example_lines()
        lines[8] = "two"
        with pytest.raises(explorer.LayoutError, match="line 9 should hold the number of rules"):
            explorer.walk(lines)

    @pytest.mark.parametrize("count", ["-1", "+1", " 1", "", "1.0", "\u0661", "1234567"])
    def test_a_count_that_is_not_plain_digits_is_refused(self, count):
        lines = example_lines()
        lines[8] = count
        with pytest.raises(explorer.LayoutError, match="line 9"):
            explorer.walk(lines)

    def test_lengths_that_cancel_out_can_pass_which_is_why_the_readme_warns(self):
        # True lengths: header 2, settings 2, trailer 1.
        lines = ["34.0", "1", "0", "0", "t"]
        wrong = explorer.Layout(header_lines=2, settings_lines=1, trailer_lines=2)
        assert len(explorer.walk(lines, wrong)) == 5

    def test_a_file_that_ends_early_is_refused(self):
        with pytest.raises(explorer.LayoutError, match="ends inside the trailing block of rule 2"):
            explorer.walk(example_lines()[:-1])

    def test_lines_left_over_are_refused(self):
        lines = example_lines() + ["extra"]
        with pytest.raises(explorer.LayoutError, match=f"1 lines are left over.*{len(lines)}"):
            explorer.walk(lines)

    def test_wrong_block_lengths_do_not_pass_quietly(self):
        with pytest.raises(explorer.LayoutError):
            explorer.walk(example_lines(), explorer.Layout(settings_lines=48))

    def test_block_lengths_must_leave_room_for_the_counts(self):
        with pytest.raises(explorer.LayoutError, match="header lines must be at least 1"):
            explorer.Layout(header_lines=0)
        with pytest.raises(explorer.LayoutError, match="settings lines must be at least 1"):
            explorer.Layout(settings_lines=0)
        assert explorer.Layout(trailer_lines=0).trailer_lines == 0


class TestReadingFiles:
    @pytest.mark.parametrize("ending", ["\r\n", "\n"])
    def test_line_endings_are_dropped(self, tmp_path, ending):
        path = write(tmp_path / "a.baf", example_lines(), ending)
        assert explorer.read_lines(path) == example_lines()

    def test_a_byte_order_mark_is_dropped(self, tmp_path):
        path = tmp_path / "a.baf"
        path.write_bytes(b"\xef\xbb\xbf" + "\r\n".join(example_lines()).encode())
        assert explorer.read_lines(path)[0] == "34.0"

    def test_text_that_is_not_utf8_is_still_read(self, tmp_path):
        lines = example_lines()
        lines[10] = "caf\xe9"
        path = tmp_path / "a.baf"
        path.write_bytes("\r\n".join(lines).encode("latin-1"))
        assert explorer.read_lines(path)[10] == "caf\xe9"

    def test_different_odd_bytes_stay_different(self, tmp_path):
        first = tmp_path / "a.baf"
        second = tmp_path / "b.baf"
        body = "\r\n".join(example_lines()[1:]).encode()
        first.write_bytes(b"34.0\r\n\x81\r\n" + body)
        second.write_bytes(b"34.0\r\n\x8d\r\n" + body)
        assert explorer.read_lines(first)[1] != explorer.read_lines(second)[1]

    @pytest.mark.parametrize("odd", ["\u2028", "\u0085", "\x0b", "\x0c", "\x1c"])
    def test_only_real_line_endings_split_lines(self, tmp_path, odd):
        lines = example_lines()
        lines[10] = f"my{odd}rule"
        path = write(tmp_path / "a.baf", lines)
        assert explorer.read_lines(path) == lines

    def test_an_empty_last_value_is_kept(self, tmp_path):
        path = tmp_path / "a.baf"
        path.write_bytes(b"a\r\n\r\n")
        assert explorer.read_lines(path) == ["a", ""]

    def test_old_mac_line_endings_are_read(self, tmp_path):
        path = tmp_path / "a.baf"
        path.write_bytes(b"a\rb\r")
        assert explorer.read_lines(path) == ["a", "b"]

    def test_another_format_is_refused_by_name_before_the_walk(self, tmp_path):
        lines = example_lines()
        lines[0] = "35.0"
        # Too short to walk: the version must still be what is reported.
        path = write(tmp_path / "other.baf", lines[:20])
        with pytest.raises(explorer.LayoutError, match=r"other\.baf: .*'35\.0'.*--any-version"):
            explorer.load(path, explorer.Layout(), any_version=False)

    def test_another_format_is_walked_when_asked(self, tmp_path):
        lines = example_lines()
        lines[0] = "35.0"
        path = write(tmp_path / "other.baf", lines)
        assert len(explorer.load(path, explorer.Layout(), any_version=True)) == len(lines)

    def test_an_empty_file_is_refused(self, tmp_path):
        path = tmp_path / "empty.baf"
        path.write_bytes(b"")
        with pytest.raises(explorer.LayoutError, match="empty.baf: the file is empty"):
            explorer.load(path, explorer.Layout(), any_version=False)


class TestCompare:
    def test_identical_files_do_not_differ(self):
        entries = explorer.walk(example_lines())
        assert explorer.compare(entries, entries) == []

    def test_one_changed_setting_is_one_difference_at_its_address(self):
        changed = example_lines()
        changed[9 + 7] = "changed"
        (difference,) = explorer.compare(
            explorer.walk(example_lines()), explorer.walk(changed)
        )
        assert difference.label == "rule 1, settings line 8"
        assert (difference.first.value, difference.second.value) == ("r1-setting-8", "changed")
        assert difference.first.line == difference.second.line == 17

    def test_an_added_condition_does_not_shift_what_follows(self):
        first = explorer.walk(example_lines([[2, 0], [3]]))
        second = explorer.walk(example_lines([[2, 0, 1], [3]]))
        labels = [difference.label for difference in explorer.compare(first, second)]
        assert labels == [
            "rule 1, settings line 49",
            "rule 1, condition 3, type",
            "rule 1, condition 3, description",
            "rule 1, condition 3, parameter count",
            "rule 1, condition 3, parameter 1",
        ]

    def test_an_addition_is_listed_before_a_later_change(self):
        changed = example_lines([[0, 0], [0]])
        # Rule 2's first setting: after the header, rule 1's settings, its two
        # conditions of three lines each, and its trailing block.
        changed[9 + 49 + 6 + 88] = "changed"
        first = explorer.walk(example_lines([[0], [0]]))
        labels = [d.label for d in explorer.compare(first, explorer.walk(changed))]
        assert labels == [
            "rule 1, settings line 49",
            "rule 1, condition 2, type",
            "rule 1, condition 2, description",
            "rule 1, condition 2, parameter count",
            "rule 2, settings line 1",
        ]

    def test_differences_come_in_layout_order_whichever_file_is_first(self):
        short = explorer.walk(example_lines([[1], [0]]))
        long = explorer.walk(example_lines([[2, 3], [0]]))
        for one, two in ((short, long), (long, short)):
            keys = [explorer.layout_order(d.address) for d in explorer.compare(one, two)]
            assert keys == sorted(keys)
            assert len(keys) == len(set(keys))

    def test_layout_order_is_the_order_of_the_file(self):
        addresses = [entry.address for entry in explorer.walk(example_lines([[2, 0], [11]]))]
        scrambled = addresses[1::2] + addresses[::2]
        assert sorted(scrambled, key=explorer.layout_order) == addresses

    def test_a_removed_rule_is_reported_from_the_first_file(self):
        first = explorer.walk(example_lines([[1], [1]]))
        second = explorer.walk(example_lines([[1]]))
        differences = explorer.compare(first, second)
        assert differences[0].label == "header line 9"
        assert all(d.second is None for d in differences[1:])
        assert {d.address[1] for d in differences[1:]} == {2}


class TestCommandLine:
    def test_show_prints_every_value_under_its_heading(self, tmp_path, capsys):
        path = tmp_path / "example.baf"
        assert make_example([str(path)]) == 0
        assert explorer.main(["show", str(path)]) == 0
        out = capsys.readouterr().out
        assert out.startswith("Header\n      1  line 1             '34.0'\n")
        assert "\nRule 1: settings\n" in out
        assert "\nRule 1: condition 2\n" in out
        assert "\nRule 2: trailing block\n" in out
        printed = sum(line.startswith("  ") for line in out.splitlines())
        assert printed == len(example_lines())

    def test_show_as_json_round_trips(self, tmp_path, capsys):
        path = write(tmp_path / "a.baf", example_lines())
        assert explorer.main(["show", str(path), "--json"]) == 0
        rows = json.loads(capsys.readouterr().out)
        assert [row["value"] for row in rows] == example_lines()
        assert rows[0] == {
            "line": 1,
            "address": ["header", 1],
            "label": "header line 1",
            "value": "34.0",
        }

    def test_diff_reports_the_changed_address_and_exits_1(self, tmp_path, capsys):
        changed = example_lines()
        changed[9 + 7] = "changed"
        first = write(tmp_path / "before.baf", example_lines())
        second = write(tmp_path / "after.baf", changed)
        assert explorer.main(["diff", str(first), str(second)]) == 1
        out = capsys.readouterr().out
        assert f"1 difference(s). '<' is {first}, '>' is {second}." in out
        assert "rule 1, settings line 8\n  < line 17: 'r1-setting-8'\n  > line 17: 'changed'" in out

    def test_diff_of_identical_files_exits_0(self, tmp_path, capsys):
        path = write(tmp_path / "a.baf", example_lines())
        assert explorer.main(["diff", str(path), str(path)]) == 0
        assert capsys.readouterr().out == "No differences.\n"

    def test_diff_as_json_marks_the_side_a_line_is_missing_from(self, tmp_path, capsys):
        first = write(tmp_path / "a.baf", example_lines([[0]]))
        second = write(tmp_path / "b.baf", example_lines([[1]]))
        assert explorer.main(["diff", str(first), str(second), "--json"]) == 1
        rows = json.loads(capsys.readouterr().out)
        assert rows[-1]["label"] == "rule 1, condition 1, parameter 1"
        assert rows[-1]["first"] is None
        assert rows[-1]["second"]["value"] == "r1-c1-parameter-1"

    def test_an_error_goes_to_stderr_and_exits_2(self, tmp_path, capsys):
        path = write(tmp_path / "short.baf", example_lines()[:30])
        assert explorer.main(["show", str(path)]) == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        assert captured.err.startswith(f"error: {path}: the file ends inside")
        assert "show --help" in captured.err

    def test_a_missing_file_exits_2(self, tmp_path, capsys):
        assert explorer.main(["show", str(tmp_path / "none.baf")]) == 2
        assert capsys.readouterr().err.startswith("error: ")

    def test_block_length_options_reach_the_walk(self, tmp_path, capsys):
        path = write(tmp_path / "small.baf", ["34.0", "1", "a", "b", "0", "t"])
        options = ["--header-lines", "2", "--settings-lines", "3", "--trailer-lines", "1"]
        assert explorer.main(["show", str(path), *options]) == 0
        assert "Rule 1: trailing block" in capsys.readouterr().out

    def test_same_named_files_in_two_folders_are_told_apart(self, tmp_path, capsys):
        (tmp_path / "one").mkdir()
        (tmp_path / "two").mkdir()
        first = write(tmp_path / "one" / "rules.baf", example_lines([[0]]))
        second = write(tmp_path / "two" / "rules.baf", example_lines([[1]]))
        assert explorer.main(["diff", str(first), str(second)]) == 1
        assert f"'<' is {first}, '>' is {second}." in capsys.readouterr().out

    @pytest.mark.parametrize("command", ["show", "diff"])
    def test_each_command_lists_the_length_options_with_the_advice(self, command, capsys):
        with pytest.raises(SystemExit):
            explorer.main([command, "--help"])
        out = capsys.readouterr().out
        assert "--settings-lines" in out
        assert "find where the second rule starts" in " ".join(out.split())

    def test_a_value_the_console_cannot_show_is_escaped(self, tmp_path):
        lines = example_lines()
        lines[10] = "\u0142"
        path = write(tmp_path / "a.baf", lines)
        script = Path(explorer.__file__)
        done = subprocess.run(
            [sys.executable, str(script), "show", str(path)],
            capture_output=True,
            env={**os.environ, "PYTHONIOENCODING": "ascii", "PYTHONUTF8": "0"},
            check=False,
        )
        assert done.returncode == 0, done.stderr
        assert b"\\u0142" in done.stdout


class TestMakeExample:
    def test_the_example_walks_and_holds_only_placeholders(self, tmp_path):
        path = tmp_path / "example.baf"
        assert make_example([str(path)]) == 0
        assert path.read_bytes().endswith(b"\r\n")
        entries = explorer.load(path, explorer.Layout(), any_version=False)
        rules = {entry.address[1] for entry in entries if entry.address[0] == "rule"}
        assert rules == set(range(1, len(EXAMPLE_RULES) + 1))
        # Every value is the format, a count, or a placeholder naming itself.
        placeholder = re.compile(
            r"34\.0|\d|header-\d+|r\d+-(setting|trailing)-\d+|r\d+-c\d+-parameter-\d+"
            r"|PLACEHOLDER_TYPE_\d+|Placeholder description \d+ of rule \d+"
        )
        strays = [entry.value for entry in entries if not placeholder.fullmatch(entry.value)]
        assert strays == []

    def test_an_existing_file_is_never_written_over(self, tmp_path, capsys):
        path = tmp_path / "mine.baf"
        path.write_text("my real rules")
        assert make_example([str(path)]) == 2
        assert path.read_text() == "my real rules"
        assert capsys.readouterr().err.startswith("error: ")

    @pytest.mark.parametrize("args", [[], ["a", "b"], ["--help"]])
    def test_wrong_arguments_write_nothing(self, tmp_path, monkeypatch, args):
        monkeypatch.chdir(tmp_path)
        assert make_example(args) == 2
        assert list(tmp_path.iterdir()) == []
