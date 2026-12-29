# Configuration Reference

> All options correspond to fields in `FormatterConfig` (dataclass in
> `src/lark_parser_formatter/config.py`).
> They can be set in a TOML config file (`--config path/to/config.toml`).

---

## Table of Contents

| Option | Default | Type |
|--------|---------|------|
| [indent_width](#indent_width) | `4` | `int` |
| [use_tab](#use_tab) | `false` | `bool` |
| [tab_width](#tab_width) | `4` | `int` |
| [align_colons](#align_colons) | `"trailing"` | `"none" \| "trailing" \| "hanging"` |
| [max_empty_lines_to_keep](#max_empty_lines_to_keep) | `1` | `int` |
| [min_empty_lines](#min_empty_lines) | `1` | `int` |
| [column_limit](#column_limit) | `80` | `int` |
| [grouped_alignments](#grouped_alignments) | `false` | `bool` |
| [comment_style](#comment_style) | `"//"` | `"//" \| "#"` |
| [align_labels](#align_labels) | `true` | `bool` |
| [align_first_tokens](#align_first_tokens) | `false` | `bool` |
| [align_pipes_with_colon](#align_pipes_with_colon) | `false` | `bool` |
| [allow_short_rules_on_a_single_line](#allow_short_rules_on_a_single_line) | `false` | `bool` |
| [single_line_overrules_hanging_colon](#single_line_overrules_hanging_colon) | `false` | `bool` |
| [allow_short_blocks_on_a_single_line](#allow_short_blocks_on_a_single_line) | `false` | `bool` |
| [align_trailing_comments](#align_trailing_comments) | `true` | `bool` |
| [lift_inline_comments](#lift_inline_comments) | `true` | `bool` |
| [group_imports](#group_imports) | `true` | `bool` |
| [collapse_imports](#collapse_imports) | `true` | `bool` |
| [group_ignores](#group_ignores) | `true` | `bool` |
| [wrap_long_lines](#wrap_long_lines) | `false` | `bool` |
| [reflow_comments](#reflow_comments) | `false` | `bool` |

---

## align_colons

Controls how the `:` separator between a rule name and its body is positioned.

**Values:**

| Value | Behaviour |
|-------|-----------|
| `"none"` | Colon placed directly after the name with no padding |
| `"trailing"` *(default)* | Colons right-padded so they align across rules in the file |
| `"hanging"` | Colon placed immediately after name on first line; continuation lines are indented |

**Examples:**

`"none"`:

```lark
// Input
start: sentence
long_rule_name: a b c
tiny: x

// Output (none)
start: sentence
long_rule_name: a b c
tiny: x
```

`"trailing"` (default):

```lark
// Output (trailing)
start          : sentence
long_rule_name : a b c
tiny           : x
```

`"hanging"`:

```lark
// Input — multi-alternative rule
sentence: noun verb noun -> simple
    | noun verb "like" noun -> comparative

// Output (hanging)
sentence: noun verb noun -> simple
    | noun verb "like" noun -> comparative
```

> **Note:** Unlike ANTLR4, Lark syntax does not permit placing `:` on a new line without `\` continuation or altering rule semantics, so `"hanging"` keeps `:` on the header line and expands multi-line alternatives.
>
> When `allow_short_rules_on_a_single_line=true` and a rule fits on
> one line, hanging mode still collapses it to a single line (colon right after
> name) unless `single_line_overrules_hanging_colon=false`.

---

## indent_width

Number of spaces used for each level of indentation. Only applies when `use_tab=false`.

**Default:** `4`

**Examples:**

```lark
// indent_width = 2
rule: "a"
  | "b"
  | "c"

// indent_width = 4 (default)
rule: "a"
    | "b"
    | "c"

// indent_width = 8
rule: "a"
        | "b"
        | "c"
```

---

## use_tab

When `true`, uses hard tab characters (`\t`) for indentation instead of spaces.
The visual width of a tab is controlled by `tab_width`.

**Default:** `false`

**Examples:**

```lark
// use_tab = false (default, indent_width = 4)
rule: "a"
    | "b"

// use_tab = true
rule: "a"
    | "b"
```

---

## tab_width

Number of spaces a tab character represents visually. Only relevant when
`use_tab = true`. Affects column width calculations for colon alignment and
column_limit checks.

**Default:** `4`

---

## max_empty_lines_to_keep

Maximum number of consecutive blank lines preserved between rules when the
source has more blank lines than this limit.

**Default:** `1`

> Source blank lines **above** this threshold are collapsed to `max_empty_lines_to_keep`.
> Setting `0` removes all blank lines between rules.

**Examples:**

```lark
// Source
rule1: "a"



rule2: "b"

// max_empty_lines_to_keep = 1 (default) → collapses to 1
rule1 : "a"

rule2 : "b"

// max_empty_lines_to_keep = 2 → preserves up to 2
rule1 : "a"


rule2 : "b"

// max_empty_lines_to_keep = 0, min_empty_lines = 0 → no blanks
rule1 : "a"
rule2 : "b"
```

---

## min_empty_lines

Minimum number of blank lines guaranteed between top-level rule definitions.
Extra lines are inserted if the source has fewer.

**Default:** `1`

> When `min_empty_lines = 0`, consecutive rules may appear with no blank line
> between them if the source had them adjacent.
>
> When setting `min_empty_lines > max_empty_lines_to_keep`, set both to the same
> value consistently (e.g. `min_empty_lines = 2, max_empty_lines_to_keep = 2`).

**Examples:**

```lark
// Source (adjacent rules)
rule1: "a"
rule2: "b"

// min_empty_lines = 0 → preserved as-is
rule1 : "a"
rule2 : "b"

// min_empty_lines = 1 (default) → blank line inserted
rule1 : "a"

rule2 : "b"

// min_empty_lines = 2, max_empty_lines_to_keep = 2 → two blanks
rule1 : "a"


rule2 : "b"
```

---

## column_limit

Soft column limit used to decide whether a rule fits on a single line.

Rules whose formatted content would exceed `(2/3) × column_limit` characters
are expanded to multiple lines. Rules that fit are kept on one line when
`allow_short_rules_on_a_single_line = true`.

**Default:** `80`

**Examples:**

```lark
// column_limit = 200 → rule fits → collapsed
rule : "aaaaaaaaaa" | "bbbbbbbbbb" | "cccccccccc"

// column_limit = 20 → rule too long → expanded
rule : "aaaaaaaaaa"
    | "bbbbbbbbbb"
    | "cccccccccc"
```

---

## grouped_alignments

Controls the scope of colon alignment grouping.

**Default:** `false`

| Value | Behaviour |
|-------|-----------|
| `true` | Rules separated by a blank line (or a type change between rules/tokens) form independent alignment groups. Colons align within each group. |
| `false` | All rules and terminals in the file form one global alignment group. All colons align to the same column. |

**Examples:**

```lark
// Source
short: "a"
long_rule: "b"

TERMINAL: /x/
LONG_TERMINAL: /y/

// grouped_alignments = false (default)
short     : "a"      // ← aligned to 'long_rule' within group 1
long_rule : "b"

TERMINAL      : /x/  // ← aligned to 'LONG_TERMINAL' within group 2
LONG_TERMINAL : /y/

// grouped_alignments = true
short         : "a"  // ← all aligned to longest name ('LONG_TERMINAL')
long_rule     : "b"
TERMINAL      : /x/
LONG_TERMINAL : /y/
```

> **Important:** `grouped_alignments` only controls the *scope* of alignment
> across groups. It does not control whether blank lines appear between rules.
> Use `min_empty_lines` and `max_empty_lines_to_keep` for that.

---

## comment_style

Output style for comments emitted by the formatter.

**Default:** `"//"`

Both `//` and `#` are accepted on *input* regardless of this setting; the
formatter normalises them all to the configured output style.

**Values:**

| Value | Output style |
|-------|--------------|
| `"//"` *(default)* | `// comment text` |
| `"#"` | `# comment text` |

**Examples:**

```lark
// Input (mixed styles)
rule: "a" // c-style comment
other: "b" # python-style comment

// comment_style = "//"
rule  : "a"   // c-style comment
other : "b"   // python-style comment

// comment_style = "#"
rule  : "a"   # c-style comment
other : "b"   # python-style comment
```

---

## align_labels

When `true`, `-> alias` labels on expansion alternatives are padded so that
all `->` arrows within a rule start at the same column.

**Default:** `false`

**Examples:**

```lark
// align_labels = true (default)
sentence : noun verb noun          -> simple
    | noun verb "like" noun -> comparative

// align_labels = false
sentence : noun verb noun -> simple
    | noun verb "like" noun -> comparative
```

---

## align_first_tokens

When `true`, the first token after each `|` pipe is aligned to the column of
the first token on the rule's opening line, creating a visual grid.

**Default:** `false`

**Examples:**

```lark
// align_first_tokens = false (default)
rule : "a"
    | "bb"
    | "ccc"

// align_first_tokens = true
rule :   "a"
    |    "bb"
    |    "ccc"
```

---

## align_pipes_with_colon

When `true`, continuation `|` pipes in multi-line rules are aligned vertically
with the rule's `:` colon instead of using `indent_width`.

Multi-line delimited blocks (`( ... )` and `[ ... ]`) indent their internal
`|` pipes by `+indent_width` per nesting level relative to the enclosing `:` /
`|` column.

**Default:** `false`

**Examples:**

```lark
// align_pipes_with_colon = false (default)
statement : "%ignore" expansions
    | "%import" import_path

// align_pipes_with_colon = true
statement : "%ignore" expansions
          | "%import" import_path
```

---

## allow_short_rules_on_a_single_line

When `true`, simple rules that fit within `(2/3) × column_limit` characters
are collapsed to a single line.
When `false`, each alternative is always on its own line.

**Default:** `false`

**Examples:**

```lark
// Input
rule: "a" | "b" | "c"

// allow_short_rules_on_a_single_line = true
rule : "a" | "b" | "c"

// allow_short_rules_on_a_single_line = false
rule : "a"
    | "b"
    | "c"
```

---

## single_line_overrules_hanging_colon

When `true` (default), a rule that fits on a single line is collapsed even
when `align_colons = "hanging"` is set.
When `false`, `hanging` rules are always expanded to multiple lines regardless
of length.

**Default:** `false`

**Examples:**

```lark
// Input
short: "a" | "b"

// align_colons = "hanging", single_line_overrules_hanging_colon = true
short: "a" | "b"    ← fits → stays on one line

// align_colons = "hanging", single_line_overrules_hanging_colon = false
short: "a"
    | "b"            ← always expanded
```

---

## allow_short_blocks_on_a_single_line

When `true`, inline grouping blocks `( ... )` and `[ ... ]` that fit within
the full `column_limit` (including the closing delimiter `)` or `]`) are
collapsed to a single line. This differs from
`allow_short_rules_on_a_single_line`, which uses `(2/3) × column_limit`.
When `false`, grouped alternatives are always expanded, with internal `|`
pipes indented by `+indent_width` per nesting level (relative to `:` when
`align_pipes_with_colon = true`).

**Default:** `false`

**Examples:**

```lark
// Input
rule: "x" ("a" | "b") "y"

// allow_short_blocks_on_a_single_line = true
rule : "x" ("a" | "b") "y"

// allow_short_blocks_on_a_single_line = false
rule : "x" ("a"
        | "b") "y"
```

---

## align_trailing_comments

When `true`, trailing inline comments on consecutive lines are padded so that
all `//` (or `#`) markers start at the same column (similar to clang-format's
`AlignTrailingComments`).

**Default:** `true`

> Requires `lift_inline_comments = false` to have any visible effect.

**Examples:**

```lark
// Input
rule1: "a"   // first
rule2: "bbb" // second

// align_trailing_comments = false
rule1 : "a"  // first
rule2 : "bbb"  // second

// align_trailing_comments = true (default)
rule1 : "a"    // first
rule2 : "bbb"  // second
               // ↑ same column
```

---

## lift_inline_comments

When `true` (default), trailing inline comments on a rule or alternative are
**promoted to a leading block comment** on the line immediately above the rule
or alternative.

When `false`, comments stay at the end of the line they were written on.

**Default:** `true`

**Examples:**

```lark
// Input
NOUN: "flies" | "bananas" // end of rule comment
VERB: "like"
    | "flies"  // end of alternative comment
%import common.WS // ws comment

// lift_inline_comments = true (default)
// end of rule comment
NOUN : "flies"
    | "bananas"
VERB : "like"
    // end of alternative comment
    | "flies"
// ws comment
%import common.WS

// lift_inline_comments = false
NOUN : "flies" | "bananas" // end of rule comment
VERB : "like"
    | "flies"  // end of alternative comment
%import common.WS // ws comment
```

> **Note:** When a rule is collapsed to a single line (`allow_short_rules_on_a_single_line = true`),
> the trailing comment always stays inline regardless of this setting, since there
> is no "line above" to promote it to.

---

## group_imports

When `true`, `%import` directives are sorted alphabetically by their full path
and grouped by path prefix, with relative imports (starting with `.`) placed
first. A blank line is inserted between groups.

When `false`, imports are emitted in their original source order.

**Default:** `true`

**Examples:**

```lark
// Input
%import units.WS_INLINE
%import common.CNAME -> NAME
%import units.NUMBER

// group_imports = true (default)
%import common.CNAME -> NAME   ← common group (blank line before units group)

%import units.NUMBER           ← units group (no blank between same-path imports)
%import units.WS_INLINE

// group_imports = false
%import units.WS_INLINE
%import common.CNAME -> NAME
%import units.NUMBER
```

> **Note:** Relative imports (`.relative.path.SYMBOL`) are placed before all
> absolute imports when `group_imports = true`.
>
> When `#region` / `#endregion` markers are present, imports are sorted and grouped
> independently within each region-bounded section so directives never cross region boundaries.

---

## collapse_imports

When `true`, multiple `%import` and multi-import (`%import path (A, B)`) directives
sharing the same path are merged, sorted, and deduplicated into a single statement.
If deduplication reduces a multi-import down to a single symbol (e.g. `%import common (WS, WS)`),
it is normalized to `%import common.WS`.

Imports that carry a `-> alias` or attached comments are **never** collapsed so aliases and comment associations are preserved.

**Default:** `true`

**Examples:**

```lark
// Input (mixing multi-import, single import, and duplicates)
%import common (WS, NUMBER)
%import common.CNAME
%import common (WS)

// collapse_imports = false
%import common.CNAME
%import common (WS)
%import common (WS, NUMBER)

// collapse_imports = true (default)
%import common (CNAME, NUMBER, WS)

// Single-symbol multi-import deduplication
// Input:  %import common (WS, WS)
// Output: %import common.WS

// Aliased import stays separate even with collapse_imports = true
%import common.CNAME -> NAME   ← kept as-is
%import common (NUMBER, WS)    ← others collapsed
```

---

## group_ignores

When `true`, all `%ignore` directives are collected and emitted at the **end**
of the file (or at the end of their enclosing `#region ... #endregion` block)
with no blank lines between them, regardless of where they appear in that section.

When `false`, `%ignore` directives remain in their original source order.

**Default:** `true`

**Examples:**

```lark
// Input
%ignore WS
rule: "a"
%ignore NL

// group_ignores = true (default) → all %ignore at end, no blanks between
rule : "a"

%ignore WS
%ignore NL

// group_ignores = false → original order preserved
%ignore WS

rule : "a"

%ignore NL
```

---

## wrap_long_lines

When `true`, long sequences inside a single expansion that exceed `column_limit`
are wrapped across lines using Lark's explicit backslash line continuation
(`\`).

**Default:** `false`

**Examples:**

```lark
// wrap_long_lines = true, column_limit = 40, align_colons = "none"
start: "alpha" "beta" "gamma" "delta" \
       "epsilon" "zeta" "eta" "theta"
```

---

## reflow_comments

When `true`, consecutive standalone comment lines forming a paragraph are
joined and wrapped to fit within `column_limit`. Visual separators (`---`, `===`), list items (`-`, `*`,
`1.`), editor folding markers (`#region`, `#endregion`), and tool directives (`lark-lint:`,
`noqa`, `-*- ... -*-`) are preserved on their own lines as paragraph breaks. Leading `#` characters inside `//` comments (such as `// #region` or `// #1`) are preserved without double-stripping.

**Default:** `false`

**Examples:**

```lark
// reflow_comments = true, column_limit = 45
// This is a very long leading comment
// that explains the grammar rule in great
// detail.
start : "a"
```

---

## Editor Regions (`#region` / `#endregion`)

Editor folding comments (`// #region ...` / `// #endregion` and `# region ...` / `# endregion`) act as explicit top-level boundaries:

1. **Directive Confinement**: `%import` and `%ignore` grouping/collapsing operate independently inside each `#region ... #endregion` block rather than moving directives out of their region.
2. **Inner Boundary Spacing**: Outside a region, `min_empty_lines` and `max_empty_lines_to_keep` apply normally. Immediately after `#region` and immediately before `#endregion`, `min_empty_lines` is **not** forced: adjacent inner lines remain compact, while explicit blank lines left by the author are preserved (up to `max_empty_lines_to_keep`).

**Examples:**

```lark
// Compact inner boundaries are kept compact:
start     : NUMBER WS

// #region Imports
%import common (NUMBER, WS)
// #endregion

// #region Ignores
%ignore WS
// #endregion

tail_rule : "x"
```

```lark
// Explicit blank lines on inner boundaries are also preserved:
// #region Imports

%import common (NUMBER, WS)

// #endregion
```

---

## Format Suppression (`lark-fmt: off` / `lark-fmt: on`)

Top-level standalone comments matching `// lark-fmt: off` / `// lark-fmt: on` or `# lark-fmt: off` / `# lark-fmt: on` (as well as the `lark-formatter: off` / `on` alias, case-insensitive) disable formatting across the enclosed lines:

1. **Verbatim Output**: Every line from `lark-fmt: off` through `lark-fmt: on` (inclusive) — or through EOF when unclosed — is emitted byte-for-byte, preserving custom alignment, `#` vs `//` comment prefixes, `%import` / `%ignore` ordering, and consecutive blank lines even when exceeding `max_empty_lines_to_keep`.
2. **Alignment & Range Isolation**: Rules inside a suppressed block are excluded from global and grouped `:` column calculations so long suppressed rule names never push surrounding formatted rules rightward. `format_range()` and `compute_range_edit()` likewise preserve suppressed blocks untouched.

**Examples:**

```lark
short : "a"
other : "b"

// lark-fmt: off
very_long_hand_aligned_matrix_rule:   "x"   |   "y"   # keep hash comment



%import units.Z
%import common.A
// lark-fmt: on

tail  : "c"
```
