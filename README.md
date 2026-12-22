# SEV-SNP guest, NVIDIA GPU in confidential mode: six `-cpu` flags double the copy speed

## In 30 seconds

**The change** is one line of a Kata configuration (or the same string as a pod annotation):

```diff
-cpu_features = "pmu=off"
+cpu_features = "pmu=off,avx512f=on,avx512dq=on,avx512bw=on,avx512vl=on,vaes=on,vpclmulqdq=on"
```

**The gain**, copying 256 MiB between host memory and the GPU, in GB/s, two guests for each row:

| Guest `-cpu` | Host to GPU | GPU to host | Launch measurement in the SNP report |
|---|---|---|---|
| `EPYC-v4,pmu=off` (Kata's Go runtime default for SNP) | [3.53](cells/2026-12-21-235724Z-T2-cpu-v4-1/xfer-r1.log) / [3.46](cells/2026-12-22-000412Z-T2-cpu-v4-2/xfer-r1.log) | [3.54](cells/2026-12-21-235724Z-T2-cpu-v4-1/xfer-r1.log) / [3.53](cells/2026-12-22-000412Z-T2-cpu-v4-2/xfer-r1.log) | `3f50bbadb7e7...332b8a21` |
| the same + the six flags | [6.99](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.14](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) (**2.02x**) | [7.93](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.96](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) (**2.25x**) | the same |
| `EPYC-Milan-v2,pmu=off` (Kata's runtime-rs default for SNP) | [3.51](cells/2026-12-22-000048Z-T2-cpu-milan-1/xfer-r1.log) / [3.51](cells/2026-12-22-000733Z-T2-cpu-milan-2/xfer-r1.log) | [3.52](cells/2026-12-22-000048Z-T2-cpu-milan-1/xfer-r1.log) / [3.52](cells/2026-12-22-000733Z-T2-cpu-milan-2/xfer-r1.log) | `11d2bec023eb...9eaf865a` |
| the same + the four AVX-512 flags (it has the other two) | [7.24](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/xfer-r1.log) / [7.11](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/xfer-r1.log) (**2.04x**) | [7.90](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/xfer-r1.log) / [7.92](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/xfer-r1.log) (**2.25x**) | the same |

**Why these flags.** Take any one of `avx512f`, `avx512dq`, `avx512bw`, `avx512vl`, `vaes`, `vpclmulqdq` away and the speed is back at 3.42 to 3.52 GB/s ([the controls](#each-flag-is-needed)). They are the six CPUID bits that OpenSSL's AVX-512 AES-GCM code asks for before it runs ([`aes-gcm-avx512.pl`, `ossl_vaes_vpclmulqdq_capable`](https://github.com/openssl/openssl/blob/openssl-3.5.5/crypto/modes/asm/aes-gcm-avx512.pl#L87-L95)).

**What proves it.** 18 SEV-SNP guests, zero issues, the GPU's confidential mode read as ON inside each. Every number above is a link to the log it was read from. Each guest's attestation report was asked for with a fresh nonce and checked on the host; the launch measurement in it does not move when flags are added. `sha256sum -c SHA256SUMS` checks the folder.

**What it is not.** One machine (EPYC 8124P, Zen 4c), one GPU model. These guests were started by QEMU directly, with Kata's QEMU binary; under the Kata shim itself there is one pod of each kind ([below](#under-the-kata-shim)). A host without AVX-512 was not tried. Details under [What this is not](#what-this-is-not).

## Each flag is needed

`EPYC-v4,pmu=off` plus the six flags, with one left out. One guest each.

| Left out | Host to GPU, GB/s | GPU to host, GB/s | AVX-512 flags the guest sees | Guest kernel's own `gcm(aes)` | Launch measurement |
|---|---|---|---|---|---|
| nothing (the six) | [6.99](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.14](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) | [7.93](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.96](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) | 4 | `generic-gcm-vaes-avx512:800` | the same as plain `EPYC-v4` |
| `avx512f` | [3.45](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/xfer-r1.log) | [3.53](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/xfer-r1.log) | 3 | `generic-gcm-vaes-avx2:600` | the same |
| `avx512dq` | [3.45](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/xfer-r1.log) | [3.53](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/xfer-r1.log) | 3 | `generic-gcm-vaes-avx512:800` | the same |
| `avx512bw` | [3.46](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/xfer-r1.log) | [3.53](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/xfer-r1.log) | 3 | `generic-gcm-vaes-avx2:600` | the same |
| `avx512vl` | [3.52](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/xfer-r1.log) | [3.54](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/xfer-r1.log) | 3 | `generic-gcm-vaes-avx2:600` | the same |
| `vaes` | [3.42](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/xfer-r1.log) | [3.52](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/xfer-r1.log) | 4 | `generic-gcm-aesni-avx:500` | the same |
| `vpclmulqdq` | [3.51](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/xfer-r1.log) | [3.51](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/xfer-r1.log) | 4 | `generic-gcm-aesni-avx:500` | the same |

The guest kernel's own choice of AES-GCM code does not predict the copy speed: without `avx512dq` it still picks its 512-bit code, and the copies are slow all the same.

## A longer list gives nothing more

The first run used 14 flags (every AVX-512 flag of the host, plus `vaes` and `vpclmulqdq`). Same speed:

| Guest `-cpu` | Host to GPU, GB/s | GPU to host, GB/s |
|---|---|---|
| `EPYC-v4,pmu=off` + six flags | [6.99](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.14](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) | [7.93](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.96](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) |
| `EPYC-v4,pmu=off` + 14 flags | [6.98](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/xfer-r1.log) / [6.98](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/xfer-r1.log) | [7.93](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/xfer-r1.log) / [7.87](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/xfer-r1.log) |
| `EPYC-Milan-v2,pmu=off` + four flags | [7.24](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/xfer-r1.log) / [7.11](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/xfer-r1.log) | [7.90](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/xfer-r1.log) / [7.92](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/xfer-r1.log) |
| `EPYC-Milan-v2,pmu=off` + 14 flags | [6.98](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/xfer-r1.log) / [6.99](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/xfer-r1.log) | [7.88](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/xfer-r1.log) / [7.91](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/xfer-r1.log) |

The 14: `vaes=on,vpclmulqdq=on,avx512f=on,avx512dq=on,avx512ifma=on,avx512cd=on,avx512bw=on,avx512vl=on,avx512vbmi=on,avx512vbmi2=on,avx512vnni=on,avx512bitalg=on,avx512-vpopcntdq=on,avx512-bf16=on`.

## By size

Page-locked memory, one thread, GB/s, mean of the two guests (host to GPU / GPU to host):

| Guest `-cpu` | 1 MiB | 16 MiB | 256 MiB |
|---|---|---|---|
| `EPYC-v4,pmu=off` | 3.02 / 3.22 | 3.49 / 3.51 | 3.50 / 3.53 |
| `EPYC-v4,pmu=off` + six flags | 5.77 / 6.54 | 6.96 / 7.84 | 7.07 / 7.94 |
| `EPYC-Milan-v2,pmu=off` | 3.01 / 3.21 | 3.48 / 3.50 | 3.51 / 3.52 |
| `EPYC-Milan-v2,pmu=off` + four flags | 5.76 / 6.49 | 6.99 / 7.80 | 7.17 / 7.91 |

Pageable memory and the sizes 64 B, 4 KiB and 64 KiB are in the same `xfer-r1.log` files.

## The 18 guests

| Guest | `-cpu` | Family/model/stepping seen | Flags in `/proc/cpuinfo` | Files |
|---|---|---|---|---|
| `2026-12-21-235724Z-T2-cpu-v4-1` | `EPYC-v4,pmu=off` | 23/1/2 | 79 | [copies](cells/2026-12-21-235724Z-T2-cpu-v4-1/xfer-r1.log) [cpu](cells/2026-12-21-235724Z-T2-cpu-v4-1/guest-cpu.txt) [flags](cells/2026-12-21-235724Z-T2-cpu-v4-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-21-235724Z-T2-cpu-v4-1/conf-compute.txt) [kernel command line](cells/2026-12-21-235724Z-T2-cpu-v4-1/guest-cmdline.txt) [summary](cells/2026-12-21-235724Z-T2-cpu-v4-1/summary.json) |
| `2026-12-21-235907Z-T2-cpu-v4-avx512-1` | `EPYC-v4,pmu=off` + 14 flags | 23/1/2 | 93 | [copies](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/xfer-r1.log) [cpu](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/guest-cpu.txt) [flags](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/conf-compute.txt) [kernel command line](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/guest-cmdline.txt) [summary](cells/2026-12-21-235907Z-T2-cpu-v4-avx512-1/summary.json) |
| `2026-12-22-000048Z-T2-cpu-milan-1` | `EPYC-Milan-v2,pmu=off` | 25/1/1 | 95 | [copies](cells/2026-12-22-000048Z-T2-cpu-milan-1/xfer-r1.log) [cpu](cells/2026-12-22-000048Z-T2-cpu-milan-1/guest-cpu.txt) [flags](cells/2026-12-22-000048Z-T2-cpu-milan-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000048Z-T2-cpu-milan-1/conf-compute.txt) [kernel command line](cells/2026-12-22-000048Z-T2-cpu-milan-1/guest-cmdline.txt) [summary](cells/2026-12-22-000048Z-T2-cpu-milan-1/summary.json) |
| `2026-12-22-000230Z-T2-cpu-milan-avx512-1` | `EPYC-Milan-v2,pmu=off` + 14 flags | 25/1/1 | 107 | [copies](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/xfer-r1.log) [cpu](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/guest-cpu.txt) [flags](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/conf-compute.txt) [kernel command line](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/guest-cmdline.txt) [summary](cells/2026-12-22-000230Z-T2-cpu-milan-avx512-1/summary.json) |
| `2026-12-22-000412Z-T2-cpu-v4-2` | `EPYC-v4,pmu=off` | 23/1/2 | 79 | [copies](cells/2026-12-22-000412Z-T2-cpu-v4-2/xfer-r1.log) [cpu](cells/2026-12-22-000412Z-T2-cpu-v4-2/guest-cpu.txt) [flags](cells/2026-12-22-000412Z-T2-cpu-v4-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000412Z-T2-cpu-v4-2/conf-compute.txt) [kernel command line](cells/2026-12-22-000412Z-T2-cpu-v4-2/guest-cmdline.txt) [summary](cells/2026-12-22-000412Z-T2-cpu-v4-2/summary.json) |
| `2026-12-22-000553Z-T2-cpu-v4-avx512-2` | `EPYC-v4,pmu=off` + 14 flags | 23/1/2 | 93 | [copies](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/xfer-r1.log) [cpu](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/guest-cpu.txt) [flags](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/conf-compute.txt) [kernel command line](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/guest-cmdline.txt) [summary](cells/2026-12-22-000553Z-T2-cpu-v4-avx512-2/summary.json) |
| `2026-12-22-000733Z-T2-cpu-milan-2` | `EPYC-Milan-v2,pmu=off` | 25/1/1 | 95 | [copies](cells/2026-12-22-000733Z-T2-cpu-milan-2/xfer-r1.log) [cpu](cells/2026-12-22-000733Z-T2-cpu-milan-2/guest-cpu.txt) [flags](cells/2026-12-22-000733Z-T2-cpu-milan-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000733Z-T2-cpu-milan-2/conf-compute.txt) [kernel command line](cells/2026-12-22-000733Z-T2-cpu-milan-2/guest-cmdline.txt) [summary](cells/2026-12-22-000733Z-T2-cpu-milan-2/summary.json) |
| `2026-12-22-000914Z-T2-cpu-milan-avx512-2` | `EPYC-Milan-v2,pmu=off` + 14 flags | 25/1/1 | 107 | [copies](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/xfer-r1.log) [cpu](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/guest-cpu.txt) [flags](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/conf-compute.txt) [kernel command line](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/guest-cmdline.txt) [summary](cells/2026-12-22-000914Z-T2-cpu-milan-avx512-2/summary.json) |
| `2026-12-22-005809Z-T2-cpu-v4-six-1` | `EPYC-v4,pmu=off` + the six | 23/1/2 | 85 | [copies](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) [cpu](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/guest-cpu.txt) [flags](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/conf-compute.txt) [kernel command line](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/guest-cmdline.txt) [summary](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/summary.json) |
| `2026-12-22-005950Z-T2-cpu-milan-four-1` | `EPYC-Milan-v2,pmu=off` + the four | 25/1/1 | 99 | [copies](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/xfer-r1.log) [cpu](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/guest-cpu.txt) [flags](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/conf-compute.txt) [kernel command line](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/guest-cmdline.txt) [summary](cells/2026-12-22-005950Z-T2-cpu-milan-four-1/summary.json) |
| `2026-12-22-010132Z-T2-cpu-v4-six-2` | `EPYC-v4,pmu=off` + the six | 23/1/2 | 85 | [copies](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) [cpu](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/guest-cpu.txt) [flags](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/conf-compute.txt) [kernel command line](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/guest-cmdline.txt) [summary](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/summary.json) |
| `2026-12-22-010311Z-T2-cpu-milan-four-2` | `EPYC-Milan-v2,pmu=off` + the four | 25/1/1 | 99 | [copies](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/xfer-r1.log) [cpu](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/guest-cpu.txt) [flags](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/conf-compute.txt) [kernel command line](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/guest-cmdline.txt) [summary](cells/2026-12-22-010311Z-T2-cpu-milan-four-2/summary.json) |
| `2026-12-22-010455Z-T2-cpu-v4-six-no-dq` | `EPYC-v4,pmu=off` + the six without `avx512dq` | 23/1/2 | 84 | [copies](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/xfer-r1.log) [cpu](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/guest-cpu.txt) [flags](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/conf-compute.txt) [kernel command line](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/guest-cmdline.txt) [summary](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/summary.json) |
| `2026-12-22-010637Z-T2-cpu-v4-six-no-bw` | `EPYC-v4,pmu=off` + the six without `avx512bw` | 23/1/2 | 84 | [copies](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/xfer-r1.log) [cpu](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/guest-cpu.txt) [flags](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/conf-compute.txt) [kernel command line](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/guest-cmdline.txt) [summary](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/summary.json) |
| `2026-12-22-010817Z-T2-cpu-v4-six-no-vl` | `EPYC-v4,pmu=off` + the six without `avx512vl` | 23/1/2 | 84 | [copies](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/xfer-r1.log) [cpu](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/guest-cpu.txt) [flags](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/conf-compute.txt) [kernel command line](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/guest-cmdline.txt) [summary](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/summary.json) |
| `2026-12-22-011000Z-T2-cpu-v4-six-no-f` | `EPYC-v4,pmu=off` + the six without `avx512f` | 23/1/2 | 84 | [copies](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/xfer-r1.log) [cpu](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/guest-cpu.txt) [flags](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/conf-compute.txt) [kernel command line](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/guest-cmdline.txt) [summary](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/summary.json) |
| `2026-12-22-023530Z-T2-cpu-v4-six-no-vaes` | `EPYC-v4,pmu=off` + the six without `vaes` | 23/1/2 | 84 | [copies](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/xfer-r1.log) [cpu](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/guest-cpu.txt) [flags](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/conf-compute.txt) [kernel command line](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/guest-cmdline.txt) [summary](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/summary.json) |
| `2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq` | `EPYC-v4,pmu=off` + the six without `vpclmulqdq` | 23/1/2 | 84 | [copies](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/xfer-r1.log) [cpu](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/guest-cpu.txt) [flags](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/guest-cpu-flags.txt) [GPU mode](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/conf-compute.txt) [kernel command line](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/guest-cmdline.txt) [summary](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/summary.json) |

## Why these six: OpenSSL's own check

The six flags are not a tuned list. They are the six CPUID bits OpenSSL 3.5.5 (the version in the guests) tests before it uses its AVX-512 AES-GCM code.

**1. The choice** ([`cipher_aes_gcm_hw_aesni.inc`, lines 36 to 46](https://github.com/openssl/openssl/blob/openssl-3.5.5/providers/implementations/ciphers/cipher_aes_gcm_hw_aesni.inc#L36-L46)): the wide code if the check passes, AES-NI otherwise.

```c
const PROV_GCM_HW *ossl_prov_aes_hw_gcm(size_t keybits)
{
#ifdef VAES_GCM_ENABLED
    if (ossl_vaes_vpclmulqdq_capable())
        return &vaes_gcm;
    else
#endif
    if (AESNI_CAPABLE)
        return &aesni_gcm;
```

**2. The check** ([`aes-gcm-avx512.pl`, lines 87 to 96](https://github.com/openssl/openssl/blob/openssl-3.5.5/crypto/modes/asm/aes-gcm-avx512.pl#L87-L96)): six bits, all required (`and`, then `cmp` against the same mask).

```perl
ossl_vaes_vpclmulqdq_capable:
    mov OPENSSL_ia32cap_P+8(%rip), %rcx
    # avx512vpclmulqdq + avx512vaes + avx512vl + avx512bw + avx512dq + avx512f
    mov \$`1<<42|1<<41|1<<31|1<<30|1<<17|1<<16`,%rdx
    xor %eax,%eax
    and %rdx,%rcx
    cmp %rdx,%rcx
    cmove %rcx,%rax
    ret
```

**3. The bits, by OpenSSL's own list** ([`OPENSSL_ia32cap.pod`, lines 94 to 112](https://github.com/openssl/openssl/blob/openssl-3.5.5/doc/man3/OPENSSL_ia32cap.pod#L94-L112)), measured two ways: OpenSSL alone on the host with one bit hidden from it, and the GPU copies in a guest started without that flag.

| Bit | QEMU flag | OpenSSL alone, bit hidden: AES-256-GCM, GB/s | Guest without the flag: host to GPU and GPU to host, GB/s |
|---|---|---|---|
| 16 | `avx512f` | 3.35 | [3.45](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/xfer-r1.log) and [3.53](cells/2026-12-22-011000Z-T2-cpu-v4-six-no-f/xfer-r1.log) |
| 17 | `avx512dq` | 3.35 | [3.45](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/xfer-r1.log) and [3.53](cells/2026-12-22-010455Z-T2-cpu-v4-six-no-dq/xfer-r1.log) |
| 30 | `avx512bw` | 3.35 | [3.46](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/xfer-r1.log) and [3.53](cells/2026-12-22-010637Z-T2-cpu-v4-six-no-bw/xfer-r1.log) |
| 31 | `avx512vl` | 3.32 | [3.52](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/xfer-r1.log) and [3.54](cells/2026-12-22-010817Z-T2-cpu-v4-six-no-vl/xfer-r1.log) |
| 41 | `vaes` | 3.35 | [3.42](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/xfer-r1.log) and [3.52](cells/2026-12-22-023530Z-T2-cpu-v4-six-no-vaes/xfer-r1.log) |
| 42 | `vpclmulqdq` | 3.34 | [3.51](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/xfer-r1.log) and [3.51](cells/2026-12-22-023948Z-T2-cpu-v4-six-no-vpclmulqdq/xfer-r1.log) |
| **all six present** | | **7.07 / 7.04** | [6.99](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.14](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) and [7.93](cells/2026-12-22-005809Z-T2-cpu-v4-six-1/xfer-r1.log) / [7.96](cells/2026-12-22-010132Z-T2-cpu-v4-six-2/xfer-r1.log) |

The OpenSSL column needs no VM and no GPU: `openssl speed -evp aes-256-gcm` on one core of the host (OpenSSL 3.5.5, 8192-byte blocks, 3 s a row), with the bit hidden by OpenSSL's own `OPENSSL_ia32cap` mask, which changes what that one process sees and nothing else. Raw output: [`openssl/ossl-six-bits.log`](openssl/ossl-six-bits.log). To repeat it on any x86 machine with AVX-512, in half a minute: `bash tools/ossl-six-bits.sh <core>`.

The code behind the check is Intel's, in OpenSSL since December 2021 (the file's header). The driver is closed, so that it calls this code is inferred from the speed following these six bits and no others.

## Under the Kata shim

The same check with Kata itself starting the guest: Kata 4.2.0, the Go runtime shim, a pod on an SNP runtime class with the GPU in confidential mode, QEMU's `EPYC-v4`. One pod of each kind, ten copies of 256 MiB each way:

| Pod | `cpu_features` | CPU flags the guest sees | Host to GPU, GB/s | GPU to host, GB/s | SNP measurement |
|---|---|---|---|---|---|
| [as configured](shim/as-configured.json) | `vaes=on,vpclmulqdq=on,pmu=on` (the configuration file) | 79 | 3.46 | 3.51 | `6c7bc311b706...` |
| [plus the four AVX-512 flags](shim/plus-avx512.json) | the same + `avx512f=on,avx512dq=on,avx512bw=on,avx512vl=on` (pod annotation, read back from the live pod) | 83 | **6.91** | **7.92** | the same |

1.99x and 2.25x, the same step as above. That configuration already turns `vaes` and `vpclmulqdq` on, so the annotation adds the four AVX-512 flags only. The two files are extracts (the copy counts, bytes and wall times the rates are computed from, the flags, the attestation fields): the cells ran under a test harness whose raw records are not in this folder.

## Setup

- Host: AMD EPYC 8124P (Zen 4c, 16 cores), SEV-SNP on.
- Guest: SEV-SNP, 10 vCPUs pinned (8 for the job, 2 helpers), 32 GiB, Linux 7.0.0-48 (Ubuntu), OpenSSL 3.5.5.
- GPU: NVIDIA RTX PRO 6000 Blackwell Server Edition, passed through whole, driver 620.70.06, confidential mode ON in every guest (`conf-compute.txt`).
- VMM: `QEMU emulator version 11.0.0 (kata-static-snp-experimental)`: the QEMU of Kata's static release (its `snp-experimental` build).
- Copies: one thread, page-locked host memory, blocking `cuMemcpy`, about 1 s a point. The tool sends and reads back every size once and compares SHA-256 before it prints a number.
- Each guest's SNP report was requested inside the guest with a fresh nonce and checked on the host: `REPORT_DATA` equals the nonce, `HOST_DATA` equals the SHA-256 of the job disk (`summary.json`).
- The guests of 2026-12-21 and the first of 2026-12-22 (the plain models and the 14 flags) ran in the order A B C D A B C D. The short lists and the controls ran about an hour later, one after the other.

## What this is not

- **The 18 guests were not launched by the Kata shim.** They were started by a small launcher of ours that builds the QEMU command line directly, so that the `-cpu` string is the only thing that varies. The QEMU binary is Kata's. Under the shim there is one pod of each kind ([above](#under-the-kata-shim)), on the Go runtime of 4.2.0; runtime-rs under the shim is not run.
- **One machine, one GPU, one driver version.** Zen 4c with a Blackwell card. A Zen 5 host is not measured. By QEMU's source (11.0.0, and `master` of 2026-12-21) the same is expected there: `EPYC-Genoa` and `EPYC-Turin` define all six flags, and the two default models define none of the four AVX-512 ones whatever the host is.
- **A host without AVX-512 was not tried.** What QEMU does there with these flags (it has no `enforce` in the string) is not shown by this folder.
- **A copy benchmark, not an application.** It measures the encrypted road between host memory and the GPU alone. What a workload gains depends on how much of it is copies: loading a model is, steady-state inference mostly is not.
- **Two guests per string, one per control.** Enough to show a 2x step when the two guests of a string differ by about 2 %; not a distribution.
- **Which code does the encryption is inferred.** The speed follows exactly the six bits that OpenSSL 3.5.5's AVX-512 AES-GCM code checks, and the guest has OpenSSL 3.5.5. The driver is closed, and nothing here shows which library it calls.
- The SNP reports themselves are not in the folder: they carry the chip identifier. The measurement, the two checks and the issue count are in each `summary.json`.

## Rerun

```
# inside an SNP guest with the GPU in confidential mode
python3 -I tools/xfer.py --sizes 64,4096,65536,1048576,16777216,268435456 --threads 1 --modes sync \
    --kinds pinned,pageable --dirs h2d,d2h --seconds 1.0

# one table of every guest, from this folder
python3 -I tools/cpumodel-table.py cells/*
```

`tools/xfer.py` needs only Python and the driver's `libcuda.so.1`. `SHA256SUMS` covers every file here.
