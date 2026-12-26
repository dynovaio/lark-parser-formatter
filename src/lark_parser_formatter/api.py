"""Lark formatting API and entry points."""

from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

from lark import Lark, Token, Tree
from lark.exceptions import UnexpectedInput

from .alignment import AlignmentManager
from .comments import CommentAttacher, CommentStash, NodeComments, RawSourceBlock, StandaloneCommentBlock
from .config import FormatterConfig
from .directives import DirectivePlanner
from .exceptions import FormatterSyntaxError
from .visitor import _RAW_BLOCK_END, _RAW_BLOCK_START, LarkFormatterVisitor

_ACTIVE_STASH: ContextVar[CommentStash | None] = ContextVar("_ACTIVE_STASH", default=None)
_RAW_BLOCK_RE = re.compile(
    rf"{re.escape(_RAW_BLOCK_START)}(.*?){re.escape(_RAW_BLOCK_END)}",
    re.DOTALL,
)


def _dispatch_comment(token: Token) -> Token:
    stash = _ACTIVE_STASH.get()
    if stash is not None:
        stash.process_comment(token)
    return token


@lru_cache(maxsize=1)
def _get_parser() -> Lark:
    """Build and cache the dedicated LALR parser for ``.lark`` grammars."""
    grammar_path = Path(__file__).parent / "grammars" / "lark4fmt.lark"
    grammar_text = grammar_path.read_text(encoding="utf-8")
    return Lark(
        grammar_text,
        parser="lalr",
        keep_all_tokens=True,
        propagate_positions=True,
        lexer_callbacks={"COMMENT": _dispatch_comment},
    )


def _parse_source(source: str) -> tuple[Tree, CommentStash]:
    """Parse ``source`` using the cached LALR parser and return ``(tree, stash)``."""
    stash = CommentStash()
    token = _ACTIVE_STASH.set(stash)
    try:
        tree = _get_parser().parse(source)
    except UnexpectedInput as exc:
        raise FormatterSyntaxError(
            str(exc),
            line=getattr(exc, "line", None),
            column=getattr(exc, "column", None),
        ) from exc
    finally:
        _ACTIVE_STASH.reset(token)
    return tree, stash


def _multiline_regexp_line_ranges(text: str) -> set[int]:
    """Return 1-based line numbers whose line endings lie inside a multiline REGEXP token."""
    protected: set[int] = set()
    try:
        tokens = _get_parser().lex(text, dont_ignore=True)
    except Exception:
        return protected
    for tok in tokens:
        if tok.type == "REGEXP" and tok.line and tok.end_line and tok.end_line > tok.line:
            protected.update(range(tok.line, tok.end_line))
    return protected


def _postprocess_output(formatted: str, config: FormatterConfig) -> str:
    """Apply blank-line capping and trailing-whitespace cleanup outside multiline regexps and raw blocks."""
    raw_blocks: list[str] = []

    def _stash_raw_block(match: re.Match[str]) -> str:
        idx = len(raw_blocks)
        raw_blocks.append(match.group(1))
        return f"// __LARK_FMT_RAW_BLOCK_{idx}__"

    if _RAW_BLOCK_START in formatted:
        formatted = _RAW_BLOCK_RE.sub(_stash_raw_block, formatted)

    max_empty = getattr(config, "max_empty_lines_to_keep", 1)
    if max_empty >= 0:
        newlines_to_match = max_empty + 2
        replace_with = "\n" * (max_empty + 1)
        formatted = re.sub(rf"\n{{{newlines_to_match},}}", replace_with, formatted)

    protected_lines = _multiline_regexp_line_ranges(formatted)
    lines = formatted.splitlines()
    cleaned = [line if idx in protected_lines else line.rstrip() for idx, line in enumerate(lines, start=1)]
    result = "\n".join(cleaned).strip()

    for idx, raw_text in enumerate(raw_blocks):
        result = result.replace(f"// __LARK_FMT_RAW_BLOCK_{idx}__", raw_text, 1)

    return (result + "\n") if result else "\n"


@dataclass(frozen=True)
class RangeEdit:
    """Represents a line-based replacement produced by ``compute_range_edit``."""

    start_line: int
    end_line: int
    new_text: str


def format_text(source: str, config: FormatterConfig | None = None) -> str:
    """Format a piece of text that conforms to Lark syntax.

    Args:
        source: The string text of the ``.lark`` grammar definition.
        config: Optional formatting configuration.

    Returns:
        The formatted ``.lark`` text.

    Raises:
        FormatterSyntaxError: If ``source`` cannot be parsed as a valid Lark grammar.
    """
    config = config or FormatterConfig()
    tree, comments = _parse_source(source)

    attacher = CommentAttacher()
    comment_map, top_items = attacher.attach(tree, comments.comments, source.splitlines())

    visitor = LarkFormatterVisitor(config, comments)
    formatted = visitor.format(tree, comment_map=comment_map, top_items=top_items)
    return _postprocess_output(formatted, config)


def format_fragment(
    source: str,
    config: FormatterConfig | None = None,
    *,
    colon_column: int | None = None,
    preserve_directive_order: bool = True,
    trailing_newline: bool = False,
) -> str:
    r"""Format an isolated Lark grammar snippet (for LSP hover cards, quick fixes, or refactorings).

    Args:
        source: Valid Lark grammar fragment (one or more rules, terminals, or directives).
        config: Base ``FormatterConfig`` (defaults to ``FormatterConfig()``).
        colon_column: Optional 0-based target column for ``:`` alignment so the formatted
            snippet aligns seamlessly with surrounding definitions in an existing file.
            Ignored when ``config.align_colons`` is ``"none"`` or ``"hanging"``.
        preserve_directive_order: When ``True`` *(default)*, disables global ``group_imports``
            and ``group_ignores`` reordering inside the fragment.
        trailing_newline: When ``False`` *(default)*, strips the final trailing ``\n`` for
            convenient embedding inside Markdown blocks or inline ``TextEdit`` insertions.

    Returns:
        The formatted snippet string.

    Raises:
        FormatterSyntaxError: If ``source`` is not a valid Lark grammar fragment.
    """
    if not source.strip():
        return ""

    base_config = config or FormatterConfig()
    frag_config = (
        replace(base_config, group_imports=False, group_ignores=False) if preserve_directive_order else base_config
    )
    tree, comments = _parse_source(source)

    attacher = CommentAttacher()
    comment_map, top_items = attacher.attach(tree, comments.comments, source.splitlines())

    visitor = LarkFormatterVisitor(frag_config, comments)
    raw = visitor.format(
        tree,
        comment_map=comment_map,
        top_items=top_items,
        colon_column_override=colon_column,
    )
    formatted = _postprocess_output(raw, frag_config)
    return formatted if trailing_newline else formatted.rstrip("\n")


def _item_full_span(
    item: Tree | StandaloneCommentBlock | RawSourceBlock,
    comment_map: dict[int, NodeComments],
) -> tuple[int, int]:
    """Return ``(first_line, last_line)`` including leading comments attached to ``item``."""
    if isinstance(item, (StandaloneCommentBlock, RawSourceBlock)):
        return item.line, item.end_line
    start = getattr(item.meta, "line", 0) or 0
    end = getattr(item.meta, "end_line", start) or start
    nc = comment_map.get(id(item))
    if nc and nc.leading:
        start = min(start, nc.leading[0].line)
    return start, end


def compute_range_edit(
    source: str,
    start_line: int,
    end_line: int,
    config: FormatterConfig | None = None,
) -> RangeEdit | None:
    """Compute a minimal line-range edit for ``[start_line, end_line]`` (1-based inclusive).

    Returns ``None`` if no top-level grammar items overlap the requested range.
    Directives inside the range are formatted in-place without global reordering.
    """
    if start_line > end_line:
        start_line, end_line = end_line, start_line

    config = config or FormatterConfig()
    tree, comments = _parse_source(source)
    attacher = CommentAttacher()
    comment_map, top_items = attacher.attach(tree, comments.comments, source.splitlines())

    spans = [_item_full_span(item, comment_map) for item in top_items]
    overlapping = [idx for idx, (s, e) in enumerate(spans) if s > 0 and e >= start_line and s <= end_line]
    if not overlapping:
        return None

    first_idx, last_idx = overlapping[0], overlapping[-1]
    edit_start = spans[first_idx][0]
    edit_end = spans[last_idx][1]
    selected_items = top_items[first_idx : last_idx + 1]

    # Compute alignment over the full document so colons align with surrounding rules,
    # but disable global directive reordering so items outside the range are untouched.
    range_config = replace(config, group_imports=False, group_ignores=False)
    visitor = LarkFormatterVisitor(range_config, comments)
    visitor.comment_map = comment_map
    visitor.group_colon_col, visitor.group_ids = AlignmentManager(range_config).build_group_colon_cols_and_groups(
        top_items, comment_map
    )
    visitor._collect_rule_names(top_items)
    visitor.colon_col = visitor.alignment.calculate_colon_column(visitor.rule_names)

    ordered = DirectivePlanner(range_config).plan(selected_items, comment_map)
    visitor._use_comment_markers = True
    try:
        visitor._visit_ordered(ordered)
    finally:
        visitor._use_comment_markers = False

    raw_text = visitor._resolve_trailing_comment_markers("".join(visitor.output))
    new_text = _postprocess_output(raw_text, range_config)
    return RangeEdit(start_line=edit_start, end_line=edit_end, new_text=new_text)


def format_range(
    source: str,
    start_line: int,
    end_line: int,
    config: FormatterConfig | None = None,
) -> str:
    """Format only the top-level items overlapping ``[start_line, end_line]`` (1-based).

    Preserves all lines outside the affected items untouched.
    """
    edit = compute_range_edit(source, start_line, end_line, config)
    if edit is None:
        return source

    lines = source.splitlines(keepends=True)
    new_lines = edit.new_text.splitlines(keepends=True)

    # If the original range ended at EOF without a trailing newline and had none, keep newline semantics clean
    prefix = lines[: edit.start_line - 1]
    suffix = lines[edit.end_line :]
    if not suffix and source and not source.endswith("\n") and new_lines:
        new_lines[-1] = new_lines[-1].rstrip("\n")

    return "".join(prefix + new_lines + suffix)
