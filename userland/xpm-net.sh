#!/bin/sh
# HTTP xpm sync/search smoke for the kernel-tests QEMU guest.
set -u

BASE=/tmp/xpmnet
BUNDLE=/usr/opt/xpm
export LD_LIBRARY_PATH="$BUNDLE/lib"

rm -rf "$BASE"
mkdir -p "$BASE/root/var/lib/xpm" \
    "$BASE/root/var/cache/xpm/pkg" \
    "$BASE/root/var/log" \
    "$BASE/root/etc/xpm/gnupg"

cat > "$BASE/xpm.conf" <<CONF
[options]
root_dir = "$BASE/root"
db_path = "$BASE/root/var/lib/xpm"
cache_dir = "$BASE/root/var/cache/xpm/pkg"
log_file = "$BASE/root/var/log/xpm.log"
gpg_dir = "$BASE/root/etc/xpm/gnupg"
sig_level = "never"
database_sig_level = "never"
color = false
parallel_downloads = 1
check_space = false
alpm_hooks = false
scriptlet_mode = "skip"
shell_integration = false

[[repo]]
name = "xaudit"
server = ["http://10.0.2.2:45680"]
sig_level = "never"
database_sig_level = "never"
CONF

"$BUNDLE/bin/xpm" -c "$BASE/xpm.conf" -Sy
echo "XPM-NET-SYNC=$?"

"$BUNDLE/bin/xpm" -c "$BASE/xpm.conf" -Ss xaudit-hello
echo "XPM-NET-SEARCH=$?"

echo "XPM-NET-SMOKE-DONE"
