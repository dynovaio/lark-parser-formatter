"""Comment handling and CST attachment logic for Lark grammars."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Literal

from lark import Token, Tree

_COMMENT_PREFIX_RE = re.compile(r"^(?://|#)\s?(.*)$")
_REGION_START_RE = re.compile(r"^#?region(?:\b|$)", re.IGNORECASE)
_REGION_END_RE = re.compile(r"^#?endregion(?:\b|$)", re.IGNORECASE)
_FMT_TOGGLE_RE = re.compile(
    r"^lark-(?:fmt|formatter)\s*:\s*(off|on)\b",
    re.IGNORECASE,
)
_SPECIAL_DIRECTIVE_BODY_RE = re.compile(
    r"^(?:"
    r"#?(?:region|endregion)(?:\b|$)"
    r"|lark-(?:fmt|formatter|lint|parser)\s*:"
    r"|noqa(?:\b|:)"
    r"|-\*-.*-\*-$"
    r")",
    re.IGNORECASE,
)


def strip_comment_prefix(raw_text: str) -> str:
    """Strip at most ONE leading ``//`` or ``#`` marker and surrounding whitespace."""
    stripped = raw_text.strip()
    match = _COMMENT_PREFIX_RE.match(stripped)
    return match.group(1).strip() if match else stripped


def is_region_start_comment(raw_text: str) -> bool:
    """Return True if *raw_text* is a ``#region`` / ``// #region`` marker."""
    return bool(_REGION_START_RE.match(strip_comment_prefix(raw_text)))


def is_region_end_comment(raw_text: str) -> bool:
    """Return True if *raw_text* is an ``#endregion`` / ``// #endregion`` marker."""
    return bool(_REGION_END_RE.match(strip_comment_prefix(raw_text)))


def is_region_boundary_comment(raw_text: str) -> bool:
    """Return True if *raw_text* is either a region start or region end comment."""
    body = strip_comment_prefix(raw_text)
    return bool(_REGION_START_RE.match(body) or _REGION_END_RE.match(body))


def is_non_reflowable_comment_body(clean_body: str) -> bool:
    """Return True if *clean_body* (already stripped of leading // or #) is a tool/editor directive."""
    return bool(_SPECIAL_DIRECTIVE_BODY_RE.match(clean_body))


def parse_fmt_toggle(raw_text: str) -> Literal["off", "on"] | None:
    """Return ``'off'``, ``'on'``, or ``None`` for a ``lark-fmt`` / ``lark-formatter`` toggle comment."""
    match = _FMT_TOGGLE_RE.match(strip_comment_prefix(raw_text))
    if not match:
        return None
    return "off" if match.group(1).lower() == "off" else "on"


def is_fmt_toggle_comment(raw_text: str) -> bool:
    """Return True if *raw_text* is a ``lark-fmt: off/on`` toggle comment."""
    return parse_fmt_toggle(raw_text) is not None


def _is_isolated_top_level_comment(raw_text: str) -> bool:
    """Return True if *raw_text* must never merge with adjacent comments or bind to a movable node."""
    return is_region_boundary_comment(raw_text) or is_fmt_toggle_comment(raw_text)


@dataclass
class Comment:
    """A single comment extracted from the Lark lexer."""

    text: str
    line: int
    column: int
    end_line: int
    end_column: int
    is_inline: bool = False
    blank_lines_before: int = 0


@dataclass
class StandaloneCommentBlock:
    """A top-level block of comments not directly bound to a movable directive."""

    comments: list[Comment]
    line: int
    end_line: int
    inner_gap_after: int | None = None
    inner_gap_before: int | None = None

    @property
    def is_region_start(self) -> bool:
        """Return True if this block represents a ``#region`` opening marker."""
        return any(is_region_start_comment(c.text) for c in self.comments)

    @property
    def is_region_end(self) -> bool:
        """Return True if this block represents an ``#endregion`` closing marker."""
        return any(is_region_end_comment(c.text) for c in self.comments)

    @property
    def is_region_boundary(self) -> bool:
        """Return True if this block is a ``#region`` or ``#endregion`` boundary."""
        return self.is_region_start or self.is_region_end


@dataclass(frozen=True)
class RawSourceBlock:
    """A contiguous 1-based line span preserved verbatim due to ``lark-fmt: off``."""

    line: int
    end_line: int
    raw_text: str


def compute_suppressed_ranges(
    comments: list[Comment],
    total_lines: int,
) -> list[tuple[int, int]]:
    """Compute merged 1-based inclusive ``(start_line, end_line)`` suppression intervals."""
    intervals: list[tuple[int, int]] = []
    off_line: int | None = None
    for c in sorted(comments, key=lambda x: (x.line, x.column)):
        if c.is_inline:
            continue
        toggle = parse_fmt_toggle(c.text)
        if toggle == "off" and off_line is None:
            off_line = c.line
        elif toggle == "on" and off_line is not None:
            intervals.append((off_line, c.end_line))
            off_line = None
    if off_line is not None and total_lines >= off_line:
        intervals.append((off_line, total_lines))
    return intervals


@dataclass
class AltComments:
    """Comments attached to a specific alternative inside an ``expansions`` node."""

    leading: list[Comment] = field(default_factory=list)
    trailing: Comment | None = None


@dataclass
class NodeComments:
    """Comments attached to a top-level CST item (rule, token, or statement)."""

    leading: list[Comment] = field(default_factory=list)
    header_inline: Comment | None = None
    trailing: Comment | None = None
    alt_comments: dict[tuple[int, int], AltComments] = field(default_factory=dict)

    def get_alt(self, expansions_id: int, alt_index: int) -> AltComments:
        """Return or create the ``AltComments`` entry for ``(expansions_id, alt_index)``."""
        key = (expansions_id, alt_index)
        if key not in self.alt_comments:
            self.alt_comments[key] = AltComments()
        return self.alt_comments[key]

    def has_internal_comments(self) -> bool:
        """Return True if any alternative has leading or trailing comments."""
        return any(ac.leading or ac.trailing is not None for ac in self.alt_comments.values())


class CommentStash:
    """Collects comments from the Lark lexer callback with normalized coordinates."""

    def __init__(self) -> None:
        self.comments: list[Comment] = []

    def process_comment(self, token: Token) -> Token:
        """Lexer callback to intercept, normalize, and store comments."""
        raw = token.value
        has_nl = "\n" in raw
        last_line_part = raw.rsplit("\n", 1)[-1]
        stripped = last_line_part.lstrip(" \t")
        leading_ws_len = len(last_line_part) - len(stripped)

        real_line = token.end_line or token.line or 0
        if has_nl:
            real_col = 1 + leading_ws_len
            blank_lines_before = max(0, raw.count("\n") - 1)
            is_inline = False
        else:
            real_col = (token.column or 1) + leading_ws_len
            blank_lines_before = 0
            is_inline = (token.column or 1) > 1

        end_col = token.end_column or (real_col + len(stripped))

        self.comments.append(
            Comment(
                text=stripped,
                line=real_line,
                column=real_col,
                end_line=real_line,
                end_column=end_col,
                is_inline=is_inline,
                blank_lines_before=blank_lines_before,
            )
        )
        return token

    def get_comments_before_line(self, line: int) -> list[Comment]:
        """Return and remove comments that appear strictly before the given line."""
        matching = []
        remaining = []
        for c in self.comments:
            if c.end_line < line:
                matching.append(c)
            else:
                remaining.append(c)
        self.comments = remaining
        return matching

    def get_inline_comment(self, line: int) -> Comment | None:
        """Return and remove a comment that appears on the exact same line."""
        for i, c in enumerate(self.comments):
            if c.line == line:
                return self.comments.pop(i)
        return None

    def get_remaining(self) -> list[Comment]:
        """Return the unconsumed comments."""
        return self.comments


def _node_span(node: Tree) -> tuple[int, int]:
    """Return ``(start_line, end_line)`` for a CST node."""
    start = getattr(node.meta, "line", 0) or 0
    end = getattr(node.meta, "end_line", start) or start
    return start, end


def _top_item_full_span(
    item: Tree | StandaloneCommentBlock | RawSourceBlock,
    comment_map: dict[int, NodeComments],
) -> tuple[int, int]:
    """Return ``(first_line, last_line)`` of a top-level item including attached comments."""
    if isinstance(item, (StandaloneCommentBlock, RawSourceBlock)):
        return item.line, item.end_line
    start, end = _node_span(item)
    nc = comment_map.get(id(item))
    if nc:
        if nc.leading:
            start = min(start, nc.leading[0].line)
        if nc.trailing is not None:
            end = max(end, nc.trailing.end_line)
    return start, end


def _item_line_bounds(item: Tree | Token) -> tuple[int, int]:
    """Return ``(start_line, end_line)`` for a CST ``Tree`` or ``Token``."""
    if isinstance(item, Tree):
        return _node_span(item)
    start = item.line or 0
    end = item.end_line or start
    return start, end


def _split_expansions_alternatives(exp_node: Tree) -> list[tuple[int, int, int]]:
    """Return ``[(alt_index, start_line, end_line), ...]`` for an ``expansions`` Tree."""
    groups: list[list[Tree | Token]] = [[]]
    for child in exp_node.children:
        if isinstance(child, Token) and child.value.strip() == "|":
            groups.append([])
        elif child is not None:
            groups[-1].append(child)

    spans: list[tuple[int, int, int]] = []
    for idx, items in enumerate(groups):
        bounds = [_item_line_bounds(item) for item in items]
        starts = [s for s, _ in bounds if s]
        ends = [e for _, e in bounds if e]
        s_line = min(starts) if starts else 0
        e_line = max(ends) if ends else s_line
        spans.append((idx, s_line, e_line))
    return spans


def _collect_expansions_nodes(node: Tree) -> list[Tree]:
    """Collect all ``expansions`` Trees inside ``node`` (outermost first)."""
    result: list[Tree] = []
    if node.data == "expansions":
        result.append(node)
    for child in node.children:
        if isinstance(child, Tree):
            result.extend(_collect_expansions_nodes(child))
    return result


class CommentAttacher:
    """Associates normalized ``Comment`` objects directly with CST nodes."""

    def attach(
        self,
        tree: Tree,
        comments: list[Comment],
        source_lines: list[str] | None = None,
    ) -> tuple[dict[int, NodeComments], list[Tree | StandaloneCommentBlock | RawSourceBlock]]:
        """Attach comments to CST nodes and emit standalone top-level and raw suppressed blocks.

        Returns:
            A tuple ``(comment_map, top_level_items)`` where ``comment_map`` maps
            ``id(cst_node) -> NodeComments`` and ``top_level_items`` interleaves
            the CST ``Tree`` items with ``StandaloneCommentBlock`` and ``RawSourceBlock`` items.
        """
        comment_map: dict[int, NodeComments] = {}
        items = [c for c in tree.children if isinstance(c, Tree)]
        sorted_comments = sorted(comments, key=lambda c: (c.line, c.column))

        if not sorted_comments:
            return comment_map, list(items)

        item_spans = [(item, *_node_span(item)) for item in items]
        top_level_standalone: list[Comment] = []

        for comment in sorted_comments:
            owner = self._find_containing_item(comment.line, item_spans)
            if owner is not None:
                nc = comment_map.setdefault(id(owner), NodeComments())
                self._attach_inside_item(owner, nc, comment)
            else:
                # Top-level comment (before first item, between items, or at EOF).
                # Note: an inline comment outside any item span (rare) is treated as standalone.
                top_level_standalone.append(comment)

        merged_items: list[Tree | StandaloneCommentBlock | RawSourceBlock] = list(
            self._merge_top_level_comments(items, top_level_standalone, comment_map)
        )
        if source_lines is not None:
            merged_items = self._apply_suppressed_ranges(
                merged_items,
                items,
                comment_map,
                sorted_comments,
                source_lines,
            )
        self._populate_region_inner_gaps(merged_items, comment_map)
        return comment_map, merged_items

    @staticmethod
    def _find_containing_item(line: int, item_spans: list[tuple[Tree, int, int]]) -> Tree | None:
        for item, start, end in item_spans:
            if start <= line <= end:
                return item
        return None

    @staticmethod
    def _unwrap_definition_target(item: Tree) -> Tree:
        if item.data in ("override_rule", "extend_rule"):
            for child in item.children:
                if isinstance(child, Tree) and child.data in ("rule", "token"):
                    return child
        return item

    @staticmethod
    def _attach_inline_comment(
        item: Tree,
        nc: NodeComments,
        comment: Comment,
        exp_nodes: list[Tree],
    ) -> None:
        def_start, def_end = _node_span(item)
        if def_start == def_end:
            nc.header_inline = comment
            return

        for exp_node in exp_nodes:
            for alt_idx, _s, e in _split_expansions_alternatives(exp_node):
                if e == comment.line:
                    nc.get_alt(id(exp_node), alt_idx).trailing = comment
                    return

        if comment.line == def_start:
            nc.header_inline = comment
        else:
            nc.trailing = comment

    @staticmethod
    def _attach_leading_comment(nc: NodeComments, comment: Comment, exp_nodes: list[Tree]) -> None:
        best_alt: tuple[int, int] | None = None
        for exp_node in exp_nodes:
            exp_start, exp_end = _node_span(exp_node)
            if exp_start <= comment.line <= exp_end:
                for alt_idx, alt_start, _alt_end in _split_expansions_alternatives(exp_node):
                    if alt_start >= comment.line:
                        best_alt = (id(exp_node), alt_idx)
                        break
        if best_alt is not None:
            nc.get_alt(*best_alt).leading.append(comment)
        else:
            nc.leading.append(comment)

    def _attach_inside_item(self, item: Tree, nc: NodeComments, comment: Comment) -> None:
        """Attach a comment whose line falls within ``item``'s line span."""
        target = self._unwrap_definition_target(item)
        if target.data not in ("rule", "token"):
            if comment.is_inline:
                nc.trailing = comment
            else:
                nc.leading.append(comment)
            return

        exp_nodes = _collect_expansions_nodes(target)
        if comment.is_inline:
            self._attach_inline_comment(item, nc, comment, exp_nodes)
        else:
            self._attach_leading_comment(nc, comment, exp_nodes)

    @staticmethod
    def _merge_top_level_comments(
        items: list[Tree],
        standalone: list[Comment],
        comment_map: dict[int, NodeComments],
    ) -> list[Tree | StandaloneCommentBlock]:
        """Group consecutive top-level comments and bind or emit as standalone blocks."""
        if not standalone:
            return list(items)

        # Group consecutive standalone comments with no blank line between them,
        # keeping region boundaries and lark-fmt toggles isolated in their own 1-comment block.
        blocks: list[list[Comment]] = []
        for c in standalone:
            if (
                blocks
                and c.line == blocks[-1][-1].end_line + 1
                and not _is_isolated_top_level_comment(c.text)
                and not _is_isolated_top_level_comment(blocks[-1][-1].text)
            ):
                blocks[-1].append(c)
            else:
                blocks.append([c])

        result: list[Tree | StandaloneCommentBlock] = []
        block_idx = 0

        for item in items:
            item_start, _ = _node_span(item)
            while block_idx < len(blocks) and blocks[block_idx][-1].end_line < item_start:
                blk = blocks[block_idx]
                block_idx += 1
                # If the block immediately precedes `item` with no blank line,
                # bind it to `item` so it travels with directives if reordered,
                # unless it is a #region / #endregion or lark-fmt toggle marker.
                if blk[-1].end_line + 1 == item_start and not _is_isolated_top_level_comment(blk[-1].text):
                    nc = comment_map.setdefault(id(item), NodeComments())
                    nc.leading.extend(blk)
                else:
                    result.append(
                        StandaloneCommentBlock(
                            comments=blk,
                            line=blk[0].line,
                            end_line=blk[-1].end_line,
                        )
                    )
            result.append(item)

        while block_idx < len(blocks):
            blk = blocks[block_idx]
            block_idx += 1
            result.append(
                StandaloneCommentBlock(
                    comments=blk,
                    line=blk[0].line,
                    end_line=blk[-1].end_line,
                )
            )

        return result

    @staticmethod
    def _clamp_suppression_intervals(
        raw_intervals: list[tuple[int, int]],
        cst_spans: list[tuple[int, int]],
        total_lines: int,
    ) -> list[tuple[int, int]]:
        effective: list[tuple[int, int]] = []
        for raw_start, raw_end in raw_intervals:
            eff_start, eff_end = raw_start, min(raw_end, total_lines)
            for node_start, node_end in cst_spans:
                if node_start < eff_start <= node_end:
                    eff_start = node_end + 1
                if eff_start <= node_start <= eff_end < node_end:
                    eff_end = min(total_lines, node_end)
            if not (1 <= eff_start <= eff_end <= total_lines):
                continue
            if effective and eff_start <= effective[-1][1] + 1:
                effective[-1] = (effective[-1][0], max(effective[-1][1], eff_end))
            else:
                effective.append((eff_start, eff_end))
        return effective

    @staticmethod
    def _apply_suppressed_ranges(
        top_level_items: list[Tree | StandaloneCommentBlock | RawSourceBlock],
        cst_items: list[Tree],
        comment_map: dict[int, NodeComments],
        comments: list[Comment],
        source_lines: list[str],
    ) -> list[Tree | StandaloneCommentBlock | RawSourceBlock]:
        """Replace top-level items falling inside ``lark-fmt: off/on`` intervals with ``RawSourceBlock``s."""
        total_lines = len(source_lines)
        raw_intervals = compute_suppressed_ranges(comments, total_lines)
        if not raw_intervals:
            return top_level_items

        effective = CommentAttacher._clamp_suppression_intervals(
            raw_intervals,
            [_node_span(node) for node in cst_items],
            total_lines,
        )
        if not effective:
            return top_level_items

        rebuilt: list[Tree | StandaloneCommentBlock | RawSourceBlock] = [
            item
            for item in top_level_items
            if not any((span := _top_item_full_span(item, comment_map))[1] >= s and span[0] <= e for s, e in effective)
        ]
        for s, e in effective:
            rebuilt.append(RawSourceBlock(line=s, end_line=e, raw_text="\n".join(source_lines[s - 1 : e])))
        rebuilt.sort(key=lambda it: _top_item_full_span(it, comment_map)[0])
        return rebuilt

    @staticmethod
    def _populate_region_inner_gaps(
        items: list[Tree | StandaloneCommentBlock | RawSourceBlock],
        comment_map: dict[int, NodeComments],
    ) -> None:
        """Record pre-reordering inner line gaps on ``#region`` and ``#endregion`` blocks."""
        for idx, entry in enumerate(items):
            if not isinstance(entry, StandaloneCommentBlock):
                continue
            if entry.is_region_start and idx + 1 < len(items):
                next_start, _ = _top_item_full_span(items[idx + 1], comment_map)
                if next_start > 0 and next_start >= entry.end_line:
                    entry.inner_gap_after = max(0, next_start - entry.end_line - 1)
            if entry.is_region_end and idx > 0:
                _, prev_end = _top_item_full_span(items[idx - 1], comment_map)
                if prev_end > 0 and entry.line >= prev_end:
                    entry.inner_gap_before = max(0, entry.line - prev_end - 1)
