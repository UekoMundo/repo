#!/bin/bash
# Build neovim's stable tag as a .deb.
#   scripts/apt/neovim.sh <linux/debian|linux/ubuntu> <work dir>
# A real upstream download and build (not covered by releases.json); copies the
# .deb into the repository's pool/main. Rescan and re-sign the repository after.
set -euo pipefail
REPO=$(cd "${1:?usage: neovim.sh <repository dir> <work dir>}" && pwd)
WORK=${2:?usage: neovim.sh <repository dir> <work dir>}
mkdir -p "$WORK"
cd "$WORK"
CPU_ARCH=$(dpkg --print-architecture)

if [ -d "neovim" ]; then
    cd neovim
    git pull
    git checkout stable
else
    git clone https://github.com/neovim/neovim
    cd neovim
    git checkout stable
fi

make CMAKE_BUILD_TYPE=Release

version="$(echo $(git tag --points-at HEAD) | sed 's/stable //' | sed 's/v//')"
cd build
cpack -G DEB
mv nvim-linux*.deb nvim_${version}_${CPU_ARCH}.deb
cp "nvim_${version}_${CPU_ARCH}.deb" "$REPO/pool/main/"
