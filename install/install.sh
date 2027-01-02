#!/bin/sh
# Installs Vinayaki (r2) on a server, or updates it: see docs/install.md.
#     sudo sh install/install.sh                     asks a few questions the first time, never again
#     sudo sh install/install.sh --ask               asks them again: the former configuration is kept in r2.yaml.former
#     sudo sh install/install.sh --images            also rebuilds the images, with the security fixes of the day
#     sudo sh install/install.sh --answers <file>    asks nothing (install/setup.py)
# Run from the account that will own it. Can be run again: each step checks what exists. Nothing reads the mailbox before
# the probe has checked that each zone refuses what it must.
set -eu
trap 'S=$?; [ $S -eq 0 ] || echo "
NOT FINISHED. What is above says why. Once it is put right, run the same command again: what is done is not done twice."' EXIT
. "$(dirname "$0")/common.sh"
REBUILD= ANSWERS= ASK= FIRST=
while [ $# -gt 0 ]; do
  case $1 in
    --images) REBUILD=yes ;;
    --ask) ASK=yes ;;
    --answers) [ $# -gt 1 ] || fail "--answers <file>"; ANSWERS=$(realpath "$2"); shift ;;
    *) fail "unknown argument: $1" ;;
  esac
  shift
done

echo "== The server"
[ "$(id -u)" = 0 ] || fail "run with sudo"
OWNER=${SUDO_USER:-root}
[ "$OWNER" != root ] && [ "$OWNER" != r2 ] || fail "run with sudo from your own account, not as root"
export R2_OWNER="$OWNER"
REPO=$(cd "$(dirname "$0")/.." && pwd)
[ "$(stat -c %U "$REPO")" = "$OWNER" ] || fail "$REPO must belong to $OWNER"
command -v apt-get > /dev/null && command -v systemctl > /dev/null || fail "a Debian or Ubuntu with systemd is needed"
[ "$(uname -m)" = x86_64 ] || fail "this installer only knows x86_64 servers"
[ -f /sys/fs/cgroup/cgroup.controllers ] || fail "cgroup v2 is needed"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' 2> /dev/null ||
  fail "Python 3.12 or later is needed (Ubuntu 24.04, Debian 13)"
[ "$(awk '/^MemTotal/ {print int($2 / 1000)}' /proc/meminfo)" -ge 3300 ] || fail "4 GB of memory are needed"
if ! id r2-offline > /dev/null 2>&1; then
  [ "$(df --output=avail -BG /home | tail -1 | tr -dc 0-9)" -ge 12 ] || fail "12 GB free in /home are needed"
fi

echo "== Packages"
ROOTLESS=/usr/share/docker.io/contrib/dockerd-rootless-setuptool.sh         # where Ubuntu puts it, from 26.04
NEEDED="python3-dkim python3-yaml python3-markdown-it git curl zstd sudo uidmap dbus-user-session slirp4netns"
export DEBIAN_FRONTEND=noninteractive NEEDRESTART_SUSPEND=1
# shellcheck disable=SC2086
if [ "$(dpkg-query -W -f '${db:Status-Status}\n' $NEEDED 2> /dev/null | grep -cx installed)" != "$(echo $NEEDED | wc -w)" ]; then
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends $NEEDED > /dev/null
fi
if ! command -v docker > /dev/null; then
  # From Docker's own repository: the packages of Ubuntu 24.04 and Debian 13 lack what a Docker without root needs.
  ! { systemctl is-active -q containerd.service ||
    dpkg-query -W -f '${db:Status-Status}\n' containerd runc 2> /dev/null | grep -qx installed; } ||
    fail "this server runs containers without Docker: installing Docker would replace their containerd. Use another server"
  . /etc/os-release
  case "$ID" in ubuntu|debian) ;; *) fail "Docker is not here, and this installer only installs it on Ubuntu and Debian" ;; esac
  echo "Docker, from download.docker.com"
  install -d -m 755 /etc/apt/keyrings
  curl -fsS -o /etc/apt/keyrings/docker.asc "https://download.docker.com/linux/$ID/gpg"
  echo "deb [arch=amd64 signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID $VERSION_CODENAME stable" \
    > /etc/apt/sources.list.d/docker.list
  # r2 has Dockers of its own, without root. The one of the system, which the package would start, serves nobody here: it
  # cannot start, even if this installation is cut short (to have it one day: systemctl unmask these three).
  systemctl mask -q docker.service docker.socket containerd.service
  apt-get update -qq
  apt-get install -y -qq --no-install-recommends docker-ce docker-ce-cli containerd.io docker-buildx-plugin \
    docker-ce-rootless-extras > /dev/null
fi
command -v dockerd-rootless-setuptool.sh > /dev/null || [ -x "$ROOTLESS" ] ||
  fail "the Docker of this server has no dockerd-rootless-setuptool.sh: install docker-ce-rootless-extras"

# A Docker without root cannot load it: that of the system would have.
echo nf_tables > /etc/modules-load.d/r2.conf
[ -d /sys/module/nf_tables ] || modprobe nf_tables

sh "$REPO/install/install-r2.sh"

zone() { Z=r2-$1; shift; (cd / && sudo -u r2 sudo -n -u "$Z" "/usr/local/bin/$Z-docker" "$@"); }

# An update: r2 is stopped until the probe has passed, after a restart of the server too. The run in progress ends first; a
# session at work is not cut: r2 goes on as it was.
WAS_ON=
for STATE in is-enabled is-active; do as r2 systemctl --user $STATE -q r2-agent.timer 2> /dev/null && WAS_ON=yes; done
timers() {      # timers enable|disable
  as r2 systemctl --user "$1" -q --now r2-agent.timer
  as "$OWNER" systemctl --user "$1" -q --now r2-promote.timer
}
# go_on <why>: nothing has changed yet, the version in service starts again
go_on() { trap '' HUP INT TERM; [ -z "$WAS_ON" ] || timers enable; fail "$1"; }
if [ -n "$WAS_ON" ]; then
  trap 'go_on interrupted' HUP INT TERM
  timers disable
  sudo -u r2 flock -w 900 /srv/r2/threads/.lock true || go_on "r2 is at work: run this again later"
fi
for N in offline online; do
  [ ! -x "/usr/local/bin/r2-$N-docker" ] || [ -z "$(zone "$N" ps -q)" ] ||
    go_on "a session is at work in the zone $N: run this again in a few minutes"
done

trap : HUP INT TERM                        # setup.py deals with them, and its code says what it had done
S=0
if [ -n "$ASK" ] || [ ! -f "$REPO/config/r2.yaml" ]; then
  # Not in config/, which is copied to /opt/r2
  [ ! -f "$REPO/config/r2.yaml" ] || sudo -u "$OWNER" install -m 600 "$REPO/config/r2.yaml" "$REPO/r2.yaml.former"
  # shellcheck disable=SC2086
  sudo -u "$OWNER" python3 "$REPO/install/setup.py" "$REPO" ${ANSWERS:+"$ANSWERS"} || S=$?
  [ $S -ne 75 ] || go_on "nothing was changed"
  WAS_ON=                                  # the secrets are the new ones: not with the former configuration
  [ $S -eq 0 ] || fail "the answers were not all written: the same command with --ask"
fi
sudo -u "$OWNER" chmod 600 "$REPO/config/r2.yaml"

echo; echo "== Code and configuration"
trap '' HUP INT TERM                       # a copy is not cut in the middle
# As the owner, to whom /opt/r2 belongs; a run of r2 in progress is waited for.
sudo -u "$OWNER" sh "$REPO/deploy.sh" --copy || S=$?
[ $S -ne 75 ] || go_on "nothing was copied"
trap - HUP INT TERM
[ $S -eq 0 ] || fail "the copy is not complete"
chgrp r2 /opt/r2/config/r2.yaml && chmod 640 /opt/r2/config/r2.yaml       # people and sites: closed to the zones
sudo -u r2 env PYTHONPATH= python3 -I -c 'import sys; sys.path.insert(0, "/opt/r2/agent"); import r2agent' ||
  fail "the configuration is refused: put config/r2.yaml right"

echo; echo "== Images (some ten minutes the first time, without a word)"
AGENT=$(images claude)                     # one a line: sh only sees the failure of the last one
WEB=$(images research)
OFFLINE=$(images pictures documents)
BROWSER=$(images research pictures documents)
case $BROWSER in *" "*) fail "research, pictures and documents must name the same image" ;; esac
made_of() { sha256sum "$REPO/image/Dockerfile.$1" | cut -c1-16; }
LABEL='{{index .Config.Labels "r2.made-of"}}'
# up_to_date <Dockerfile> <image> <docker command...>: made there from this Dockerfile
up_to_date() (
  D=$1 I=$2; shift 2
  [ -z "$REBUILD" ] && [ "$("$@" image inspect -f "$LABEL" "$I" 2> /dev/null)" = "$(made_of "$D")" ]
)
# build <user> <Dockerfile> <image>: its packages are those of the day
build() {
  echo "$3: build"
  L=$(mktemp)
  tar -C "$REPO/image" -c "Dockerfile.$2" | as "$1" docker build --no-cache --label "r2.made-of=$(made_of "$2")" -t "$3" \
    -f "Dockerfile.$2" - > "$L" 2>&1 || { tail -20 "$L"; rm "$L"; fail "build of $3"; }
  rm "$L"
}
# The owner builds the image that they run, and gives it: never the reverse (docs/adr/0038).
up_to_date agent "$AGENT" as "$OWNER" docker || build "$OWNER" agent "$AGENT"
LACKS=                                     # r2 keeps no copy of this one: it is made again when a zone lacks it
[ -z "$WEB" ] || up_to_date research "$WEB" zone online || LACKS=yes
[ -z "$OFFLINE" ] || up_to_date research "$OFFLINE" zone offline || LACKS=yes
[ -z "$LACKS" ] || up_to_date research "$BROWSER" as r2 docker || build r2 research "$BROWSER"
if [ "$(id_of "$AGENT" as "$OWNER" docker)" != "$(id_of "$AGENT" as r2 docker)" ]; then
  as "$OWNER" docker save "$AGENT" | as r2 docker load > /dev/null
  for KIND in relay gateway; do            # they start again with the new image at the next run
    C=$(as r2 docker ps -aq --filter "label=r2.$KIND")
    # shellcheck disable=SC2086
    [ -z "$C" ] || as r2 docker rm -f $C > /dev/null
  done
fi

sh "$REPO/install/install-zones.sh"
if [ -n "$BROWSER" ]; then as r2 docker rmi "$BROWSER" > /dev/null 2>&1 || true; fi       # r2 runs nothing of it
as r2 docker image prune -f > /dev/null

echo; echo "== Probe: does each zone refuse what it must?"
as r2 python3 -I /opt/r2/agent/probe.py || fail "a zone does not hold as it should, or Claude refuses the credential: see
the lines FAILED. The assistant is stopped. To give another credential: the same command with --ask."

echo; echo "== Start"
units() {       # units <user> <name>
  H=$(getent passwd "$1" | cut -d: -f6)/.config/systemd/user
  as "$1" mkdir -p "$H"
  for X in service timer; do as "$1" sh -c 'cat > "$1"' sh "$H/$2.$X" < "$REPO/systemd/$2.$X"; done
  as "$1" systemctl --user daemon-reload
}
units r2 r2-agent
units "$OWNER" r2-promote
[ -e /srv/r2/log/r2.log ] || FIRST=yes
timers enable
if [ -n "$FIRST" ]; then
  as r2 python3 -I /opt/r2/agent/notify.py --markdown "I am ready" < "$REPO/install/hello.txt"
  echo "It is at work. A mail from it is in your mailbox: answer it."
else
  echo "Up to date, and at work."
fi
echo "Its log: /srv/r2/log/r2.log. To run it: docs/operations.md."
