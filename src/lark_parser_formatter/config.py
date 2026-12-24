"""Configuration structures and discovery helpers for Lark Formatter."""

from __future__ import annotations

import tomllib as toml
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from pathlib import Path
from typing import Any, Literal

AlignMethod = Literal["none", "trailing", "hanging"]
CommentStyle = Literal["//", "#"]


@dataclass
class FormatterConfig:
    """Configuration for the Lark grammar formatter.

    Controls whitespace, alignment, line breaking, and comment style
    when formatting ``.lark`` grammar files.
    """

    align_colons: AlignMethod = "trailing"
    """How to align the colon (``:``) separator between a rule name and its body.

    - ``"none"``: No alignment; colon placed directly after the rule name
      (``rule: ...``).
    - ``"trailing"`` *(default)*: Colons are right-padded so that they line up
      vertically across rules (``rule   : ...``).
    - ``"hanging"``: Colon placed immediately after the name and multi-line
      alternatives are indented (``rule: ...`` -> ``    | ...``).
    """

    indent_width: int = 4
    """Number of spaces used for each level of indentation.

    Applies when ``use_tab`` is ``False``. Default is ``4``.
    """

    use_tab: bool = False
    """If ``True``, use hard tab characters (``\\t``) for indentation instead of spaces.

    The effective tab size is controlled by ``tab_width``. Default is ``False``.
    """

    tab_width: int = 4
    """Number of spaces represented by a single tab character.

    Only relevant when ``use_tab`` is ``True``. Default is ``4``.
    """

    max_empty_lines_to_keep: int = 1
    """Maximum number of consecutive blank lines preserved between rules.

    Extra blank lines beyond this limit are collapsed. Default is ``1``.
    """

    min_empty_lines: int = 1
    """Minimum number of blank lines guaranteed between top-level definitions.

    If the source has fewer blank lines, extras are inserted. Default is ``1``.
    """

    column_limit: int = 80
    """Soft column limit used when deciding whether a rule can stay on one line.

    Rules whose formatted content would exceed ``(2/3) * column_limit``
    characters are expanded to multiple lines. Default is ``80``.
    """

    grouped_alignments: bool = False
    """If ``True``, colon alignment is calculated independently for each
    blank-line- or comment-separated group of same-type rules/tokens.

    When ``False`` *(default)*, all rules and tokens in the file share one
    global alignment column.
    """

    comment_style: CommentStyle = "//"
    """Output style for comments emitted by the formatter.

    - ``"//"`` *(default)*: C-style comments (e.g. ``// remark``).
    - ``"#"``: Python-style comments (e.g. ``# remark``).

    Both ``//`` and ``#`` comment styles are recognised on input regardless of
    this setting; this option only affects the output representation.
    """

    align_labels: bool = True
    """If ``True`` *(default)*, ``-> alias`` labels on expansion alternatives
    are vertically aligned.
    """

    align_first_tokens: bool = False
    """If ``True``, the first token after a ``|`` pipe is aligned to the column
    of the first token on the rule's opening line. Default is ``False``.
    """

    align_pipes_with_colon: bool = False
    """If ``True``, continuation ``|`` pipes in multi-line rules are aligned
    vertically with the rule's ``:`` colon instead of using ``indent_width``.

    Default is ``False``.
    """

    allow_short_rules_on_a_single_line: bool = False
    """If ``True``, simple rules without internal comments that fit within the
    column limit are collapsed to a single line. Default is ``False``.
    """

    single_line_overrules_hanging_colon: bool = False
    """If ``True``, a rule that fits on a single line is kept on one line even
    when ``align_colons`` is ``"hanging"``. Default is ``False``.
    """

    allow_short_blocks_on_a_single_line: bool = False
    """If ``True``, inline grouping blocks ``( ... )`` that fit within the
    column limit are collapsed to a single line. Default is ``False``.
    """

    align_trailing_comments: bool = True
    """If ``True`` *(default)*, trailing inline comments on consecutive lines
    are padded so they start at the same column.
    """

    lift_inline_comments: bool = True
    """If ``True`` *(default)*, trailing inline comments on a rule,
    alternative, or directive are promoted to a leading comment on the line
    immediately above.
    """

    group_imports: bool = True
    """If ``True`` *(default)*, ``%import`` directives are sorted alphabetically
    and grouped by import path, with relative imports placed first.
    """

    collapse_imports: bool = True
    """If ``True`` *(default)*, multiple comment-free, non-aliased ``%import``
    directives sharing the same path are merged into ``%import path (A, B)``.
    """

    group_ignores: bool = True
    """If ``True`` *(default)*, all ``%ignore`` directives are collected and
    emitted at the end of the file with no blank lines between them.
    """

    wrap_long_lines: bool = False
    """If ``True``, long sequences in ``expansion`` that exceed ``column_limit``
    are wrapped across lines using Lark backslash line continuations (``\\``).
    Default is ``False``.
    """

    reflow_comments: bool = False
    """If ``True``, consecutive standalone comment lines forming a paragraph
    are reflowed and wrapped to fit within ``column_limit``. Default is ``False``.
    """

    @classmethod
    def valid_keys(cls) -> frozenset[str]:
        """Return the set of valid configuration field names."""
        return frozenset(f.name for f in fields(cls))

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> FormatterConfig:
        """Create a ``FormatterConfig`` from a mapping, ignoring unknown keys."""
        allowed = cls.valid_keys()
        filtered = {k: v for k, v in data.items() if k in allowed}
        return cls(**filtered)

    @classmethod
    def from_toml(cls, path: Path) -> FormatterConfig:
        """Load ``FormatterConfig`` from a ``.lark-formatter.toml`` or ``pyproject.toml``."""
        with path.open("rb") as f:
            raw = toml.load(f)
        if path.name == "pyproject.toml":
            data = raw.get("tool", {}).get("lark", {}).get("format", {})
        else:
            data = raw
        if not isinstance(data, Mapping):
            return cls()
        return cls.from_dict(data)

    @classmethod
    def discover(cls, start_path: Path | None = None) -> FormatterConfig:
        """Discover and load configuration walking up from ``start_path`` (or cwd).

        Checks ``.lark-formatter.toml`` first, then ``[tool.lark.format]`` in
        ``pyproject.toml`` in each directory up to the filesystem root.
        """
        current = (start_path or Path.cwd()).resolve()
        if current.is_file():
            current = current.parent

        for directory in (current, *current.parents):
            lark_toml = directory / ".lark-formatter.toml"
            if lark_toml.is_file():
                return cls.from_toml(lark_toml)
            pyproject_toml = directory / "pyproject.toml"
            if pyproject_toml.is_file():
                with pyproject_toml.open("rb") as f:
                    raw = toml.load(f)
                section = raw.get("tool", {}).get("lark", {}).get("format")
                if isinstance(section, Mapping):
                    return cls.from_dict(section)

        return cls()

    def with_lsp_options(
        self,
        *,
        tab_size: int | None = None,
        insert_spaces: bool | None = None,
    ) -> FormatterConfig:
        """Return a copy of this config updated with LSP ``FormattingOptions``."""
        updates: dict[str, Any] = {}
        if tab_size is not None and tab_size > 0:
            updates["indent_width"] = tab_size
            updates["tab_width"] = tab_size
        if insert_spaces is not None:
            updates["use_tab"] = not insert_spaces
        return replace(self, **updates) if updates else self
