#!/usr/bin/env bash
# Build yay from the AUR yay-bin PKGBUILD (renamed to yay), signed by makepkg.
#   scripts/arch/yay.sh <work dir>
# A real upstream download (not covered by releases.json). The package stays in
# the work directory; copying it into linux/arch/<arch>/ and running
# `make release-arch` are separate, deliberate steps.
set -euo pipefail
WORK=${1:?usage: yay.sh <work dir>}
mkdir -p "$WORK"
cd "$WORK"
curl --fail --location --silent --show-error --max-time 60 -o PKGBUILD \
    "https://aur.archlinux.org/cgit/aur.git/plain/PKGBUILD?h=yay-bin"
sed -i \
    -e 's|^pkgname=yay-bin$|pkgname=yay|' \
    -e '/^conflicts=/a conflicts+=(yay-git yay-bin)' \
    -e '/^package() {$/a\    rm -f ../${pkgname}_${pkgver}_$CARCH.tar.gz' PKGBUILD
makepkg --clean --sign
