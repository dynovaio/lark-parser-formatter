"""
Tests for alignment.py — AlignmentManager and colon/label/token column logic.

Covers:
- AlignmentManager.calculate_colon_column (none, grouped, global)
- AlignmentManager._node_name (Token, Tree, empty)
- align_colons=trailing/hanging/none behaviour via format_text
- align_labels, align_first_tokens
- Grouped vs global alignments
"""

from lark import Token, Tree

from lark_parser_formatter.alignment import AlignmentManager
from lark_parser_formatter.api import format_text
from lark_parser_formatter.config import FormatterConfig

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cfg(**kw) -> FormatterConfig:
    return FormatterConfig(**kw)  # type: ignore[arg-type]


def _cfg_multi(**kw) -> FormatterConfig:
    defaults = {"allow_short_rules_on_a_single_line": False}
    defaults.update(kw)
    return FormatterConfig(**defaults)  # type: ignore[arg-type]


# ---------------------------------------------------------------------------
# AlignmentManager unit tests
# ---------------------------------------------------------------------------


class TestAlignmentManager:
    def test_calculate_colon_column_none(self):
        """align_colons='none' → column 0 regardless of names."""
        mgr = AlignmentManager(cfg(align_colons="none"))
        assert mgr.calculate_colon_column(["foo", "bar"]) == 0

    def test_calculate_colon_column_empty_list(self):
        """Empty name list → column 0."""
        mgr = AlignmentManager()
        assert mgr.calculate_colon_column([]) == 0

    def test_calculate_colon_column_hanging(self):
        """align_colons='hanging' computes a column like trailing (for alignment manager)."""
        mgr = AlignmentManager(cfg(align_colons="hanging"))
        result = mgr.calculate_colon_column(["foo", "longname"])
        # The manager calculates a numeric result; just verify it's a non-negative int
        assert isinstance(result, int) and result >= 0

    def test_calculate_colon_column_trailing(self):
        """align_colons='trailing' → column = len(longest name) + 1."""
        mgr = AlignmentManager(cfg(align_colons="trailing"))
        col = mgr.calculate_colon_column(["foo", "longname"])
        assert col == len("longname") + 1

    def test_node_name_token_child(self):
        """_node_name returns the value of the first Token child."""
        tok = Token("RULE", "myrule")
        rule_node = Tree("rule", [tok])
        assert AlignmentManager._node_name(rule_node) == "myrule"

    def test_node_name_tree_child_with_token(self):
        """_node_name falls through to Tree-child branch and reads its Token."""
        inner = Tree("rule_params", [Token("RULE", "myrule")])
        rule_node = Tree("rule", [inner])
        assert AlignmentManager._node_name(rule_node) == "myrule"

    def test_node_name_empty_children(self):
        """_node_name returns '' for a node with no children."""
        empty = Tree("rule", [])
        assert AlignmentManager._node_name(empty) == ""

    def test_node_name_tree_child_no_token(self):
        """_node_name returns '' when Tree child has no Token sub-child."""
        inner = Tree("rule_params", [])
        rule_node = Tree("rule", [inner])
        assert AlignmentManager._node_name(rule_node) == ""


# ---------------------------------------------------------------------------
# Colon alignment integration tests
# ---------------------------------------------------------------------------


class TestColonAlignment:
    def test_align_colons_hanging(self):
        grammar = """
foo: "a"
long_rule: "b"
"""
        formatted = format_text(
            grammar,
            cfg(align_colons="hanging", allow_short_rules_on_a_single_line=False),
        )
        assert 'foo: "a"' in formatted
        assert 'long_rule: "b"' in formatted

    def test_align_colons_trailing(self):
        grammar = """
foo: "a"
long_rule: "b"
"""
        formatted = format_text(grammar, cfg(align_colons="trailing")).splitlines()
        assert any("foo       :" in line for line in formatted)
        assert any("long_rule :" in line for line in formatted)

    def test_align_colons_none_single_line(self):
        """align_colons='none' on a single-line rule writes ': ' with no padding."""
        formatted = format_text(
            'SHORT: "x"\n',
            cfg(align_colons="none", allow_short_rules_on_a_single_line=True),
        )
        assert 'SHORT: "x"' in formatted
        assert " : " not in formatted

    def test_align_colons_none_multiline(self):
        """align_colons='none' uses ': ' separator (no padding) in multi-line rules."""
        grammar = """
longname: "aa"
        | "bb"
"""
        formatted = format_text(grammar, cfg(align_colons="none", allow_short_rules_on_a_single_line=False))
        assert 'longname: "aa"' in formatted
        assert " : " not in formatted


# ---------------------------------------------------------------------------
# Label alignment
# ---------------------------------------------------------------------------


class TestLabelAlignment:
    def test_align_labels_hanging(self):
        grammar = """
rule: "a" -> a
    | "bb" -> b
    | "ccc" -> c
"""
        config = FormatterConfig(
            align_labels=True,
            align_colons="hanging",
            indent_width=4,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        assert 'rule: "a"   -> a' in lines
        assert '    | "bb"  -> b' in lines
        assert '    | "ccc" -> c' in lines

    def test_align_labels_trailing(self):
        grammar = """
rule1: "a" -> a
rule2long: "b" -> b
"""
        config = FormatterConfig(
            align_labels=True,
            align_colons="trailing",
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        assert 'rule1     : "a" -> a' in lines
        assert 'rule2long : "b" -> b' in lines

    def test_alias_label_alignment(self):
        grammar = """
rule1: "a" -> label_a
     | "bb" -> label_b
"""
        config = cfg(align_labels=True, allow_short_rules_on_a_single_line=False)
        formatted = format_text(grammar, config)
        assert "-> label_a" in formatted
        assert "-> label_b" in formatted

    def test_alias_no_alignment(self):
        """align_labels=False uses plain ' -> ' separator."""
        formatted = format_text('rr: "a" -> x\n', cfg(align_labels=False))
        assert "-> x" in formatted


# ---------------------------------------------------------------------------
# First-token alignment
# ---------------------------------------------------------------------------


class TestFirstTokenAlignment:
    def test_align_first_tokens_trailing(self):
        grammar = """
rule: "a"
    | "bbbbbb"
"""
        config = FormatterConfig(
            align_colons="trailing",
            align_first_tokens=True,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        assert 'rule : "a"' in lines
        assert '    |  "bbbbbb"' in lines

    def test_align_first_tokens_hanging(self):
        grammar = """
rule: "a"
    | "bbbbbb"
"""
        config = FormatterConfig(
            align_colons="hanging",
            align_first_tokens=True,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        assert 'rule: "a"' in lines
        assert '    | "bbbbbb"' in lines

    def test_align_first_tokens_long(self):
        grammar = """
short: "a"
     | "b"
very_long_rule: "c"
              | "d"
"""
        config = FormatterConfig(
            align_colons="trailing",
            align_first_tokens=True,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        assert 'short          : "a"' in lines
        assert '    |            "b"' in lines
        assert 'very_long_rule : "c"' in lines
        assert '    |            "d"' in lines

    def test_align_first_tokens_pipe_padding(self):
        """align_first_tokens=True causes padded pipe in multi-line rule."""
        grammar = """
longname: "aaaa"
        | "bb"
        | "ccc"
"""
        config = cfg(
            align_first_tokens=True,
            allow_short_rules_on_a_single_line=False,
            align_colons="trailing",
        )
        formatted = format_text(grammar, config)
        pipe_lines = [ln for ln in formatted.splitlines() if ln.strip().startswith("|")]
        assert len(pipe_lines) >= 2


# ---------------------------------------------------------------------------
# Grouped vs global alignments
# ---------------------------------------------------------------------------


class TestGroupedAlignments:
    def _colon_col(self, formatted: str, name: str) -> int:
        for line in formatted.splitlines():
            if line.startswith(name):
                return line.index(":")
        return -1

    def test_grouped_colon_alignment_rules(self):
        """Rules without blank line share colon column; different group for terminals."""
        grammar = """
section: "[" NAME "]"
item: NAME "=" VALUE

NAME: /\\w/+
VALUE: /./+
"""
        config = _cfg_multi(grouped_alignments=True)
        formatted = format_text(grammar, config)

        assert self._colon_col(formatted, "section") == self._colon_col(formatted, "item")
        assert self._colon_col(formatted, "NAME") == self._colon_col(formatted, "VALUE")
        assert self._colon_col(formatted, "section") != self._colon_col(formatted, "NAME")

    def test_grouped_colon_alignment_terminals(self):
        grammar = """
A: "a"
BB: "bb"

CCC: "ccc"
DDDD: "dddd"
"""
        config = _cfg_multi(grouped_alignments=True)
        formatted = format_text(grammar, config)

        assert self._colon_col(formatted, "A") == self._colon_col(formatted, "BB")
        assert self._colon_col(formatted, "CCC") == self._colon_col(formatted, "DDDD")
        assert self._colon_col(formatted, "DDDD") > self._colon_col(formatted, "BB")

    def test_global_alignment(self):
        """grouped_alignments=False → single global colon column."""
        grammar = """
section: "[" NAME "]"
item: NAME "=" VALUE

NAME: /\\w/+
VALUE_LONG: /./+
"""
        config = _cfg_multi(grouped_alignments=False)
        formatted = format_text(grammar, config)
        cols = {self._colon_col(formatted, n) for n in ("section", "item", "NAME", "VALUE_LONG")}
        assert len(cols) == 1

    def test_build_group_colon_cols_global_alignment(self):
        """AlignmentManager in non-grouped mode uses a single column."""
        grammar = """
section: "[" NAME "]"
item: NAME "=" VALUE

NAME: /\\w/+
VALUE_LONG: /./+
"""
        formatted = format_text(grammar, cfg(grouped_alignments=False))
        cols = {self._colon_col(formatted, n) for n in ("section", "item", "NAME", "VALUE_LONG")}
        assert len(cols) == 1

    def test_alias_alignment_ignores_arrow_inside_string_literal(self):
        """Alias alignment must measure real -> alias tokens, not '->' inside literals."""
        grammar = """
statement: "%ignore" expansions -> ignore
    | "%import" import_path ["->" name] -> import
    | "%override" (rule | token) -> override_rule
"""
        config = FormatterConfig(
            align_labels=True,
            grouped_alignments=True,
            allow_short_blocks_on_a_single_line=True,
            allow_short_rules_on_a_single_line=False,
        )
        formatted = format_text(grammar, config)
        alias_cols = [ln.rindex("->") for ln in formatted.splitlines() if "->" in ln]
        assert len(alias_cols) == 3
        assert len(set(alias_cols)) == 1, f"Alias arrows not aligned: {alias_cols}"

    def test_align_pipes_with_colon_trailing_and_labels(self):
        """align_pipes_with_colon=True aligns | under : and keeps -> labels aligned."""
        grammar = """
statement: "%ignore" expansions -> ignore
    | "%import" import_path ["->" name] -> import
    | "%override" (rule | token) -> override_rule
"""
        config = FormatterConfig(
            align_colons="trailing",
            align_pipes_with_colon=True,
            align_labels=True,
            allow_short_blocks_on_a_single_line=True,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        colon_col = lines[0].index(":")
        for line in lines[1:]:
            assert line.index("|") == colon_col
        alias_cols = [ln.rindex("->") for ln in lines]
        assert len(set(alias_cols)) == 1

    def test_multiline_delimited_blocks_indent_relative_to_colon(self):
        """Multiline (...) and [...] indent internal | by +indent_width relative to ':'."""
        grammar = """
select_projections: STAR -> select_wildcard
    | STAR COMMA (paren_projections | aliased_projections) -> select_wildcard_first
    | [opt_a | opt_b] -> opt_proj
"""
        config = FormatterConfig(
            align_colons="trailing",
            align_pipes_with_colon=True,
            align_labels=True,
            indent_width=4,
            allow_short_blocks_on_a_single_line=False,
            allow_short_rules_on_a_single_line=False,
        )
        lines = format_text(grammar, config).splitlines()
        colon_col = lines[0].index(":")
        assert lines[1].index("|") == colon_col
        assert lines[2].index("|") == colon_col + 4
        assert lines[3].index("|") == colon_col
        assert lines[4].index("|") == colon_col + 4
        alias_cols = [ln.rindex("->") for ln in lines if "->" in ln]
        assert len(alias_cols) == 3
        assert len(set(alias_cols)) == 1

    def test_nested_blocks_indentation_colon_relative_and_standard(self):
        grammar = "rule: X (A | (B | C)) Y\n"

        colon_rel = format_text(
            grammar,
            FormatterConfig(
                align_colons="trailing",
                align_pipes_with_colon=True,
                indent_width=4,
                allow_short_blocks_on_a_single_line=False,
                allow_short_rules_on_a_single_line=False,
            ),
        ).splitlines()
        colon_col = colon_rel[0].index(":")
        assert colon_rel[1].index("|") == colon_col + 4
        assert colon_rel[2].index("|") == colon_col + 8

        spaces = format_text(
            grammar,
            FormatterConfig(
                align_colons="trailing",
                align_pipes_with_colon=False,
                use_tab=False,
                indent_width=4,
                allow_short_blocks_on_a_single_line=False,
                allow_short_rules_on_a_single_line=False,
            ),
        ).splitlines()
        assert spaces[1].startswith("        | (B")
        assert spaces[2].startswith("            | C)) Y")

        tabs = format_text(
            grammar,
            FormatterConfig(
                align_colons="trailing",
                align_pipes_with_colon=False,
                use_tab=True,
                indent_width=4,
                allow_short_blocks_on_a_single_line=False,
                allow_short_rules_on_a_single_line=False,
            ),
        ).splitlines()
        assert tabs[1].startswith("\t\t| (B")
        assert tabs[2].startswith("\t\t\t| C)) Y")

    def test_align_first_tokens_inside_multiline_block_uses_plain_pipe(self):
        grammar = "long_rule: prefix (alpha | beta)\n    | gamma\n"
        lines = format_text(
            grammar,
            FormatterConfig(
                align_colons="trailing",
                align_pipes_with_colon=True,
                align_first_tokens=True,
                indent_width=4,
                allow_short_blocks_on_a_single_line=False,
                allow_short_rules_on_a_single_line=False,
            ),
        ).splitlines()
        colon_col = lines[0].index(":")
        assert lines[1] == " " * (colon_col + 4) + "| beta)"
        assert lines[2].startswith(" " * colon_col + "| gamma")

    def test_ignore_directive_unaffected_by_delimited_block_state(self):
        grammar = 'rule: "a"\n%ignore A | B\n'
        formatted = format_text(
            grammar,
            FormatterConfig(
                align_pipes_with_colon=True,
                allow_short_blocks_on_a_single_line=True,
            ),
        )
        assert "%ignore A\n| B\n" in formatted
