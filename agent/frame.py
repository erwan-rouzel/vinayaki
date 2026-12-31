"""What the frame gives to a power that is in its own file (ADR-0040): the only functions of r2agent.py that it calls.

r2agent.py fills these names in when it starts (provide). With them, a power answers the person of its thread and
submits an effect to them; whether a mail approves it is for the frame to say. The thread itself is read and written
with threads.py.
"""

PENDING = object()      # what the actuator of an effect returns when its outcome comes later (then: close_offer)

NAMES = (
    'open_thread',      # (m, power, site): the thread of a new mail
    'join',             # (st, m): the mail joins the thread
    'mail_body',        # (st, origin, folder, text): a mail as Claude reads it
    'reply',            # (st, body): a mail to the person of the thread
    'announce',         # (st, text, plain): an outcome, in Claude's words (True), or in plain ones if they cannot leave
    'suggest',          # (st, brief, message, attachments): offers to have another power do something (None or why not)
    'alert_admin',      # (subject, body, key): a mail to the admin
    'send_offer',       # (st, kind, what, text): an effect, submitted to the person
    'approved',         # (st, m): does this mail approve the offer of its thread? (yes or no, why)
    'apply_offer',      # (st): applies the approved offer
    'check_requests',   # (power, step): the threads of this power whose effect r2-promote was asked for
    'close_offer',      # (st, ok): the outcome of an effect that comes later
    'open_offer',       # (st): the offer that can still be approved, or None
    'answering_offer',  # (st): does the turn under way hold an answer to that offer?
    'say_answer',       # (st, answer): Claude's message to the person, with their notes if they asked for them
    'with_memory',      # (st, answer): the text of that message
    'extras',           # (st, answer, m): what Claude asks on the side: a note to remember, a word to the admin
    'notes_about',      # (sender): what r2 remembers about them
    'forget',           # (st, answer, shown): erases it, if they asked for that
    'words_kept',       # (st, template, **facts): a notice in Claude's words, and in those written in advance
    'notice',           # (to, msg, mid, template, **facts): the same to somebody whose mail has no thread yet
    'each_thread',      # (step, wanted): one step of the upkeep, for the threads that it concerns
    'answers_thread',   # (name, st): is this waiting mail from the person of the thread, and maybe about it?
    'judge',            # (text, facts, question, schema, sender): the isolated judge, on the person's own words
)


def provide(functions):
    globals().update({name: functions[name] for name in NAMES})
