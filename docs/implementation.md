# Lark Parser Formatter — Implementation Plan

## Overview

This document describes the internal architecture of the formatter and provides
a detailed per-option implementation plan.

---

## Architecture

```mermaid
flowchart TD
    InputText["Source .lark text"] --> Parser["Cached LALR Parser<br/>grammars/lark4fmt.lark + CommentStash"]
    Parser -- "CST + normalized Comments" --> Attacher["CommentAttacher<br/>comments.py"]
    Attacher -- "CommentMap + TopItems" --> Planner["DirectivePlanner<br/>directives.py"]
    Planner -- "Ordered children list" --> Alignment["AlignmentManager<br/>alignment.py"]
    Alignment -- "colon_col & group_id maps" --> Visitor["LarkFormatterVisitor<br/>visitor.py"]
    Visitor -- "raw output string" --> PostProcess["api.py post-processing<br/>blank line cap + safe trailing ws"]
    PostProcess --> FormattedText["Formatted .lark text"]
```

---

## Component Responsibilities

### `api.py` — Python / LSP Integration API (`format_text`, `format_range`, `compute_range_edit`, `format_fragment`)

Public programmatic entry points backed by the cached LALR parser (`_get_parser()`) using
`grammars/lark4fmt.lark` and a `ContextVar` `CommentStash`. Wraps Lark parse errors in
`FormatterSyntaxError` and exposes:

- `format_text(source, config=None)` — Formats a complete `.lark` document.
- `compute_range_edit(source, start_line, end_line, config=None)` / `format_range(...)` — Computes or applies a minimal 1-based line-range edit aligned against the full active document (excluding `RawSourceBlock` items) without global directive reordering.
- `format_fragment(source, config=None, *, colon_column=None, preserve_directive_order=True, trailing_newline=False)` — Formats an isolated Lark snippet (for LSP hover cards, quick fixes, and refactorings), optionally overriding the `:` alignment column (`colon_column`) to match an enclosing file and stripping the trailing newline by default.

Post-processing (`_postprocess_output()`):

- Stashes `\x00LARK_RAW_START\x00...\x00LARK_RAW_END\x00` spans behind valid single-line Lark comment placeholders (`// __LARK_FMT_RAW_BLOCK_{i}__`) so suppressed `lark-fmt: off/on` blocks bypass blank-line collapsing and `rstrip()` while keeping `_get_parser().lex()` intact for multiline `REGEXP` detection
- Caps blank lines outside raw blocks at `max_empty_lines_to_keep`
- Strips trailing whitespace outside multiline `REGEXP` tokens and raw blocks
- Restores stashed raw blocks verbatim and ensures full-document output ends with a newline

### `grammars/lark4fmt.lark` — Dedicated Formatter Grammar

Replaces Lark's bundled `lark/grammars/lark.lark` (which omits `%extend`, `%override` on terminals,
and `?!` modifiers) with a self-contained LALR grammar aligned with `lark.load_grammar`.

By design, it is a minimal superset of `lark.load_grammar` in two places so the formatter never
rejects valid grammars and keeps the CST simple (semantic validation remains the responsibility of
`Lark` / `lark-language-server`):

- **`token_params` (`TOKEN{...}`):** Accepted alongside `rule_params` for uniform definition formatting, even though `lark.load_grammar` only permits template parameters on rules.
- **Unified `RULE` modifiers:** Modifiers (`!`, `?`, `!?`, `?!`) are lexed as part of `RULE` rather than a separate `RULE_MODIFIERS` prefix, which also allows them syntactically after `->` aliases.
- **CRLF line continuations:** `_BACKSLASH` matches `/\\[ ]*\r?\n/` to support both LF and CRLF continuations.

### `config.py` — `FormatterConfig`

Dataclass of all 20 options with Python defaults, plus `valid_keys()`,
`from_dict()`, `from_toml()`, `discover()`, and `with_lsp_options()`.

### `comments.py` — `CommentStash` & `CommentAttacher`

Collects comments from the lexer callback with normalized coordinates (`real_line = token.end_line`,
`is_inline`, `blank_lines_before`) and attaches them directly to CST nodes (`NodeComments` /
`AltComments`) or top-level `StandaloneCommentBlock`s before directive reordering:

- `strip_comment_prefix()` strips at most one leading `//` or `#` marker so bodies starting with `#` (e.g. `// #region`, `// #1`) are never double-stripped.
- `is_region_boundary_comment()` and `is_fmt_toggle_comment()` isolate `#region` / `#endregion` and `lark-fmt: off/on` lines into dedicated 1-comment `StandaloneCommentBlock`s that never merge with adjacent comments or bind to movable directives.
- `compute_suppressed_ranges()` and `_apply_suppressed_ranges()` clamp/expand top-level `lark-fmt: off/on` spans to whole CST statement boundaries and replace enclosed items with `RawSourceBlock(line, end_line, raw_text)`.
- `is_non_reflowable_comment_body()` identifies region markers and tool directives (`lark-lint:`, `lark-fmt:`, `noqa`, `-*- ... -*-`) so `reflow_comments` never merges them into neighboring prose paragraphs.

### `alignment.py` — `AlignmentManager`

Computes colon column positions.

- `calculate_colon_column(names)` → `int` (0 for `none` mode)
- `build_group_colon_cols(children)` → `dict[id(node) → col]`
  - Groups consecutive same-type (rule/token) nodes with no blank line
  - Returns per-node column assignment

### `directives.py` — `DirectivePlanner`

Reorders top-level grammar children within each `#region` / `#endregion` or `RawSourceBlock`-bounded segment (`_plan_segment()`):

- Partitions top-level items at `_is_segment_boundary()` markers (`StandaloneCommentBlock.is_region_boundary` and `RawSourceBlock`) so `%import` and `%ignore` directives never enter, escape, or cross over `#region` blocks or `lark-fmt: off` blocks
- Extracts all imported symbol names across both `import` and `multi_import` nodes via `_get_import_symbols()`
- Sorts `%import` nodes alphabetically by module path and symbol list with relative paths first
- Inserts `None` sentinels between path-groups
- Gathers `%ignore` at the end of each segment (when `group_ignores=True`)
- Optionally merges and deduplicates same-path `import` and `multi_import` nodes into `_SyntheticMultiImport` (normalizing single-symbol deduplicated multi-imports back to `%import path.SYMBOL`)

### `visitor.py` — `LarkFormatterVisitor`

Core formatter. Methods for each grammar node type.

Key entry points:

- `format(tree, ..., colon_column_override=None)` — builds alignment map over active `resolved_items` (excluding `RawSourceBlock` nodes from `_collect_rule_names`), optionally overrides `:` alignment column for `format_fragment()`, runs planner, and calls `_visit_ordered`
- `_visit_ordered(children)` — iterates ordered children, handles blank lines (using `_emit_optional_gap_newlines()` on inner `#region` / `#endregion` boundaries and wrapping `RawSourceBlock` text in raw sentinels for `_postprocess_output`)
- `_format_definition(tree)` — formats a `rule` or `token` node
- `expansions(tree)` — formats the alternatives of a rule
- `expansion(tree)` — formats a single alternative
- `multi_import(tree)` / `_format_synthetic_multi_import()` / `__default__` for `import` — formats `%import`
- `ignore(tree)` — formats `%ignore`
- `_emit_leading_comments()` — strips comment prefixes once (`strip_comment_prefix`) and renders via `_emit_clean_comment_body()`, breaking paragraphs on region/tool directives when `reflow_comments=True`

---

## Data Flow: Blank Lines Between Rules

```mermaid
sequenceDiagram
    participant VO as _visit_ordered
    participant FD as _format_definition
    participant EN as _enforce_min_empty_lines

    VO->>VO: compute source_gap = node_start - prev_end_line - 1
    VO->>VO: gap = min(source_gap, max_empty_lines_to_keep)
    VO->>VO: desired = max(min_empty_lines, gap)
    VO->>VO: write newlines
    VO->>VO: _skip_enforce = True
    VO->>FD: visit(child)
    FD->>EN: _enforce_min_empty_lines()
    EN->>EN: returns early skip_enforce=True
```

**Key invariant:** `_visit_ordered` is the single owner of blank-line logic for
rule/token nodes. `_format_definition` defers to it via `_skip_enforce`.

---

## Bug Analysis

### Bug 1: `grouped_alignments` and `lift_inline_comments` from TOML Ignored

**Root cause:**

`cli.py` maintained a `valid_keys` allowlist of only 12 of the 19
`FormatterConfig` fields. When loading from a TOML file, 7 keys were silently
discarded:

- `grouped_alignments`
- `lift_inline_comments`
- `column_limit`
- `align_trailing_comments`
- `group_imports`
- `collapse_imports`
- `group_ignores`

**Fix:** All fields are now derived dynamically via `FormatterConfig.valid_keys()` (using `dataclasses.fields`).

### Bug 2: `lift_inline_comments=false` Consumed Comment on Wrong Pipe

**Root cause:**

When all alternatives of a rule appear on a single source line (e.g.
`NOUN: "a" | "b" | "c" // comment`), the pipe `|` tokens share the same
source line number as the trailing comment. The old code called
`handle_inline_comment(prev_line)` on each pipe encountered, so the comment
was consumed and emitted after the **first** alternative instead of the last.

**Fix:**

Removed the per-pipe `handle_inline_comment(prev_line)` call from
`expansions()`. The trailing comment is now emitted exclusively in
`_format_definition` AFTER all alternatives are written, removing the
`end_line != line` guard so single-source-line rules always attempt to
emit their trailing comment.

---

## Correct Behaviour for Reported Config

```toml
align_colons = "trailing"
indent_width = 4
allow_short_rules_on_a_single_line = false
align_first_tokens = false
grouped_alignments = true
lift_inline_comments = false
```

Expected output for `fruitflies.test.lark`:

```lark
// Shows how Lark deals with ambiguity
start : sentence

sentence : noun verb noun   -> simple
    | noun verb "like" noun -> comparative

noun : adj? NOUN

verb : VERB

adj  : ADJ

NOUN : "flies"
    | "bananas"
    | "fruit"  // sample comment at the end of line

VERB : "like"
    | "flies"  // sample comment at the end of line

ADJ  : "fruit"

%import common.WS  // another sample comment

%ignore WS
```

**Key observations:**

- `noun`, `verb`, `adj` get blank lines because `min_empty_lines` defaults to 1.
  To remove blank lines between adjacent source rules, also set `min_empty_lines = 0`.
- `grouped_alignments = true` controls only alignment scope, not spacing.
- `lift_inline_comments = false` keeps all comments inline (not lifted).

---

## Per-Option Implementation Details

### `align_colons`

**Implemented in:** `alignment.py → calculate_colon_column()`, `visitor.py → _format_definition()`

```mermaid
flowchart LR
    A[align_colons] -->|none| B["returns 0<br/>write 'name: '"]
    A -->|trailing| C["returns max_name_len+1<br/>write 'name' + padding + ': '"]
    A -->|hanging| D["single-line: write 'name: '<br/>multi-line: write 'name: ' then indent"]
```

### `indent_width` / `use_tab` / `tab_width`

**Implemented in:** `visitor.py → write_indent()`

### `max_empty_lines_to_keep` / `min_empty_lines`

**Implemented in:** `visitor.py → _visit_ordered()`, `api.py → format_text()`

Two-layer system:

1. `_visit_ordered` computes desired gaps and writes them
1. `api.py` applies a post-processing regex cap at `max_empty_lines_to_keep`

> Rule: `min_empty_lines ≤ max_empty_lines_to_keep` for consistent results.

### `grouped_alignments`

**Implemented in:** `alignment.py → build_group_colon_cols()`

When `True`, consecutive same-type nodes with no source blank line form one
group. When `False`, all nodes form one global group.

> This option does **not** control blank lines between rules.

### `column_limit`

**Implemented in:** `visitor.py → _check_single_line()`

Dry-run visitor measures formatted length. If it exceeds `(2/3) × column_limit`,
`is_single_line = False`.

### `comment_style`

**Implemented in:** `visitor.py → _emit_comment_text()`

All comment prefixes (`//` or `#`) are rewritten to match `config.comment_style`.

### `align_labels`

**Implemented in:** `visitor.py → _calculate_max_label_column()`, `expansions()`

Dry-run measures `->` position across all alternatives. Max column stored in
`self.current_label_col`. Each `expansion()` pads before `->` to that column.

### `align_first_tokens`

**Implemented in:** `visitor.py → expansions()`

`self.target_first_token_col` is set to column of first token on opening line.
Each `expansion()` pads `|` so subsequent token aligns to that column.

### `allow_short_rules_on_a_single_line`

**Implemented in:** `visitor.py → _format_definition()` via `_check_single_line()`

### `single_line_overrules_hanging_colon`

**Implemented in:** `visitor.py → _format_definition()`

When `align_colons="hanging"` and this is `False`, `_check_single_line()` is
skipped entirely.

### `allow_short_blocks_on_a_single_line`

**Implemented in:** `visitor.py → expansions()` for `(...)` sub-expressions

### `align_trailing_comments`

**Implemented in:** `visitor.py → handle_inline_comment()`

### `lift_inline_comments`

**Implemented in:** `visitor.py → _lift_or_inline_comment()`, called from:

- `_format_definition()` — for the rule header line
- `expansions()` — for each `| alternative` line
- `multi_import()` / `__default__` import — for `%import` lines
- `ignore()` — for `%ignore` lines

When `False`, `handle_inline_comment(line)` is called after writing the line
(keeps comment at end of line). When `True`, `_lift_or_inline_comment(line)` is
called BEFORE writing (emits comment as a leading block comment).

### `group_imports`

**Implemented in:** `directives.py → DirectivePlanner.plan()`, `_plan_segment()`, `_order_imports()`

Top-level items are partitioned at `#region` / `#endregion` boundaries. Within each segment, imports are sorted by `_import_sort_key()`. `_insert_group_separators()` inserts `None` sentinels between different path groups.

### `collapse_imports`

**Implemented in:** `directives.py → DirectivePlanner._collapse()`, `visitor.py → _format_synthetic_multi_import()`

Same-path non-aliased, comment-free `import` and `multi_import` nodes have all their symbols extracted via `_get_import_symbols()`, deduplicated, sorted case-insensitively with deterministic tie-breaking, and emitted via `_SyntheticMultiImport` (rendering `%import path (A, B, ...)` for 2+ symbols or `%import path.A` when deduplicated down to 1 symbol).

### `group_ignores`

**Implemented in:** `directives.py → DirectivePlanner._plan_segment()`

All `ignore` Tree nodes within each region-bounded segment are separated from `other_nodes` and appended at the end of that segment.

### `reflow_comments`

**Implemented in:** `visitor.py → _emit_leading_comments()`, `comments.py → strip_comment_prefix()`, `is_non_reflowable_comment_body()`

Comment prefixes are stripped once before paragraph assembly and re-rendered via `_emit_clean_comment_body()`. Separators, lists, `#region` / `#endregion` markers, and magic/tool directives flush the active paragraph and emit on standalone lines.
