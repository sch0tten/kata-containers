#!/usr/bin/env python3
"""Host <-> card copies, timed: by size, direction, kind of host memory, number of threads and
the way the copies are issued (one blocking call, or one stream per thread, or one thread on many streams).

The CUDA driver API through ctypes (libcuda.so.1 ships with the driver; nothing to install).
It is run twice by the same launcher, card in normal mode and card in confidential mode, and
the two outputs are set side by side. It answers three things about the crossing:

  1. how many GB/s one thread carries each way, per size (pageable and page-locked memory);
  2. whether more threads carry more (does the library encrypt on the calling threads, in parallel);
  3. where the processor time goes: the process's own user and system seconds per GB copied, and
     how much of it was spent by the calling threads themselves (the rest is the library's helpers);
  4. whether NVIDIA's queue variables change any of it (they are read from the environment when the
     context is made, so one process is one setting; the values in force are printed first).

Modes (--modes): sync   = N threads, each a blocking cuMemcpy (the work queues are not in play);
                 stream = N threads, each on its own stream: async copy, then wait for that stream;
                 fan    = one thread, N streams: N async copies issued, then each stream awaited.
Signatures are NVIDIA's cuda.h (CUDA 13.0, the copy in the bench's payload), read 2026-12-17.

Every size is first sent and read back once and compared by SHA-256: a number is only printed for
a road that returned the same bytes.

  python3 -I xfer.py [--sizes 4096,...] [--threads 1,2,4,8] [--modes sync,stream,fan]
                     [--kinds pinned,pageable] [--dirs h2d,d2h] [--seconds 1.0] [--out FILE.json]
"""
import argparse
import ctypes as C
import hashlib
import json
import os
import resource
import threading
import time

cu = C.CDLL("libcuda.so.1")
U64, SZ, VP = C.c_uint64, C.c_size_t, C.c_void_p
cu.cuMemcpyHtoD_v2.argtypes = [U64, VP, SZ]
cu.cuMemcpyDtoH_v2.argtypes = [VP, U64, SZ]
cu.cuMemAlloc_v2.argtypes = [C.POINTER(U64), SZ]
cu.cuMemFree_v2.argtypes = [U64]
cu.cuMemAllocHost_v2.argtypes = [C.POINTER(VP), SZ]
cu.cuMemFreeHost.argtypes = [VP]
cu.cuCtxSetCurrent.argtypes = [VP]
cu.cuDevicePrimaryCtxRetain.argtypes = [C.POINTER(VP), C.c_int]
cu.cuDevicePrimaryCtxRelease_v2.argtypes = [C.c_int]
cu.cuStreamCreate.argtypes = [C.POINTER(VP), C.c_uint]
cu.cuStreamDestroy_v2.argtypes = [VP]
cu.cuStreamSynchronize.argtypes = [VP]
cu.cuMemcpyHtoDAsync_v2.argtypes = [U64, VP, SZ, VP]
cu.cuMemcpyDtoHAsync_v2.argtypes = [VP, U64, SZ, VP]
cu.cuCtxGetFlags.argtypes = [C.POINTER(C.c_uint)]
KNOBS = ("CUDA_DEVICE_MAX_CONNECTIONS", "CUDA_DEVICE_MAX_COPY_CONNECTIONS", "CUDA_SCALE_LAUNCH_QUEUES",
         "CUDA_PREFER_SPINLOCKS_ON_HOST")


def ck(rc, what):
    if rc != 0:
        raise SystemExit(f"FAIL {what}: CUDA error {rc}")


def fill(n):
    """n bytes: random up to 16 MiB, that block repeated above it (the cipher does not care)."""
    block = os.urandom(min(n, 1 << 24))
    reps = -(-n // len(block))
    return (block * reps)[:n] if reps > 1 else block


class Lane:
    """What one thread owns: a device buffer, a page-locked host buffer, a pageable host buffer,
    and (for the stream modes) a stream of its own."""

    def __init__(self, n, src, with_stream=False):
        self.n = n
        self.stream = VP()
        if with_stream:
            ck(cu.cuStreamCreate(C.byref(self.stream), 0), "cuStreamCreate")
        self.dev = U64()
        ck(cu.cuMemAlloc_v2(C.byref(self.dev), n), "cuMemAlloc")
        self.pin = VP()
        ck(cu.cuMemAllocHost_v2(C.byref(self.pin), n), "cuMemAllocHost")
        C.memmove(self.pin, src, n)
        self.page_buf = C.create_string_buffer(n)
        C.memmove(self.page_buf, src, n)
        self.page = C.cast(self.page_buf, VP)

    def free(self):
        if self.stream:
            cu.cuStreamDestroy_v2(self.stream)
        cu.cuMemFreeHost(self.pin)
        cu.cuMemFree_v2(self.dev)
        self.page_buf = None


def one_call(lane, direction, kind):
    host = lane.pin if kind == "pinned" else lane.page
    if direction == "h2d":
        return cu.cuMemcpyHtoD_v2(lane.dev, host, lane.n)
    return cu.cuMemcpyDtoH_v2(host, lane.dev, lane.n)


def issue(lane, direction, kind):
    """One async copy on the lane's own stream; the caller waits for the stream."""
    host = lane.pin if kind == "pinned" else lane.page
    if direction == "h2d":
        return cu.cuMemcpyHtoDAsync_v2(lane.dev, host, lane.n, lane.stream)
    return cu.cuMemcpyDtoHAsync_v2(host, lane.dev, lane.n, lane.stream)


def timed(ctx, lanes, direction, kind, iters, mode="sync"):
    """sync, stream: every lane's thread makes `iters` copies, all released together.
    fan: one thread issues one copy per lane, waits for all of them, `iters` times.
    Returns wall seconds, the process's user and system seconds over the same span, and the
    processor seconds the calling threads themselves used (their own thread clocks)."""
    n_thr = 1 if mode == "fan" else len(lanes)
    gate = threading.Barrier(n_thr + 1)
    spans, errs, own = [None] * n_thr, [], [0.0] * n_thr

    def work(i):
        rc = cu.cuCtxSetCurrent(ctx)
        gate.wait()
        c0 = time.thread_time()
        t0 = time.perf_counter()
        if mode == "sync":
            for _ in range(iters):
                rc = rc or one_call(lanes[i], direction, kind)
        elif mode == "stream":
            lane = lanes[i]
            for _ in range(iters):
                rc = rc or issue(lane, direction, kind) or cu.cuStreamSynchronize(lane.stream)
        else:
            for _ in range(iters):
                for lane in lanes:
                    rc = rc or issue(lane, direction, kind)
                for lane in lanes:
                    rc = rc or cu.cuStreamSynchronize(lane.stream)
        spans[i] = (t0, time.perf_counter())
        own[i] = time.thread_time() - c0
        if rc:
            errs.append(rc)

    threads = [threading.Thread(target=work, args=(i,)) for i in range(n_thr)]
    for t in threads:
        t.start()
    ru0 = resource.getrusage(resource.RUSAGE_SELF)
    gate.wait()
    for t in threads:
        t.join()
    ru1 = resource.getrusage(resource.RUSAGE_SELF)
    if errs:
        raise SystemExit(f"FAIL copy {mode} {direction} {kind}: CUDA error {errs[0]}")
    wall = max(s[1] for s in spans) - min(s[0] for s in spans)
    return wall, ru1.ru_utime - ru0.ru_utime, ru1.ru_stime - ru0.ru_stime, sum(own)


def tasks():
    """The threads alive now, with the processor time each has used: who else worked besides the callers."""
    tick = os.sysconf("SC_CLK_TCK")
    out = []
    for tid in os.listdir("/proc/self/task"):
        try:
            raw = open(f"/proc/self/task/{tid}/stat").read()
        except OSError:
            continue
        comm = raw[raw.index("(") + 1:raw.rindex(")")]
        f = raw[raw.rindex(")") + 2:].split()
        out.append((int(tid), comm, int(f[11]) / tick, int(f[12]) / tick))
    return sorted(out, key=lambda t: -(t[2] + t[3]))


def mapped():
    """The cipher, CUDA and driver libraries this process has mapped (path and size)."""
    seen = {}
    for line in open("/proc/self/maps"):
        f = line.split()
        if len(f) >= 6 and any(k in os.path.basename(f[5]) for k in ("crypto", "ssl", "cuda", "nvidia", "alcp", "libmem")):
            seen[f[5]] = os.path.getsize(f[5]) if os.path.isfile(f[5]) else 0
    return seen


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sizes", default="64,4096,65536,1048576,16777216,268435456,1073741824")
    ap.add_argument("--threads", default="1,2,4,8", help="threads (sync, stream) or streams (fan)")
    ap.add_argument("--modes", default="sync")
    ap.add_argument("--kinds", default="pinned,pageable")
    ap.add_argument("--dirs", default="h2d,d2h")
    ap.add_argument("--seconds", type=float, default=1.0, help="aim for this long per point")
    ap.add_argument("--max-iters", type=int, default=200000)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    sizes = [int(x) for x in a.sizes.split(",")]
    thread_counts = [int(x) for x in a.threads.split(",")]
    modes, kinds, dirs = a.modes.split(","), a.kinds.split(","), a.dirs.split(",")
    for m in modes:
        if m not in ("sync", "stream", "fan"):
            raise SystemExit(f"unknown mode {m}")
    streams = any(m != "sync" for m in modes)
    # XFER_CIPHER=1: a counting run (ciphercount.py, set up by root before it): how many cipher calls
    # one copy of each size makes, and of what lengths. The probes cost time: its GB/s are not results.
    cc = None
    if os.environ.get("XFER_CIPHER") == "1":
        import sys
        sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
        import ciphercount as cc
    knobs = {k: os.environ.get(k, "unset") for k in KNOBS}
    print("KNOBS " + " ".join(f"{k}={v}" for k, v in knobs.items()), flush=True)

    ck(cu.cuInit(0), "cuInit")
    count = C.c_int()
    ck(cu.cuDeviceGetCount(C.byref(count)), "cuDeviceGetCount")
    dev = C.c_int()
    ck(cu.cuDeviceGet(C.byref(dev), 0), "cuDeviceGet")
    name = C.create_string_buffer(128)
    ck(cu.cuDeviceGetName(name, 128, dev), "cuDeviceGetName")
    ctx = VP()
    ck(cu.cuDevicePrimaryCtxRetain(C.byref(ctx), dev), "cuDevicePrimaryCtxRetain")
    ck(cu.cuCtxSetCurrent(ctx), "cuCtxSetCurrent")
    cpus = sorted(os.sched_getaffinity(0))
    flags = C.c_uint()
    ck(cu.cuCtxGetFlags(C.byref(flags)), "cuCtxGetFlags")
    print(f"DEVICES={count.value} DEVICE={name.value.decode()} CPUS={cpus[0]}-{cpus[-1]} NCPU={len(cpus)} "
          f"CTX_FLAGS={flags.value:#x}", flush=True)

    # the floor: what one call into the library costs from here when it moves nothing
    cur = VP()
    t = time.perf_counter()
    for _ in range(200000):
        cu.cuCtxGetCurrent(C.byref(cur))
    floor_us = (time.perf_counter() - t) / 200000 * 1e6
    print(f"CALL_FLOOR_US={floor_us:.3f}", flush=True)

    rows = []
    for n in sizes:
        src = fill(n)
        want = hashlib.sha256(src).digest()
        lanes = [Lane(n, src, streams) for _ in range(max(thread_counts))]
        # exactness first, on both kinds of memory: up, wipe the host side, down, compare
        for kind in ("pageable", "pinned"):
            lane = lanes[0]
            host = lane.pin if kind == "pinned" else lane.page
            ck(one_call(lane, "h2d", kind), "HtoD")
            C.memset(host, 0, n)
            ck(one_call(lane, "d2h", kind), "DtoH")
            if hashlib.sha256(C.string_at(host, n)).digest() != want:
                raise SystemExit(f"MISMATCH size={n} kind={kind}")
        print(f"EXACT size={n} pageable=OK pinned=OK", flush=True)
        for mode in modes:
            for kind in kinds:
                for direction in dirs:
                    for thr in thread_counts:
                        if thr > 1 and n < 65536:
                            continue      # tiny calls in several Python threads measure the interpreter
                        if mode == "fan" and thr == 1:
                            continue      # one stream from one thread is the stream mode's first point
                        use = lanes[:thr]
                        wall1 = timed(ctx, use, direction, kind, 1, mode)[0]       # also warms the road
                        iters = max(3, min(a.max_iters, int(a.seconds / max(wall1, 1e-7))))
                        c0 = cc.snap() if cc else None
                        wall, user, system, own = timed(ctx, use, direction, kind, iters, mode)
                        counted = cc.summarise(cc.diff(c0, cc.snap()), cc.own_threads()) if cc else None
                        moved = thr * iters * n
                        row = {"mode": mode, "size": n, "kind": kind, "dir": direction, "threads": thr, "iters": iters,
                               "wall_s": round(wall, 6), "gbps": round(moved / wall / 1e9, 4),
                               "us_per_call": round(wall / iters * 1e6, 3),
                               "user_s": round(user, 6), "sys_s": round(system, 6),
                               "cpu_s_per_gb": round((user + system) / (moved / 1e9), 5),
                               "cores_busy": round((user + system) / wall, 3),
                               "callers_cpu_s": round(own, 6),
                               "others_cpu_s": round(max(0.0, user + system - own), 6)}
                        rows.append(row)
                        print("XFER " + " ".join(f"{k}={v}" for k, v in row.items()), flush=True)
                        if cc:
                            row["cipher"] = counted
                            print(f"XFER-CIPHER mode={mode} size={n} kind={kind} dir={direction} threads={thr} "
                                  f"copies={thr * iters} per_copy: " + cc.text(counted, per=thr * iters), flush=True)
        for lane in lanes:
            lane.free()
        del lanes, src

    helpers = [(tid, comm, u, k) for tid, comm, u, k in tasks() if u + k >= 0.05]
    for tid, comm, u, k in helpers[:12]:
        role = "main" if tid == os.getpid() else "other"
        print(f"TASK role={role} comm={comm} user_s={u:.2f} sys_s={k:.2f}", flush=True)
    libs = mapped()
    for path, size in sorted(libs.items()):
        print(f"MAPPED {path} {size}", flush=True)
    cu.cuDevicePrimaryCtxRelease_v2(dev)
    if a.out:
        os.makedirs(os.path.dirname(a.out), exist_ok=True)
        with open(a.out, "w") as f:
            json.dump({"device": name.value.decode(), "cpus": cpus, "call_floor_us": floor_us, "knobs": knobs,
                       "ctx_flags": flags.value, "rows": rows, "mapped": libs,
                       "tasks_at_end": [{"comm": c, "user_s": u, "sys_s": k} for _, c, u, k in helpers]}, f, indent=1)
    print(f"XFER_DONE points={len(rows)}", flush=True)


if __name__ == "__main__":
    main()
