"""CLI: python -m off_bulk.cli download|extract"""
from __future__ import annotations
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import urllib.error
import urllib.request
from .core import EXPORT_URL, extract
from .relations import relations


def download(out_dir: Path, contact: str, url: str, force: bool = False) -> dict:
    if '@' not in contact or contact.endswith('@example.org'):
        raise ValueError('Provide a real project contact email. Do not use placeholder addresses.')
    if not url.startswith('https://static.openfoodfacts.org/data/'):
        raise ValueError('Only official static.openfoodfacts.org/data/ URLs are accepted in this downloader')
    out_dir.mkdir(parents=True, exist_ok=True)
    name = url.split('/')[-1].split('?')[0]
    if not name.endswith(('.csv.gz', '.csv')):
        raise ValueError('Expected a CSV or CSV.gz official export URL')
    target = out_dir / name
    if target.exists() and not force:
        raise FileExistsError(f'File exists: {target}. Reuse with extract, or choose another folder.')
    partial = target.with_suffix(target.suffix + '.partial')
    if partial.exists():
        raise FileExistsError(f'Existing incomplete download: {partial}. Inspect/delete manually first.')
    request = urllib.request.Request(url, headers={'User-Agent': f'SILLAGE-G22-data-research/2.0 (contact: {contact})', 'Accept-Encoding': 'identity'})
    checksum = hashlib.sha256()
    size = 0
    try:
        with urllib.request.urlopen(request, timeout=180) as stream, partial.open('wb') as dest:
            while True:
                block = stream.read(1024 * 1024)
                if not block:
                    break
                checksum.update(block)
                dest.write(block)
                size += len(block)
                if size % (100 * 1024 * 1024) < len(block):
                    print(f'Downloaded {size // (1024 * 1024)} MiB', flush=True)
        if size < 1000:
            raise ValueError('Export unusually small; original partial retained for inspection')
        partial.replace(target)
    except Exception:
        print(f'Download incomplete. Partial retained for inspection: {partial}', file=sys.stderr)
        raise
    manifest = {'source': 'Open Food Facts', 'url': url, 'collected_at_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'sha256': checksum.hexdigest(), 'size_bytes': size, 'file_name': name, 'license': 'ODbL-1.0', 'freshness': 'NOT_VERIFIED'}
    target.with_suffix(target.suffix + '.download.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    return {'downloaded_to': str(target), **manifest}


def main() -> None:
    parser = argparse.ArgumentParser(description='OFF bulk addon; original SILLAGE data untouched')
    sub = parser.add_subparsers(dest='cmd', required=True)
    d = sub.add_parser('download', help='Download official single bulk export; no API scraping')
    d.add_argument('--out-dir', default='bulk_off_input')
    d.add_argument('--contact', required=True)
    d.add_argument('--url', default=EXPORT_URL)
    d.add_argument('--force', action='store_true', help='Overwrite target file only (original datasets untouched)')
    e = sub.add_parser('extract', help='Stream OFF export and write candidate product tables')
    e.add_argument('--input', required=True)
    e.add_argument('--registry', default='config/pilot20_candidates.csv')
    e.add_argument('--out', default='output/off_bulk_v2')
    e.add_argument('--max-rows', type=int, default=0, help='Debug only; 0 = full file')
    e.add_argument('--skip-sha', action='store_true', help='TEST ONLY, not acceptable for final provenance')
    a = sub.add_parser('relations', help='Derive product-ingredient co-occurrence counts, NOT trends')
    a.add_argument('--input', required=True)
    a.add_argument('--out', default='output/off_relations_v2')
    a.add_argument('--minimum', type=int, default=3)
    a.add_argument('--top', type=int, default=250)
    args = parser.parse_args()
    try:
        if args.cmd == 'download':
            result = download(Path(args.out_dir), args.contact, args.url, args.force)
        elif args.cmd == 'extract':
            result = extract(args.input, args.registry, args.out, args.max_rows, args.skip_sha)
        else:
            result = relations(args.input, args.out, args.minimum, args.top)
        print(json.dumps(result, indent=2, ensure_ascii=False))
    except Exception as ex:
        print(f'ERROR: {type(ex).__name__}: {ex}', file=sys.stderr)
        sys.exit(1)

if __name__ == '__main__':
    main()
