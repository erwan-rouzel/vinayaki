"""General powers (docs/adr/0052): a request and files go in, an answer and files come out. One code for all of them;
each has a zone, and skills that extend it.

Nothing of the server is mounted in its container: only the volume of the thread, and the skills. Claude chooses its
tools and approach; the only effect is a reply to the correspondent, written by Claude, with the files it saved, and
what a power may add of its own (own).
"""
import contextlib
import datetime
import json
import os
import re
import shutil
import tarfile

import containers
import frame
import mail_in
from base import (
    CONF, MODEL_NAME, SKILLS, THREADS, Deferred, Transient, is_model, log, person, prompt, shown, skill_text, tr)
from threads import journal, quoted, save_thread, tell_later

# Skills of Claude Code itself (code review, dashboards, its own settings…) have nothing to do here: they are turned
# off, so that the container offers only r2's skills. Checked on Claude Code 2.1.330.
BUILTIN_PLUGINS = ('cc-plugin-agents-md', 'cc-plugin-privacy', 'cc-plugin-plugin-authoring')
NO_BUNDLED = ['-e', 'CLAUDE_CODE_DISABLE_BUNDLED_SKILLS=1', '-e', 'DISABLE_DOCTOR_COMMAND=1']
PLUGINS = '/plugins'                  # in the container: the skills of the power, read-only
MAX_FILES, MAX_FILE_MB, MAX_FILES_MB = 10, 10, 20
# Types that may be attached: documents and pictures that open as such, nothing that runs or renders active content
# (html, svg, scripts, office files with macros...) on the reader's machine.
ATTACHABLE = ('.pdf', '.png', '.jpg', '.jpeg', '.csv', '.txt', '.md')
PARTIAL = {
    'fr': "---\n(Ce travail a été arrêté avant la fin : la réponse ci-dessus peut être incomplète. "
          "Une réponse à ce mail suffit pour que je le reprenne.)",
    'en': "---\n(This work was stopped before its end: the answer above may be incomplete. Reply to this mail "
          "and I will take it up again.)",
}


def skill_errors(names):
    """What is wrong with the SKILL.md of these skills, read for every mail: one that cannot be would stop them all."""
    errors = []
    for name in sorted(names, key=str):
        try:
            written = not os.path.isfile(f'{SKILLS}/{name}/SKILL.md') or len(skill_text(name).splitlines()) == 1
        except Exception:
            written = False
        if not written:
            errors.append(f'agent/skills/{name}/SKILL.md: a header with a description of one line (in quotes if it '
                          'holds ": ")')
    return errors


class General:
    """One of them. Its name is that of its section of the configuration (image, roles, model, skills…), of its
    instructions (prompts/<name>.md after prompts/general.md, prompts/powers/<name>.md) and of its folder in the
    container."""
    # A kind of effect that an answer may propose, in a file <own>.json. The power then has proposal(st, path), which
    # returns (the effect, ''), ('', why it is refused, for the mail), or ('', '').
    own = None

    def __init__(self, name, zone, wanted):
        self.name, self.zone, self.wanted = name, zone, wanted      # wanted: what to ask of it, for r2's front
        self.folder = f'/{name}'
        # What a session proposes with its answer, in files that are not sent.
        self.proposals = ['request.md', *([f'{self.own}.json'] if self.own else [])]

    # --- what a power may have of its own

    def about(self):
        return prompt(f'powers/{self.name}')

    def skills(self, more=()):
        """The skills in force: those of the configuration, and more that a power has for reasons of its own."""
        names = {*more, *(CONF[self.name].get('skills') or [])}
        return [name for name in sorted(names) if os.path.isfile(f'{SKILLS}/{name}/SKILL.md')]

    def tools(self):
        """The MCP servers of a session."""
        return {'browser': {'command': 'playwright-mcp', 'args': [
            '--headless', '--isolated', '--sandbox', '--executable-path', '/usr/bin/chromium',
            '--output-dir', f'{self.folder}/work', '--caps', 'pdf']}}

    def news(self, st, m):
        """What the script tells the session before a mail, established or done by code."""
        return ''

    # --- the same for all

    def enabled(self, conf):
        return conf.get(self.name) is not None

    def routes(self, sender):
        if person(sender)['role'] not in CONF[self.name].get('roles', ['admin']):
            return {}
        return {self.name: (None, f': {self.wanted}')}

    def errors(self, conf):
        mine, name = conf[self.name], self.name
        if not isinstance(mine, dict) or not mine.get('image'):
            return [f'{name}.image missing']
        errors, skills = [], mine.get('skills') or []
        if not set(mine.get('roles', ['admin'])) <= {'admin', 'owner'}:
            errors.append(f'{name}.roles: admin and/or owner')
        if not is_model(mine.get('model')):
            errors.append(f'{name}.model: {MODEL_NAME}')
        errors += [f'{name}.skills: bad name {x!r}' for x in skills
                   if not re.match(r'^[a-z][a-z0-9_-]{0,30}$', str(x))]
        return errors + skill_errors(set(skills))

    def command(self, st, script, data=None, to=None):
        containers.in_volume(containers.zones()[self.zone], CONF[self.name]['image'], containers.volume(st),
                             f'cd /v && {script}', data, to)

    def mail(self, st, m, _target, first_text):
        """A mail for this power. Returns the thread, and what to tell Claude."""
        if st is None:
            st = frame.open_thread(m, self.name)
        st.update(power=self.name, status='idle')
        frame.join(st, m)
        facts = f'today is {datetime.date.today().isoformat()}. {self.news(st, m)}'.strip()
        text = f'[Facts from the script, not from the person: {facts}]\n\n{first_text or m.text}'
        who = person(st['sender'])
        origin = f"{who.get('name', st['sender'])} (role: {who['role']})"
        if st.get('leftovers') and not st['work']:
            with contextlib.suppress(Transient):
                self.command(st, f'rm -f {" ".join(self.proposals)}')
                st.pop('leftovers')
        self.attach(st)
        return st, frame.mail_body(st, origin, '/attachments', text, whole=bool(first_text))

    def attach(self, st):
        """Files have arrived. When the zone does not answer, this mail waits and the others go on."""
        try:
            self.give_files(st)
        except Transient as e:
            raise Deferred(f'{self.zone} zone: {e}') from e

    def give_files(self, st):
        """Puts where the session sees them the files of the thread that it has not been given yet, wherever they come
        from; at first, makes its folders."""
        folder, given = f'{THREADS}/{st["id"]}/attachments', st.get('given')
        names = sorted({*os.listdir(folder)} - {*(given or [])})
        if given is not None and not names:
            return
        with containers.pack([(name, f'{folder}/{name}') for name in names]) as data:
            self.command(st, 'mkdir -p claude out attachments work && tar -x -C attachments --no-same-owner && '
                             f'chown -R {containers.BROWSER_UID} .', data)
        st['given'] = [*(given or []), *names]

    def skill_mounts(self):
        """Docker mounts that give the container its skills, read-only, as one plugin (r2) loaded with
        --plugin-dir. Claude reads a skill only when it judges it useful."""
        plugin = f'{PLUGINS}/r2'
        return ['-v', f'{SKILLS}/.claude-plugin:{plugin}/.claude-plugin:ro',
                *(a for name in self.skills() for a in ('-v', f'{SKILLS}/{name}:{plugin}/skills/{name}:ro'))]

    def session(self, st):
        """Claude in a container of its zone: a browser, a shell, its skills; nothing of the server."""
        conf, folder, volume = CONF[self.name], self.folder, containers.volume(st)
        self.give_files(st)                   # those that came without a mail
        return containers.Session(
            conf['image'],
            ['--shm-size', '1g', *containers.BROWSER,
             *NO_BUNDLED, '-e', f'CLAUDE_CONFIG_DIR={folder}/claude', '-v', f'{volume}:{folder}',
             *containers.part(volume, 'attachments', '/attachments', 'readonly'), *self.skill_mounts(),
             '-w', f'{folder}/work'],
            ['--plugin-dir', PLUGINS, '--max-turns', str(conf.get('max_turns', 400)),
             '--mcp-config', json.dumps({'mcpServers': self.tools()}), '--strict-mcp-config',
             '--settings', json.dumps({'enabledPlugins': {f'{p}@builtin': False for p in BUILTIN_PLUGINS}})],
            conf.get('timeout_seconds', 7200),
            prompt('general', folder=folder, max_files=MAX_FILES, max_mb=MAX_FILE_MB) + '\n' + prompt(self.name),
            conf.get('model'))

    def take_files(self, st):
        """Takes the files Claude saved in its folder out/ to a folder of r2's, and returns those that can be attached.
        They come as a stream written by the zone: only plain files at its top are taken, under their own name, within
        limits."""
        n = st['work'].setdefault('results', sum(x['dir'] == 'out' for x in st['messages']))   # a folder for each turn
        dest = f'{THREADS}/{st["id"]}/results/{n}'
        save_thread(st)
        os.makedirs(dest, mode=0o700, exist_ok=True)
        stream = containers.scratch()
        self.command(st, f'{{ for f in {" ".join(self.proposals)}; do mv -f $f out/.$f 2>/dev/null; done; '
                         'tar -c -C out . | '
                         f'head -c {4 * MAX_FILES_MB << 20}; find out -mindepth 1 -delete; }}', to=stream)
        names, total, skipped = set(), 0, []
        with contextlib.suppress(tarfile.ReadError), stream, tarfile.open(fileobj=stream, mode='r|') as tar:
            for member in tar:
                name = member.name.removeprefix('./')
                if not member.isreg() or '/' in name or name in ('', '.', '..'):
                    continue
                proposal = name.removeprefix('.') in self.proposals and name.startswith('.')
                if member.size > MAX_FILE_MB << 20 or not proposal and (
                        os.path.splitext(name)[1].lower() not in ATTACHABLE or len(names) >= MAX_FILES
                        or total + member.size > MAX_FILES_MB << 20):
                    skipped.append(name)
                    continue
                if not proposal:
                    name = mail_in.file_name(name, 'file')
                    while name in names:
                        name = f'_{name}'
                    names.add(name)
                    total += member.size
                with open(f'{dest}/{name}', 'wb') as f:
                    f.write(tar.extractfile(member).read())
        # Those of the folder: after a crash the same answer is read again, and the zone has nothing left to give.
        return sorted(f'{dest}/{x}' for x in os.listdir(dest) if not x.startswith('.')), skipped, dest

    def answer(self, st, out):
        """Claude's answer is the mail; the files it has saved are attached, and what it proposes is offered."""
        result = out['result'].strip()
        if out['partial']:
            result += '\n\n' + tr(PARTIAL, st['lang'])
        files, skipped, dest = self.take_files(st)
        skipped = st['work']['skipped'] = st['work'].get('skipped') or skipped
        if skipped:
            note = {'fr': "Fichiers non joints (trop nombreux, trop lourds ou d'un type non admis)",
                    'en': 'Files not attached (too many, too large or of a type not allowed)'}
            skipped = [shown(name)[:100] for name in skipped[:20]] + ['…'] * (len(skipped) > 20)
            result += f"\n\n({tr(note, st['lang'])} : {', '.join(skipped)})"
        proposed, refused = self.proposal(st, f'{dest}/.{self.own}.json') if self.own else ('', '')
        result += f'\n\n{refused}' if refused else ''
        request, why = f'{dest}/.request.md', None
        if os.path.exists(request):
            with open(request, errors='replace') as f:
                why = (f'a {self.own} and a request cannot await their agreement at once: keep one.' if proposed else
                       frame.suggest(st, f.read(), result, files))
            if why:
                for name in self.proposals:   # they are written again, or not
                    with contextlib.suppress(FileNotFoundError):
                        os.remove(f'{dest}/.{name}')
                return (f'[r2] Your request was not offered: {why}\n\nWrite your answer again, and the file if it is '
                        'still of use.')
        elif proposed:
            frame.send_offer(st, self.own, proposed, result, attachments=files)
        else:
            frame.reply(st, result, attachments=files, by_session=True)
        if skipped:
            tell_later(st, 'Files of your last answer that were not attached (too many, too large or of a type not '
                           f'allowed), as your correspondent was told:\n{quoted(", ".join(skipped))}')
        if refused:
            tell_later(st, f'The script added to your last answer, about the {self.own} you proposed:\n'
                           f'{quoted(refused)}')
        log(f'{self.name} answered', st['id'], f'{out.get("num_turns")} turns', f'{len(files)} file(s)')
        journal(st, 'claude', action='reply', turns=out.get('num_turns'), files=[os.path.basename(f) for f in files])

    def rescue(self, st):
        """Its turn ended without an answer: what it made or asked for must not be taken for a part of the next one."""
        st['leftovers'] = 'given' in st
        if 'results' in st['work'] and not st['work'].get('sent'):
            shutil.rmtree(f'{THREADS}/{st["id"]}/results/{st["work"]["results"]}', ignore_errors=True)

    def erase(self, st):
        """Retention: the files that it sent, and what its container has left."""
        shutil.rmtree(f'{THREADS}/{st["id"]}/results', ignore_errors=True)
        if st.get('given'):                   # saved even if the zone does not answer: a new file may take its name
            st['given'] = []
            save_thread(st, touch=False)
        self.command(st, 'for d in attachments work out; do [ ! -d $d ] || find $d -mindepth 1 -delete; done')
