# Package repository maintenance. Everything here runs from the repository root.
#
# Packaging only stages unsigned packages under build/ and is a dry run unless
# PACKAGE_ARGS includes --build. Scanning, signing and deploying are separate,
# explicit steps (see README.md).

APT_DISTROS := debian ubuntu
PACKAGES ?= checkout rce vmn vmp relay vault-sync
PACKAGE_ARGS ?=
RELEASE_ARGS ?=
# The repository signing key, by fingerprint (public half: linux/debian/gpg, linux/ubuntu/gpg).
SIGNING_KEY ?= 9C3B5573B872CBDECE21747B4431E64723B4ADDE

.PHONY: help build debian_amd64 ubuntu_amd64 arch_amd64 \
	$(addprefix packages-,$(APT_DISTROS) arch) $(addprefix scan-,$(APT_DISTROS)) \
	$(addprefix release-,$(APT_DISTROS) arch) $(addprefix third-party-,$(APT_DISTROS) arch) \
	pages check clean

help:
	@echo 'build | debian_amd64 | ubuntu_amd64 | arch_amd64   run packaging in Docker'
	@echo 'packages-<debian|ubuntu|arch>                      stage first-party packages (dry run)'
	@echo 'scan-<debian|ubuntu>                               regenerate APT Packages indexes'
	@echo 'release-<debian|ubuntu|arch>                       sign repository metadata'
	@echo 'third-party-<debian|ubuntu|arch>                   build eza/neovim or yay (real builds)'
	@echo 'pages                                              regenerate index pages from templates/'
	@echo 'check                                              offline checks CI runs before deploying'

# Docker: the checkout is mounted read-only, build/ writable.
build: debian_amd64 arch_amd64

debian_amd64 ubuntu_amd64 arch_amd64:
	mkdir -p build
	docker compose run --rm --build $(@:_amd64=)

# First-party packages from releases.json (scripts/package-tools.py).
$(addprefix packages-,$(APT_DISTROS)): packages-%:
	@set -e; for package in $(PACKAGES); do \
		python3 scripts/package-tools.py --package $$package --format deb \
			--output build/$*/packages $(PACKAGE_ARGS); \
	done

packages-arch:
	@set -e; for package in $(PACKAGES); do \
		python3 scripts/package-tools.py --package $$package --format arch \
			--output build/arch/packages $(PACKAGE_ARGS); \
	done

# APT metadata: scan the pool, then write and sign Release, Release.gpg and InRelease.
$(addprefix scan-,$(APT_DISTROS)): scan-%:
	cd linux/$* && bash ../../scripts/apt/scan.sh

$(addprefix release-,$(APT_DISTROS)): release-%:
	cd linux/$*/dists/stable && rm -f Release Release.gpg InRelease
	cd linux/$* && bash ../../scripts/apt/release.sh > dists/stable/Release
	gpg --local-user $(SIGNING_KEY) --armor --detach-sign \
		--output linux/$*/dists/stable/Release.gpg linux/$*/dists/stable/Release
	gpg --local-user $(SIGNING_KEY) --armor --clearsign \
		--output linux/$*/dists/stable/InRelease linux/$*/dists/stable/Release

# Arch: previews repo-add unless RELEASE_ARGS=--write; CPU_ARCH selects x86_64 or aarch64.
release-arch:
	cd linux/arch && SIGNING_KEY=$(SIGNING_KEY) bash ../../scripts/arch/release.sh $(RELEASE_ARGS)

# Upstream third-party builds; real downloads and builds, explicit opt-in only.
$(addprefix third-party-,$(APT_DISTROS)): third-party-%:
	bash scripts/apt/eza.sh linux/$* build/$*/third-party
	bash scripts/apt/neovim.sh linux/$* build/$*/third-party

third-party-arch:
	bash scripts/arch/yay.sh build/arch/yay

pages:
	python3 scripts/render-pages.py --write

check:
	python3 scripts/render-pages.py --check
	python3 scripts/stage-site.py > /dev/null

clean:
	rm -rf build
