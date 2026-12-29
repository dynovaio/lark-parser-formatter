"""CST Visitor for formatting Lark grammars."""

from __future__ import annotations

import re
import textwrap
from collections.abc import Sequence
from dataclasses import dataclass

from lark import Token, Tree
from lark.visitors import Interpreter

from .alignment import AlignmentManager, format_definition_header
from .comments import (
    Comment,
    CommentAttacher,
    CommentStash,
    NodeComments,
    RawSourceBlock,
    StandaloneCommentBlock,
    collect_expansions_nodes,
    is_non_reflowable_comment_body,
    strip_comment_prefix,
)
from .config import FormatterConfig
from .directives import DirectivePlanner, _get_import_path, _SyntheticMultiImport

_COMMENT_MARKER = "\x00LARK_TRAILING_COMMENT\x00"
_RAW_BLOCK_START = "\x00LARK_RAW_START\x00"
_RAW_BLOCK_END = "\x00LARK_RAW_END\x00"
_REFLOW_BREAK_RE = re.compile(r"^([-=*_~#]{3,}|[-*+]\s|\d+[.)]\s|>\s|```)")


@dataclass
class _OrderedVisitState:
    """Mutable traversal state shared across ``_visit_ordered`` helpers."""

    prev_end_line: int = 0
    prev_group_id: int | None = None
    pending_inner_region_gap: int | None = None


class LarkFormatterVisitor(Interpreter):
    """Formats a Lark CST into clean, idempotent ``.lark`` text."""

    def __init__(self, config: FormatterConfig, comments: CommentStash):
        self.config = config
        self.comments = comments
        self.alignment = AlignmentManager(config)
        self.output: list[str] = []
        self.current_indent = 0

        self.is_dry_run = False
        self.force_single_line = False
        self.is_root_rule_expansions = False
        self.target_first_token_col = 0
        self.last_node_end_line = 0

        self.comment_map: dict[int, NodeComments] = {}
        self.group_colon_col: dict[int, int] = {}
        self.group_ids: dict[int, int] = {}
        self.colon_col = 0

        self.current_label_col = 0
        self.current_pipe_col = 0
        self._dry_run_label_cols: list[int] = []
        self._current_node_comments: NodeComments | None = None
        self._active_directive_comments: NodeComments | None = None
        self._in_directive_wrapper: bool = False
        self._in_delimited_block: bool = False
        self._col_offset: int = 0
        self._use_comment_markers: bool = False

        self.rule_names: list[str] = []
        self._skip_enforce: bool = False
        self._last_was_ignore: bool = False
        self._last_was_declare: bool = False
        self._last_import_path: str | None = None

    # ------------------------------------------------------------------
    # Public entry point
    # ------------------------------------------------------------------

    def format(
        self,
        tree: Tree,
        comment_map: dict[int, NodeComments] | None = None,
        top_items: list[Tree | StandaloneCommentBlock | RawSourceBlock] | None = None,
        *,
        colon_column_override: int | None = None,
    ) -> str:
        """Format a parsed Lark CST into a string."""
        if comment_map is None or top_items is None:
            attacher = CommentAttacher()
            self.comment_map, resolved_items = attacher.attach(tree, self.comments.comments)
        else:
            self.comment_map = comment_map
            resolved_items = top_items

        self.group_colon_col, self.group_ids = self.alignment.build_group_colon_cols_and_groups(
            resolved_items, self.comment_map
        )
        self._collect_rule_names(resolved_items)
        self.colon_col = self.alignment.calculate_colon_column(self.rule_names)
        if colon_column_override is not None and colon_column_override >= 0 and self.config.align_colons == "trailing":
            self.colon_col = colon_column_override
            self.group_colon_col = dict.fromkeys(self.group_colon_col, colon_column_override)

        planner = DirectivePlanner(self.config)
        ordered_children = planner.plan(resolved_items, self.comment_map)

        self._use_comment_markers = True
        try:
            self._visit_ordered(ordered_children)
        finally:
            self._use_comment_markers = False

        raw_text = "".join(self.output)
        return self._resolve_trailing_comment_markers(raw_text)

    def _visit_ordered(self, children: list) -> None:
        """Visit a pre-ordered list of nodes/sentinels."""
        state = _OrderedVisitState()
        for child in children:
            if child is None:
                self._visit_separator(state)
            elif isinstance(child, _SyntheticMultiImport):
                self._visit_synthetic_import(child, state)
            elif isinstance(child, RawSourceBlock):
                self._visit_raw_block(child, state)
            elif isinstance(child, StandaloneCommentBlock):
                self._visit_standalone_comment(child, state)
            elif isinstance(child, Tree):
                self._visit_cst_item(child, state)

    def _visit_separator(self, state: _OrderedVisitState) -> None:
        self._enforce_min_empty_lines()
        self._last_import_path = None
        self._last_was_declare = False
        state.prev_end_line = 0
        state.prev_group_id = None
        state.pending_inner_region_gap = None

    def _visit_synthetic_import(self, child: _SyntheticMultiImport, state: _OrderedVisitState) -> None:
        if state.pending_inner_region_gap is not None:
            self._emit_optional_gap_newlines(state.pending_inner_region_gap)
            self._skip_enforce = True
            state.pending_inner_region_gap = None
        self._format_synthetic_multi_import(child)
        self._skip_enforce = False
        self._last_import_path = child.path
        state.prev_end_line = 0
        state.prev_group_id = None

    def _emit_block_leading_gap(self, line: int, state: _OrderedVisitState) -> None:
        if state.pending_inner_region_gap is not None:
            self._emit_optional_gap_newlines(state.pending_inner_region_gap)
            state.pending_inner_region_gap = None
        elif state.prev_end_line and line > state.prev_end_line:
            self._emit_gap_newlines(line - state.prev_end_line - 1)
        else:
            self._enforce_min_empty_lines()

    def _visit_raw_block(self, child: RawSourceBlock, state: _OrderedVisitState) -> None:
        self._last_was_ignore = False
        self._last_was_declare = False
        self._last_import_path = None
        self._emit_block_leading_gap(child.line, state)
        self.write(f"{_RAW_BLOCK_START}{child.raw_text}{_RAW_BLOCK_END}\n")
        state.prev_end_line = child.end_line
        state.prev_group_id = None

    def _visit_standalone_comment(self, child: StandaloneCommentBlock, state: _OrderedVisitState) -> None:
        self._last_was_ignore = False
        self._last_was_declare = False
        self._last_import_path = None
        if child.is_region_end and child.inner_gap_before is not None:
            self._emit_optional_gap_newlines(child.inner_gap_before)
        else:
            self._emit_block_leading_gap(child.line, state)
        self._emit_leading_comments(child.comments)
        state.prev_end_line = child.end_line
        state.prev_group_id = None
        state.pending_inner_region_gap = child.inner_gap_after if child.is_region_start else None

    def _prepare_rule_spacing(self, child: Tree, state: _OrderedVisitState) -> int | None:
        cur_gid = self.group_ids.get(id(child))
        same_group = (
            self.config.grouped_alignments
            and state.prev_group_id is not None
            and cur_gid is not None
            and cur_gid == state.prev_group_id
        )
        if same_group:
            # Keep same-group rules adjacent so grouped_alignments stays idempotent
            self._skip_enforce = True
        elif state.prev_end_line:
            node_start = getattr(child.meta, "line", 0)
            if node_start and node_start > state.prev_end_line:
                self._emit_gap_newlines(node_start - state.prev_end_line - 1)
                self._skip_enforce = True
        return cur_gid

    def _visit_cst_item(self, child: Tree, state: _OrderedVisitState) -> None:
        if state.pending_inner_region_gap is not None:
            self._emit_optional_gap_newlines(state.pending_inner_region_gap)
            self._skip_enforce = True
            state.pending_inner_region_gap = None
            state.prev_group_id = self.group_ids.get(id(child)) if child.data in ("rule", "token") else None
        elif child.data in ("rule", "token"):
            state.prev_group_id = self._prepare_rule_spacing(child, state)
        else:
            state.prev_group_id = None

        self.visit(child)
        self._skip_enforce = False
        state.prev_end_line = getattr(child.meta, "end_line", 0)

    def _emit_blank_lines(self, desired: int) -> None:
        """Append newlines so at least *desired* blank lines follow the current output tail."""
        tail = "".join(self.output[-5:])
        current_nl = len(tail) - len(tail.rstrip("\n"))
        to_add = max(0, desired + 1 - current_nl)
        if to_add:
            self.write("\n" * to_add)

    def _emit_optional_gap_newlines(self, source_gap: int) -> None:
        """Emit up to *source_gap* blank lines (capped by ``max_empty_lines_to_keep``) without forcing ``min_empty_lines``."""
        if not self.output or self.is_dry_run:
            return
        max_gap = getattr(self.config, "max_empty_lines_to_keep", 1)
        desired = min(max(0, source_gap), max_gap) if max_gap >= 0 else 0
        self._emit_blank_lines(desired)

    def _emit_gap_newlines(self, source_gap: int) -> None:
        max_gap = getattr(self.config, "max_empty_lines_to_keep", 1)
        gap = min(source_gap, max_gap) if max_gap >= 0 else 0
        min_e = max(0, getattr(self.config, "min_empty_lines", 1))
        self._emit_blank_lines(max(min_e, gap))

    def _resolve_trailing_comment_markers(self, text: str) -> str:
        """Align or space trailing inline comments marked with ``_COMMENT_MARKER``."""
        if _COMMENT_MARKER not in text:
            return text

        lines = text.splitlines()
        resolved: list[str] = []
        group: list[tuple[int, str, str]] = []

        def flush_group() -> None:
            if not group:
                return
            if self.config.align_trailing_comments:
                max_code = max(len(code) for _, code, _ in group)
                target_col = max_code + 2
                for idx, code, comment_str in group:
                    pad = max(2, target_col - len(code))
                    resolved[idx] = f"{code}{' ' * pad}{comment_str}"
            else:
                for idx, code, comment_str in group:
                    resolved[idx] = f"{code}  {comment_str}"
            group.clear()

        for line in lines:
            if _COMMENT_MARKER in line:
                code_part, comment_part = line.split(_COMMENT_MARKER, 1)
                idx = len(resolved)
                resolved.append("")
                group.append((idx, code_part.rstrip(), comment_part))
            elif line.strip():
                flush_group()
                resolved.append(line)
            else:
                resolved.append(line)

        flush_group()
        suffix = "\n" if text.endswith("\n") else ""
        return "\n".join(resolved) + suffix

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def get_current_column(self) -> int:
        col = 0
        for chunk in reversed(self.output):
            idx = chunk.rfind("\n")
            if idx != -1:
                return col + len(chunk) - idx - 1
            col += len(chunk)
        return col + self._col_offset

    def _collect_rule_names(
        self,
        source: Tree | Sequence[Tree | StandaloneCommentBlock | RawSourceBlock],
    ) -> None:
        children = source.children if isinstance(source, Tree) else source
        for child in children:
            if isinstance(child, Tree):
                if child.data in ("rule", "token"):
                    header = format_definition_header(child)
                    if header:
                        self.rule_names.append(header)
                else:
                    self._collect_rule_names(child)

    def write(self, text: str) -> None:
        self.output.append(text)

    def write_indent(self) -> None:
        if self.config.align_pipes_with_colon and self.current_pipe_col > 0 and self.current_indent > 0:
            self.write(" " * self.current_pipe_col)
            return
        if getattr(self.config, "use_tab", False):
            indent_w = max(1, getattr(self.config, "indent_width", 4))
            tabs = self.current_indent // indent_w
            self.write("\t" * tabs)
        else:
            self.write(" " * self.current_indent)

    def _enforce_min_empty_lines(self) -> None:
        if not self.output or self.is_dry_run:
            return
        if self._skip_enforce:
            self._skip_enforce = False
            return

        min_empty = getattr(self.config, "min_empty_lines", 1)
        if min_empty < 0:
            return

        trailing_text = "".join(self.output[-5:])
        newlines = len(trailing_text) - len(trailing_text.rstrip("\n"))

        required_newlines = min_empty + 1
        if newlines < required_newlines:
            self.write("\n" * (required_newlines - newlines))

    # ------------------------------------------------------------------
    # Comment helpers
    # ------------------------------------------------------------------

    def _render_clean_comment_str(self, clean_body: str) -> str:
        style = getattr(self.config, "comment_style", "//")
        return f"{style} {clean_body}" if clean_body else style

    def _emit_clean_comment_body(self, clean_body: str) -> None:
        self.write_indent()
        self.write(self._render_clean_comment_str(clean_body) + "\n")

    def _format_comment_str(self, text: str) -> str:
        return self._render_clean_comment_str(strip_comment_prefix(text))

    def _emit_comment_text(self, text: str) -> None:
        """Normalise and emit a comment line (with indentation)."""
        self.write_indent()
        self.write(self._format_comment_str(text) + "\n")

    def _emit_leading_comments(self, comments: list[Comment]) -> None:
        """Emit leading comment lines, reflowing paragraphs when ``reflow_comments`` is enabled."""
        if not comments:
            return
        if not getattr(self.config, "reflow_comments", False):
            for c in comments:
                self._emit_comment_text(c.text)
            return

        style = getattr(self.config, "comment_style", "//")
        indent_len = self.current_indent
        prefix_len = len(style) + 1
        max_width = max(20, getattr(self.config, "column_limit", 80) - indent_len - prefix_len)

        paragraph: list[str] = []

        def flush_paragraph() -> None:
            if not paragraph:
                return
            joined = " ".join(paragraph)
            wrapped = textwrap.wrap(
                joined,
                width=max_width,
                break_long_words=False,
                break_on_hyphens=False,
            )
            for line in wrapped:
                self._emit_clean_comment_body(line)
            paragraph.clear()

        for c in comments:
            clean = strip_comment_prefix(c.text)
            if not clean or _REFLOW_BREAK_RE.match(clean) or is_non_reflowable_comment_body(clean):
                flush_paragraph()
                self._emit_clean_comment_body(clean)
            else:
                paragraph.append(clean)

        flush_paragraph()

    def _emit_inline_comment_obj(self, comment: Comment) -> None:
        """Emit an inline trailing comment on the current line."""
        if self.is_dry_run:
            return
        formatted = self._format_comment_str(comment.text)
        if self._use_comment_markers:
            self.write(f"{_COMMENT_MARKER}{formatted}")
        elif getattr(self.config, "align_trailing_comments", False):
            target = getattr(self.config, "column_limit", 80)
            current = self.get_current_column()
            pad = max(1, target - current + 1)
            self.write(" " * pad + formatted)
        else:
            self.write(f"  {formatted}")

    def handle_comments(self, line: int) -> None:
        if self.is_dry_run:
            return
        for c in self.comments.get_comments_before_line(line):
            self._emit_comment_text(c.text)

    def handle_inline_comment(self, line: int) -> None:
        if not line or self.is_dry_run:
            return
        c = self.comments.get_inline_comment(line)
        if c:
            self._emit_inline_comment_obj(c)

    def _lift_inline_comment_as_leading(self, line: int) -> None:
        """Emit the inline comment on *line* as an indented leading comment."""
        if not line or self.is_dry_run:
            return
        c = self.comments.get_inline_comment(line)
        if c:
            self._emit_comment_text(c.text)

    # ------------------------------------------------------------------
    # Rule / token / directive formatting
    # ------------------------------------------------------------------

    def rule(self, tree: Tree) -> None:
        """Format a parser rule."""
        self._format_definition(tree)

    def token(self, tree: Tree) -> None:
        """Format a terminal definition."""
        self._format_definition(tree)

    def _format_directive_wrapper(self, tree: Tree, keyword: str) -> None:
        """Format ``%override`` or ``%extend`` wrapping a rule or token."""
        self._last_was_ignore = False
        self._last_was_declare = False
        self._last_import_path = None
        self._enforce_min_empty_lines()
        nc = self.comment_map.get(id(tree))
        if nc:
            self._emit_leading_comments(nc.leading)
            if self.config.lift_inline_comments and nc.header_inline:
                self._emit_comment_text(nc.header_inline.text)
        self.write(keyword)
        self._active_directive_comments = nc
        self._in_directive_wrapper = True
        try:
            for child in tree.children:
                if isinstance(child, Tree):
                    self.visit(child)
        finally:
            self._in_directive_wrapper = False
            self._active_directive_comments = None

    def override_rule(self, tree: Tree) -> None:
        """Format ``%override rule`` or ``%override token``."""
        self._format_directive_wrapper(tree, "%override ")

    def extend_rule(self, tree: Tree) -> None:
        """Format ``%extend rule`` or ``%extend token``."""
        self._format_directive_wrapper(tree, "%extend ")

    def _emit_directive_leading_comments(self, nc: NodeComments | None, tree: Tree) -> None:
        """Emit leading or lifted trailing comments before a single-line directive."""
        if nc:
            self._emit_leading_comments(nc.leading)
            if self.config.lift_inline_comments and nc.trailing:
                self._emit_comment_text(nc.trailing.text)
        elif not self._use_comment_markers and getattr(tree.meta, "line", 0):
            end_line = getattr(tree.meta, "end_line", 0)
            if self.config.lift_inline_comments and end_line:
                self._lift_inline_comment_as_leading(end_line)
            self.handle_comments(tree.meta.line)

    def _emit_directive_trailing_comment(self, nc: NodeComments | None, tree: Tree) -> None:
        """Emit an inline trailing comment after a single-line directive when not lifted."""
        if self.config.lift_inline_comments:
            return
        if nc and nc.trailing:
            self._emit_inline_comment_obj(nc.trailing)
        elif not self._use_comment_markers and nc is None:
            self.handle_inline_comment(getattr(tree.meta, "end_line", 0))

    @staticmethod
    def _extract_declare_names(tree: Tree) -> list[str]:
        names: list[str] = []
        for child in tree.children:
            if isinstance(child, Tree) and child.data == "name":
                tok = next((c for c in child.children if isinstance(c, Token)), None)
                if tok is not None:
                    names.append(tok.value)
            elif isinstance(child, Token) and child.type in ("RULE", "TOKEN"):
                names.append(child.value)
        return names

    def declare(self, tree: Tree) -> None:
        """Format ``%declare name+``."""
        self._last_was_ignore = False
        self._last_import_path = None
        if not self._last_was_declare:
            self._enforce_min_empty_lines()
        self._last_was_declare = True
        nc = self.comment_map.get(id(tree))
        self._emit_directive_leading_comments(nc, tree)
        self.write("%declare " + " ".join(self._extract_declare_names(tree)))
        self._emit_directive_trailing_comment(nc, tree)
        self.write("\n")

    def ignore(self, tree: Tree) -> None:
        """Format ``%ignore`` directive."""
        self._last_was_declare = False
        if not (self.config.group_ignores and self._last_was_ignore):
            self._enforce_min_empty_lines()
        self._last_was_ignore = True
        nc = self.comment_map.get(id(tree))
        self._emit_directive_leading_comments(nc, tree)
        self.write("%ignore ")
        for child in tree.children[1:]:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value)
        self._emit_directive_trailing_comment(nc, tree)
        self.write("\n")

    # ------------------------------------------------------------------
    # Single-line / label helpers
    # ------------------------------------------------------------------

    def _has_blocking_internal_comments(
        self,
        node_comments: NodeComments | None,
        exp_node: Tree | None,
        *,
        is_block: bool = False,
    ) -> bool:
        """Return True if internal comments inside ``exp_node`` prevent collapsing to one line."""
        if node_comments is None or exp_node is None:
            return False
        subtree_ids = {id(n) for n in collect_expansions_nodes(exp_node)}
        num_alts = 1 + sum(1 for c in exp_node.children if isinstance(c, Token) and c.value.strip() == "|")
        for (eid, alt_idx), ac in node_comments.alt_comments.items():
            if eid not in subtree_ids:
                continue
            if ac.leading:
                return True
            if is_block and ac.trailing is not None:
                return True
            if eid != id(exp_node) and ac.trailing is not None:
                return True
            if eid == id(exp_node) and alt_idx < num_alts - 1 and ac.trailing is not None:
                return True
        return False

    def _check_single_line(
        self,
        name: str,
        expansions_children: list,
        node_comments: NodeComments | None = None,
        *,
        exp_node: Tree | None = None,
        is_block: bool = False,
    ) -> tuple[bool, str]:
        target_exp = (
            exp_node
            if exp_node is not None
            else next(
                (c for c in expansions_children if isinstance(c, Tree) and c.data == "expansions"),
                None,
            )
        )
        if self._has_blocking_internal_comments(node_comments, target_exp, is_block=is_block):
            return False, ""

        temp_visitor = type(self)(self.config, self.comments)
        temp_visitor.is_dry_run = True
        temp_visitor.force_single_line = True
        temp_visitor.colon_col = self.colon_col
        temp_visitor.target_first_token_col = self.target_first_token_col

        for child in expansions_children:
            if isinstance(child, Tree):
                temp_visitor.visit(child)
            elif isinstance(child, Token):
                if getattr(child, "value", "").strip() == "|":
                    temp_visitor.write(" | ")
                else:
                    temp_visitor.write(getattr(child, "value", ""))

        content = "".join(temp_visitor.output)
        if "\n" in content:
            return False, ""

        col_limit = getattr(self.config, "column_limit", 80)
        if is_block:
            limit: float = col_limit
            offset = self.get_current_column()
            closing_delim_width = 1
        else:
            limit = col_limit * (2 / 3)
            offset = len(name) + 3 if name else self.get_current_column()
            closing_delim_width = 0
        if offset + len(content) + closing_delim_width <= limit:
            return True, content
        return False, ""

    def _calculate_max_label_column(
        self,
        name: str,
        expansions_children: list,
        colon_col: int | None = None,
    ) -> int:
        if not self.config.align_labels:
            return 0

        effective_colon_col = self.colon_col if colon_col is None else colon_col
        temp_visitor = type(self)(self.config, self.comments)
        temp_visitor.is_dry_run = True
        temp_visitor.colon_col = effective_colon_col
        temp_visitor.target_first_token_col = self.target_first_token_col

        if self._in_directive_wrapper or self.config.align_colons in ("hanging", "none"):
            temp_visitor.write(name)
            temp_visitor.current_pipe_col = temp_visitor.get_current_column()
            temp_visitor.write(": ")
        else:
            padding = max(1, effective_colon_col - len(name))
            temp_visitor.write(name + " " * padding)
            temp_visitor.current_pipe_col = temp_visitor.get_current_column()
            temp_visitor.write(": ")

        for child in expansions_children:
            temp_visitor.current_indent = getattr(self.config, "indent_width", 4)
            if isinstance(child, Tree):
                old_root = temp_visitor.is_root_rule_expansions
                if child.data == "expansions":
                    temp_visitor.is_root_rule_expansions = True
                temp_visitor.visit(child)
                temp_visitor.is_root_rule_expansions = old_root
            temp_visitor.current_indent = 0

        return max(temp_visitor._dry_run_label_cols, default=0)

    # ------------------------------------------------------------------
    # Core definition formatter
    # ------------------------------------------------------------------

    @staticmethod
    def _extract_definition_body(tree: Tree) -> tuple[list, Tree | None]:
        """Return ``(expansions_children, root_expansions_node)`` after ``:``."""
        found_colon = False
        expansions_children: list = []
        for child in tree.children:
            if not found_colon:
                found_colon = isinstance(child, Token) and child.value == ":"
                continue
            expansions_children.append(child)
        root_exp = next(
            (c for c in expansions_children if isinstance(c, Tree) and c.data == "expansions"),
            None,
        )
        return expansions_children, root_exp

    def _should_collapse_single_line(
        self,
        header: str,
        expansions_children: list,
        nc: NodeComments | None,
    ) -> tuple[bool, str]:
        allow_short = getattr(self.config, "allow_short_rules_on_a_single_line", False)
        if not (allow_short and expansions_children):
            return False, ""
        overrules = getattr(self.config, "single_line_overrules_hanging_colon", False)
        if getattr(self.config, "align_colons", "trailing") == "hanging" and not overrules:
            return False, ""
        return self._check_single_line(header, expansions_children, nc)

    def _emit_definition_leading_comments(
        self,
        nc: NodeComments | None,
        root_exp: Tree | None,
        is_single_line: bool,
    ) -> None:
        if nc and not self._in_directive_wrapper:
            self._emit_leading_comments(nc.leading)
            if self.config.lift_inline_comments and nc.header_inline:
                self._emit_comment_text(nc.header_inline.text)
        # If lift_inline_comments=True and the first alternative (or single-alt rule)
        # has a trailing comment, emit it ABOVE the rule header when multi-line.
        if not is_single_line and self.config.lift_inline_comments and nc and root_exp is not None:
            first_alt_comment = nc.get_alt(id(root_exp), 0).trailing
            if first_alt_comment is not None:
                self._emit_comment_text(first_alt_comment.text)

    def _emit_colon_separator(self, header: str, node_colon_col: int) -> None:
        if self._in_directive_wrapper or self.config.align_colons in ("none", "hanging"):
            self.current_pipe_col = self.get_current_column()
            self.write(": ")
            self.target_first_token_col = len(header) + 2
            return
        padding = max(1, node_colon_col - len(header))
        self.write(" " * padding)
        self.current_pipe_col = self.get_current_column()
        self.write(": ")
        self.target_first_token_col = node_colon_col + 2

    def _emit_single_line_definition(
        self,
        header: str,
        content: str,
        node_colon_col: int,
        nc: NodeComments | None,
        root_exp: Tree | None,
    ) -> None:
        self.write(header)
        if self._in_directive_wrapper or self.config.align_colons in ("none", "hanging"):
            self.write(": ")
        else:
            self.write(" " * max(1, node_colon_col - len(header)) + ": ")
        self.write(content)
        if nc and root_exp is not None:
            num_alts = 1 + sum(1 for c in root_exp.children if isinstance(c, Token) and c.value.strip() == "|")
            last_c = nc.get_alt(id(root_exp), num_alts - 1).trailing or nc.trailing
            if last_c is None and not self.config.lift_inline_comments:
                last_c = nc.header_inline
            if last_c is not None:
                self._emit_inline_comment_obj(last_c)
        self.write("\n")

    def _emit_multiline_definition(
        self,
        header: str,
        expansions_children: list,
        node_colon_col: int,
        nc: NodeComments | None,
    ) -> None:
        self.write(header)
        self._emit_colon_separator(header, node_colon_col)
        for child in expansions_children:
            self.current_indent = getattr(self.config, "indent_width", 4)
            if isinstance(child, Token):
                if child.value == "|":
                    self.write("\n")
                    self.write_indent()
                    self._write_pipe()
                else:
                    self.write(child.value)
            elif isinstance(child, Tree):
                old_root = self.is_root_rule_expansions
                if child.data == "expansions":
                    self.is_root_rule_expansions = True
                self.visit(child)
                self.is_root_rule_expansions = old_root
            self.current_indent = 0
        if not self.config.lift_inline_comments and nc and nc.header_inline is not None:
            self._emit_inline_comment_obj(nc.header_inline)
        self.write("\n")
        self.current_pipe_col = 0

    def _format_definition(self, tree: Tree) -> None:
        self._last_was_ignore = False
        self._last_was_declare = False
        self._last_import_path = None
        if not self._in_directive_wrapper:
            self._enforce_min_empty_lines()

        header = format_definition_header(tree)
        nc = self._active_directive_comments or self.comment_map.get(id(tree))
        self._current_node_comments = nc

        expansions_children, root_exp = self._extract_definition_body(tree)
        node_colon_col = 0 if self._in_directive_wrapper else self.group_colon_col.get(id(tree), self.colon_col)
        self.current_label_col = (
            self._calculate_max_label_column(header, expansions_children, node_colon_col) if expansions_children else 0
        )

        is_single_line, single_line_content = self._should_collapse_single_line(header, expansions_children, nc)
        self._emit_definition_leading_comments(nc, root_exp, is_single_line)

        if is_single_line:
            self._emit_single_line_definition(header, single_line_content, node_colon_col, nc, root_exp)
        else:
            self._emit_multiline_definition(header, expansions_children, node_colon_col, nc)

        self._current_node_comments = None

    def _write_pipe(self) -> None:
        if getattr(self.config, "align_first_tokens", False):
            target_col = getattr(self, "target_first_token_col", 0)
            current_col = self.get_current_column()
            pad = max(1, target_col - current_col - 1)
            self.write("|" + " " * pad)
        else:
            self.write("| ")

    # ------------------------------------------------------------------
    # Expansions (inside rules and blocks)
    # ------------------------------------------------------------------

    @staticmethod
    def _partition_alternatives(tree: Tree) -> list[list[Tree | Token]]:
        """Split an ``expansions`` node's children into alternative lists separated by ``|``."""
        alts: list[list[Tree | Token]] = [[]]
        for child in tree.children:
            if isinstance(child, Token) and child.value.strip() == "|":
                alts.append([])
            elif child is not None:
                alts[-1].append(child)
        return alts

    def _emit_alternative_prefix(self, alt_idx: int, ac, is_root: bool) -> None:
        if alt_idx > 0:
            if self.force_single_line:
                self.write(" | ")
                return
            self.write("\n")
            if ac:
                self._emit_leading_comments(ac.leading)
                if self.config.lift_inline_comments and ac.trailing is not None:
                    self._emit_comment_text(ac.trailing.text)
            self.write_indent()
            self._write_pipe()
        elif not is_root and not self.force_single_line and ac:
            # Inside a multi-line block's first alternative, emit any leading comments
            self._emit_leading_comments(ac.leading)

    def _emit_alternative(self, alt_items: list[Tree | Token], alt_idx: int, ac, is_root: bool) -> None:
        self._emit_alternative_prefix(alt_idx, ac, is_root)
        for item in alt_items:
            if isinstance(item, Tree):
                self.visit(item)
            elif isinstance(item, Token):
                self.write(item.value)
        keep_block_first_alt_inline = not is_root and alt_idx == 0 and self._in_delimited_block
        if (
            not self.force_single_line
            and (not self.config.lift_inline_comments or keep_block_first_alt_inline)
            and ac is not None
            and ac.trailing is not None
        ):
            self._emit_inline_comment_obj(ac.trailing)

    def expansions(self, tree: Tree) -> None:
        is_single_line = self.force_single_line
        is_root = self.is_root_rule_expansions
        allow_blocks = getattr(self.config, "allow_short_blocks_on_a_single_line", False)
        nc = self._current_node_comments

        if not is_single_line and allow_blocks and not is_root and self._in_delimited_block:
            is_single_line, _ = self._check_single_line(
                "",
                tree.children,
                nc,
                exp_node=tree,
                is_block=True,
            )

        old_force, old_root = self.force_single_line, self.is_root_rule_expansions
        self.force_single_line = is_single_line
        self.is_root_rule_expansions = False

        exp_id = id(tree)
        for alt_idx, alt_items in enumerate(self._partition_alternatives(tree)):
            ac = nc.get_alt(exp_id, alt_idx) if (nc and not self.is_dry_run) else None
            self._emit_alternative(alt_items, alt_idx, ac, is_root)

        self.force_single_line = old_force
        self.is_root_rule_expansions = old_root

    # ------------------------------------------------------------------
    # Alias / expr / expansion / blocks / templates
    # ------------------------------------------------------------------

    def alias(self, tree: Tree) -> None:
        for child in tree.children:
            if getattr(child, "value", "") == "->":
                col = getattr(self, "current_label_col", 0)
                if self.is_dry_run:
                    self._dry_run_label_cols.append(self.get_current_column() + 1)
                    self.write(" -> ")
                elif isinstance(col, int) and col > 0:
                    pad = max(1, col - self.get_current_column())
                    self.write(" " * pad + "-> ")
                else:
                    self.write(" -> ")
            elif isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value + " ")

    def expr(self, tree: Tree) -> None:
        for child in tree.children:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                self.write(child.value)

    def _render_expansion_item(self, item: Tree | Token, *, col_offset: int = 0) -> str:
        """Render a single expansion child to a string without mutating output."""
        if isinstance(item, Token):
            return item.value
        saved_output = self.output
        saved_col_offset = self._col_offset
        self.output = []
        self._col_offset = col_offset
        try:
            self.visit(item)
            return "".join(self.output)
        finally:
            self.output = saved_output
            self._col_offset = saved_col_offset

    def expansion(self, tree: Tree) -> None:
        wrap = getattr(self.config, "wrap_long_lines", False) and not self.force_single_line
        wrap_col = max(self.get_current_column(), self.current_indent) if wrap else 0
        col_limit = getattr(self.config, "column_limit", 80)

        first = True
        for child in tree.children:
            if child is None:
                continue
            if wrap:
                item_str = self._render_expansion_item(
                    child, col_offset=self.get_current_column() + (0 if first else 1)
                )
                if not first:
                    # Reserve 2 chars for trailing " \\" continuation marker
                    if "\n" not in item_str and self.get_current_column() + 1 + len(item_str) + 2 > col_limit:
                        self.write(" \\\n" + " " * wrap_col)
                    else:
                        self.write(" ")
                self.write(item_str)
            else:
                if not first:
                    self.write(" ")
                if isinstance(child, Tree):
                    self.visit(child)
                elif isinstance(child, Token):
                    self.write(child.value)
            first = False

    def _format_delimited_block(self, tree: Tree) -> None:
        """Format a parenthesized ``( ... )`` or optional ``[ ... ]`` grouping block."""
        indent_w = getattr(self.config, "indent_width", 4)
        for child in tree.children:
            if isinstance(child, Token):
                self.write(child.value)
            elif isinstance(child, Tree):
                if child.data == "expansions":
                    old_indent = self.current_indent
                    old_pipe_col = self.current_pipe_col
                    old_first_tok_col = self.target_first_token_col
                    old_in_block = self._in_delimited_block
                    self.current_indent = old_indent + indent_w
                    if self.config.align_pipes_with_colon and old_pipe_col > 0:
                        self.current_pipe_col = old_pipe_col + indent_w
                    self.target_first_token_col = 0
                    self._in_delimited_block = True
                    try:
                        self.visit(child)
                    finally:
                        self.current_indent = old_indent
                        self.current_pipe_col = old_pipe_col
                        self.target_first_token_col = old_first_tok_col
                        self._in_delimited_block = old_in_block
                else:
                    self.visit(child)

    def atom(self, tree: Tree) -> None:
        """Format an ``atom`` node, handling parenthesized ``( expansions )`` nesting."""
        self._format_delimited_block(tree)

    def maybe(self, tree: Tree) -> None:
        """Format ``[ expansions ]`` optional grouping."""
        self._format_delimited_block(tree)

    def template_usage(self, tree: Tree) -> None:
        """Format ``name{arg1, arg2}`` template instantiation."""
        for child in tree.children:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                if child.value == ",":
                    self.write(", ")
                else:
                    self.write(child.value)

    # ------------------------------------------------------------------
    # Import directives
    # ------------------------------------------------------------------

    def _format_import_node(self, tree: Tree, *, space_after_path: bool) -> None:
        """Emit an ``%import`` or ``multi_import`` directive with its attached comments."""
        self._last_was_ignore = False
        self._last_was_declare = False
        path = _get_import_path(tree)
        same_path = getattr(self.config, "group_imports", True) and self._last_import_path == path
        if not same_path:
            self._enforce_min_empty_lines()
        self._last_import_path = path

        nc = self.comment_map.get(id(tree))
        self._emit_directive_leading_comments(nc, tree)

        self.write("%import ")
        for child in tree.children[1:]:
            if child is None:
                continue
            if isinstance(child, Tree):
                self.visit(child)
                if space_after_path and child.data == "import_path":
                    self.write(" ")
            elif isinstance(child, Token):
                self.write(" -> " if child.value == "->" else child.value)

        self._emit_directive_trailing_comment(nc, tree)
        self.write("\n")

    def multi_import(self, tree: Tree) -> None:
        self._format_import_node(tree, space_after_path=True)

    def name_list(self, tree: Tree) -> None:
        for child in tree.children:
            if child is None:
                continue
            if isinstance(child, Token):
                if child.value == ",":
                    self.write(", ")
                else:
                    self.write(child.value)
            elif isinstance(child, Tree):
                self.visit(child)

    def _format_synthetic_multi_import(self, node: _SyntheticMultiImport) -> None:
        """Emit a collapsed ``%import path (A, B, ...)`` or deduplicated ``%import path.A`` line."""
        self._last_was_ignore = False
        self._last_was_declare = False
        same_path = getattr(self.config, "group_imports", True) and self._last_import_path == node.path
        if not same_path:
            self._enforce_min_empty_lines()
        self._last_import_path = node.path
        if len(node.symbols) == 1:
            self.write(f"%import {node.path}.{node.symbols[0]}\n")
        else:
            symbols = ", ".join(node.symbols)
            self.write(f"%import {node.path} ({symbols})\n")

    # ------------------------------------------------------------------
    # Fallback / default
    # ------------------------------------------------------------------

    def __default__(self, tree: Tree) -> None:
        if tree.data == "import":
            self._format_import_node(tree, space_after_path=False)
            return

        for child in tree.children:
            if isinstance(child, Tree):
                self.visit(child)
            elif isinstance(child, Token):
                if child.type == "_nl":
                    continue
                self.write(child.value)
