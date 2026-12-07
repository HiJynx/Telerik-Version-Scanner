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
2. **Flags the Telerik ASP.NET AJAX version string.** If the page source contains `Telerik.Web.UI%2c+Version%3d` (the URL-encoded form of `Telerik.Web.UI, Version=`), the scanner prints a notice saying so and how many times it appears.
3. **Looks for every released Telerik UI version number** anywhere in the page source, e.g. `?v=2019.3.1023` in a script link, and reports each match with its product and release date. The numbers come from `telerik_releases.txt` (see [Keeping the release list current](#keeping-the-release-list-current)).
4. **Checks the files themselves** if the page source has no version. It opens up to 10 Kendo/Telerik script and CSS files linked from the page and reads the version banner at the top of each. It downloads only the first 4 KB of each file.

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

Wait between requests, so the scan is gentler on the server and less likely to be rate-limited:

```bash
python telerik_version_scanner.py -f urls.txt --jitter 2           # 2 seconds every time
python telerik_version_scanner.py -f urls.txt --random-jitter 1-5  # a random 1 to 5 seconds each time
```

If a URL has no `http://` or `https://`, the scanner adds `https://`.

### Options

| Option | Description |
|--------|-------------|
| `url` | A single URL to scan |
| `-f`, `--file` | File of URLs to scan, one per line |
| `-o`, `--output` | Write the results to this file instead of the screen |
| `-v`, `--verbose` | Show where each version was found and which files were checked |
| `--jitter SECONDS` | Wait this many seconds before each request after the first (pages and the script/CSS files checked) |
| `--random-jitter MIN-MAX` | Wait a random time between `MIN` and `MAX` seconds before each request after the first, e.g. `1-5` or `0.5-2`. A single number `N` means `0-N`. Can't be combined with `--jitter` |
| `--update-releases` | Download the latest list of Telerik release numbers into `telerik_releases.txt` |

### Example output

```text
============================================================
Scanning: https://example.com/EnrollmentWeb/
============================================================
🔎 Notice: version string 'Telerik.Web.UI%2c+Version%3d' found in the page source (1 occurrence)
✅ Found: 2026.3.812.462
📦 Known Telerik release number(s) in the source:
   2026.3.812 (Telerik UI for ASP.NET AJAX, released 2026-08-12)

Telerik UI Version Scan Results
============================================================

URL: https://example.com/EnrollmentWeb/
Status: Found
Versions: 2026.3.812.462
Known releases: 2026.3.812 (Telerik UI for ASP.NET AJAX, released 2026-08-12)
Version string (Telerik.Web.UI%2c+Version%3d): Found (1 occurrence)
Scan Time: 2026-12-04T12:10:21

============================================================
```

Each URL gets one of three statuses:

- **Found**: a version, a known release number or the version string was detected
- **Not found**: the page loaded, but no version was detected
- **Error**: the page could not be loaded (network error or HTTP error such as 403 or 404)

## Keeping the release list current

`telerik_releases.txt` lists every released Telerik UI version number with its release date and product:

- **Telerik UI for ASP.NET AJAX**, back to 2007, from [Telerik's release history](https://www.telerik.com/support/whats-new/aspnet-ajax/release-history)
- **Kendo UI and Telerik UI for ASP.NET MVC & Core** (which share version numbers), back to 2016, from the [npm registry](https://www.npmjs.com/package/@progress/kendo-ui)

Telerik releases new versions several times a year. To pull in the latest ones:

```bash
python telerik_version_scanner.py --update-releases
```

If either source can't be reached, or its page layout changes, the existing list is kept. If `telerik_releases.txt` is missing, the scanner still runs and skips the release number check.

## Limitations

- Only what the server sends is scanned. Versions loaded later by JavaScript, or bundled into a minified file without a banner, won't be found.
- Some sites block automated requests and return 403. These are reported as **Error**.
- npm package versions, such as `16.4.0` for Kendo UI for Angular, use a different numbering scheme from the main Kendo/Telerik releases, such as `2024.3.806`.
- A release number on its own (for example `?v=2019.3.1023`) is a strong hint, not proof: another product could use the same number. Use `-v` to see the text around each match.
- Kendo UI releases before 2016 aren't in the release list.
- "Not found" means no version was detected. It does not prove the site doesn't use Telerik.

## Responsible use

Only scan sites you own or have permission to test.

## License

Released under the [MIT License](LICENSE).
