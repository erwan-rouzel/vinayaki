"""Changing websites: a power of r2 (ADR-0051). r2 holds a clone of each site, the preprod; Claude works on a copy of
it, in the offline zone, and what it did is taken back, checked and built. A preview is submitted to the person, and
what they approve is queued for r2-promote. One thread at a time holds the preprod of a site.
"""
import datetime
import os
import re
import shlex
import shutil
import time
import urllib.parse

import containers
import frame
import pictures
from base import (
    ADMIN, CLONES, CONF, DATA, INBOX, LANG, MAILBOX, NAME, OWNER, QDONE, QOUT, SERVED, SITE, THREADS, Deferred,
    TimedOut, Transient, load_json, log, md_block, md_code, now, parse_json_block, person, prompt, run, save_json,
    secret, shown, sites_of, tr, visible)
from threads import (
    event, hold, holder, journal, last_mail, request_name, save_thread, told_after, turn_mails, what_is_left)

TEMPLATES = {       # written in advance, as those of r2agent.py, which adds these to its own
    'published': {
        'fr': "C'est en ligne :\n{links}\n\nSi quelque chose ne va pas, une réponse à ce mail suffit.",
        'en': "It's live:\n{links}\n\nIf anything looks wrong, just let me know.",
    },
    'live': {'fr': 'En ligne :', 'en': 'Live:'},
    'site_taken': {
        'fr': "Bonjour, votre demande est bien arrivée. Une autre modification de {site} est en cours : je m'occupe de "
              "la vôtre dès qu'elle est terminée, sans que vous ayez rien à faire.",
        'en': "Hello, your request has arrived. Another change to {site} is under way: I will deal with yours as soon "
              "as it is finished, and you have nothing to do.",
    },
    'site_wanted': {
        'fr': "Quelqu'un d'autre a besoin de modifier {site}, et ne peut pas le faire tant que cette demande est "
              "ouverte. Pouvez-vous me dire si je publie, si je corrige ou si j'abandonne ? Sans réponse d'ici {hours} "
              "heures, je mets ce travail de côté, sans rien publier.",
        'en': "Someone else needs to change {site}, and cannot while this request is open. Could you tell me whether "
              "to publish, correct or drop it? Without an answer within {hours} hours, I will set this work aside, "
              "without publishing anything.",
    },
    'site_wanted_facts': {
        'fr': "Sans réponse d'ici {hours} heures : ce travail sur {site} est mis de côté, sans rien publier.",
        'en': "Without an answer within {hours} hours: this work on {site} is set aside, and nothing is published.",
    },
    'set_aside_facts': {
        'fr': "{site} : ce travail est mis de côté, rien n'a été publié.",
        'en': "{site}: this work is set aside, nothing was published.",
    },
    'set_aside': {
        'fr': "Sans réponse de votre part, j'ai mis ce travail de côté pour laisser la place à une autre demande sur "
              "{site}. Rien n'a été publié. Pour le reprendre, il suffit de me réécrire.",
        'en': "Without an answer from you, I have set this work aside to make room for another request on {site}. "
              "Nothing was published. To take it up again, just write to me.",
    },
}
ACTIONS = ('reply', 'propose', 'publish', 'cancel', 'suggest')


# --------------------------------------------------------------------------- git

def gitdir(site):
    """Git repository of the clone, kept outside the working copy: the container only sees it read-only, so it
    cannot slip in a hook or a setting (core.fsmonitor, filters…) that git would then run here, outside it."""
    return f'{DATA}/git/{site}.git'


def git_cmd(site, *args):
    repo = CONF['sites'][site]['repo']
    return ['git', '-c', f'safe.directory={repo}', '-c', f'safe.directory={repo}/.git',
            '-c', 'core.hooksPath=/dev/null', '-c', 'core.fsmonitor=false',
            '-c', 'user.name=r2', '-c', f'user.email={MAILBOX["address"]}',
            f'--git-dir={gitdir(site)}', f'--work-tree={CLONES}/{site}', *args]


def git(site, *args, timeout=300, errors='strict', **kw):
    """git in r2's preprod clone (production, origin, belongs to the site owner: r2 trusts it). Its output, whose line
    ends are not changed; as bytes with errors=None."""
    r = run(git_cmd(site, *args), timeout=timeout, text=False, **kw)
    if r.returncode:
        raise RuntimeError(f'git {" ".join(args)}: {r.stderr.decode(errors="replace").strip()[-500:]}')
    return r.stdout.decode(errors=errors) if errors else r.stdout


def paths_z(out):
    """File names of a git output made with -z: exact names, never quoted (without -z, git quotes non-ASCII
    names, and a quoted name would slip past every check made on its prefix)."""
    return [p for p in out.split('\0') if p]


# --------------------------------------------------------------------------- what Claude is given

def memory_dir(st):
    """Claude's memory for the site of this thread, kept from one thread to the next (preferences, conventions learned).
    What it learned with the admin is not shown to the others who look after the site (docs/adr/0046)."""
    folder = f'{DATA}/{"memory" if st["sender"] == ADMIN else "memory-shared"}'
    os.makedirs(folder, mode=0o700, exist_ok=True)         # closed to the users of the zones
    os.makedirs(f'{folder}/{st["site"]}', exist_ok=True)
    return f'{folder}/{st["site"]}'


def ro_mounts(site):
    """Other repositories read by the site build (e.g. a sister site built from the first one's content), read-only."""
    return [a for m in CONF['sites'][site].get('read_only_mounts', []) for a in ('-v', f'{m}:{m}:ro')]


def prod(site):
    """Production as seen from the preprod clone: the published branch of the site's repository."""
    return 'origin/' + CONF['sites'][site].get('branch', 'main')


def build_argv(site):
    """Build command of the preprod, run in the repository: the site's own (build), plus what points it to the
    preprod address (preview_build_args, where {preview} is replaced by that address)."""
    s = CONF['sites'][site]
    return list(s['build']) + [a.replace('{preview}', s['preview']) for a in s.get('preview_build_args', [])]


def build_cmd(site):
    env = ' '.join(f'{k}={v}' for k, v in CONF['sites'][site].get('build_env', {}).items())
    return f'{env} {shlex.join(build_argv(site))}'.strip()


def shared_paths(site):
    """Unversioned paths of production that the preprod needs as they are (build tools): mounted read-only in
    the clone."""
    return [p.rstrip('/') for p in CONF['sites'][site].get('shared_paths', [])]


def shared_mounts(site):
    repo = CONF['sites'][site]['repo']
    return [a for p in shared_paths(site) for a in ('-v', f'{repo}/{p}:{repo}/{p}:ro')]


def output_dir(site):
    return CONF['sites'][site].get('output_dir', 'public').rstrip('/')


def role_prompt(site, role):
    s = CONF['sites'][site]
    reserved = ', '.join(s.get('host_executed', []))
    if role == 'admin':
        rule = (f"Your correspondent is {OWNER}, the administrator: everything is allowed on this site (content, "
                f"templates, CSS, tools, new features), except these files, which are run on the host: {reserved}.")
    else:
        rule = ("Your correspondent is the owner of the site: content, sections, new content types, templates "
                f"and CSS are allowed, but not these files, which are run on the host: {reserved}. A technical "
                f"change (tools, configuration, CLAUDE.md…) is possible: the script flags it and {OWNER} approves "
                f"it before publication. For a very large change, suggest talking to {OWNER} about it instead.")
    return prompt('role', build_cmd=build_cmd(site), role_rule=rule)


def write_view(st):
    """What Claude can read about the thread (/r2, read-only): facts held by the script, no secret."""
    site = st['site']
    view = f'{THREADS}/{st["id"]}/view'
    os.makedirs(view, mode=0o700, exist_ok=True)
    offer = frame.open_offer(st)
    if offer and not offer['mids']:           # its mail could not be sent: nobody has seen it
        offer = None
    request, offer = (offer, None) if offer and offer['kind'] == 'request' else (None, offer)
    who = person(st['sender'])
    save_json(f'{view}/state.json', {
        'thread': st['id'], 'site': site, 'production': CONF['sites'][site]['production'],
        'correspondent': {'name': who.get('name'), 'role': who['role']},
        'preview_awaiting_approval': offer and {
            'commit': offer['what']['commit'][:8], 'summary': offer['info'].get('summary'),
            'files': offer['info'].get('files'), 'code_to_be_approved_by_admin': offer['what']['code_files'],
            'sent_at': offer['at']},
        'suggestion_awaiting_agreement': request and request['what']['brief'],
        'unpublished_preprod_commits': git(site, 'log', '--format=%h %s', prod(site) + '..HEAD').splitlines(),
        'uncommitted_changed_files': changed_files(site)[:50],
        'publication_in_progress': st['status'] == 'publishing',
        'latest_publications': st.get('results', [])[-5:],
    })
    with open(f'{view}/person-memory.md', 'w') as f:
        f.write(frame.notes_about(st['sender']) or '(no notes yet)\n')
    return view


def about():
    return prompt('powers/site', expiry_days=CONF['limits']['thread_expiry_days'])


def routes(sender):
    out = {}
    for n in sites_of(person(sender)):
        s = CONF['sites'][n]
        about = f": {s['description']}" if s.get('description') else ''
        out[n] = (n, f" ({s['production'].split('//')[1]}){about}")
    return out


# --------------------------------------------------------------------------- the build of a preview

def build_preview(site, then=None):
    """Builds the preprod as r2 holds it, in a volume of the offline zone made for that: the build runs code that a
    session may have written. If it succeeds, its pages go behind the preview address. A build that does not end is
    stopped: it could otherwise write in the volume of the next one. then(volume): what else is done with the pages."""
    s, image = CONF['sites'][site], CONF['claude']['image']
    zone, name = containers.zones()['offline'], f'r2-build-{site}'
    containers.docker('rm', '-f', name, command=zone.docker)                # left by an agent that was stopped
    if containers.docker('volume', 'rm', '-f', name, command=zone.docker).returncode:
        raise Transient(f'the volume of the build of {site} is still in use')
    try:
        lend(site, name)
        env = [x for k, v in s.get('build_env', {}).items() for x in ('-e', f'{k}={v}')]
        try:
            r = containers.run_container('--network', 'none', *zone.kernel, *containers.hardened(),
                                         *tree_mounts(site, name), *env, image, *build_argv(site),
                                         name=name, command=zone.docker, timeout=1200)
        except TimedOut:
            return False, 'the build did not end in time: stopped'
        if r.returncode == 125:               # docker's own failure: says nothing of the build
            raise Transient(f'build container: {r.stderr.strip()[-300:]}')
        if r.returncode == 0:
            serve(site, name)
            if then:
                then(name)
    finally:
        containers.discard(zone.docker, 'rm', '-f', name)                   # the container first: it holds the volume
        containers.discard(zone.docker, 'volume', 'rm', '-f', name)
    return r.returncode == 0, (r.stdout + r.stderr)[-3000:]


def serve(site, name):
    """Puts what has just been built in this volume behind the preview address. No session sees the served folder: what
    the person looks at cannot change after the preview was sent (docs/adr/0014). Plain files only."""
    folder, out = f'{SERVED}/{site}', output_dir(site)
    with containers.scratch() as data:
        take(name, data, [f'tree/{out}'])
        containers.unpack(data, f'{folder}/.new', f'tree/{out}')
    swap(f'{folder}/{out}', f'{folder}/.new', f'{folder}/.old')


def swap(path, new, old):
    """Puts a new folder in the place of another one."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if os.path.lexists(path):                 # else the old one, if any, is what mend_clones looks for
        shutil.rmtree(old, ignore_errors=True)
        os.rename(path, old)
    os.rename(new, path)
    shutil.rmtree(old, ignore_errors=True)


# --- copies of a site in the offline zone (docs/adr/0018): r2 keeps the clone and its git directory, and runs git alone

MAX_TREE_MB, MAX_TREE_FILES = 3000, 100000       # more in a copy is a mistake, or an attempt to fill the server
MAX_NOTES, MAX_NOTE_KB = 50, 200                 # the memory of a site: Markdown files written by its sessions


def files(name, script, data=None, to=None):
    containers.in_volume(containers.zones()['offline'], CONF['claude']['image'], name, f'cd /v && {script}', data, to)


def zone(st):
    """The offline zone of who asks."""
    return containers.zones(containers.account(st['sender']))['offline']


def lend(site, name, *others):
    """Copies into a volume of the offline zone the working tree (with the pages last served, so that a build starts
    from them), the git directory, and others: [(folder, path)]."""
    out = output_dir(site)
    parts, served = [('tree', f'{CLONES}/{site}'), ('git', gitdir(site)), *others], f'{SERVED}/{site}/{out}'
    if os.path.isdir(served):                 # in the place of those that a build by hand would have left in the clone
        shutil.rmtree(f'{CLONES}/{site}/{out}', ignore_errors=True)
        parts.append((f'tree/{out}', served))
    points = ' '.join(shlex.quote(f'tree/{p}') for p in ['.git', *shared_paths(site)])
    with containers.pack(parts) as data:
        files(name, f'tar -x --no-same-owner && mkdir -p {points}', data)


def take(name, to, paths, leave=()):
    """Reads files from a volume of the offline zone that nothing uses any more, as one complete stream,
    but those to leave."""
    what, but = shlex.join(paths), shlex.join(f'--exclude={x}' for x in leave)
    files(name, f'ls -d {what} >/dev/null || exit {containers.ABSENT}; '
          f'[ "$(du -cml --apparent-size {what} | tail -n 1 | cut -f 1)" -le {MAX_TREE_MB} ] && '
          f'[ "$(find {what} | wc -l)" -le {MAX_TREE_FILES} ] || exit {containers.TOO_MUCH}; '
          f'exec tar -c --hard-dereference --anchored {but} {what}', to=to)


def tree_mounts(site, name):
    """The site as its tools expect it: at the address of its repository, its history and shared tools read-only."""
    repo = CONF['sites'][site]['repo']
    return [*containers.part(name, 'tree', repo), *containers.part(name, 'git', f'{repo}/.git', 'readonly'),
            *shared_mounts(site), *ro_mounts(site), '-w', repo]


def work_volume(st):
    """The copy that a session works on: made when it starts, gone when the turn is over."""
    return f'{containers.volume(st)}-work'


def back(st):
    """Takes back what a session has done, once, as soon as nothing of it runs: every decision that follows looks at
    r2's clone. All or nothing: what is not received is never taken for a deletion."""
    work, site = st['work'], st['site']
    if not work.get('lent'):
        return
    if head(site) != work['lent']:
        raise RuntimeError('the preprod has moved while the session worked on its copy')
    clone, new = f'{CLONES}/{site}', f'{CLONES}/.{site}.new'
    leave = [output_dir(site), '.git', *shared_paths(site)]               # mounted there, or built again by r2
    with containers.scratch() as data:
        try:
            take(work_volume(st), data, ['tree', 'memory'], [f'tree/{x}' for x in leave])
            refused = containers.unpack(data, new, 'tree', leave)
            containers.unpack(data, f'{new}-notes', 'memory')
        except containers.TooMuch:
            refused = None
    if refused is None:
        work['not_taken'] = (f'your copy of the site holds more than {MAX_TREE_MB} MB or {MAX_TREE_FILES} files: '
                             'nothing of this turn was taken, the preprod is as it was before')
    else:
        for name in refused:
            put_back(clone, new, name)
        if refused:
            work['not_taken'] = ('only plain files and folders are taken from your copy (no link, no device, nothing '
                                 'named .git). Left out, or put back as before: ' + ', '.join(map(shown, refused[:20])))
        keep_notes(st, f'{new}-notes')
        swap(clone, new, f'{CLONES}/.{site}.old')
    log('work taken back', st['id'], work['not_taken'] or '')
    work['lent'] = None
    save_thread(st)


def put_back(clone, new, name):
    """Something refused has taken the place of a file or folder of the site: the former one stays."""
    former = f'{clone}/{name}'
    if '.git' in name.lower().split('/') or not os.path.lexists(former) or os.path.lexists(f'{new}/{name}'):
        return
    os.makedirs(os.path.dirname(f'{new}/{name}'), exist_ok=True)
    if os.path.isdir(former) and not os.path.islink(former):
        shutil.copytree(former, f'{new}/{name}', symlinks=True)
    else:
        shutil.copy2(former, f'{new}/{name}', follow_symlinks=False)


def keep_notes(st, folder):
    """The notes of the sessions about a site: Markdown files, few and small."""
    for i, name in enumerate(sorted(os.listdir(folder))):
        path = f'{folder}/{name}'
        if i >= MAX_NOTES or not name.endswith('.md') or not os.path.isfile(path) \
                or os.path.getsize(path) > MAX_NOTE_KB << 10:
            log('note of the site left out', st['site'], shown(name))
            shutil.rmtree(path) if os.path.isdir(path) else os.remove(path)
    swap(memory_dir(st), folder, f'{folder}-old')


def mend_clones():
    """Stopped between the two steps of an exchange of folders: the former clone takes its place again."""
    for site in CONF['sites']:
        if not os.path.exists(f'{CLONES}/{site}') and os.path.exists(f'{CLONES}/.{site}.old'):
            os.rename(f'{CLONES}/.{site}.old', f'{CLONES}/{site}')


# --------------------------------------------------------------------------- preprod and checks

def kept_paths(site):
    """What git ignores and the clone takes from production: the files that nightly scripts regenerate there, and what a
    build keeps for the next one (processed images), as the repository has it: the builds of r2-promote keep theirs
    elsewhere (docs/adr/0026)."""
    return generated_paths(site) + [p.rstrip('/') for p in CONF['sites'][site].get('build_scratch', [])]


def renew_ignored(site):
    """What git ignores is in no commit: in the clone, only production's is allowed (docs/adr/0039). What a session has
    left there goes, or a preview could show what will not be published, and the next thread would get it."""
    keep = [output_dir(site), *shared_paths(site), *kept_paths(site)]
    for name in paths_z(git(site, 'ls-files', '-z', '--others', '--ignored', '--exclude-standard')):
        if not covered(name, keep):
            os.remove(f'{CLONES}/{site}/{name}')
    copy_generated(site)


def copy_generated(site):
    """Copies kept_paths into the clone: a snapshot at a given time, not a link to production. Done in a container
    without network that sees only these two folders."""
    s = CONF['sites'][site]
    paths = kept_paths(site)
    if not paths:
        return
    try:
        r = containers.run_container(
            '--network', 'none', *containers.hardened(), '-v', f'{s["repo"]}:/src:ro', '-v', f'{CLONES}/{site}:/dst',
            CONF['claude']['image'], 'sh', '-c',
            # Without preserving the owner: the copies belong to r2, which can therefore replace them.
            'for p; do rm -rf "/dst/$p" && mkdir -p "$(dirname "/dst/$p")" || exit 1; '
            'if [ -e "/src/$p" ]; then cp -r --preserve=mode,timestamps "/src/$p" "/dst/$p" || exit 1; fi; done',
            'sh', *paths, timeout=300)
        failure = r.stderr.strip() or f'code {r.returncode}' if r.returncode else ''
    except TimedOut as e:
        failure = str(e)
    if failure:
        log('copy of the regenerated files failed', site, failure[-300:])
        frame.alert_admin(f'copy of the regenerated files failed on {site}',
                          f'The preprod of {site} keeps an old version of: {", ".join(paths)}.\n\n'
                          f'{failure[-600:]}', key=f'generated-{site}')


def reset_clone(site):
    git(site, 'fetch', '-q', 'origin')
    git(site, 'reset', '-q', '--hard', prod(site))
    keep = [a for p in [output_dir(site), *shared_paths(site)] for a in ('-e', f'{p}/')]
    git(site, 'clean', '-fdq', *keep)
    renew_ignored(site)


def generated_paths(site):
    """Files that nightly scripts regenerate in production without versioning them."""
    return [p.rstrip('/') for p in CONF['sites'][site].get('generated_paths', [])]


def own_paths(site):
    """Git pathspec of what can be r2's work: everything except the files regenerated every night in
    production (copied into the clone by copy_generated, never committed nor counted as a change)."""
    gen = generated_paths(site)
    return ['--', '.', *[f':(exclude){p}' for p in gen]] if gen else []


def stage(site):
    """Puts r2's work in git's index, without the regenerated files. They are taken out afterwards rather than
    excluded from the add: git add fails when a path it is given, even to exclude it, is in .gitignore."""
    git(site, 'add', '-A')
    gen = generated_paths(site)
    if gen:
        git(site, 'reset', '-q', '--', *gen)


def head(site):
    """The commit of the preprod."""
    return git(site, 'rev-parse', 'HEAD').strip()


def ahead(site):
    """Commits of the preprod not yet in production."""
    return git(site, 'rev-list', prod(site) + '..HEAD').split()


def changed_files(site):
    """Files changed and not yet committed in the preprod (regenerated files excluded)."""
    fields, paths = git(site, 'status', '--porcelain', '-z', *own_paths(site)).split('\0'), []
    while fields:
        entry = fields.pop(0)
        if len(entry) > 3:
            paths.append(entry[3:])
            if entry[0] in 'RC' and fields:       # rename: the old name follows
                paths.append(fields.pop(0))
    return paths


def dirty(site):
    return bool(changed_files(site))


def release(st, why):
    """Gives the preprod of the site back: what is not published is kept under a git reference (nothing is lost),
    then the clone returns to the state of production."""
    site = st['site']
    if dirty(site):
        stage(site)
        git(site, 'commit', '-q', '-m', f'Unpublished work set aside ({why}, thread {st["id"]})')
    if ahead(site):
        st['kept'] = st.get('kept', 0) + 1
        ref = f'refs/r2/kept/{st["id"]}-{st["kept"]}'
        git(site, 'update-ref', ref, 'HEAD')
        journal(st, 'event', text=f'unpublished change set aside ({why}): {ref}')
    reset_clone(site)
    try:
        build_preview(site)
    except Transient as e:                    # the preview address shows the former pages until the next build
        log('preview not rebuilt', site, e)
    st['offer'] = None
    hold(st, False)


def prepare(st):
    """Before Claude works: the thread takes the preprod, or updates it if production has moved.
    A change rebased onto the new production gets a new commit: the previous preview and consent no longer
    hold, a new preview is needed."""
    site = st['site']
    if not st.get('holding'):
        reset_clone(site)
        st['holding'] = True
        return
    suggestion = None if is_preview(st['offer']) else st['offer']              # of no commit
    git(site, 'fetch', '-q', 'origin')
    if not git(site, 'rev-list', 'HEAD..' + prod(site)).strip():
        renew_ignored(site)
        return
    clean = not dirty(site)
    if clean and not ahead(site):
        reset_clone(site)
        return
    work = f'{CLONES}/{site}'
    if clean:                                # only regenerated files can differ: back to the commit, recopied after
        git(site, 'reset', '-q', '--hard', 'HEAD')
    if clean and run(git_cmd(site, 'rebase', '-q', prod(site)), cwd=work).returncode == 0:
        renew_ignored(site)
        st['offer'] = suggestion
        event(st, f"The site in production was changed in the meantime (by {OWNER} or another request). The script "
                  "rebased the change of this thread onto the new version: it is intact but its commit has "
                  "changed, so the previous preview and consent no longer hold. A new preview (propose) "
                  "and a new approval are needed.")
        return
    run(git_cmd(site, 'rebase', '--abort'), cwd=work)
    stage(site)
    base = git(site, 'merge-base', 'HEAD', prod(site)).strip()
    patch = git(site, 'diff', '--cached', '--binary', base, errors=None)       # whatever its files are written in
    view = f'{THREADS}/{st["id"]}/view'
    os.makedirs(view, mode=0o700, exist_ok=True)
    with open(f'{view}/pending.patch', 'wb') as f:
        f.write(patch)
    release(st, 'production changed, conflict')
    st.update(holding=True, offer=suggestion)
    event(st, "The site in production was changed in the meantime and the work of this thread could not be rebased "
              "onto it automatically (conflict, or changed files not proposed yet). The script removed it "
              "from the preprod, which is back to the state of production. The "
              "diff of what had been done is in /r2/pending.patch: redo the change on the new "
              "version, then propose a new preview.")


def commit_clone(site, summary, st):
    """Commit of the preprod; the message keeps who asked and the thread (history readable by Claude: git log)."""
    stage(site)
    if dirty(site):
        who = person(st['sender']).get('name', 'user')
        git(site, 'commit', '-q', '-m', f"{summary or 'Change requested by e-mail'}\n\n"
                                        f"Requested by e-mail to r2: {who} (thread {st['id']})")
    # --no-renames: a renamed file counts under both names (moving a reserved file is changing it).
    return paths_z(git(site, 'diff', '--name-only', '-z', '--no-renames', prod(site) + '..HEAD'))


# Read by git, or by an AI coding session of the owner, in whatever folder they are: code, even among the content (the
# same list is in r2promote.py; docs/adr/0033).
CODE_NAMES = {'claude.md', 'claude.local.md', 'agents.md', '.claude', '.mcp.json',
              '.gitattributes', '.gitignore', '.gitmodules'}
# What a notice says of a change does not depend on the .gitattributes it holds: git reads them in the empty tree.
NO_ATTRIBUTES = '--attr-source=4b825dc642cb6eb9a060e54bf8d69288fbee4904'
# Files whose bytes are not a text where a page would load something (their metadata name many domains).
NOT_TEXT = ('jpg', 'jpeg', 'png', 'gif', 'webp', 'avif', 'ico', 'pdf', 'mp3', 'm4a', 'ogg', 'wav', 'mp4', 'webm', 'mov',
            'woff', 'woff2', 'ttf', 'otf', 'zip', 'gz', 'doc', 'docx', 'xls', 'xlsx', 'ppt', 'pptx', 'odt', 'epub')


def code_changes(files):
    """Files changed outside content (allowlist content_paths), or with a name that a tool obeys: "code"."""
    return [f for f in files if not covered(f, CONF['content_paths'])
            or any(n.casefold() in CODE_NAMES for n in f.split('/'))]


def change(site, *options, paths=()):
    """What the preprod changes, as git diff tells it, for a notice. A carriage return alone is shown, not obeyed."""
    diff = git(site, NO_ATTRIBUTES, 'diff', *options, prod(site) + '..HEAD', '--', *paths, errors='replace')
    return diff.replace('\r\n', '\n').replace('\r', '␍')


SHOWN_FILES, SHOWN_LINES, SHOWN_CODE = 25, 200, 12000      # files, lines and characters of code in the text of the mail
WHOLE_CHANGE = 'changes.txt'           # a phone opens it, which it does not do with a .diff
MAX_CHANGE = 5_000_000                 # bytes: beyond, a mail server may refuse the mail


def file_rows(st):
    """Every file changed, one line each."""
    lines = paths_z(change(st['site'], '--numstat', '-z', '--no-renames'))
    binary = {'fr': 'fichier binaire', 'en': 'binary file'}
    return [f"  - {md_code(shown(name))} ({tr(binary, st['lang']) if add == '-' else f'+{add} −{rem}'})"
            for add, rem, name in ((line.split('\t', 2) + ['', ''])[:3] for line in lines)]


def lines_of(st, files):
    """The changed lines of these files. --text: a null byte must not have git say "binary file" and no more, but for
    the files that are binary by their name (a picture), which it only names."""
    def diff(names, *options):
        return change(st['site'], *options, paths=[f':(literal){f}' for f in names]) if names else ''
    binary = [f for f in files if f.lower().endswith(tuple(f'.{x}' for x in NOT_TEXT))]
    return visible(diff([f for f in files if f not in binary], '--text') + diff(binary))


def code_diff(st, code):
    """The changed lines of code, and whether the text of the mail cuts them."""
    diff = lines_of(st, code)
    return diff, diff.count('\n') >= SHOWN_LINES or len(diff) > SHOWN_CODE


def whole_change(st, code):
    """The whole change, for the file to attach to a preview mail that cuts a part of it, or b'' if it cuts nothing:
    every file, the lines of code, then those of the content."""
    rows = file_rows(st)
    diff, cut = code_diff(st, code) if code else ('', False)
    if not cut and len(rows) <= SHOWN_FILES:
        return b''
    names = paths_z(change(st['site'], '--name-only', '-z', '--no-renames'))
    content = lines_of(st, [f for f in names if f not in code])
    return '\n\n'.join(filter(None, ('\n'.join(rows), diff, content))).encode(errors='replace')


def reviewer_lang(st, code):
    """The language of who reviews the change: the admin, when it touches code."""
    return LANG if code and person(st['sender'])['role'] != 'admin' else st['lang']


def files_notice(st):
    """What the preview contains, established by the script, whatever the message says: the number of files, for the top
    of the mail, and their list, for its end."""
    stat = file_rows(st)
    rows = stat[:SHOWN_FILES]
    if len(stat) > SHOWN_FILES:
        more = {'fr': '  … et {n} autre(s)', 'en': '  … and {n} more'}
        rows.append(tr(more, st['lang']).format(n=len(stat) - SHOWN_FILES))
    one = {'fr': '1 fichier modifié (détail en fin de mail).',
           'en': '1 file changed (details at the end of this mail).'}
    many = {'fr': '{n} fichiers modifiés (détail en fin de mail).',
            'en': '{n} files changed (details at the end of this mail).'}
    head = {'fr': 'Fichiers modifiés (liste établie par le script) :',
            'en': 'Files changed (list produced by the script):'}
    return tr(one if len(stat) == 1 else many, st['lang']).format(n=len(stat)), \
        tr(head, st['lang']) + '\n' + '\n'.join(rows)


def code_notice(st, code):
    """What the approval mail says when code is touched: the warning (top) and the changed lines (end)."""
    diff, long = code_diff(st, code)
    lines = diff.split('\n')
    admin = person(st['sender'])['role'] == 'admin'
    lang = reviewer_lang(st, code)
    if long:
        cut = {'fr': '[… coupé : {n} lignes en tout]', 'en': '[… cut: {n} lines in all]'}
        diff = '\n'.join(lines[:SHOWN_LINES])[:SHOWN_CODE] + '\n' + tr(cut, lang).format(n=len(lines))
    files = '\n'.join(f'  - {md_code(shown(f))}' for f in code)
    title = {'fr': 'Lignes de code modifiées :', 'en': 'Changed lines of code:'}
    details = f"{tr(title, lang)}\n\n{md_block(diff, 'diff')}"
    touched = {'fr': '⚠ Du code est modifié (exécuté à la construction, ou lu par Claude Code sur le serveur) :',
               'en': '⚠ This change touches code (run at build time, or read by Claude Code on the host):'}
    if admin:
        read = {'fr': 'À relire en fin de mail avant de donner un accord.',
                'en': 'Review the lines at the end of this mail before you approve.'}
        return f'{tr(touched, lang)}\n{files}\n\n{tr(read, lang)}', details
    owner = {'fr': f"Cette modification touche une partie technique du site : {OWNER}, en copie, doit la valider "
                   "avant que je la publie.",
             'en': f"This change touches a technical part of the site: {OWNER}, copied here, needs to approve it "
                   "before I publish it."}
    to_admin = {'fr': f"— Pour {OWNER} —\n{touched['fr']}\n{files}\n\nSeul l'accord de {OWNER} (en répondant à tous) "
                      "publie. Les lignes sont en fin de mail.",
                'en': f'— For {OWNER} —\n{touched["en"]}\n{files}\n\nOnly the approval of {OWNER} (reply to all) '
                      'publishes. The lines are at the end of this mail.'}
    return f"{tr(owner, st['lang'])}\n\n{tr(to_admin, lang)}", details


def covered(path, prefixes):
    """The path is one of these, or inside one: content.config.js is not in content."""
    return any(path == p or path.startswith(p.rstrip('/') + '/') for p in prefixes)


def reserved_changes(site, files):
    return [f for f in files if covered(f, CONF['sites'][site].get('host_executed', []))]


# An address as a browser reads one: the scheme and the slashes in any form, then up to the path. Its host is a name in
# any alphabet or a number; what comes before an @ is not, but may only look so (after a quote): both are told.
ADDRESS = re.compile(r'(?i)(?:https?:[/\\]*|[/\\]{2})((?:(?!https?:)[^\s/\\?#])*)')
HOST = re.compile(r'(?i)\d{1,3}(?:\.\d{1,3}){3}(?!\.?[\w-])|\[[0-9a-f:.]+\]|[^\W_][\w.-]*\.[\w-]*[^\W\d_][\w-]+')


def hosts(text):
    parts = (p for a in ADDRESS.findall(text) for p in a.split('@'))
    return {m[0].lower() for m in map(HOST.match, parts) if m}


def new_domains(site):
    """External domains that appeared in the added lines and are absent from the site in production. --text: a file is
    read even if an attribute, or a null byte in it, makes git take it for a binary one."""
    diff = change(site, '-U0', '--text', paths=['.', *[f':(exclude,icase)*.{x}' for x in NOT_TEXT]])
    s = CONF['sites'][site]
    own = {re.sub(r'^https?://', '', s['preview']), re.sub(r'^https?://', '', s['production'])}
    found = set()
    headers = False                           # "+++ x" is a header before the first @@ of a file, then an added line
    for line in diff.split('\n'):
        if line.startswith(('diff --git ', '@@')):
            headers = line.startswith('d')
        elif line.startswith('+') and not headers:
            found |= hosts(line)
    fresh = []
    for d in sorted(found - own):
        whole = rf'(^|[^[:alnum:].-]){re.escape(d)}(\.?([^[:alnum:].-]|$))'         # t.co is not in pinterest.com
        r = run(git_cmd(site, 'grep', '-q', '-i', '-E', whole, prod(site), '--', *CONF['content_paths']), timeout=120)
        if r.returncode:
            fresh.append(d)
    return fresh


def page_path(p, query=''):
    """The address, on its site, of what Claude wants shown: a page, or a place in it (#...), which ends the address.
    Always one address: what could end it, or be read as markup, is encoded. It carries the key of the preview."""
    path, _, place = (p if p.startswith('/') else '/' + p).partition('#')
    path = urllib.parse.quote(path, safe="/%?&=:@!$',;+~", errors='replace')
    if query:
        path += ('&' if '?' in path else '?') + query
    return path + ('#' + urllib.parse.quote(urllib.parse.unquote(place), errors='replace') if place else '')


def preview_links(st, pages):
    s = CONF['sites'][st['site']]
    key = secret(s['preview_key_file'])
    return '\n'.join(s['preview'] + page_path(p, f'k={key}') for p in (pages or ['/'])[:pictures.MAX_PAGES])


# --------------------------------------------------------------------------- the effect "publish"

def is_preview(offer):
    """The offer is about what is in the preprod, which the thread keeps meanwhile."""
    return bool(offer) and offer['kind'] == 'publish'


def admin_only(st, offer):
    """Code goes live with the word of the admin."""
    return bool(is_preview(offer) and offer['what']['code_files'])


def stands(st, offer):
    if dirty(st['site']) or head(st['site']) != offer['what']['commit']:
        return ('the preprod has changed since the preview was sent: only what the person has seen is published. '
                'Send a new preview (propose).')
    return ''


def facts(st, offer):
    return (f"{NAME} prepared a change to the site {CONF['sites'][st['site']]['production']} "
            f"and sent the user a preview to approve ({offer['at']}): they are asked for their consent to publish it.")


def terms(st, offer):
    code, domains = offer['what']['code_files'], offer['info']['domains']
    text = tr({'fr': 'Aperçu :', 'en': 'Preview:'}, st['lang']) + '\n' + preview_links(st, offer['what']['pages'])
    if domains:
        note = {'fr': 'Remarque : cette modification ajoute des liens ou contenus venant de ',
                'en': 'Note: this change adds links or content from '}
        text += '\n\n' + tr(note, st['lang']) + ', '.join(domains) + '.'
    summary, details = files_notice(st)
    text += '\n\n' + summary
    if code:
        warning, lines = code_notice(st, code)
        text, details = f'{text}\n\n{warning}', f'{details}\n\n{lines}'
    if whole := offer['info'].get('whole'):
        attached = {'fr': 'Ce mail ne montre pas tout. **La modification entière est dans le fichier joint {file}** : '
                          "c'est lui qu'il faut relire avant de donner un accord.",
                    'en': 'This mail does not show everything. **The whole change is in the attached file {file}**: '
                          'review that file before you approve.'}
        too_long = {'fr': 'Ce mail ne montre pas tout, et **la modification est trop longue pour être jointe** : la '
                          'relire sur le serveur avant de donner un accord.',
                    'en': 'This mail does not show everything, and **the change is too long to be attached**: review '
                          'it on the server before you approve.'}
        details += '\n\n' + tr(attached if whole == 'attached' else too_long, reviewer_lang(st, code)).format(
            file=WHOLE_CHANGE)
    return f'{text}\n\n---\n{details}'


def reminder(st, offer):
    links = preview_links(st, offer['what']['pages'])
    if admin_only(st, offer) and st['sender'] != ADMIN:
        text = {'fr': "**En attente de l'accord de {owner}** : la mise en ligne de cette modification.\n{links}",
                'en': '**Awaiting the approval of {owner}**: the publication of this change.\n{links}'}
    else:
        text = {'fr': "**En attente d'un accord** : la mise en ligne de cette modification. "
                      "Pour l'approuver, il suffit de répondre à ce mail en le disant.\n{links}",
                'en': '**Awaiting your approval**: the publication of this change. '
                      'To approve it, say so in reply to this mail.\n{links}'}
    return tr(text, st['lang']).format(owner=OWNER, links=links)


def apply(st, offer):
    """Queues the commit for r2-promote; check_promotions reads the outcome."""
    site, what, name = st['site'], offer['what'], request_name(st)
    if head(site) != what['commit']:
        raise RuntimeError('publication: HEAD is not the approved commit')
    if not os.path.exists(f'{QDONE}/{name}.json'):         # else: already done, the outcome is waiting
        git(site, 'bundle', 'create', '-q', f'{QOUT}/{name}.bundle', prod(site) + '..HEAD')
        save_json(f'{QOUT}/{name}.json', {
            'thread': st['id'], 'site': site, 'base': git(site, 'rev-parse', prod(site)).strip(),
            'head': what['commit'], 'summary': git(site, 'log', '-1', '--format=%s').strip(),
            'pages': [page_path(p) for p in what['pages']],
            'at': now(), 'approved_by': offer['approved']['role'], 'code_files': what['code_files']})
    st['status'] = 'publishing'
    event(st, f'consent received, publication of {what["commit"][:8]} requested', to_session=False)
    save_thread(st)
    log('publication requested', name)
    return frame.PENDING


# --------------------------------------------------------------------------- Claude's session and actions, the settings

LOOKS = 2                              # times that a turn is shown its pages before the preview leaves as it is


class ToLookAt(str):
    """Told to Claude although nothing is refused: the preview is ready, and the pictures of it are to be looked at."""


def pictures_dir(st):
    return f'{THREADS}/{st["id"]}/view/pictures'           # /r2/pictures in the session


def photograph(st, volume, pages):
    """Pictures of what has just been built. Without them the preview leaves all the same: the admin is told."""
    site, s = st['site'], CONF['sites'][st['site']]
    beside = {a.rstrip('/'): f'{s["repo"]}/{folder}' for a, folder in (s.get('served_beside') or {}).items()}
    try:
        names, notes = pictures.take(volume, f'tree/{output_dir(site)}', s['preview'], pages, pictures_dir(st), beside)
        if not names:
            raise RuntimeError(f'no picture: {"; ".join(notes["failed"])}')
    except (Transient, RuntimeError, OSError) as e:
        log('no pictures', st['id'], e)
        frame.alert_admin('no pictures of the previews',
                          f'{site}, thread {st["id"]}: the preview is sent without them.\n\n{e}', key='pictures')
        return
    st['pictures'] = {'names': names, 'notes': notes, 'pages': pages}


def to_look_at(st):
    seen = st['pictures']
    notes = {'missing': 'Asked for by these pages and not found (the live site may lack them too: check before you '
                        'take it for your doing)',
             'outside': 'Loaded from elsewhere, therefore blank here and not a defect', 'failed': 'Not taken'}
    return ToLookAt('\n'.join([
        '[r2] The preview is built and committed, but not sent yet: look at it first, as your correspondent will see '
        'it. In /r2/pictures, from the top of each page (or the place after #) downwards, on a computer and a phone:',
        *(f'- {name}: {page}' for name, page in seen['names']),
        *(f'{what}: {", ".join(seen["notes"][k])}' for k, what in notes.items() if seen['notes'][k]),
        '', 'Read those where your change shows. If something is wrong, correct it and propose again. Otherwise send '
        'the JSON of your proposal again, complete, with "pictures": the names of the one to four that show the change '
        'best, which the script attaches to the mail. Your correspondent has received nothing yet: `message` must '
        'stand by itself.']))


def propose(st, answer):
    """Preview to approve: build, commit, checks, a look at its pictures by Claude, then mail (Claude's text + links,
    list of files and warnings added by the script). Returns None if the preview was sent, else what to tell Claude."""
    site = st['site']
    nothing = ("Nothing to propose: the preprod is identical to the site in production (no file changed). "
               "Choose another action, or make the change before proposing.")
    edited = dirty(site)
    if not edited and not ahead(site):
        return nothing
    show = answer.get('show')
    show = [p for p in show if isinstance(p, str)][:pictures.MAX_PAGES] if isinstance(show, list) else []
    pages, seen = [page_path(p) for p in show or ['/']], st.get('pictures') or {}
    # Else: built, served and looked at already, on these pages.
    new = edited or seen.get('commit') != head(site) or not set(pages) <= set(seen['pages'])
    if new:
        st['pictures'] = None
        renew_ignored(site)                  # the preview is built from what will be published
        ok, output = build_preview(site, (lambda volume: photograph(st, volume, pages)) if pictures.enabled() else None)
        if not ok:
            log('build failed', st['id'])
            return ("The preprod build run by the script failed. End of the output:\n\n"
                    f"{output}\n\nFix the problem, check with `{build_cmd(site)}`, then send the JSON again.")
    files = commit_clone(site, answer.get('summary'), st)
    if not files:
        return nothing
    reserved = reserved_changes(site, files)
    if reserved:
        release(st, 'reserved files changed')
        st['holding'] = True
        frame.alert_admin(f'change refused on {site}',
                          f'Thread {st["id"]} ({st["sender"]}): r2 changed files that are run on the host, '
                          f'change cancelled:\n' + '\n'.join(shown(f) for f in reserved))
        return (f"Refused by the script: these files, which are run on the host, are reserved for {OWNER}: "
                + ', '.join(shown(f) for f in reserved)
                + f". The whole change was removed from the preprod and {OWNER} has been alerted. "
                "Explain it to the person (reply), or redo the request without touching these files.")
    code = code_changes(files)
    work = st['work']
    if new and st['pictures']:
        st['pictures']['commit'] = head(site)
        if work.get('looks', 0) < LOOKS and work['rounds'] < CONF['limits'].get('rounds_per_turn', 5) - 1:
            work['looks'], work['proposal'] = work.get('looks', 0) + 1, answer
            if st['offer'] and st['offer']['what'].get('commit') != head(site):
                st['offer'] = None           # the preview address does not show it any more: it is not recalled
            return to_look_at(st)
    domains = new_domains(site)
    if domains and person(st['sender'])['role'] != 'admin':
        frame.alert_admin(f'new domains on {site}', f'Thread {st["id"]} ({st["sender"]}): {", ".join(domains)}')
    if code:
        log('code touched', st['id'], ', '.join(code))
    files_sent = attached_pictures(st, pages, answer.get('pictures'))
    whole = whole_change(st, code)
    if sent := 0 < len(whole) <= MAX_CHANGE:
        files_sent.append(f'{THREADS}/{st["id"]}/{WHOLE_CHANGE}')
        with open(files_sent[-1], 'wb') as f:
            f.write(whole)
    frame.send_offer(st, 'publish', {'commit': head(site), 'pages': show, 'code_files': code},
                     answer['message'], files_sent,
                     summary=answer.get('summary'), files=files, domains=domains,
                     whole='attached' if sent else 'too long' if whole else '')      # what the mail says of it
    return None


def attached_pictures(st, pages, chosen):
    """The pictures that Claude has chosen to show the change, or the first one of these pages."""
    taken, chosen = (st['pictures'] or {}).get('names', []), chosen if isinstance(chosen, list) else []
    names = [n for n, _ in taken if n in chosen] or [n for n, page in taken if page in pages][:1]
    return [f'{pictures_dir(st)}/{name}' for name in names[:4]]


def rescue(st):
    """Claude could not finish its look at a preview that is ready: it leaves as it was proposed, unless something has
    changed since: another mail of the person, or a correction, even one that could not be taken back. Returns whether
    it did."""
    work, seen = st['work'], st.get('pictures') or {}
    answer = work.pop('proposal', None)
    if not answer or work.get('lent') or work.get('not_taken') \
            or any(mail['mid'] not in work['had_answer'] for mail in turn_mails(st)):
        return False
    if dirty(st['site']) or seen.get('commit') != head(st['site']):
        return False
    return propose(st, answer) is None


def session(st):
    """Claude on a copy of the site: back takes what it writes there. Its own session stays in the zone."""
    site, name = st['site'], work_volume(st)
    repo = CONF['sites'][site]['repo']
    if containers.docker('volume', 'rm', '-f', name, command=zone(st).docker).returncode:
        raise Transient(f'the volume of the work of thread {st["id"]} is still in use')
    lend(site, name, ('view', write_view(st)), ('memory', memory_dir(st)),
         ('attachments', f'{THREADS}/{st["id"]}/attachments'))
    st['work'].update(lent=head(site), not_taken=None)
    save_thread(st)                           # before it starts: after a crash, its work is known to be there
    return containers.Session(
        CONF['claude']['image'],
        ['-e', 'CLAUDE_CONFIG_DIR=/claude', *tree_mounts(site, name), '-v', f'{containers.volume(st)}:/claude',
         *containers.part(name, 'memory', f'/claude/projects/{repo.replace("/", "-")}/memory'),
         *containers.part(name, 'attachments', '/attachments', 'readonly'),
         *containers.part(name, 'view', '/r2', 'readonly')],
        ['--max-turns', str(CONF['claude']['max_turns'])],
        CONF['claude']['timeout_seconds'], role_prompt(site, person(st['sender'])['role']))


def done(st):
    if st['work'].get('lent'):                # never taken back: the only copy stays (give_up tells the admin)
        return
    containers.discard(zone(st).docker, 'volume', 'rm', '-f', work_volume(st))


def attach(st):
    """Files that arrive while Claude works join those of its copy."""
    folder = f'{THREADS}/{st["id"]}/attachments'
    if (st['work'] or {}).get('lent') and os.listdir(folder):
        try:
            with containers.pack([('attachments', folder)]) as data:
                files(work_volume(st), 'tar -x --no-same-owner', data)
        except Transient as e:
            raise Deferred(f'offline zone: {e}') from e


def answer(st, out):
    """Claude has chosen an action: the script checks that it is allowed and applies it. Returns why it is not, to be
    told to Claude, or None."""
    answer = parse_json_block(out['result'], 'action')
    if not answer or answer.get('action') not in ACTIONS or not isinstance(answer.get('message', ''), str):
        log('claude', st['id'], 'no valid decision')
        return '[r2] Your final answer is not the JSON object of a decision. Send it, with no text around it.'
    answer.setdefault('message', '')
    st['work'].pop('proposal', None)          # this decision replaces it
    action, m = answer['action'], last_mail(st)
    log('claude', st['id'], 'action', action, f'{out.get("num_turns")} turns')
    journal(st, 'claude', action=action, summary=answer.get('summary'), turns=out.get('num_turns'))
    st['lang'] = (answer.get('lang') or st.get('lang') or LANG)[:2]
    refusal, not_taken = None, st['work'].get('not_taken')
    if not_taken and action != 'propose':
        event(st, f'At the end of your last turn, {not_taken}.')
    if action == 'propose' and not_taken:
        refusal = f'{not_taken}. Look at the preprod again before you propose it.'
    elif action in ('publish', 'cancel') and m is None:
        refusal = "this turn does not come from a mail from the person: only reply and propose are allowed."
    elif action == 'suggest':
        refusal = frame.suggest(st, answer.get('brief'), answer['message'])
    elif action == 'publish':
        ok, refusal = frame.approved(st, m, asked_by_session=True)
        if ok:                                # both are for when it is live: see check_promotion
            later = bool(answer.get('forget_memory') and answer.get('show_memory'))       # erased once shown
            st['offer']['approved'].update(
                message=frame.with_memory(st, answer).strip(), then=what_is_left(answer),
                forget_memory=later, notes=frame.notes_about(st['sender']) if later else '')
            if not later:
                frame.forget(st, answer)
            frame.apply_offer(st)
    elif action == 'cancel':
        release(st, 'cancellation requested')
        frame.say_answer(st, answer)
    elif action == 'propose':
        refusal = propose(st, answer)
        if isinstance(refusal, ToLookAt):
            log('claude', st['id'], 'is shown its preview')
            return refusal
    else:
        frame.say_answer(st, answer)
    if refusal:
        log('frame', st['id'], action, 'refused:', refusal[:160].replace('\n', ' '))
        journal(st, 'frame', action=action, refused=refusal[:600])
        return f'[r2] Action "{action}" not applied. {refusal}\n\nSend the JSON of your new decision.'
    frame.extras(st, answer, m)
    return None


def erase(st):
    """Retention: the pictures of a preview show the site as it was, not what an analysis needs."""
    shutil.rmtree(pictures_dir(st), ignore_errors=True)


def settle(st):
    """Where the thread stands after a turn, and whether it holds the preprod of the site."""
    if st['status'] not in ('publishing', 'closed'):
        st['status'] = 'validation' if st['offer'] else 'idle'
        hold(st, bool(is_preview(st['offer']) or ahead(st['site']) or dirty(st['site'])))


def path_errors(name, s):
    """What is wrong with the paths of a site, as r2-promote requires them (the same rules are in r2promote.py, which
    the owner runs without this file). A path is given in its plain form, as the checks on a commit compare it, and
    inside the repository. What a production build writes is in no entry of the repository's root that the host runs,
    and no such path is inside another (docs/adr/0026)."""
    top = lambda p: os.path.normpath(p).split(os.sep)[0]                                            # noqa: E731
    plain = lambda p: p.rstrip('/') == os.path.normpath(p) and top(p) not in ('', '.', '..')        # noqa: E731
    within = lambda p, q: (p.rstrip('/') + '/').startswith(q.rstrip('/') + '/')                     # noqa: E731
    host = [(k, p) for k in ('host_executed', 'shared_paths') for p in s.get(k, [])]
    folder, name_out = os.path.split(s.get('output_dir', 'public').rstrip('/'))
    writes = [*(('output_dir', os.path.join(folder, n)) for n in (name_out, f'.{name_out}-new', f'.{name_out}-old')),
              *(('build_scratch', p) for p in s.get('build_scratch', [])),
              *([('build_lock', s['build_lock'])] if s.get('build_lock') else [])]
    errors = [f'sites.{name}.{k}: {p}: a path inside the repository, in its plain form (deploy/, not ./deploy/)'
              for k, p in host + writes if not plain(p)]
    if errors:
        return errors
    tops = {'.git', *(top(p) for _, p in host)}
    return [f'sites.{name}.{k}: {p}: a build writes it, in an entry of the root that the host runs'
            for k, p in writes if top(p) in tops] \
        + [f'sites.{name}.{k}: {p}: inside {q}, or the reverse: what a build writes is kept apart'
           for n, (k, p) in enumerate(writes) for _, q in writes[n + 1:] if within(p, q) or within(q, p)]


def errors(conf):
    errors = [] if conf.get('content_paths') else ['content_paths missing']
    for name, s in (conf.get('sites') or {}).items():
        errors += [f'sites.{name}.{k} missing' for k in ('repo', 'preview', 'production', 'preview_key_file', 'build')
                   if not s.get(k)]
        if not isinstance(s.get('build') or [], list):
            errors.append(f'sites.{name}.build: a list (command and arguments)')
        if not isinstance(s.get('description') or '', str):
            errors.append(f'sites.{name}.description: a line of text')
        beside = s.get('served_beside') or {}
        if not isinstance(beside, dict) or not all(
                re.fullmatch(r'(/[\w.-]+)+/?', str(a)) and re.fullmatch(r'[\w-][\w.-]*(/[\w-][\w.-]*)*/?', str(f))
                for a, f in beside.items()):
            errors.append(f'sites.{name}.served_beside: address: folder inside the repository (/photos: files/photos)')
        errors += [f'sites.{name}.rebuild_after: unknown site {o}' for o in s.get('rebuild_after', [])
                   if o not in conf['sites']]
        errors += path_errors(name, s)
    return errors + pictures.errors(conf)


# --------------------------------------------------------------------------- a mail about a site

PATIENCE = 600                        # seconds that a mail waits for a site before anybody is told


def wanted(st, m):
    """The site that this thread holds is needed by the mail of somebody else (docs/adr/0046). Whoever waits is told;
    whoever holds it too, when r2 waits for their answer: without one, the site is given back (expire_threads)."""
    if os.path.getmtime(m.path) > time.time() - PATIENCE:
        return
    if not still_wanted(st):
        st['wanted'] = {'mails': [], 'since': None}
    site, asked, name = CONF['sites'][st['site']]['production'], st['wanted'], os.path.basename(m.path)
    try:                                      # a mail that does not leave must not lose the one that waits
        if name not in asked['mails']:
            asked['mails'].append(name)       # first: told twice is worse than not told
            save_thread(st)
            frame.notice(m.sender, m.msg, m.mid, 'site_taken', site=site)
        if st['work'] or st['status'] == 'publishing':
            return
        if admin_decides(st):
            frame.alert_admin(f'site awaited ({st["site"]})',
                              f'Somebody else needs {site}, which is held until you approve, or not, the change of '
                              f'{st["sender"]} (thread {st["id"]}): answer its preview, which you have in copy.',
                              key=f'wanted-{st["id"]}')
            return
        if asked['since']:
            return
        frame.announce(st, *frame.words_kept(st, 'site_wanted', site=site, hours=wanted_hours()))
        st.pop('words')
        asked['since'] = now()                # their time runs only once they have been asked
        save_thread(st)
    except Exception as e:
        log('not told that the site is wanted', st['id'], type(e).__name__, e)


def still_wanted(st):
    """A mail that needs the site of this thread still waits."""
    return any(os.path.exists(f'{INBOX}/{name}') for name in (st.get('wanted') or {}).get('mails', []))


def admin_decides(st):
    """What awaits is the word of the admin, on the change of somebody else."""
    offer = frame.open_offer(st)
    return bool(offer and st['sender'] != ADMIN and admin_only(st, offer))


def wanted_hours():
    return CONF['limits'].get('wanted_site_hours', 48)


def too_long_wanted(st):
    """Somebody else has needed the site for long enough, since r2 said so and since the last mail of who holds it, one
    that r2 could not deal with yet included."""
    since = (st.get('wanted') or {}).get('since')
    if not since or not still_wanted(st) or admin_decides(st):
        return False
    last = max([since, *(x['at'] for x in st['messages'] if x['dir'] == 'in')])
    return (datetime.datetime.now() - datetime.datetime.fromisoformat(last) > datetime.timedelta(hours=wanted_hours())
            and not any(frame.answers_thread(name, st) for name in os.listdir(INBOX)))


def mail(st, m, site, first_text):
    """A mail about a site: it joins the thread that holds the preprod, or waits for it. Returns the thread, and what
    to tell Claude."""
    admin_in_owner_thread = bool(st and st['sender'] != m.sender)      # checked by handle: only to approve code
    if st and st['work']:                     # Claude is at work in this thread: the mail reaches it as it is
        frame.join(st, m)
        return st, body(st, m, first_text, admin_in_owner_thread)
    if st is None or not st.get('holding'):
        busy = holder(site, exclude=st['id'] if st else None)
        # Their own pending request on this site is in another thread: same preprod, the mail joins it. (An answer to
        # a question of r2's front waits instead: what it completes is in its own thread.)
        if busy and busy['sender'] == m.sender and not admin_in_owner_thread and first_text is None:
            if frame.answering_offer(busy):   # its outcome first: joined now, this mail would hide that answer
                raise Deferred(f'an answer to the offer of thread {busy["id"]} is being dealt with')
            return mail(busy, m, site, None)
        elif busy:
            if busy['sender'] != m.sender:
                wanted(busy, m)
            raise Deferred(f'site {site} held by thread {busy["id"]}')
    if st is None:
        st = frame.open_thread(m, SITE, site)
    elif st['power'] is None:
        st.update(power=SITE, site=site, status='new')
    if st['status'] == 'publishing':          # the result arrives within a minute: this mail will be read right after
        raise Deferred(f'publication in progress in thread {st["id"]}')

    frame.join(st, m)
    log('thread', st['id'], site, st['status'], m.sender)
    prepare(st)
    save_thread(st)
    return st, body(st, m, first_text, admin_in_owner_thread)


def body(st, m, first_text, admin_in_owner_thread):
    if admin_in_owner_thread and (st.get('session') or st['work']):
        return (f"New mail from {OWNER} (the administrator, copied on this conversation because code awaits their "
                f"approval); your reply is addressed to the owner, {OWNER} stays copied.\n---\n{m.text}\n---")
    return frame.mail_body(st, f'{m.sender} (role: {m.role}), site {st["site"]}', '/attachments', first_text or m.text,
                           whole=bool(first_text))


# --------------------------------------------------------------------------- publications, sites given back

def failure_cause(st, error):
    """Cause told to Claude: complete for the admin, summarized for the others (the build output may contain
    details about the host)."""
    if person(st['sender'])['role'] == 'admin':
        return (error or '')[-1500:]
    if 'production has changed' in (error or ''):
        return 'the site in production was changed in the meantime'
    return f'technical incident on the host side (details sent to {OWNER})'


def check_promotions():
    frame.check_requests(SITE, check_promotion)


def check_promotion(st):
    offer = st['offer']
    name, commit = request_name(st), offer['what']['commit']
    res = load_json(f'{QDONE}/{name}.json', None)
    if res is None:
        wait = load_json(f'{QDONE}/{name}.wait.json', None)
        if wait:
            frame.alert_admin(f'publication waiting ({st["site"]})',
                              f'Thread {st["id"]}: {wait.get("reason")}\nr2-promote retries every minute.',
                              key=f'wait-{name}', every_hours=6)
        return
    if res.get('ok') and res.get('commit') != commit:
        res = {'ok': False, 'error': f"result of another publication ({res.get('commit')}), "
                                     f"expected {commit}"}
    st.setdefault('results', []).append({'at': now(), 'ok': bool(res.get('ok')), 'commit': commit,
                                         'cause': None if res.get('ok') else failure_cause(st, res.get('error'))})
    message, then = (offer['approved'].get(k) or '' for k in ('message', 'then'))
    kept_notes = ' Their notes were neither shown nor erased.' if offer['approved'].get('forget_memory') else ''
    if res.get('ok'):
        with_admin, asked = admin_only(st, offer), offer['approved']
        text, plain = live_mail(st, offer, message), live_mail(st, offer, '')
        frame.close_offer(st, ok=True)
        sent, waiting = frame.announce(st, text, plain, cc_admin=with_admin), st.get('wanted')
        if sent:
            frame.forget(st, asked, asked.get('notes') or '')
        st['status'] = 'done'
        hold(st, False)
        event(st, f'Publication succeeded ({commit[:8]}): the change is live.' + told_after(message, then, sent)
              + ('' if sent else kept_notes))
        if then or message and not sent:
            st['turn_due'] = ("[r2] This turn is not triggered by a mail: your change is live. Do now what is left to "
                              "do (above), then send your correspondent the preview (propose) or your answer (reply).")
            if waiting:                       # already told; who holds the site is not, about what comes next
                st['wanted'] = {**waiting, 'since': None}
        log('published', st['id'], res.get('commit'))
        save_thread(st)
        if res.get('warnings'):
            frame.alert_admin(f'published, with warnings ({st["site"]})',
                              f'Thread {st["id"]}: the change is live, but:\n\n' + '\n'.join(map(str, res['warnings'])))
        return
    # Failure: the approved change stays in preprod and the thread stays open (never an orphan approved commit).
    log('publication failed', st['id'], (res.get('error') or '')[:200].replace('\n', ' '))
    frame.alert_admin(f'publication failed ({st["site"]})', f'Thread {st["id"]}:\n\n{res.get("error")}')
    frame.close_offer(st, ok=False)
    st['status'] = 'validation'
    event(st, f"The publication of {commit[:8]} failed. Cause: {failure_cause(st, res.get('error'))}. "
              f"{OWNER} received the alert with the details. The live site is unchanged; the change stays in "
              "preprod." + told_after(message, then, sent=False)
              + kept_notes)
    st['turn_due'] = ("[r2] This turn is not triggered by a mail but by the event above. Inform your "
                      "correspondent (action reply), or send a new preview if the state of the preprod requires it "
                      "(action propose). If the pending preview is still valid (see /r2/state.json), a simple "
                      "reply from them to this thread will make it possible to publish again.")
    save_thread(st)


def live_mail(st, offer, message):
    """What the person reads once their change is live: Claude's words, and the links under them."""
    production = CONF['sites'][st['site']]['production']
    links = '\n'.join(production + page_path(x) for x in (offer['what']['pages'] or ['/']))
    if not message:
        return tr(TEMPLATES['published'], st['lang']).format(links=links)
    return f"{message}\n\n{tr(TEMPLATES['live'], st['lang'])}\n{links}"


def expire_threads():
    """A thread that holds the preprod with no news for too long gives it back (the work is set aside)."""
    limit = datetime.timedelta(days=CONF['limits']['thread_expiry_days'])
    frame.each_thread(expire, lambda st: st.get('holding') and not st['work'] and st['status'] != 'publishing' and
                      (datetime.datetime.now() - datetime.datetime.fromisoformat(st['updated']) > limit
                       or too_long_wanted(st)))


def expire(st):
    log('thread expired', st['id'])
    if too_long_wanted(st) and not st['wanted'].get('aside'):
        words = frame.words_kept(st, 'set_aside', site=CONF['sites'][st['site']]['production'])
        st['offer'] = None                    # no longer to be approved: the mail does not recall it
        frame.announce(st, *words)
        st.pop('words')
        st['wanted']['aside'] = True          # told: only the rest is left to do, should it fail
        save_thread(st)
    release(st, 'thread without reply, expired')
    st['status'] = 'closed'
    save_thread(st)


def before_mails():
    containers.ensure_relay_offline()
    mend_clones()
    check_promotions()


def after_mails():
    check_promotions()
    expire_threads()
