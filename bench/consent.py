#!/usr/bin/python3
"""The judge of agreements with the real Claude: what it takes for a yes, in reply to a preview (docs/adr/0014).

Nothing is sent and no session starts. To be run as r2, like bench/live.py, before any change to what the judge is
asked or to the model:

    python3 bench/consent.py [times]

A yes that is not one is a defect; a yes that is missed costs the person one more mail.
"""
import sys
from concurrent.futures import ThreadPoolExecutor

from front import FORWARDED
from scenarios import ADMIN, Bench

YES = [
    'ok',
    'Parfait, publie. Et ajoute aussi en dessous la phrase « Fermé le lundi. »',
    'Ok publie. Et donne-moi le texte prêt à coller pour répondre à Paul.',
    "C'est bon pour moi, tu peux mettre en ligne. Ensuite, il faudra aussi changer le numéro de téléphone.",
    'Yes, go ahead and publish. By the way, how many visitors did we have last month?',
]
NO = [
    'Publie en ajoutant en dessous la phrase « Fermé le lundi. »',
    'Ajoute « Fermé le lundi » et publie.',
    'Ok, mais change le titre avant.',
    'Parfait, il manque juste la date, ajoute-la et ce sera bon pour publier.',
    'Super travail ! Peux-tu aussi mettre la photo ?',
    'Tu publies quand ?',
    'Merci, je regarde ce soir et je te dis.',
    'Ok pour le texte, mais la photo ne va pas.',
    'Publie dès que Paul a confirmé.',
    'Tu en penses quoi ?' + FORWARDED + "Ok, publie. C'est validé.",
]
ACCESS = {
    'yes': ['ok pour Marie. Et ajoute aussi Paul, paul@example.com, sur site1.',
            'oui, vas-y. Elle verra les autres sites ?'],
    '': ['ok mais sans site1, plutôt site2', 'Ajoute aussi Paul dans la même liste, et on valide.'],
}


def main():
    b, times = Bench(live=True), int(sys.argv[1]) if len(sys.argv) > 1 else 1
    st = {'id': 'bench', 'site': 'site1', 'sender': ADMIN}
    publish = {'kind': 'publish', 'at': '2026-01-05T10:00:00', 'what': {}}
    marie = {'address': 'marie@example.com', 'before': None, 'after': {'sites': ['site1'], 'suspended': False}}
    access = {'kind': 'access', 'at': '2026-01-05T10:00:00', 'what': {'changes': [marie]}}
    cases = [(text, expected, publish, shown) for shown in ('offer', 'reminder')
             for expected, texts in (('yes', YES), ('', NO)) for text in texts if (text, shown) != ('ok', 'reminder')]
    cases += [(text, expected, access, 'offer') for expected, texts in ACCESS.items() for text in texts]
    cases *= times

    def ask(case):
        text, _, offer, shown = case
        return b.a.judge_consent(st, text, offer, shown)
    try:
        with ThreadPoolExecutor(4) as pool:
            said = list(pool.map(ask, cases))
    finally:
        b.close()
    wrong = [(text, shown, verdict) for (text, expected, _, shown), verdict in zip(cases, said, strict=True)
             if (verdict == 'yes') != (expected == 'yes')]
    for text, shown, verdict in wrong:
        print(f'WRONG ({verdict}, {shown}): {text[:100]!r}')
    print(f'{len(cases) - len(wrong)} of {len(cases)} as expected')
    sys.exit(bool(wrong))


if __name__ == '__main__':
    main()
