"""
Tests for __main__.py — python -m lark_parser_formatter entry point.

Covers:
- Module can be invoked via `python -m lark_parser_formatter`
- Running with no args prints usage and exits 0
- py.typed marker file is present in the package
"""

import subprocess
import sys


class TestMainEntrypoint:
    def test_no_args_exits_zero(self):
        """python -m lark_parser_formatter with no args exits 0."""
        result = subprocess.run(
            [sys.executable, "-m", "lark_parser_formatter"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "No files provided" in result.stdout

    def test_help_flag(self):
        """--help exits 0 and prints usage."""
        result = subprocess.run(
            [sys.executable, "-m", "lark_parser_formatter", "--help"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0
        assert "Usage" in result.stdout or "usage" in result.stdout.lower()

    def test_module_importable(self):
        """__main__ module is importable without side-effects."""
        result = subprocess.run(
            [sys.executable, "-c", "import lark_parser_formatter.__main__"],
            capture_output=True,
            text=True,
        )
        assert result.returncode == 0


class TestPyTyped:
    def test_py_typed_marker_exists(self):
        """py.typed marker is present in the installed package."""
        from pathlib import Path

        import lark_parser_formatter

        pkg_dir = Path(lark_parser_formatter.__file__).parent
        assert (pkg_dir / "py.typed").exists(), "py.typed marker missing from package"
