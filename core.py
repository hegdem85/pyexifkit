"""Core ExifKit class for EXIF extraction, manipulation, and analysis."""

from __future__ import annotations

import csv
import io
import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Union

from PIL import Image
from PIL.ExifTags import TAGS, GPSTAGS, IFD

from exifkit.models import (
    ExifData,
    GPSInfo,
    CameraInfo,
    ExposureInfo,
    ImageInfo,
    DateTimeInfo,
)
from exifkit.utils import (
    parse_gps_coordinate,
    _rational_to_float,
    parse_exif_datetime,
    format_exposure,
    decode_value,
    ORIENTATION_MAP,
    EXPOSURE_PROGRAM_MAP,
    METERING_MODE_MAP,
    FLASH_MAP,
    WHITE_BALANCE_MAP,
    COLOR_SPACE_MAP,
    SCENE_TYPE_MAP,
    LIGHT_SOURCE_MAP,
)


SUPPORTED_FORMATS = {".jpg", ".jpeg", ".tif", ".tiff", ".png", ".webp", ".heic", ".heif"}


class ExifKit:
    """
    Comprehensive EXIF data toolkit.

    Usage:
        kit = ExifKit("photo.jpg")
        data = kit.extract()
        print(data.summary())
        print(data.to_json())

        # GPS
        if data.gps.is_valid:
            print(data.gps.google_maps_url)

        # Strip metadata for privacy
        kit.strip_exif("photo_clean.jpg")

        # Compare two images
        diff = ExifKit.compare("img1.jpg", "img2.jpg")

        # Batch processing
        results = ExifKit.batch_extract("/path/to/photos")
    """

    def __init__(self, filepath: Union[str, Path]):
        self.filepath = Path(filepath).resolve()
        if not self.filepath.exists():
            raise FileNotFoundError(f"File not found: {self.filepath}")
        if self.filepath.suffix.lower() not in SUPPORTED_FORMATS:
            raise ValueError(
                f"Unsupported format: {self.filepath.suffix}. "
                f"Supported: {', '.join(sorted(SUPPORTED_FORMATS))}"
            )
        self._image: Optional[Image.Image] = None
        self._raw_exif: Optional[dict] = None
        self._exif_data: Optional[ExifData] = None

    # ──────────────────────────────────────────────
    # Core extraction
    # ──────────────────────────────────────────────

    def _open_image(self) -> Image.Image:
        if self._image is None:
            self._image = Image.open(self.filepath)
        return self._image

    def _get_raw_exif(self) -> dict:
        """Extract raw EXIF data as a tag-name → value dictionary."""
        if self._raw_exif is not None:
            return self._raw_exif

        img = self._open_image()
        raw = {}

        # Standard EXIF
        exif_data = img.getexif()
        if exif_data:
            for tag_id, value in exif_data.items():
                tag_name = TAGS.get(tag_id, f"Tag_{tag_id}")
                raw[tag_name] = value

            # EXIF IFD (contains most shooting info)
            try:
                exif_ifd = exif_data.get_ifd(IFD.Exif)
                for tag_id, value in exif_ifd.items():
                    tag_name = TAGS.get(tag_id, f"ExifTag_{tag_id}")
                    raw[tag_name] = value
            except Exception:
                pass

            # GPS IFD
            try:
                gps_ifd = exif_data.get_ifd(IFD.GPSInfo)
                gps_data = {}
                for tag_id, value in gps_ifd.items():
                    tag_name = GPSTAGS.get(tag_id, f"GPSTag_{tag_id}")
                    gps_data[tag_name] = value
                raw["GPSData"] = gps_data
            except Exception:
                pass

        self._raw_exif = raw
        return raw

    def extract(self) -> ExifData:
        """Extract and parse all EXIF data into structured objects."""
        if self._exif_data is not None:
            return self._exif_data

        raw = self._get_raw_exif()
        img = self._open_image()

        exif = ExifData(
            gps=self._parse_gps(raw),
            camera=self._parse_camera(raw),
            exposure=self._parse_exposure(raw),
            image=self._parse_image_info(raw, img),
            datetime_info=self._parse_datetime(raw),
            software=self._get_str(raw, "Software"),
            artist=self._get_str(raw, "Artist"),
            copyright=self._get_str(raw, "Copyright"),
            description=self._get_str(raw, "ImageDescription"),
            user_comment=self._get_str(raw, "UserComment"),
            raw_exif=self._serialize_raw(raw),
        )
        self._exif_data = exif
        return exif

    # ──────────────────────────────────────────────
    # Parsers
    # ──────────────────────────────────────────────

    def _parse_gps(self, raw: dict) -> GPSInfo:
        gps_data = raw.get("GPSData", {})
        if not gps_data:
            return GPSInfo()

        lat = parse_gps_coordinate(
            gps_data.get("GPSLatitude", ()),
            gps_data.get("GPSLatitudeRef", "N"),
        )
        lon = parse_gps_coordinate(
            gps_data.get("GPSLongitude", ()),
            gps_data.get("GPSLongitudeRef", "E"),
        )

        altitude = None
        alt_val = gps_data.get("GPSAltitude")
        if alt_val is not None:
            try:
                altitude = _rational_to_float(alt_val)
                alt_ref = gps_data.get("GPSAltitudeRef", 0)
                if isinstance(alt_ref, int) and alt_ref == 1:
                    altitude = -altitude
            except (TypeError, ValueError):
                pass

        speed = None
        speed_val = gps_data.get("GPSSpeed")
        if speed_val is not None:
            try:
                speed = _rational_to_float(speed_val)
            except (TypeError, ValueError):
                pass

        direction = None
        dir_val = gps_data.get("GPSImgDirection")
        if dir_val is not None:
            try:
                direction = _rational_to_float(dir_val)
            except (TypeError, ValueError):
                pass

        return GPSInfo(
            latitude=lat,
            longitude=lon,
            altitude=altitude,
            altitude_ref="Below Sea Level" if (gps_data.get("GPSAltitudeRef", 0) == 1) else "Above Sea Level",
            latitude_ref=gps_data.get("GPSLatitudeRef"),
            longitude_ref=gps_data.get("GPSLongitudeRef"),
            timestamp=str(gps_data.get("GPSTimeStamp", "")),
            speed=speed,
            speed_ref=gps_data.get("GPSSpeedRef"),
            direction=direction,
            direction_ref=gps_data.get("GPSImgDirectionRef"),
        )

    def _parse_camera(self, raw: dict) -> CameraInfo:
        return CameraInfo(
            make=self._get_str(raw, "Make"),
            model=self._get_str(raw, "Model"),
            lens_make=self._get_str(raw, "LensMake"),
            lens_model=self._get_str(raw, "LensModel"),
            serial_number=self._get_str(raw, "BodySerialNumber"),
            lens_serial_number=self._get_str(raw, "LensSerialNumber"),
            firmware=self._get_str(raw, "Software"),
        )

    def _parse_exposure(self, raw: dict) -> ExposureInfo:
        aperture = self._get_rational(raw, "FNumber")
        shutter = self._get_rational(raw, "ExposureTime")
        iso = raw.get("ISOSpeedRatings") or raw.get("PhotographicSensitivity")

        shutter_str = None
        if shutter is not None:
            shutter_str = format_exposure(shutter) if isinstance(shutter, (tuple, int, float)) else str(shutter)
            if shutter_str is None and shutter is not None:
                try:
                    sv = _rational_to_float(shutter) if not isinstance(shutter, float) else shutter
                    if sv < 1:
                        from fractions import Fraction
                        f = Fraction(sv).limit_denominator(8000)
                        shutter_str = f"{f.numerator}/{f.denominator}s"
                    else:
                        shutter_str = f"{sv:.1f}s"
                except Exception:
                    shutter_str = str(shutter)

        shutter_value = None
        if shutter is not None:
            try:
                shutter_value = _rational_to_float(shutter) if not isinstance(shutter, float) else shutter
            except Exception:
                pass

        focal = self._get_rational(raw, "FocalLength")
        focal_35 = raw.get("FocalLengthIn35mmFilm")
        exp_comp = self._get_rational(raw, "ExposureBiasValue")
        exp_program = raw.get("ExposureProgram")
        metering = raw.get("MeteringMode")
        flash = raw.get("Flash")
        wb = raw.get("WhiteBalance")
        scene = raw.get("SceneType")
        light = raw.get("LightSource")
        exp_mode = raw.get("ExposureMode")

        return ExposureInfo(
            aperture=aperture,
            shutter_speed=shutter_str,
            shutter_speed_value=shutter_value,
            iso=int(iso) if iso else None,
            focal_length=focal,
            focal_length_35mm=int(focal_35) if focal_35 else None,
            exposure_compensation=exp_comp,
            exposure_mode={0: "Auto", 1: "Manual", 2: "Auto Bracket"}.get(exp_mode) if exp_mode is not None else None,
            exposure_program=EXPOSURE_PROGRAM_MAP.get(exp_program) if exp_program is not None else None,
            metering_mode=METERING_MODE_MAP.get(metering) if metering is not None else None,
            flash=FLASH_MAP.get(flash) if flash is not None else None,
            white_balance=WHITE_BALANCE_MAP.get(wb) if wb is not None else None,
            scene_type=SCENE_TYPE_MAP.get(scene) if scene is not None else None,
            light_source=LIGHT_SOURCE_MAP.get(light) if light is not None else None,
        )

    def _parse_image_info(self, raw: dict, img: Image.Image) -> ImageInfo:
        orientation = raw.get("Orientation")
        x_res = self._get_rational(raw, "XResolution")
        y_res = self._get_rational(raw, "YResolution")
        res_unit_val = raw.get("ResolutionUnit")
        res_unit = {1: "No unit", 2: "inches", 3: "centimeters"}.get(res_unit_val)
        color_space = raw.get("ColorSpace")

        return ImageInfo(
            width=img.width,
            height=img.height,
            orientation=orientation,
            orientation_desc=ORIENTATION_MAP.get(orientation) if orientation else None,
            color_space=COLOR_SPACE_MAP.get(color_space) if color_space is not None else None,
            bits_per_sample=raw.get("BitsPerSample"),
            compression=str(raw.get("Compression", "")),
            x_resolution=x_res,
            y_resolution=y_res,
            resolution_unit=res_unit,
            file_size=self.filepath.stat().st_size,
            file_name=self.filepath.name,
            file_format=img.format,
        )

    def _parse_datetime(self, raw: dict) -> DateTimeInfo:
        return DateTimeInfo(
            date_taken=parse_exif_datetime(raw.get("DateTimeOriginal")),
            date_digitized=parse_exif_datetime(raw.get("DateTimeDigitized")),
            date_modified=parse_exif_datetime(raw.get("DateTime")),
            subsec_time=self._get_str(raw, "SubsecTime"),
            timezone_offset=self._get_str(raw, "OffsetTimeOriginal"),
        )

    # ──────────────────────────────────────────────
    # Value extraction helpers
    # ──────────────────────────────────────────────

    @staticmethod
    def _get_str(raw: dict, key: str) -> Optional[str]:
        val = raw.get(key)
        if val is None:
            return None
        if isinstance(val, bytes):
            val = val.decode("utf-8", errors="ignore").strip().rstrip("\x00")
        else:
            val = str(val).strip()
        return val if val else None

    @staticmethod
    def _get_rational(raw: dict, key: str) -> Optional[float]:
        val = raw.get(key)
        if val is None:
            return None
        try:
            return round(_rational_to_float(val), 4)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _serialize_raw(raw: dict) -> dict:
        """Make raw EXIF dict JSON-serializable."""
        result = {}
        for k, v in raw.items():
            if k == "GPSData":
                gps = {}
                for gk, gv in v.items():
                    gps[gk] = decode_value(gv) if not isinstance(gv, (int, float, str)) else gv
                result[k] = gps
            elif isinstance(v, bytes):
                if len(v) > 100:
                    result[k] = f"<binary {len(v)} bytes>"
                else:
                    result[k] = decode_value(v)
            elif isinstance(v, (int, float, str, bool)):
                result[k] = v
            elif isinstance(v, tuple):
                result[k] = str(v)
            else:
                result[k] = str(v)
        return result

    # ──────────────────────────────────────────────
    # EXIF modification
    # ──────────────────────────────────────────────

    def strip_exif(self, output_path: Optional[Union[str, Path]] = None) -> Path:
        """
        Remove all EXIF data from the image (privacy protection).

        Args:
            output_path: Where to save. If None, overwrites the original.

        Returns:
            Path to the cleaned image.
        """
        img = self._open_image()
        clean = Image.new(img.mode, img.size)
        clean.putdata(list(img.getdata()))

        out = Path(output_path) if output_path else self.filepath
        fmt = img.format or "JPEG"
        save_kwargs = {}
        if fmt.upper() in ("JPEG", "JPG"):
            save_kwargs["quality"] = 95
        clean.save(out, format=fmt, **save_kwargs)
        return out.resolve()

    def copy_exif_to(
        self, target_path: Union[str, Path], output_path: Optional[Union[str, Path]] = None
    ) -> Path:
        """
        Copy EXIF from this image to another image.

        Args:
            target_path: Image to copy EXIF to.
            output_path: Where to save. If None, overwrites target.

        Returns:
            Path to the output image.
        """
        try:
            import piexif
        except ImportError:
            raise ImportError("piexif is required for copy_exif_to. Install with: pip install piexif")

        src_img = self._open_image()
        exif_bytes = src_img.info.get("exif", b"")
        if not exif_bytes:
            raise ValueError("Source image has no EXIF data to copy")

        target = Path(target_path)
        out = Path(output_path) if output_path else target

        target_img = Image.open(target)
        target_img.save(out, exif=exif_bytes)
        return out.resolve()

    def auto_orient(self, output_path: Optional[Union[str, Path]] = None) -> Path:
        """
        Auto-rotate image based on EXIF orientation tag.

        Args:
            output_path: Where to save. If None, overwrites the original.

        Returns:
            Path to the oriented image.
        """
        from PIL import ImageOps

        img = self._open_image()
        oriented = ImageOps.exif_transpose(img)
        out = Path(output_path) if output_path else self.filepath
        fmt = img.format or "JPEG"
        oriented.save(out, format=fmt)
        return out.resolve()

    # ──────────────────────────────────────────────
    # Export methods
    # ──────────────────────────────────────────────

    def to_json(self, output_path: Optional[Union[str, Path]] = None, indent: int = 2) -> str:
        """Export EXIF data as JSON. Optionally save to file."""
        data = self.extract()
        json_str = data.to_json(indent=indent)
        if output_path:
            Path(output_path).write_text(json_str, encoding="utf-8")
        return json_str

    def to_csv_row(self) -> dict:
        """Return a flat dictionary suitable for CSV export."""
        data = self.extract()
        row = {"file": str(self.filepath)}
        d = data.to_dict()

        for section_name, section_data in d.items():
            if isinstance(section_data, dict):
                for k, v in section_data.items():
                    row[f"{section_name}.{k}"] = v
            else:
                row[section_name] = section_data
        return row

    # ──────────────────────────────────────────────
    # Static / class methods
    # ──────────────────────────────────────────────

    @staticmethod
    def compare(
        filepath1: Union[str, Path],
        filepath2: Union[str, Path],
    ) -> dict:
        """
        Compare EXIF data between two images.

        Returns:
            Dict with 'common', 'only_in_first', 'only_in_second', 'different' keys.
        """
        kit1 = ExifKit(filepath1)
        kit2 = ExifKit(filepath2)
        d1 = kit1.extract().to_dict()
        d2 = kit2.extract().to_dict()

        flat1 = _flatten_dict(d1, prefix="")
        flat2 = _flatten_dict(d2, prefix="")

        keys1 = set(flat1.keys())
        keys2 = set(flat2.keys())

        common = {}
        different = {}
        for k in keys1 & keys2:
            if flat1[k] == flat2[k]:
                common[k] = flat1[k]
            else:
                different[k] = {"file1": flat1[k], "file2": flat2[k]}

        only_first = {k: flat1[k] for k in keys1 - keys2}
        only_second = {k: flat2[k] for k in keys2 - keys1}

        return {
            "common": common,
            "different": different,
            "only_in_first": only_first,
            "only_in_second": only_second,
        }

    @staticmethod
    def batch_extract(
        directory: Union[str, Path],
        recursive: bool = True,
    ) -> list[ExifData]:
        """
        Extract EXIF from all supported images in a directory.

        Args:
            directory: Path to scan.
            recursive: Whether to scan subdirectories.

        Returns:
            List of ExifData objects.
        """
        directory = Path(directory)
        if not directory.is_dir():
            raise NotADirectoryError(f"Not a directory: {directory}")

        results = []
        pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(pattern)):
            if p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS:
                try:
                    kit = ExifKit(p)
                    results.append(kit.extract())
                except Exception as e:
                    print(f"Warning: Failed to process {p}: {e}")
        return results

    @staticmethod
    def batch_to_csv(
        directory: Union[str, Path],
        output_csv: Union[str, Path],
        recursive: bool = True,
    ) -> Path:
        """
        Export EXIF data from all images in a directory to a CSV file.

        Returns:
            Path to the output CSV.
        """
        directory = Path(directory)
        output_csv = Path(output_csv)

        rows = []
        pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(pattern)):
            if p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS:
                try:
                    kit = ExifKit(p)
                    rows.append(kit.to_csv_row())
                except Exception as e:
                    print(f"Warning: Failed to process {p}: {e}")

        if not rows:
            raise ValueError("No supported images found in directory")

        all_keys = []
        seen = set()
        for row in rows:
            for k in row.keys():
                if k not in seen:
                    all_keys.append(k)
                    seen.add(k)

        with open(output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=all_keys)
            writer.writeheader()
            writer.writerows(rows)

        return output_csv.resolve()

    @staticmethod
    def sort_by_date(
        directory: Union[str, Path],
        output_dir: Union[str, Path],
        folder_format: str = "%Y/%Y-%m",
        recursive: bool = True,
        copy: bool = True,
    ) -> dict[str, str]:
        """
        Sort images into date-based folders using EXIF date.

        Args:
            directory: Source directory.
            output_dir: Destination root directory.
            folder_format: strftime format for folder structure.
            recursive: Scan subdirectories.
            copy: If True, copy files. If False, move them.

        Returns:
            Mapping of source → destination paths.
        """
        directory = Path(directory)
        output_dir = Path(output_dir)
        mapping = {}

        pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(pattern)):
            if not (p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS):
                continue
            try:
                kit = ExifKit(p)
                data = kit.extract()
                dt = data.datetime_info.best_date
                if dt is None:
                    # Fallback to file modification time
                    dt = datetime.fromtimestamp(p.stat().st_mtime)

                folder = output_dir / dt.strftime(folder_format)
                folder.mkdir(parents=True, exist_ok=True)
                dest = folder / p.name

                # Handle duplicates
                counter = 1
                while dest.exists():
                    stem = p.stem
                    dest = folder / f"{stem}_{counter}{p.suffix}"
                    counter += 1

                if copy:
                    shutil.copy2(p, dest)
                else:
                    shutil.move(str(p), str(dest))

                mapping[str(p)] = str(dest)
            except Exception as e:
                print(f"Warning: Failed to process {p}: {e}")

        return mapping

    @staticmethod
    def rename_by_date(
        directory: Union[str, Path],
        pattern: str = "%Y%m%d_%H%M%S",
        prefix: str = "",
        recursive: bool = False,
        dry_run: bool = True,
    ) -> dict[str, str]:
        """
        Rename images based on their EXIF date.

        Args:
            directory: Directory containing images.
            pattern: strftime format for filenames.
            prefix: Optional prefix for filenames.
            recursive: Scan subdirectories.
            dry_run: If True, just return mapping without renaming.

        Returns:
            Mapping of old → new filenames.
        """
        directory = Path(directory)
        mapping = {}

        glob_pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(glob_pattern)):
            if not (p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS):
                continue
            try:
                kit = ExifKit(p)
                data = kit.extract()
                dt = data.datetime_info.best_date
                if dt is None:
                    continue

                new_name = f"{prefix}{dt.strftime(pattern)}{p.suffix.lower()}"
                new_path = p.parent / new_name

                counter = 1
                while new_path.exists() and new_path != p:
                    new_name = f"{prefix}{dt.strftime(pattern)}_{counter}{p.suffix.lower()}"
                    new_path = p.parent / new_name
                    counter += 1

                mapping[str(p)] = str(new_path)
                if not dry_run:
                    p.rename(new_path)
            except Exception as e:
                print(f"Warning: Failed to process {p}: {e}")

        return mapping

    @staticmethod
    def find_duplicates(
        directory: Union[str, Path],
        recursive: bool = True,
    ) -> list[list[str]]:
        """
        Find potential duplicate images based on EXIF data
        (same camera, datetime, and exposure settings).

        Returns:
            List of groups of potential duplicates.
        """
        directory = Path(directory)
        fingerprints: dict[str, list[str]] = {}

        pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(pattern)):
            if not (p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS):
                continue
            try:
                kit = ExifKit(p)
                data = kit.extract()

                parts = [
                    str(data.datetime_info.best_date or ""),
                    data.camera.model or "",
                    str(data.exposure.aperture or ""),
                    str(data.exposure.shutter_speed or ""),
                    str(data.exposure.iso or ""),
                    str(data.exposure.focal_length or ""),
                ]
                fp = "|".join(parts)
                if fp == "|||||":
                    continue

                fingerprints.setdefault(fp, []).append(str(p))
            except Exception:
                continue

        return [paths for paths in fingerprints.values() if len(paths) > 1]

    @staticmethod
    def has_gps(filepath: Union[str, Path]) -> bool:
        """Quick check if image has GPS data."""
        try:
            kit = ExifKit(filepath)
            data = kit.extract()
            return data.gps.is_valid
        except Exception:
            return False

    @staticmethod
    def find_images_with_gps(
        directory: Union[str, Path], recursive: bool = True
    ) -> list[dict]:
        """
        Find all images with GPS data in a directory.

        Returns:
            List of dicts with 'file', 'latitude', 'longitude', 'google_maps_url'.
        """
        directory = Path(directory)
        results = []
        pattern = "**/*" if recursive else "*"
        for p in sorted(directory.glob(pattern)):
            if not (p.is_file() and p.suffix.lower() in SUPPORTED_FORMATS):
                continue
            try:
                kit = ExifKit(p)
                data = kit.extract()
                if data.gps.is_valid:
                    results.append({
                        "file": str(p),
                        "latitude": data.gps.latitude,
                        "longitude": data.gps.longitude,
                        "altitude": data.gps.altitude,
                        "google_maps_url": data.gps.google_maps_url,
                    })
            except Exception:
                continue
        return results

    def get_thumbnail(self) -> Optional[bytes]:
        """Extract embedded EXIF thumbnail if available."""
        img = self._open_image()
        exif = img.getexif()
        try:
            ifd1 = exif.get_ifd(IFD.IFD1)
            if 513 in ifd1:  # JPEGInterchangeFormat
                offset = ifd1[513]
                length = ifd1.get(514, 0)  # JPEGInterchangeFormatLength
                if offset and length:
                    with open(self.filepath, "rb") as f:
                        f.seek(offset)
                        return f.read(length)
        except Exception:
            pass
        return None

    def save_thumbnail(self, output_path: Union[str, Path]) -> Optional[Path]:
        """Extract and save embedded EXIF thumbnail."""
        thumb = self.get_thumbnail()
        if thumb:
            out = Path(output_path)
            out.write_bytes(thumb)
            return out.resolve()
        return None

    def close(self):
        """Close the underlying image."""
        if self._image:
            self._image.close()
            self._image = None

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()

    def __repr__(self) -> str:
        return f"ExifKit('{self.filepath}')"


# ──────────────────────────────────────────────
# Module-level helpers
# ──────────────────────────────────────────────

def _flatten_dict(d: dict, prefix: str = "") -> dict:
    """Flatten a nested dictionary with dot-separated keys."""
    items = {}
    for k, v in d.items():
        key = f"{prefix}.{k}" if prefix else k
        if isinstance(v, dict):
            items.update(_flatten_dict(v, key))
        else:
            items[key] = v
    return items
