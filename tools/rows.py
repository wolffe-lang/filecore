#!/usr/bin/env python3
"""Build each row as an outside consumer of an archived filecore revision."""

import argparse
import json
import os
from pathlib import Path
import re
from shutil import copytree
import subprocess
import tarfile


def plant(source, name):
    edit = json.loads((source / "tests/rows.json").read_text())["plants"][name]
    if not re.fullmatch(r"(?:filecore_[a-z0-9_]+/)*[a-z][a-z0-9_]*\.lu", edit["file"]):
        raise SystemExit("plant must target library source")
    path = source / edit["file"]
    if not path.resolve(strict=True).is_relative_to(source.resolve(strict=True)) or path.is_symlink():
        raise SystemExit("plant target escapes source")
    data = path.read_text(encoding="utf-8")
    if data.count(edit["before"]) != 1:
        raise SystemExit(f"plant {name} no longer has one change site")
    path.write_text(data.replace(edit["before"], edit["after"], 1), encoding="utf-8")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wolf", type=Path, required=True)
    p.add_argument("--repo", type=Path, required=True)
    p.add_argument("--head", required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--plant")
    p.add_argument("rows", nargs="+")
    a = p.parse_args()
    wolf, repo, work = a.wolf.resolve(strict=True), a.repo.resolve(strict=True), a.work.absolute()
    work.mkdir()
    source, home, temp = (work / name for name in ("source", "home", "tmp"))
    for d in (source, home, temp):
        d.mkdir()
    stream = work / "source.tar"
    with stream.open("wb") as out:
        subprocess.run(["git", "-C", str(repo), "archive", a.head], stdout=out, check=True)
    with tarfile.open(stream) as archive:
        archive.extractall(source, filter="data")
    if a.plant:
        plant(source, a.plant)
    # These families exercise unexported library invariants. Build them in a
    # fresh copy of the archived package, not by widening the public API.
    plan = json.loads((source / "tests/rows.json").read_text())
    internal = set(plan.get("internal_families", []))
    if not internal <= plan["families"].keys():
        raise SystemExit("unknown internal family")
    env = dict(os.environ, HOME=str(home), XDG_CACHE_HOME=str(home / "cache"), TMPDIR=str(temp),
               SHELL="/bin/sh", WOLF_CACHE=str(home / "wolf-cache"), WOLF_STORE=str(home / "wolf-store"))
    env.pop("WOLF_STD", None)
    env.pop("WOLF_RT_LIB", None)
    failed = False
    for row in a.rows:
        if not re.fullmatch(r"[a-z][a-z0-9_]*", row):
            raise SystemExit("bad row name")
        consumer = work / row
        if row in internal:
            copytree(source, consumer)
        else:
            consumer.mkdir()
            (consumer / "wolf.pkg").write_text(
                'pkg { name: "row", version: "0.0.1", edition: "1", capabilities: [fs],\n'
                'deps: { filecore: { path: "../source" } } }\n', encoding="utf-8")
        (consumer / "row.lu").write_bytes((source / "tests" / (row + ".lu")).read_bytes())
        binary = consumer / "row"
        subprocess.run([str(wolf), "build", "row.lu", "-o", str(binary)], cwd=consumer, env=env, check=True)
        result = subprocess.run([str(binary)], cwd=consumer, env=env, capture_output=True)
        if result.stdout:
            print(result.stdout.decode("utf-8", "backslashreplace"), end="", flush=True)
        if result.stderr:
            print(result.stderr.decode("utf-8", "backslashreplace"), end="", flush=True)
        failed |= result.returncode != 0
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
