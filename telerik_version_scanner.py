#!/usr/bin/env python3
"""
telerik_version_scanner.py - Automated Telerik UI version detection
"""

import requests
import re
from bs4 import BeautifulSoup
import argparse
import sys

def extract_versions_from_html(html):
    """Extract all potential Telerik/Kendo versions from HTML content."""
    
    patterns = [
        # CDN package paths
        (r'https?://[^/]+(?:kendo|telerik)/(\d{4}\.\d+\.\d+)/', 'CDN path'),
        # NPM-style @progress/kendo-angular-ui@version
        (r'@\s*@progress/kendo-.*?\s*@\s*(\S+)', 'Package reference'),
        # Version in CSS comments or meta tags
        (r'Kendo UI (\d{4}\.\d+\.\d+)\b', 'CSS/Comment'),
        (r'Telerik UI for \1 v(\d{4}\.\d+\.\d+)', 'Meta tag'),
    ]
    
    versions = set()
    for pattern, source in patterns:
        matches = re.findall(pattern, html, flags=re.IGNORECASE)
        for match in matches:
            # Clean up the version string
            ver = match.strip().strip('"\'')
            if ver and '.' in ver:  # Must have a dot (e.g., 2024.3.xxx)
                versions.add(ver)
    
    return sorted(versions, reverse=True)

def scan_url(url):
    """Scan a URL for Telerik UI version information."""
    
    print(f"\n{'='*60}")
    print(f"Scanning: {url}")
    print('='*60)
    
    try:
        response = requests.get(
            url, 
            headers={'User-Agent': 'Mozilla/5.0'},  # Normal browser UA
            timeout=30,
            allow_redirects=True
        )
        if not response.ok:
            print(f"❌ HTTP {response.status_code} - Page may be blocked")
            return None
        
        html = response.text
        
    except requests.exceptions.RequestException as e:
        print(f"❌ Request failed: {e}")
        return None
    
    # Parse with BeautifulSoup for better HTML understanding
    soup = BeautifulSoup(html, 'html.parser')
    
    # Method 1: Search entire HTML for patterns
    versions = extract_versions_from_html(html)
    
    if not versions:
        print("⚠️ No versions found. Trying targeted search...")
        
        # Method 2: Look at script tags specifically
        scripts = soup.find_all('script')
        for i, script in enumerate(scripts[:10]):  # Check first 10 scripts
            src = script.get('src', '')
            if 'kendo' in src.lower() or 'telerik' in src.lower():
                version = extract_versions_from_html(script.text)
                if version:
                    versions.update(version)
        
        # Method 3: Look at CSS links
        css_links = soup.find_all('link', href=True)
        for link in css_links[:10]:
            href = link.get('href', '')
            if 'kendo' in href.lower() or 'telerik' in href.lower():
                version = extract_versions_from_html(href)
                if version:
                    versions.update(version)
    
    return list(versions)

def main():
    parser = argparse.ArgumentParser(
        description='Automated Telerik UI version scanner',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python telerik_version_scanner.py https://example.com
  python telerik_version_scanner.py -l list.txt  # Scan multiple URLs from file
        """
    )
    
    parser.add_argument('url', nargs='?', default=None, help='URL to scan')
    parser.add_argument('-f', '--file', type=str, help='File with URLs (one per line)')
    parser.add_argument('-o', '--output', type=str, help='Output file for results')
    parser.add_argument('-v', '--verbose', action='store_true', help='Verbose output')
    
    args = parser.parse_args()
    
    if not args.url and not args.file:
        parser.print_help()
        sys.exit(1)
    
    # Determine URLs to scan
    if args.file:
        with open(args.file, 'r') as f:
            urls = [line.strip() for line in f if line.strip()]
    elif args.url:
        urls = [args.url]
    else:
        print("❌ Please provide a URL or file")
        sys.exit(1)
    
    # Scan each URL
    results = []
    for i, url in enumerate(urls, 1):
        try:
            versions = scan_url(url)
            if versions:
                result = {
                    'url': url,
                    'versions': versions,
                    'timestamp': __import__('datetime').datetime.now().isoformat()
                }
                results.append(result)
                print(f"✅ Found: {' | '.join(versions)}")
            else:
                print(f"⚠️ No versions found on {url}")
        except Exception as e:
            print(f"❌ Error scanning {url}: {e}")
    
    # Output results
    if args.output:
        with open(args.output, 'w') as f:
            f.write("Telerik UI Version Scan Results\n")
            f.write("=" * 60 + "\n")
            for result in results:
                f.write(f"\nURL: {result['url']}\n")
                f.write(f"Versions: {' | '.join(result['versions']) if result['versions'] else 'None'}\n")
                f.write(f"Scan Time: {result['timestamp']}\n")
            f.write("\n" + "=" * 60 + "\n")
    else:
        for result in results:
            print(f"\n{'='*60}")
            print(f"URL: {result['url']}")
            if result['versions']:
                print(f"Versions found: {' | '.join(result['versions'])}")
            else:
                print("No versions detected")

if __name__ == '__main__':
    main()
