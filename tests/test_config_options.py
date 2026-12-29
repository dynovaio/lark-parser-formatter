"""
Comprehensive tests for every FormatterConfig option.

One test class per option, with both the ON and OFF (or variant) cases verified
against concrete grammar snippets.  The tests use the public `format_text` API
so they exercise the full formatting pipeline.
"""

from lark_parser_formatter.api import format_text
from lark_parser_formatter.config import FormatterConfig


def cfg(**kwargs) -> FormatterConfig:
    return FormatterConfig(**kwargs)


# ---------------------------------------------------------------------------
# align_colons
# ---------------------------------------------------------------------------


class TestAlignColons:
    """align_colons: 'none' | 'trailing' | 'hanging'"""

    GRAMMAR = 'rule: "a"\nlong_rule_name: "b"\n'
    MULTIALT = 'rule: "a" | "b"\nlong_rule_name: "c" | "d"\n'

    def test_none_single_line_no_padding(self):
        """none: colon placed directly after name, no padding."""
        r = format_text('rule: "a"\n', cfg(align_colons="none"))
        assert 'rule: "a"' in r
        assert "rule : " not in r
        assert "rule  : " not in r

    def test_none_multiline_no_padding(self):
        """none: multi-line rules also have no padding before colon."""
        r = format_text(
            'rule: "a" | "b"\n',
            cfg(align_colons="none", allow_short_rules_on_a_single_line=False),
        )
        assert 'rule: "a"' in r
        assert " : " not in r

    def test_none_unequal_names_no_alignment(self):
        """none: rules with different name lengths are NOT aligned."""
        r = format_text(self.GRAMMAR, cfg(align_colons="none"))
        assert 'rule: "a"' in r
        assert 'long_rule_name: "b"' in r

    def test_trailing_aligns_colons_globally(self):
        """trailing: all colons are padded to the same column."""
        r = format_text(self.GRAMMAR, cfg(align_colons="trailing"))
        lines = [line for line in r.splitlines() if ":" in line]
        colon_positions = [line.index(":") for line in lines]
        assert len(set(colon_positions)) == 1, f"Colons not aligned: {colon_positions}"

    def test_trailing_single_line_has_padding(self):
        r = format_text('rule: "a"\n', cfg(align_colons="trailing"))
        assert " : " in r  # at least one space before colon

    def test_hanging_short_rule_no_padding(self):
        """hanging: short rules have colon directly after name (no alignment padding)."""
        r = format_text('rule: "a"\n', cfg(align_colons="hanging"))
        assert 'rule: "a"' in r
        # Must not apply trailing-style padding
        assert "rule " not in r.split(":")[0]  # no space before colon

    def test_hanging_multiline_expands_when_overrule_false(self):
        """hanging + single_line_overrules=False → always expands."""
        r = format_text(
            'rule: "a" | "b"\n',
            cfg(
                align_colons="hanging",
                single_line_overrules_hanging_colon=False,
            ),
        )
        assert '| "b"' in r

    def test_hanging_continuation_indented(self):
        """hanging: pipe alternatives are indented."""
        r = format_text(
            'rule: "a" | "b"\n',
            cfg(
                align_colons="hanging",
                allow_short_rules_on_a_single_line=False,
            ),
        )
        assert "rule: " in r
        assert '    | "b"' in r


# ---------------------------------------------------------------------------
# indent_width
# ---------------------------------------------------------------------------


class TestIndentWidth:
    MULTIALT = 'rule: "a" | "b" | "c"\n'

    def test_indent_width_2(self):
        r = format_text(
            self.MULTIALT,
            cfg(indent_width=2, allow_short_rules_on_a_single_line=False),
        )
        assert '  | "b"' in r

    def test_indent_width_4_default(self):
        r = format_text(
            self.MULTIALT,
            cfg(indent_width=4, allow_short_rules_on_a_single_line=False),
        )
        assert '    | "b"' in r

    def test_indent_width_8(self):
        r = format_text(
            self.MULTIALT,
            cfg(indent_width=8, allow_short_rules_on_a_single_line=False),
        )
        assert '        | "b"' in r


# ---------------------------------------------------------------------------
# use_tab / tab_width
# ---------------------------------------------------------------------------


class TestTabIndentation:
    MULTIALT = 'rule: "a" | "b"\n'

    def test_use_tab_true(self):
        r = format_text(
            self.MULTIALT,
            cfg(use_tab=True, allow_short_rules_on_a_single_line=False),
        )
        assert "\t" in r
        assert '| "b"' in r

    def test_use_tab_false_uses_spaces(self):
        r = format_text(
            self.MULTIALT,
            cfg(use_tab=False, indent_width=4, allow_short_rules_on_a_single_line=False),
        )
        assert "\t" not in r
        assert '    | "b"' in r


# ---------------------------------------------------------------------------
# max_empty_lines_to_keep
# ---------------------------------------------------------------------------


class TestMaxEmptyLines:
    # Three blank lines between rules in the source
    GRAMMAR = 'rule1: "a"\n\n\n\nrule2: "b"\n'

    def test_max_0_collapses_all_blanks(self):
        r = format_text(self.GRAMMAR, cfg(max_empty_lines_to_keep=0, min_empty_lines=0))
        assert "\n\n" not in r

    def test_max_1_keeps_one_blank(self):
        r = format_text(self.GRAMMAR, cfg(max_empty_lines_to_keep=1, min_empty_lines=0))
        # At most one blank line
        assert "\n\n\n" not in r
        assert "\n\n" in r

    def test_max_2_keeps_up_to_two_blanks(self):
        # Source has 3 blank lines; max_empty_lines_to_keep=2 → 2 blank lines
        r = format_text(self.GRAMMAR, cfg(max_empty_lines_to_keep=2, min_empty_lines=0))
        assert "\n\n\n" in r
        assert "\n\n\n\n" not in r


# ---------------------------------------------------------------------------
# min_empty_lines
# ---------------------------------------------------------------------------


class TestMinEmptyLines:
    GRAMMAR_ADJACENT = 'rule1: "a"\nrule2: "b"\nrule3: "c"\n'

    def test_min_0_no_mandatory_blank(self):
        r = format_text(self.GRAMMAR_ADJACENT, cfg(min_empty_lines=0, max_empty_lines_to_keep=0))
        assert "\n\n" not in r

    def test_min_1_inserts_one_blank(self):
        r = format_text(self.GRAMMAR_ADJACENT, cfg(min_empty_lines=1))
        assert "\n\nrule2" in r or "\n\nrule3" in r

    def test_min_2_inserts_two_blanks(self):
        r = format_text(
            self.GRAMMAR_ADJACENT,
            cfg(min_empty_lines=2, max_empty_lines_to_keep=2),
        )
        # Two blank lines between rules = three consecutive newlines
        assert "\n\n\nrule2" in r


# ---------------------------------------------------------------------------
# column_limit
# ---------------------------------------------------------------------------


class TestColumnLimit:
    # Rule just over 40 chars when formatted
    LONG = 'rule: "aaaaaaaaaa" | "bbbbbbbbbb" | "cccccccccc"\n'

    def test_high_limit_collapses(self):
        r = format_text(self.LONG, cfg(column_limit=200, allow_short_rules_on_a_single_line=True))
        assert '"aaaaaaaaaa" | "bbbbbbbbbb" | "cccccccccc"' in r

    def test_low_limit_expands(self):
        r = format_text(self.LONG, cfg(column_limit=20))
        assert '| "bbbbbbbbbb"' in r


# ---------------------------------------------------------------------------
# grouped_alignments
# ---------------------------------------------------------------------------


class TestGroupedAlignments:
    GRAMMAR = 'short: "a"\nlong_name: "b"\n\ntoken_a: "c"\ntoken_longer: "d"\n'

    def test_global_false_all_rules_aligned_together(self):
        """grouped_alignments=False: single global colon column for all rules."""
        r = format_text(self.GRAMMAR, cfg(grouped_alignments=False, align_colons="trailing"))
        lines = [line for line in r.splitlines() if ":" in line and not line.startswith("%")]
        colon_cols = [line.index(":") for line in lines]
        assert len(set(colon_cols)) == 1, f"Not globally aligned: {colon_cols}"

    def test_global_true_groups_aligned_separately(self):
        """grouped_alignments=True: blank-line groups have independent alignment."""
        r = format_text(self.GRAMMAR, cfg(grouped_alignments=True, align_colons="trailing"))
        # With 2 groups, the second group should align to 'token_longer', not to 'long_name'
        lines = [line for line in r.splitlines() if ":" in line]
        colon_cols = [line.index(":") for line in lines]
        # Not all at the same column because groups differ
        assert len(set(colon_cols)) > 1


# ---------------------------------------------------------------------------
# comment_style
# ---------------------------------------------------------------------------


class TestCommentStyle:
    GRAMMAR = 'rule: "a" // c-style comment\n'
    GRAMMAR_HASH = 'rule: "a" # hash-style comment\n'

    def test_output_slash_style(self):
        r = format_text(self.GRAMMAR, cfg(comment_style="//", lift_inline_comments=False))
        assert "// c-style comment" in r

    def test_output_hash_style(self):
        r = format_text(self.GRAMMAR, cfg(comment_style="#", lift_inline_comments=False))
        assert "# c-style comment" in r

    def test_input_hash_converted_to_slash(self):
        """Input # comments are converted to // when comment_style='//'."""
        r = format_text(self.GRAMMAR_HASH, cfg(comment_style="//", lift_inline_comments=False))
        assert "// hash-style comment" in r
        assert "#" not in r

    def test_input_slash_converted_to_hash(self):
        """Input // comments are converted to # when comment_style='#'."""
        r = format_text(self.GRAMMAR, cfg(comment_style="#", lift_inline_comments=False))
        assert "# c-style comment" in r
        assert "//" not in r


# ---------------------------------------------------------------------------
# align_labels
# ---------------------------------------------------------------------------


class TestAlignLabels:
    GRAMMAR = 'rule: "a" -> short\n    | "bb" -> longer\n    | "ccc" -> longest_label\n'

    def test_align_labels_true_arrows_at_same_column(self):
        r = format_text(
            self.GRAMMAR,
            cfg(align_labels=True, allow_short_rules_on_a_single_line=False),
        )
        lines = [line for line in r.splitlines() if "->" in line]
        cols = [line.index("->") for line in lines]
        assert len(cols) >= 2
        assert len(set(cols)) == 1, f"Arrows not aligned: {cols}"

    def test_align_labels_false_no_extra_padding(self):
        r = format_text(
            self.GRAMMAR,
            cfg(align_labels=False, allow_short_rules_on_a_single_line=False),
        )
        # Each -> should follow directly after 1 space from the value
        assert "-> short" in r
        assert "-> longer" in r


# ---------------------------------------------------------------------------
# align_first_tokens
# ---------------------------------------------------------------------------


class TestAlignFirstTokens:
    GRAMMAR = 'rule: "a"\n    | "bb"\n    | "ccc"\n'

    def test_align_first_tokens_true(self):
        r = format_text(
            self.GRAMMAR,
            cfg(
                align_first_tokens=True,
                align_colons="trailing",
                allow_short_rules_on_a_single_line=False,
            ),
        )
        lines = [line for line in r.splitlines() if line.strip().startswith(("|", '"'))]
        # First token after | should be at same column
        token_cols = []
        for line in lines:
            if "| " in line:
                after_pipe = line.index("| ") + 2
                token_cols.append(after_pipe)
        if token_cols:
            assert len(set(token_cols)) == 1, f"First tokens not aligned: {token_cols}"

    def test_align_first_tokens_false(self):
        r = format_text(
            self.GRAMMAR,
            cfg(align_first_tokens=False, allow_short_rules_on_a_single_line=False),
        )
        # "| bb" is the second alternative and always appears on its own line
        assert '| "bb"' in r


# ---------------------------------------------------------------------------
# allow_short_rules_on_a_single_line
# ---------------------------------------------------------------------------


class TestAllowShortRules:
    SHORT = 'rule: "a" | "b" | "c"\n'
    LONG = 'rule: "aaaaaaaaaaaaaaaaaaa" | "bbbbbbbbbbbbbbbbbbb" | "ccccccccccccccccccc"\n'

    def test_true_collapses_short(self):
        r = format_text(self.SHORT, cfg(allow_short_rules_on_a_single_line=True))
        assert '"a" | "b" | "c"' in r

    def test_false_always_expands(self):
        r = format_text(self.SHORT, cfg(allow_short_rules_on_a_single_line=False))
        assert '| "b"' in r
        assert '"a" | "b"' not in r

    def test_long_rule_always_expands(self):
        """Even with allow_short=True, long rules expand to multi-line."""
        r = format_text(self.LONG, cfg(allow_short_rules_on_a_single_line=True, column_limit=40))
        assert '| "bbbbbbbbbbbbbbbbbbb"' in r


# ---------------------------------------------------------------------------
# single_line_overrules_hanging_colon
# ---------------------------------------------------------------------------


class TestSingleLineOverrulesHanging:
    GRAMMAR = 'short: "a" | "b"\n'

    def test_overrule_true_collapses_even_in_hanging(self):
        r = format_text(
            self.GRAMMAR,
            cfg(
                align_colons="hanging",
                single_line_overrules_hanging_colon=True,
                allow_short_rules_on_a_single_line=True,
            ),
        )
        assert '"a" | "b"' in r

    def test_overrule_false_always_expands_in_hanging(self):
        r = format_text(
            self.GRAMMAR,
            cfg(align_colons="hanging", single_line_overrules_hanging_colon=False),
        )
        assert '| "b"' in r


# ---------------------------------------------------------------------------
# allow_short_blocks_on_a_single_line
# ---------------------------------------------------------------------------


class TestAllowShortBlocks:
    GRAMMAR = 'rule: "x" ("a" | "b") "y"\n'

    def test_true_keeps_group_inline(self):
        r = format_text(self.GRAMMAR, cfg(allow_short_blocks_on_a_single_line=True))
        assert '("a" | "b")' in r

    def test_false_expands_group(self):
        r = format_text(self.GRAMMAR, cfg(allow_short_blocks_on_a_single_line=False))
        assert '| "b"' in r

    def test_uses_full_column_limit_not_two_thirds(self):
        # At column_limit=80, 2/3 * 80 = 53.33; the block opens at col 44 with len 10 + ')' = 55 <= 80.
        grammar = "clause_order_by: ORDER BY order_by_target (ASC | DESC)?\n"
        r = format_text(
            grammar,
            cfg(
                align_colons="trailing",
                align_pipes_with_colon=True,
                allow_short_blocks_on_a_single_line=True,
                allow_short_rules_on_a_single_line=False,
                column_limit=80,
            ),
        )
        assert "clause_order_by : ORDER BY order_by_target (ASC | DESC)?\n" == r

    def test_exact_boundary_counts_closing_delimiter(self):
        # 'r : (A | B)' -> cursor before 'A' is col 5, len('A | B') == 5, closing ')' is +1 -> total 11.
        grammar = "r: (A | B)\n"
        fits = format_text(
            grammar,
            cfg(
                align_colons="trailing",
                allow_short_blocks_on_a_single_line=True,
                allow_short_rules_on_a_single_line=False,
                column_limit=11,
            ),
        )
        assert fits == "r : (A | B)\n"

        wraps = format_text(
            grammar,
            cfg(
                align_colons="trailing",
                allow_short_blocks_on_a_single_line=True,
                allow_short_rules_on_a_single_line=False,
                column_limit=10,
            ),
        )
        assert wraps == "r : (A\n        | B)\n"

    def test_short_rules_still_use_two_thirds_limit(self):
        # 'r : AAAAAAAAAAAAAAAAAA | BBBBBBBBBBBBBBBBBB' -> len=43.
        # With column_limit=60: full=60 (fits), 2/3=40 (expands).
        grammar = "r: AAAAAAAAAAAAAAAAAA | BBBBBBBBBBBBBBBBBB\n"
        r = format_text(
            grammar,
            cfg(
                align_colons="trailing",
                allow_short_rules_on_a_single_line=True,
                column_limit=60,
            ),
        )
        assert "\n    | BBBBBBBBBBBBBBBBBB\n" in r


# ---------------------------------------------------------------------------
# align_trailing_comments
# ---------------------------------------------------------------------------


class TestAlignTrailingComments:
    GRAMMAR = 'rule1: "a"   // first\nrule2: "bbb" // second\n'

    def test_true_comments_at_same_column(self):
        r = format_text(self.GRAMMAR, cfg(align_trailing_comments=True, lift_inline_comments=False))
        lines = [line for line in r.splitlines() if "//" in line]
        comment_cols = [line.index("//") for line in lines]
        assert len(comment_cols) == 2
        assert comment_cols[0] == comment_cols[1], f"Comments not aligned: {comment_cols}"

    def test_false_comments_not_forced_to_same_column(self):
        r = format_text(self.GRAMMAR, cfg(align_trailing_comments=False, lift_inline_comments=False))
        lines = [line for line in r.splitlines() if "//" in line]
        # With short rule names the padded columns may still differ
        assert len(lines) == 2


# ---------------------------------------------------------------------------
# lift_inline_comments
# ---------------------------------------------------------------------------


class TestLiftInlineComments:
    MULTIALT = 'VERB: "like"\n    | "flies"  // last alternative comment\n'
    IMPORT = "%import common.WS // ws comment\n"
    IGNORE = "%ignore WS // ignore comment\n"

    def test_lift_true_alternative_comment_before_pipe(self):
        r = format_text(
            self.MULTIALT,
            cfg(lift_inline_comments=True, allow_short_rules_on_a_single_line=False),
        )
        idx_comment = r.index("// last alternative comment")
        idx_pipe = r.index('| "flies"')
        assert idx_comment < idx_pipe, "Comment must appear before | alternative"
        assert idx_comment > r.index("VERB"), "Comment must be inside rule body"

    def test_lift_false_comment_stays_inline(self):
        r = format_text(
            self.MULTIALT,
            cfg(lift_inline_comments=False, allow_short_rules_on_a_single_line=False, align_trailing_comments=False),
        )
        assert '"flies"  // last alternative comment' in r

    def test_lift_true_import_comment_lifted(self):
        r = format_text(self.IMPORT, cfg(lift_inline_comments=True))
        assert "// ws comment\n%import common.WS" in r

    def test_lift_false_import_comment_inline(self):
        r = format_text(self.IMPORT, cfg(lift_inline_comments=False))
        assert "%import common.WS" in r
        assert "// ws comment" in r
        assert r.index("%import") < r.index("// ws comment")

    def test_lift_true_ignore_comment_lifted(self):
        r = format_text(self.IGNORE, cfg(lift_inline_comments=True))
        assert "// ignore comment\n%ignore WS" in r

    def test_lift_false_ignore_comment_inline(self):
        r = format_text(self.IGNORE, cfg(lift_inline_comments=False, align_trailing_comments=False))
        # Formatter appends inline comment after 2 spaces
        assert "WS  // ignore comment" in r


# ---------------------------------------------------------------------------
# group_imports
# ---------------------------------------------------------------------------


class TestGroupImports:
    GRAMMAR = "%import units.WS_INLINE\n%import common.CNAME -> NAME\n%import units.NUMBER\n"

    def test_group_true_sorted_by_path(self):
        r = format_text(self.GRAMMAR, cfg(group_imports=True, collapse_imports=False))
        # common must come before units (alphabetical)
        assert r.index("common") < r.index("units")
        # Same path group: units.NUMBER and units.WS_INLINE together (no blank between)
        idx_number = r.index("units.NUMBER")
        idx_ws = r.index("units.WS_INLINE")
        # They should be adjacent (no blank line between them)
        between = r[min(idx_number, idx_ws) : max(idx_number, idx_ws)]
        assert "\n\n" not in between, "Imports from same path should not have blank line"

    def test_group_false_preserves_source_order(self):
        r = format_text(self.GRAMMAR, cfg(group_imports=False))
        assert r.index("WS_INLINE") < r.index("CNAME")

    def test_group_true_blank_between_path_groups(self):
        r = format_text(self.GRAMMAR, cfg(group_imports=True))
        # There should be a blank line between the common group and units group
        assert "\n\n" in r  # At least one blank line


# ---------------------------------------------------------------------------
# collapse_imports
# ---------------------------------------------------------------------------


class TestCollapseImports:
    NO_ALIAS = "%import common.CNAME\n%import common.WS\n%import common.NUMBER\n"
    WITH_ALIAS = "%import common.CNAME -> NAME\n%import common.WS\n"

    def test_collapse_true_merges_same_path(self):
        r = format_text(self.NO_ALIAS, cfg(collapse_imports=True))
        # Should produce %import common(CNAME, WS, NUMBER) or similar multi-import
        assert "common" in r
        assert r.count("%import") == 1

    def test_collapse_false_keeps_separate(self):
        r = format_text(self.NO_ALIAS, cfg(collapse_imports=False))
        assert r.count("%import") == 3

    def test_collapse_skips_aliased_imports(self):
        """Aliased imports cannot be collapsed; they remain as separate lines."""
        r = format_text(self.WITH_ALIAS, cfg(collapse_imports=True))
        # CNAME -> NAME must remain separate
        assert "CNAME -> NAME" in r or "-> NAME" in r


# ---------------------------------------------------------------------------
# group_ignores
# ---------------------------------------------------------------------------


class TestGroupIgnores:
    GRAMMAR = "rule: WS\n%ignore WS\nother: NL\n%ignore NL\n"

    def test_group_true_ignores_at_end(self):
        r = format_text(self.GRAMMAR, cfg(group_ignores=True))
        last_rule_idx = r.rindex("other")
        first_ignore_idx = r.index("%ignore")
        assert first_ignore_idx > last_rule_idx, "%ignore should be after all rules"

    def test_group_true_no_blank_between_ignores(self):
        r = format_text(self.GRAMMAR, cfg(group_ignores=True))
        idx1 = r.index("%ignore WS")
        idx2 = r.index("%ignore NL")
        between = r[idx1:idx2]
        assert "\n\n" not in between, "No blank lines between grouped ignores"

    def test_group_false_preserves_order(self):
        r = format_text(self.GRAMMAR, cfg(group_ignores=False))
        assert r.index("%ignore WS") < r.index("other")
