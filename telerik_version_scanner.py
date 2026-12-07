#!/usr/bin/env python3
"""
telerik_version_scanner.py - Automated Telerik UI / Kendo UI version detection
"""

import argparse
import datetime
import os
import random
import re
import sys
import time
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

# URL-encoded "Telerik.Web.UI, Version=" as it appears in Telerik ASP.NET AJAX script URLs
VERSION_MARKER = 'Telerik.Web.UI%2c+Version%3d'

# List of every released Telerik UI version number, kept next to this script
RELEASES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'telerik_releases.txt')
AJAX_HISTORY_URL = 'https://www.telerik.com/support/whats-new/aspnet-ajax/release-history'
KENDO_NPM_URL = 'https://registry.npmjs.org/@progress/kendo-ui'
AJAX_PRODUCT = 'Telerik UI for ASP.NET AJAX'
KENDO_PRODUCT = 'Kendo UI / Telerik UI for ASP.NET MVC & Core'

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

# Any year.quarter.build number standing on its own; checked against the release list.
# Matches "2026.3.812" inside "2026.3.812.462", but not inside "12026.3.812" or "2026.3.8120".
RELEASE_CANDIDATE = re.compile(r'(?<![\d.])(\d{4}\.\d+\.\d+)(?!\d)')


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


def find_releases(text, releases):
    """Return {release number: surrounding text} for every known release number in text."""
    found = {}
    for m in RELEASE_CANDIDATE.finditer(text):
        if m.group(1) in releases and m.group(1) not in found:
            snippet = text[max(0, m.start() - 60):m.end() + 40]
            found[m.group(1)] = ' '.join(snippet.split())
    return found


def merge(into, found):
    for version, sources in found.items():
        into.setdefault(version, set()).update(sources)


def version_key(version):
    return tuple(int(part) for part in version.split('.'))


# ---------------------------------------------------------------------------
# Jitter: a pause before each request, so scans don't hammer a server
# ---------------------------------------------------------------------------

_jitter = (0.0, 0.0)      # (min, max) seconds to wait before each request after the first
_jitter_verbose = False
_requests_made = 0


def parse_seconds(value):
    """argparse type: a number of seconds, zero or more."""
    try:
        seconds = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"'{value}' is not a number of seconds")
    if seconds < 0 or seconds != seconds or seconds == float('inf'):
        raise argparse.ArgumentTypeError(f"'{value}' must be zero or more seconds")
    return seconds


def parse_jitter_range(value):
    """argparse type: 'MIN-MAX' seconds, e.g. '1-5' or '0.5-2'. A single number N means 0-N."""
    parts = value.split('-')
    if len(parts) == 1:
        low, high = 0.0, parse_seconds(parts[0])
    elif len(parts) == 2:
        low, high = parse_seconds(parts[0]), parse_seconds(parts[1])
    else:
        raise argparse.ArgumentTypeError(f"'{value}' is not a range like 1-5")
    if low > high:
        raise argparse.ArgumentTypeError(f"'{value}': the minimum is larger than the maximum")
    return low, high


def set_jitter(seconds=0.0, random_range=None, verbose=False):
    """Wait a fixed number of seconds, or a random time in random_range=(min, max), between requests."""
    global _jitter, _jitter_verbose
    _jitter = random_range if random_range else (seconds, seconds)
    _jitter_verbose = verbose


def jitter():
    """Return the fixed jitter, or a random one in the configured range, in seconds."""
    low, high = _jitter
    return low if low == high else random.uniform(low, high)


def wait_jitter():
    """Sleep for the jitter before every request except the first."""
    global _requests_made
    if _requests_made:
        delay = jitter()
        if delay > 0:
            if _jitter_verbose:
                print(f"   ⏳ waiting {delay:.2f}s")
            time.sleep(delay)
    _requests_made += 1


def fetch(url, stream=False):
    wait_jitter()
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


# ---------------------------------------------------------------------------
# Release list
# ---------------------------------------------------------------------------

def load_releases(path=RELEASES_FILE):
    """Return {version: (release date, product)} from the release list, or None if it is missing."""
    try:
        with open(path, encoding='utf-8') as f:
            releases = {}
            for line in f:
                if line.strip() and not line.startswith('#'):
                    version, date, product = (line.rstrip('\n').split('\t') + ['', ''])[:3]
                    releases[version.strip()] = (date.strip(), product.strip())
            return releases
    except OSError:
        return None


def fetch_ajax_releases():
    """Every Telerik UI for ASP.NET AJAX release, from Telerik's release history page."""
    response = fetch(AJAX_HISTORY_URL)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, 'html.parser')
    releases = {}
    for link in soup.find_all('a'):
        title = link.get_text(' ', strip=True)
        if 'ASP.NET AJAX' not in title:
            continue
        # Newer titles: "Telerik UI for ASP.NET AJAX 2026.3.812 (2026 Q3)"
        # Older titles drop the second dot: "UI for ASP.NET AJAX 2011.31115" = 2011.3.1115
        m = (re.search(r'\b(20\d\d)\.(\d+)\.(\d+)\b', title)
             or re.search(r'\b(20\d\d)\.([1-4])(\d{3,4})\b', title))
        if not m:
            continue
        date = ''
        date_tag = link.find_next('p')
        if date_tag:
            try:
                date = datetime.datetime.strptime(date_tag.get_text(strip=True), '%B %d, %Y').date().isoformat()
            except ValueError:
                pass
        releases.setdefault('.'.join(m.groups()), (date, AJAX_PRODUCT))
    return releases


def fetch_kendo_releases():
    """Every Kendo UI release (shared by Telerik UI for ASP.NET MVC & Core), from the npm registry."""
    response = fetch(KENDO_NPM_URL)
    response.raise_for_status()
    data = response.json()
    times = data.get('time', {})
    return {
        version: (times.get(version, '')[:10], KENDO_PRODUCT)
        for version in data.get('versions', {})
        if re.fullmatch(r'20\d\d\.\d+\.\d+', version)
    }


def update_releases(path=RELEASES_FILE):
    """Rebuild the release list from Telerik and npm. Keeps the old list if either source fails."""
    print("🔄 Updating the Telerik release list...")
    try:
        ajax = fetch_ajax_releases()
        kendo = fetch_kendo_releases()
    except (requests.exceptions.RequestException, ValueError) as e:
        print(f"❌ Could not download the release lists: {e}")
        return False
    if not ajax or not kendo:
        print(f"❌ A source returned no releases (ASP.NET AJAX: {len(ajax)}, Kendo UI: {len(kendo)}). "
              "Its page layout may have changed; keeping the existing list.")
        return False

    combined = {}
    for version, (date, product) in list(ajax.items()) + list(kendo.items()):
        if version in combined:
            old_date, old_product = combined[version]
            dates = [d for d in (old_date, date) if d]
            combined[version] = (min(dates) if dates else '', f"{old_product}; {product}")
        else:
            combined[version] = (date, product)

    lines = [
        f"# Released Telerik UI version numbers. Generated {datetime.date.today().isoformat()} by:",
        "#   python telerik_version_scanner.py --update-releases",
        f"# Sources: {AJAX_HISTORY_URL}",
        f"#          {KENDO_NPM_URL}",
        "# Format: version<TAB>release date<TAB>product",
    ]
    lines += [f"{v}\t{combined[v][0]}\t{combined[v][1]}"
              for v in sorted(combined, key=version_key, reverse=True)]
    try:
        with open(path + '.tmp', 'w', encoding='utf-8') as f:
            f.write("\n".join(lines) + "\n")
        os.replace(path + '.tmp', path)
    except OSError as e:
        print(f"❌ Could not write {path}: {e}")
        return False
    print(f"✅ Saved {len(combined)} releases ({len(ajax)} ASP.NET AJAX, {len(kendo)} Kendo UI) to {path}")
    return True


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

def scan_url(url, releases, verbose=False):
    """Scan a URL. Returns {'versions', 'releases', 'marker_count'}, or None if the page could not be fetched."""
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

    html = response.text
    result = {
        # Method 1: search the whole page, including inline scripts and asset URLs
        'versions': extract_versions(html),
        'releases': find_releases(html, releases),
        'marker_count': len(re.findall(re.escape(VERSION_MARKER), html, re.IGNORECASE)),
    }
    if result['versions'] or result['releases']:
        return result

    # Method 2: open the Kendo/Telerik script and CSS files themselves and read their banners
    print("⚠️ No versions in page source. Checking Kendo/Telerik script and CSS files...")
    soup = BeautifulSoup(html, 'html.parser')
    assets = [tag.get('src') for tag in soup.find_all('script', src=True)]
    assets += [tag.get('href') for tag in soup.find_all('link', href=True)]
    assets = [a for a in assets if 'kendo' in a.lower() or 'telerik' in a.lower()]

    for asset in assets[:MAX_ASSETS]:
        # One bad link (malformed URL, unreachable file) must not spoil the rest of the page
        try:
            asset_url = urljoin(response.url, asset)
            if verbose:
                print(f"   ↳ {asset_url}")
            text = fetch_head_of(asset_url)
            merge(result['versions'], extract_versions(text))
            for version, snippet in find_releases(text, releases).items():
                result['releases'].setdefault(version, snippet)
        except (requests.exceptions.RequestException, ValueError) as e:
            if verbose:
                print(f"     skipped {asset}: {e}")

    return result


def describe_release(version, releases):
    date, product = releases[version]
    return f"{version} ({product}{', released ' + date if date else ''})"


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
  python telerik_version_scanner.py -f urls.txt --jitter 2  # Wait 2 seconds between requests
  python telerik_version_scanner.py -f urls.txt --random-jitter 1-5  # Wait 1-5 seconds at random
  python telerik_version_scanner.py --update-releases       # Refresh the list of Telerik releases
        """,
    )
    parser.add_argument('url', nargs='?', help='URL to scan')
    parser.add_argument('-f', '--file', help='File with URLs (one per line, # for comments)')
    parser.add_argument('-o', '--output', help='Output file for results')
    parser.add_argument('-v', '--verbose', action='store_true',
                        help='Show where each version was found and which files were checked')
    parser.add_argument('--update-releases', action='store_true',
                        help=f'Download the latest list of Telerik release numbers into {os.path.basename(RELEASES_FILE)}')
    pacing = parser.add_mutually_exclusive_group()
    pacing.add_argument('--jitter', type=parse_seconds, default=0.0, metavar='SECONDS',
                        help='Wait this many seconds between requests')
    pacing.add_argument('--random-jitter', type=parse_jitter_range, metavar='MIN-MAX',
                        help='Wait a random time between MIN and MAX seconds between requests, e.g. 1-5')
    args = parser.parse_args()
    set_jitter(args.jitter, args.random_jitter, verbose=args.verbose)

    if args.update_releases:
        updated = update_releases()
        if not args.url and not args.file:
            sys.exit(0 if updated else 1)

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

    releases = load_releases()
    if releases is None:
        print(f"⚠️ Release list {RELEASES_FILE} not found - skipping the release number check. "
              "Run with --update-releases to download it.")
        releases = {}

    results = []
    for url in map(normalize, urls):
        try:
            found = scan_url(url, releases, verbose=args.verbose)
        except KeyboardInterrupt:
            print("\n⚠️ Interrupted - reporting the URLs scanned so far")
            break
        except Exception as e:
            print(f"❌ Error scanning {url}: {e}")
            found = None

        versions = sorted(found['versions'], key=version_key, reverse=True) if found else []
        matched = sorted(found['releases'], key=version_key, reverse=True) if found else []
        marker_count = found['marker_count'] if found else 0

        if found is None:
            status = 'Error'
        elif versions or matched or marker_count:
            status = 'Found'
        else:
            status = 'Not found'
            print(f"⚠️ No versions found on {url}")

        if marker_count:
            print(f"🔎 Notice: version string '{VERSION_MARKER}' found in the page source "
                  f"({marker_count} occurrence{'s' if marker_count != 1 else ''})")
        if versions:
            print(f"✅ Found: {' | '.join(versions)}")
            if args.verbose:
                for version in versions:
                    print(f"   {version}: {', '.join(sorted(found['versions'][version]))}")
        if matched:
            print("📦 Known Telerik release number(s) in the source:")
            for version in matched:
                print(f"   {describe_release(version, releases)}")
                if args.verbose:
                    print(f"      …{found['releases'][version]}…")

        results.append({
            'url': url,
            'status': status,
            'versions': versions,
            'releases': [describe_release(v, releases) for v in matched],
            'marker': (f"Found ({marker_count} occurrence{'s' if marker_count != 1 else ''})"
                       if marker_count else ('Not found' if found else 'Not checked')),
            'timestamp': datetime.datetime.now().isoformat(timespec='seconds'),
        })

    lines = ["Telerik UI Version Scan Results", "=" * 60]
    for result in results:
        lines += [
            "",
            f"URL: {result['url']}",
            f"Status: {result['status']}",
            f"Versions: {' | '.join(result['versions']) or 'None'}",
            f"Known releases: {' | '.join(result['releases']) or 'None'}",
            f"Version string ({VERSION_MARKER}): {result['marker']}",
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
