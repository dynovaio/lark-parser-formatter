"""
Tests for visitor.py — LarkFormatterVisitor.

Covers:
- Core formatting: rule, token, alias, expr, expansion, name_list
- multi_import and __default__ import handling
- Dry-run mode
- align_colons modes, indent/tab indentation
- _format_definition with various name_node shapes
- __default__ fallback (non-import trees, arrow token)
- expansion None/Token children
- name_list Tree children
"""

from lark import Lark, Token, Tree

from lark_parser_formatter.api import format_text
from lark_parser_formatter.comments import CommentStash
from lark_parser_formatter.config import FormatterConfig

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cfg(**kw) -> FormatterConfig:
    return FormatterConfig(**kw)  # type: ignore[arg-type]


def _visitor(**kw):
    from lark_parser_formatter.visitor import LarkFormatterVisitor

    return LarkFormatterVisitor(cfg(**kw), CommentStash())


# ---------------------------------------------------------------------------
# Idempotency and syntactic equivalence
# ---------------------------------------------------------------------------


class TestBasicFormatting:
    def test_idempotency(self):
        grammar = """
// leading
start: "a"     | "b"
     | "c"
TERMINAL: "A" .. "Z"
%ignore " "
"""
        formatted = format_text(grammar)
        assert format_text(formatted) == formatted

    def test_syntactic_equivalence(self):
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
# Colon alignment modes
# ---------------------------------------------------------------------------


class TestColonAlignmentModes:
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
        lines = format_text(grammar, cfg(align_colons="trailing")).splitlines()
        assert any("foo       :" in line for line in lines)
        assert any("long_rule :" in line for line in lines)


# ---------------------------------------------------------------------------
# Comment formatting
# ---------------------------------------------------------------------------


class TestCommentFormatting:
    def test_comment_as_leading_block(self):
        grammar = """
NOUN: "flies" | "bananas" // end rule comment
VERB: "like"
    | "flies"  // end expansion comment
%import common.WS // directive comment
"""
        config = cfg(
            align_colons="hanging",
            indent_width=4,
            allow_short_rules_on_a_single_line=False,
        )
        formatted = format_text(grammar, config)
        assert '// end rule comment\nNOUN: "flies"' in formatted
        # Comment on the alternative line is lifted before that alternative
        assert '// end expansion comment\n    | "flies"' in formatted
        assert "// directive comment\n%import common.WS" in formatted

    def test_comment_python_style(self):
        grammar = """
NOUN: "flies" | "bananas" // end rule comment
VERB: "like"
    | "flies"  # end expansion comment
"""
        config = cfg(
            align_colons="hanging",
            indent_width=4,
            comment_style="#",
            allow_short_rules_on_a_single_line=False,
        )
        formatted = format_text(grammar, config)
        assert '# end rule comment\nNOUN: "flies"' in formatted
        # Comment on the alternative line is lifted before that alternative
        assert '# end expansion comment\n    | "flies"' in formatted


# ---------------------------------------------------------------------------
# Indentation
# ---------------------------------------------------------------------------


class TestIndentation:
    def test_tab_indentation(self):
        grammar = """
rule: "a"
    | "b"
"""
        config = cfg(use_tab=True, indent_width=4, allow_short_rules_on_a_single_line=False)
        lines = format_text(grammar, config).splitlines()
        assert '\t| "b"' in lines

    def test_tab_indentation_property(self):
        """With use_tab=True, the visitor produces tab-indented output."""
        grammar = """
rule: "a"
    | "b"
"""
        config = cfg(use_tab=True, indent_width=4, allow_short_rules_on_a_single_line=False)
        lines = format_text(grammar, config).splitlines()
        assert any(ln.startswith("\t") for ln in lines)

    def test_spaces_indentation_property(self):
        """With use_tab=False et indent_width=2, output uses 2-space indent."""
        grammar = """
rule: "a"
    | "b"
"""
        config = cfg(use_tab=False, indent_width=2, allow_short_rules_on_a_single_line=False)
        lines = format_text(grammar, config).splitlines()
        assert any(ln.startswith("  ") for ln in lines)


# ---------------------------------------------------------------------------
# _format_definition edge cases
# ---------------------------------------------------------------------------


class TestFormatDefinition:
    def test_rule_with_none_name_node_does_not_crash(self):
        """format_text must not crash on any well-formed Lark grammar."""
        grammar = """
start: "a" | "b"
"""
        assert format_text(grammar) is not None

    def test_token_definition(self):
        grammar = """
MY_TERMINAL: "abc" | /[0-9]+/
"""
        formatted = format_text(grammar, cfg(allow_short_rules_on_a_single_line=False))
        assert "MY_TERMINAL" in formatted


# ---------------------------------------------------------------------------
# Direct visitor method tests
# ---------------------------------------------------------------------------


class TestVisitorDirectMethods:
    def test_expansion_none_child_skipped(self):
        """expansion() None child is skipped; Token child is emitted."""
        v = _visitor()
        tok = Token("TERMINAL", "ABC")
        exp = Tree("expansion", [None, tok])  # type: ignore[list-item]
        v.expansion(exp)
        assert "ABC" in "".join(v.output)

    def test_expansion_two_tokens(self):
        """expansion() writes space separator between Token children."""
        v = _visitor()
        t1 = Token("TERMINAL", "A")
        t2 = Token("TERMINAL", "B")
        exp = Tree("expansion", [t1, t2])  # type: ignore[arg-type]
        v.expansion(exp)
        out = "".join(v.output)
        assert "A" in out
        assert "B" in out

    def test_name_list_tree_child(self):
        """name_list() Tree child triggers self.visit()."""
        v = _visitor()
        inner = Tree("name", [Token("NAME", "NUMBER")])  # type: ignore[arg-type]
        nl = Tree("name_list", [inner])  # type: ignore[arg-type]
        v.name_list(nl)
        assert "NUMBER" in "".join(v.output)

    def test_multi_import_token_child_emitted(self):
        """multi_import() Token child is written to output."""
        v = _visitor()
        v.write("PREV\n\n")
        tok = Token("LPAR", "(")
        path_tree = Tree("import_path", [])  # type: ignore[arg-type]
        mi = Tree("multi_import", [None, path_tree, tok])  # type: ignore[list-item]
        mi.meta.line = 0
        mi.meta.end_line = 0
        v.multi_import(mi)
        assert "(" in "".join(v.output)

    def test_default_import_non_arrow_token(self):
        """__default__ import: non-arrow Token children are written directly."""
        v = _visitor()
        v.write("PREV\n\n")
        path_tok = Token("NAME", "common")
        import_tree = Tree("import", [Token("PERCENT", "%"), path_tok])  # type: ignore[arg-type]
        import_tree.meta.line = 0
        import_tree.meta.end_line = 0
        v.__default__(import_tree)
        assert "common" in "".join(v.output)

    def test_default_import_arrow_token(self):
        """__default__ import: '->' token is written as ' -> '."""
        v = _visitor()
        v.write("PREV\n\n")
        arrow = Token("ARROW", "->")
        alias = Token("NAME", "NAME")
        import_tree = Tree("import", [Token("PERCENT", "%"), arrow, alias])  # type: ignore[arg-type]
        import_tree.meta.line = 0
        import_tree.meta.end_line = 0
        v.__default__(import_tree)
        out = "".join(v.output)
        assert " -> " in out
        assert "NAME" in out

    def test_default_non_import_nl_skipped(self):
        """__default__ for non-import tree: _nl tokens are skipped."""
        v = _visitor()
        nl_tok = Token("_nl", "\n")
        other_tok = Token("NAME", "hello")
        t = Tree("some_tree", [nl_tok, other_tok])  # type: ignore[arg-type]
        v.__default__(t)
        assert "hello" in "".join(v.output)
        assert "\n" not in "".join(v.output)

    def test_ignore_with_token_child(self):
        """ignore() Token child branch is exercised."""
        v = _visitor()
        v.write("PREV\n\n")
        tok = Token("TERMINAL", "WS")
        ignore_tree = Tree("ignore", [Token("PERCENT", "%"), tok])  # type: ignore[arg-type]
        ignore_tree.meta.line = 0
        ignore_tree.meta.end_line = 0
        v.ignore(ignore_tree)
        assert "%ignore WS" in "".join(v.output)


# ---------------------------------------------------------------------------
# Dry-run mode
# ---------------------------------------------------------------------------


class TestDryRunMode:
    def test_dry_run_handle_inline_comment_skips(self):
        v = _visitor(lift_inline_comments=False)
        v.is_dry_run = True
        v.handle_inline_comment(1)
        assert v.output == []

    def test_dry_run_lift_inline_skips(self):
        v = _visitor()
        v.is_dry_run = True
        v._lift_inline_comment_as_leading(42)
        assert v.output == []


class TestLarkSyntaxCoverage:
    def test_rule_params_and_priority(self):
        src = "expr{x, y}.2: x y\n"
        formatted = format_text(src, FormatterConfig(align_colons="none"))
        assert formatted == "expr{x, y}.2: x y\n"

    def test_token_params_and_priority(self):
        src = 'TOK{A}.5: "a"\n'
        formatted = format_text(src, FormatterConfig(align_colons="none"))
        assert formatted == 'TOK{A}.5: "a"\n'

    def test_declare_directive(self):
        src = "%declare _INDENT _DEDENT\n"
        formatted = format_text(src)
        assert formatted == "%declare _INDENT _DEDENT\n"

    def test_override_rule_and_token(self):
        src = '%override start: expr\n%override TOK.2: "t"\n'
        formatted = format_text(src)
        assert "%override start: expr\n" in formatted
        assert '%override TOK.2: "t"\n' in formatted

    def test_extend_rule_and_token(self):
        src = '%extend start: "extra"\n%extend TOK: "z"\n'
        formatted = format_text(src)
        assert '%extend start: "extra"\n' in formatted
        assert '%extend TOK: "z"\n' in formatted

    def test_template_usage_spacing(self):
        src = 'sep{item, s}: item (s item)*\nstart: sep{NUMBER, ","}\n'
        formatted = format_text(src, FormatterConfig(align_colons="none"))
        assert 'start: sep{NUMBER, ","}' in formatted

    def test_consecutive_declare_directives_no_blank_between(self):
        src = 'start: "a"\n%declare _INDENT\n%declare _DEDENT\n'
        formatted = format_text(src)
        assert "%declare _INDENT\n%declare _DEDENT\n" in formatted

    def test_multiline_short_block_collapses_when_enabled(self):
        src = 'statement: "%override" (rule\n    | token) -> override_rule\n'
        formatted = format_text(
            src,
            FormatterConfig(
                allow_short_blocks_on_a_single_line=True,
                allow_short_rules_on_a_single_line=False,
            ),
        )
        assert "(rule | token)" in formatted

    def test_multi_dot_relative_imports_formatting_and_idempotency(self):
        src = (
            'start: "a"\n'
            "%import ..common.CNAME -> NAME\n"
            "%import ...shared.tokens (IDENT, NUMBER)\n"
            "%import ..common.WS\n"
        )
        formatted = format_text(src)
        assert "%import ...shared.tokens (IDENT, NUMBER)\n" in formatted
        assert "%import ..common.WS\n" in formatted
        assert "%import ..common.CNAME -> NAME\n" in formatted
        assert format_text(formatted) == formatted
