"""Lark formatting CLI powered by Click."""

import difflib
import sys
from pathlib import Path

import click

from .api import format_text
from .config import FormatterConfig
from .exceptions import FormatterError


def _validate_input_files(files: tuple[Path, ...], inplace: bool) -> None:
    """Validate CLI path arguments and reject incompatible stdin options."""
    if any(str(f) == "-" for f in files) and inplace:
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


def _resolve_formatter_config(config: Path | None) -> FormatterConfig:
    """Load an explicit TOML config file or discover project defaults."""
    if not config:
        return FormatterConfig.discover(Path.cwd())
    config_path = Path(config)
    if not config_path.exists():
        click.echo(f"Config file {config} not found.", err=True)
        sys.exit(1)
    return FormatterConfig.from_toml(config_path)


def _emit_diff(original: str, formatted: str, display_name: str) -> None:
    """Write a unified diff between *original* and *formatted* to stdout."""
    diff_output = difflib.unified_diff(
        original.splitlines(keepends=True),
        formatted.splitlines(keepends=True),
        fromfile=display_name,
        tofile=f"{display_name} (formatted)",
    )
    click.echo("".join(diff_output))


def _process_single_file(
    file: Path,
    formatter_config: FormatterConfig,
    *,
    inplace: bool,
    check: bool,
    diff: bool,
) -> bool:
    """Format one file or stdin stream. Return True if changes or errors occurred."""
    is_stdin = str(file) == "-"
    display_name = "<stdin>" if is_stdin else str(file.name)
    original = sys.stdin.read() if is_stdin else file.read_text(encoding="utf-8")

    try:
        formatted = format_text(original, formatter_config)
    except (FormatterError, Exception) as e:
        err_target = "<stdin>" if is_stdin else file
        click.echo(f"Error formatting {err_target}: {e}", err=True)
        return True

    if original == formatted:
        if not diff and not check and not inplace:
            click.echo(original, nl=False)
        return False

    if diff:
        _emit_diff(original, formatted, display_name)
    if inplace:
        file.write_text(formatted, encoding="utf-8")
        click.echo(f"Formatted {file}")
    elif not diff and not check:
        click.echo(formatted, nl=False)
    return True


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

    _validate_input_files(files, inplace)
    formatter_config = _resolve_formatter_config(config)
    has_diffs = any(
        _process_single_file(file, formatter_config, inplace=inplace, check=check, diff=diff) for file in files
    )
    if check and has_diffs:
        sys.exit(1)


if __name__ == "__main__":
    main()
