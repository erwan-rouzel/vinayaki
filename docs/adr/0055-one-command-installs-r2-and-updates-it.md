# ADR-0055 — One command installs r2, and updates it

Status: ACCEPTED · Date: 2027-01-02 · Not built yet: the sites, which are still set up by hand

## Context

The security of r2 rests on users, permissions, Dockers without root and a sandbox. Until now a page described them, and scripts
written for one server made them. Whoever wanted to try r2 had to do a day of work in which each mistake opens something.

## Decision

- **One script, `install/install.sh`**, run with sudo from the account that will own r2. It installs and updates: each step looks at
  what exists, and the same command is run again after a failure, a change of the configuration or a new version.
- **Nothing in it names a server, a person or a site.** The reference server makes its users and its zones with the same scripts.
- **It asks only what nobody can guess**: the person, the mailbox, the access to Claude, the web or not. The rest comes from the
  example configuration. The mailbox and the API key are tried at once.
- **A secret goes from the keyboard to the folder of r2**: it is not shown, nor written in the configuration, nor on a command line.
- **Nothing reads the mailbox before the probe has passed** ([ADR-0017](0017-a-probe-of-the-live-zones.md)): an update stops r2, and a
  probe that fails leaves it stopped.
- **What is downloaded is fixed or signed**: gVisor by its sum, the base of the images by its digest, Docker by the key of its
  repository.
- **Websites are a power like the others**: a configuration without any is valid, since an assistant for documents and the web needs none.

## Consequences

- The installer knows Debian 13 and Ubuntu from 24.04, on x86_64 only.
- It is tried on a blank virtual machine before each version that changes it: no test of the repository can replace that.
- The sites need a web server, whose configuration is not ours to guess: they stay described in `docs/deployment.md`.

## Alternatives set aside

- **A container that holds everything**: it would need the rights of the server to start the zones, which are its protection.
- **`curl … | sh`**: who runs something with sudo must be able to read it first.
- **Ansible or a package**: one more tool to know, for a server that is set up once.

## When to revisit

When somebody asks for sites: a second script, for one web server, that adds one.
