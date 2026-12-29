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

    @pytest.mark.parametrize("grammar_file", _formatted_lark_files(), ids=lambda p: p.name)
    def test_format_idempotent_for_formatted_grammars(self, grammar_file: Path):
        """Formatting a pre-formatted file and formatting that result again should be stable."""
        source = grammar_file.read_text(encoding="utf-8")
        once = format_text(source)
        twice = format_text(once)
        assert once == twice, f"Formatting {grammar_file.name} twice is not stable"

    def test_format_fruitflies_grammar(self):
        """Fruitflies grammar can be formatted and the result is idempotent."""
        source_file = GRAMMARS_DIR / "fruitflies.test.lark"
        source = source_file.read_text(encoding="utf-8")
        once = format_text(source)
        twice = format_text(once)
        assert once == twice, "Fruitflies grammar formatting is not idempotent"

    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    @pytest.mark.parametrize("lift", [True, False], ids=["lift", "nolift"])
    @pytest.mark.parametrize("grouped", [False, True], ids=["global", "grouped"])
    def test_idempotency_all_grammars(self, grammar_file: Path, lift: bool, grouped: bool):
        """Formatting any grammar twice must produce identical output."""
        from lark_parser_formatter.config import FormatterConfig

        cfg = FormatterConfig(lift_inline_comments=lift, grouped_alignments=grouped)
        source = grammar_file.read_text(encoding="utf-8")
        once = format_text(source, cfg)
        twice = format_text(once, cfg)
        assert once == twice, f"{grammar_file.name} not idempotent (lift={lift}, grouped={grouped})"

    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    def test_comment_count_preserved_all_grammars(self, grammar_file: Path):
        """No comments are lost or duplicated during formatting."""
        from lark_parser_formatter.api import _parse_source
        from lark_parser_formatter.config import FormatterConfig

        source = grammar_file.read_text(encoding="utf-8")
        _, stash_in = _parse_source(source)
        for lift in (True, False):
            for short_blocks in (False, True):
                out = format_text(
                    source,
                    FormatterConfig(
                        lift_inline_comments=lift,
                        allow_short_blocks_on_a_single_line=short_blocks,
                    ),
                )
                _, stash_out = _parse_source(out)
                assert len(stash_in.comments) == len(stash_out.comments)

    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    def test_idempotency_short_blocks_and_align_pipes(self, grammar_file: Path):
        """Formatting with short blocks and align_pipes_with_colon is idempotent."""
        from lark_parser_formatter.config import FormatterConfig

        cfg = FormatterConfig(
            allow_short_blocks_on_a_single_line=True,
            align_pipes_with_colon=True,
            grouped_alignments=True,
        )
        source = grammar_file.read_text(encoding="utf-8")
        once = format_text(source, cfg)
        twice = format_text(once, cfg)
        assert once == twice, f"{grammar_file.name} not idempotent with short_blocks + align_pipes_with_colon"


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

    @pytest.mark.parametrize("grammar_file", _lark_files(), ids=lambda p: p.name)
    def test_semantic_equivalence_standalone_grammars(self, grammar_file: Path):
        """Formatting must preserve rules, terminals, and ignores for compilable grammars."""
        from lark import Lark

        from lark_parser_formatter.config import FormatterConfig

        source = grammar_file.read_text(encoding="utf-8")
        try:
            orig_parser = Lark(source, parser="earley")
        except Exception:
            pytest.skip(f"{grammar_file.name} requires external imports to compile standalone")

        def signature(parser: Lark):
            rules = sorted(
                (
                    str(r.origin),
                    tuple(str(x) for x in r.expansion),
                    r.alias,
                    r.options.priority if r.options else None,
                )
                for r in parser.rules
            )
            terms = sorted((t.name, t.pattern.value, t.priority) for t in parser.terminals)
            ignores = sorted(parser.ignore_tokens)
            return rules, terms, ignores

        orig_sig = signature(orig_parser)
        for lift in (True, False):
            formatted = format_text(source, FormatterConfig(lift_inline_comments=lift))
            fmt_parser = Lark(formatted, parser="earley")
            assert signature(fmt_parser) == orig_sig, f"Semantic diff in {grammar_file.name} (lift={lift})"
