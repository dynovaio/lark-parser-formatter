"""Comment handling and CST attachment logic for Lark grammars."""

from __future__ import annotations

from dataclasses import dataclass, field

from lark import Token, Tree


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
        lines: list[int] = []
        end_lines: list[int] = []
        for item in items:
            if isinstance(item, Tree):
                s, e = _node_span(item)
                if s:
                    lines.append(s)
                if e:
                    end_lines.append(e)
            elif isinstance(item, Token):
                if item.line:
                    lines.append(item.line)
                if item.end_line or item.line:
                    end_lines.append(item.end_line or item.line or 0)
        s_line = min(lines) if lines else 0
        e_line = max(end_lines) if end_lines else s_line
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
    ) -> tuple[dict[int, NodeComments], list[Tree | StandaloneCommentBlock]]:
        """Attach comments to CST nodes and emit standalone top-level blocks.

        Returns:
            A tuple ``(comment_map, top_level_items)`` where ``comment_map`` maps
            ``id(cst_node) -> NodeComments`` and ``top_level_items`` interleaves
            the CST ``Tree`` items with any ``StandaloneCommentBlock`` items.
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

        top_level_items = self._merge_top_level_comments(items, top_level_standalone, comment_map)
        return comment_map, top_level_items

    @staticmethod
    def _find_containing_item(line: int, item_spans: list[tuple[Tree, int, int]]) -> Tree | None:
        for item, start, end in item_spans:
            if start <= line <= end:
                return item
        return None

    def _attach_inside_item(self, item: Tree, nc: NodeComments, comment: Comment) -> None:
        """Attach a comment whose line falls within ``item``'s line span."""
        target = item
        if item.data in ("override_rule", "extend_rule"):
            for child in item.children:
                if isinstance(child, Tree) and child.data in ("rule", "token"):
                    target = child
                    break

        if target.data not in ("rule", "token"):
            if comment.is_inline:
                nc.trailing = comment
            else:
                nc.leading.append(comment)
            return

        def_start, def_end = _node_span(item)
        exp_nodes = _collect_expansions_nodes(target)

        if comment.is_inline:
            if def_start == def_end:
                nc.header_inline = comment
                return

            # Find the outermost expansions alternative ending on comment.line.
            best_match: tuple[int, int] | None = None
            for exp_node in exp_nodes:
                for alt_idx, _s, e in _split_expansions_alternatives(exp_node):
                    if e == comment.line:
                        best_match = (id(exp_node), alt_idx)
                        break
                if best_match is not None:
                    break
            if best_match is not None:
                nc.get_alt(*best_match).trailing = comment
            elif comment.line == def_start:
                nc.header_inline = comment
            else:
                nc.trailing = comment
            return

        # Non-inline comment inside a rule/token (e.g. before a `|` pipe).
        # Find the innermost expansions node whose span contains comment.line
        # and attach to the first alternative starting on or after comment.line.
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

    @staticmethod
    def _merge_top_level_comments(
        items: list[Tree],
        standalone: list[Comment],
        comment_map: dict[int, NodeComments],
    ) -> list[Tree | StandaloneCommentBlock]:
        """Group consecutive top-level comments and bind or emit as standalone blocks."""
        if not standalone:
            return list(items)

        # Group consecutive standalone comments with no blank line between them
        blocks: list[list[Comment]] = []
        for c in standalone:
            if blocks and c.line == blocks[-1][-1].end_line + 1:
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
                # bind it to `item` so it travels with directives if reordered.
                if blk[-1].end_line + 1 == item_start:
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
