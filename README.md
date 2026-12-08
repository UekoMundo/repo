# UekoMundo package repository

This repository retains historical Linux packages and signed repository metadata.
The first-party Linux builders now consume **public release archives mirrored to
`UekoMundo/repo`**, pinned by SHA256 in the root `releases.json`. They do not clone
or compile the obsolete per-product repositories.

A change in `UekoMundo/Kenkon` is **not** automatically available here: the source
release workflow must publish and mirror a real release, and its actual archive
checksum and size must be recorded in the manifest first. A package entry or a
placeholder Homebrew formula is not evidence of an installable release. All six
first-party tools now have verified stable Linux archives for x86_64 and arm64
and are included in the default build list. The manifest determines the current
version for each package.

## Plan or stage a first-party package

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
`linux/arch/templates/*.PKGBUILD` files with a checksum of the already verified
binary and `makepkg`. Vault Sync declares its native D-Bus runtime dependency
(`libdbus-1-3` on Debian/Ubuntu, `dbus` on Arch). Both stage **unsigned packages**, never regenerate indexes
or deploy. Output into this checkout's signed pools/database directories (or the
current distro bind mount's publication directories) is refused, and an existing
package file or symlink is never overwritten.

## Linux wrappers and Makefiles

```sh
# These default to dry-run and include all six first-party tools.
make -C linux/debian generate
make -C linux/ubuntu generate
make -C linux/arch build

# Explicit staged builds (run in the appropriate Linux packaging environment).
make -C linux/debian generate PACKAGES='vmn vmp' PACKAGE_ARGS='--arch amd64 --build'
make -C linux/arch build PACKAGES='checkout vmn' PACKAGE_ARGS='--arch aarch64 --build'

# Individual wrappers also verify the selected public release.
bash linux/ubuntu/scripts/relay.build.sh --arch amd64
bash linux/debian/scripts/vault-sync.build.sh --arch arm64
```

Debian/Ubuntu wrappers default to `linux/<distro>/build/packages`; Arch defaults
to `linux/arch/packages/staged`. Wrapper arguments are forwarded to the helper,
including overrides of `--output` and `--manifest`. `PACKAGE_TOOLS` can override
the shared helper location. Makefiles invoke Bash, not `sh`, for Bash scripts.
Their default `all` target only plans first-party packaging, not scanning/signing.

Unrelated `eza` and `neovim` builders remain available via
`make -C linux/{debian,ubuntu} third-party`. Their existing upstream build and
pool-copy behavior is unchanged; they are **not** covered by this manifest or the
first-party dry-run/verification guarantees. Arch's existing AUR `yay-bin`
handling is available via `make -C linux/arch third-party`; its signed output now
stays in `packages/yay` rather than being copied into the published pool. These
third-party targets perform real builds and require deliberate opt-in.

## Docker integration and publication boundary

The Debian, Ubuntu, and Arch Compose services still work inside their distro
bind mount at `/home/build/repo`. Read-only mounts at `/opt/release-repo` provide
the shared `scripts`, root `releases.json`, and (for Arch) local templates.
`PACKAGE_TOOLS` and `RELEASE_MANIFEST` point at these mounts; the Dockerfiles
provide Python. Staged output stays in the writable distro build directory.
The root manifest must exist before starting a container.

The normal Linux Compose entrypoints now only invoke first-party packaging;
they default to an offline plan and do not import GPG keys, disable HTTPS
verification, scan/sign indexes, or deploy. Linux services no longer mount a
private signing key or require `.env`; existing signing keys are unchanged. The manifest bind mount fails if the source is missing instead
of creating a directory where the JSON file should be.

```sh
docker compose run --rm debian
# Explicit stage build only; still no signing or deployment.
docker compose run --rm -e PACKAGE_ARGS='--arch amd64 --build' debian
# To choose a subset, invoke the Makefile explicitly:
docker compose run --rm --entrypoint bash debian \
  -lc 'cd /home/build/repo && make generate PACKAGES=vmn PACKAGE_ARGS="--arch amd64"'
```

**Building is not publishing.** Existing signed pools, APT `Packages`/`Release`/
`InRelease`, Arch repository databases, signatures, and index pages are not
updated by the helper. Before clients can install a newly staged version, an
authorized maintainer must inspect it, deliberately add the new version without
replacing historical artifacts, regenerate repository metadata, and sign the
APT release metadata / Arch packages and databases with the proper keys. The
existing explicit `scan` / `release` targets are publication-maintenance tools,
not automatic packaging steps; review them before use. The APT scanner retains all package versions and generates both `amd64` and
`arm64` indexes. Its Release generator records index paths relative to
`dists/stable` and excludes `Release`, `Release.gpg`, and `InRelease` from
checksums, avoiding recursive/stale signature hashes. Arch database updates
preserve historical package files and reject downgrades; `make -C linux/arch
release` now previews the command. Use `RELEASE_ARGS=--write` only in the
signing environment after inspecting the staged packages (and `CPU_ARCH` to
select `x86_64` or `aarch64`). Never upload unsigned
or stale metadata. No production/S3 operation is needed to validate this work.

## Ciel OS (RPM)

`linux/ciel/` is the dnf5 repository for Ciel OS, built and signed on distro-build.
Git holds only what a system needs to trust it: `ciel.repo` (install as
`/etc/yum.repos.d/ciel.repo`), the ASCII-armored public key `RPM-GPG-KEY-ciel`
(fingerprint `16F5EE596CDF4524AB4C29B62F83E8AC85054F93`) and `index.html`. The
deploy workflow publishes those three like any other committed public file.

```sh
sudo curl -fsSL -o /etc/yum.repos.d/ciel.repo https://repo.vineelsai.com/linux/ciel/ciel.repo
sudo rpm --import https://repo.vineelsai.com/linux/ciel/RPM-GPG-KEY-ciel
sudo dnf5 makecache
```

`ciel.repo` sets `gpgcheck=1` (every RPM signed) and `repo_gpgcheck=1` (`repomd.xml`
signed, `repomd.xml.asc`), both with that key. Its private half exists only on
distro-build; it is never committed, given to CI, uploaded or copied elsewhere.

The RPMs and repodata are **not** in Git: one package (gcc) is over GitHub's 100 MB
file limit and a full set is about 1 GB. An operator publishes a repository that
distro-build has already signed with `linux/ciel/scripts/publish.py`:

```sh
# Copy /srv/build/repo/<part> from distro-build (read-only) and verify it like dnf5 does:
# repomd.xml signed by the key above, metadata and every RPM matching it, no extra files.
python3 linux/ciel/scripts/publish.py /srv/build/repo/agent3
# Then upload with the operator's own AWS credentials (no stored key, no --delete):
# RPMs and hashed metadata first, repomd.xml.asc and repomd.xml last, then a
# CloudFront invalidation of repodata/ and a live check of repomd.xml.
AWS_PROFILE=prod CLOUDFRONT_DISTRIBUTION_ID=E2Z7ZXX3ESFVL3 \
  python3 linux/ciel/scripts/publish.py /srv/build/repo/agent3 --write
```

The deploy workflow never touches `linux/ciel/<arch>/` (nothing there is committed,
and it syncs without `--delete`), so the two publication paths do not overlap.

## Public CI and production deployment

Pull requests run credential-free packaging/staging tests on GitHub-hosted runners.
The entire **Upload to Amazon S3** job is limited to a validated `push` to
`UekoMundo/repo`'s `main` branch. PRs do not acquire AWS credentials, request an
OIDC token, upload to S3, or invalidate CloudFront. No `pull_request_target` or
privileged follow-up workflow executes PR code.

Production uses a dedicated, short-lived OIDC role. Its trust must match the
repository's actual immutable-ID subject, ending in `:ref:refs/heads/main`, with
`aud` exactly `sts.amazonaws.com`; repository-wide/organization-wide wildcard
subjects and PR subjects are not allowed. The local AWS SSO `prod` profile is
only an operator authentication method for configuring that role, never a CI
credential source. Do not export or copy SSO keys/tokens into GitHub.

The role permits listing this site's bucket, writing only the public site paths,
and creating/reading invalidations for this site's single serving CloudFront distribution. It
has no object-deletion, IAM, unrelated-bucket or unrelated-distribution access.
The S3 bucket remains private with all four Public Access Block settings enabled;
public delivery is through its existing CloudFront origin access control, not
public bucket ACLs or a public bucket policy.

Deployment no longer cleans then syncs the entire checkout. `scripts/stage-site.py`
plans an allowlisted payload from immutable **committed Git blobs** by default:

```sh
python3 scripts/stage-site.py
# Explicit staging into a NEW directory outside this checkout, still no AWS call:
python3 scripts/stage-site.py --output /tmp/package-site --write
```

Only `releases.json`, Linux index pages/public GPG keys, APT metadata/pools,
Arch packages/databases/signatures, and Ciel's `ciel.repo`/public key/index page
are selected.
Source, build/staging outputs, tests, Git metadata, local/untracked/modified files,
credentials and arbitrary root files are not copied.
Arch database aliases are materialized from their exact committed sibling
compressed database/signature; filesystem symlinks are never followed. Other
public-path symlinks fail closed. Existing signed bytes are not regenerated.
The AWS CLI syncs only that staged directory without `--delete` or public ACLs,
so historical objects outside the current payload are retained. That includes the
former F-Droid repository under `fdroid/`, which is no longer in Git, built or
verified; removing its objects from S3 is a separate, manual decision. Production
credentials are acquired only after staging succeeds. Workflow actions are
pinned to full commit SHAs and checkout does not persist its GitHub token.

The `.com` package URLs redirect to `https://repo.vineelsai.dev`. The deployment
secret `CLOUDFRONT_DISTRIBUTION_ID` must identify the serving `.dev` distribution,
`E2Z7ZXX3ESFVL3`, rather than the legacy `.com` redirect distribution. The role's
CloudFront policy permits only `CreateInvalidation` and `GetInvalidation` on that
distribution. Deployment waits for cache invalidation to complete, then runs
`python3 scripts/verify-deployment.py` to compare the SHA256 and size of every
live public file with the committed payload. This read-only check also works
locally. It follows redirects only between the known HTTPS package-site hosts
and fails on stale metadata, missing packages, or unexpected bytes.

## Offline tests

```sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
```

The stdlib test suite uses deterministic fixture archives and fake network and
packaging calls. It covers stable/architecture selection, legacy VMP naming,
manifest/URL/redirect trust boundaries, SHA256 and size failures, unsafe archive
entries, `/usr/bin` staging, actual version metadata, dry-run observability,
refusal to replace history, protected outputs, wrapper/Makefile wiring, and
mocked `dpkg-deb` / `makepkg` invocations. It performs no public downloads,
repository signing/regeneration, deployment, or production action.
