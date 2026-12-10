#!/bin/sh
set -u
BASE=/tmp/xpmsmoke
BUNDLE=/usr/opt/xpm
export LD_LIBRARY_PATH="$BUNDLE/lib"
rm -rf "$BASE"
mkdir -p "$BASE/root/var/lib/xpm" "$BASE/root/var/cache/xpm/pkg" "$BASE/root/var/log" "$BASE/root/etc/xpm/gnupg"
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
CONF
"$BUNDLE/bin/xpm" --version
echo "XPM-VERSION=$?"
"$BUNDLE/bin/xpm" -c "$BASE/xpm.conf" --no-confirm --scriptlets skip install "$BUNDLE/share/xaudit-hello-1.0.0-1-x86_64.xp"
echo "XPM-INSTALL=$?"
ls -l "$BASE/root/usr/bin/xaudit-hello" "$BASE/root/usr/bin/xaudit-link"
cat "$BASE/root/usr/share/xaudit/data.txt"
echo "XPM-SMOKE-DONE"
