"""
Tests for config.py — FormatterConfig dataclass.

Covers:
- Default values
- All documented fields exist with correct types
- FormatterConfig can be constructed with keyword overrides
"""

from lark_parser_formatter.config import FormatterConfig


class TestFormatterConfigDefaults:
    def test_default_align_colons(self):
        assert FormatterConfig().align_colons == "trailing"

    def test_default_indent_width(self):
        assert FormatterConfig().indent_width == 4

    def test_default_use_tab(self):
        assert FormatterConfig().use_tab is False

    def test_default_tab_width(self):
        assert FormatterConfig().tab_width == 4

    def test_default_column_limit(self):
        assert FormatterConfig().column_limit == 80

    def test_default_comment_style(self):
        assert FormatterConfig().comment_style == "//"

    def test_default_max_empty_lines_to_keep(self):
        assert FormatterConfig().max_empty_lines_to_keep == 1

    def test_default_min_empty_lines(self):
        assert FormatterConfig().min_empty_lines == 1

    def test_default_allow_short_rules(self):
        assert FormatterConfig().allow_short_rules_on_a_single_line is False

    def test_default_allow_short_blocks(self):
        assert FormatterConfig().allow_short_blocks_on_a_single_line is False

    def test_default_single_line_overrules_hanging(self):
        assert FormatterConfig().single_line_overrules_hanging_colon is False

    def test_default_align_labels(self):
        assert FormatterConfig().align_labels is True

    def test_default_align_first_tokens(self):
        assert FormatterConfig().align_first_tokens is False

    def test_default_grouped_alignments(self):
        assert FormatterConfig().grouped_alignments is False

    def test_default_group_imports(self):
        assert FormatterConfig().group_imports is True

    def test_default_collapse_imports(self):
        assert FormatterConfig().collapse_imports is True

    def test_default_group_ignores(self):
        assert FormatterConfig().group_ignores is True

    def test_default_lift_inline_comments(self):
        assert FormatterConfig().lift_inline_comments is True

    def test_default_align_trailing_comments(self):
        assert FormatterConfig().align_trailing_comments is True


class TestFormatterConfigOverrides:
    def test_override_align_colons(self):
        c = FormatterConfig(align_colons="hanging")
        assert c.align_colons == "hanging"

    def test_override_indent_width(self):
        c = FormatterConfig(indent_width=2)
        assert c.indent_width == 2

    def test_override_use_tab(self):
        c = FormatterConfig(use_tab=True)
        assert c.use_tab is True

    def test_override_comment_style(self):
        c = FormatterConfig(comment_style="#")
        assert c.comment_style == "#"

    def test_override_multiple(self):
        c = FormatterConfig(  # type: ignore[call-arg]
            align_colons="none",
            indent_width=2,
            group_imports=False,
            collapse_imports=True,
        )
        assert c.align_colons == "none"
        assert c.indent_width == 2
        assert c.group_imports is False
        assert c.collapse_imports is True
