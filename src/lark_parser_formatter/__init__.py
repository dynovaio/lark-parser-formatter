"""Lark Parser Formatter.

A code formatter for Lark grammar files, providing syntactical parity
with tools like Antlr4Formatter.
"""

__version__ = "0.0.0"

from .api import FormatterConfig, format_text

__all__ = ["__version__", "format_text", "FormatterConfig"]
