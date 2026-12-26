[![Community-Project][repository:banner]][dynova:homepage]

[![PyPI - Supported versions][pypi:badge:python]][pypi:package]
[![PyPI - Package version][pypi:badge:version]][pypi:package]
[![PyPI - Downloads][pypi:badge:downloads]][pypi:package]
[![PyPI - License][pypi:badge:license]][pypi:package]

[![Codacy Grade Badge][codacy:grade]][codacy:dashboard]
[![Codacy Coverage Badge][codacy:coverage]][codacy:dashboard]
[![GitLab Pipeline Status][repository:pipeline]][repository:commits]

# Lark Parser Formatter

**Code formatter for Lark grammar files.**

A robust, CST-based code formatter for [Lark](https://github.com/lark-parser/lark) grammar files (`.lark`), designed to bring structural parity and clean visual layouts to your parser definitions.

## ✨ Features

- **CST-First Strategy**: Uses Lark's Concrete Syntax Tree (`keep_all_tokens=True`) to re-emit grammars without losing structural punctuation (`|`, `:`, `()`).
- **Comment Retention**: Identifies and heuristically re-attaches inline, trailing, and leading comments to grammar rules using lexer callbacks.
- **Colon Alignment**: Automatically calculates and applies padding for rule colons (`:`) up to the maximum rule identifier length to keep expansions perfectly aligned.
- **Syntactic Equivalence**: Formatted output is fully compatible with Lark. Parsing the formatted output yields the exact same logical AST as the original unformatted design.
- **Idempotency**: Formatting a file multiple times will cause no continuous drift in layout or newlines.

## 📦 Installation

Using `uv` (recommended) or `pip`:

```bash
uv pip install lark-parser-formatter
```

## 💻 CLI Usage

The package exposes the `lark-format` command-line utility.

### 📝 Basic Formatting

By default, the formatted result is printed to standard output:

```bash
lark-format path/to/grammar.lark
```

### ✏️ Modifying Files In-place

To overwrite the file directly:

```bash
lark-format -i path/to/grammar.lark
lark-format --inplace path/to/grammar.lark
```

### ✅ Checking for CI Pipelines

Return an exit code of `1` if the file does not match the chosen formatting standard:

```bash
lark-format --check path/to/grammar.lark
```

### 🔍 Viewing Diffs

View a unified diff of the required changes:

```bash
lark-format --diff path/to/grammar.lark
```

### 📥 Reading from Standard Input (`-`)

Use `-` to read from `stdin` and write formatted output to `stdout` (compatible with `--check`, `--diff`, and `--config`, but cannot be combined with `-i`/`--inplace`):

```bash
cat path/to/grammar.lark | lark-format -
lark-format --diff - < path/to/grammar.lark
```

### ⚙️ Configuration

`lark-format` can be customized using a TOML configuration file. The CLI resolves configuration applying the following order of precedence:

1. **Explicit Config File:** Passed via the `--config` flag (`lark-format --config my-config.toml ...`).
2. **Local Config File:** A file named `.lark-formatter.toml` located in the current working directory.
3. **Project Config File:** The `[tool.lark.format]` table inside your project's `pyproject.toml` file.

#### Supported Options

All options below can be set in any of the three supported TOML sources.

---

##### Whitespace & Tabs

| Option | Type | Default | Description |
|---|---|---|---|
| `indent_width` | `int` | `4` | Number of spaces per indentation level (when `use_tab` is `false`). |
| `use_tab` | `bool` | `false` | Use hard tab characters (`\t`) instead of spaces. |
| `tab_width` | `int` | `4` | Number of spaces a tab represents. Only relevant when `use_tab` is `true`. |
| `max_empty_lines_to_keep` | `int` | `1` | Maximum consecutive blank lines preserved between rules. Extra lines are collapsed. |
| `min_empty_lines` | `int` | `1` | Minimum blank lines guaranteed between rule definitions. Missing lines are inserted. |

---

##### Alignment & Grouping

| Option | Type | Default | Description |
|---|---|---|---|
| `align_colons` | `string` | `"trailing"` | How to position the `:` between a rule name and its body. One of `"none"`, `"trailing"`, or `"hanging"` (see below). |
| `grouped_alignments` | `bool` | `false` | Calculate colon alignment independently per blank-line- and comment-separated group of same-type rules/tokens. When `false`, all rules and tokens share one global column. |
| `align_labels` | `bool` | `true` | Vertically align `-> alias` labels across the alternatives of a rule. |
| `align_first_tokens` | `bool` | `false` | Align the first token after each `\|` to the same column as the first token on the opening line, producing a visual grid. |
| `align_pipes_with_colon` | `bool` | `false` | Align continuation `\|` pipes vertically with the rule's `:` colon instead of using `indent_width`. |
| `align_trailing_comments` | `bool` | `true` | Pad trailing inline comments so they start at the same column across consecutive lines. |
| `single_line_overrules_hanging_colon` | `bool` | `false` | Keep a rule on one line even when `align_colons = "hanging"`, if the rule fits within the column limit. |

**`align_colons` values:**

- `"none"` — colon placed directly after the rule name with no padding (`rule: ...`).
- `"trailing"` *(default)* — all colons are right-padded to align vertically (`rule   : ...`).
- `"hanging"` — colon placed immediately after the name; continuation lines are indented (unlike ANTLR4, Lark syntax does not allow a newline before `:` without `\` or altering rule semantics).

---

##### Breaking & Wrapping

| Option | Type | Default | Description |
|---|---|---|---|
| `column_limit` | `int` | `80` | Soft column limit. Rules whose content exceeds roughly two-thirds of this value are expanded to multiple lines. |
| `wrap_long_lines` | `bool` | `false` | Wrap long expansion sequences exceeding `column_limit` using Lark backslash line continuations (`\`). |
| `allow_short_rules_on_a_single_line` | `bool` | `false` | Collapse simple rules onto one line (e.g. `rule : "A" \| "B"`) when they fit within the column limit. |
| `allow_short_blocks_on_a_single_line` | `bool` | `false` | Collapse inline grouping blocks `( ... )` to one line when they fit within the column limit. |

---

##### Comments & Directives

| Option | Type | Default | Description |
|---|---|---|---|
| `comment_style` | `string` | `"//"` | Output style for formatted comments: `"//"` (C-style) or `"#"` (Python-style). Both styles are always accepted on input. |
| `reflow_comments` | `bool` | `false` | Reflow and wrap consecutive standalone comment paragraph lines to fit within `column_limit` (excluding `#region`/`#endregion` markers and tool directives). |
| `lift_inline_comments` | `bool` | `true` | Promote trailing inline comments to a leading comment line above the rule, alternative, or directive. |
| `group_imports` | `bool` | `true` | Sort `%import` directives alphabetically and group by import path (relative imports first) within each top-level section or `#region` block. |
| `collapse_imports` | `bool` | `true` | Merge and deduplicate comment-free, non-aliased `%import` and multi-import directives sharing the same path into `%import path (A, B)`. |
| `group_ignores` | `bool` | `true` | Collect `%ignore` directives at the end of the file (or enclosing `#region` block) with no blank lines between them. |

##### Editor Regions (`#region` / `#endregion`)

Editor folding markers (`// #region ...` / `// #endregion`, `# region ...` / `# endregion`) are treated as explicit section boundaries:

- **Scoped Directive Grouping**: `%import` and `%ignore` directives inside a `#region ... #endregion` block are sorted, grouped, and collapsed strictly within that region without escaping across its boundaries.
- **Inner Boundary Spacing Preservation**: Outer edges around a region follow `min_empty_lines` / `max_empty_lines_to_keep`, while the inner edges immediately after `#region` and before `#endregion` preserve author intent (staying compact when written adjacent, or keeping up to `max_empty_lines_to_keep` blank lines when explicitly spaced).
- **Reflow Protection**: Region markers and tool directives (`lark-lint:`, `lark-fmt:`, `noqa`, `-*- ... -*-`) are never merged with neighboring prose paragraphs when `reflow_comments = true`, and leading `#` characters inside `// #...` comments are preserved intact.

##### Format Suppression (`lark-fmt: off` / `lark-fmt: on`)

Wrap any section of a valid grammar in `// lark-fmt: off` ... `// lark-fmt: on` (or `# lark-fmt: off` ... `# lark-fmt: on`; the `lark-formatter:` alias is also accepted, case-insensitively) to preserve that span byte-for-byte:

- **Verbatim Preservation**: Original spacing, indentation, `#` vs `//` comment prefixes, directive ordering, and multiple consecutive blank lines (even above `max_empty_lines_to_keep`) are left untouched.
- **Unclosed Blocks**: An unclosed `lark-fmt: off` suppresses formatting from that line through the end of the file.
- **Alignment & Range Isolation**: Rules inside a suppressed block do not inflate the `:` alignment column of surrounding formatted rules, and `format_range()` / `compute_range_edit()` leave suppressed spans intact.

---

#### Example `.lark-formatter.toml`

```toml
align_colons      = "trailing"
indent_width      = 4
use_tab           = false
column_limit      = 80
comment_style     = "//"
align_labels      = true
align_first_tokens = false
align_pipes_with_colon = false
allow_short_rules_on_a_single_line  = false
allow_short_blocks_on_a_single_line = false
min_empty_lines          = 1
max_empty_lines_to_keep  = 1
```

#### Example `pyproject.toml`

```toml
[tool.lark.format]
align_colons      = "trailing"
indent_width      = 4
use_tab           = false
column_limit      = 80
comment_style     = "//"
align_labels      = true
allow_short_rules_on_a_single_line  = false
allow_short_blocks_on_a_single_line = false
```

For the full list of options, editor regions (`#region` / `#endregion`), and format suppression (`lark-fmt: off` / `lark-fmt: on`), see the [Configuration Reference](./docs/options.md). For `pre-commit`, CI/CD, and VS Code recipes, see [Usage & Integrations](./docs/integrations.md).

## 🛠️ Programmatic & LSP Integration API

You can use the formatter programmatically for full documents, line ranges, and isolated grammar fragments (such as LSP hover cards, quick fixes, and refactorings):

```python
from lark_parser_formatter import (
    FormatterConfig,
    FormatterSyntaxError,
    compute_range_edit,
    format_fragment,
    format_range,
    format_text,
)

grammar = """
// My Grammar
start: "a" | "b"
     | "c"
TERMINAL: "A".."Z"
%ignore " "
"""

config = FormatterConfig.discover().with_lsp_options(tab_size=4, insert_spaces=True)

# 1. Full-document formatting
formatted_grammar = format_text(grammar, config=config)

# 2. Line-range formatting (1-based inclusive line numbers)
partial_grammar = format_range(grammar, start_line=3, end_line=4, config=config)
range_edit = compute_range_edit(grammar, start_line=3, end_line=4, config=config)

# 3. Isolated snippet formatting (aligned optionally to an existing file's ':' column)
snippet = format_fragment(
    'extracted_rule: "x"\n| "y"',
    config=config,
    colon_column=20,
    preserve_directive_order=True,
    trailing_newline=False,
)
```

See the full [Python & LSP API](./docs/api.md) reference for all functions, `FormatterConfig` helpers, and exception types.

## 🚀 Development

Check out our [Contribution Guide](./CONTRIBUTING.md) and [Code of Conduct](./CODE_OF_CONDUCT.md) for details on setting up your development environment, running tests, and submitting merge requests.

This project uses `uv` for dependency management and `poethepoet` as the task runner:

1. Clone the repository
2. Sync all dependency groups:

   ```bash
   uv sync --all-groups
   ```

3. Run the test suite (validates semantic idempotency and structural equivalence):

   ```bash
   uv run poe test
   ```

## 📄 License

This project is licensed under the Apache 2.0 License - see the [LICENSE](LICENSE) file for details.

[dynova:homepage]: https://dynova.io
[repository:banner]: https://gitlab.com/softbutterfly/open-source/open-source-office/-/raw/master/assets/dynova/dynova-open-source--banner--community-project.png
[repository:pipeline]: https://gitlab.com/softbutterfly/open-source/lark-parser-formatter/badges/master/pipeline.svg
[repository:commits]: https://gitlab.com/softbutterfly/open-source/lark-parser-formatter/-/commits/master

[pypi:package]: https://pypi.org/project/lark-parser-formatter/
[pypi:badge:python]: https://img.shields.io/pypi/pyversions/lark-parser-formatter
[pypi:badge:version]: https://img.shields.io/pypi/v/lark-parser-formatter
[pypi:badge:downloads]: https://img.shields.io/pypi/dm/lark-parser-formatter
[pypi:badge:license]: https://img.shields.io/pypi/l/lark-parser-formatter

[codacy:grade]: https://app.codacy.com/project/badge/Grade/ffedfa2be8124aa6936aa7d67a9472c1
[codacy:coverage]: https://app.codacy.com/project/badge/Coverage/ffedfa2be8124aa6936aa7d67a9472c1
[codacy:dashboard]: https://app.codacy.com/gl/softbutterfly/lark-parser-formatter/dashboard
