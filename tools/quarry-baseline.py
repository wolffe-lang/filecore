#!/usr/bin/env python3
"""Run an unmodified quarry snapshot in a private real pseudo-terminal."""

import argparse
import errno
import fcntl
import os
from pathlib import Path
import pty
import select
import signal
import struct
import subprocess
import tarfile
import termios
import time


QUARRY = "f0d36821982a3df35482eaaa78c7ef51a5744706"
TIMEOUT = 5.0
LIMIT = 262144


def session(binary, folder, env, negative):
    pid, master = pty.fork()
    if pid == 0:
        try:
            fcntl.ioctl(1, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 96, 0, 0))
            os.chdir(folder)
            os.execve(binary, [str(binary), str(folder)], env)
        except OSError:
            os._exit(126)
    screen = bytearray()
    reaped = False
    try:
        due = time.monotonic() + TIMEOUT
        shown = (b"\x1b[?1049h", b"one.txt", b"two.txt")
        if negative:
            shown += (b"absent-entry-4f2a",)
        quit_sent = False
        while time.monotonic() < due:
            left = max(0, due - time.monotonic())
            if select.select([master], [], [], min(left, 0.05))[0]:
                try:
                    chunk = os.read(master, 8192)
                except OSError as e:
                    if e.errno != errno.EIO:  # Linux PTY EOF
                        raise
                    chunk = b""
                if len(screen) + len(chunk) > LIMIT:
                    raise RuntimeError("PTY capture exceeded limit")
                screen.extend(chunk)
            if not quit_sent and all(marker in screen for marker in shown):
                os.write(master, b"q")
                quit_sent = True
            got, status = os.waitpid(pid, os.WNOHANG)
            if got == pid:
                reaped = True
                if quit_sent and os.waitstatus_to_exitcode(status) == 0 and b"\x1b[?1049l" in screen:
                    return screen
                raise RuntimeError(f"quit={quit_sent}, pid status={status}")
        raise RuntimeError("expected first frame or clean keyboard exit never arrived")
    finally:
        if not reaped:
            os.kill(pid, signal.SIGKILL)  # private child started by this row
            os.waitpid(pid, 0)
        os.close(master)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--wolf", type=Path, required=True)
    p.add_argument("--quarry", type=Path, required=True)
    p.add_argument("--work", type=Path, required=True)
    p.add_argument("--negative", action="store_true", help="expect a missing first-frame marker")
    a = p.parse_args()
    if os.geteuid() == 0:
        raise SystemExit("FAIL quarry.pty: run as the current ordinary user")
    wolf, repo, work = a.wolf.resolve(strict=True), a.quarry.resolve(strict=True), a.work.absolute()
    work.mkdir()
    source, folder, home, temp = (work / name for name in ("source", "folder", "home", "tmp"))
    for d in (source, folder, home, temp):
        d.mkdir()
    archive = work / "source.tar"
    with archive.open("wb") as out:
        subprocess.run(["git", "-C", str(repo), "archive", QUARRY], stdout=out, check=True)
    with tarfile.open(archive) as tar:
        tar.extractall(source, filter="data")
    env = dict(os.environ, HOME=str(home), TMPDIR=str(temp), SHELL="/bin/sh", TERM="xterm-256color")
    env.pop("WOLF_STD", None)
    env.pop("WOLF_RT_LIB", None)
    binary = work / "quarry"
    subprocess.run([str(wolf), "build", "quarry.lu", "-o", str(binary)], cwd=source, env=env, check=True)
    subprocess.run([str(wolf), "test", "--native"], cwd=source, env=env, check=True)
    subprocess.run(["python3", "-I", "tools/check-version", "--bin", str(binary)], cwd=source, env=env, check=True)
    (folder / "one.txt").write_text("first\n", encoding="utf-8")
    (folder / "two.txt").write_text("second\n", encoding="utf-8")
    try:
        shown = session(binary, folder, env, a.negative)
    except RuntimeError as e:
        raise SystemExit(f"FAIL quarry.pty: {e}") from e
    (work / "session.bin").write_bytes(shown)
    print("PASS quarry.pty")


if __name__ == "__main__":
    main()
