# Usage & Integrations

Practical recipes for integrating **`lark-parser-formatter`** into local developer workflows, `pre-commit`, CI/CD pipelines, and editors.

---

## CLI Workflows & Exit Codes

The `lark-format` CLI supports formatting to `stdout`, modifying files in-place, checking formatting in CI, viewing unified diffs, and reading from standard input (`-`):

```bash
# Preview formatted output on stdout
lark-format path/to/grammar.lark

# Format one or more files in-place
lark-format --inplace grammars/*.lark

# Check formatting and display a unified diff (recommended for CI)
lark-format --check --diff grammars/*.lark

# Read from stdin and write formatted output to stdout
cat path/to/grammar.lark | lark-format -

# Pass an explicit configuration file
lark-format --config .lark-formatter.toml --check grammars/*.lark
```

| Exit Code | Meaning |
|-----------|---------|
| `0` | Success (no formatting changes required, or files formatted in-place). |
| `1` | `--check` detected unformatted files, a grammar raised a syntax/formatting error, or incompatible flags were used (e.g. `--inplace` with `-`). |
| `2` | A provided file path does not exist or is a directory. |

---

## Configuration Discovery & Precedence

When running `lark-format` without `--config`, or calling `FormatterConfig.discover(start_path)`, configuration is resolved by walking upward from the starting directory to the filesystem root:

1. **Explicit file (`--config path/to/config.toml`)**: Loaded directly via `FormatterConfig.from_toml()`.
2. **`.lark-formatter.toml`**: Checked first in each directory.
3. **`[tool.lark.format]` in `pyproject.toml`**: Checked second in each directory.
4. **Built-in defaults**: Used if no configuration file is found.

For monorepos, place a shared `[tool.lark.format]` table at the repository root and override specific packages by adding a local `.lark-formatter.toml` in that package's directory.

See the [Configuration Reference](options.md) for all supported options.

---

## `pre-commit` Integration

### Option A — Remote Hook (Isolated Environment)

Use the official `.pre-commit-hooks.yaml` manifest published in this repository:

```yaml
repos:
  - repo: https://gitlab.com/softbutterfly/open-source/lark-parser-formatter
    rev: v0.3.0
    hooks:
      # Format .lark files automatically in-place
      - id: lark-format

      # Or check-only mode with unified diff (never modifies files)
      # - id: lark-format-check
```

To pass an explicit config file, add `args`:

```yaml
      - id: lark-format
        args: ["--config", "path/to/.lark-formatter.toml"]
```

### Option B — Local Hook with `uv` (Recommended for `uv` Projects)

If `lark-parser-formatter` is already installed in your project's `dev` dependency group, run it directly via `repo: local` to reuse your existing virtual environment and lockfile version:

```yaml
repos:
  - repo: local
    hooks:
      - id: lark-format
        name: lark-format
        entry: uv run lark-format --inplace
        language: system
        files: \.lark$
        types: [text]
```

For check-only CI hooks:

```yaml
      - id: lark-format-check
        name: lark-format (check)
        entry: uv run lark-format --check --diff
        language: system
        files: \.lark$
        types: [text]
```

Install the hooks locally:

```bash
uv run pre-commit install --hook-type pre-commit
```

---

## CI/CD Pipelines

### GitLab CI

```yaml
lint:grammars:
  stage: quality
  image: python:3.14-slim
  before_script:
    - pip install --no-cache-dir uv
    - uv sync --frozen --group dev
  script:
    - uv run lark-format --check --diff grammars/*.lark
```

If your repository does not list `lark-parser-formatter` as a dependency, run it ephemerally with `uvx`:

```yaml
  script:
    - uvx --from lark-parser-formatter lark-format --check --diff grammars/*.lark
```

### GitHub Actions

```yaml
name: Format Lark Grammars

on:
  pull_request:
  push:
    branches: [main, develop]

jobs:
  lark-format:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: astral-sh/setup-uv@v5
      - run: uvx --from lark-parser-formatter lark-format --check --diff grammars/*.lark
```

---

## VS Code & Editor Integration (`lark-parser-vscode`)

When editing `.lark` files with `lark-parser-vscode` (powered by `lark-parser-language-server`):

- **Automatic config discovery**: Workspace formatting rules are resolved automatically using `FormatterConfig.discover(document_path)`, honoring `.lark-formatter.toml` and `[tool.lark.format]` in `pyproject.toml`.
- **Editor indentation overrides**: Tab size and spaces/tabs preferences from VS Code are applied via `FormatterConfig.with_lsp_options(tab_size=..., insert_spaces=...)`.
- **Document & selection formatting**: Supports both *Format Document* (`format_text()`) and *Format Selection* (`compute_range_edit()` / `format_range()`).
- **Regions & format suppression**: Folding regions (`// #region` / `// #endregion`) keep `%import` and `%ignore` directives scoped inside the region, and `// lark-fmt: off` ... `// lark-fmt: on` (or `# lark-fmt: off` ... `# lark-fmt: on`) blocks are preserved verbatim.
