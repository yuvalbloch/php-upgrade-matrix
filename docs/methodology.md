# Methodology

## Versions and environments

| | Baseline | Target |
|---|---|---|
| PHP | 8.5.13 | 8.6.0 |
| Linux | `php:8.5.13-cli-trixie` | `php:8.6.0-cli-trixie` (official Docker images, same Debian base, extensions added with docker-php-extension-installer 2.13.4) |
| Windows | official NTS x64 build from windows.php.net | same, checked against the published SHA-256. The 8.6 build bundles OpenSSL 4.0 and libxml 2.15 (8.5: OpenSSL 3.5, libxml 2.11) |

Both environments use the production `php.ini` (errors are logged, not printed into pages). Before any measurement, a preflight check stops the run if the two builds don't load exactly the same extensions.

## Composer settings

Composer 2.9+ refuses package versions with security advisories by default (every Laravel 11 release has some) and can hold back very new releases. The harness measures what people have installed, so both are switched off **in the harness's own Composer home only**. This is not advice to do the same.

## Layer 0: platform

For each package, the newest stable release of each major line released in the last three years (up to four lines), or an exact version for calibration. Its `php` and `ext-*` requirements are checked with `composer/semver` against the extensions loaded in each build, using the extension's reported version, as Composer does.

- `declared-blocker`: the requirement accepts 8.5 and rejects 8.6.
- An extension that isn't loaded in a build gives no verdict.

## Layer 1: the package's own tests

- **Source:** the git commit Packagist lists for the release, not the dist archive, which often leaves tests out.
- **Install:** dependencies are installed once with the baseline PHP (`composer install`, platform requirements ignored so 8.6 runs aren't blocked by declarations; layer 0 covers those).
- **Run:** the test suite runs on 8.5 and on 8.6. With PHPUnit 10+ each test result is logged live (`--log-events-text`), so a run that hits the time limit (15 min) still gives the tests it finished, and names the test that hung. Older PHPUnit: JUnit output.
- **Noise rule:** a test is a regression only if it **passes on 8.5 and fails or errors on 8.6**. Failures on both versions (missing services, flaky tests, OS differences) drop out.
- **Warnings:** PHPUnit's warning, deprecation and notice counts are recorded. An increase on 8.6 with no regressions gives `new-warnings`.
- **Per-package settings** (environment variables, test runner, a test excluded in one environment because it hangs there on both versions) live in `matrix/overrides.json`, each with a reason.
- **Timeouts:** if a run stops early and none of the finished tests regressed, the result is `not-run:timeout-partial`, not `clean`.

## Layer 2: framework boot

1. Create the framework skeleton (e.g. `laravel/laravel:^11.0`) and require the add-ons, using **8.5**, so the lock file is what an 8.5 user has today.
2. `composer check-platform-reqs --lock` on 8.6: would `composer install` refuse (`declared-blocker`)?
3. On each version: a CLI boot (`artisan --version`, `bin/console about`), plus one request to `/` through PHP's built-in server, with file sessions and SQLite.

`break` means the CLI boot or HTTP status works on 8.5 and not on 8.6, or new errors appear in the framework log.

## Triage (after classification)

`break` is an automatic status. A person then labels each one:

| Label | Meaning |
|---|---|
| real break | users are affected |
| environment-only | caused by one build's bundled library |
| declared blocker | won't install, but the code works |
| test-only | the test compares an exact message or format |
| noise | flaky, timing or harness bug |

The label never changes the raw result; it's stored next to it with a reason.

## Calibration

[`calibration/cases.json`](../calibration/cases.json) holds problems found by hand on 2026-12-06, plus controls. The harness must reproduce them before it runs on new packages.

## Corrections

- 2026-12-07 (calibration, before any publication): the first Linux run had no `mbstring` in the 8.6 image, so every 8.6 test run crashed, and the classifier counted the crash as `break`. Fixed: `mbstring` installed, preflight check added, and a run that can't start because of a missing extension or a timeout is now `not-run`, never a result. In the same run my own HTTP client printed a PHP deprecation that hid the status line on Linux; it now runs silenced.

- 2026-12-08 (pilot, before any publication): layer 2 compared framework log errors letter for letter, so the same Symfony "no route" error counted as new on 8.6 only because the port number inside the message differed. Fixed: log messages are compared with all numbers ignored. Re-classified from the same raw rows; 2 false `break` results (Symfony 6.4 and 7.4 with monolog-bundle) became `clean`.

Later corrections will be listed here with the date. 
