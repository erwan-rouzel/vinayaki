# What the scripts of this folder share; read by each of them, run by none. As root.
fail() { echo "ERROR: $1"; exit 1; }

# as <user> <command...>: in the systemd session of this user, with their Docker. Nothing set here is seen by the caller.
as() (
  N=$1 U=$(id -u "$1")
  shift
  cd /
  exec sudo -u "$N" env HOME="$(getent passwd "$N" | cut -d: -f6)" XDG_RUNTIME_DIR="/run/user/$U" \
    DBUS_SESSION_BUS_ADDRESS="unix:path=/run/user/$U/bus" DOCKER_HOST="unix:///run/user/$U/docker.sock" \
    PATH=/usr/share/docker.io/contrib:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin "$@"
)

# rootless_docker <user>: their Docker without root, started with the server.
rootless_docker() {
  BUS=/run/user/$(id -u "$1")/bus
  loginctl enable-linger "$1"
  for _ in $(seq 1 10); do [ -S "$BUS" ] && break; sleep 0.5; done
  # A session opened before the package of its bus was installed (Debian) learns of it now.
  [ -S "$BUS" ] || { as "$1" systemctl --user daemon-reload && as "$1" systemctl --user start dbus.socket; } || true
  [ -S "$BUS" ] || fail "the systemd session of $1 did not start"
  if ! as "$1" systemctl --user is-active -q docker; then
    # Ubuntu's tool starts the service, then may fail on its own check: what counts is tested below.
    LOG=$(as "$1" dockerd-rootless-setuptool.sh install 2>&1) || true
    as "$1" systemctl --user start docker || { echo "$LOG" | tail -20; fail "the Docker of $1 did not start"; }
  fi
  as "$1" systemctl --user enable -q docker 2> /dev/null || true
  [ "$(as "$1" systemctl --user is-enabled docker)" = enabled ] || fail "the Docker of $1 would not start with the server"
  for _ in $(seq 1 30); do as "$1" docker info > /dev/null 2>&1 && return; sleep 1; done
  fail "the Docker of $1 does not answer"
}

# images <section...>: the images that these sections of the configuration in service name, each once
images() {
  python3 -I - "$@" <<'PY'
import re, sys, yaml
conf, names = yaml.safe_load(open('/opt/r2/config/r2.yaml')), []
for section in sys.argv[1:]:
    image = (conf.get(section) or {}).get('image')
    if image and not re.fullmatch(r'[a-z0-9][a-z0-9._/-]*:[A-Za-z0-9._-]+', image):
        sys.exit(f'{section}.image: a name and a tag, such as r2-agent:1')
    names += [image] if image and image not in names else []
print(' '.join(names))
PY
}

# id_of <image> <docker command...>: its identifier there, or nothing
id_of() { I=$1; shift; "$@" image inspect -f '{{.Id}}' "$I" 2> /dev/null || true; }
