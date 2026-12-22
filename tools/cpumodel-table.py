#!/usr/bin/env python3
"""One table from the cells that name a guest processor model (GUEST_CPU): what the guest saw,
the launch measurement in its signed report, and the copy speeds to and from the card.

  python3 -I cpumodel-table.py CELL_DIR... [--size 268435456] [--json FILE]

Reads a cell's log or its summary.json (the model asked for, the measurement as read on the host in
the signed report), guest-cpu.txt (the guest's own view) and xfer-r1.log (one line per timed point).
Takes cells as collected (record/, out/_tenant/) or as cut for an evidence folder (flat). Prints
Markdown. Nothing is computed beyond a mean.
"""
import json
import os
import re
import sys


def kv(line):
    return dict(m.group(1, 2) for m in re.finditer(r"(\w+)=(\S+)", line))


def read_cell(d):
    """A cell as collect.sh leaves it (record/, out/_tenant/), or as evidence-pack.py cuts it (flat, summary.json)."""
    c = {"cell": os.path.basename(d.rstrip("/")), "points": {}}
    flat = os.path.exists(os.path.join(d, "summary.json"))
    if flat:
        s = json.load(open(os.path.join(d, "summary.json")))
        c["asked"], c["measurement"] = s.get("guest_cpu_asked", "?"), s.get("measurement")
        c["issues"], c["qemu"] = int(s["issues"]) if "issues" in s else None, s.get("qemu", "?")
        cpu_txt, xfer_log = os.path.join(d, "guest-cpu.txt"), os.path.join(d, "xfer-r1.log")
    else:
        log = open(os.path.join(d, "record", "cell.log")).read()
        m = re.search(r"guest_cpu=\[([^\]]*)\]", log)
        c["asked"] = m.group(1) if m else "?"
        m = re.search(r"measurement=([0-9a-f]{96})", log)
        c["measurement"] = m.group(1) if m else None
        m = re.search(r"issues: (\d+)", log)
        c["issues"] = int(m.group(1)) if m else None
        m = re.search(r"qemu=(.*)", log)
        c["qemu"] = m.group(1).strip() if m else "?"
        cpu_txt = os.path.join(d, "out", "_tenant", "guest-cpu.txt")
        xfer_log = os.path.join(d, "out", "_tenant", "logs", "xfer-r1.log")
    g = {}
    if os.path.exists(cpu_txt):
        for line in open(cpu_txt):
            line = line.rstrip("\n")
            if "=" in line and not line.startswith(("vendor_id", "cpu family", "model", "stepping")):
                k, v = line.split("=", 1)
                g[k] = v.strip()
            elif ":" in line:
                k, v = line.split(":", 1)
                g[k.strip()] = v.strip()
    c["guest"] = g
    if os.path.exists(xfer_log):
        for line in open(xfer_log):
            if line.startswith("XFER "):
                f = kv(line)
                c["points"][(int(f["size"]), f["kind"], f["dir"], int(f["threads"]))] = float(f["gbps"])
    return c


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    size = 268435456
    out_json = None
    for i, a in enumerate(sys.argv):
        if a == "--size":
            size = int(sys.argv[i + 1])
            args.remove(sys.argv[i + 1])
        if a == "--json":
            out_json = sys.argv[i + 1]
            args.remove(sys.argv[i + 1])
    cells = [read_cell(d) for d in sorted(args)]
    mib = size // (1 << 20)
    print(f"| Cell | `-cpu` asked for | Guest sees (family/model/stepping) | AVX-512 flags | Kernel AES-GCM code | "
          f"Host to GPU, GB/s | GPU to host, GB/s | Launch measurement | Issues |")
    print("|---|---|---|---|---|---|---|---|---|")
    for c in cells:
        g = c["guest"]
        asked = c["asked"]
        short = asked if len(asked) < 40 else asked.split(",")[0] + "," + asked.split(",")[1] + f", +{len(asked.split(',')) - 2} flags"
        fms = "/".join(g.get(k, "?") for k in ("cpu family", "model", "stepping"))
        n512 = len(g.get("avx512", "").split())
        gcm = g.get("kernel_gcm_aes", "?").split(" ")[0]
        h2d = c["points"].get((size, "pinned", "h2d", 1))
        d2h = c["points"].get((size, "pinned", "d2h", 1))
        ms = c["measurement"]
        print(f"| `{c['cell']}` | `{short}` | {fms} | {n512} | `{gcm}` | {h2d if h2d is not None else '-'} | "
              f"{d2h if d2h is not None else '-'} | `{ms[:12] + '...' + ms[-8:] if ms else '-'}` | {c['issues']} |")
    print()
    print(f"Copies: one thread, page-locked host memory, {mib} MiB a copy, blocking `cuMemcpy`, about 1 s a point.")
    groups = {}
    for c in cells:
        groups.setdefault(c["asked"], []).append(c)
    print()
    print("| `-cpu` asked for | Cells | Host to GPU, GB/s (each cell) | mean | GPU to host, GB/s (each cell) | mean | Measurements |")
    print("|---|---|---|---|---|---|---|")
    summary = []
    for asked, cs in groups.items():
        h = [c["points"].get((size, "pinned", "h2d", 1)) for c in cs]
        d = [c["points"].get((size, "pinned", "d2h", 1)) for c in cs]
        h = [x for x in h if x is not None]
        d = [x for x in d if x is not None]
        ms = sorted({c["measurement"] or "-" for c in cs})
        mean = lambda v: sum(v) / len(v) if v else float("nan")
        short = asked if len(asked) < 40 else asked.split(",")[0] + "," + asked.split(",")[1] + f", +{len(asked.split(',')) - 2} flags"
        print(f"| `{short}` | {len(cs)} | {', '.join(f'{x:.2f}' for x in h)} | {mean(h):.2f} | {', '.join(f'{x:.2f}' for x in d)} | "
              f"{mean(d):.2f} | {', '.join('`' + m[:12] + '...' + m[-8:] + '`' for m in ms)} |")
        summary.append({"cpu": asked, "cells": [c["cell"] for c in cs], "h2d_gbps": h, "d2h_gbps": d, "measurements": ms,
                        "guest": cs[0]["guest"]})
    if out_json:
        with open(out_json, "w") as f:
            json.dump({"size_bytes": size, "kind": "pinned", "threads": 1, "groups": summary}, f, indent=1, sort_keys=True)


if __name__ == "__main__":
    main()
