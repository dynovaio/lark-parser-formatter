"""Configuration structures for Lark Formatter."""

from dataclasses import dataclass
from typing import Literal

AlignMethod = Literal["none", "trailing", "hanging"]
CommentStyle = Literal["//", "#"]


@dataclass
class FormatterConfig:
    """Configuration for the Lark grammar formatter.

    Controls whitespace, alignment, line breaking, and comment style
    when formatting `.lark` grammar files.
    """

    align_colons: AlignMethod = "trailing"
    """How to align the colon (`:`) separator between a rule name and its body.

    - `"none"`: No alignment; colon placed directly after the rule name
        (`rule: ...`).
    - `"trailing"` *(default)*: Colons are right-padded so that they all line
        up vertically across rules in the same file (`rule   : ...`).
    - `"hanging"`: Colon placed immediately after the name, continuation
        lines are indented (`rule: ...`  →  `    | ...`).
    """

    indent_width: int = 4
    """Number of spaces used for each level of indentation.

    Applies when `use_tab` is `False`.  Default is `4`.
    """

    use_tab: bool = False
    """If `True`, use hard tab characters (`\t`) for indentation instead
    of spaces.

    The effective tab size is controlled by `tab_width`.  Default is
    `False`.
    """

    tab_width: int = 4
    """Number of spaces represented by a single tab character.

    Only relevant when `use_tab` is `True`.  Default is `4`.
    """

    max_empty_lines_to_keep: int = 1
    """Maximum number of consecutive blank lines that will be preserved between
    rules.

    Extra blank lines beyond this limit are collapsed.  Default is `1`.
    """

    min_empty_lines: int = 1
    """Minimum number of blank lines guaranteed between top-level rule
    definitions.

    If the source has fewer blank lines, extras are inserted.  Default is `1`.
    """

    column_limit: int = 80
    """Soft column limit used when deciding whether a rule can stay on one line.

    Rules whose formatted content would exceed `(2/3) * column_limit`
    characters are expanded to multiple lines.  Default is `80`.
    """

    grouped_alignments: bool = False
    """If `True` (default), colon alignment is calculated independently for each
    blank-line-separated group of rules.

    When `False`, all rules in the entire file are treated as one alignment group
    and colons are aligned to the same global column.  Default is `True`.
    """

    comment_style: CommentStyle = "//"
    """Output style for comments rewritten by the formatter.

    - `"//"` *(default)*: C-style comments (e.g. `// remark`).
    - `"#"`: Python-style comments (e.g. `# remark`).

    Both `//` and `#` comment styles are recognised on *input* regardless of this
    setting; this option only affects the *output* representation.
    """

    align_labels: bool = True
    """If `True`, `-> alias` labels on expansion alternatives are vertically
    aligned.

    The `->` arrow is padded so that all aliases in a rule start at the same
    column.

    Default is `True`.
    """

    align_first_tokens: bool = False
    """If `True`, the first token after a `|` pipe is aligned to the column of
    the first token on the rule's opening line.

    This produces a visual "grid" effect across alternatives.  Default is
    `False`.
    """

    allow_short_rules_on_a_single_line: bool = False
    """If `True`, simple rules that fit within the column limit are collapsed
    to a single line (e.g. `rule : "A" | "B"`).

    Set to `False` to always expand each alternative onto its own line.
    Default is `True`.
    """

    single_line_overrules_hanging_colon: bool = False
    """If `True`, a rule that fits on a single line will be kept on one line
    even when `align_colons` is set to `"hanging"`.

    When `False`, hanging-colon rules are always expanded regardless of length.
    Default is `True`.
    """

    allow_short_blocks_on_a_single_line: bool = False
    """If `True`, inline grouping blocks `( ... )` that fit within the column
    limit are collapsed to a single line.

    Set to `False` to always expand grouped alternatives.  Default is `True`.
    """

    align_trailing_comments: bool = True
    """If `True`, trailing inline comments are padded so that they start at the
    same column across consecutive lines (similar to `align_trailing_comments`
    in clang-format).

    Default is `False`.
    """

    lift_inline_comments: bool = True
    """If `True`, trailing inline comments on a rule or alternative are promoted
    to a leading block comment on the line immediately above the rule or
    alternative.

    For example, `NOUN: "a" | "b" // remark` becomes::

        // remark
        NOUN : "a"
            | "b"

    And `| "flies"  // remark` placed between alternatives becomes::

        // remark
        | "flies"

    When `False` (legacy behaviour), comments are kept at the end of the line
    they were written on.  Default is `True`.
    """

    group_imports: bool = True
    """If `True`, `%import` directives are sorted alphabetically and grouped by
    their import path, with relative imports (starting with `.`) placed first.

    A blank line is inserted between each path group.  Default is `True`.
    """

    collapse_imports: bool = True
    """If `True`, multiple `%import` directives sharing the same path are merged
    into a single multi-import statement::

        %import path(A, B, C)

    Imports that carry a `-> alias` are never collapsed because aliases cannot
    be expressed in the multi-import form.  Default is `False`.
    """

    group_ignores: bool = True
    """If `True`, all `%ignore` directives are collected and emitted at the end
    of the file with no blank lines between them.

    Default is `True`.
    """
