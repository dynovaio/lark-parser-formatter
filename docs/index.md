# Lark Parser Formatter — Documentation

**lark-parser-formatter** is a code formatter for [Lark](https://lark-parser.readthedocs.io/en/stable/)
grammar (`.lark`) files.  It reads a grammar, parses it, and re-emits it in a
consistent, configurable style.

## Quick Start

```bash
# Preview formatted output (stdout)
uv run lark-format grammar.lark

# Format a file in-place
uv run lark-format -i grammar.lark

# Use a custom config file
uv run lark-format grammar.lark --config .config.toml
```

## Config File

Options are specified in a TOML file.  Any option not specified uses its default value.

```toml
# .config.toml — example
align_colons                    = "trailing"
indent_width                    = 4
allow_short_rules_on_a_single_line = false
align_first_tokens              = false
grouped_alignments              = true
lift_inline_comments            = false
```

## Option Quick-Reference

| Goal | Option(s) |
|------|-----------|
| Control colon position relative to rule name | `align_colons` |
| Set indentation depth | `indent_width`, `use_tab`, `tab_width` |
| Control blank lines between rules | `min_empty_lines`, `max_empty_lines_to_keep` |
| Limit line length | `column_limit` |
| Keep/collapse short rules to one line | `allow_short_rules_on_a_single_line` |
| Keep/collapse inline groups to one line | `allow_short_blocks_on_a_single_line` |
| Align `->` labels | `align_labels` |
| Align first tokens after pipes | `align_first_tokens` |
| Align continuation pipes with colon | `align_pipes_with_colon` |
| Align colons independently per group | `grouped_alignments` |
| Control comment prefix (`//` vs `#`) | `comment_style` |
| Align trailing comments vertically | `align_trailing_comments` |
| Move inline comments to leading block comments | `lift_inline_comments` |
| Sort and group `%import` directives | `group_imports` |
| Merge same-path `%import` lines | `collapse_imports` |
| Move `%ignore` directives to end of file | `group_ignores` |

## Docs

- [Configuration Options](options.md) — full reference with examples
- [Implementation Plan](implementation.md) — architecture and per-option details
