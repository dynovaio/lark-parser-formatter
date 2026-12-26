"""Pre-pass planner for directive ordering and import collapsing.

The DirectivePlanner reorders the top-level items so that:
  - %import nodes are sorted alphabetically and grouped by path prefix,
    with relative paths (starting with ".") listed before absolute ones.
  - %ignore nodes are collected and appended at the end with no blank
    lines between them.
  - When collapse_imports is True, same-path non-aliased %import nodes
    without attached comments are merged into a single multi-import.
"""

from __future__ import annotations

from dataclasses import dataclass, field

from lark import Token, Tree

from .comments import NodeComments, RawSourceBlock, StandaloneCommentBlock
from .config import FormatterConfig


def _is_segment_boundary(item: object) -> bool:
    """Return True if *item* partitions directive reordering (region marker or raw block)."""
    return isinstance(item, RawSourceBlock) or (isinstance(item, StandaloneCommentBlock) and item.is_region_boundary)


# ---------------------------------------------------------------------------
# Metadata helpers
# ---------------------------------------------------------------------------


def _get_import_path_tree(node: Tree):
    """Return the import_path Tree child of an import node, or None."""
    for child in node.children:
        if isinstance(child, Tree) and child.data == "import_path":
            return child
    return None


def _get_import_path(node: Tree) -> str:
    """Return the module path (all but the last component for single imports) preserving all leading dots."""
    pt = _get_import_path_tree(node)
    if pt is None:
        return ""

    non_none = [c for c in pt.children if c is not None]
    leading_dots = 0
    for child in non_none:
        if isinstance(child, Token) and child.type == "DOT":
            leading_dots += 1
        else:
            break

    prefix = "." * leading_dots
    names = [c for c in non_none if isinstance(c, Tree) and c.data == "name"]
    if not names:
        return prefix
    path_parts = names if node.data == "multi_import" else names[:-1]
    if not path_parts:
        return prefix
    return prefix + ".".join("".join(t.value for t in p.children if isinstance(t, Token)) for p in path_parts)


def _get_import_full_path(node: Tree) -> str:
    """Return the full dotted path as a string (module + symbol)."""
    pt = _get_import_path_tree(node)
    if pt is None:
        return ""
    return "".join(
        c.value if isinstance(c, Token) else "".join(t.value for t in c.children if isinstance(t, Token))
        for c in pt.children
        if c is not None
    )


def _get_import_symbols(node: Tree) -> list[str]:
    """Return all imported symbol names for both ``import`` and ``multi_import`` nodes."""
    if node.data == "multi_import":
        symbols: list[str] = []
        for child in node.children:
            if isinstance(child, Tree) and child.data == "name_list":
                for item in child.children:
                    if isinstance(item, Tree) and item.data == "name":
                        sym = "".join(t.value for t in item.children if isinstance(t, Token))
                        if sym:
                            symbols.append(sym)
        return symbols
    pt = _get_import_path_tree(node)
    if pt is None:
        return []
    names = [c for c in pt.children if isinstance(c, Tree) and c.data == "name"]
    if not names:
        return []
    last_name = names[-1]
    sym = "".join(t.value for t in last_name.children if isinstance(t, Token))
    return [sym] if sym else []


def _get_import_symbol(node: Tree) -> str:
    """Return the first imported symbol name of an ``import`` or ``multi_import`` node."""
    symbols = _get_import_symbols(node)
    return symbols[0] if symbols else ""


def _has_alias(node: Tree) -> bool:
    """Return True if the import node carries a -> alias."""
    for child in node.children:
        if isinstance(child, Token) and child.value == "->":
            return True
        if isinstance(child, Tree):
            for sub in child.children:
                if isinstance(sub, Token) and sub.value == "->":
                    return True
    return False


def _is_relative_path(node: Tree) -> bool:
    """Return True if the import path starts with a dot (relative)."""
    pt = _get_import_path_tree(node)
    if pt is None:
        return False
    for child in pt.children:
        if child is None:
            continue
        return isinstance(child, Token) and child.type == "DOT"
    return False


def _import_sort_key(node: Tree):
    """Sort key: relative-first, then by module path and imported symbols."""
    path = _get_import_path(node)
    symbols = _get_import_symbols(node)
    is_rel = _is_relative_path(node)
    return (
        0 if is_rel else 1,
        path.lower(),
        path,
        [(s.lower(), s) for s in symbols],
    )


def _has_node_comments(node: Tree, comment_map: dict[int, NodeComments] | None) -> bool:
    """Return True if ``node`` has any attached comments in ``comment_map``."""
    if not comment_map:
        return False
    nc = comment_map.get(id(node))
    if nc is None:
        return False
    return bool(nc.leading or nc.header_inline or nc.trailing is not None or nc.has_internal_comments())


# ---------------------------------------------------------------------------
# Dataclass representing a merged import group
# ---------------------------------------------------------------------------


@dataclass
class ImportGroup:
    """A group of %import directives sharing the same path prefix."""

    path: str
    is_relative: bool
    items: list[tuple] = field(default_factory=list)
    nodes: list[Tree] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Sentinel type for collapsed multi-imports
# ---------------------------------------------------------------------------


@dataclass
class _SyntheticMultiImport:
    """Represents a collapsed %import path (A, B, ...) that has no CST node."""

    path: str
    symbols: list[str]


# ---------------------------------------------------------------------------
# The planner
# ---------------------------------------------------------------------------


class DirectivePlanner:
    """Reorder top-level grammar children according to FormatterConfig."""

    def __init__(self, config: FormatterConfig):
        self.config = config

    def plan(
        self,
        tree_or_items: Tree | list[Tree | StandaloneCommentBlock | RawSourceBlock],
        comment_map: dict[int, NodeComments] | None = None,
    ) -> list:
        """Return a reordered list of top-level children.

        Each element is either:
        - A ``Tree`` node (rule, token, ignore, import, multi_import, …)
        - A ``StandaloneCommentBlock``
        - A ``RawSourceBlock``
        - A ``_SyntheticMultiImport`` sentinel
        - ``None`` (blank-line placeholder between import path groups)
        """
        if isinstance(tree_or_items, Tree):
            items: list[Tree | StandaloneCommentBlock | RawSourceBlock] = [
                c for c in tree_or_items.children if isinstance(c, Tree)
            ]
        else:
            items = list(tree_or_items)

        has_boundaries = any(_is_segment_boundary(item) for item in items)
        if not has_boundaries:
            return self._plan_segment(items, comment_map)

        result: list = []
        segment: list[Tree | StandaloneCommentBlock | RawSourceBlock] = []
        for item in items:
            if _is_segment_boundary(item):
                if segment:
                    result.extend(self._plan_segment(segment, comment_map))
                    segment = []
                result.append(item)
            else:
                segment.append(item)
        if segment:
            result.extend(self._plan_segment(segment, comment_map))
        return result

    def _plan_segment(
        self,
        items: list[Tree | StandaloneCommentBlock | RawSourceBlock],
        comment_map: dict[int, NodeComments] | None = None,
    ) -> list:
        """Reorder directives within a single region-bounded segment."""
        import_nodes: list[Tree] = []
        ignore_nodes: list[Tree] = []
        other_nodes: list = []

        for child in items:
            if isinstance(child, StandaloneCommentBlock):
                other_nodes.append(child)
            elif isinstance(child, Tree):
                if child.data in ("import", "multi_import"):
                    import_nodes.append(child)
                elif child.data == "ignore":
                    ignore_nodes.append(child)
                else:
                    other_nodes.append(child)

        result: list = list(other_nodes)

        if import_nodes:
            ordered = self._order_imports(import_nodes, comment_map)
            result.extend(ordered)

        if ignore_nodes and self.config.group_ignores:
            result.extend(ignore_nodes)
        elif ignore_nodes and not self.config.group_ignores:
            if not self.config.group_imports:
                result = list(items)
            else:
                # Reinsert ignore_nodes in relative order among other_nodes, keeping imports grouped
                rebuilt: list = []
                for child in items:
                    if isinstance(child, Tree) and child.data in ("import", "multi_import"):
                        continue
                    rebuilt.append(child)
                if import_nodes:
                    rebuilt.extend(self._order_imports(import_nodes, comment_map))
                result = rebuilt

        return result

    def _order_imports(
        self,
        nodes: list[Tree],
        comment_map: dict[int, NodeComments] | None = None,
    ) -> list:
        """Sort and optionally collapse import nodes."""
        if not self.config.group_imports:
            return list(nodes)

        sorted_nodes = sorted(nodes, key=_import_sort_key)

        if not self.config.collapse_imports:
            return self._insert_group_separators(sorted_nodes)

        return self._collapse(sorted_nodes, comment_map)

    def _insert_group_separators(self, sorted_nodes: list[Tree]) -> list:
        """Insert None sentinels between different path groups."""
        result: list = []
        prev_path: str | None = None
        for node in sorted_nodes:
            path = _get_import_path(node)
            if prev_path is not None and path != prev_path:
                result.append(None)
            result.append(node)
            prev_path = path
        return result

    def _collapse(
        self,
        sorted_nodes: list[Tree],
        comment_map: dict[int, NodeComments] | None = None,
    ) -> list:
        """Merge non-aliased, comment-free imports sharing the same path."""
        groups: dict[str, list[Tree]] = {}
        order: list[str] = []
        for node in sorted_nodes:
            path = _get_import_path(node)
            if path not in groups:
                groups[path] = []
                order.append(path)
            groups[path].append(node)

        result: list = []
        prev_path: str | None = None
        for path in order:
            nodes_in_group = groups[path]
            if prev_path is not None and path != prev_path:
                result.append(None)
            prev_path = path

            if not path.lstrip("."):
                result.extend(nodes_in_group)
                continue

            collapsible = [n for n in nodes_in_group if not _has_alias(n) and not _has_node_comments(n, comment_map)]
            non_collapsible = [n for n in nodes_in_group if _has_alias(n) or _has_node_comments(n, comment_map)]

            if collapsible:
                merged_symbols = sorted(
                    {sym for n in collapsible for sym in _get_import_symbols(n)},
                    key=lambda s: (s.lower(), s),
                )
                if len(merged_symbols) >= 2:
                    result.append(_SyntheticMultiImport(path=path, symbols=merged_symbols))
                elif len(merged_symbols) == 1:
                    if len(collapsible) == 1 and collapsible[0].data == "import":
                        result.extend(collapsible)
                    else:
                        result.append(_SyntheticMultiImport(path=path, symbols=merged_symbols))

            result.extend(sorted(non_collapsible, key=_import_sort_key))

        return result
