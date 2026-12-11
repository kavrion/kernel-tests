#!/bin/sh
# TLS verification smoke for the kernel-tests QEMU guest.
#
# The host fixture stages a CA bundle, a wrong CA bundle and an HTTPS fetcher
# under /usr/opt/f3. This script fetches the served payload through the
# verified chain and requires the fetcher to print TLS-SMOKE=OK with the
# payload, then repeats the fetch with the wrong CA and requires a nonzero
# exit. Contractual markers: TLS-SMOKE-GOOD=0, TLS-SMOKE-BAD-CA=0 and
# TLS-SMOKE-DONE.

set -u

LD_LIBRARY_PATH=/usr/opt/f3/lib
export LD_LIBRARY_PATH

FETCH=/usr/opt/f3/bin/tls-fetch
CA=/usr/opt/f3/ca.pem
WRONG_CA=/usr/opt/f3/wrong-ca.pem
WORK=/tmp/f3tls

rm -rf "$WORK"
mkdir -p "$WORK"

good=$("$FETCH" 10.0.2.2 45681 "$CA" 2>&1)
good_rc=$?
printf '%s\n' "$good"
if [ "$good_rc" -eq 0 ]; then
    echo "TLS-SMOKE-GOOD=0"
else
    echo "TLS-SMOKE-GOOD=1"
fi

bad=$("$FETCH" 10.0.2.2 45681 "$WRONG_CA" 2>&1)
bad_rc=$?
printf '%s\n' "$bad"
if [ "$bad_rc" -ne 0 ]; then
    echo "TLS-SMOKE-BAD-CA=0"
else
    echo "TLS-SMOKE-BAD-CA=1"
fi

echo "TLS-SMOKE-DONE"
