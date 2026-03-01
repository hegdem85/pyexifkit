"""
ExifKit - A comprehensive Python library for EXIF data extraction and manipulation.

Features:
    - Extract all EXIF metadata from images (JPEG, TIFF, PNG, WebP, HEIC)
    - Read GPS coordinates and convert to human-readable addresses
    - Extract camera & lens information
    - Read/write EXIF tags
    - Remove EXIF data for privacy (strip metadata)
    - Compare EXIF data between images
    - Export EXIF data to JSON, CSV, dict
    - Generate image reports with thumbnails
    - Batch processing support
    - EXIF-based image sorting/renaming
"""

from exifkit.core import ExifKit
from exifkit.models import ExifData, GPSInfo, CameraInfo, ImageInfo
from exifkit.utils import (
    dms_to_decimal,
    decimal_to_dms,
    format_exposure,
    format_focal_length,
)

__version__ = "1.0.0"
__all__ = [
    "ExifKit",
    "ExifData",
    "GPSInfo",
    "CameraInfo",
    "ImageInfo",
    "dms_to_decimal",
    "decimal_to_dms",
    "format_exposure",
    "format_focal_length",
]
