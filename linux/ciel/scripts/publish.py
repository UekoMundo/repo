#!/usr/bin/env python3
"""Publish a signed Ciel OS RPM repository from distro-build to repo.vineelsai.com.

The RPMs are too large for Git (gcc alone is over GitHub's 100 MB file limit), so unlike
the deb/Arch pools they are not committed: an operator copies the repository that
distro-build signed (RPMs and repodata, repomd.xml.asc made with the Ciel key, which never
leaves distro-build) and syncs it to s3://repo.vineelsai.com/linux/ciel/<arch>/.

    linux/ciel/scripts/publish.py <dir on distro-build>       fetch and verify, print the plan
    linux/ciel/scripts/publish.py <dir> --write               ... then upload and verify live

Before anything is uploaded the copy is verified the way dnf5 does it: repomd.xml must carry
a good signature from the committed public key (exact fingerprint), every metadata file must
match repomd.xml, every RPM must match primary.xml (SHA-256 and size), and no unlisted file
may be present. The upload never deletes: RPMs and hashed metadata first, repomd.xml.asc and
repomd.xml last, then a CloudFront invalidation of repodata/ and a live check of repomd.xml.
--write uses the operator's own AWS credentials (e.g. AWS_PROFILE), never a stored key, and
needs CLOUDFRONT_DISTRIBUTION_ID (the serving distribution, see the README).
"""
import argparse
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import shlex
import subprocess
import sys
import tempfile
import urllib.request
import xml.etree.ElementTree as ET

FINGERPRINT = "16F5EE596CDF4524AB4C29B62F83E8AC85054F93"
KEY = Path(__file__).resolve().parents[1] / "RPM-GPG-KEY-ciel"
BUCKET = "s3://repo.vineelsai.com"
SITE = "https://repo.vineelsai.dev"
HOST = "vineel@distro-build.tail051bd.ts.net"
NS = {"repo": "http://linux.duke.edu/metadata/repo", "common": "http://linux.duke.edu/metadata/common"}
SAFE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._+~-]*\Z")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def safe_relpath(href):
    p = PurePosixPath(href)
    if p.is_absolute() or not p.parts or not all(SAFE.fullmatch(x) for x in p.parts) or len(p.parts) > 2:
        raise ValueError(f"unsafe location in metadata: {href!r}")
    return p


def verify_signature(repo, gnupg):
    keyring = Path(gnupg) / "ciel.gpg"
    with open(KEY, "rb") as armored, open(keyring, "wb") as out:
        subprocess.run(["gpg", "--batch", "--homedir", gnupg, "--dearmor"], stdin=armored, stdout=out, check=True)
    status = subprocess.run(["gpgv", "--homedir", gnupg, "--status-fd", "1", "--keyring", str(keyring),
                             str(repo / "repodata/repomd.xml.asc"), str(repo / "repodata/repomd.xml")],
                            capture_output=True, text=True)
    sigs = [line.split()[2] for line in status.stdout.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    if status.returncode != 0 or FINGERPRINT not in sigs:
        raise ValueError(f"repomd.xml is not signed by {FINGERPRINT}:\n{status.stdout}{status.stderr}")


def verify(repo):
    """Check the repository the way a client would; return the files it consists of."""
    files = {"repodata/repomd.xml", "repodata/repomd.xml.asc"}
    with tempfile.TemporaryDirectory() as gnupg:
        verify_signature(repo, gnupg)
    primary = None
    for data in ET.parse(repo / "repodata/repomd.xml").getroot().findall("repo:data", NS):
        href = safe_relpath(data.find("repo:location", NS).get("href"))
        want = data.find("repo:checksum", NS)
        if want.get("type") != "sha256" or sha256(repo / href) != want.text.strip():
            raise ValueError(f"metadata file does not match repomd.xml: {href}")
        files.add(str(href))
        if data.get("type") == "primary":
            primary = href
    if primary is None:
        raise ValueError("repomd.xml lists no primary metadata")
    xml = subprocess.run(["zstd", "-dc", str(repo / primary)], capture_output=True, check=True).stdout \
        if primary.suffix == ".zst" else (repo / primary).read_bytes()
    packages = ET.fromstring(xml).findall("common:package", NS)
    for pkg in packages:
        href = safe_relpath(pkg.find("common:location", NS).get("href"))
        want = pkg.find("common:checksum", NS)
        size = int(pkg.find("common:size", NS).get("package"))
        path = repo / href
        if want.get("type") != "sha256" or path.stat().st_size != size or sha256(path) != want.text.strip():
            raise ValueError(f"package does not match primary.xml: {href}")
        files.add(str(href))
    present = {str(p.relative_to(repo)) for p in repo.rglob("*") if p.is_file() or p.is_symlink()}
    if present != files:
        raise ValueError(f"files not described by the signed metadata: {sorted(present - files)}; "
                         f"missing: {sorted(files - present)}")
    if any((repo / f).is_symlink() for f in present):
        raise ValueError("symlinks are not published")
    return len(packages), sorted(files)


def run(cmd, write):
    print("+", shlex.join(cmd))
    if write:
        subprocess.run(cmd, check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("source", help="the signed repository on distro-build, e.g. /srv/build/repo/agent3")
    parser.add_argument("--arch", default="x86_64", choices=["x86_64"])
    parser.add_argument("--host", default=HOST, help="ssh destination of distro-build")
    parser.add_argument("--write", action="store_true", help="upload and invalidate; otherwise verify and plan only")
    args = parser.parse_args()
    if not args.source.startswith("/srv/build/repo/") or ".." in args.source:
        parser.error("source must be a repository under /srv/build/repo/")
    distribution = os.environ.get("CLOUDFRONT_DISTRIBUTION_ID", "")
    if args.write and not re.fullmatch(r"E[A-Z0-9]{8,20}", distribution):
        parser.error("--write needs CLOUDFRONT_DISTRIBUTION_ID (the serving distribution)")

    with tempfile.TemporaryDirectory(prefix="ciel-publish-") as tmp:
        repo = Path(tmp) / "repo"
        repo.mkdir()
        # read-only on distro-build: a tar stream of the signed repository, nothing else
        with subprocess.Popen(["ssh", "-o", "BatchMode=yes", args.host, "tar", "-C", args.source, "-cf", "-", "."],
                              stdout=subprocess.PIPE) as src:
            subprocess.run(["tar", "-x", "--no-same-owner", "--no-same-permissions", "-C", str(repo), "-f", "-"],
                           stdin=src.stdout, check=True)
        if src.returncode != 0:
            sys.exit(f"copy from {args.host}:{args.source} failed")
        count, files = verify(repo)
        size = sum((repo / f).stat().st_size for f in files)
        print(f"verified: {count} packages, {len(files)} files, {size / 2**20:.1f} MiB, "
              f"repomd.xml signed by {FINGERPRINT}")

        dest = f"{BUCKET}/linux/ciel/{args.arch}/"
        # new names first (RPMs, hashed metadata), the signed index last; never --delete
        run(["aws", "s3", "sync", f"{repo}/", dest, "--exclude", "repodata/repomd.xml*",
             "--no-follow-symlinks", "--only-show-errors"], args.write)
        for name in ("repomd.xml.asc", "repomd.xml"):
            run(["aws", "s3", "cp", str(repo / "repodata" / name), f"{dest}repodata/{name}", "--only-show-errors"],
                args.write)
        paths = f"/linux/ciel/{args.arch}/repodata/*"
        if args.write:
            inv = subprocess.run(["aws", "cloudfront", "create-invalidation", "--distribution-id", distribution,
                                  "--paths", paths, "--query", "Invalidation.Id", "--output", "text"],
                                 capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(["aws", "cloudfront", "wait", "invalidation-completed",
                            "--distribution-id", distribution, "--id", inv], check=True)
            url = f"{SITE}/linux/ciel/{args.arch}/repodata/repomd.xml"
            with urllib.request.urlopen(url, timeout=60) as response:
                live = hashlib.sha256(response.read()).hexdigest()
            if live != sha256(repo / "repodata/repomd.xml"):
                sys.exit(f"live {url} differs from the published repomd.xml")
            print(f"published and verified live: {url}")
        else:
            print(f"+ aws cloudfront create-invalidation --distribution-id $CLOUDFRONT_DISTRIBUTION_ID --paths '{paths}'")
            print("plan only; nothing uploaded (add --write)")


if __name__ == "__main__":
    main()
