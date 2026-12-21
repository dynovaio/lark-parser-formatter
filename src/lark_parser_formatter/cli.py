"""Lark formatting CLI powered by Click."""

import difflib
import sys
from pathlib import Path

import click

if sys.version_info >= (3, 11):
    import tomllib as toml
else:
    import tomli as toml  # type: ignore

from .api import FormatterConfig, format_text


@click.command(
    context_settings={
        "help_option_names": [
            "-h",
            "--help",
        ],
    },
)
@click.argument(
    "files",
    nargs=-1,
    type=click.Path(
        exists=True,
        dir_okay=False,
        path_type=Path,
    ),
)
@click.option(
    "-i",
    "--inplace",
    is_flag=True,
    help="Modify files directly.",
)
@click.option(
    "--check",
    is_flag=True,
    help="Return error code 1 if file needs changes (for CI).",
)
@click.option(
    "--diff",
    is_flag=True,
    help="Show a unified diff of the proposed changes.",
)
@click.option(
    "--config",
    type=click.Path(
        exists=True,
        dir_okay=False,
        path_type=Path,
    ),
    help="Path to config file.",
)
def main(files, inplace, check, diff, config):
    """Format Lark grammar files."""
    if not files:
        click.echo("No files provided.")
        sys.exit(0)

    # Load configuration
    config_dict = {}

    if config:
        config_path = Path(config)
        if config_path.exists():
            with config_path.open("rb") as f:
                config_dict = toml.load(f)
        else:
            click.echo(f"Config file {config} not found.", err=True)
            sys.exit(1)
    else:
        lark_toml = Path(".lark-formatter.toml")
        pyproject_toml = Path("pyproject.toml")

        if lark_toml.exists():
            with lark_toml.open("rb") as f:
                config_dict = toml.load(f)
        elif pyproject_toml.exists():
            with pyproject_toml.open("rb") as f:
                pyproject_data = toml.load(f)
                config_dict = pyproject_data.get("tool", {}).get("lark", {}).get("format", {})

    valid_keys = {
        "align_colons",
        "indent_width",
        "use_tab",
        "tab_width",
        "max_empty_lines_to_keep",
        "min_empty_lines",
        "column_limit",
        "grouped_alignments",
        "comment_style",
        "align_labels",
        "align_first_tokens",
        "allow_short_rules_on_a_single_line",
        "single_line_overrules_hanging_colon",
        "allow_short_blocks_on_a_single_line",
        "align_trailing_comments",
        "lift_inline_comments",
        "group_imports",
        "collapse_imports",
        "group_ignores",
    }
    filtered_config = {k: v for k, v in config_dict.items() if k in valid_keys}
    formatter_config = FormatterConfig(**filtered_config)

    has_diffs = False

    for file in files:
        original = file.read_text(encoding="utf-8")
        try:
            formatted = format_text(original, formatter_config)
        except Exception as e:
            click.echo(f"Error formatting {file}: {e}", err=True)
            has_diffs = True
            continue

        if original != formatted:
            has_diffs = True

            if diff:
                diff_output = difflib.unified_diff(
                    original.splitlines(keepends=True),
                    formatted.splitlines(keepends=True),
                    fromfile=str(file.name),
                    tofile=str(file.name) + " (formatted)",
                )
                click.echo("".join(diff_output))

            if inplace:
                file.write_text(formatted, encoding="utf-8")
                click.echo(f"Formatted {file}")
            elif not diff and not check:
                click.echo(formatted, nl=False)
        else:
            if not diff and not check and not inplace:
                click.echo(original, nl=False)

    if check and has_diffs:
        sys.exit(1)


if __name__ == "__main__":
    main()
