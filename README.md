# UekoMundo package repository

The source of <https://repo.vineelsai.com> (served from `repo.vineelsai.dev`): signed
APT repositories for Debian and Ubuntu, a signed Arch Linux repository, and the client
configuration for the Ciel OS RPM repository. Every package version ever published stays
published.

| Repository | Install instructions | Signing key |
| --- | --- | --- |
| Debian | [linux/debian/](https://repo.vineelsai.com/linux/debian/) | `9C3B5573B872CBDECE21747B4431E64723B4ADDE` |
| Ubuntu | [linux/ubuntu/](https://repo.vineelsai.com/linux/ubuntu/) | same key |
| Arch Linux | [linux/arch/](https://repo.vineelsai.com/linux/arch/) | same key |
| Ciel OS | [linux/ciel/](https://repo.vineelsai.com/linux/ciel/) | `16F5EE596CDF4524AB4C29B62F83E8AC85054F93` |

## Layout

```
linux/<distro>/      exactly what is served: index page, public key, APT dists/ and pool/,
                     Arch x86_64/ and aarch64/; Ciel's ciel.repo and key
releases.json        checksum-pinned first-party release archives (vmn, vmp, checkout, rce,
                     relay, vault-sync)
scripts/
  package-tools.py   stage a first-party .deb or Arch package from releases.json
  apt/               scan.sh, release.sh (Debian and Ubuntu share them), eza.sh, neovim.sh
  arch/              release.sh (signed repo-add), yay.sh
  ciel/publish.py    copy, verify and upload a signed Ciel RPM repository from distro-build
  render-pages.py    the index pages, from templates/page.html
  stage-site.py      the allowlist of public files that deploys upload
  verify-deployment.py  compare the live site with the committed files
templates/           page.html, arch/*.PKGBUILD
docker/              Debian, Ubuntu and Arch packaging images
docs/                deployment.md, packaging.md, proposals
```

Only the allowlisted public files under `linux/` and `releases.json` are ever uploaded;
the tooling, templates and docs are not.

## Adding a first-party release

A new version of a first-party tool becomes installable here in four deliberate steps.

1. **Record the release.** The tool's release must be mirrored to `UekoMundo/repo`
   releases, and its archive's SHA-256 and size added to `releases.json`. A change in
   `UekoMundo/Kenkon` is not enough on its own.
2. **Stage packages.** Packaging is a dry run unless `PACKAGE_ARGS` contains `--build`,
   and it only writes unsigned packages under `build/`:

   ```sh
   make packages-debian                               # plan all six, no network
   make packages-debian PACKAGES='vmn' PACKAGE_ARGS='--arch arm64 --build'
   make packages-arch PACKAGE_ARGS='--arch x86_64 --build'   # needs makepkg, non-root
   docker compose run --rm -e PACKAGE_ARGS='--arch amd64 --build' debian
   ```

   `package-tools.py` downloads only the pinned `github.com/UekoMundo/repo/releases`
   asset, checks its size and SHA-256, accepts an archive holding exactly one regular
   binary named for the tool, and installs it as `/usr/bin/<tool>`. It refuses to write
   into `linux/*/pool`, `dists`, `x86_64` or `aarch64` and never overwrites a package.
   Run `python3 scripts/package-tools.py --help` for its options.
3. **Publish into the repository** (signing environment only, after inspecting the
   staged packages). Copy the new files next to the old ones, never replacing any, then:

   ```sh
   make scan-debian release-debian         # APT: Packages, then signed Release/InRelease
   make scan-ubuntu release-ubuntu
   CPU_ARCH=x86_64 make release-arch                         # preview repo-add
   CPU_ARCH=x86_64 make release-arch RELEASE_ARGS=--write    # signed database update
   ```

   Signing uses the key by fingerprint (`SIGNING_KEY`, default above). APT indexes keep
   every version for `amd64` and `arm64`; Arch's `repo-add --prevent-downgrade` keeps
   history and refuses downgrades.
4. **Merge to `main`.** The deploy workflow uploads the committed public files.

`make help` lists every target. Third-party builds (`make third-party-debian` for
eza and neovim, `make third-party-arch` for yay) download and build from upstream
and are not covered by `releases.json`.

## Index pages

`linux/*/index.html` are generated; edit `scripts/render-pages.py` (content) or
`templates/page.html` (layout), then run `make pages`. CI fails when a committed page
differs from what the template produces.

## Ciel OS (RPM)

Git holds what a Ciel system needs to trust the repository: `linux/ciel/ciel.repo`
(`gpgcheck=1`, `repo_gpgcheck=1`) and the public key `RPM-GPG-KEY-ciel`. The private
key exists only on distro-build; it is never committed, given to CI or copied.

The RPMs (about 1 GB; gcc alone is over GitHub's 100 MB limit) are not in Git. An
operator publishes a repository distro-build has already signed:

```sh
python3 scripts/ciel/publish.py /srv/build/repo/<part>       # copy and verify, plan only
AWS_PROFILE=<operator profile> CLOUDFRONT_DISTRIBUTION_ID=E2Z7ZXX3ESFVL3 \
  python3 scripts/ciel/publish.py /srv/build/repo/<part> --write
```

It verifies the copy as dnf5 would (repomd.xml signed by that exact key, metadata and
every RPM matching it, no extra files), uploads RPMs and metadata first and the signed
`repomd.xml` last, never deletes, invalidates `repodata/` and checks the live
`repomd.xml`. The deploy workflow never writes under `linux/ciel/<arch>/`.

## Deployment

A push to `main` runs [deploy.yml](.github/workflows/deploy.yml): check the index
pages and the public-file allowlist, stage the allowlisted files from committed Git
blobs, take a 15-minute OIDC role, `aws s3 sync` without `--delete`, invalidate
CloudFront and compare every live file with the commit. Pull requests run only the
checks, with no credentials. Details, including the role's limits and what to do when
an upload is denied, are in [docs/deployment.md](docs/deployment.md).

```sh
make check                                  # what CI checks before deploying
python3 scripts/verify-deployment.py        # read-only: is the live site the commit?
```
