"""Exceptions raised by lark-parser-formatter."""

from __future__ import annotations


class FormatterError(Exception):
    """Base exception for lark-parser-formatter."""


class FormatterSyntaxError(FormatterError):
    """Raised when the input ``.lark`` source contains a syntax or lexical error."""

    def __init__(self, message: str, line: int | None = None, column: int | None = None) -> None:
        super().__init__(message)
        self.line = line
        self.column = column
