"""
Tests for comments.py — CommentStash and Comment dataclass.

Covers:
- process_comment lexer callback
- get_comments_before_line
- get_inline_comment
- get_remaining
- Comment injection and retrieval
- comment_style normalisation via _emit_comment_text
- lift_inline_comments behaviour (integration)
- align_trailing_comments (integration)
"""

from lark import Token

from lark_parser_formatter.api import format_text
from lark_parser_formatter.comments import Comment, CommentStash
from lark_parser_formatter.config import FormatterConfig

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def cfg(**kw) -> FormatterConfig:
    defaults = {"allow_short_rules_on_a_single_line": False}
    defaults.update(kw)
    return FormatterConfig(**defaults)  # type: ignore[arg-type]


def _make_comment(text: str, line: int, col: int = 1) -> Comment:
    return Comment(text=text, line=line, column=col, end_line=line, end_column=col + len(text))


def _token(text: str, line: int, col: int = 1) -> Token:
    t = Token("COMMENT", text)
    t.line, t.column, t.end_line, t.end_column = line, col, line, col + len(text)
    return t


# ---------------------------------------------------------------------------
# CommentStash unit tests
# ---------------------------------------------------------------------------


class TestCommentStash:
    def test_process_comment_stores(self):
        stash = CommentStash()
        stash.process_comment(_token("// hello", 1))
        assert len(stash.comments) == 1
        assert stash.comments[0].text == "// hello"

    def test_process_comment_returns_token(self):
        stash = CommentStash()
        t = _token("// x", 1)
        result = stash.process_comment(t)
        assert result is t

    def test_get_comments_before_line(self):
        stash = CommentStash()
        stash.process_comment(_token("// Leading comment", 1))
        stash.process_comment(_token("// Inline comment", 2))
        stash.process_comment(_token("// Trailing comment", 4))

        before_2 = stash.get_comments_before_line(2)
        assert len(before_2) == 1
        assert before_2[0].text == "// Leading comment"
        assert len(stash.comments) == 2

    def test_get_comments_before_line_removes(self):
        stash = CommentStash()
        stash.process_comment(_token("// a", 1))
        stash.process_comment(_token("// b", 3))
        stash.get_comments_before_line(10)
        assert len(stash.comments) == 0

    def test_get_inline_comment(self):
        stash = CommentStash()
        stash.process_comment(_token("// Inline comment", 2, 20))
        c = stash.get_inline_comment(2)
        assert c is not None
        assert c.text == "// Inline comment"
        assert len(stash.comments) == 0

    def test_get_inline_comment_none_on_miss(self):
        stash = CommentStash()
        stash.process_comment(_token("// x", 1))
        assert stash.get_inline_comment(99) is None

    def test_get_remaining(self):
        stash = CommentStash()
        stash.process_comment(_token("// a", 1))
        stash.process_comment(_token("// b", 2))
        remaining = stash.get_remaining()
        assert len(remaining) == 2

    def test_full_flow(self):
        stash = CommentStash()
        for text, line in [("// Leading", 1), ("// Inline", 2), ("// Trailing", 4)]:
            stash.process_comment(_token(text, line))

        before_2 = stash.get_comments_before_line(2)
        assert len(before_2) == 1
        assert before_2[0].text == "// Leading"
        assert len(stash.comments) == 2

        remaining = stash.get_comments_before_line(10)
        assert len(remaining) == 2
        assert remaining[0].text == "// Inline"
        assert remaining[1].text == "// Trailing"
        assert len(stash.comments) == 0


# ---------------------------------------------------------------------------
# _emit_comment_text unit tests
# ---------------------------------------------------------------------------


class TestEmitCommentText:
    def _visitor(self):
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        return LarkFormatterVisitor(FormatterConfig(), CommentStash())

    def test_emit_slash_prefix(self):
        v = self._visitor()
        v._emit_comment_text("// hello world")
        assert "// hello world" in "".join(v.output)

    def test_emit_hash_prefix(self):
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(comment_style="#"), CommentStash())
        v._emit_comment_text("# hello world")
        assert "# hello world" in "".join(v.output)

    def test_emit_bare_text_uses_style(self):
        """Bare comment text (no // or #) is re-prefixed with comment_style."""
        v = self._visitor()
        v._emit_comment_text("bare text here")
        assert "// bare text here" in "".join(v.output)


# ---------------------------------------------------------------------------
# handle_inline_comment unit tests
# ---------------------------------------------------------------------------


class TestHandleInlineComment:
    def test_dry_run_skips(self):
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(lift_inline_comments=False), CommentStash())
        v.is_dry_run = True
        v.handle_inline_comment(1)
        assert v.output == []

    def test_bare_text_inline_comment(self):
        """handle_inline_comment: else branch (bare text without // or #)."""
        cs = CommentStash()
        cs.comments.append(_make_comment("bare text here", 5))
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(lift_inline_comments=False), cs)
        v.write('RULE : "x"')
        v.handle_inline_comment(5)
        assert "bare text here" in "".join(v.output)


# ---------------------------------------------------------------------------
# lift_inline_comments integration tests
# ---------------------------------------------------------------------------


class TestCommentLifting:
    def test_lift_rule_trailing_comment(self):
        """A trailing comment on a rule line is lifted to a leading comment."""
        grammar = """
NOUN: "flies" | "bananas" // end of rule
"""
        formatted = format_text(grammar, cfg(lift_inline_comments=True, align_colons="hanging"))
        idx_comment = formatted.index("// end of rule")
        idx_noun = formatted.index("NOUN")
        assert idx_comment < idx_noun

    def test_lift_alternative_trailing_comment(self):
        grammar = """
VERB: "like"
    | "flies"  // last alternative comment
"""
        formatted = format_text(grammar, cfg(lift_inline_comments=True, align_colons="hanging"))
        idx_comment = formatted.index("// last alternative comment")
        idx_pipe = formatted.index('| "flies"')
        # Comment is lifted to appear before the | alternative, not before VERB
        assert idx_comment < idx_pipe
        # Comment is inside the rule body (after VERB)
        idx_verb = formatted.index("VERB")
        assert idx_comment > idx_verb

    def test_no_lift_inline_comments(self):
        """When lift_inline_comments=False, comments stay at end of line."""
        grammar = """
NOUN: "flies" | "bananas" // end of rule
"""
        formatted = format_text(grammar, cfg(lift_inline_comments=False, align_colons="hanging"))
        assert "// end of rule" in formatted
        assert formatted.index("// end of rule") > formatted.index("NOUN")

    def test_lift_uses_comment_style(self):
        """Lifted comments honour the comment_style config option."""
        grammar = """
VERB: "like"
    | "flies"  // remark
"""
        formatted = format_text(
            grammar,
            cfg(lift_inline_comments=True, comment_style="#", align_colons="hanging"),
        )
        assert "# remark" in formatted
        assert "// remark" not in formatted

    def test_lift_inline_as_leading_dry_run_returns_early(self):
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(), CommentStash())
        v.is_dry_run = True
        v._lift_inline_comment_as_leading(42)
        assert v.output == []

    def test_lift_inline_as_leading_emits_when_found(self):
        cs = CommentStash()
        cs.comments.append(_make_comment("// lifted", 10))
        from lark_parser_formatter.visitor import LarkFormatterVisitor

        v = LarkFormatterVisitor(FormatterConfig(), cs)
        v._lift_inline_comment_as_leading(10)
        assert "lifted" in "".join(v.output)


# ---------------------------------------------------------------------------
# align_trailing_comments integration
# ---------------------------------------------------------------------------


class TestAlignTrailingComments:
    def test_align_trailing_comments_pads(self):
        grammar = """
VERB: "like" | "flies"  // a comment
"""
        config = FormatterConfig(
            align_trailing_comments=True,
            column_limit=80,
            lift_inline_comments=False,
        )
        formatted = format_text(grammar, config)
        assert "// a comment" in formatted

    def test_hash_inline_comment_on_import(self):
        grammar = """
start: r
r: "a"
%import common.NUMBER  # number
"""
        formatted = format_text(grammar, FormatterConfig(lift_inline_comments=False, comment_style="#"))  # type: ignore[call-arg]
        assert "number" in formatted

    def test_hash_inline_comment_on_rule(self):
        grammar = """
NOUN: "flies"  # a noun
"""
        formatted = format_text(grammar, FormatterConfig(lift_inline_comments=False, comment_style="#"))  # type: ignore[call-arg]
        assert "a noun" in formatted


# ---------------------------------------------------------------------------
# Trailing file comments
# ---------------------------------------------------------------------------


class TestTrailingComments:
    def test_trailing_file_comments(self):
        """Comments at end of file (after all rules) are emitted."""
        grammar = """
start: r
r: "a"
// trailing file comment
"""
        formatted = format_text(grammar, FormatterConfig())
        assert "trailing file comment" in formatted

    def test_remaining_comments_after_definitions(self):
        grammar = """
R: "x"
// first trailing
// second trailing
"""
        formatted = format_text(grammar, FormatterConfig())
        assert "first trailing" in formatted
        assert "second trailing" in formatted

    def test_import_inline_comment_no_lift(self):
        grammar = """
start: r
r: "a"
%import common.NUMBER  // number token
"""
        formatted = format_text(grammar, FormatterConfig(lift_inline_comments=False))  # type: ignore[call-arg]
        assert "number token" in formatted


class TestCommentAttacherAndParity:
    def test_normalized_comment_coordinates_across_blank_lines(self):
        from lark_parser_formatter.api import _parse_source

        src = 'rule1: "a"\n\n// comment on line 3\nrule2: "b"\n'
        _, stash = _parse_source(src)
        assert len(stash.comments) == 1
        c = stash.comments[0]
        assert c.line == 3
        assert c.end_line == 3
        assert c.is_inline is False

    def test_leading_comment_travels_with_import_and_blocks_collapse(self):
        src = "start: A B\n// A comment\n%import common.A\n%import common.B\n"
        formatted = format_text(src, FormatterConfig(group_imports=True, collapse_imports=True))
        assert "// A comment\n%import common.A" in formatted
        assert "%import common.B" in formatted
        # A must not be collapsed into multi-import because it carries a comment
        assert "%import common (A, B)" not in formatted

    def test_internal_comment_blocks_single_line_collapse(self):
        src = 'rule: "a"\n    // keep expanded\n    | "b"\n'
        formatted = format_text(
            src,
            FormatterConfig(allow_short_rules_on_a_single_line=True, column_limit=120),
        )
        assert "// keep expanded" in formatted
        assert '| "b"' in formatted

    def test_align_trailing_comments_aligns_to_group_width_not_column_limit(self):
        src = 'a: "x" // c1\nlonger_rule: "yy" // c2\n'
        formatted = format_text(
            src,
            FormatterConfig(
                align_trailing_comments=True,
                lift_inline_comments=False,
                column_limit=80,
                align_colons="none",
            ),
        )
        lines = [ln for ln in formatted.splitlines() if "//" in ln]
        cols = [ln.index("//") for ln in lines]
        assert len(set(cols)) == 1
        # Must align near longest code line (~20), NOT pushed to column 80
        assert cols[0] < 30


class TestReflowCommentsAndLineWrapping:
    def test_reflow_comments_wraps_long_paragraph_idempotently(self):
        src = (
            "// This is a very long leading comment that explains the grammar rule in great detail "
            "and exceeds forty columns easily.\n"
            'start: "a"\n'
        )
        cfg = FormatterConfig(reflow_comments=True, column_limit=45)
        first = format_text(src, cfg)
        second = format_text(first, cfg)
        assert first == second
        comment_lines = [ln for ln in first.splitlines() if ln.startswith("//")]
        assert len(comment_lines) >= 2
        assert all(len(ln) <= 45 for ln in comment_lines)

    def test_reflow_comments_preserves_separators_and_lists(self):
        src = (
            "// ---\n"
            "// - First bullet item that is quite long and should stay separate from the next\n"
            "// - Second bullet item\n"
            'start: "a"\n'
        )
        cfg = FormatterConfig(reflow_comments=True, column_limit=50, comment_style="#")
        formatted = format_text(src, cfg)
        assert "# ---\n" in formatted
        assert "# - First bullet item" in formatted
        assert "# - Second bullet item" in formatted

    def test_reflow_comments_does_not_split_inline_comments(self):
        src = 'start: "a" // an inline comment that is intentionally kept on a single line\n'
        cfg = FormatterConfig(reflow_comments=True, lift_inline_comments=False, column_limit=40)
        formatted = format_text(src, cfg)
        assert formatted.count("//") == 1

    def test_wrap_long_lines_uses_backslash_and_is_semantically_valid(self):
        from lark import Lark

        src = 'start: "alpha" "beta" "gamma" "delta" "epsilon" "zeta" "eta" "theta"\n'
        cfg = FormatterConfig(wrap_long_lines=True, column_limit=40, align_colons="none")
        first = format_text(src, cfg)
        second = format_text(first, cfg)
        assert first == second
        assert " \\\n" in first
        assert Lark(first).parse("alphabetagammadeltaepsilonzetaetatheta") is not None

    def test_wrap_long_lines_disabled_by_default(self):
        src = 'start: "alpha" "beta" "gamma" "delta" "epsilon" "zeta" "eta" "theta"\n'
        formatted = format_text(src, FormatterConfig(column_limit=40))
        assert "\\" not in formatted

    def test_double_slash_hash_prefix_not_double_stripped(self):
        src = '// #region Lexical\n// #1 priority token explanation\nTOK: "x"\n// #endregion\n'
        out_no_reflow = format_text(src, FormatterConfig(reflow_comments=False))
        assert "// #region Lexical\n" in out_no_reflow
        assert "// #1 priority token explanation\n" in out_no_reflow
        assert "// #endregion\n" in out_no_reflow
        assert format_text(out_no_reflow, FormatterConfig(reflow_comments=False)) == out_no_reflow

        out_reflow = format_text(src, FormatterConfig(reflow_comments=True, column_limit=80))
        assert "// #region Lexical\n" in out_reflow
        assert "// #1 priority token explanation\n" in out_reflow
        assert "// #endregion\n" in out_reflow
        assert format_text(out_reflow, FormatterConfig(reflow_comments=True, column_limit=80)) == out_reflow

    def test_reflow_comments_does_not_merge_regions_or_magic_directives(self):
        src = (
            "// -*- mode: lark -*-\n"
            "// Introductory paragraph before directive.\n"
            "// lark-lint: parser=lalr\n"
            "// Paragraph right after lint directive that continues on the\n"
            "// very next comment line.\n"
            "// #region Rules\n"
            "// noqa: E501\n"
            "// lark-fmt: off\n"
            "// Rule explanation before start.\n"
            'start: "a"\n'
            "// #endregion\n"
            "// Trailing prose after endregion.\n"
        )
        cfg_reflow = FormatterConfig(reflow_comments=True, column_limit=80)
        formatted = format_text(src, cfg_reflow)
        lines = formatted.splitlines()
        assert "// -*- mode: lark -*-" in lines
        assert "// lark-lint: parser=lalr" in lines
        assert "// #region Rules" in lines
        assert "// noqa: E501" in lines
        assert "// lark-fmt: off" in lines
        assert "// #endregion" in lines
        assert "// Paragraph right after lint directive that continues on the very next comment" in lines
        assert format_text(formatted, cfg_reflow) == formatted

    def test_short_block_with_internal_comment_stays_multiline_and_preserves_comment(self):
        src = "r: A (B\n    // inner comment\n    | C)\n"
        c = FormatterConfig(allow_short_blocks_on_a_single_line=True, align_pipes_with_colon=True)
        once = format_text(src, c)
        twice = format_text(once, c)
        assert "// inner comment" in once
        assert "| C)" in once
        assert "(B | C)" not in once
        assert once == twice

    def test_outer_alternative_comment_does_not_block_clean_short_block(self):
        src = "r: A\n    // outer comment\n    | B (C | D)\n"
        c = FormatterConfig(allow_short_blocks_on_a_single_line=True, align_pipes_with_colon=True)
        once = format_text(src, c)
        twice = format_text(once, c)
        assert "// outer comment" in once
        assert "(C | D)" in once
        assert once == twice

    def test_multiline_block_first_alt_inline_comment_preserved_when_lifting(self):
        src = "r: A (B // alt0 comment\n    | C)\n"
        c = FormatterConfig(
            allow_short_blocks_on_a_single_line=False,
            lift_inline_comments=True,
            align_pipes_with_colon=True,
        )
        once = format_text(src, c)
        twice = format_text(once, c)
        assert "// alt0 comment" in once
        assert "| C)" in once
        assert once == twice
