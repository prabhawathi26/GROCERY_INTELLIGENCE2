"""Common formatting, math, and sanitization helper functions."""

from __future__ import annotations

import re


def safe_divide(numerator: float, denominator: float, default: float = 0.0) -> float:
    """Safely divide two numbers, returning ``default`` when denominator is zero."""
    if denominator == 0 or denominator is None:
        return default
    return float(numerator) / float(denominator)


def format_currency(value: float | int | None, symbol: str = "$") -> str:
    """Format a numeric amount as currency."""
    if value is None:
        return f"{symbol}0.00"
    val = float(value)
    if val < 0:
        return f"-{symbol}{abs(val):,.2f}"
    return f"{symbol}{val:,.2f}"


def format_number(value: float | int | None, decimals: int = 0) -> str:
    """Format numbers with thousand separators."""
    if value is None:
        return "0"
    if decimals == 0:
        return f"{round(float(value)):,}"
    return f"{float(value):,.{decimals}f}"


def format_percentage(value: float | None, decimals: int = 1) -> str:
    """Format a percentage number."""
    if value is None:
        return "0.0%"
    return f"{float(value):.{decimals}f}%"


def normalize_sku(sku: str) -> str:
    """Normalize SKU strings to uppercase trimmed alphanumeric-dash identifiers."""
    cleaned = re.sub(r"\s+", "-", sku.strip().upper())
    return cleaned


def sanitize_filename(filename: str) -> str:
    """Strip unsafe path characters from a filename to prevent path traversal."""
    basename = re.sub(r"[\\/:*?\"<>|]+", "_", filename).strip(". ")
    return basename or "export_file"
