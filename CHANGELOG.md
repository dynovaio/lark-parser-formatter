# Changelog

## v0.4.1 (2026-12-29)

### Bug Fixes

- **visitor**: fix inline block column limit, multiline nesting, and comment preservation

## v0.4.0 (2026-12-26)

### Code Refactoring

- **cli**: extract path validation, config resolution, and file processing helpers
- **core**: decompose alignment, directives, and comments helpers for clarity
- **visitor**: eliminate duplicate helpers and decompose complex formatting methods
- **portal**: replace dynamic builtin imports and split lightbox controller helpers

### Features

- **pre-commit**: add official pre-commit hooks manifest

## v0.3.0 (2026-12-26)

### Bug Fixes

- **directives**: preserve all symbols when collapsing multi_import and respect #region boundaries
- **comments**: preserve leading hash in comment bodies and protect region/tool directives from reflow

### Features

- **formatter**: support lark-fmt off/on suppression blocks and add format_fragment API

## v0.2.1 (2026-12-24)

### Bug Fixes

- **directives**: support and preserve multi-dot relative import paths

### Code Refactoring

- **grammar**: rename internal formatter grammar to lark4fmt.lark

## v0.2.0 (2026-12-24)

### Bug Fixes

- **portal**: use absolute URL for versions page action in site.yml

### Features

- **portal**: add myst-dedup-title plugin to deduplicate leading H1 in MyST
- **formatter**: add opt-in wrap_long_lines and reflow_comments options
- **cli**: support reading grammar input from stdin using '-'
- **portal**: add interactive lightbox modal for images and mermaid diagrams

## v0.1.0 (2026-12-23)

### Bug Fixes

- **api**: support backslash line continuations when parsing grammars
- **cli**: add all 19 config keys to toml valid_keys allowlist
- **visitor**: lift_inline_comments=false for same-source-line rules
- **config**: correct grouped_alignments docstring
- **visitor**: honour align_colons none/hanging in single-line path
- **visitor**: no blank lines between same-path grouped imports
- **tests**: update stale assertions for align_colons=none
- **visitor**: lift inline comments from %import and %ignore directives
- **visitor**: correctly position inline comments on rule alternatives
- **visitor**: fix align_trailing_comments TypeError
- **visitor**: fix AttributeError on None name_node in _format_definition
- **visitor**: refine comment attachment and formatting behavior
- **visitor**: respect 'hanging' colon alignment configs
- correctly format grouped imports and list spacing
- correct spacing in import directives and alias expansions

### Code Refactoring

- **config**: extract FormatterConfig to dedicated configuration module

### Features

- **formatter**: add dedicated grammar, CST comment attacher, syntax coverage, and range API
- **config**: add config discovery, LSP options, typed exceptions, and align_pipes_with_colon
- **config**: update default formatting options
- **formatter**: add directive grouping and comment lifting
- **formatter**: implement antlr-format parity alignments and wrapping
- **config**: add antlr-format parity formatting options
- **format**: implement antlr-format parity Group 1 (Whitespace & Tabs)
- **config**: add python comment config
- **cli**: implement configuration file loading
- initial release with formatting engine and CLI
