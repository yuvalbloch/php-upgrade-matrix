# PHP upgrade matrix

**Which Composer packages actually break on a new PHP version?** Composer metadata mostly can't tell you: 97% of the top 300 packages *declare* PHP 8.6 support, because PHP constraints rarely have an upper bound. This project measures it by running things, on PHP 8.5 and 8.6, in two real environments.

> Status: **calibration** (December 2026). The harness is being checked against known answers before it runs on a wider set of packages. There is no public table yet.

## How a result is produced

Four checks ("layers"). Each result is tied to an exact package version, PHP build and environment, and links to its log. **No human or AI decides a result**: fixed rules in [`matrix/classify.py`](matrix/classify.py) compare raw runs.

| Layer | What it does | Example of what it catches |
|---|---|---|
| 0. Platform | Checks a package version's declared `php` / `ext-*` requirements against the real 8.6 build | In PHP 8.6, `ext-zip` reports version `8.6.0` (was `1.22.8`). Packages requiring `ext-zip ^1.x` refuse to install |
| 1. Own tests | Runs a **released** version's own test suite on 8.5 and 8.6. A test counts only if it **passes on 8.5 and fails on 8.6** (same checkout, same dependencies) | Behaviour changes from bundled OpenSSL 4.0 / libxml 2.15 in the Windows build |
| 2. Boot | Creates a fresh framework app (Laravel, Symfony) plus popular add-ons, starts it and requests a page | Laravel 11.x apps return HTTP 500 on 8.6, while their test suites still pass |
| 3. Environments | Every layer runs on the **official Docker images** (Linux) and the **official windows.php.net builds** | Breaks that happen only with one build's bundled libraries |

Statuses: `break`, `declared-blocker`, `new-warnings`, `clean` (layer 0: `accepts` / `already-blocked`). `not-run:*` means the harness couldn't produce a comparison; it is never counted as a result.

Details: [docs/methodology.md](docs/methodology.md).

## Run it

- **GitHub Actions:** the `calibrate` workflow (manual trigger) runs all layers on [`calibration/cases.json`](calibration/cases.json) on Linux and Windows and grades the results.
- **Locally on Windows:** `env/windows-setup.ps1 -Root C:\phptest\mx`, then `python matrix/layer0.py --cases calibration/cases.json` (and so on) with `MATRIX_ENV=windows`, `MATRIX_PHP_ROOT=C:\phptest\mx`.

## How this was made

This is a side project by Yuval Bloch. The code was written with an AI assistant (Claude) and reviewed and approved step by step. That's why the one rule above can't bend: every result comes from a real run, with its log, so anyone can check or reproduce it.

Found something wrong? Please open an issue.

License: MIT.
