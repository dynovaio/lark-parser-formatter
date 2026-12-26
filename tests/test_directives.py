"""
Tests for directives.py — import/ignore helpers and DirectivePlanner.

Covers:
- _get_import_path, _get_import_symbol, _is_relative_path
- _has_alias, _get_import_full_path
- DirectivePlanner: group_imports, group_ignores, collapse_imports
- Relative-path → absolute-path ordering
- Collapse of same-path non-aliased imports
"""

from lark import Lark, Token, Tree

import lark_parser_formatter
from lark_parser_formatter.api import format_text
from lark_parser_formatter.comments import CommentStash
from lark_parser_formatter.config import FormatterConfig
from lark_parser_formatter.directives import (
    _get_import_full_path,
    _get_import_path,
    _get_import_symbol,
    _get_import_symbols,
    _has_alias,
    _is_relative_path,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cfg(**kw) -> FormatterConfig:
    defaults = {"allow_short_rules_on_a_single_line": False}
    defaults.update(kw)
    return FormatterConfig(**defaults)  # type: ignore[arg-type]


def _parse_import_tree(import_stmt: str) -> Tree:
    """Parse a single %import statement and return the import Tree node."""
    full_grammar = f'start: r\nr: "x"\n{import_stmt}\n'
    comments = CommentStash()
    parser = Lark.open(
        "grammars/lark4fmt.lark",
        rel_to=lark_parser_formatter.__file__,
        parser="lalr",
        keep_all_tokens=True,
        propagate_positions=True,
        lexer_callbacks={"COMMENT": comments.process_comment},
    )
    tree = parser.parse(full_grammar)
    # Find the import node in the CST
    for child in tree.children:
        if isinstance(child, Tree) and child.data in ("import", "multi_import"):
            return child
    raise ValueError(f"No import node found in: {import_stmt}")


# ---------------------------------------------------------------------------
# Helper function unit tests
# ---------------------------------------------------------------------------


class TestHelperFunctions:
    def test_get_import_path_common(self):
        node = _parse_import_tree("%import common.NUMBER")
        result = _get_import_path(node)
        assert result == "common"

    def test_get_import_path_multi_component(self):
        node = _parse_import_tree("%import a.b.NUMBER")
        result = _get_import_path(node)
        assert "a" in result or "b" in result

    def test_get_import_path_relative_single_and_multi_dot(self):
        assert _get_import_path(_parse_import_tree("%import .common.WS")) == ".common"
        assert _get_import_path(_parse_import_tree("%import ..common.WS")) == "..common"
        assert _get_import_path(_parse_import_tree("%import ...shared.tokens (IDENT, NUMBER)")) == "...shared.tokens"

    def test_is_relative_path_multi_dot(self):
        assert _is_relative_path(_parse_import_tree("%import .common.WS")) is True
        assert _is_relative_path(_parse_import_tree("%import ..common.WS")) is True
        assert _is_relative_path(_parse_import_tree("%import ...shared.tokens (IDENT, NUMBER)")) is True

    def test_get_import_symbol_common(self):
        node = _parse_import_tree("%import common.NUMBER")
        assert _get_import_symbol(node) == "NUMBER"

    def test_get_import_symbol_aliased(self):
        node = _parse_import_tree("%import common.CNAME -> NAME")
        assert _get_import_symbol(node) == "CNAME"

    def test_is_relative_path_false(self):
        node = _parse_import_tree("%import common.WS")
        assert _is_relative_path(node) is False

    def test_has_alias_false(self):
        node = _parse_import_tree("%import common.WS")
        assert _has_alias(node) is False

    def test_has_alias_true(self):
        node = _parse_import_tree("%import common.CNAME -> NAME")
        assert _has_alias(node) is True

    def test_get_import_full_path_simple(self):
        node = _parse_import_tree("%import common.WS")
        result = _get_import_full_path(node)
        assert "common" in result
        assert "WS" in result

    def test_get_import_full_path_with_alias(self):
        node = _parse_import_tree("%import common.CNAME -> NAME")
        result = _get_import_full_path(node)
        assert "common" in result
        assert "CNAME" in result

    def test_get_import_path_none_tree_returns_empty(self):
        """_get_import_path returns '' when no import_path child in node."""
        # Build a minimal Tree with no import_path child
        empty_import = Tree("import", [])  # type: ignore[arg-type]
        assert _get_import_path(empty_import) == ""

    def test_is_relative_path_no_path_child(self):
        """_is_relative_path returns False when no import_path child."""
        empty_import = Tree("import", [])  # type: ignore[arg-type]
        assert _is_relative_path(empty_import) is False

    def test_get_import_full_path_no_path_child(self):
        """_get_import_full_path returns '' when no import_path child."""
        empty_import = Tree("import", [])  # type: ignore[arg-type]
        assert _get_import_full_path(empty_import) == ""

    def test_has_alias_empty(self):
        """_has_alias returns False for empty Tree."""
        assert _has_alias(Tree("import", [])) is False  # type: ignore[arg-type]

    def test_get_import_symbol_no_names(self):
        """_get_import_symbol returns '' when no import_path child."""
        assert _get_import_symbol(Tree("import", [])) == ""  # type: ignore[arg-type]

    def test_get_import_symbols_multi_import(self):
        node = _parse_import_tree("%import common (WS, NUMBER, CNAME)")
        assert _get_import_symbols(node) == ["WS", "NUMBER", "CNAME"]
        assert _get_import_symbol(node) == "WS"


# ---------------------------------------------------------------------------
# %import grouping integration tests
# ---------------------------------------------------------------------------


class TestImportGrouping:
    def test_group_imports_sort_and_group(self):
        """Imports are sorted alphabetically and grouped by path prefix."""
        grammar = """
start: rule1
rule1: "a"
%import units.WS_INLINE
%import common.CNAME
%import units.NUMBER
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=False))
        idx_common = formatted.index("%import common.CNAME")
        idx_units_n = formatted.index("%import units.NUMBER")
        idx_units_w = formatted.index("%import units.WS_INLINE")
        assert idx_common < idx_units_n < idx_units_w
        # Blank line separates groups
        assert "\n\n" in formatted[idx_common:idx_units_n]

    def test_group_imports_relative_first(self):
        """Relative-path imports appear before absolute-path imports."""
        grammar = """
start: rule1
rule1: "a"
%import import_path_a.CNAME
%import import_path_a.NUMBER
%import .relative.WS_INLINE
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=False))
        idx_rel = formatted.index("%import .relative.WS_INLINE")
        idx_abs = formatted.index("%import import_path_a.CNAME")
        assert idx_rel < idx_abs

    def test_group_imports_disabled(self):
        """When group_imports=False, import order matches the source."""
        grammar = """
start: rule1
rule1: "a"
%import units.WS_INLINE
%import common.CNAME
"""
        formatted = format_text(grammar, cfg(group_imports=False))
        assert formatted.index("%import units.WS_INLINE") < formatted.index("%import common.CNAME")

    def test_collapse_imports(self):
        """Same-path non-aliased imports collapse into multi-import form."""
        grammar = """
start: rule1
rule1: "a"
%import common.NUMBER
%import common.WS_INLINE
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import common (NUMBER, WS_INLINE)" in formatted
        assert "%import common.NUMBER\n" not in formatted
        assert "%import common.WS_INLINE\n" not in formatted

    def test_collapse_imports_aliased_stays_separate(self):
        """Aliased imports are never collapsed."""
        grammar = """
start: rule1
rule1: "a"
%import common.CNAME -> NAME
%import common.WS_INLINE
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import common.CNAME -> NAME" in formatted

    def test_group_imports_with_alias_order(self):
        """Aliased import appears for same-path in output."""
        grammar = """
start: rule1
rule1: "a"
%import common.WS
%import common.CNAME -> NAME
"""
        formatted = format_text(grammar, cfg(group_imports=True))
        assert "CNAME" in formatted
        assert "WS" in formatted

    def test_collapse_imports_preserves_multi_dot_relative_paths(self):
        """Collapsing multi-dot relative imports preserves all leading dots."""
        grammar = """
start: rule1
rule1: "a"
%import ..common.WS
%import ..common.NUMBER
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import ..common (NUMBER, WS)" in formatted
        assert "%import .common (" not in formatted

    def test_group_imports_separates_single_and_multi_dot_relative_groups(self):
        """Single-dot, multi-dot, and absolute imports stay in distinct groups, relative-first."""
        grammar = """
start: rule1
rule1: "a"
%import common.WS
%import .local.A
%import ..parent.B
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=False))
        idx_parent = formatted.index("%import ..parent.B")
        idx_local = formatted.index("%import .local.A")
        idx_abs = formatted.index("%import common.WS")
        assert idx_parent < idx_local < idx_abs
        assert "\n\n" in formatted[idx_parent:idx_local]
        assert "\n\n" in formatted[idx_local:idx_abs]


# ---------------------------------------------------------------------------
# %ignore grouping integration tests
# ---------------------------------------------------------------------------


class TestIgnoreGrouping:
    def test_group_ignores_at_end(self):
        """All %ignore directives are moved to end of file."""
        grammar = """
%ignore WS
rule1: "a"
rule2: "b"
"""
        formatted = format_text(grammar, cfg(group_ignores=True))
        assert formatted.index("rule1") < formatted.index("rule2") < formatted.index("%ignore WS")

    def test_group_ignores_no_blank_between(self):
        """Multiple %ignore lines have no blank lines between them."""
        grammar = """
rule1: "a"
%ignore WS
%ignore COMMENT
"""
        formatted = format_text(grammar, cfg(group_ignores=True))
        idx_ws = formatted.index("%ignore WS")
        idx_comment = formatted.index("%ignore COMMENT")
        between = formatted[idx_ws:idx_comment]
        assert "\n\n" not in between

    def test_group_ignores_disabled(self):
        """When group_ignores=False, %ignore stays in source position."""
        grammar = """
%ignore WS
rule1: "a"
"""
        formatted = format_text(grammar, cfg(group_ignores=False))
        assert formatted.index("%ignore WS") < formatted.index("rule1")

    def test_ignore_with_token_child_direct(self):
        """ignore() Token child branch is exercised."""
        from lark_parser_formatter.comments import CommentStash
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(), CommentStash())
        v.write("PREV\n\n")
        tok = Token("TERMINAL", "WS")
        ignore_tree = Tree("ignore", [Token("PERCENT", "%"), tok])  # type: ignore[arg-type]
        ignore_tree.meta.line = 0
        ignore_tree.meta.end_line = 0
        v.ignore(ignore_tree)
        assert "%ignore WS" in "".join(v.output)

    def test_collapse_and_aliased_same_path_stay_grouped_without_blank(self):
        """Collapsed multi-import and aliased import from the same path have no blank line between them."""
        grammar = """
start: CNAME INT WS_INLINE
%import common.INT
%import common.WS_INLINE
%import common.CNAME -> NAME
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        expected = "%import common (INT, WS_INLINE)\n%import common.CNAME -> NAME"
        assert expected in formatted


# ---------------------------------------------------------------------------
# Multi-import collapse & #region boundary tests (Block A)
# ---------------------------------------------------------------------------


class TestMultiImportCollapseAndRegions:
    def test_collapse_existing_multi_import_with_single_import(self):
        grammar = """
start: WS NUMBER CNAME
%import common (WS, NUMBER)
%import common.CNAME
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import common (CNAME, NUMBER, WS)\n" in formatted
        assert format_text(formatted, cfg(group_imports=True, collapse_imports=True)) == formatted

    def test_collapse_two_multi_imports_and_deduplicate(self):
        grammar = """
start: CNAME DIGIT NUMBER WS
%import common (WS, NUMBER)
%import common (NUMBER, CNAME, DIGIT)
"""
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import common (CNAME, DIGIT, NUMBER, WS)\n" in formatted
        assert formatted.count("%import") == 1
        assert format_text(formatted, cfg(group_imports=True, collapse_imports=True)) == formatted

    def test_single_multi_import_sorted_and_deduplicated(self):
        grammar_two = "start: CNAME WS\n%import common (WS, CNAME, WS)\n"
        formatted_two = format_text(grammar_two, cfg(group_imports=True, collapse_imports=True))
        assert "%import common (CNAME, WS)\n" in formatted_two
        assert format_text(formatted_two) == formatted_two

        grammar_one = "start: WS\n%import common (WS, WS)\n"
        formatted_one = format_text(grammar_one, cfg(group_imports=True, collapse_imports=True))
        assert "%import common.WS\n" in formatted_one
        assert "(" not in formatted_one
        assert format_text(formatted_one) == formatted_one

    def test_relative_bare_dot_imports_not_collapsed_into_invalid_syntax(self):
        grammar = "start: A B\n%import .B\n%import .A\n"
        formatted = format_text(grammar, cfg(group_imports=True, collapse_imports=True))
        assert "%import .A\n%import .B\n" in formatted
        assert format_text(formatted) == formatted

    def test_region_boundaries_preserve_import_and_ignore_enclosure(self):
        grammar = """
start: NUMBER WS

// #region Imports
%import common.WS
%import common.NUMBER
// #endregion

// #region Ignores
%ignore WS
// #endregion

tail_rule: "x"
"""
        formatted = format_text(grammar)
        expected = (
            "start     : NUMBER WS\n"
            "\n"
            "// #region Imports\n"
            "%import common (NUMBER, WS)\n"
            "// #endregion\n"
            "\n"
            "// #region Ignores\n"
            "%ignore WS\n"
            "// #endregion\n"
            "\n"
            'tail_rule : "x"\n'
        )
        assert formatted == expected
        assert format_text(formatted) == formatted

    def test_region_boundaries_preserve_explicit_inner_blank_lines(self):
        grammar = """
// #region Parser Rules

start: expr
expr: NUMBER

// #endregion

// #region Imports



%import common.WS
%import common.NUMBER



// #endregion
"""
        formatted = format_text(grammar)
        expected = (
            "// #region Parser Rules\n"
            "\n"
            "start : expr\n"
            "\n"
            "expr  : NUMBER\n"
            "\n"
            "// #endregion\n"
            "\n"
            "// #region Imports\n"
            "\n"
            "%import common (NUMBER, WS)\n"
            "\n"
            "// #endregion\n"
        )
        assert formatted == expected
        assert format_text(formatted) == formatted
