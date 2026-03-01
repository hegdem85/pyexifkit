"""Data models for structured EXIF data representation."""

from __future__ import annotations

import json
from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Any, Optional


@dataclass
class GPSInfo:
    """GPS coordinate information extracted from EXIF data."""

    latitude: Optional[float] = None
    longitude: Optional[float] = None
    altitude: Optional[float] = None
    altitude_ref: Optional[str] = None  # "Above Sea Level" or "Below Sea Level"
    latitude_ref: Optional[str] = None  # "N" or "S"
    longitude_ref: Optional[str] = None  # "E" or "W"
    timestamp: Optional[str] = None
    speed: Optional[float] = None
    speed_ref: Optional[str] = None  # "K" km/h, "M" mph, "N" knots
    direction: Optional[float] = None
    direction_ref: Optional[str] = None  # "T" true, "M" magnetic

    @property
    def is_valid(self) -> bool:
        return self.latitude is not None and self.longitude is not None

    @property
    def coordinates(self) -> Optional[tuple[float, float]]:
        if self.is_valid:
            return (self.latitude, self.longitude)
        return None

    @property
    def google_maps_url(self) -> Optional[str]:
        if self.is_valid:
            return f"https://www.google.com/maps?q={self.latitude},{self.longitude}"
        return None

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class CameraInfo:
    """Camera and lens information."""

    make: Optional[str] = None
    model: Optional[str] = None
    lens_make: Optional[str] = None
    lens_model: Optional[str] = None
    serial_number: Optional[str] = None
    lens_serial_number: Optional[str] = None
    firmware: Optional[str] = None

    @property
    def camera_name(self) -> str:
        parts = [p for p in [self.make, self.model] if p]
        return " ".join(parts) if parts else "Unknown Camera"

    @property
    def lens_name(self) -> str:
        parts = [p for p in [self.lens_make, self.lens_model] if p]
        return " ".join(parts) if parts else "Unknown Lens"

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ExposureInfo:
    """Exposure and shooting settings."""

    aperture: Optional[float] = None  # f-number
    shutter_speed: Optional[str] = None  # e.g., "1/250"
    shutter_speed_value: Optional[float] = None  # in seconds
    iso: Optional[int] = None
    focal_length: Optional[float] = None  # mm
    focal_length_35mm: Optional[float] = None  # mm equivalent
    exposure_compensation: Optional[float] = None  # EV
    exposure_mode: Optional[str] = None  # Auto, Manual, etc.
    exposure_program: Optional[str] = None
    metering_mode: Optional[str] = None
    flash: Optional[str] = None
    white_balance: Optional[str] = None
    scene_type: Optional[str] = None
    light_source: Optional[str] = None

    @property
    def exposure_triangle(self) -> str:
        parts = []
        if self.aperture:
            parts.append(f"f/{self.aperture}")
        if self.shutter_speed:
            parts.append(self.shutter_speed)
        if self.iso:
            parts.append(f"ISO {self.iso}")
        return " | ".join(parts) if parts else "Unknown"

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class ImageInfo:
    """Basic image information."""

    width: Optional[int] = None
    height: Optional[int] = None
    orientation: Optional[int] = None
    orientation_desc: Optional[str] = None
    color_space: Optional[str] = None
    bits_per_sample: Optional[int] = None
    compression: Optional[str] = None
    x_resolution: Optional[float] = None
    y_resolution: Optional[float] = None
    resolution_unit: Optional[str] = None
    file_size: Optional[int] = None  # bytes
    file_name: Optional[str] = None
    file_format: Optional[str] = None

    @property
    def resolution(self) -> Optional[str]:
        if self.width and self.height:
            return f"{self.width}x{self.height}"
        return None

    @property
    def megapixels(self) -> Optional[float]:
        if self.width and self.height:
            return round((self.width * self.height) / 1_000_000, 1)
        return None

    @property
    def file_size_human(self) -> Optional[str]:
        if self.file_size is None:
            return None
        size = self.file_size
        for unit in ["B", "KB", "MB", "GB"]:
            if size < 1024:
                return f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} TB"

    def to_dict(self) -> dict:
        return {k: v for k, v in asdict(self).items() if v is not None}


@dataclass
class DateTimeInfo:
    """Date and time information from EXIF."""

    date_taken: Optional[datetime] = None
    date_digitized: Optional[datetime] = None
    date_modified: Optional[datetime] = None
    subsec_time: Optional[str] = None
    timezone_offset: Optional[str] = None

    @property
    def best_date(self) -> Optional[datetime]:
        return self.date_taken or self.date_digitized or self.date_modified

    def to_dict(self) -> dict:
        result = {}
        for key, val in asdict(self).items():
            if val is not None:
                if isinstance(val, datetime):
                    result[key] = val.isoformat()
                else:
                    result[key] = val
        return result


@dataclass
class ExifData:
    """Complete EXIF data container with all parsed information."""

    gps: GPSInfo = field(default_factory=GPSInfo)
    camera: CameraInfo = field(default_factory=CameraInfo)
    exposure: ExposureInfo = field(default_factory=ExposureInfo)
    image: ImageInfo = field(default_factory=ImageInfo)
    datetime_info: DateTimeInfo = field(default_factory=DateTimeInfo)
    software: Optional[str] = None
    artist: Optional[str] = None
    copyright: Optional[str] = None
    description: Optional[str] = None
    user_comment: Optional[str] = None
    raw_exif: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """Convert all EXIF data to a flat dictionary."""
        result = {
            "gps": self.gps.to_dict(),
            "camera": self.camera.to_dict(),
            "exposure": self.exposure.to_dict(),
            "image": self.image.to_dict(),
            "datetime": self.datetime_info.to_dict(),
        }
        for key in ["software", "artist", "copyright", "description", "user_comment"]:
            val = getattr(self, key)
            if val is not None:
                result[key] = val
        return result

    def to_json(self, indent: int = 2) -> str:
        """Convert EXIF data to formatted JSON string."""
        return json.dumps(self.to_dict(), indent=indent, default=str)

    def summary(self) -> str:
        """Generate a human-readable summary of the EXIF data."""
        lines = []
        lines.append("=" * 60)
        lines.append("EXIF DATA SUMMARY")
        lines.append("=" * 60)

        if self.image.file_name:
            lines.append(f"File: {self.image.file_name}")
        if self.image.resolution:
            lines.append(
                f"Resolution: {self.image.resolution} "
                f"({self.image.megapixels} MP)"
            )
        if self.image.file_size_human:
            lines.append(f"Size: {self.image.file_size_human}")

        lines.append("")
        lines.append(f"Camera: {self.camera.camera_name}")
        lines.append(f"Lens: {self.camera.lens_name}")

        lines.append("")
        lines.append(f"Exposure: {self.exposure.exposure_triangle}")
        if self.exposure.focal_length:
            fl = f"{self.exposure.focal_length}mm"
            if self.exposure.focal_length_35mm:
                fl += f" (35mm equiv: {self.exposure.focal_length_35mm}mm)"
            lines.append(f"Focal Length: {fl}")

        if self.datetime_info.best_date:
            lines.append("")
            lines.append(f"Date Taken: {self.datetime_info.best_date}")

        if self.gps.is_valid:
            lines.append("")
            lines.append(f"GPS: {self.gps.latitude:.6f}, {self.gps.longitude:.6f}")
            if self.gps.altitude:
                lines.append(f"Altitude: {self.gps.altitude:.1f}m")
            lines.append(f"Maps: {self.gps.google_maps_url}")

        if self.software:
            lines.append("")
            lines.append(f"Software: {self.software}")

        lines.append("=" * 60)
        return "\n".join(lines)

    def __str__(self) -> str:
        return self.summary()
