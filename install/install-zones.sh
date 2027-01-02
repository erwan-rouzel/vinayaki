#!/bin/sh
# The zones of r2 (docs/adr/0016, 0018, 0019): for each, a user, its rootless Docker, gVisor, and the only door to it.
#     sudo sh install/install-zones.sh          (or by install.sh)
# After install-r2.sh and the copy of the code and the configuration to /opt/r2. Can be run again: each step checks what
# already exists, and the Docker of a zone is restarted only if its settings have changed (which would stop a session at work).
# What it does, and nothing else, for r2-online (web research) and r2-offline (site editing):
#   1) the user: no password, no login, no sudo, no secret; a limit on the memory of everything it runs;
#   2) its rootless Docker, which knows gVisor as the runtime "runsc";
#   3) /usr/local/bin/<user>-docker, and one sudo rule: r2 may run this program as this user, and nothing else;
#   4) /srv/r2/bridge-<zone>: where the services of the zone listen. Only r2 and this user can enter;
#   5) the images of its sessions, copied from r2's Docker unless it has the same.
# And once: gVisor at a fixed version, checked against the checksum below, in /usr/local/lib; the
# configuration of r2 is closed to the others.
# To undo a zone, in this order (ZONE: online or offline; UID: what `id -u r2-ZONE` says):
#   deploy the former version of r2; as r2, docker rm -f the services of the zone (docker ps)
#   loginctl disable-linger r2-ZONE; systemctl stop user@UID.service; userdel -r r2-ZONE
#   rm -r /etc/systemd/system/user-UID.slice.d /usr/local/bin/r2-ZONE-docker /etc/sudoers.d/r2-ZONE \
#         /srv/r2/bridge-ZONE; systemctl daemon-reload
set -eu
T=$(mktemp -d)
trap 'S=$?; rm -rf "$T"; [ $S -eq 0 ] || echo "=================  FAILED: not finished, see the last step above  ================="' EXIT
HERE=$(cd "$(dirname "$0")" && pwd)
. "$HERE/common.sh"
[ "$(id -u)" -eq 0 ] || fail "run with sudo"
cd /
VERSION=20261207.4
SHA512=f28c69c5312596b0fcb828158cb95476b58178b0062372f0c0ac3081bb2597316d2341ff2659fcc2c01f89c4d9dfde2e667ca8624af903c25f79fcb8bd2c4bf8
OWNER=${R2_OWNER:-${SUDO_USER:-root}}
OWNER_HOME=$(getent passwd "$OWNER" | cut -d: -f6)
for N in "$OWNER" r2 www-data; do id "$N" >/dev/null 2>&1 || fail "no user $N"; done

echo "== The configuration is closed to the others"
chgrp r2 /opt/r2/config/r2.yaml && chmod 640 /opt/r2/config/r2.yaml    # senders and sites

echo "== gVisor $VERSION"
G=/usr/local/lib/gvisor-$VERSION
if [ ! -x "$G/runsc" ]; then
  curl -fsS -o "$T/gvisor.tar.zstd" "https://storage.googleapis.com/gvisor/releases/release/$VERSION/x86_64/gvisor.tar.zstd"
  echo "$SHA512  $T/gvisor.tar.zstd" | sha512sum -c - || fail "wrong checksum: nothing installed"
  mkdir "$T/gvisor"
  tar --zstd -xf "$T/gvisor.tar.zstd" -C "$T/gvisor" --no-same-owner
  [ -x "$T/gvisor/runsc" ] || fail "the archive does not hold runsc where expected"
  [ ! -e "$G" ] || fail "$G exists without runsc: remove it, then run this again"
  chmod -R go-w,a+rX "$T/gvisor"
  cp -a "$T/gvisor" "$G.new-$$" && chown -R root:root "$G.new-$$" && mv "$G.new-$$" "$G"
fi
"$G/runsc" --version > "$T/version" || fail "runsc does not run"
head -1 "$T/version"

# $1: zone; $2: memory of everything it runs (gVisor cannot enforce Docker's limit of a container without root);
# $3: images of what it runs, the first one for the checks below
zone() {
Z=r2-$1; MEMORY=$2; IMAGES=$3; DOOR=/srv/r2/bridge-$1
echo; echo "################ $Z"

echo "== 1. User $Z"
id $Z >/dev/null 2>&1 || useradd -m -s /usr/sbin/nologin -c "r2, zone $1" $Z
grep -q "^$Z:" /etc/subuid && grep -q "^$Z:" /etc/subgid || fail "no range of ids for $Z in /etc/subuid and /etc/subgid"
chmod 700 /home/$Z
U=$(id -u $Z)
install -d -m 755 "/etc/systemd/system/user-$U.slice.d"
printf '[Slice]\nMemoryMax=%s\nMemorySwapMax=0\nCPUWeight=50\nTasksMax=8192\n' "$MEMORY" > "/etc/systemd/system/user-$U.slice.d/r2.conf"
systemctl daemon-reload

echo "== 2. Rootless Docker of $Z"
C=/home/$Z/.config/docker/daemon.json
cat > "$T/daemon.json" <<JSON
{"runtimes": {"runsc": {"path": "$G/runsc", "runtimeArgs": ["--host-uds=open", "--ignore-cgroups"]}}}
JSON
if ! as $Z timeout 5 cmp -s - "$C" < "$T/daemon.json"; then           # as the zone, whose file it is
  as $Z timeout 5 sh -ec 'mkdir -p -m 700 "$HOME/.config/docker"; cd "$HOME/.config/docker"; rm -f new; cat > new; mv -fT new daemon.json' < "$T/daemon.json"
  if as $Z systemctl --user is-active -q docker 2>/dev/null; then as $Z systemctl --user restart docker; fi
fi
rootless_docker $Z
LIMIT=$(cat "/sys/fs/cgroup/user.slice/user-$U.slice/memory.max")
[ "$LIMIT" != max ] || fail "the memory limit is not in force"
echo "memory limit in force: $((LIMIT / 1048576)) MB"

echo "== 3. The door: r2 may run one program as $Z"
P=/usr/local/bin/$Z-docker
cat > "$T/door" <<SH
#!/bin/sh
# Docker of the user $Z, for r2 (docs/adr/0016). Written by install-zones.sh. Nothing is taken from the caller but
# the arguments.
exec /usr/bin/env -i HOME=/home/$Z PATH=/usr/bin:/bin DOCKER_HOST=unix:///run/user/$U/docker.sock /usr/bin/docker "\$@"
SH
install -o root -g root -m 755 "$T/door" $P
echo "r2 ALL=($Z) NOPASSWD: $P" > "$T/sudoers"
chmod 440 "$T/sudoers"
visudo -cf "$T/sudoers" >/dev/null || fail "sudo rule refused: not installed"
install -o root -g root -m 440 "$T/sudoers" /etc/sudoers.d/$Z
zone_docker() { sudo -u r2 sudo -n -u $Z $P "$@"; }
zone_docker info >/dev/null 2>&1 || fail "r2 cannot reach the Docker of $Z"

echo "== 4. Sockets"
# The services run in r2's Docker as the container user 65534, which is this number outside:
B=$(awk -F: '$1 == "r2" { print $2 + 65533; exit }' /etc/subuid)
sudo -u r2 mkdir -p "$DOOR/sockets"
"$HERE/own_folder.py" 750 r2 $Z "$DOOR"
"$HERE/own_folder.py" 755 "$B" "$B" "$DOOR/sockets" --from r2

echo "== 5. Images: $IMAGES"
# Never from the other zone: what reads the web must not give anything that runs beside the copies of the sites.
for IMAGE in $IMAGES; do
  THEIRS=$(id_of "$IMAGE" zone_docker) OURS=$(id_of "$IMAGE" as r2 docker)
  [ -n "$THEIRS$OURS" ] ||
    fail "r2 has no image $IMAGE: build it in its Docker, and give it to every zone that uses it (docs/deployment.md, 3)"
  # r2 does not keep an image that it does not run: the zone then has the one to use.
  [ -z "$OURS" ] || [ "$THEIRS" = "$OURS" ] || as r2 docker save "$IMAGE" | zone_docker load
done
zone_docker image prune -f > /dev/null

echo "== Checks, as each user"
KERNEL=$(zone_docker run --rm --pull never --runtime runsc --network none ${IMAGES%% *} uname -r) || fail "no container starts under gVisor"
[ -n "$KERNEL" ] && [ "$KERNEL" != "$(uname -r)" ] || fail "a container sees the server's kernel ($KERNEL)"
echo "kernel seen by a container: $KERNEL (the server's: $(uname -r))"
if sudo -u r2 sudo -n -u $Z /usr/bin/true 2>/dev/null; then fail "r2 can run something else as $Z"; fi
for F in "$OWNER_HOME" /home/r2 /srv/r2/threads /srv/r2/clones /srv/r2/git /srv/r2/work /srv/r2/queue/out \
         /srv/r2/queue/done /srv/r2/log /srv/r2/watches /srv/r2/memory /srv/r2/memory-shared /srv/r2/memory-people \
         /opt/r2/config/r2.yaml $OTHER_DOOR; do
  [ -e "$F" ] || fail "$F does not exist: run install-r2.sh first"
  if sudo -u $Z test -r "$F"; then fail "$Z can read $F"; fi
done
for F in /opt/r2/agent/session.py /opt/r2/agent/seccomp-chrome.json "$DOOR/sockets"; do
  sudo -u $Z test -r "$F" || fail "$Z cannot read $F, which it needs"
done
}

# For each zone, the images that it runs, the first one for the checks
ONLINE=$(images research)          # one a line: sh only sees the failure of the last one
OFFLINE=$(images claude pictures documents)
OTHER_DOOR=
if [ -n "$ONLINE" ]; then
  zone online 2000M "$ONLINE"
  OTHER_DOOR=/srv/r2/bridge-online
fi
zone offline 2500M "$OFFLINE"
if [ -n "$ONLINE" ] && sudo -u r2-online test -r /srv/r2/bridge-offline; then fail "r2-online can enter the door of r2-offline"; fi

sudo -u r2 test -r /opt/r2/config/r2.yaml && sudo -u r2 test -r /srv/r2/queue/done || fail "r2 can no longer read its own files"
sudo -u "$OWNER" test -r /srv/r2/queue/out || fail "$OWNER can no longer read the publication requests"
sudo -u www-data test -x /srv/r2/work || fail "the web server can no longer show the preprods"
echo; echo "=================  OK. The zones are ready.  ================="
