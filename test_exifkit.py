"""Tests for ExifKit library."""

import json
import os
import struct
import tempfile
from pathlib import Path

from PIL import Image
import piexif

from exifkit import ExifKit, ExifData, GPSInfo, CameraInfo, ImageInfo
from exifkit.utils import (
    dms_to_decimal,
    decimal_to_dms,
    format_exposure,
    format_focal_length,
    parse_exif_datetime,
)


# ─────────────────────────────────────────
# Helpers
# ─────────────────────────────────────────

def _create_test_image(path: str, width=100, height=80, exif_dict=None) -> str:
    """Create a test JPEG with optional EXIF data."""
    img = Image.new("RGB", (width, height), color="blue")
    if exif_dict:
        exif_bytes = piexif.dump(exif_dict)
        img.save(path, "JPEG", exif=exif_bytes)
    else:
        img.save(path, "JPEG")
    return path


def _make_rational(num, den):
    return (num, den)


def _sample_exif():
    """Build a sample EXIF dict with camera, exposure, GPS, and datetime."""
    zeroth = {
        piexif.ImageIFD.Make: b"Canon",
        piexif.ImageIFD.Model: b"Canon EOS R5",
        piexif.ImageIFD.Software: b"Adobe Lightroom 6.0",
        piexif.ImageIFD.Artist: b"Jane Doe",
        piexif.ImageIFD.Copyright: b"2024 Jane Doe",
        piexif.ImageIFD.Orientation: 1,
        piexif.ImageIFD.XResolution: (300, 1),
        piexif.ImageIFD.YResolution: (300, 1),
    }
    exif = {
        piexif.ExifIFD.FNumber: (28, 10),        # f/2.8
        piexif.ExifIFD.ExposureTime: (1, 250),    # 1/250s
        piexif.ExifIFD.ISOSpeedRatings: 400,
        piexif.ExifIFD.FocalLength: (50, 1),      # 50mm
        piexif.ExifIFD.FocalLengthIn35mmFilm: 50,
        piexif.ExifIFD.DateTimeOriginal: b"2024:06:15 14:30:00",
        piexif.ExifIFD.DateTimeDigitized: b"2024:06:15 14:30:00",
        piexif.ExifIFD.LensMake: b"Canon",
        piexif.ExifIFD.LensModel: b"RF 50mm F1.2L USM",
        piexif.ExifIFD.ExposureProgram: 3,        # Aperture priority
        piexif.ExifIFD.MeteringMode: 5,           # Pattern
        piexif.ExifIFD.Flash: 0x10,               # Off
        piexif.ExifIFD.WhiteBalance: 0,           # Auto
        piexif.ExifIFD.ExposureBiasValue: (0, 10),
        piexif.ExifIFD.ExposureMode: 0,           # Auto
        piexif.ExifIFD.ColorSpace: 1,             # sRGB
    }
    gps = {
        piexif.GPSIFD.GPSLatitudeRef: b"N",
        piexif.GPSIFD.GPSLatitude: ((48, 1), (51, 1), (2376, 100)),   # ~48.8566
        piexif.GPSIFD.GPSLongitudeRef: b"E",
        piexif.GPSIFD.GPSLongitude: ((2, 1), (21, 1), (720, 100)),    # ~2.3522
        piexif.GPSIFD.GPSAltitude: (35, 1),
        piexif.GPSIFD.GPSAltitudeRef: 0,
    }
    return {"0th": zeroth, "Exif": exif, "GPS": gps, "1st": {}}


# ─────────────────────────────────────────
# Unit tests for utils
# ─────────────────────────────────────────

def test_dms_to_decimal():
    assert abs(dms_to_decimal(48, 51, 23.76, "N") - 48.856600) < 0.001
    assert abs(dms_to_decimal(48, 51, 23.76, "S") + 48.856600) < 0.001
    assert abs(dms_to_decimal(2, 21, 7.20, "E") - 2.352000) < 0.001
    assert abs(dms_to_decimal(2, 21, 7.20, "W") + 2.352000) < 0.001


def test_decimal_to_dms():
    d, m, s = decimal_to_dms(48.8566)
    assert d == 48
    assert m == 51
    assert abs(s - 23.76) < 0.1


def test_format_exposure():
    assert format_exposure((1, 250)) == "1/250s"
    assert format_exposure((1, 1)) == "1.0s"


def test_format_focal_length():
    assert format_focal_length((50, 1)) == "50mm"
    assert format_focal_length((35.0,)) is None  # bad input


def test_parse_exif_datetime():
    dt = parse_exif_datetime("2024:06:15 14:30:00")
    assert dt is not None
    assert dt.year == 2024
    assert dt.month == 6
    assert dt.day == 15

    assert parse_exif_datetime(None) is None
    assert parse_exif_datetime(b"2024:06:15 14:30:00") is not None


# ─────────────────────────────────────────
# Integration tests for ExifKit
# ─────────────────────────────────────────

def test_extract_basic():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())
    try:
        kit = ExifKit(path)
        data = kit.extract()

        assert isinstance(data, ExifData)
        assert data.camera.make == "Canon"
        assert data.camera.model == "Canon EOS R5"
        assert data.camera.lens_model == "RF 50mm F1.2L USM"
        assert data.exposure.iso == 400
        assert data.exposure.aperture is not None
        assert abs(data.exposure.aperture - 2.8) < 0.01
        assert data.exposure.focal_length == 50.0
        assert data.datetime_info.date_taken is not None
        assert data.datetime_info.date_taken.year == 2024
        assert data.software == "Adobe Lightroom 6.0"
        assert data.artist == "Jane Doe"
        assert data.image.width == 100
        assert data.image.height == 80
    finally:
        os.unlink(path)


def test_gps_extraction():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())
    try:
        kit = ExifKit(path)
        data = kit.extract()
        assert data.gps.is_valid
        assert data.gps.latitude is not None
        assert abs(data.gps.latitude - 48.8566) < 0.01
        assert data.gps.longitude is not None
        assert abs(data.gps.longitude - 2.352) < 0.01
        assert data.gps.google_maps_url is not None
        assert "google.com/maps" in data.gps.google_maps_url
    finally:
        os.unlink(path)


def test_no_exif():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name)
    try:
        kit = ExifKit(path)
        data = kit.extract()
        assert data.camera.make is None
        assert not data.gps.is_valid
        assert data.exposure.iso is None
    finally:
        os.unlink(path)


def test_strip_exif():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())

    out_path = path + "_clean.jpg"
    try:
        kit = ExifKit(path)
        result = kit.strip_exif(out_path)
        assert result.exists()

        clean_kit = ExifKit(result)
        clean_data = clean_kit.extract()
        assert clean_data.camera.make is None
        assert not clean_data.gps.is_valid
    finally:
        os.unlink(path)
        if os.path.exists(out_path):
            os.unlink(out_path)


def test_to_json():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())
    try:
        kit = ExifKit(path)
        j = kit.to_json()
        parsed = json.loads(j)
        assert "camera" in parsed
        assert "gps" in parsed
        assert "exposure" in parsed
    finally:
        os.unlink(path)


def test_summary():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())
    try:
        kit = ExifKit(path)
        data = kit.extract()
        summary = data.summary()
        assert "Canon" in summary
        assert "EOS R5" in summary
        assert "ISO 400" in summary
    finally:
        os.unlink(path)


def test_compare():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f1, \
         tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f2:
        path1 = _create_test_image(f1.name, exif_dict=_sample_exif())
        path2 = _create_test_image(f2.name)  # no EXIF

    try:
        diff = ExifKit.compare(path1, path2)
        assert "common" in diff
        assert "different" in diff
        assert "only_in_first" in diff
        assert "only_in_second" in diff
        # file1 has camera data that file2 doesn't
        assert len(diff["only_in_first"]) > 0
    finally:
        os.unlink(path1)
        os.unlink(path2)


def test_batch_extract():
    with tempfile.TemporaryDirectory() as tmpdir:
        for i in range(3):
            path = os.path.join(tmpdir, f"img_{i}.jpg")
            _create_test_image(path, exif_dict=_sample_exif())

        results = ExifKit.batch_extract(tmpdir)
        assert len(results) == 3
        assert all(isinstance(r, ExifData) for r in results)


def test_batch_to_csv():
    with tempfile.TemporaryDirectory() as tmpdir:
        for i in range(3):
            path = os.path.join(tmpdir, f"img_{i}.jpg")
            _create_test_image(path, exif_dict=_sample_exif())

        csv_path = os.path.join(tmpdir, "output.csv")
        result = ExifKit.batch_to_csv(tmpdir, csv_path)
        assert result.exists()
        content = result.read_text()
        assert "Canon" in content


def test_context_manager():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f:
        path = _create_test_image(f.name, exif_dict=_sample_exif())
    try:
        with ExifKit(path) as kit:
            data = kit.extract()
            assert data.camera.make == "Canon"
    finally:
        os.unlink(path)


def test_has_gps():
    with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f1, \
         tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as f2:
        path1 = _create_test_image(f1.name, exif_dict=_sample_exif())
        path2 = _create_test_image(f2.name)

    try:
        assert ExifKit.has_gps(path1) is True
        assert ExifKit.has_gps(path2) is False
    finally:
        os.unlink(path1)
        os.unlink(path2)


def test_image_info_properties():
    info = ImageInfo(width=6000, height=4000, file_size=15_500_000)
    assert info.resolution == "6000x4000"
    assert info.megapixels == 24.0
    assert "MB" in info.file_size_human


def test_exposure_triangle():
    from exifkit.models import ExposureInfo
    exp = ExposureInfo(aperture=2.8, shutter_speed="1/250s", iso=400)
    assert "f/2.8" in exp.exposure_triangle
    assert "1/250s" in exp.exposure_triangle
    assert "ISO 400" in exp.exposure_triangle


def test_unsupported_format():
    with tempfile.NamedTemporaryFile(suffix=".bmp", delete=False) as f:
        img = Image.new("RGB", (10, 10))
        img.save(f.name, "BMP")

    try:
        raised = False
        try:
            ExifKit(f.name)
        except ValueError:
            raised = True
        assert raised
    finally:
        os.unlink(f.name)


def test_file_not_found():
    raised = False
    try:
        ExifKit("/nonexistent/photo.jpg")
    except FileNotFoundError:
        raised = True
    assert raised


if __name__ == "__main__":
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    passed = 0
    failed = 0
    for test in tests:
        name = test.__name__
        try:
            test()
            print(f"  ✅ {name}")
            passed += 1
        except Exception as e:
            print(f"  ❌ {name}: {e}")
            failed += 1

    print(f"\n{'='*50}")
    print(f"Results: {passed} passed, {failed} failed, {passed+failed} total")
    if failed:
        exit(1)
