"""Utility functions for EXIF data conversion and formatting."""

from __future__ import annotations

import struct
from datetime import datetime
from fractions import Fraction
from typing import Optional, Union


# ──────────────────────────────────────────────
# GPS coordinate conversions
# ──────────────────────────────────────────────

def dms_to_decimal(degrees: float, minutes: float, seconds: float, ref: str = "N") -> float:
    """Convert DMS (degrees, minutes, seconds) to decimal degrees."""
    decimal = degrees + minutes / 60.0 + seconds / 3600.0
    if ref in ("S", "W"):
        decimal = -decimal
    return round(decimal, 8)


def decimal_to_dms(decimal: float) -> tuple[int, int, float]:
    """Convert decimal degrees to DMS (degrees, minutes, seconds)."""
    is_negative = decimal < 0
    decimal = abs(decimal)
    degrees = int(decimal)
    minutes_float = (decimal - degrees) * 60
    minutes = int(minutes_float)
    seconds = round((minutes_float - minutes) * 60, 4)
    return degrees, minutes, seconds


def parse_gps_coordinate(coord_tuple: tuple, ref: str) -> Optional[float]:
    """Parse EXIF GPS coordinate tuple to decimal degrees."""
    try:
        if len(coord_tuple) == 3:
            d = _rational_to_float(coord_tuple[0])
            m = _rational_to_float(coord_tuple[1])
            s = _rational_to_float(coord_tuple[2])
            return dms_to_decimal(d, m, s, ref)
    except (TypeError, ValueError, ZeroDivisionError):
        pass
    return None


# ──────────────────────────────────────────────
# Rational / numeric helpers
# ──────────────────────────────────────────────

def _rational_to_float(value) -> float:
    """Convert various EXIF rational number formats to float."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, tuple) and len(value) == 2:
        if value[1] == 0:
            return 0.0
        return value[0] / value[1]
    if isinstance(value, bytes) and len(value) == 8:
        num, den = struct.unpack("<II", value)
        return num / den if den else 0.0
    if isinstance(value, Fraction):
        return float(value)
    return float(value)


def rational_to_str(value) -> Optional[str]:
    """Convert EXIF rational value to a readable string."""
    try:
        f = _rational_to_float(value)
        if f == 0:
            return "0"
        if f < 1:
            frac = Fraction(f).limit_denominator(8000)
            return str(frac)
        return f"{f:.2f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return None


# ──────────────────────────────────────────────
# Formatting helpers
# ──────────────────────────────────────────────

def format_exposure(speed_value) -> Optional[str]:
    """Format shutter speed to human-readable string like '1/250'."""
    try:
        val = _rational_to_float(speed_value)
        if val <= 0:
            return None
        if val >= 1:
            return f"{val:.1f}s"
        frac = Fraction(val).limit_denominator(8000)
        return f"{frac.numerator}/{frac.denominator}s"
    except (TypeError, ValueError):
        return None


def format_focal_length(value) -> Optional[str]:
    """Format focal length value to 'XXmm' string."""
    try:
        val = _rational_to_float(value)
        if val <= 0:
            return None
        if val == int(val):
            return f"{int(val)}mm"
        return f"{val:.1f}mm"
    except (TypeError, ValueError):
        return None


def format_aperture(value) -> Optional[str]:
    """Format aperture value to 'f/X.X' string."""
    try:
        val = _rational_to_float(value)
        if val <= 0:
            return None
        return f"f/{val:.1f}"
    except (TypeError, ValueError):
        return None


def format_file_size(size_bytes: int) -> str:
    """Format file size in bytes to human-readable string."""
    for unit in ["B", "KB", "MB", "GB"]:
        if size_bytes < 1024:
            return f"{size_bytes:.1f} {unit}"
        size_bytes /= 1024
    return f"{size_bytes:.1f} TB"


# ──────────────────────────────────────────────
# Date/time parsing
# ──────────────────────────────────────────────

EXIF_DATE_FORMATS = [
    "%Y:%m:%d %H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y:%m:%d",
    "%Y-%m-%d",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%dT%H:%M:%S%z",
]


def parse_exif_datetime(dt_string: Union[str, bytes, None]) -> Optional[datetime]:
    """Parse EXIF datetime string to datetime object."""
    if dt_string is None:
        return None
    if isinstance(dt_string, bytes):
        dt_string = dt_string.decode("utf-8", errors="ignore")
    dt_string = dt_string.strip().rstrip("\x00")
    if not dt_string:
        return None
    for fmt in EXIF_DATE_FORMATS:
        try:
            return datetime.strptime(dt_string, fmt)
        except ValueError:
            continue
    return None


# ──────────────────────────────────────────────
# EXIF tag name lookups
# ──────────────────────────────────────────────

ORIENTATION_MAP = {
    1: "Normal",
    2: "Mirrored horizontal",
    3: "Rotated 180°",
    4: "Mirrored vertical",
    5: "Mirrored horizontal, rotated 270°",
    6: "Rotated 90° CW",
    7: "Mirrored horizontal, rotated 90°",
    8: "Rotated 270° CW",
}

EXPOSURE_PROGRAM_MAP = {
    0: "Not defined",
    1: "Manual",
    2: "Normal program",
    3: "Aperture priority",
    4: "Shutter priority",
    5: "Creative program",
    6: "Action program",
    7: "Portrait mode",
    8: "Landscape mode",
}

METERING_MODE_MAP = {
    0: "Unknown",
    1: "Average",
    2: "Center Weighted Average",
    3: "Spot",
    4: "Multi Spot",
    5: "Pattern",
    6: "Partial",
    255: "Other",
}

FLASH_MAP = {
    0x0: "No Flash",
    0x1: "Fired",
    0x5: "Fired, Return not detected",
    0x7: "Fired, Return detected",
    0x8: "On, Did not fire",
    0x9: "On, Fired",
    0xD: "On, Return not detected",
    0xF: "On, Return detected",
    0x10: "Off, Did not fire",
    0x14: "Off, Did not fire, Return not detected",
    0x18: "Auto, Did not fire",
    0x19: "Auto, Fired",
    0x1D: "Auto, Fired, Return not detected",
    0x1F: "Auto, Fired, Return detected",
    0x20: "No flash function",
    0x30: "Off, No flash function",
    0x41: "Fired, Red-eye reduction",
    0x45: "Fired, Red-eye reduction, Return not detected",
    0x47: "Fired, Red-eye reduction, Return detected",
    0x49: "On, Red-eye reduction",
    0x4D: "On, Red-eye reduction, Return not detected",
    0x4F: "On, Red-eye reduction, Return detected",
    0x58: "Auto, Did not fire, Red-eye reduction",
    0x59: "Auto, Fired, Red-eye reduction",
    0x5D: "Auto, Fired, Red-eye reduction, Return not detected",
    0x5F: "Auto, Fired, Red-eye reduction, Return detected",
}

WHITE_BALANCE_MAP = {
    0: "Auto",
    1: "Manual",
}

COLOR_SPACE_MAP = {
    1: "sRGB",
    2: "Adobe RGB",
    65535: "Uncalibrated",
}

SCENE_TYPE_MAP = {
    1: "Directly photographed",
}

LIGHT_SOURCE_MAP = {
    0: "Unknown",
    1: "Daylight",
    2: "Fluorescent",
    3: "Tungsten (Incandescent)",
    4: "Flash",
    9: "Fine Weather",
    10: "Cloudy Weather",
    11: "Shade",
    12: "Daylight Fluorescent",
    13: "Day White Fluorescent",
    14: "Cool White Fluorescent",
    15: "White Fluorescent",
    16: "Warm White Fluorescent",
    17: "Standard Light A",
    18: "Standard Light B",
    19: "Standard Light C",
    20: "D55",
    21: "D65",
    22: "D75",
    23: "D50",
    24: "ISO Studio Tungsten",
    255: "Other",
}


def decode_value(value) -> str:
    """Decode EXIF value to a clean string."""
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8", errors="ignore").strip().rstrip("\x00")
        except Exception:
            return repr(value)
    if isinstance(value, tuple) and len(value) == 2 and isinstance(value[1], int):
        try:
            return str(_rational_to_float(value))
        except Exception:
            pass
    return str(value)
