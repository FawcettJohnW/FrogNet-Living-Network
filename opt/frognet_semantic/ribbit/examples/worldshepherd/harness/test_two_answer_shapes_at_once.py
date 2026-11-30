# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# test_two_answer_shapes_at_once.py -- a new session whose first calls of one kind are in flight together and are
# answered in two shapes. [THE_REPLY_TEMPLATE_IS_THE_ONE_IN_WIRE_ORDER_V1]
#
# Found 2026-11-30 by the acceptance study on worldshepherd-ram 0.12 (restart:before-claims, about one run in four,
# 235 to 470 claims raised): "frogram: semcodec: a splice without its reference string (field state.bn, absent from
# the reference)". After the memory is replaced a SARA's first claims go out together. Up to 0.11 they were all held
# until the issuer was back and so were all answered in one shape. On 0.12 nobody is waited for: some are answered
# {"state": null} (the issuer has not brought the ticket back yet) and some {"state": {...}}.
#
# A session's first call of a kind goes RAW and both ends learn the kind's template from that exchange. When several
# are in flight at once each one's answer is learned from in turn, so the template changes while later calls are in
# flight. The host encodes an answer with the template it has when it writes the answer. The session library decoded it
# with the template it had when it SENT the request (fnwp_engine.hpp, ClientEngine::complete_locked: `*c->tp`), which
# can be an earlier one: the two ends then name different fields, and the session's reference for that kind of call
# is wrong from then on -- every later call of the kind fails.
#
# This makes it certain: a ticket that is consumed and a ticket that does not exist, claimed by 8 threads from the
# first call of a new session, 20 sessions one after another. It needs only the RAM host:
#   WS_RAM=host:port python3 -m pytest -q test_two_answer_shapes_at_once.py
import hashlib, json, os, secrets, threading, time

import ribbit

API = os.environ.get("WS_API", "/FawcettInnovations.RINA.ram_interface.php")


def _sha(t):
    return hashlib.sha256(t.encode()).hexdigest()


def _call(memory, op, body):
    r = memory.call("POST", API + "?op=" + op, json.dumps(body))
    assert r.get("ok"), r
    return r


def test_first_calls_in_flight_together_and_answered_in_two_shapes():
    host, port = os.environ["WS_RAM"].rsplit(":", 1)
    run = secrets.token_hex(4); there = "shapes-%s-there" % run; exp = time.time() + 250
    first = ribbit.Memory(host, int(port), API)
    _call(first, "issue", {"who": "shapes-%s-issuer" % run, "ticket": there, "sha": _sha(there), "exp": exp, "n": 1})
    assert _call(first, "claim", {"who": "shapes-%s-issuer" % run, "ticket": there, "sha": _sha(there), "at": time.time(), "n": 2})["outcome"] == "claimed"
    errors, outcomes = [], {}
    for s in range(20):
        memory = ribbit.Memory(host, int(port), API)           # a new session: no template for a claim yet
        who = "shapes-%s-%d" % (run, s); start = threading.Barrier(8); n = iter(range(1, 10 ** 6)); lock = threading.Lock()

        def claimant(k):
            start.wait()
            for i in range(40):
                absent = (k + i) % 2 == 0
                ticket = "shapes-%s-absent-%d-%d-%d" % (run, s, k, i) if absent else there
                with lock: mine = next(n)
                try:
                    got = _call(memory, "claim", {"who": who, "ticket": ticket, "sha": _sha(ticket), "at": time.time(), "n": mine})
                    want = "absent" if absent else "consumed"
                    if got["outcome"] != want or (got["state"] is None) != absent:
                        errors.append("session %d: %s answered %r" % (s, ticket, got))
                    outcomes[got["outcome"]] = outcomes.get(got["outcome"], 0) + 1
                except Exception as e:                   # noqa: BLE001 -- collected and asserted on, not swallowed
                    errors.append("session %d: %s" % (s, str(e)[-150:]))
        threads = [threading.Thread(target=claimant, args=(k,)) for k in range(8)]
        for th in threads: th.start()
        for th in threads: th.join()
        memory.close()
    first.close()
    assert errors == [], "%d of %d calls: %s" % (len(errors), 20 * 8 * 40, errors[:3])
    assert outcomes == {"absent": 20 * 8 * 20, "consumed": 20 * 8 * 20}
