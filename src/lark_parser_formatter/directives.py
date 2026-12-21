"""Pre-pass planner for directive ordering and import collapsing.

The DirectivePlanner reorders the top-level children of the CST so that:
  - %import nodes are sorted alphabetically and grouped by path prefix,
    with relative paths (starting with ".") listed before absolute ones.
  - %ignore nodes are collected and appended at the end with no blank
    lines between them.
  - When collapse_imports is True, same-path non-aliased %import nodes
    are merged into a single multi-import representation.

The planner operates on metadata extracted from the CST nodes; it does
NOT mutate the original Tree objects.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from lark import Token, Tree

from .config import FormatterConfig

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
    """Return the module path (all but the last component) as a string.

    For ``%import common.NUMBER``, the import_path Tree has children:
    ``[name('common'), DOT, name('NUMBER')]``. The *module path* is
    everything except the last name, e.g. ``"common"``.
    For relative paths like ``%import .common.NUMBER`` the leading DOT
    token precedes all name trees.
    """
    pt = _get_import_path_tree(node)
    if pt is None:
        return ""

    # Check for leading relative dot
    is_rel = False
    non_none = [c for c in pt.children if c is not None]
    if non_none and isinstance(non_none[0], Token) and non_none[0].type == "DOT":
        is_rel = True

    names = [c for c in pt.children if isinstance(c, Tree) and c.data == "name"]
    if not names:
        return "."
    # Path = all name components except the last, joined by dots
    path_parts = names[:-1]
    if not path_parts:
        # Single-component: module unknown, or single name
        return "." if is_rel else ""
    prefix = "." if is_rel else ""
    path = prefix + ".".join("".join(t.value for t in p.children if isinstance(t, Token)) for p in path_parts)
    return path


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


def _get_import_symbol(node: Tree) -> str:
    """Return the symbol name (last component) of an import node."""
    pt = _get_import_path_tree(node)
    if pt is None:
        return ""
    names = [c for c in pt.children if isinstance(c, Tree) and c.data == "name"]
    if not names:
        return ""
    last_name = names[-1]
    return "".join(t.value for t in last_name.children if isinstance(t, Token))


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
    # The first non-None child will be a DOT token for relative imports
    for child in pt.children:
        if child is None:
            continue
        return isinstance(child, Token) and child.type == "DOT"
    return False


def _import_sort_key(node: Tree):
    """Sort key: relative-first, then by full dotted path."""
    full = _get_import_full_path(node)
    symbol = _get_import_symbol(node)
    is_rel = _is_relative_path(node)
    return (0 if is_rel else 1, full.lower(), symbol.lower())


# ---------------------------------------------------------------------------
# Dataclass representing a merged import group
# ---------------------------------------------------------------------------


@dataclass
class ImportGroup:
    """A group of %import directives sharing the same path prefix."""

    path: str
    is_relative: bool
    # Each item is either a (symbol, alias_or_None) pair
    items: list[tuple] = field(default_factory=list)
    # Original nodes kept so the visitor can fall back when needed
    nodes: list[Tree] = field(default_factory=list)


# ---------------------------------------------------------------------------
# The planner
# ---------------------------------------------------------------------------


class DirectivePlanner:
    """Reorder top-level grammar children according to FormatterConfig."""

    def __init__(self, config: FormatterConfig):
        self.config = config

    # ------------------------------------------------------------------
    # Public
    # ------------------------------------------------------------------

    def plan(self, tree: Tree) -> list:
        """Return a reordered list of top-level children.

        Each element is either:
        - A ``Tree`` node (rule, token, ignore, import, multi_import, …)
        - A ``_SyntheticImport`` sentinel (when collapse_imports merges lines)
        - ``None``  (blank-line placeholder, preserved from source between
          non-directive groups)
        """
        children = list(tree.children)

        import_nodes: list[Tree] = []
        ignore_nodes: list[Tree] = []
        other_nodes: list = []

        for child in children:
            if not isinstance(child, Tree):
                continue
            if child.data in ("import", "multi_import"):
                import_nodes.append(child)
            elif child.data == "ignore":
                ignore_nodes.append(child)
            else:
                other_nodes.append(child)

        result: list = list(other_nodes)

        # ---- imports -------------------------------------------------
        if import_nodes:
            ordered = self._order_imports(import_nodes)
            result.extend(ordered)

        # ---- ignores -------------------------------------------------
        if ignore_nodes and self.config.group_ignores:
            result.extend(ignore_nodes)
        elif ignore_nodes:
            # Restore original positions amongst other nodes
            result = list(children)

        return result

    # ------------------------------------------------------------------
    # Private
    # ------------------------------------------------------------------

    def _order_imports(self, nodes: list[Tree]) -> list:
        """Sort and optionally collapse import nodes."""
        if not self.config.group_imports:
            return nodes

        sorted_nodes = sorted(nodes, key=_import_sort_key)

        if not self.config.collapse_imports:
            return self._insert_group_separators(sorted_nodes)

        return self._collapse(sorted_nodes)

    def _insert_group_separators(self, sorted_nodes: list[Tree]) -> list:
        """Insert None sentinels between different path groups."""
        result: list = []
        prev_path: str | None = None
        for node in sorted_nodes:
            path = _get_import_path(node)
            if prev_path is not None and path != prev_path:
                result.append(None)  # blank line sentinel
            result.append(node)
            prev_path = path
        return result

    def _collapse(self, sorted_nodes: list[Tree]) -> list:
        """Merge non-aliased imports sharing the same path.

        Creates a _SyntheticMultiImport sentinel. Aliased imports stay as-is.
        """
        # Group by path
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

            collapsible = [n for n in nodes_in_group if not _has_alias(n)]
            aliased = [n for n in nodes_in_group if _has_alias(n)]

            if len(collapsible) >= 2:
                symbols = sorted(_get_import_symbol(n) for n in collapsible)
                result.append(_SyntheticMultiImport(path=path, symbols=symbols))
            else:
                result.extend(collapsible)

            result.extend(sorted(aliased, key=_import_sort_key))

        return result


# ---------------------------------------------------------------------------
# Sentinel type for collapsed multi-imports
# ---------------------------------------------------------------------------


@dataclass
class _SyntheticMultiImport:
    """Represents a collapsed %import path(A, B, ...) that has no CST node."""

    path: str
    symbols: list[str]
