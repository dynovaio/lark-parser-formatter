"""Alignment manager for Lark rules."""

from typing import Optional

from lark import Token, Tree

from .config import FormatterConfig


class AlignmentManager:
    def __init__(self, config: FormatterConfig | None = None) -> None:
        self.config = config or FormatterConfig()

    def calculate_colon_column(self, grouped_names: list[str]) -> int:
        """Calculate the aligned column position for the colon (:) character.

        Across a given group of rule names:
        Ca = max(len(r.name)) + base_padding
        """
        if not grouped_names or self.config.align_colons == "none":
            return 0

        max_len = max(len(name) for name in grouped_names)

        # Base padding: at least 1 space between name and colon
        base_padding = 1
        return max_len + base_padding

    def build_group_colon_cols(self, children: list) -> dict[int, int]:
        """Partition consecutive rule/token nodes into alignment groups.

        Computes a per-node colon column. Groups are broken by:
        - A change in node type (rule vs token)
        - A blank line between nodes in the source (end_line of node N+1
          is more than 1 greater than end_line of node N, i.e. there is a
          gap of >1 source line)

        Returns a dict mapping id(node) → colon_col.
        """
        result: dict[int, int] = {}

        if not self.config.grouped_alignments:
            # Global alignment: single group of all rule+token names
            all_names = []
            all_nodes = []
            for child in children:
                if isinstance(child, Tree) and child.data in ("rule", "token"):
                    name = self._node_name(child)
                    if name:
                        all_names.append(name)
                        all_nodes.append(child)
            col = self.calculate_colon_column(all_names)
            for node in all_nodes:
                result[id(node)] = col
            return result

        # Grouped alignment: split into consecutive same-type groups
        groups: list[list[Tree]] = []
        current_group: list[Tree] = []
        prev_type: str | None = None
        prev_end_line: int = 0

        for child in children:
            if not isinstance(child, Tree):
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

            # Break group on type change or source blank line gap
            gap = (node_start_line - prev_end_line) if prev_end_line else 0
            type_changed = prev_type is not None and node_type != prev_type
            has_blank = gap > 1

            if type_changed or has_blank:
                if current_group:
                    groups.append(current_group)
                current_group = []

            current_group.append(child)
            prev_type = node_type
            prev_end_line = node_end_line

        if current_group:
            groups.append(current_group)

        for group in groups:
            names = [self._node_name(n) for n in group if self._node_name(n)]
            col = self.calculate_colon_column(names)
            for node in group:
                result[id(node)] = col

        return result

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
