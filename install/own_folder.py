#!/usr/bin/python3 -I
"""Gives a folder its owner, group and mode, as root, where another user could put a link in the place of any part of
the path. Each part is opened from the one before without following a link, and the rights are set on what was opened.
The folder must already belong to one of the owners given: the new one, or --from.

    own_folder.py <mode> <owner> <group> <path> [--from <owner>]        (names, or numbers)
"""
import argparse
import grp
import os
import pwd
import sys


def own(mode, owner, group, path, former):
    here = os.open('/', os.O_RDONLY | os.O_DIRECTORY)
    for part in path.strip('/').split('/'):
        below = os.open(part, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=here)
        os.close(here)
        here = below
    if os.fstat(here).st_uid not in (owner, former):
        sys.exit(f'ERROR: {path} belongs to user {os.fstat(here).st_uid}: left as it is')
    os.fchown(here, owner, group)
    os.fchmod(here, mode)


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('mode', type=lambda x: int(x, 8))
    user = lambda x: int(x) if x.isdigit() else pwd.getpwnam(x).pw_uid                               # noqa: E731
    p.add_argument('owner', type=user)
    p.add_argument('group', type=lambda x: int(x) if x.isdigit() else grp.getgrnam(x).gr_gid)
    p.add_argument('path')
    p.add_argument('--from', dest='former', type=user)
    a = p.parse_args()
    try:
        own(a.mode, a.owner, a.group, a.path, a.former)
    except OSError as e:
        sys.exit(f'ERROR: {a.path}: {e.strerror} (a link in the path?)')
