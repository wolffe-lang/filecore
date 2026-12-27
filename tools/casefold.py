#!/usr/bin/env python3
"""Generate the compact simple case-fold table from pinned Unicode data."""

import argparse
from hashlib import sha256
from pathlib import Path


DIGEST = "6f1f9c588eb4a5c718d9e8f93b782685e5c7fec872cf05e8e6878053599e09bb"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    args = p.parse_args()
    data = args.source.read_bytes()
    if sha256(data).hexdigest() != DIGEST:
        raise SystemExit("Unicode CaseFolding.txt digest differs")
    pairs = []
    for line in data.decode("utf-8").splitlines():
        fields = [part.strip() for part in line.split("#", 1)[0].split(";")]
        if len(fields) >= 3 and fields[1] in {"C", "S"}:
            pairs.append((int(fields[0], 16), int(fields[2], 16)))
    # A span represents codes lo..hi with an exact step (1 or 2) and delta.
    # Nonmatching holes in a span map to themselves.
    spans = []
    i = 0
    while i < len(pairs):
        lo, dst = pairs[i]
        delta = dst - lo
        end = i + 1
        step = pairs[end][0] - lo if end < len(pairs) else 1
        if step in (1, 2):
            while end < len(pairs) and pairs[end][0] == lo + (end - i) * step and pairs[end][1] - pairs[end][0] == delta:
                end += 1
        else:
            step = 1
        spans.append((lo, pairs[end - 1][0], step, delta))
        i = end
    original = dict(pairs)
    rebuilt = {cp: cp + delta for lo, hi, step, delta in spans for cp in range(lo, hi + 1, step)}
    if rebuilt != original or len(pairs) != len(original):
        raise SystemExit("case-fold spans fail exact reconstruction")
    lines = ["// Generated from Unicode 16.0.0 CaseFolding.txt by tools/casefold.py.",
             "// The Unicode data notice is in unicode/LICENSE.",
             "fn unicode_fold_spans() -> List[int] {", "    ["]
    lines += [f"        {lo}, {hi}, {step}, {delta}," for lo, hi, step, delta in spans]
    lines += ["    ]", "}", ""]
    args.output.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
