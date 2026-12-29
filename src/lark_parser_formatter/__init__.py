"""Lark Parser Formatter.

A code formatter for Lark grammar files, providing syntactical parity
with tools like Antlr4Formatter.
"""

__version__ = "0.4.1"

from .api import RangeEdit, compute_range_edit, format_fragment, format_range, format_text
from .config import FormatterConfig
from .exceptions import FormatterError, FormatterSyntaxError

__all__ = [
    "__version__",
    "FormatterConfig",
    "FormatterError",
    "FormatterSyntaxError",
    "RangeEdit",
    "compute_range_edit",
    "format_fragment",
    "format_range",
    "format_text",
]
