"""Alignment manager for Lark rules."""

from __future__ import annotations

from lark import Token, Tree

from .comments import NodeComments, StandaloneCommentBlock
from .config import FormatterConfig


def _extract_params(node: Tree) -> str | None:
    params = [c.value for c in node.children if isinstance(c, Token) and c.type in ("RULE", "TOKEN")]
    return "{" + ", ".join(params) + "}" if params else None


def _extract_priority(node: Tree) -> str | None:
    nums = [c.value for c in node.children if isinstance(c, Token) and c.type == "NUMBER"]
    return "." + nums[0] if nums else None


def _format_header_child(child: Tree | Token, has_parts: bool) -> str | None:
    """Format a single child token/tree contributing to a rule or token header."""
    if isinstance(child, Token):
        return None if child.value == ":" else child.value
    if not isinstance(child, Tree):
        return None
    if child.data in ("rule_params", "token_params"):
        return _extract_params(child)
    if child.data == "priority":
        return _extract_priority(child)
    if not has_parts and child.children and isinstance(child.children[0], Token):
        return child.children[0].value
    return None


def format_definition_header(node: Tree) -> str:
    """Return the full formatted header before ``:`` for a rule or token node.

    Includes ``name``, optional ``rule_params``/``token_params`` (``{a, b}``),
    and optional ``priority`` (``.2``).
    """
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, Token) and child.value == ":":
            break
        piece = _format_header_child(child, bool(parts))
        if piece is not None:
            parts.append(piece)
    return "".join(parts)


class AlignmentManager:
    """Computes colon alignment columns and alignment groups for rules and tokens."""

    def __init__(self, config: FormatterConfig | None = None) -> None:
        self.config = config or FormatterConfig()

    def calculate_colon_column(self, grouped_names: list[str]) -> int:
        """Calculate the aligned column position for the colon (:) character.

        Across a given group of rule headers:
        Ca = max(len(header)) + base_padding
        """
        if not grouped_names or self.config.align_colons == "none":
            return 0

        max_len = max(len(name) for name in grouped_names)
        base_padding = 1
        return max_len + base_padding

    def build_group_colon_cols(self, children: list) -> dict[int, int]:
        """Partition consecutive rule/token nodes into alignment groups.

        Returns a dict mapping ``id(node) -> colon_col``.
        """
        cols, _ = self.build_group_colon_cols_and_groups(children)
        return cols

    def _build_global_colon_map(self, children: list) -> tuple[dict[int, int], dict[int, int]]:
        all_headers: list[str] = []
        all_nodes: list[Tree] = []
        for child in children:
            if isinstance(child, Tree) and child.data in ("rule", "token"):
                header = format_definition_header(child)
                if header:
                    all_headers.append(header)
                    all_nodes.append(child)
        col = self.calculate_colon_column(all_headers)
        return dict.fromkeys((id(n) for n in all_nodes), col), dict.fromkeys((id(n) for n in all_nodes), 0)

    def _starts_new_group(
        self,
        child: Tree,
        prev_type: str | None,
        prev_end_line: int,
        comment_map: dict[int, NodeComments] | None,
    ) -> bool:
        node_start_line = getattr(child.meta, "line", 0)
        has_blank = bool(prev_end_line and (node_start_line - prev_end_line) > 1)
        type_changed = prev_type is not None and child.data != prev_type
        nc = comment_map.get(id(child)) if comment_map else None
        has_leading_comment = bool(
            nc and (nc.leading or (self.config.lift_inline_comments and nc.header_inline is not None))
        )
        return type_changed or has_blank or has_leading_comment

    def _partition_alignment_groups(
        self,
        children: list,
        comment_map: dict[int, NodeComments] | None,
    ) -> list[list[Tree]]:
        groups: list[list[Tree]] = []
        current_group: list[Tree] = []
        prev_type: str | None = None
        prev_end_line: int = 0

        def flush_group() -> None:
            nonlocal current_group, prev_type, prev_end_line
            if current_group:
                groups.append(current_group)
                current_group = []
            prev_type = None
            prev_end_line = 0

        for child in children:
            if not isinstance(child, Tree) or child.data not in ("rule", "token"):
                flush_group()
                continue
            if self._starts_new_group(child, prev_type, prev_end_line, comment_map):
                flush_group()
            current_group.append(child)
            prev_type = child.data
            prev_end_line = getattr(child.meta, "end_line", getattr(child.meta, "line", 0))

        flush_group()
        return groups

    def build_group_colon_cols_and_groups(
        self,
        children: list,
        comment_map: dict[int, NodeComments] | None = None,
    ) -> tuple[dict[int, int], dict[int, int]]:
        """Partition consecutive rule/token nodes into alignment groups.

        Returns:
            A tuple ``(colon_cols, group_ids)`` mapping ``id(node)`` to its
            target colon column and its integer group identifier.
        """
        if not self.config.grouped_alignments:
            return self._build_global_colon_map(children)

        result: dict[int, int] = {}
        group_ids: dict[int, int] = {}
        for gid, group in enumerate(self._partition_alignment_groups(children, comment_map)):
            headers = [h for n in group if (h := format_definition_header(n))]
            col = self.calculate_colon_column(headers)
            for node in group:
                result[id(node)] = col
                group_ids[id(node)] = gid
        return result, group_ids

    @staticmethod
    def _node_name(node: Tree) -> str:
        name_node = node.children[0] if node.children else None
        if isinstance(name_node, Token):
            return name_node.value
        if isinstance(name_node, Tree) and name_node.children:
            first = name_node.children[0]
            if isinstance(first, Token):
                return first.value
        return ""
