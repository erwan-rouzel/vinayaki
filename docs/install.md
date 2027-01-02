# Install Vinayaki

One command sets up the whole assistant on a server: its users, its zones, its images, its mailbox. It takes about twenty
minutes, most of them to build the images.

## What you need

- **A server** with Ubuntu 24.04 or later, or Debian 13: x86_64, 4 GB of memory, 15 GB free, and an account that may use `sudo`.
  A small virtual machine used for nothing else is the best choice. It needs no open port and no domain name.
- **A mailbox for the assistant**, that nobody else uses, reached by IMAP (993) and SMTP (465), with two-step verification and an
  **application password**. Gmail, for instance, gives one under "App passwords".
- **Your own mailbox**, at a provider that signs its mails with DKIM. The large ones do.
- **Access to Claude**: a key of the [Claude API](https://platform.claude.com/), with a monthly spending limit set there; or, for your
  own use of your own plan, the token that `claude setup-token` gives. Check Anthropic's terms for your use.

## Install

```sh
git clone https://github.com/erwan-rouzel/vinayaki.git
cd vinayaki
git checkout v0.3.0
sudo sh install/install.sh
```

Read the script first, as any script run with `sudo`. It asks your name and address, the mailbox, the access to Claude, and
whether the assistant may search the web. It tries the mailbox and the API key at once. The two secrets are not shown, and go to a
folder that only the assistant's own user can read.

Before anything reads the mailbox, a probe checks on the live system that each zone refuses what it must. Then **you receive a
mail from the assistant: answer it**.

If a step fails, the script says why. Put it right, and run the same command again: what is done is not done twice.

## What it changes on the server

- Packages: Docker, from its own repository if the server has none, Python libraries, and gVisor at a fixed version, checked by its sum.
  The Docker of the system, with root, is then kept from starting (`systemctl unmask docker.service docker.socket containerd.service`
  gives it back).
- Users: `r2` for the assistant, `r2-offline` and `r2-online` for its zones, each with a Docker that runs without root. Your
  account gets one too, and may act as `r2`.
- Folders: `/opt/r2` (code and configuration), `/srv/r2` (conversations), `/home/r2/.r2` (secrets).
- Your home folder is closed to the other users of the server, if it was not: nothing else on this server should need to read it.
- Two timers, one run a minute each. Nothing listens on the network.

[deployment.md](deployment.md) says who owns what, and why.

## Settings

They are in `config/r2.yaml`, and [`config/r2.example.yaml`](../config/r2.example.yaml) explains all of them: web APIs, limits,
people, models. After a change, run the installer again: it asks nothing any more. With `--ask`, it asks everything again, and
writes a new configuration: the former one is kept as `r2.yaml.former`.

**Websites** are not set up by the installer: each needs a git repository, a build that works without network, and a private preview
address on your web server. See [deployment.md](deployment.md), 2 and 4.

## Update

```sh
git fetch --tags && git checkout <version>     # read CHANGELOG.md: "Updating from"
sudo sh install/install.sh
```

The assistant is stopped meanwhile, and starts again only once the probe has passed. The mails that arrive wait.

Once a month, `sudo sh install/install.sh --images` rebuilds the images with the security fixes of the day.

## Remove

```sh
sudo loginctl disable-linger r2
for u in r2 r2-offline r2-online; do sudo systemctl stop "user@$(id -u $u).service"; sudo loginctl disable-linger $u; done
systemctl --user disable --now r2-promote.timer
```

The assistant is then stopped for good, and everything is still there. To erase it, **conversations included**: remove these three
users with their homes (`sudo userdel -r`), `/srv/r2`, `/opt/r2`, `/usr/local/bin/r2-*-docker`, `/usr/local/lib/gvisor-*`, `/etc/modules-load.d/r2.conf`, and the files
in `/etc/sudoers.d` and `/etc/systemd/system/user-*.slice.d` that bear their names.
