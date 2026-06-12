"""Unit tests for applescript.py string builders and writes.py helpers. No Things app required."""

import sys
import os
import unittest
from unittest.mock import patch, MagicMock

# Wire up SKILL_DIR so lib imports work
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_TESTS_DIR)
SKILL_DIR = os.path.join(_REPO_ROOT, "plugins", "things3", "skills", "things3")
sys.path.insert(0, SKILL_DIR)
sys.path.insert(0, os.path.join(SKILL_DIR, "vendor"))

from lib.applescript import (
    esc, as_list_literal, as_date_expr, as_deadline_expr,
    _move_to_list, _apply_when,
)
from lib import writes


class TestEsc(unittest.TestCase):
    def test_backslash(self):
        self.assertEqual(esc("a\\b"), "a\\\\b")

    def test_double_quote(self):
        self.assertEqual(esc('say "hello"'), 'say \\"hello\\"')

    def test_newline(self):
        self.assertEqual(esc("line1\nline2"), "line1\\nline2")

    def test_carriage_return(self):
        self.assertEqual(esc("a\rb"), "a\\rb")

    def test_tab(self):
        self.assertEqual(esc("col1\tcol2"), "col1\\tcol2")

    def test_combined(self):
        self.assertEqual(esc('a\n"b"\tc\\d'), 'a\\n\\"b\\"\\tc\\\\d')

    def test_plain(self):
        self.assertEqual(esc("hello world"), "hello world")


class TestAsListLiteral(unittest.TestCase):
    def test_single(self):
        self.assertEqual(as_list_literal(["foo"]), '{"foo"}')

    def test_multiple(self):
        self.assertEqual(as_list_literal(["a", "b", "c"]), '{"a", "b", "c"}')

    def test_escaping(self):
        self.assertEqual(as_list_literal(['say "hi"']), '{"say \\"hi\\""}')

    def test_empty(self):
        self.assertEqual(as_list_literal([]), "{}")


class TestAsDateExpr(unittest.TestCase):
    def test_today(self):
        self.assertEqual(as_date_expr("today"), "current date")

    def test_tomorrow(self):
        self.assertEqual(as_date_expr("tomorrow"), "((current date) + (1 * days))")

    def test_evening(self):
        self.assertEqual(as_date_expr("evening"), "current date")

    def test_tonight(self):
        self.assertEqual(as_date_expr("tonight"), "current date")

    def test_anytime_returns_none(self):
        self.assertIsNone(as_date_expr("anytime"))

    def test_someday_returns_none(self):
        self.assertIsNone(as_date_expr("someday"))

    def test_iso_date(self):
        self.assertEqual(as_date_expr("2026-06-15"), 'date "June 15, 2026"')

    def test_iso_date_january(self):
        self.assertEqual(as_date_expr("2026-01-01"), 'date "January 1, 2026"')

    def test_iso_date_december(self):
        self.assertEqual(as_date_expr("2026-12-31"), 'date "December 31, 2026"')

    def test_case_insensitive(self):
        self.assertEqual(as_date_expr("TODAY"), "current date")
        self.assertIsNone(as_date_expr("ANYTIME"))

    def test_invalid_raises(self):
        with self.assertRaises(ValueError) as ctx:
            as_date_expr("next-week")
        self.assertIn("--when", str(ctx.exception))

    def test_invalid_partial_date_raises(self):
        with self.assertRaises(ValueError):
            as_date_expr("2026-13-01")


class TestAsDeadlineExpr(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(as_deadline_expr("2026-06-15"), 'date "June 15, 2026"')

    def test_all_months(self):
        months = [
            ("01", "January"), ("02", "February"), ("03", "March"),
            ("04", "April"), ("05", "May"), ("06", "June"),
            ("07", "July"), ("08", "August"), ("09", "September"),
            ("10", "October"), ("11", "November"), ("12", "December"),
        ]
        for num, name in months:
            result = as_deadline_expr(f"2026-{num}-15")
            self.assertIn(name, result)

    def test_invalid_raises(self):
        with self.assertRaises(ValueError) as ctx:
            as_deadline_expr("tomorrow")
        self.assertIn("--deadline", str(ctx.exception))

    def test_invalid_date_raises(self):
        with self.assertRaises(ValueError):
            as_deadline_expr("2026-02-30")


class TestMoveToList(unittest.TestCase):
    def _lines(self, var, name, kind):
        lines = []
        _move_to_list(lines, var, name, kind)
        return lines

    def test_project_kind(self):
        lines = self._lines("theTodo", "My Project", "project")
        self.assertEqual(len(lines), 1)
        self.assertIn('set project of theTodo to project named "My Project"', lines[0])

    def test_area_kind(self):
        lines = self._lines("theTodo", "My Area", "area")
        self.assertEqual(len(lines), 1)
        self.assertIn('set area of theTodo to area named "My Area"', lines[0])

    def test_project_name_escaped(self):
        lines = self._lines("theTodo", 'Say "hello"', "project")
        self.assertIn('\\"hello\\"', lines[0])

    def test_no_try_on_error(self):
        lines = self._lines("theTodo", "X", "project")
        self.assertNotIn("try", lines[0])
        self.assertNotIn("on error", lines[0])

    def test_newvar(self):
        lines = self._lines("newTodo", "Proj", "project")
        self.assertIn("newTodo", lines[0])


class TestApplyWhen(unittest.TestCase):
    def _lines(self, var, when):
        lines = []
        _apply_when(lines, var, when)
        return lines

    def test_someday(self):
        lines = self._lines("theTodo", "someday")
        self.assertIn('move theTodo to list "Someday"', lines[0])

    def test_anytime(self):
        lines = self._lines("theTodo", "anytime")
        self.assertIn('move theTodo to list "Anytime"', lines[0])

    def test_today(self):
        lines = self._lines("theTodo", "today")
        self.assertIn("schedule theTodo for current date", lines[0])

    def test_tomorrow(self):
        lines = self._lines("theTodo", "tomorrow")
        self.assertIn("schedule theTodo for ((current date) + (1 * days))", lines[0])

    def test_iso_date(self):
        lines = self._lines("theTodo", "2026-06-15")
        self.assertIn('schedule theTodo for date "June 15, 2026"', lines[0])

    def test_evening_maps_to_today(self):
        lines = self._lines("theTodo", "evening")
        self.assertIn("schedule theTodo for current date", lines[0])

    def test_anytime_case_insensitive(self):
        lines = self._lines("theTodo", "ANYTIME")
        self.assertIn('list "Anytime"', lines[0])


class TestValidateTags(unittest.TestCase):
    def test_comma_raises(self):
        with self.assertRaises(ValueError) as ctx:
            writes._validate_tags(["work,urgent"])
        self.assertIn("comma", str(ctx.exception))

    def test_multiple_tags_one_bad(self):
        with self.assertRaises(ValueError):
            writes._validate_tags(["work", "ur,gent", "home"])

    def test_valid_tags_ok(self):
        writes._validate_tags(["work", "urgent", "home"])  # no exception

    def test_none_ok(self):
        writes._validate_tags(None)  # no exception

    def test_empty_ok(self):
        writes._validate_tags([])  # no exception


class TestComputeRemoveTags(unittest.TestCase):
    def test_basic_removal(self):
        result = writes._compute_remove_tags(["work", "urgent", "home"], ["urgent"])
        self.assertEqual(result, ["work", "home"])

    def test_case_insensitive(self):
        result = writes._compute_remove_tags(["Work", "Urgent"], ["urgent"])
        self.assertEqual(result, ["Work"])

    def test_preserves_original_casing(self):
        result = writes._compute_remove_tags(["WORK", "home"], ["work"])
        self.assertEqual(result, ["home"])

    def test_remove_all(self):
        result = writes._compute_remove_tags(["a", "b"], ["a", "b"])
        self.assertEqual(result, [])

    def test_remove_nonexistent(self):
        result = writes._compute_remove_tags(["a", "b"], ["c"])
        self.assertEqual(result, ["a", "b"])

    def test_empty_current(self):
        result = writes._compute_remove_tags([], ["a"])
        self.assertEqual(result, [])

    def test_empty_remove(self):
        result = writes._compute_remove_tags(["a", "b"], [])
        self.assertEqual(result, ["a", "b"])


class TestVerifyTitle(unittest.TestCase):
    def _mock_item(self, title):
        return {"uuid": "abc123", "title": title, "status": "incomplete"}

    def test_exact_match_returns_item(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = self._mock_item("Buy milk")
            result = writes._verify_title("abc123", "Buy milk")
            self.assertEqual(result["title"], "Buy milk")

    def test_case_insensitive_match(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = self._mock_item("Buy Milk")
            result = writes._verify_title("abc123", "buy milk")
            self.assertIsNotNone(result)

    def test_whitespace_trimmed(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = self._mock_item("  Buy Milk  ")
            result = writes._verify_title("abc123", "Buy Milk")
            self.assertIsNotNone(result)

    def test_mismatch_raises(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = self._mock_item("Buy Milk")
            with self.assertRaises(ValueError) as ctx:
                writes._verify_title("abc123", "Buy Groceries")
            self.assertIn("Title mismatch", str(ctx.exception))
            self.assertIn("Buy Milk", str(ctx.exception))

    def test_unknown_uuid_raises(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = None
            with self.assertRaises(ValueError) as ctx:
                writes._verify_title("nonexistent", "whatever")
            self.assertIn("No item found", str(ctx.exception))

    def test_mismatch_error_contains_actual_title(self):
        with patch.object(writes, "things") as mt, \
             patch.object(writes, "get_db_path", return_value="/fake.sqlite"):
            mt.get.return_value = self._mock_item("Actual Title")
            with self.assertRaises(ValueError) as ctx:
                writes._verify_title("abc123", "Wrong Title")
            msg = str(ctx.exception)
            self.assertIn("Actual Title", msg)
            self.assertIn("Wrong Title", msg)
            self.assertIn("Aborting", msg)


if __name__ == "__main__":
    unittest.main()
