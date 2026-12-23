"""
Tests for api.py — format_text public API.

Covers:
- Default config formatting
- Short rules / single-line collapsing
- Short blocks
- Whitespace: use_tab, max_empty_lines_to_keep, min_empty_lines
- Idempotency
- Syntactic equivalence after formatting
- Trailing whitespace stripping
- Max-empty-lines squash after formatting
"""

from lark import Lark

from lark_parser_formatter.api import format_text
from lark_parser_formatter.config import FormatterConfig

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cfg(**kw) -> FormatterConfig:
    return FormatterConfig(**kw)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# Basic API correctness
# ---------------------------------------------------------------------------


class TestFormatText:
    def test_returns_string(self):
        assert isinstance(format_text('start: "x"\n'), str)

    def test_default_config(self):
        formatted = format_text('start: "x"\n')
        assert "start" in formatted

    def test_none_config_uses_defaults(self):
        formatted = format_text('start: "x"\n', None)
        assert "start" in formatted

    def test_trailing_newline(self):
        """Output always ends with exactly one newline."""
        result = format_text('start: "x"\n')
        assert result.endswith("\n")
        assert not result.endswith("\n\n")

    def test_no_trailing_whitespace(self):
        """No line in output has trailing whitespace."""
        result = format_text('start: "a"   | "b"\n')
        for line in result.splitlines():
            assert line == line.rstrip()


# ---------------------------------------------------------------------------
# Idempotency
# ---------------------------------------------------------------------------


class TestIdempotency:
    def test_idempotent_basic(self):
        grammar = """
// leading
start: "a"     | "b"
     | "c"
TERMINAL: "A" .. "Z"
%ignore " "
"""
        formatted = format_text(grammar)
        assert format_text(formatted) == formatted

    def test_idempotent_with_config(self):
        grammar = """
long_rule: "aaaaaaaaaaaaaaa"
         | "bbbbbbbbbbbbbbb"
"""
        config = cfg(align_colons="trailing", allow_short_rules_on_a_single_line=False)
        formatted = format_text(grammar, config)
        assert format_text(formatted, config) == formatted


# ---------------------------------------------------------------------------
# Syntactic equivalence
# ---------------------------------------------------------------------------


class TestSyntacticEquivalence:
    def test_parses_same_input(self):
        grammar = """
rule1: "x" | "y"
  | "z"
rule2: "a"
"""
        formatted = format_text(grammar)
        parser = Lark(grammar, start="rule1")
        tree1 = parser.parse("z")
        parser2 = Lark(formatted, start="rule1")
        tree2 = parser2.parse("z")
        assert tree1 == tree2


# ---------------------------------------------------------------------------
# Short rules
# ---------------------------------------------------------------------------


class TestShortRules:
    def test_short_rule_on_one_line(self):
        grammar = """
short_rule: "a"
          | "b"
          | "c"

long_rule: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" | "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb"
"""
        config = cfg(allow_short_rules_on_a_single_line=True, column_limit=80)
        formatted = format_text(grammar, config)
        assert 'short_rule : "a" | "b" | "c"' in formatted

    def test_short_rule_forced_multiline(self):
        grammar = """
short_rule: "a"
          | "b"
          | "c"
"""
        config = cfg(allow_short_rules_on_a_single_line=False, column_limit=80)
        formatted = format_text(grammar, config)
        assert 'short_rule : "a"\n' in formatted

    def test_single_line_overrules_hanging_colon(self):
        grammar = """
short_rule: "a" | "b"
"""
        config = cfg(
            align_colons="hanging",
            single_line_overrules_hanging_colon=True,
            allow_short_rules_on_a_single_line=True,
        )
        f = format_text(grammar, config)
        assert 'short_rule: "a" | "b"' in f or 'short_rule : "a" | "b"' in f

    def test_hanging_colon_prevents_single_line(self):
        grammar = """
short_rule: "a" | "b"
"""
        config = cfg(
            align_colons="hanging",
            single_line_overrules_hanging_colon=False,
            allow_short_rules_on_a_single_line=True,
        )
        f = format_text(grammar, config)
        assert 'short_rule: "a"\n' in f


# ---------------------------------------------------------------------------
# Short blocks
# ---------------------------------------------------------------------------


class TestShortBlocks:
    def test_short_blocks_on_one_line(self):
        grammar = """
long_rule: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" ( "b" | "c" | "d" ) "e"
"""
        config = cfg(
            allow_short_rules_on_a_single_line=False,
            allow_short_blocks_on_a_single_line=True,
            column_limit=200,
        )
        lines = format_text(grammar, config).splitlines()
        assert any('("b" | "c" | "d")' in line for line in lines)

    def test_short_blocks_disabled(self):
        grammar = """
long_rule: "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa" ( "b" | "c" | "d" ) "e"
"""
        config = cfg(
            allow_short_rules_on_a_single_line=False,
            allow_short_blocks_on_a_single_line=False,
            column_limit=80,
        )
        lines = format_text(grammar, config).splitlines()
        assert any('| "c"' in line for line in lines)


# ---------------------------------------------------------------------------
# Whitespace
# ---------------------------------------------------------------------------


class TestWhitespace:
    def test_use_tab(self):
        grammar = """
rule: "a"
    | "b"
"""
        config = cfg(use_tab=True, indent_width=4, allow_short_rules_on_a_single_line=False)
        lines = format_text(grammar, config).splitlines()
        assert '\t| "b"' in lines

    def test_max_empty_lines_zero(self):
        grammar = """
rule1: "a"




rule2: "b"
"""
        formatted = format_text(grammar, cfg(max_empty_lines_to_keep=0))
        assert "\n\n" not in formatted

    def test_max_empty_lines_two(self):
        grammar = """
rule1: "a"




rule2: "b"
"""
        formatted = format_text(grammar, cfg(max_empty_lines_to_keep=2))
        assert "\n\n\n" in formatted
        assert "\n\n\n\n" not in formatted

    def test_min_empty_lines(self):
        grammar = """
rule1: "a"
rule2: "b"
%ignore WS
"""
        formatted = format_text(grammar, cfg(min_empty_lines=2, max_empty_lines_to_keep=5))
        assert "\n\n\nrule2" in formatted
        assert "\n\n\n%ignore" in formatted

    def test_min_empty_lines_negative_no_blank(self):
        grammar = """
rule1: "a"

rule2: "b"
"""
        formatted = format_text(grammar, cfg(min_empty_lines=-1, max_empty_lines_to_keep=1))
        assert "rule1" in formatted
        assert "rule2" in formatted


class TestLspApiAndRangeFormatting:
    def test_parser_is_cached(self):
        from lark_parser_formatter.api import _get_parser

        assert _get_parser() is _get_parser()

    def test_syntax_error_raises_typed_exception(self):
        import pytest

        from lark_parser_formatter import FormatterSyntaxError

        with pytest.raises(FormatterSyntaxError) as exc_info:
            format_text("start: (\n")
        assert exc_info.value.line is not None

    def test_compute_range_edit_and_format_range(self):
        from lark_parser_formatter import compute_range_edit, format_range

        src = 'rule1:   "a"\nlong_rule:"b"\n%import common.WS\n'
        # Format only line 2 (long_rule), leaving rule1 and %import untouched
        edit = compute_range_edit(src, 2, 2, FormatterConfig(align_colons="trailing"))
        assert edit is not None
        assert edit.start_line == 2
        assert edit.end_line == 2

        out = format_range(src, 2, 2, FormatterConfig(align_colons="trailing"))
        lines = out.splitlines()
        assert lines[0] == 'rule1:   "a"'
        assert lines[1] == 'long_rule : "b"'
        assert lines[2] == "%import common.WS"

    def test_format_range_no_overlap_returns_source(self):
        from lark_parser_formatter import format_range

        src = 'rule1: "a"\n'
        assert format_range(src, 50, 60) == src
