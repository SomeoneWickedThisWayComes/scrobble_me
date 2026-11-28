#!/usr/bin/env bash
# Збирає RPM-пакет ScrobbleMe для Fedora: ./linux/packaging/build-rpm.sh
# Потрібні rpm-build і desktop-file-utils (sudo dnf install rpm-build desktop-file-utils).
# Результат — linux/dist/scrobbleme-<версія>-1.<fcNN>.noarch.rpm. Встановлення:
#   sudo dnf install ./linux/dist/scrobbleme-*.noarch.rpm
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
root="$(dirname "$here")"   # тека linux/
version="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$root/scrobbleme/__init__.py")"
name="scrobbleme-$version"
# Збираємо в тимчасовій теці на системному диску: якщо репозиторій лежить на NTFS/exFAT,
# rpmbuild там псує права й жорсткі посилання (пакет потім не встановлюється — «Digest mismatch»).
top="$(mktemp -d "${TMPDIR:-/tmp}/scrobbleme-rpm.XXXXXX")"
trap 'rm -rf "$top"' EXIT

mkdir -p "$top"/{SOURCES,SPECS,BUILD,RPMS,SRPMS} "$root/dist"

# Архів вихідних кодів: лише те, що потрібно пакету, без кешів і результатів збірки.
tar -czf "$top/SOURCES/$name.tar.gz" -C "$root" \
    --exclude='__pycache__' --exclude='*.pyc' \
    --transform "s,^,$name/," \
    scrobbleme tests packaging

rpmbuild -ba "$here/scrobbleme.spec" \
    --define "_topdir $top" \
    --define "app_version $version"

cp "$top"/RPMS/noarch/*.rpm "$top"/SRPMS/*.src.rpm "$root/dist/"
echo
echo "Готово:"
ls -1 "$root"/dist/*"$version"*
