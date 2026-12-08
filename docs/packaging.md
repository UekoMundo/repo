# Packaging first-party tools

`scripts/package-tools.py` turns a checksum-pinned release archive from `releases.json`
into an unsigned `.deb` or Arch package. `make packages-<distro>` runs it for every tool;
it can also be called directly from the repository root.

Requirements: Python 3.9+; `dpkg-deb` for Debian/Ubuntu builds; Arch Linux
`makepkg`, its normal `/etc/makepkg.conf`, and compression tools for Arch builds.
Run `makepkg` as a non-root user. Dry-runs need only Python and the manifest.

From this repository's root:

```sh
# Default is an offline plan: no download, packaging command, or output writes.
python3 scripts/package-tools.py --package vmn --format deb --arch amd64
python3 scripts/package-tools.py --package vmp --format arch --arch x86_64 --dry-run

# Explicit build: download, check archive size + SHA256, validate, then stage.
python3 scripts/package-tools.py --package vmn --format deb --arch arm64 \
  --output /tmp/uekomundo-debs --build
python3 scripts/package-tools.py --package checkout --format arch --arch aarch64 \
  --output /tmp/uekomundo-arch --build
```

Options:

- `--manifest PATH`: defaults to `$RELEASE_MANIFEST`, otherwise this repository's
  root `releases.json`. The manifest uses `schemaVersion: 1` and a `packages` array
  with `name`, `sourceRepository`, `sourcePath`, and historical `releases`. Each
  release records `version`, `sourceTag`, mirrored `tag`, `prerelease`, and `assets`
  with `name`, `sha256`, `size`, and `urls.repo` / `urls.homebrewTap`.
- `--package`: `vmn`, `vmp`, `checkout`, `rce`, `relay`, or `vault-sync`.
- `--format`: `deb` or `arch`.
- `--arch`: `amd64` / `x86_64` or `arm64` / `aarch64`; defaults to the host.
- `--output DIRECTORY`: staging directory; direct helper calls default to
  `build/packages/<format>/<architecture>`. Existing filenames are never replaced.
- `--dry-run`: explicitly request the default behavior. `--build` is required to
  perform downloads and packaging; it is mutually exclusive with `--dry-run`.

Selection uses the highest stable **numeric semantic version with an archive for
that architecture**, not the order of manifest entries, an unversioned `latest`
URL, or a hardcoded package version. If a newer stable release has no archive for
an architecture, the latest compatible stable release is selected. Both
`linux-amd64` / `linux-x86_64` and `linux-arm64` / `linux-aarch64` archive
names are supported, including historical VMP archives. Debian versions drop the leading `v`; Arch
versions also translate a SemVer build-metadata `+` to `_` for `makepkg`.

Only the selected asset's exact HTTPS
`github.com/UekoMundo/repo/releases/download/<tag>/<asset>` URL is accepted;
`homebrewTap` and old upstream URLs are not download fallbacks. TLS remains
verified, and redirects are limited to GitHub and GitHub release-asset hosts.
The helper rejects missing/placeholder digests, invalid sizes, digest or size
mismatches, path traversal, links, special files, and extra archive entries. An
archive must contain one regular binary named for the tool at its root
(`./<tool>` is also allowed). Historical macOS-created archives may additionally
contain one `._<tool>` AppleDouble sidecar; its format and bounds are checked and
it is discarded, never installed. Small historical PAX timestamp/xattr records
are also allowed, with a 64 KiB combined cap enforced before Python's tar parser
runs; path/size/sparse overrides and GNU extensions are rejected. Arbitrary extra
files are still rejected.
The helper installs the binary as `/usr/bin/<tool>` with
mode 0755. No release binary is executed while packaging.

Debian uses `dpkg-deb --build --root-owner-group`; Arch uses the local
`templates/arch/*.PKGBUILD` files with a checksum of the already verified
binary and `makepkg`. Vault Sync declares its native D-Bus runtime dependency
(`libdbus-1-3` on Debian/Ubuntu, `dbus` on Arch). Both stage **unsigned packages**, never regenerate indexes
or deploy. Output into this checkout's signed pools/database directories (or the
`pool`, `dists`, `x86_64` and `aarch64` directories under the current directory) is refused, and an existing
package file or symlink is never overwritten.
