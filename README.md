# UekoMundo package repository

The source of <https://repo.vineelsai.com> (served from `repo.vineelsai.dev`): signed
APT repositories for Debian and Ubuntu, a signed Arch Linux repository, and the client
configuration for the Ciel OS RPM repository.

| Repository | Install instructions | Signing key |
| --- | --- | --- |
| Debian | [linux/debian/](https://repo.vineelsai.com/linux/debian/) | `9C3B5573B872CBDECE21747B4431E64723B4ADDE` |
| Ubuntu | [linux/ubuntu/](https://repo.vineelsai.com/linux/ubuntu/) | same key |
| Arch Linux | [linux/arch/](https://repo.vineelsai.com/linux/arch/) | same key |
| Ciel OS | [linux/ciel/](https://repo.vineelsai.com/linux/ciel/) | `16F5EE596CDF4524AB4C29B62F83E8AC85054F93` |

Published package files are never deleted. Debian and Ubuntu also keep every old version
installable through `apt`; Arch and Ciel indexes list the newest version of each package
(details in [docs/packaging.md](docs/packaging.md#how-old-versions-are-kept)).

## Where to start

| You want to | Read |
| --- | --- |
| Publish a new version of a tool, or a third-party package | [docs/packaging.md](docs/packaging.md) |
| Publish Ciel OS RPMs | [docs/packaging.md, Part 3](docs/packaging.md#part-3-ciel-os-rpms) |
| Understand or fix the deploy to S3 and CloudFront | [docs/deployment.md](docs/deployment.md) |
| See every `make` target | `make help` |

## Layout

```
linux/<distro>/      exactly what is served: install page, public key, APT dists/ and
                     pool/, Arch x86_64/ and aarch64/, Ciel's ciel.repo and key
releases.json        checksum-pinned first-party release archives (vmn, vmp, checkout,
                     rce, relay, vault-sync)
scripts/
  package-tools.py   stage a first-party .deb or Arch package from releases.json
  apt/               scan.sh and release.sh (shared by Debian and Ubuntu), eza.sh, neovim.sh
  arch/              release.sh (signed repo-add), yay.sh
  ciel/publish.py    verify and upload a signed Ciel RPM repository from its build machine
  render-pages.py    the install pages, from templates/page.html
  stage-site.py      the allowlist of public files that deploys upload
  verify-deployment.py  compare the live site with the committed files
templates/           page.html, arch/*.PKGBUILD
docs/                packaging.md, deployment.md
Makefile             every routine task; `make help` lists them
```

Only the allowlisted public files under `linux/` and `releases.json` are ever uploaded.
Scripts, templates and docs are not.

## Install pages

`linux/*/index.html` are generated. Edit `scripts/render-pages.py` for content or
`templates/page.html` for layout, then run `make pages`. CI fails when a committed page
differs from what the template produces.

## Deployment in short

A merge to `main` runs [deploy.yml](.github/workflows/deploy.yml): it checks the install
pages and the public-file allowlist, uploads the public files with a 15-minute AWS role
and no `--delete`, refreshes CloudFront and checks every live file against the commit.
Pull requests run only the checks, with no credentials.

```sh
make check                                  # what CI checks before deploying
python3 scripts/verify-deployment.py        # read-only: is the live site the commit?
```
