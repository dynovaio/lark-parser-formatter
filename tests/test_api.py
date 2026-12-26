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


# ---------------------------------------------------------------------------
# Block B: Format suppression (lark-fmt: off/on), format_fragment & stdlib
# ---------------------------------------------------------------------------


class TestFormatSuppressionAndFragmentApi:
    def test_lark_fmt_off_on_preserves_verbatim_spacing_blank_lines_and_directives(self):
        raw_inner = (
            "// lark-fmt: off\n"
            'ugly_rule:    "a"   |   "b"   # keep python comment and spaces   \n'
            "\n"
            "\n"
            "\n"
            "\n"
            "%import units.Z\n"
            "%import common.A\n"
            "// lark-fmt: on"
        )
        src = f'// Normal prose before off\nbefore_rule:   "1"\n{raw_inner}\nafter_rule:    "2"\n'
        cfg_strict = FormatterConfig(
            comment_style="//",
            max_empty_lines_to_keep=1,
            group_imports=True,
            collapse_imports=True,
            lift_inline_comments=False,
        )
        formatted = format_text(src, cfg_strict)
        assert raw_inner in formatted
        assert 'before_rule : "1"\n' in formatted
        assert 'after_rule  : "2"\n' in formatted
        # Ensure // lark-fmt: on was not duplicated above after_rule
        assert formatted.count("lark-fmt: on") == 1
        assert formatted.count("lark-fmt: off") == 1
        assert format_text(formatted, cfg_strict) == formatted

    def test_lark_formatter_alias_and_multiline_regexp_outside_raw_block(self):
        raw_inner = '# lark-formatter: OFF\nraw_tok:   "x"   \n# lark-formatter: ON'
        src = f'RE: /foo   \nbar/\n{raw_inner}\nend_rule: "z"\n'
        formatted = format_text(src)
        assert raw_inner in formatted
        assert "foo   \nbar" in formatted
        assert format_text(formatted) == formatted

    def test_lark_fmt_off_unclosed_protects_until_eof(self):
        tail = '# lark-fmt: off\nunclosed_a:    "1"   # untouched\n\n\n\n%import units.Z\n%import common.A\n'
        src = f'clean_rule:   "ok"\n\n{tail}'
        formatted = format_text(src, FormatterConfig(comment_style="//", max_empty_lines_to_keep=1))
        assert formatted == f'clean_rule : "ok"\n\n{tail}'
        assert format_text(formatted) == formatted

    def test_lark_fmt_off_excluded_from_global_colon_alignment(self):
        long_suppressed_name = "a" * 50
        src = (
            'short: "1"\n'
            'other: "2"\n'
            "// lark-fmt: off\n"
            f'{long_suppressed_name}:   "suppressed"\n'
            "// lark-fmt: on\n"
            'third: "3"\n'
        )
        formatted = format_text(src, FormatterConfig(align_colons="trailing", grouped_alignments=False))
        lines = formatted.splitlines()
        short_line = next(ln for ln in lines if ln.startswith("short"))
        third_line = next(ln for ln in lines if ln.startswith("third"))
        assert short_line == 'short : "1"'
        assert third_line == 'third : "3"'
        assert f'{long_suppressed_name}:   "suppressed"' in lines

    def test_lark_fmt_mid_rule_clamps_to_statement_boundaries(self):
        # 1. off mid-rule clamps forward; on mid-rule extends to end of started rule
        src = (
            'first_rule: "a"\n'
            "    // lark-fmt: off\n"
            '    | "b"\n'
            'suppressed_rule:    "keep"   # raw\n'
            'partial_end:   "x"\n'
            "    // lark-fmt: on\n"
            '    |   "y"\n'
            'last_rule: "c"\n'
        )
        formatted = format_text(src)
        assert 'suppressed_rule:    "keep"   # raw' in formatted
        assert 'partial_end:   "x"\n    // lark-fmt: on\n    |   "y"' in formatted
        assert 'last_rule  : "c"' in formatted

        # 2. Both off and on inside the same single rule -> empty effective interval, no crash
        same_rule = 'only_rule: "a"\n    // lark-fmt: off\n    | "b"\n    // lark-fmt: on\n    | "c"\n'
        assert 'only_rule : "a"' in format_text(same_rule)

        # 3. Inline lark-fmt comment does not trigger top-level suppression; region wrapping raw block stays compact
        region_wrapped = (
            'head: "1" // lark-fmt: off\n'
            "\n"
            "// #region RawSection\n"
            "// lark-fmt: off\n"
            'raw_in_region:   "z"\n'
            "// lark-fmt: on\n"
            "// #endregion\n"
        )
        out_reg = format_text(region_wrapped, FormatterConfig(lift_inline_comments=False))
        assert (
            '// #region RawSection\n// lark-fmt: off\nraw_in_region:   "z"\n// lark-fmt: on\n// #endregion\n' in out_reg
        )

    def test_format_range_respects_lark_fmt_off(self):
        from lark_parser_formatter import format_range

        src = (
            'messy_before:   "1"\n'
            "\n"
            "// lark-fmt: off\n"
            'suppressed_one:    "x"   # raw\n'
            "\n"
            "\n"
            "\n"
            'suppressed_two:    "y"\n'
            "// lark-fmt: on\n"
            "\n"
            'messy_after:    "2"\n'
        )
        # Range strictly inside suppressed block leaves source 100% untouched
        assert format_range(src, 4, 8) == src

        # Range covering line 1 formats messy_before without being inflated by suppressed names
        out_before = format_range(src, 1, 1)
        assert out_before.splitlines()[0] == 'messy_before : "1"'
        assert 'suppressed_one:    "x"   # raw' in out_before

    def test_format_fragment_default_and_custom_colon_column(self):
        import pytest

        from lark_parser_formatter import FormatterSyntaxError, format_fragment

        # 1. Default: no trailing newline
        frag_basic = format_fragment('a: "1"\nlonger: "2"')
        assert not frag_basic.endswith("\n")
        assert frag_basic == 'a      : "1"\n\nlonger : "2"'

        # With trailing_newline=True
        assert format_fragment('a: "1"', trailing_newline=True) == 'a : "1"\n'

        # Empty / whitespace-only fragment
        assert format_fragment("   \n\t  ") == ""

        # 2. Custom colon_column=20 places ':' at index 20
        frag_aligned = format_fragment('new_rule: "a"\n| "b"', colon_column=20)
        aligned_lines = frag_aligned.splitlines()
        assert aligned_lines[0].index(":") == 20
        assert aligned_lines[0] == 'new_rule            : "a"'
        assert aligned_lines[1] == '    | "b"'

        # Ignored when align_colons is "none" or "hanging"
        frag_none = format_fragment('new_rule: "a"', FormatterConfig(align_colons="none"), colon_column=20)
        assert frag_none == 'new_rule: "a"'

        # 3. preserve_directive_order=True (default) keeps %ignore in place
        frag_dir = format_fragment('%ignore WS\nrule: "a"')
        assert frag_dir.index("%ignore WS") < frag_dir.index('rule : "a"')

        # preserve_directive_order=False applies global directive grouping
        frag_reordered = format_fragment('%ignore WS\nrule: "a"', preserve_directive_order=False)
        assert frag_reordered.index('rule : "a"') < frag_reordered.index("%ignore WS")

        # Invalid syntax raises FormatterSyntaxError
        with pytest.raises(FormatterSyntaxError):
            format_fragment("broken_rule: (\n")

    def test_stdlib_grammars_idempotency(self):
        from pathlib import Path

        import lark

        grammars_dir = Path(lark.__file__).parent / "grammars"
        for name in ("common.lark", "unicode.lark", "python.lark", "lark.lark"):
            src = (grammars_dir / name).read_text(encoding="utf-8")
            once = format_text(src)
            twice = format_text(once)
            assert twice == once, f"Non-idempotent formatting on stdlib grammar {name}"
