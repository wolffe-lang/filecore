#!/usr/bin/env python3
"""Check a committed source package through a separately locked consumer."""

import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess


def run(args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, env=env, check=True)


def git_bytes(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, check=True, stdout=subprocess.PIPE).stdout


def identity(path):
    return (not set(path.parts[:-1]) & {".git", ".lu-cache", ".hg", ".svn", "vendor"}
            and (path.name == "wolf.pkg" or path.suffix in {".lu", ".wolfi"}))


def compare_vendor(repo, head, consumer, address):
    # The ledger stores a content address, not a Git SHA. Check the vendored
    # identity files against the requested Git snapshot as a second witness.
    vendor = consumer / "vendor" / "wolf" / address.removeprefix("b3:")
    if not (vendor / "wolf.pkg").is_file():
        raise SystemExit("FAIL pkg.vendor_layout: no root manifest at the locked address")
    tree = git_bytes(repo, "ls-tree", "-rz", "--name-only", head).decode().split("\0")
    expected = {name for name in tree if name and identity(Path(name))}
    actual = {item.relative_to(vendor).as_posix() for item in vendor.rglob("*")
              if item.is_file() and identity(item.relative_to(vendor))}
    if expected != actual:
        raise SystemExit("FAIL pkg.vendor_tree: identity-file set differs from Git")
    for name in sorted(expected):
        if (vendor / name).read_bytes() != git_bytes(repo, "show", f"{head}:{name}"):
            raise SystemExit(f"FAIL pkg.vendor_tree: {name} differs from Git")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wolf", type=Path, required=True)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--expect", default="1")
    p.add_argument("--caps", choices=("-", "fs"), default="-")
    a = p.parse_args()
    wolf = a.wolf.resolve(strict=True)
    repo = a.repo.resolve(strict=True)
    work = a.work.absolute()
    work.mkdir()
    origin = work / "origin.git"
    origin.mkdir()
    run(["git", "init", "--bare", "--quiet"], origin)
    run(["git", "fetch", "--quiet", "--no-tags", str(repo),
         a.head + ":refs/tags/v0.0.1"], origin)
    consumer = work / "outside-consumer"
    consumer.mkdir()
    (consumer / "wolf.pkg").write_text(
        'pkg {\n  name: "filecore-smoke",\n  version: "0.0.1",\n  edition: "1",\n'
        '  capabilities: [],\n  deps: { filecore: { git: "' + origin.as_uri()
        + '", tag: "v0.0.1" } },\n}\n', encoding="utf-8")
    (consumer / "smoke.lu").write_text(
        'use filecore\n\nfn main() {\n    print("{filecore.api_version()}")\n}\n', encoding="utf-8")

    def clean_env(name):
        home = work / name
        home.mkdir()
        env = dict(os.environ, HOME=str(home), SHELL="/bin/sh", XDG_CACHE_HOME=str(home / "cache"),
                   XDG_CONFIG_HOME=str(home / "config"), WOLF_CACHE=str(home / "wolf-cache"),
                   WOLF_STORE=str(home / "wolf-store"), GIT_TERMINAL_PROMPT="0")
        env.pop("WOLF_STD", None)
        env.pop("WOLF_RT_LIB", None)
        return env

    online = clean_env("lock-home")
    online["GIT_ALLOW_PROTOCOL"] = "file"
    pinned = git_bytes(origin, "rev-parse", "refs/tags/v0.0.1^{commit}").strip().decode()
    if pinned != a.head:
        raise SystemExit("FAIL pkg.source_pin: synthetic tag names the wrong Git revision")
    run([str(wolf), "update"], consumer, online)
    lock = consumer / "wolf.sum"
    if not lock.is_file():
        raise SystemExit("FAIL pkg.ledger: no wolf.sum")
    entries = [line.strip() for line in lock.read_text(encoding="utf-8").splitlines()
               if line.strip() and not line.lstrip().startswith("#")]
    shape = r"filecore 0\.0\.1 (b3:[0-9a-f]{64}) caps=" + re.escape(a.caps)
    match = re.fullmatch(shape, entries[0]) if len(entries) == 1 else None
    if match is None:
        raise SystemExit(f"FAIL pkg.ledger: wrong entry shape: {entries!r}")
    print(f"PASS pkg.ledger {match[1]}", flush=True)
    run([str(wolf), "vendor"], consumer, online)
    compare_vendor(repo, pinned, consumer, match[1])
    print("PASS pkg.vendor_tree", flush=True)
    # Neither resolver cache nor the origin exists when the build runs.
    origin.rename(work / "withdrawn-origin")
    shutil.rmtree(work / "lock-home")
    offline = clean_env("offline-home")
    offline["GIT_ALLOW_PROTOCOL"] = ""
    binary = consumer / "smoke"
    run([str(wolf), "build", "smoke.lu", "-o", str(binary)], consumer, offline)
    done = subprocess.run([str(binary)], cwd=consumer, env=offline, check=True, capture_output=True)
    print("PASS pkg.offline", flush=True)
    if done.stdout != (a.expect + "\n").encode() or done.stderr:
        raise SystemExit("FAIL pkg.import_value: " + repr((done.stdout, done.stderr)))
    print("PASS pkg.import_value")


if __name__ == "__main__":
    main()
