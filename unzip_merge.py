#!/usr/bin/env python3
"""
unzip_merge.py — Unzip all matching .zip files and merge into a single destination directory.

Features:
- Recursively finds ZIP files by a glob pattern (default: *.zip).
- Safely extracts with path traversal protection.
- Handles duplicates with one of: skip (default), overwrite, or backup (rename existing with a suffix).
- Optionally strips a single common top-level folder from each ZIP for clean merging.
- Dry-run mode to preview actions.

Examples
--------
# Merge Phys-AD parts into one folder (keep first copy, skip later duplicates)
python unzip_merge.py --src /tmp2/b11902027/Phys-AD --dest /tmp2/b11902027/Phys-AD-data \
  --pattern "Phys_AD_Data_part_*.zip" --policy skip --strip-single-root --strip-leading-matching '^Phys_AD_Data_part_.*$'

# Overwrite any existing files in dest with content from zips
python unzip_merge.py -s ./zips -d ./merged --policy overwrite

# Keep both when names collide (existing file is renamed with a suffix before writing new one)
python unzip_merge.py -s ./zips -d ./merged --policy backup

# Preview without writing
python unzip_merge.py -s ./zips -d ./merged --dry-run
"""
import argparse
import os
import sys
import zipfile
from pathlib import Path, PurePosixPath
from datetime import datetime
import shutil
import time

def has_single_toplevel(members):
    """Return (True, name) if all non-empty paths in ZIP share the same first component dir."""
    firsts = set()
    for m in members:
        if not m.endswith('/'):
            p = PurePosixPath(m)
            if p.parts:
                firsts.add(p.parts[0])
    return (len(firsts) == 1, next(iter(firsts)) if firsts else None)

def safe_relpath(zip_member: str) -> PurePosixPath:
    """Normalize and ensure the member is a safe relative path (no absolute or parent escapes)."""
    p = PurePosixPath(zip_member)
    # Remove leading slashes
    while p.is_absolute():
        p = PurePosixPath(*p.parts[1:])
    # Collapse any '..' parts
    new_parts = []
    for part in p.parts:
        if part in ('', '.'):
            continue
        if part == '..':
            if new_parts:
                new_parts.pop()
            continue
        new_parts.append(part)
    return PurePosixPath(*new_parts)

def unique_backup_path(path: Path, source_tag: str = "backup") -> Path:
    """Return a non-clobbering backup path for an existing file."""
    from datetime import datetime as _dt
    ts = _dt.now().strftime("%Y%m%d_%H%M%S")
    parent = path.parent
    stem = path.stem
    suffix = path.suffix  # includes leading dot or empty
    candidate = parent / f"{stem}.{source_tag}.{ts}{suffix}"
    i = 1
    while candidate.exists():
        candidate = parent / f"{stem}.{source_tag}.{ts}.{i}{suffix}"
        i += 1
    return candidate

def extract_zip_to_dest(zip_path: Path, dest: Path, policy: str,
                        strip_single_root: bool, strip_components: int,
                        strip_duplicate_first: bool, strip_leading_matching: str | None,
                        dry_run: bool) -> dict:
    stats = {"files": 0, "skipped": 0, "overwritten": 0, "backed_up": 0, "dirs": 0}
    with zipfile.ZipFile(zip_path) as zf:
        all_members = zf.namelist()
        strip_root = None
        if strip_single_root:
            has_root, root = has_single_toplevel(all_members)
            strip_root = root if has_root else None

        for info in zf.infolist():
            member = info.filename
            # skip directories later but still ensure creation
            rel = safe_relpath(member)
            if strip_root and rel.parts and rel.parts[0] == strip_root:
                rel = PurePosixPath(*rel.parts[1:])  # strip the single common root

            # Repeatedly strip leading components that match a regex
            if strip_leading_matching:
                import re as _re
                pattern = _re.compile(strip_leading_matching)
                while len(rel.parts) > 0 and pattern.fullmatch(rel.parts[0] or ''):
                    rel = PurePosixPath(*rel.parts[1:])

            # Optional additional stripping of components
            if strip_components and len(rel.parts) > 0:
                rel = PurePosixPath(*rel.parts[strip_components:])
            # Optionally collapse duplicated first component names like A/A/...
            if strip_duplicate_first:
                while len(rel.parts) >= 2 and rel.parts[0] == rel.parts[1]:
                    rel = PurePosixPath(*rel.parts[1:])

            if not rel.parts:  # nothing left after stripping
                continue

            target = dest / Path(*rel.parts)
            if member.endswith('/'):
                # Directory
                if dry_run:
                    print(f"[DRY] mkdir -p {target}")
                else:
                    target.mkdir(parents=True, exist_ok=True)
                stats["dirs"] += 1
                continue

            # Ensure parent dir exists
            if dry_run:
                print(f"[DRY] extract {zip_path.name}:{member} -> {target}")
                stats["files"] += 1
                continue

            target.parent.mkdir(parents=True, exist_ok=True)

            if target.exists():
                if policy == "skip":
                    stats["skipped"] += 1
                    continue
                elif policy == "backup":
                    # rename existing, then write new
                    bk = unique_backup_path(target, source_tag=zip_path.stem)
                    target.rename(bk)
                    stats["backed_up"] += 1
                elif policy == "overwrite":
                    stats["overwritten"] += 1
                else:
                    raise ValueError(f"Unknown policy: {policy}")

            # Extract file (stream to avoid unsafe permissions)
            with zf.open(info, 'r') as src, open(target, 'wb') as dst:
                shutil.copyfileobj(src, dst)

            # Preserve mtime if available
            try:
                dt = datetime(*info.date_time).timestamp()
                os.utime(target, (time.time(), dt))
            except Exception:
                pass

            stats["files"] += 1

    return stats

def main():
    ap = argparse.ArgumentParser(description="Unzip multiple archives and merge into one destination.")
    ap.add_argument("-s", "--src", type=Path, default=Path.cwd(), help="Directory containing .zip files")
    ap.add_argument("-d", "--dest", type=Path, required=True, help="Destination directory to merge into")
    ap.add_argument("--pattern", default="*.zip", help="Glob pattern for zip files (default: *.zip)")
    ap.add_argument("--policy", choices=["skip", "overwrite", "backup"], default="skip",
                    help="Duplicate handling: skip (default), overwrite, or backup (rename existing)")
    ap.add_argument("--strip-single-root", action="store_true",
                    help="If a ZIP has a single common top-level directory, strip it when merging")
    ap.add_argument("--strip-components", type=int, default=0,
                    help="Strip N leading path components after normalization / optional single-root strip")
    ap.add_argument("--strip-duplicate-first", action="store_true",
                    help="If the first two components are identical (e.g., A/A/...), drop one repeatedly")
    ap.add_argument("--strip-leading-matching", default=None,
                    help="Regex: repeatedly strip leading path components matching this pattern (e.g., '^Phys_AD_Data_part_.*$')")
    ap.add_argument("--dry-run", action="store_true", help="Preview actions without writing")
    ap.add_argument("--quiet", action="store_true", help="Less verbose output")
    args = ap.parse_args()

    zips = sorted(args.src.glob(args.pattern))
    if not zips:
        print(f"No files match {args.pattern!r} in {str(args.src)!r}", file=sys.stderr)
        sys.exit(1)

    if not args.dry_run:
        args.dest.mkdir(parents=True, exist_ok=True)

    total = {"files": 0, "skipped": 0, "overwritten": 0, "backed_up": 0, "dirs": 0}
    for zp in zips:
        if not args.quiet:
            print(f"==> Extracting {zp} -> {args.dest}")
        stats = extract_zip_to_dest(zp, args.dest, args.policy,
                                   args.strip_single_root, args.strip_components,
                                   args.strip_duplicate_first, args.strip_leading_matching,
                                   args.dry_run)
        for k, v in stats.items():
            total[k] = total.get(k, 0) + v

    print("\nSummary:")
    print(f"  archives: {len(zips)}")
    print(f"  files written:  {total['files']}")
    print(f"  dirs created:   {total['dirs']}")
    print(f"  skipped:        {total['skipped']}")
    print(f"  overwritten:    {total['overwritten']}")
    print(f"  backups made:   {total['backed_up']}")

if __name__ == "__main__":
    main()
