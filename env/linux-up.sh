#!/usr/bin/env bash
# Start one long-running container per PHP version from the OFFICIAL Docker images.
# Same Debian base (trixie) for both, so only PHP itself differs. Production php.ini, as on Windows.
# The work folder is mounted at the same path inside and outside.
set -euo pipefail
WORK="${MATRIX_WORK:-/tmp/matrix}"
mkdir -p "$WORK"
declare -A IMAGES=([php85]="php:8.5.13-cli-trixie" [php86]="php:8.6.0-cli-trixie")
# Extension installer, pinned release (widely used helper for the official images).
INSTALLER="https://github.com/mlocati/docker-php-extension-installer/releases/download/2.13.4/install-php-extensions"
EXTS="mbstring zip intl gd bcmath gmp exif pcntl sockets ftp @composer"

for name in php85 php86; do
  docker rm -f "$name" >/dev/null 2>&1 || true
  docker run -d --name "$name" --network host -v "$WORK:$WORK" "${IMAGES[$name]}" sleep infinity
  docker exec "$name" sh -c "apt-get update -qq && apt-get install -y -qq git unzip procps >/dev/null"
  docker exec "$name" sh -c "curl -fsSL -o /usr/local/bin/install-php-extensions $INSTALLER && chmod +x /usr/local/bin/install-php-extensions && install-php-extensions $EXTS"
  docker exec "$name" sh -c "git config --system --add safe.directory '*'; cp /usr/local/etc/php/php.ini-production /usr/local/etc/php/php.ini; echo 'memory_limit=4G' > /usr/local/etc/php/conf.d/zz-matrix.ini"
  docker exec "$name" php -r 'echo PHP_VERSION, " ", OPENSSL_VERSION_TEXT, " libxml ", LIBXML_DOTTED_VERSION, " zip ", phpversion("zip"), "\n";'
done
