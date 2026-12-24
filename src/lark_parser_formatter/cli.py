"""Lark formatting CLI powered by Click."""

import difflib
import sys
from pathlib import Path

import click

from .api import format_text
from .config import FormatterConfig
from .exceptions import FormatterError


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
        exists=False,
        dir_okay=False,
        allow_dash=True,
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
    """Format Lark grammar files. Use '-' to read from standard input."""
    if not files:
        click.echo("No files provided.")
        sys.exit(0)

    has_stdin = any(str(f) == "-" for f in files)
    if has_stdin and inplace:
        click.echo("Error: Cannot use --inplace with stdin ('-').", err=True)
        sys.exit(1)

    for file in files:
        if str(file) == "-":
            continue
        if not file.exists():
            click.echo(f"Error: Path '{file}' does not exist.", err=True)
            sys.exit(2)
        if file.is_dir():
            click.echo(f"Error: Path '{file}' is a directory.", err=True)
            sys.exit(2)

    if config:
        config_path = Path(config)
        if config_path.exists():
            formatter_config = FormatterConfig.from_toml(config_path)
        else:
            click.echo(f"Config file {config} not found.", err=True)
            sys.exit(1)
    else:
        formatter_config = FormatterConfig.discover(Path.cwd())

    has_diffs = False

    for file in files:
        is_stdin = str(file) == "-"
        display_name = "<stdin>" if is_stdin else str(file.name)
        original = sys.stdin.read() if is_stdin else file.read_text(encoding="utf-8")
        try:
            formatted = format_text(original, formatter_config)
        except (FormatterError, Exception) as e:
            err_target = "<stdin>" if is_stdin else file
            click.echo(f"Error formatting {err_target}: {e}", err=True)
            has_diffs = True
            continue

        if original != formatted:
            has_diffs = True

            if diff:
                diff_output = difflib.unified_diff(
                    original.splitlines(keepends=True),
                    formatted.splitlines(keepends=True),
                    fromfile=display_name,
                    tofile=display_name + " (formatted)",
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
