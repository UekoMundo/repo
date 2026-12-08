#!/usr/bin/env python3
"""Render the public index pages under linux/ from templates/page.html.

    scripts/render-pages.py            show which pages differ from the template (no writes)
    scripts/render-pages.py --check    exit 1 when a committed page differs (CI)
    scripts/render-pages.py --write    rewrite the pages

Command blocks are written without indentation, so what a reader copies is
exactly the command, and every embedded value is HTML-escaped.
"""
import argparse
from html import escape
from pathlib import Path
from string import Template
import sys

ROOT = Path(__file__).resolve().parents[1]
SITE = "https://repo.vineelsai.com"
REPO_KEY = "9C3B 5573 B872 CBDE CE21  747B 4431 E647 23B4 ADDE"
CIEL_KEY = "16F5 EE59 6CDF 4524 AB4C  29B6 2F83 E8AC 8505 4F93"
TOOLS = "vmn vmp checkout rce relay vault-sync"


def apt(distro):
    return [
        ("Add the repository's signing key:",
         f"sudo install -d -m 0755 /etc/apt/keyrings\n"
         f"curl -fsSL {SITE}/linux/{distro}/gpg | sudo gpg --dearmor -o /etc/apt/keyrings/vineelsai.gpg"),
        ("Add the repository:",
         f'echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/vineelsai.gpg] '
         f'{SITE}/linux/{distro} stable main" | sudo tee /etc/apt/sources.list.d/vineelsai.list > /dev/null'),
        ("Install:", f"sudo apt update\nsudo apt install {TOOLS}"),
        (f"<code>Release</code> and <code>InRelease</code> are signed with key <code>{REPO_KEY}</code>.", None),
    ]


PAGES = {
    "linux/debian/index.html": ("Repo for Debian", apt("debian")),
    "linux/ubuntu/index.html": ("Repo for Ubuntu", apt("ubuntu")),
    "linux/arch/index.html": ("Repo for Arch Linux", [
        ("Add the following to <code>/etc/pacman.conf</code>:",
         f"[vineelsai-arch-repo]\nServer = {SITE}/linux/arch/$arch"),
        ("Trust the signing key and install:",
         f"curl -fsSL {SITE}/linux/debian/gpg | sudo pacman-key --add -\n"
         f"sudo pacman-key --lsign-key {REPO_KEY.replace(' ', '')}\n"
         f"sudo pacman -Syu {TOOLS}"),
        (f"Packages and databases are signed with key <code>{REPO_KEY}</code>.", None),
    ]),
    "linux/ciel/index.html": ("Repo for Ciel OS", [
        ("On Ciel OS, add the repository and its signing key:",
         f"sudo curl -fsSL -o /etc/yum.repos.d/ciel.repo {SITE}/linux/ciel/ciel.repo\n"
         f"sudo rpm --import {SITE}/linux/ciel/RPM-GPG-KEY-ciel\n"
         "sudo dnf5 makecache"),
        ("Packages and <code>repomd.xml</code> are signed with the Ciel OS packages key, "
         f"fingerprint <code>{CIEL_KEY}</code>.", None),
    ]),
}


def render(title, sections):
    body = []
    for text, command in sections:
        body.append(f"<p>{text}</p>")
        if command is not None:
            body.append(f"<pre><code>{escape(command, quote=False)}</code></pre>")
    page = Template((ROOT / "templates/page.html").read_text(encoding="utf-8"))
    return page.substitute(title=escape(title), body="\n".join(body))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="exit 1 if a committed page is out of date")
    mode.add_argument("--write", action="store_true", help="rewrite out-of-date pages")
    args = parser.parse_args()
    stale = []
    for path, (title, sections) in PAGES.items():
        target = ROOT / path
        page = render(title, sections)
        if not target.exists() or target.read_text(encoding="utf-8") != page:
            stale.append(path)
            if args.write:
                target.write_text(page, encoding="utf-8")
    for path in stale:
        print(("rendered " if args.write else "out of date: ") + path)
    if not stale:
        print(f"{len(PAGES)} pages up to date")
    if args.check and stale:
        print("run: make pages", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
