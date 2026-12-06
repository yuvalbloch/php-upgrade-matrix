# Unpack the OFFICIAL windows.php.net builds (NTS x64) of PHP 8.5 and 8.6, checked against the
# SHA-256 published in releases.json, plus Composer (checked against its published SHA-256).
# Result: $Root\php85, $Root\php86 (each with its own php.ini), $Root\composer.phar
param([string]$Root = $(if ($env:MATRIX_PHP_ROOT) { $env:MATRIX_PHP_ROOT } else { "C:\phptest" }))
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
New-Item -ItemType Directory -Force $Root, "$Root\dl" | Out-Null
$rel = Invoke-RestMethod "https://downloads.php.net/~windows/releases/releases.json"
$exts = "curl","fileinfo","gd","intl","mbstring","openssl","pdo_sqlite","sqlite3","sodium","zip","exif","bcmath","gmp","ftp","sockets"

foreach ($pair in @(@("8.5","php85"), @("8.6","php86"))) {
  $line = $rel.($pair[0])
  $key = ($line.PSObject.Properties.Name | Where-Object { $_ -like "nts-*-x64" } | Select-Object -First 1)
  $zip = $line.$key.zip
  $file = "$Root\dl\$($zip.path)"
  if (-not (Test-Path $file)) { Invoke-WebRequest "https://downloads.php.net/~windows/releases/$($zip.path)" -OutFile $file }
  $hash = (Get-FileHash $file -Algorithm SHA256).Hash.ToLower()
  if ($hash -ne $zip.sha256.ToLower()) { throw "SHA-256 mismatch for $($zip.path)" }
  $dir = "$Root\$($pair[1])"
  if (Test-Path $dir) { Remove-Item -Recurse -Force $dir }
  Expand-Archive $file -DestinationPath $dir
  $ini = Get-Content "$dir\php.ini-production"
  $ini = $ini -replace '^;extension_dir = "ext"', 'extension_dir = "ext"'
  foreach ($e in $exts) { $ini = $ini -replace "^;extension=$e$", "extension=$e" }
  $ini += "memory_limit = 4G"
  $ini | Set-Content -Encoding ascii "$dir\php.ini"
  & "$dir\php.exe" -r 'echo json_encode([PHP_VERSION, OPENSSL_VERSION_TEXT, LIBXML_DOTTED_VERSION]), PHP_EOL;'
  if ($LASTEXITCODE -ne 0) { throw "php $($pair[0]) does not start (missing Visual C++ runtime?)" }
}

$cfile = "$Root\composer.phar"
Invoke-WebRequest "https://getcomposer.org/download/latest-stable/composer.phar" -OutFile $cfile
$want = (Invoke-WebRequest "https://getcomposer.org/download/latest-stable/composer.phar.sha256" -UseBasicParsing).Content.Trim().Split(" ")[0].ToLower()
if ((Get-FileHash $cfile -Algorithm SHA256).Hash.ToLower() -ne $want) { throw "composer.phar SHA-256 mismatch" }
Write-Output "ready: $Root"
