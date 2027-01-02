#!/bin/sh
# The users and the folders of r2 (design: ARCHITECTURE.md): user r2 (no sudo), the rootless Dockers of r2 and of the owner,
# directories /srv/r2 and /opt/r2. The owner can act as r2 without a password (they are more privileged than r2; the reverse is
# forbidden). Run by install.sh, or alone: sudo sh install/install-r2.sh. Can be run again: each step checks what exists.
set -eu
trap 'S=$?; [ $S -eq 0 ] || echo "FAILED: not finished, see the last step above."' EXIT
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/common.sh"
[ "$(id -u)" = 0 ] || fail "run with sudo"
OWNER=${R2_OWNER:-${SUDO_USER:-root}}
[ "$OWNER" != root ] && [ "$OWNER" != r2 ] || fail "run with sudo from the account that will own r2, not as root"
cd /

echo "== 1. User r2"
id r2 >/dev/null 2>&1 || useradd -m -s /bin/bash -c "r2, e-mail assistant" r2
for N in "$OWNER" r2; do
  grep -q "^$N:" /etc/subuid && grep -q "^$N:" /etc/subgid || fail "no range of ids for $N in /etc/subuid and /etc/subgid"
done

echo "== 2. Rootless Dockers of r2 and of $OWNER"
rootless_docker r2
sudo -u r2 sh -c 'grep -q DOCKER_HOST ~r2/.bashrc || echo "export DOCKER_HOST=unix://\$XDG_RUNTIME_DIR/docker.sock" >> ~r2/.bashrc'
rootless_docker "$OWNER"

echo "== 3. Directories"
GROUP=$(id -gn "$OWNER")
install -d -o "$OWNER" -g "$GROUP" -m 755 /opt/r2           # r2 code: deployed by the owner, read (not written) by r2
install -d -o r2 -g r2 -m 755 /srv/r2
# Inside /srv/r2 and /home/r2, r2 could put a link in the place of anything: r2 makes the folders, and root sets their
# rights without following any link (own_folder.py).
# folder <mode> <owner> <group> <path>
folder() {
  [ -d "$4" ] || sudo -u r2 mkdir -p "$4"
  "$HERE/own_folder.py" "$@" --from r2
}
folder 755 r2 r2 /srv/r2/queue
for d in clones git memory memory-shared memory-people watches threads; do folder 700 r2 r2 /srv/r2/$d; done
folder 700 r2 r2 /home/r2/.r2
folder 750 r2 www-data /srv/r2/work              # what the web server shows of the preprods
folder 750 r2 "$GROUP" /srv/r2/queue/out         # publication requests, read by the owner
folder 750 "$OWNER" r2 /srv/r2/queue/done        # publication results, written by the owner, read by r2
folder 750 r2 "$GROUP" /srv/r2/log               # logs readable by the owner
chmod o-rx "$(getent passwd "$OWNER" | cut -d: -f6)" /home/r2        # closed to the zones

echo "== 4. $OWNER can act as r2"
S=/etc/sudoers.d/$(echo "$OWNER" | tr . _)-as-r2     # sudo ignores a file with a dot in its name
echo "$OWNER ALL=(r2) NOPASSWD: ALL" > "$S.tmp" && chmod 440 "$S.tmp" && visudo -cf "$S.tmp" >/dev/null && mv "$S.tmp" "$S"
echo "Users and folders: done."
