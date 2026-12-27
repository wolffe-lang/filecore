#!/usr/bin/env python3
"""Check a committed source package through a separately locked consumer."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess


def run(args, cwd, env=None):
    return subprocess.run(args, cwd=cwd, env=env, check=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wolf", type=Path, required=True)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--expect", default="1")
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
                   XDG_CONFIG_HOME=str(home / "config"), GIT_TERMINAL_PROMPT="0")
        env.pop("WOLF_STD", None)
        env.pop("WOLF_RT_LIB", None)
        return env

    online = clean_env("lock-home")
    run([str(wolf), "update"], consumer, online)
    lock = consumer / "wolf.sum"
    if not lock.is_file() or a.head not in lock.read_text(encoding="utf-8"):
        raise SystemExit("FAIL pkg.lock_pin: wolf.sum did not pin the tested commit")
    run([str(wolf), "vendor"], consumer, online)
    # Neither resolver cache nor the origin exists when the build runs.
    origin.rename(work / "withdrawn-origin")
    shutil.rmtree(work / "lock-home")
    offline = clean_env("offline-home")
    offline["GIT_ALLOW_PROTOCOL"] = ""
    binary = consumer / "smoke"
    run([str(wolf), "build", "smoke.lu", "-o", str(binary)], consumer, offline)
    done = subprocess.run([str(binary)], cwd=consumer, env=offline, check=True, capture_output=True)
    if done.stdout != (a.expect + "\n").encode() or done.stderr:
        raise SystemExit("FAIL pkg.import_value: " + repr((done.stdout, done.stderr)))
    print("PASS pkg.offline")
    print("PASS pkg.import_value")


if __name__ == "__main__":
    main()
