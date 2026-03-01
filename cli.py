"""Command-line interface for ExifKit."""

import argparse
import json
import sys
from pathlib import Path

from exifkit.core import ExifKit


def main():
    parser = argparse.ArgumentParser(
        prog="exifkit",
        description="ExifKit - Extract, analyze, and manipulate image EXIF data",
    )
    subparsers = parser.add_subparsers(dest="command", help="Available commands")

    # ── extract ──
    p_extract = subparsers.add_parser("extract", help="Extract EXIF data from an image")
    p_extract.add_argument("file", help="Image file path")
    p_extract.add_argument("-j", "--json", action="store_true", help="Output as JSON")
    p_extract.add_argument("-r", "--raw", action="store_true", help="Include raw EXIF tags")
    p_extract.add_argument("-o", "--output", help="Save output to file")

    # ── strip ──
    p_strip = subparsers.add_parser("strip", help="Remove EXIF data from an image")
    p_strip.add_argument("file", help="Image file path")
    p_strip.add_argument("-o", "--output", help="Output file (default: overwrite)")

    # ── compare ──
    p_compare = subparsers.add_parser("compare", help="Compare EXIF between two images")
    p_compare.add_argument("file1", help="First image")
    p_compare.add_argument("file2", help="Second image")

    # ── batch ──
    p_batch = subparsers.add_parser("batch", help="Batch extract EXIF to CSV")
    p_batch.add_argument("directory", help="Directory of images")
    p_batch.add_argument("-o", "--output", default="exif_data.csv", help="Output CSV path")
    p_batch.add_argument("--no-recursive", action="store_true")

    # ── sort ──
    p_sort = subparsers.add_parser("sort", help="Sort images into date-based folders")
    p_sort.add_argument("directory", help="Source directory")
    p_sort.add_argument("output", help="Output directory")
    p_sort.add_argument("--format", default="%Y/%Y-%m", help="Folder format (strftime)")
    p_sort.add_argument("--move", action="store_true", help="Move instead of copy")

    # ── rename ──
    p_rename = subparsers.add_parser("rename", help="Rename images by EXIF date")
    p_rename.add_argument("directory", help="Directory of images")
    p_rename.add_argument("--pattern", default="%Y%m%d_%H%M%S", help="Name pattern (strftime)")
    p_rename.add_argument("--prefix", default="", help="Filename prefix")
    p_rename.add_argument("--execute", action="store_true", help="Actually rename (default: dry run)")

    # ── gps ──
    p_gps = subparsers.add_parser("gps", help="Find images with GPS data")
    p_gps.add_argument("directory", help="Directory to scan")
    p_gps.add_argument("-j", "--json", action="store_true", help="Output as JSON")

    # ── duplicates ──
    p_dup = subparsers.add_parser("duplicates", help="Find potential duplicate images")
    p_dup.add_argument("directory", help="Directory to scan")

    args = parser.parse_args()

    if args.command is None:
        parser.print_help()
        sys.exit(0)

    try:
        if args.command == "extract":
            kit = ExifKit(args.file)
            data = kit.extract()
            if args.json:
                output = data.to_json()
                if args.raw:
                    full = json.loads(output)
                    full["raw_exif"] = data.raw_exif
                    output = json.dumps(full, indent=2, default=str)
            else:
                output = data.summary()
            if args.output:
                Path(args.output).write_text(output, encoding="utf-8")
                print(f"Saved to {args.output}")
            else:
                print(output)

        elif args.command == "strip":
            kit = ExifKit(args.file)
            out = kit.strip_exif(args.output)
            print(f"Stripped EXIF data → {out}")

        elif args.command == "compare":
            diff = ExifKit.compare(args.file1, args.file2)
            print(json.dumps(diff, indent=2, default=str))

        elif args.command == "batch":
            out = ExifKit.batch_to_csv(
                args.directory, args.output, recursive=not args.no_recursive
            )
            print(f"Exported EXIF data → {out}")

        elif args.command == "sort":
            mapping = ExifKit.sort_by_date(
                args.directory, args.output,
                folder_format=args.format,
                copy=not args.move,
            )
            print(f"Processed {len(mapping)} images")
            for src, dst in mapping.items():
                print(f"  {src} → {dst}")

        elif args.command == "rename":
            mapping = ExifKit.rename_by_date(
                args.directory,
                pattern=args.pattern,
                prefix=args.prefix,
                dry_run=not args.execute,
            )
            mode = "RENAMED" if args.execute else "DRY RUN"
            print(f"[{mode}] {len(mapping)} images:")
            for old, new in mapping.items():
                print(f"  {Path(old).name} → {Path(new).name}")

        elif args.command == "gps":
            results = ExifKit.find_images_with_gps(args.directory)
            if args.json:
                print(json.dumps(results, indent=2))
            else:
                print(f"Found {len(results)} images with GPS data:")
                for r in results:
                    print(f"  {r['file']}: {r['latitude']:.6f}, {r['longitude']:.6f}")
                    print(f"    → {r['google_maps_url']}")

        elif args.command == "duplicates":
            groups = ExifKit.find_duplicates(args.directory)
            if groups:
                print(f"Found {len(groups)} potential duplicate groups:")
                for i, group in enumerate(groups, 1):
                    print(f"\n  Group {i}:")
                    for f in group:
                        print(f"    {f}")
            else:
                print("No potential duplicates found.")

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
