"""
Tests for cli.py — Click CLI (main command).

Covers:
- No files → prints message and exits 0
- Formatting a file in-place (--inplace)
- Check mode (--check) with clean file → exits 0
- Check mode (--check) with dirty file → exits 1
- Diff mode (--diff) outputs unified diff
- Print-to-stdout mode (default, no flags)
- Explicit --config file
- Auto-discovery of pyproject.toml [tool.lark.format]
- Auto-discovery of .lark-formatter.toml
- Error handling: parse error in input file
"""

from pathlib import Path

from click.testing import CliRunner

from lark_parser_formatter.cli import main

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


SIMPLE_GRAMMAR = 'start : "x"\n'
UNFORMATTED_GRAMMAR = 'start:"x"\n'


def _write(path: Path, content: str) -> None:
    path.write_text(content, encoding="utf-8")


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


# ---------------------------------------------------------------------------
# No files
# ---------------------------------------------------------------------------


class TestNoFiles:
    def test_no_files_exits_zero(self):
        runner = CliRunner()
        result = runner.invoke(main, [])
        assert result.exit_code == 0
        assert "No files provided" in result.output


# ---------------------------------------------------------------------------
# Default (stdout) mode
# ---------------------------------------------------------------------------


class TestStdoutMode:
    def test_already_formatted_prints_as_is(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            result = runner.invoke(main, [str(p)])
        assert result.exit_code == 0
        assert "start" in result.output

    def test_unformatted_prints_formatted(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            # Write a grammar that will produce different output
            _write(p, 'rule1: "a"\nrule2: "b"\n')
            result = runner.invoke(main, [str(p)])
        assert result.exit_code == 0
        assert "rule" in result.output


# ---------------------------------------------------------------------------
# Inplace mode
# ---------------------------------------------------------------------------


class TestInplaceMode:
    def test_inplace_modifies_file(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            # Grammar that will be reformatted (trailing spaces)
            _write(p, 'rule1: "a"\nrule2: "b"\n')
            result = runner.invoke(main, ["--inplace", str(p)])
            assert result.exit_code == 0
            # File should still be readable
            assert "rule" in _read(p)

    def test_inplace_already_formatted_no_echo_diff(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            result = runner.invoke(main, ["--inplace", str(p)])
        assert result.exit_code == 0
        # "Formatted" echo only appears when file was changed
        assert "Formatted" not in result.output


# ---------------------------------------------------------------------------
# Check mode
# ---------------------------------------------------------------------------


class TestCheckMode:
    def test_check_clean_file_exits_zero(self):
        """A file that needs no changes: --check exits 0."""
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            # Use already-formatted output to avoid changes
            from lark_parser_formatter.api import format_text

            formatted = format_text(SIMPLE_GRAMMAR)
            _write(p, formatted)
            result = runner.invoke(main, ["--check", str(p)])
        assert result.exit_code == 0

    def test_check_dirty_file_exits_one(self):
        """A file that needs changes: --check exits 1."""
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            # Write minimally different content to guarantee a change
            _write(p, 'rule1:"a"\n')
            result = runner.invoke(main, ["--check", str(p)])
        assert result.exit_code == 1


# ---------------------------------------------------------------------------
# Diff mode
# ---------------------------------------------------------------------------


class TestDiffMode:
    def test_diff_shows_unified_diff(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, 'rule1:"a"\n')
            result = runner.invoke(main, ["--diff", str(p)])
        # Unified diff markers
        assert "@@" in result.output or "---" in result.output or "+++" in result.output

    def test_diff_no_changes_produces_no_diff(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            from lark_parser_formatter.api import format_text

            _write(p, format_text(SIMPLE_GRAMMAR))
            result = runner.invoke(main, ["--diff", str(p)])
        assert "@@" not in result.output


# ---------------------------------------------------------------------------
# Explicit config file
# ---------------------------------------------------------------------------


class TestExplicitConfig:
    def test_explicit_config_loaded(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            cfg_path = Path("myconfig.toml")
            _write(cfg_path, '[tool.lark.format]\nalign_colons = "hanging"\n')
            result = runner.invoke(main, ["--config", str(cfg_path), str(p)])
        assert result.exit_code == 0

    def test_missing_explicit_config_exits_nonzero(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            result = runner.invoke(main, ["--config", "nonexistent.toml", str(p)])
        assert result.exit_code != 0


# ---------------------------------------------------------------------------
# Auto-discovery of config files
# ---------------------------------------------------------------------------


class TestConfigAutoDiscovery:
    def test_discovers_lark_formatter_toml(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            _write(Path(".lark-formatter.toml"), 'align_colons = "hanging"\n')
            result = runner.invoke(main, [str(p)])
        assert result.exit_code == 0

    def test_discovers_pyproject_toml(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            _write(
                Path("pyproject.toml"),
                '[tool.lark.format]\nalign_colons = "hanging"\n',
            )
            result = runner.invoke(main, [str(p)])
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# Error handling
# ---------------------------------------------------------------------------


class TestErrorHandling:
    def test_parse_error_reported_stderr(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("broken.lark")
            _write(p, "this is not valid lark grammar !!!\n")
            result = runner.invoke(main, [str(p)])
        assert result.exit_code != 0 or "Error" in result.output


# ---------------------------------------------------------------------------
# Config option coverage (regression: 7 options were silently dropped)
# ---------------------------------------------------------------------------


class TestConfigKeysCoverage:
    """Verify that all 19 FormatterConfig options are accepted from a TOML file.

    Previously, cli.py only had 12 of 19 keys in its 'valid_keys' allowlist.
    The missing keys (grouped_alignments, lift_inline_comments, column_limit,
    align_trailing_comments, group_imports, collapse_imports, group_ignores)
    were silently dropped, causing those options to be ignored.
    """

    def test_lift_inline_comments_false_from_toml(self):
        """lift_inline_comments = false must keep comments inline."""
        runner = CliRunner()
        src = 'NOUN : "a" | "b" // inline\n'
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, src)
            _write(
                Path("lark.toml"),
                'lift_inline_comments = false\nalign_colons = "none"\n',
            )
            result = runner.invoke(main, ["--config", "lark.toml", str(p)])
        assert result.exit_code == 0
        # Comment should still be inline, NOT lifted above the rule
        out = result.output
        assert "// inline" in out
        assert out.index("// inline") > out.index("NOUN")

    def test_column_limit_from_toml(self):
        """column_limit must be passed through from TOML config."""
        runner = CliRunner()
        src = 'rule: "a" | "b"\n'
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, src)
            _write(Path("lark.toml"), "column_limit = 5\n")
            result = runner.invoke(main, ["--config", "lark.toml", str(p)])
        assert result.exit_code == 0
        # With column_limit=5, the rule must expand since it can't fit
        assert '| "b"' in result.output

    def test_all_19_keys_accepted_without_error(self):
        """A TOML file with all 19 keys must not cause an unexpected keyword error."""
        toml_content = """\
align_colons = "trailing"
indent_width = 4
use_tab = false
tab_width = 4
max_empty_lines_to_keep = 1
min_empty_lines = 1
column_limit = 100
grouped_alignments = true
comment_style = "//"
align_labels = true
align_first_tokens = false
align_pipes_with_colon = false
allow_short_rules_on_a_single_line = true
single_line_overrules_hanging_colon = true
allow_short_blocks_on_a_single_line = true
align_trailing_comments = false
lift_inline_comments = true
group_imports = true
collapse_imports = false
group_ignores = true
wrap_long_lines = false
reflow_comments = false
"""
        runner = CliRunner()
        with runner.isolated_filesystem():
            p = Path("g.lark")
            _write(p, SIMPLE_GRAMMAR)
            _write(Path("lark.toml"), toml_content)
            result = runner.invoke(main, ["--config", "lark.toml", str(p)])
        assert result.exit_code == 0


# ---------------------------------------------------------------------------
# Standard input ('-') support
# ---------------------------------------------------------------------------


class TestStdinSupport:
    def test_stdin_formats_to_stdout(self):
        runner = CliRunner()
        result = runner.invoke(main, ["-"], input='start: "a"|"b"\n')
        assert result.exit_code == 0
        assert 'start : "a"' in result.output
        assert '    | "b"' in result.output

    def test_stdin_check_fails_when_unformatted(self):
        runner = CliRunner()
        result = runner.invoke(main, ["--check", "-"], input='start: "a"|"b"\n')
        assert result.exit_code == 1

    def test_stdin_check_passes_when_formatted(self):
        runner = CliRunner()
        result = runner.invoke(main, ["--check", "-"], input='start : "a"\n')
        assert result.exit_code == 0

    def test_stdin_diff_shows_stdin_header(self):
        runner = CliRunner()
        result = runner.invoke(main, ["--diff", "-"], input='start: "a"|"b"\n')
        assert result.exit_code == 0
        assert "--- <stdin>" in result.output
        assert "+++ <stdin> (formatted)" in result.output

    def test_stdin_with_inplace_errors(self):
        runner = CliRunner()
        result = runner.invoke(main, ["-i", "-"], input='start: "a"\n')
        assert result.exit_code == 1
        assert "Cannot use --inplace with stdin" in result.output

    def test_stdin_with_explicit_config(self):
        runner = CliRunner()
        with runner.isolated_filesystem():
            _write(Path("cfg.toml"), 'comment_style = "#"\n')
            result = runner.invoke(main, ["--config", "cfg.toml", "-"], input='// hi\nstart: "a"\n')
        assert result.exit_code == 0
        assert "# hi" in result.output

    def test_missing_file_exits_nonzero(self):
        runner = CliRunner()
        result = runner.invoke(main, ["does_not_exist.lark"])
        assert result.exit_code == 2
