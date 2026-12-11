#!/bin/sh
# xpm-aur binary smoke for the kernel-tests QEMU guest.
#
# The host fixture stages the dynamically linked PIE xpm-aur at
# /usr/opt/xpm/bin/xpm-aur and its runtime libraries in /usr/opt/xpm/lib.
# This script only proves that the kernel's dynamic loader runs the binary and
# that the tier-0 commands work: --version must print "xpm-aur 0.1.4" and
# --help must exit 0. Network AUR RPC calls and package builds are out of
# scope here.

set -u

BUNDLE=/usr/opt/xpm
export LD_LIBRARY_PATH="$BUNDLE/lib"

"$BUNDLE/bin/xpm-aur" --version
echo "XPM-AUR-VERSION=$?"

"$BUNDLE/bin/xpm-aur" --help
echo "XPM-AUR-HELP=$?"

echo "XPM-AUR-SMOKE-DONE"
