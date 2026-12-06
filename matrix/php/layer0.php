<?php
// Layer 0: do a package version's declared `php` and `ext-*` requirements accept THIS PHP build?
// Uses Composer's own constraint library (composer/semver), so the answer matches what Composer does.
// Usage: php layer0.php in.json out.json
// in.json: [{"name":..., "version":..., "require": {...}}, ...]
require __DIR__ . '/vendor/autoload.php';

use Composer\Semver\Semver;
use Composer\Semver\VersionParser;

$items = json_decode(file_get_contents($argv[1]), true);
$parser = new VersionParser();

function normalize_have(VersionParser $p, string $v): ?string {
    // Same idea as Composer's PlatformRepository: keep the leading numeric part.
    if (preg_match('/^\d+(\.\d+){0,3}/', $v, $m)) {
        try { $p->normalize($m[0]); return $m[0]; } catch (\Throwable $e) {}
    }
    return null;
}

$platform = ['php' => PHP_MAJOR_VERSION . '.' . PHP_MINOR_VERSION . '.' . PHP_RELEASE_VERSION];
foreach (get_loaded_extensions() as $ext) {
    $name = 'ext-' . strtolower(str_replace(' ', '-', $ext));
    $v = phpversion($ext);
    $platform[$name] = ($v === false || $v === '') ? null : normalize_have($parser, $v);
}

$out = ['php_version' => PHP_VERSION, 'platform' => $platform, 'results' => []];
foreach ($items as $it) {
    $checks = [];
    foreach (($it['require'] ?? []) as $req => $constraint) {
        $req = strtolower($req);
        if ($req !== 'php' && !str_starts_with($req, 'ext-')) continue;
        if (!is_string($constraint)) continue;
        $loaded = array_key_exists($req, $platform);
        $have = $loaded ? $platform[$req] : null;
        if (!$loaded) { $ok = null; $why = 'not-loaded'; }      // extension missing in this build: not a version verdict
        elseif ($have === null) { $ok = true; $why = 'no-version'; }
        else {
            try { $ok = Semver::satisfies($have, $constraint); $why = $ok ? 'ok' : 'mismatch'; }
            catch (\Throwable $e) { $ok = null; $why = 'bad-constraint'; }
        }
        $checks[] = ['req' => $req, 'constraint' => $constraint, 'have' => $have, 'ok' => $ok, 'why' => $why];
    }
    $out['results'][] = ['name' => $it['name'], 'version' => $it['version'], 'checks' => $checks];
}
file_put_contents($argv[2], json_encode($out, JSON_PRETTY_PRINT | JSON_UNESCAPED_SLASHES));
