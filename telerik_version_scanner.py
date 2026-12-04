#!/usr/bin/env python3
"""
telerik_version_scanner.py - Automated Telerik UI / Kendo UI version detection
"""

import argparse
import datetime
import re
import sys
from urllib.parse import unquote_plus, urljoin

try:
    import requests
    from bs4 import BeautifulSoup
except ImportError as e:
    sys.exit(f"❌ Missing dependency ({e.name}). Install with: pip install -r requirements.txt")

USER_AGENT = 'Mozilla/5.0'
TIMEOUT = 30
MAX_ASSETS = 10          # Kendo/Telerik script and CSS files fetched per page
ASSET_BYTES = 4096       # Version banners sit at the top of the file

VERSION = r'(\d{4}\.\d+\.\d+(?:\.\d+)?)'

PATTERNS = [
    # Asset paths, e.g. https://kendo.cdn.telerik.com/2024.3.806/js/kendo.all.min.js
    (re.compile(r'(?:kendo|telerik)[^"\'\s<>]*?/' + VERSION + r'/', re.IGNORECASE), 'Asset path'),
    # NPM-style package references, e.g. @progress/kendo-ui@2024.3.806
    (re.compile(r'@progress/kendo-[\w-]+@\^?~?(\d+\.\d+\.\d+)', re.IGNORECASE), 'Package reference'),
    # File banners and comments, e.g. /** Kendo UI v2024.3.806 ... */
    (re.compile(r'Kendo UI\s+v?' + VERSION, re.IGNORECASE), 'Kendo UI banner'),
    # e.g. "Telerik UI for ASP.NET Core v2024.3.806"
    (re.compile(r'Telerik UI for [\w. ]+?\s+v?' + VERSION, re.IGNORECASE), 'Telerik UI banner'),
    # Telerik UI for ASP.NET AJAX assembly name, e.g. in RadScriptManager script URLs:
    # "Telerik.Web.UI, Version=2026.3.812.462" (the last part is the .NET build, e.g. 45 or 462)
    (re.compile(r'Telerik\.Web\.UI,\s*Version=' + VERSION, re.IGNORECASE), 'Telerik.Web.UI assembly'),
    # Version comment written into the page by Telerik ASP.NET AJAX controls, e.g. <!-- 2026.3.812.462 -->
    (re.compile(r'<!--\s*(\d{4}\.\d+\.\d+\.\d+)\s*-->'), 'Telerik AJAX version comment'),
]


def extract_versions(text):
    """Return {version: set of sources} for every Telerik/Kendo version found in text."""
    # Versions often sit inside URL-encoded query strings (Telerik.Web.UI%2c+Version%3d...),
    # so search a decoded copy as well
    texts = [text, unquote_plus(text)] if '%' in text else [text]
    found = {}
    for pattern, source in PATTERNS:
        for t in texts:
            for match in pattern.findall(t):
                found.setdefault(match.strip(), set()).add(source)
    return found


def merge(into, found):
    for version, sources in found.items():
        into.setdefault(version, set()).update(sources)


def version_key(version):
    return tuple(int(part) for part in version.split('.'))


def fetch(url, stream=False):
    return requests.get(
        url,
        headers={'User-Agent': USER_AGENT},
        timeout=TIMEOUT,
        allow_redirects=True,
        stream=stream,
    )


def fetch_head_of(url):
    """Fetch only the first few KB of a file, where version banners live."""
    with fetch(url, stream=True) as response:
        if not response.ok:
            return ''
        chunk = next(response.iter_content(ASSET_BYTES), b'')
        return chunk.decode(response.encoding or 'utf-8', errors='replace')


def scan_url(url, verbose=False):
    """Scan a URL and return {version: set of sources}, or None if the page could not be fetched."""
    print(f"\n{'=' * 60}")
    print(f"Scanning: {url}")
    print('=' * 60)

    try:
        response = fetch(url)
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")
        return None
    if not response.ok:
        print(f"❌ HTTP {response.status_code} - page may be blocked or missing")
        return None

    # Method 1: search the whole page, including inline scripts and asset URLs
    versions = extract_versions(response.text)
    if versions:
        return versions

    # Method 2: open the Kendo/Telerik script and CSS files themselves and read their banners
    print("⚠️ No versions in page source. Checking Kendo/Telerik script and CSS files...")
    soup = BeautifulSoup(response.text, 'html.parser')
    assets = [tag.get('src') for tag in soup.find_all('script', src=True)]
    assets += [tag.get('href') for tag in soup.find_all('link', href=True)]
    assets = [a for a in assets if 'kendo' in a.lower() or 'telerik' in a.lower()]

    for asset in assets[:MAX_ASSETS]:
        # One bad link (malformed URL, unreachable file) must not spoil the rest of the page
        try:
            asset_url = urljoin(response.url, asset)
            if verbose:
                print(f"   ↳ {asset_url}")
            merge(versions, extract_versions(fetch_head_of(asset_url)))
        except (requests.exceptions.RequestException, ValueError) as e:
            if verbose:
                print(f"     skipped {asset}: {e}")

    return versions


def normalize(url):
    return url if re.match(r'^https?://', url, re.IGNORECASE) else 'https://' + url


def main():
    parser = argparse.ArgumentParser(
        description='Automated Telerik UI / Kendo UI version scanner',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python telerik_version_scanner.py https://example.com
  python telerik_version_scanner.py -f urls.txt             # Scan multiple URLs from a file
  python telerik_version_scanner.py -f urls.txt -o out.txt  # Save results to a file
        """,
    )
    parser.add_argument('url', nargs='?', help='URL to scan')
    parser.add_argument('-f', '--file', help='File with URLs (one per line, # for comments)')
    parser.add_argument('-o', '--output', help='Output file for results')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Show where each version was found and which files were checked')
    args = parser.parse_args()

    if args.file:
        try:
            # utf-8-sig drops the invisible byte-order mark some editors put at the start of a file
            with open(args.file, encoding='utf-8-sig') as f:
                urls = [line.strip() for line in f if line.strip() and not line.lstrip().startswith('#')]
        except OSError as e:
            print(f"❌ Could not read {args.file}: {e}")
            sys.exit(1)
    elif args.url:
        urls = [args.url]
    else:
        parser.print_help()
        sys.exit(1)

    results = []
    for url in map(normalize, urls):
        try:
            versions = scan_url(url, verbose=args.verbose)
        except KeyboardInterrupt:
            print("\n⚠️ Interrupted - reporting the URLs scanned so far")
            break
        except Exception as e:
            print(f"❌ Error scanning {url}: {e}")
            versions = None

        if versions is None:
            status = 'Error'
        elif versions:
            status = 'Found'
            print(f"✅ Found: {' | '.join(sorted(versions, key=version_key, reverse=True))}")
            if args.verbose:
                for version in sorted(versions, key=version_key, reverse=True):
                    print(f"   {version}: {', '.join(sorted(versions[version]))}")
        else:
            status = 'Not found'
            print(f"⚠️ No versions found on {url}")

        results.append({
            'url': url,
            'status': status,
            'versions': sorted(versions or {}, key=version_key, reverse=True),
            'timestamp': datetime.datetime.now().isoformat(timespec='seconds'),
        })

    lines = ["Telerik UI Version Scan Results", "=" * 60]
    for result in results:
        lines += [
            "",
            f"URL: {result['url']}",
            f"Status: {result['status']}",
            f"Versions: {' | '.join(result['versions']) or 'None'}",
            f"Scan Time: {result['timestamp']}",
        ]
    lines += ["", "=" * 60]
    report = "\n".join(lines) + "\n"

    if args.output:
        try:
            with open(args.output, 'w', encoding='utf-8') as f:
                f.write(report)
            print(f"\n📄 Results saved to {args.output}")
            return
        except OSError as e:
            # Don't throw away a finished scan: show the results instead
            print(f"\n❌ Could not write {args.output}: {e}")
            print("Showing results here instead:")
    print("\n" + report)
    if args.output:
        sys.exit(1)


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print("\n⚠️ Interrupted")
        sys.exit(130)
