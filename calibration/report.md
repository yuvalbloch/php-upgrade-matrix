# Calibration report (gate 1)

Each case has a known answer from the 2026-12-06 coding-agent test. A case passes when the harness reaches that answer by itself.

Run: https://github.com/yuvalbloch/php-upgrade-matrix/actions/runs/48001389133 (2026-12-08). Raw rows and logs are in that run's artifacts.

**Graded cases passed: 15 / 15**

## linux

PHP builds: {'85': '8.5.13 OpenSSL 3.5.9 29 Sep 2026 libxml 2.9.14', '86': '8.6.0 OpenSSL 3.5.9 29 Sep 2026 libxml 2.9.14'}

| Case | Expected | Got | Result | Evidence |
|---|---|---|---|---|
| L2-laravel11 | break | break  | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 500 Internal Server Error'], 'locked': {'laravel/framework': 'v11.57.2'}, 'new_log_errors': ['Class Illuminate\\Session\\FileSessionHandler implementing SessionHandlerInterface is m |
| L2-laravel11-backup | declared-blocker | break (break, declared-blocker) | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 500 Internal Server Error'], 'locked': {'laravel/framework': 'v11.57.2', 'spatie/laravel-backup': '9.3.6'}, 'new_log_errors': ['Class Illuminate\\Session\\FileSessionHandler impleme |
| L2-laravel13 | clean | clean  | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 200 OK'], 'locked': {'laravel/framework': 'v13.45.0'}} |
| L2-symfony74 | None | clean  | exploratory | {'http': ['HTTP/1.1 404 Not Found', 'HTTP/1.1 404 Not Found'], 'locked': {'symfony/framework-bundle': 'v7.4.24'}} |
| L0-backup | declared-blocker | declared-blocker  | PASS | [{'req': 'ext-zip', 'constraint': '^1.14.0', 'have85': '1.22.8', 'have86': '8.6.0'}] |
| L0-monolog | accepts | accepts  | PASS | [] |
| L1-jwt | None | clean  | exploratory | {'passing': 120} |
| L1-css-inline | None | clean  | exploratory | {'passing': 46} |
| L1-meilisearch | break | break  | PASS | {'regressions': ['Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#0', 'Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#1', 'Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#2', 'Tests\\ |
| L1-monolog | None | new-warnings  | exploratory | {'deprecations': [11, 13]} |

## windows

PHP builds: {'85': '8.5.13 OpenSSL 3.5.9 29 Sep 2026 libxml 2.11.9', '86': '8.6.0 OpenSSL 4.0.3 29 Sep 2026 libxml 2.15.4'}

| Case | Expected | Got | Result | Evidence |
|---|---|---|---|---|
| L2-laravel11 | break | break  | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 500 Internal Server Error'], 'locked': {'laravel/framework': 'v11.57.2'}, 'new_log_errors': ['Class Illuminate\\Session\\FileSessionHandler implementing SessionHandlerInterface is m |
| L2-laravel11-backup | declared-blocker | break (break, declared-blocker) | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 500 Internal Server Error'], 'locked': {'laravel/framework': 'v11.57.2', 'spatie/laravel-backup': '9.3.6'}, 'new_log_errors': ['Class Illuminate\\Session\\FileSessionHandler impleme |
| L2-laravel13 | clean | clean  | PASS | {'http': ['HTTP/1.1 200 OK', 'HTTP/1.1 200 OK'], 'locked': {'laravel/framework': 'v13.45.0'}} |
| L2-symfony74 | None | clean  | exploratory | {'http': ['HTTP/1.1 404 Not Found', 'HTTP/1.1 404 Not Found'], 'locked': {'symfony/framework-bundle': 'v7.4.24'}} |
| L0-backup | declared-blocker | declared-blocker  | PASS | [{'req': 'ext-zip', 'constraint': '^1.14.0', 'have85': '1.22.8', 'have86': '8.6.0'}] |
| L0-monolog | accepts | accepts  | PASS | [] |
| L1-jwt | break | break  | PASS | {'regressions': ['Firebase\\JWT\\CachedKeySetTest::testCacheItemWithExpiresAfter', 'Firebase\\JWT\\CachedKeySetTest::testCachedKeyIdRefresh', 'Firebase\\JWT\\CachedKeySetTest::testCachedKeyIdRefreshFromPreviousFormat', ' |
| L1-css-inline | break | break  | PASS | {'regressions': ['TijsVerkoyen\\CssToInlineStyles\\Tests\\CssToInlineStylesTest::testConversionAsciiDelete', 'TijsVerkoyen\\CssToInlineStyles\\Tests\\CssToInlineStylesTest::testConversionAsciiRegular', 'TijsVerkoyen\\Css |
| L1-meilisearch | break | break  | PASS | {'regressions': ['Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#0', 'Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#1', 'Tests\\Http\\ClientTest::testPatchThrowsWithInvalidResponse#2', 'Tests\\ |
| L1-monolog | new-warnings | new-warnings  | PASS | {'deprecations': [11, 13]} |

