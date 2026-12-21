"""
End-to-end tests for lark-parser-formatter.

These tests exercise the full formatting pipeline using real .lark grammar
files from the tests/grammars/ directory via the CLI and the Python API.
"""

from pathlib import Path

import pytest
from click.testing import CliRunner

from lark_parser_formatter.api import format_text
from lark_parser_formatter.cli import main

# ---------------------------------------------------------------------------
# Locate grammar fixtures
# ---------------------------------------------------------------------------

GRAMMARS_DIR = Path(__file__).parent / "grammars"


def _lark_files():
    return sorted(GRAMMARS_DIR.glob("*.test.lark"))


def _formatted_lark_files():
    """Return pre-formatted .lark grammar fixtures."""
    return sorted(GRAMMARS_DIR.glob("*.test.formatted.lark"))


# ---------------------------------------------------------------------------
# API end-to-end: format all grammars without error
# ---------------------------------------------------------------------------


class TestAPIEndToEnd:
    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    def test_format_all_grammar_files(self, grammar_file: Path):
        """format_text must not raise for any grammar file in tests/grammars/."""
        source = grammar_file.read_text(encoding="utf-8")
        result = format_text(source)
        assert isinstance(result, str)
        assert result.endswith("\n")

    @pytest.mark.xfail(
        reason="Complex .formatted.lark fixtures expose known idempotency gap - tracked as separate issue",
        strict=False,
    )
    @pytest.mark.parametrize("grammar_file", _formatted_lark_files(), ids=lambda p: p.name)
    def test_format_idempotent_for_formatted_grammars(self, grammar_file: Path):
        """Formatting a pre-formatted file and formatting that result again should be stable."""
        source = grammar_file.read_text(encoding="utf-8")
        once = format_text(source)
        twice = format_text(once)
        # The second formatting of already-formatted content must be stable
        assert once == twice, f"Formatting {grammar_file.name} twice is not stable"

    @pytest.mark.xfail(
        reason="Idempotency gap for fruitflies grammar - tracked as separate issue",
        strict=False,
    )
    def test_format_fruitflies_grammar(self):
        """Fruitflies grammar can be formatted and the result is idempotent."""
        source_file = GRAMMARS_DIR / "fruitflies.test.lark"

        if not source_file.exists():
            pytest.skip("fruitflies grammar fixture not found")

        source = source_file.read_text(encoding="utf-8")
        once = format_text(source)
        twice = format_text(once)
        assert once == twice, "Fruitflies grammar formatting is not idempotent"


# ---------------------------------------------------------------------------
# CLI end-to-end
# ---------------------------------------------------------------------------


class TestCLIEndToEnd:
    def test_cli_formats_grammar_file(self, tmp_path: Path):
        """CLI formats a .lark file and exits 0."""
        grammar = 'start: "x"\n'
        p = tmp_path / "test.lark"
        p.write_text(grammar, encoding="utf-8")

        runner = CliRunner()
        result = runner.invoke(main, [str(p)])
        assert result.exit_code == 0
        assert "start" in result.output

    def test_cli_inplace_roundtrip(self, tmp_path: Path):
        """After --inplace, a second --check exits 0 (idempotent)."""
        grammar = 'rule1:"a"\nrule2:"b"\n'
        p = tmp_path / "test.lark"
        p.write_text(grammar, encoding="utf-8")

        runner = CliRunner()
        # First pass: format in-place
        r1 = runner.invoke(main, ["--inplace", str(p)])
        assert r1.exit_code == 0

        # Second pass: check should produce no diff
        r2 = runner.invoke(main, ["--check", str(p)])
        assert r2.exit_code == 0

    def test_cli_multiple_files(self, tmp_path: Path):
        """CLI formats multiple files in a single invocation."""
        a = tmp_path / "a.lark"
        b = tmp_path / "b.lark"
        a.write_text('ruleA: "a"\n', encoding="utf-8")
        b.write_text('ruleB: "b"\n', encoding="utf-8")

        runner = CliRunner()
        result = runner.invoke(main, [str(a), str(b)])
        assert result.exit_code == 0

    def test_cli_check_already_formatted(self, tmp_path: Path):
        """--check on an already-formatted file exits 0."""
        grammar = 'start: "x"\n'
        formatted = format_text(grammar)
        p = tmp_path / "clean.lark"
        p.write_text(formatted, encoding="utf-8")

        runner = CliRunner()
        result = runner.invoke(main, ["--check", str(p)])
        assert result.exit_code == 0

    def test_cli_with_config_file(self, tmp_path: Path):
        """CLI reads a TOML config file and formats accordingly."""
        grammar = 'start: "x"\n'
        p = tmp_path / "test.lark"
        p.write_text(grammar, encoding="utf-8")

        config_path = tmp_path / "fmt.toml"
        config_path.write_text('[tool.lark.format]\nalign_colons = "hanging"\n', encoding="utf-8")

        runner = CliRunner()
        result = runner.invoke(main, ["--config", str(config_path), str(p)])
        assert result.exit_code == 0

    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    def test_cli_formats_all_grammar_files(self, grammar_file: Path):
        """CLI exits 0 for every grammar file in tests/grammars/."""
        runner = CliRunner()
        result = runner.invoke(main, [str(grammar_file)])
        assert result.exit_code == 0
