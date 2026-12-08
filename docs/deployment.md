# Deployment

## What runs

`.github/workflows/deploy.yml` has two jobs.

**Validate** runs on every pull request and every push to `main`, with read-only
repository access and no secrets:

- `scripts/render-pages.py --check`: the committed index pages match the template.
- `scripts/stage-site.py`: plans the public payload from committed Git blobs and fails
  on anything unsafe (a symlink other than an Arch database alias, an unexpected mode).

**Upload to Amazon S3** runs only for a validated `push` to `main` of `UekoMundo/repo`
(the condition guards the whole job, including credential acquisition):

1. Check out the exact validated commit without persisting the GitHub token.
2. Stage the allowlisted files into `$RUNNER_TEMP/public-site` *before* any credential
   exists (`scripts/stage-site.py --write`).
3. Assume the deployment role via GitHub OIDC for 15 minutes.
4. `aws s3 sync` the staged directory to `s3://repo.vineelsai.com/` with
   `--no-follow-symlinks` and **without `--delete`**, so historical objects outside the
   current payload (old package versions, the former F-Droid repository under
   `fdroid/`) are retained. Removing any of them is a separate, manual decision.
5. Invalidate `/*` on the serving distribution `E2Z7ZXX3ESFVL3` (`repo.vineelsai.dev`)
   and wait for it to complete. `CLOUDFRONT_DISTRIBUTION_ID` must name that
   distribution, not the legacy `.com` redirect distribution.
6. `scripts/verify-deployment.py`: fetch every public file and compare its SHA-256 and
   size with the commit. Redirects are followed only between the two package-site
   hosts. It is read-only and also works locally.

Workflow actions are pinned to full commit SHAs. No `pull_request_target` or privileged
follow-up workflow runs PR code.

## What is public

`scripts/stage-site.py` is an allowlist, not a denylist:

- `releases.json`
- `linux/{debian,ubuntu,arch}/index.html` and the public keys `linux/debian/gpg`,
  `linux/ubuntu/gpg` (the Arch page imports the same key from `linux/debian/gpg`)
- `linux/ciel/index.html`, `ciel.repo`, `RPM-GPG-KEY-ciel`
- APT `dists/**` index files (`Release`, `InRelease`, `Release.gpg`, `Packages`,
  `Sources`, `Contents-*`, compressed) and `pool/**.deb`
- Arch `x86_64/` and `aarch64/` packages, databases and signatures. The
  `*.db`/`*.files` aliases are materialized from their exact committed sibling
  `*.tar.{gz,xz,zst}`; filesystem symlinks are never followed.

Source, tooling, templates, build output, docs, untracked or modified files and
credentials are never staged. Existing signed bytes are never regenerated.

## The deployment role

The role (secret `AWS_ASSUME_ROLE`) is dedicated and short-lived. Its trust matches this
repository's immutable-ID subject ending in `:ref:refs/heads/main` with `aud`
`sts.amazonaws.com`; wildcard and pull-request subjects are not allowed. It may list the
bucket, write only the public site paths, and create and read invalidations on
`E2Z7ZXX3ESFVL3`. It has no object deletion, IAM, other-bucket or other-distribution
access. The bucket stays private with all four Public Access Block settings on; delivery
is through CloudFront origin access control.

The local AWS SSO `prod` profile is an operator credential for configuring the role
(and for `scripts/ciel/publish.py`), never a CI credential. Never copy SSO keys or tokens
into GitHub.

**A new public path needs the role first.** When the allowlist gains a path outside the
role's write prefixes, the sync step fails with
`AccessDenied ... s3:PutObject ... because no identity-based policy allows` for those
objects (the other files still upload), invalidation and the live check are skipped, and
every later deploy fails the same way until the role's `s3:PutObject` resources include
the new prefix (for example `arn:aws:s3:::repo.vineelsai.com/linux/ciel/*`). Extend the
role before merging such a change.
