# Telerik Version Scanner

A command-line tool that checks web pages for Telerik UI and Kendo UI and reports which version they use.

Knowing the exact version helps when you are auditing a site, tracking upgrades or checking it against published security advisories.

## How it works

For each URL, the scanner:

1. **Reads the page source**, looking for:
   - Kendo/Telerik asset paths that contain a version, e.g. `https://kendo.cdn.telerik.com/2024.3.806/js/kendo.all.min.js`
   - npm package references, e.g. `@progress/kendo-angular-grid@16.4.0`
   - Version banners, e.g. `Kendo UI v2024.3.806` or `Telerik UI for ASP.NET Core v2024.3.806`
   - Telerik UI for ASP.NET AJAX: the `Telerik.Web.UI, Version=2026.3.812.462` assembly name in script URLs (also when URL-encoded), and the `<!-- 2026.3.812.462 -->` comment these controls add to the page. The last number is the .NET build Telerik compiled for (e.g. `45` or `462`), not part of the release number.
2. **Checks the files themselves** if the page source has no version. It opens up to 10 Kendo/Telerik script and CSS files linked from the page and reads the version banner at the top of each. It downloads only the first 4 KB of each file.

## Requirements

- Linux
- Python 3.8+
- `requests` and `beautifulsoup4`

## Installation

```bash
git clone https://github.com/HiJynx/Telerik-Version-Scanner.git
cd Telerik-Version-Scanner
pip install -r requirements.txt
```

## Usage

Scan a single URL:

```bash
python telerik_version_scanner.py https://example.com
```

Scan a list of URLs from a file (one per line; lines starting with `#` are skipped):

```bash
python telerik_version_scanner.py -f urls.txt
```

Save the results to a file:

```bash
python telerik_version_scanner.py -f urls.txt -o results.txt
```

If a URL has no `http://` or `https://`, the scanner adds `https://`.

### Options

| Option | Description |
|--------|-------------|
| `url` | A single URL to scan |
| `-f`, `--file` | File of URLs to scan, one per line |
| `-o`, `--output` | Write the results to this file instead of the screen |
| `-v`, `--verbose` | Show where each version was found and which files were checked |

### Example output

```text
============================================================
Scanning: https://example.com
============================================================
✅ Found: 2024.3.806

Telerik UI Version Scan Results
============================================================

URL: https://example.com
Status: Found
Versions: 2024.3.806
Scan Time: 2026-12-04T09:25:58

============================================================
```

Each URL gets one of three statuses:

- **Found**: one or more versions were detected
- **Not found**: the page loaded, but no version was detected
- **Error**: the page could not be loaded (network error or HTTP error such as 403 or 404)

## Limitations

- Only what the server sends is scanned. Versions loaded later by JavaScript, or bundled into a minified file without a banner, won't be found.
- Some sites block automated requests and return 403. These are reported as **Error**.
- npm package versions, such as `16.4.0` for Kendo UI for Angular, use a different numbering scheme from the main Kendo/Telerik releases, such as `2024.3.806`.
- "Not found" means no version was detected. It does not prove the site doesn't use Telerik.

## Responsible use

Only scan sites you own or have permission to test.

## License

Released under the [MIT License](LICENSE).
