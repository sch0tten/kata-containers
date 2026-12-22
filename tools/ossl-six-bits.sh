#!/bin/bash
# OpenSSL alone, no VM and no GPU: AES-256-GCM speed with all CPU capability bits, with the six bits of
# ossl_vaes_vpclmulqdq_capable masked together, and with each of the six masked alone.
# The mask is OpenSSL's own (man OPENSSL_ia32cap): it changes only what this one process believes.
#   bash ossl-six-bits.sh <core>
set -u
CORE=${1:?core to pin to}
run() { # label mask
  echo "=== $1  OPENSSL_ia32cap=${2:-<unset>}"
  if [ -n "$2" ]; then taskset -c "$CORE" env OPENSSL_ia32cap="$2" openssl speed -evp aes-256-gcm -bytes 8192 -seconds 3 2>&1
  else taskset -c "$CORE" openssl speed -evp aes-256-gcm -bytes 8192 -seconds 3 2>&1; fi | grep -E '^(CPUINFO|AES-256-GCM|version)'
}
date -u +%Y-%m-%dT%H:%M:%SZ; openssl version -a | grep -E '^(OpenSSL|built on|platform|CPUINFO)'; grep -m1 'model name' /proc/cpuinfo
echo "host has: $(grep -m1 '^flags' /proc/cpuinfo | grep -o -w -E 'avx512f|avx512dq|avx512bw|avx512vl|vaes|vpclmulqdq' | sort -u | tr '\n' ' ')"
echo "core $CORE  loadavg $(cut -d' ' -f1-3 /proc/loadavg)"
run "all bits" ""
run "six masked" ":~0x600C0030000"
run "no avx512f (bit 16)" ":~0x10000"
run "no avx512dq (bit 17)" ":~0x20000"
run "no avx512bw (bit 30)" ":~0x40000000"
run "no avx512vl (bit 31)" ":~0x80000000"
run "no vaes (bit 41)" ":~0x20000000000"
run "no vpclmulqdq (bit 42)" ":~0x40000000000"
run "all bits, again" ""
date -u +%Y-%m-%dT%H:%M:%SZ
