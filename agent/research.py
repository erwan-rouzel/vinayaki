"""Web research, the general power of the online zone (docs/adr/0007, 0052).

Its network and way out: the online zone (docs/adr/0016), where only the relay (Claude) and the gateway (the web, the
declared APIs) are reachable; the gateway refuses the server and every private address and holds the API keys. What it
shares with the other general powers is in general.py; here are the gateway, the web APIs and the watches.
"""
import json
import re

import containers
import watches
from base import CONF, GATEWAY_CODE, NAME_RE, RESEARCH, run, secret, usable_apis
from general import General, skill_errors
from threads import save_thread

GATEWAY, RELAY_WEB = 'r2-gateway', 'r2-relay-web'     # the latter is the only relay that lets a web search through


def server_addresses():
    """The server's own public addresses."""
    return re.findall(r'\binet6? ([0-9a-f.:]+)/', run(['ip', '-o', 'addr', 'show', 'scope', 'global']).stdout)


def server_networks():
    """What the gateway refuses even though it is public: the server's own addresses, plus the config's."""
    own = [a + ('/128' if ':' in a else '/32') for a in server_addresses()]
    return sorted(set(own + list(CONF['research'].get('deny_networks', []))))


def ensure_gateway():
    """What the online zone reaches through its sockets: the gateway, and a relay to Claude of its own."""
    declared, keys = gateway_apis()
    containers.ensure_service('gateway', GATEWAY, keys,
                              {'GW_APIS': json.dumps(declared), 'GW_DENY': ','.join(server_networks())},
                              at=(containers.door('online'), 'gateway.sock'), keeps=GATEWAY,
                              memory='512m')          # it holds whole pictures: AT_ONCE in gateway.py
    containers.ensure_relay(RELAY_WEB, 'web_search_', at=(containers.door('online'), 'relay.sock'))


def gateway_apis():
    """The web APIs of the config as the gateway declares them, and their keys as environment variables (passed by
    name, so that they appear on no command line). An API whose key file is missing is declared without a key."""
    declared = {}
    for name, api in (CONF['research'].get('apis') or {}).items():
        declared[name] = {k: api[k] for k in ('upstream', 'paths', 'methods', 'key_in', 'key_prefix', 'daily_calls',
                                              *GATEWAY_CODE.API_LIMITS) if k in api}
    return declared, {f'GW_KEY_{name.upper()}': secret(api['key_file']) for name, api in usable_apis().items()}


class Research(General):
    own = 'watch'
    proposal = staticmethod(watches.proposal)

    def about(self):
        text = super().about()
        if CONF['research'].get('watches'):
            minutes, days, most = watches.limits()
            text += f'- A watch runs at most every {minutes} minutes, for {days} days at most, {most} at a time.\n'
        return text

    def skills(self):
        """Those of the web APIs that have a key too, and the watches when they are on."""
        return super().skills({*usable_apis(), *(['watch'] if CONF['research'].get('watches') else [])})

    def tools(self):
        """The browser goes through the gateway, and so do the official connectors of sites (remote MCP servers without
        account)."""
        tools = super().tools()
        tools['browser']['args'] += ['--proxy-server', containers.GATEWAY_URL]
        return tools | {name: {'type': 'http', 'url': url}
                        for name, url in (CONF['research'].get('connectors') or {}).items()}

    def news(self, st, m):
        """The watches of the thread, and those that this mail has stopped."""
        if (st.get('watched') or {}).get('mid') != m.mid:      # once per mail, however long it waits
            st['watched'] = {'mid': m.mid, 'facts': watches.stopped(st, m)}
            save_thread(st)
        return (st['watched']['facts'] + watches.summary(st)).strip()

    def errors(self, conf):
        errors, research = super().errors(conf), conf['research']
        if not isinstance(research, dict):
            return errors
        if 'owner' in research.get('roles', []) and conf['claude'].get('others'):
            errors.append('research.roles: admin only with claude.others: the online zone has the credential of the '
                          'admin alone')
        for name, api in (research.get('apis') or {}).items():
            if not NAME_RE.match(str(name)) or not isinstance(api, dict):
                errors.append(f'research.apis: bad name {name!r}')
            elif not (str(api.get('upstream', '')).startswith('https://') and GATEWAY_CODE.are_paths(api.get('paths'))):
                errors.append(f'research.apis.{name}: upstream (https://) and paths (a list: [/search]) needed')
            elif not api.get('key_file'):
                errors.append(f'research.apis.{name}: key_file needed')
            elif set(map(str.upper, api.get('methods', ['GET']))) - {'GET', 'POST'}:
                errors.append(f'research.apis.{name}: methods GET and/or POST')
            elif not isinstance(api.get('paid', False), bool):
                errors.append(f'research.apis.{name}: paid is true or false')
            elif not GATEWAY_CODE.limits_of(api):
                errors.append(f'research.apis.{name}: ' + ', '.join(
                    f'{k} up to {most}' for k, (_, most) in GATEWAY_CODE.API_LIMITS.items()) + ' (whole numbers)')
            else:
                try:                      # the gateway's own reading of the declaration (key_in…)
                    GATEWAY_CODE.load_apis({'GW_APIS': json.dumps({name: api})})
                except SystemExit:
                    errors.append(f'research.apis.{name}: key_in is query:<name> or header:<Name>')
        w = research.get('watches')
        if w is not None and not (isinstance(w, dict) and all(isinstance(w.get(k, 1), int) and w.get(k, 1) > 0
                                                            for k in ('min_minutes', 'max_days', 'max_active'))):
            errors.append('research.watches: min_minutes, max_days, max_active (whole numbers)')
        for name, url in (research.get('connectors') or {}).items():
            if not NAME_RE.match(str(name)) or not str(url).startswith('https://'):
                errors.append(f'research.connectors.{name}: a name and an https:// address')
        if 'watch' in (research.get('skills') or []):
            errors.append('research.skills: watch comes with research.watches')
        return errors + skill_errors({*(research.get('apis') or {}), 'watch'})


WEB = Research(RESEARCH, 'online', 'something to find, compare, check or explain using the web (a question, a '
               'purchase, a trip, an availability, a price...), or to make with one of its skills')


def after_mails():
    """After the mails, so that a slow source never delays them."""
    if CONF['research'].get('watches'):
        watches.check_watches(may_ask=WEB.routes)
