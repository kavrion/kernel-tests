#!/bin/sh
# GPG detached-signature verification smoke for the kernel-tests QEMU guest.
#
# The host fixture stages a legacy pubring.gpg, a signed payload and a tampered
# copy under /usr/opt/f3. This script copies the ring to a writable temporary
# homedir, verifies the good payload (exit 0 plus "Good signature") and the
# tampered payload (nonzero exit), and prints the contractual markers
# GPG-GOOD=0, GPG-BAD=0 and GPG-SMOKE-DONE.

set -u

FIXTURES=/usr/opt/f3
GPG=/usr/bin/gpg
HOME_DIR=/tmp/f3gpg

rm -rf "$HOME_DIR"
mkdir -p "$HOME_DIR"
chmod 700 "$HOME_DIR"
cp "$FIXTURES/pubring.gpg" "$HOME_DIR/pubring.gpg"
chmod 600 "$HOME_DIR/pubring.gpg"

good=$("$GPG" --batch --no-tty --no-default-keyring \
    --homedir "$HOME_DIR" --keyring "$HOME_DIR/pubring.gpg" \
    --verify "$FIXTURES/data.sig" "$FIXTURES/data.txt" 2>&1)
good_rc=$?
printf '%s\n' "$good"
case "$good" in
    *"Good signature"*) good_marker=0 ;;
    *) good_marker=1 ;;
esac
if [ "$good_rc" -eq 0 ] && [ "$good_marker" -eq 0 ]; then
    echo "GPG-GOOD=0"
else
    echo "GPG-GOOD=1"
fi

bad=$("$GPG" --batch --no-tty --no-default-keyring \
    --homedir "$HOME_DIR" --keyring "$HOME_DIR/pubring.gpg" \
    --verify "$FIXTURES/data.sig" "$FIXTURES/data-bad.txt" 2>&1)
bad_rc=$?
printf '%s\n' "$bad"
if [ "$bad_rc" -ne 0 ]; then
    echo "GPG-BAD=0"
else
    echo "GPG-BAD=1"
fi

echo "GPG-SMOKE-DONE"
