# Python & LSP API

Complete reference for the public Python API exported by `lark_parser_formatter`.

---

## Quick Import Overview

| Symbol | Kind | Purpose |
|--------|------|---------|
| `format_text` | function | Format a complete `.lark` grammar document. |
| `format_range` | function | Format only top-level items overlapping a 1-based line range. |
| `compute_range_edit` | function | Compute a minimal `RangeEdit` for LSP range formatting. |
| `RangeEdit` | dataclass | Line-based replacement (`start_line`, `end_line`, `new_text`). |
| `format_fragment` | function | Format an isolated grammar snippet (hover cards, quick fixes, refactorings). |
| `FormatterConfig` | dataclass | Formatting options, TOML loading, workspace discovery, and LSP overrides. |
| `FormatterError` | exception | Base exception for all formatter errors. |
| `FormatterSyntaxError` | exception | Raised on invalid `.lark` syntax with `.line` and `.column` metadata. |

```python
from lark_parser_formatter import (
    FormatterConfig,
    FormatterError,
    FormatterSyntaxError,
    RangeEdit,
    compute_range_edit,
    format_fragment,
    format_range,
    format_text,
)
```

---

## Formatting Functions

### `format_text(source, config=None) -> str`

Format a complete `.lark` grammar string.

- **Parameters**:
  - `source: str` — Complete Lark grammar text.
  - `config: FormatterConfig | None` — Optional formatting configuration (defaults to `FormatterConfig()`).
- **Returns**: Formatted grammar string ending with a single newline.
- **Raises**: `FormatterSyntaxError` if `source` cannot be parsed.

```python
from lark_parser_formatter import FormatterConfig, format_text

config = FormatterConfig(align_colons="trailing", grouped_alignments=True)
formatted = format_text('start: "a" | "b"\nTOKEN: "x"\n', config=config)
```

### `compute_range_edit(source, start_line, end_line, config=None) -> RangeEdit | None`

Compute a minimal line-range edit covering the top-level items overlapping `[start_line, end_line]` (**1-based inclusive**). Alignment is computed against the full active document (excluding `lark-fmt: off` raw blocks), while global directive reordering is disabled so lines outside the selection stay untouched.

- **Returns**: `RangeEdit(start_line, end_line, new_text)` or `None` if no top-level items overlap the range.
- **LSP conversion**: Subtract `1` from `edit.start_line` and `edit.end_line` to map 1-based line numbers to 0-based `lsp.Position` coordinates:

```python
from lark_parser_formatter import compute_range_edit

edit = compute_range_edit(source, start_line=10, end_line=15, config=config)
if edit is not None:
    lsp_range = {
        "start": {"line": edit.start_line - 1, "character": 0},
        "end": {"line": edit.end_line, "character": 0},
    }
    text_edit = {"range": lsp_range, "newText": edit.new_text}
```

### `format_range(source, start_line, end_line, config=None) -> str`

Convenience wrapper around `compute_range_edit()` that applies the computed edit directly to `source` and returns the updated document string. If the range does not overlap any top-level items, `source` is returned unchanged.

### `format_fragment(source, config=None, *, colon_column=None, preserve_directive_order=True, trailing_newline=False) -> str`

Format an isolated Lark grammar snippet for LSP hover cards, quick fixes, and refactorings.

- **Parameters**:
  - `source: str` — Valid Lark grammar fragment (one or more rules, terminals, or directives). Returns `""` if blank/whitespace-only.
  - `config: FormatterConfig | None` — Base configuration (defaults to `FormatterConfig()`).
  - `colon_column: int | None` — Optional 0-based target column for `:` alignment when `config.align_colons == "trailing"`. Ignored for `"none"` and `"hanging"`.
  - `preserve_directive_order: bool` *(default `True`)* — Keeps `%import` and `%ignore` directives in local order inside the snippet.
  - `trailing_newline: bool` *(default `False`)* — Strips the trailing `\n` for convenient Markdown/inline insertion.
- **Raises**: `FormatterSyntaxError` if `source` is not a valid Lark fragment.

```python
from lark_parser_formatter import FormatterConfig, format_fragment

# Align an extracted rule with a surrounding file whose ':' sits at column 20
snippet = format_fragment(
    'new_rule: "a"\n| "b"',
    config=FormatterConfig(align_colons="trailing"),
    colon_column=20,
)
```

---

## Configuration API (`FormatterConfig`)

`FormatterConfig` is a dataclass holding every formatting option documented in the [Configuration Reference](options.md).

| Method | Signature | Description |
|--------|-----------|-------------|
| `discover` | `FormatterConfig.discover(start_path: Path \| None = None) -> FormatterConfig` | Walks upward from `start_path` (or `Path.cwd()`), loading the first `.lark-formatter.toml` or `[tool.lark.format]` table in `pyproject.toml`. |
| `from_toml` | `FormatterConfig.from_toml(path: Path) -> FormatterConfig` | Loads config from an explicit `.lark-formatter.toml` or `pyproject.toml` file. |
| `from_dict` | `FormatterConfig.from_dict(data: Mapping[str, Any]) -> FormatterConfig` | Builds a config from a mapping, ignoring unknown keys. |
| `valid_keys` | `FormatterConfig.valid_keys() -> frozenset[str]` | Returns the canonical set of valid option names. |
| `with_lsp_options` | `config.with_lsp_options(*, tab_size: int \| None = None, insert_spaces: bool \| None = None) -> FormatterConfig` | Returns a copy updated with LSP `FormattingOptions` (`indent_width`, `tab_width`, `use_tab`). |

```python
from pathlib import Path
from lark_parser_formatter import FormatterConfig

config = FormatterConfig.discover(Path("grammars/sql.lark")).with_lsp_options(
    tab_size=4,
    insert_spaces=True,
)
```

---

## Error Handling

All exceptions inherit from `FormatterError`:

- **`FormatterError`**: Base exception class.
- **`FormatterSyntaxError(message, line=None, column=None)`**: Raised when `source` contains a lexical or syntax error. Exposes `.line` (`int | None`) and `.column` (`int | None`) for reporting diagnostics or gracefully aborting formatting in language servers.

```python
from lark_parser_formatter import FormatterSyntaxError, format_text

try:
    formatted = format_text("broken: (\n")
except FormatterSyntaxError as exc:
    print(f"Syntax error at line {exc.line}, column {exc.column}: {exc}")
```
