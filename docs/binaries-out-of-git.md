# Proposal: package binaries out of Git

Status: proposal only. Nothing here has been done, and it rewrites no history.

## Why

The packed repository is about 1 GiB, although the current tree's packages are about
196 MB (Debian pool 67 MB, Ubuntu pool 68 MB, Arch x86_64 36 MB, aarch64 25 MB;
54 package files). Every version ever published stays in history, so each release
grows every clone permanently. Ciel already cannot fit: gcc's RPM alone is over
GitHub's 100 MB file limit, which is why its packages are uploaded from distro-build
rather than committed.

## Shape

1. **S3 becomes the store for package files** (`pool/**.deb`,
   `x86_64|aarch64/*.pkg.tar.*` and their `.sig`). Repository metadata stays in Git:
   APT `dists/`, Arch databases, keys, index pages and `releases.json`. Those are
   small, and they are what clients verify.
2. **A committed manifest** (`linux/packages.json`: path, SHA-256, size) replaces the
   binaries. The signed metadata already pins every package's hash, so the manifest
   adds the uploader's record, not new trust.
3. **Publishing a package** becomes the Ciel pattern: an operator script stages and
   checks the package, uploads it with the operator's own credentials (never
   `--delete`), records it in the manifest, then regenerates and signs metadata, which
   is merged through the normal deploy.
4. **Deploy and verify** read the manifest for package paths. `verify-deployment.py`
   checks those live files against the manifest's hashes as it does today for blobs.

## Costs and open questions

- Package bytes would no longer be reproducible from a clone. Recovery needs the S3
  bucket (versioning or a second copy would cover that).
- Uploading packages needs an operator credential, as Ciel's RPMs already do. The CI
  role would not need package-file writes any more.
- Shrinking existing clones needs a history rewrite (`git filter-repo` on the pools).
  That breaks every existing clone and fork and needs its own decision; the steps above
  stop the growth without it.
