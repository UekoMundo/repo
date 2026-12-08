# Packaging and publishing

This guide explains how a program becomes something people can install from
<https://repo.vineelsai.com> with `apt`, `pacman` or `dnf`. It is written for someone who
has never touched this repository. Read the first two sections once, then jump to the
part you need.

- [The big picture](#the-big-picture)
- [Words used in this guide](#words-used-in-this-guide)
- [What you need](#what-you-need)
- [Part 1: publish a new version of a first-party tool](#part-1-publish-a-new-version-of-a-first-party-tool)
- [Part 2: third-party packages (eza, neovim, yay)](#part-2-third-party-packages-eza-neovim-yay)
- [Part 3: Ciel OS RPMs](#part-3-ciel-os-rpms)
- [How old versions are kept](#how-old-versions-are-kept)
- [Reference: package-tools.py](#reference-package-toolspy)
- [When something goes wrong](#when-something-goes-wrong)

## The big picture

The site serves four repositories:

| Repository | Format | Package files live in | Signed by |
| --- | --- | --- | --- |
| Debian | `.deb` for `apt` | Git, `linux/debian/pool/` | repository key `9C3B5573B872CBDECE21747B4431E64723B4ADDE` |
| Ubuntu | `.deb` for `apt` | Git, `linux/ubuntu/pool/` | the same key |
| Arch Linux | `.pkg.tar.zst` for `pacman` | Git, `linux/arch/x86_64/` and `aarch64/` | the same key |
| Ciel OS | `.rpm` for `dnf5` | S3 only, uploaded from the Ciel build machine | Ciel key `16F5EE596CDF4524AB4C29B62F83E8AC85054F93` |

Publishing a Debian, Ubuntu or Arch package always goes through the same three stages,
each with its own tool. They are kept apart on purpose: building can run anywhere, so it
must never be able to sign or publish anything.

```
 1. Build                     2. Add and sign                 3. Deploy
 package-tools.py             copy into linux/<distro>/       merge to main;
 (make packages-*)      ──►   make scan-* / release-*   ──►   GitHub Actions uploads
 unsigned file in build/      on the machine with the key;    the committed files
                              commit the result               (see deployment.md)
```

Ciel OS works differently because its packages are too big for Git: they are built,
signed and uploaded from the Ciel build machine ([Part 3](#part-3-ciel-os-rpms)).

## Words used in this guide

- **Package**: one installable file, such as `vmn_1.0.0_amd64.deb`.
- **Repository metadata, or index**: the files that list which packages exist and their
  checksums. `apt` reads `dists/stable/…/Packages` and `Release`, `pacman` reads
  `vineelsai-arch-repo.db`, and `dnf` reads `repodata/repomd.xml`. A package that is not
  in the index cannot be installed through the package manager, even if its file is
  online.
- **Signing**: the index is signed with a private GPG key. Clients hold the public key
  and refuse an index whose signature doesn't match, so nobody can add a package without
  the private key. Private keys are never in this repository or in CI.
- **Pool**: the folder of `.deb` files, `linux/<distro>/pool/main/`.
- **Staging**: building a package into `build/`, a scratch folder that is never
  published. Staged packages are unsigned.
- **First-party tool**: a UekoMundo program (`vmn`, `vmp`, `checkout`, `rce`, `relay`,
  `vault-sync`). Their release archives are pinned by checksum in `releases.json`.
- **Third-party package**: something built from another project's source (`eza`,
  `neovim`, `yay`). Not pinned in `releases.json`.

## What you need

| To do this | You need |
| --- | --- |
| Plan a build (dry run) | Python 3.9 or newer |
| Build `.deb` packages | `dpkg-deb` (on Debian or Ubuntu) |
| Build Arch packages | Arch Linux with `makepkg`, run as a normal user (not root) |
| Scan and sign APT indexes | `dpkg-scanpackages` (package `dpkg-dev`) and `gpg` holding the repository key |
| Sign the Arch database | `repo-add` (from `pacman`) and `gpg` holding the repository key |
| Publish Ciel RPMs | SSH to the Ciel build machine and your own AWS sign-in (Part 3) |
| Deploy | Nothing local: merging to `main` deploys ([deployment.md](deployment.md)) |

Every command below runs from the repository root. `make help` lists all targets.

## Part 1: publish a new version of a first-party tool

### Step 1: record the release

The packaging script only trusts archives listed in `releases.json` with their exact size
and SHA-256, and only downloads them from this repository's own GitHub releases
(`github.com/UekoMundo/repo/releases/download/<tag>/<asset>`).

1. Mirror the tool's release archives (for example `vmn-linux-amd64.tar.gz`) to a release
   on `UekoMundo/repo`.
2. Add a release entry for the tool in `releases.json`: the version, the tags, and each
   archive's `name`, `sha256` and `size`. The fields are listed in the
   [reference](#reference-package-toolspy).

A new tag in the tool's own repository is not enough. Until the release is in
`releases.json`, the packaging script cannot see it.

### Step 2: stage the packages

Without `--build`, packaging only prints what it would do. With `--build` it downloads
the pinned archive, checks it and writes an unsigned package under `build/`.

```sh
make packages-debian                                              # plan all six tools
make packages-debian PACKAGES='vmn' PACKAGE_ARGS='--arch arm64 --build'
make packages-ubuntu PACKAGES='vmn' PACKAGE_ARGS='--arch amd64 --build'
make packages-arch   PACKAGES='vmn' PACKAGE_ARGS='--arch x86_64 --build'
```

Look at what you built before going on, for example with `dpkg-deb --info` and
`dpkg-deb --contents`. Each package installs exactly one file, the tool's binary, as
`/usr/bin/<tool>`.

### Step 3: add the packages and sign the indexes

Do this on the machine that holds the repository signing key. Copy the staged files
**next to** the existing ones. Never replace or delete an older package.

APT (repeat with `ubuntu`):

```sh
cp build/debian/packages/vmn_1.1.0_arm64.deb linux/debian/pool/main/
make scan-debian       # rebuild dists/stable/main/binary-*/Packages from the pool
make release-debian    # write dists/stable/Release and sign it (Release.gpg, InRelease)
```

Arch (repeat with `aarch64`):

```sh
cp build/arch/packages/vmn-1.1.0-1-x86_64.pkg.tar.zst linux/arch/x86_64/
CPU_ARCH=x86_64 make release-arch                         # print the repo-add command only
CPU_ARCH=x86_64 make release-arch RELEASE_ARGS=--write    # update and sign the database
```

Both sign with the key named by `SIGNING_KEY`, a fingerprint that defaults to the
repository key above.

### Step 4: commit and merge

Commit the new package files together with every changed index file, open a pull request
and merge it. The pull request only runs checks. The merge to `main` uploads the files and
verifies the live site ([deployment.md](deployment.md)).

## Part 2: third-party packages (eza, neovim, yay)

These scripts download or clone the upstream project and build it, so they only run when
you ask for them.

```sh
make third-party-debian     # eza and neovim .debs, copied into linux/debian/pool/main/
make third-party-ubuntu     # the same for Ubuntu
make third-party-arch       # yay from the AUR's yay-bin PKGBUILD, left in build/arch/yay
```

Unlike first-party packaging, the APT scripts copy their result into the pool themselves.
Afterwards, rescan and re-sign with `make scan-<distro> release-<distro>`. For `yay`, copy
the package into `linux/arch/<arch>/` and run `make release-arch` as in Part 1.

## Part 3: Ciel OS RPMs

Ciel OS is a separate Linux distribution built on its own build machine (distro-build,
reached over Tailscale). Its packages differ from the others in two ways.

- **They are not in Git.** The set is about 1 GB, and `gcc` alone is larger than GitHub's
  100 MB file limit. Git keeps only what a Ciel system needs to trust the repository:
  `linux/ciel/ciel.repo` (with `gpgcheck=1` and `repo_gpgcheck=1`) and the public key
  `linux/ciel/RPM-GPG-KEY-ciel`.
- **They are signed with their own key, which never leaves the build machine.** That
  machine builds and signs the RPMs, generates `repodata/` and signs `repomd.xml`.

An operator then publishes that signed repository with `scripts/ciel/publish.py`:

```sh
# 1. Copy and verify only, and print what would be uploaded.
python3 scripts/ciel/publish.py /srv/build/repo/<name>

# 2. Upload, refresh the cache and check the live site.
AWS_PROFILE=<your operator profile> CLOUDFRONT_DISTRIBUTION_ID=E2Z7ZXX3ESFVL3 \
  python3 scripts/ciel/publish.py /srv/build/repo/<name> --write
```

What the script does, in order:

1. Copies the repository from the build machine over SSH, without changing anything
   there.
2. Verifies the copy the way `dnf5` would: `repomd.xml` must be signed by the exact Ciel
   key committed here, every metadata file must match `repomd.xml`, every RPM must match
   its size and SHA-256 in the metadata, and there must be no unlisted files.
3. With `--write`, uploads to `s3://repo.vineelsai.com/linux/ciel/x86_64/`: RPMs and
   metadata first, the signed `repomd.xml` last, so a client never sees an index pointing
   at files that are not online yet. It never deletes anything.
4. Invalidates `linux/ciel/x86_64/repodata/*` on CloudFront and checks the live
   `repomd.xml`.

`--write` uses your own AWS sign-in, such as an SSO profile, never a stored key. The
GitHub deploy never writes under `linux/ciel/x86_64/`.

## How old versions are kept

Nothing here deletes a published package file, and the deploy never runs
`aws s3 sync --delete`. What differs is whether the package manager can still see an old
version.

| Repository | Old package files | Can the package manager install an old version? |
| --- | --- | --- |
| Debian, Ubuntu | Stay in the pool, in Git and online | Yes. `scripts/apt/scan.sh` runs `dpkg-scanpackages --multiversion`, so every version is in the index, for example `apt install vmn=0.3.4`. |
| Arch Linux | Stay in the folder, in Git and online | Not through the database: a `pacman` database lists one version per package, the newest (`repo-add --prevent-downgrade`). An old file can still be installed directly with `pacman -U <url>`. |
| Ciel OS | Stay in S3, because publishing never deletes | Not through `dnf`: the build machine's repository swaps a package's old RPM for the new one before the index is built, so the index lists only the latest. The old file stays online at its old URL. |

## Reference: package-tools.py

`scripts/package-tools.py` turns a checksum-pinned release archive from `releases.json`
into an unsigned `.deb` or Arch package. `make packages-<distro>` runs it for every tool
in `PACKAGES`, and you can also call it directly.

```sh
# The default is an offline plan: no download, no packaging command, no writes.
python3 scripts/package-tools.py --package vmn --format deb --arch amd64
python3 scripts/package-tools.py --package vmp --format arch --arch x86_64 --dry-run

# Build: download, check the archive's size and SHA-256, validate, then stage.
python3 scripts/package-tools.py --package vmn --format deb --arch arm64 \
  --output /tmp/uekomundo-debs --build
```

Options:

- `--package`: `vmn`, `vmp`, `checkout`, `rce`, `relay` or `vault-sync`.
- `--format`: `deb` or `arch`.
- `--arch`: `amd64` or `x86_64`, `arm64` or `aarch64`. Defaults to the current machine.
- `--output DIRECTORY`: where to write. Direct calls default to
  `build/packages/<format>/<architecture>`. Existing files are never replaced.
- `--build` performs the download and packaging. `--dry-run` asks for the default plan
  explicitly. The two cannot be combined.
- `--manifest PATH`: defaults to `$RELEASE_MANIFEST`, otherwise `releases.json`.

The `releases.json` format: `schemaVersion: 1` and a `packages` array. Each package has
`name`, `sourceRepository`, `sourcePath` and a list of `releases`. Each release has
`version`, `sourceTag`, the mirrored `tag`, `prerelease` and `assets`, and each asset has
`name`, `sha256`, `size` and `urls.repo` / `urls.homebrewTap`.

Which version is chosen: the highest stable, numeric semantic version that has an archive
for the requested architecture. Manifest order, a `latest` URL or a hard-coded version
are never used. If the newest stable release has no archive for an architecture, the
newest one that does is used. Archive names with `linux-amd64`, `linux-x86_64`,
`linux-arm64` or `linux-aarch64` are all recognized. Debian versions drop a leading `v`,
and Arch versions also turn a SemVer `+` into `_` for `makepkg`.

Safety checks, so a bad archive cannot become a package:

- Only the exact `github.com/UekoMundo/repo/releases/download/<tag>/<asset>` URL is
  downloaded, over verified TLS, following redirects only to GitHub hosts. The
  `homebrewTap` URL and old upstream URLs are never used as fallbacks.
- Missing or placeholder digests, wrong sizes and wrong SHA-256 values are rejected.
- The archive must hold exactly one regular file at its root, the binary named for the
  tool (`./<tool>` is fine). Links, special files, path tricks and extra files are
  rejected. Older archives made on macOS may also hold one `._<tool>` metadata file,
  which is checked and discarded. Small PAX timestamp records are allowed (64 KiB in
  total, checked before Python's tar reader runs). GNU extensions and PAX path, size or
  sparse overrides are rejected.
- The release binary is never run during packaging.

How the package is made: Debian uses `dpkg-deb --build --root-owner-group`, and Arch uses
`templates/arch/<tool>.PKGBUILD` with the verified binary's checksum and `makepkg`.
`vault-sync` depends on D-Bus (`libdbus-1-3` on Debian and Ubuntu, `dbus` on Arch). The
script refuses to write into a published folder (`pool`, `dists`, `x86_64`, `aarch64`)
and never overwrites a file or symlink.

## When something goes wrong

- **Nothing was built after `make packages-*`.** That was the dry run. Add
  `PACKAGE_ARGS='--build'`.
- **The script can't find a version.** The release is missing from `releases.json`, is
  marked `prerelease`, or has no archive for that architecture.
- **Digest or size mismatch.** The archive on the release differs from `releases.json`.
  Find out why before changing the recorded hash.
- **`makepkg` refuses to run.** It must not run as root. Use a normal user.
- **`apt` says the Release file isn't signed or doesn't match.** `make release-<distro>`
  wasn't run after the last scan, or ran without the key. Run both again and commit every
  changed file under `dists/`.
- **The pull request's Validate check fails on index pages.** Run `make pages` and commit
  the result.
