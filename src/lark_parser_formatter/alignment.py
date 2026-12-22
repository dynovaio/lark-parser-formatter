"""Alignment manager for Lark rules."""

from __future__ import annotations

from lark import Token, Tree

from .comments import NodeComments, StandaloneCommentBlock
from .config import FormatterConfig


def format_definition_header(node: Tree) -> str:
    """Return the full formatted header before ``:`` for a rule or token node.

    Includes ``name``, optional ``rule_params``/``token_params`` (``{a, b}``),
    and optional ``priority`` (``.2``).
    """
    parts: list[str] = []
    for child in node.children:
        if isinstance(child, Token):
            if child.value == ":":
                break
            parts.append(child.value)
        elif isinstance(child, Tree):
            if child.data in ("rule_params", "token_params"):
                params = [c.value for c in child.children if isinstance(c, Token) and c.type in ("RULE", "TOKEN")]
                if params:
                    parts.append("{" + ", ".join(params) + "}")
            elif child.data == "priority":
                nums = [c.value for c in child.children if isinstance(c, Token) and c.type == "NUMBER"]
                if nums:
                    parts.append("." + nums[0])
            elif not parts and child.children:
                first = child.children[0]
                if isinstance(first, Token):
                    parts.append(first.value)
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
        result: dict[int, int] = {}
        group_ids: dict[int, int] = {}

        if not self.config.grouped_alignments:
            all_headers = []
            all_nodes = []
            for child in children:
                if isinstance(child, Tree) and child.data in ("rule", "token"):
                    header = format_definition_header(child)
                    if header:
                        all_headers.append(header)
                        all_nodes.append(child)
            col = self.calculate_colon_column(all_headers)
            for node in all_nodes:
                result[id(node)] = col
                group_ids[id(node)] = 0
            return result, group_ids

        groups: list[list[Tree]] = []
        current_group: list[Tree] = []
        prev_type: str | None = None
        prev_end_line: int = 0

        for child in children:
            if isinstance(child, StandaloneCommentBlock) or not isinstance(child, Tree):
                if current_group:
                    groups.append(current_group)
                    current_group = []
                    prev_type = None
                    prev_end_line = 0
                continue

            if child.data not in ("rule", "token"):
                if current_group:
                    groups.append(current_group)
                    current_group = []
                    prev_type = None
                    prev_end_line = 0
                continue

            node_type = child.data
            node_start_line = getattr(child.meta, "line", 0)
            node_end_line = getattr(child.meta, "end_line", node_start_line)

            gap = (node_start_line - prev_end_line) if prev_end_line else 0
            type_changed = prev_type is not None and node_type != prev_type
            has_blank = gap > 1

            nc = comment_map.get(id(child)) if comment_map else None
            has_leading_comment = bool(
                nc and (nc.leading or (self.config.lift_inline_comments and nc.header_inline is not None))
            )

            if type_changed or has_blank or has_leading_comment:
                if current_group:
                    groups.append(current_group)
                current_group = []

            current_group.append(child)
            prev_type = node_type
            prev_end_line = node_end_line

        if current_group:
            groups.append(current_group)

        for gid, group in enumerate(groups):
            headers = [format_definition_header(n) for n in group if format_definition_header(n)]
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
