# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
#
# qcrypto_signer.py -- Brandon Davis's external custody signer, on WorldShepherd's job. [A_SIGNATURE_IS_A_JOBS_VALUE_V1]
#
# A custody request is a job: its identity is the request, as it is. The signer is an adapter (ribbit_job.Adapter): it claims
# the request, owns it, signs it, and says the receipt. The receipt is the job's value. There is no ledger, no lock and no
# state that says an outcome is unknown. Whoever asks the same request again asks the same object: its receipt is there, or it
# is not there yet. Asking changes nothing.
#
# What may be used once -- the human approval, and the request's own id -- is a job too, whose identity is that name. The signer
# claims it for one request before it signs. A name another request has is not given, so an approval signs one request.
#     {"schema": "WS-QCRYPTO-USED-ONCE-V1", "kind": "approval" | "request", "name": ...}   value: the id of the request's job
#
# His package (deployments/qcrypto_external_signer in Bdavis1390/Sara_pro) is used unmodified: what makes a request right, what is
# signed, the signer, and the receipt's check are his. It signs a custody release. It makes no chain transaction signature.
#
#     holder:  job = Job(ram, request); job.value()["result"]        the receipt, as JSON text; or {"refused": why}
#     signer:  QcryptoSigner(where, name, signer, policy, trusted_human_keys).serve()
import hashlib
import json
import threading
import weakref
from datetime import datetime, timezone

import ribbit
import ribbit_job as J
from qcrypto_external_signer import custody as his

BUILD = "qcrypto-signer 0.1 2026-12-29a [A_SIGNATURE_IS_A_JOBS_VALUE_V1]"
USED_ONCE = "WS-QCRYPTO-USED-ONCE-V1"


def used_once(kind, name):
    return {"schema": USED_ONCE, "kind": kind, "name": name}


class QcryptoSigner(J.Adapter):
    """One signer. signer, policy, trusted_human_keys: what his ExternalCustodyService is given. now: the time his checks use."""

    def __init__(self, where, name, signer, policy, trusted_human_keys, now=lambda: datetime.now(timezone.utc)):
        super().__init__(where, name)
        self.signer, self.policy, self.keys, self.now = signer, policy, dict(trusted_human_keys), now
        self._begun = set()                                  # the requests it owns and has begun, by tag
        self._used = {}                                      # tag of a used-once name -> tag of the request it is for
        self.ended = False

    def _is_for_me(self, j):
        r = j["identity"]
        a = r.get("human_approval")
        return r.get("schema") == his.REQUEST_SCHEMA and isinstance(a, dict) and a.get("external_signer_fingerprint_sha256") == self.signer.fingerprint_sha256

    def serve(self):
        """Signs every request made for its key, until end(). A failed call lets the session go; the next opens where the RAM is
        served, and what this signer owns is asserted there first."""
        while not self.ended:
            try: self.next()
            except ribbit.RibbitError as e:
                if self.ended: return
                J.said("%s: a call failed: %s" % (self.who, str(e)[:200]))
                self.gone(str(e)); self.held_until_served()

    # A signing thread may be writing on a session as the serving thread finds that it has ended. So a session is ended where it
    # stands, which any thread may do, and it is freed when the last thread that has it lets it go.
    def _assert_its_own(self, m):                            # the first thing done on every session but the first
        self._freed_when_let_go(m)
        super()._assert_its_own(m)

    def session(self):
        m = super().session()
        self._freed_when_let_go(m)
        return m

    @staticmethod
    def _freed_when_let_go(m):
        if not hasattr(m, "freed"):
            m.freed = weakref.finalize(m, ribbit._lib.kr_close, m.h); m.freed.atexit = False

    def gone(self, why, session=None):
        m = self.memory
        if m is not None and (session is None or session is m):
            J.said("the session to WorldShepherd's RAM ended (%s)" % why)
            self.standing = self.memory = None; m.end()

    def close(self):
        self.gone("closed by this signer")

    def end(self):
        """from any thread: it signs nothing more"""
        self.ended = True
        m = self.memory
        if m is not None: m.end()

    def next(self, wait_s=ribbit.HOLD_S):
        """the requests asked for since the last call: claimed, checked, and each one's signing begun on its own thread"""
        self.session()
        self._begin()                                        # owned before the RAM moved and not begun
        self.claim([j for j in self.to_be_produced(wait_s) if self._is_for_me(j)])
        self._begin()

    def _begin(self):
        for tag, o in list(self._owned.items()):
            if tag in self._begun or o["identity"].get("schema") != his.REQUEST_SCHEMA: continue
            request = o["identity"]
            try:
                checked = his._validate_request(request, policy=self.policy, signer=self.signer, trusted_human_keys=self.keys, now=self.now())
                for kind, name in (("request", checked[0]), ("approval", checked[1]["approval_id"])):
                    if not self._is_used_for(tag, request, kind, name):
                        raise his.CustodyConflict("%s %s is another request's" % (kind, name))
            except his.CustodyError as e:                    # his rule says no: nothing is signed, and that is the job's value
                self._begun.add(tag); self.says(tag, tag, json.dumps({"refused": str(e)}, sort_keys=True)); continue
            self.says(tag, tag)                              # executing
            self._begun.add(tag)
            threading.Thread(target=self._sign, args=(tag, checked), daemon=True, name="sign " + tag[:8]).start()

    def _is_used_for(self, tag, request, kind, name):
        """the name is this request's from now on, or it is another's"""
        j = J.Job(self, used_once(kind, name))
        if j.tag not in self._owned:
            j.ask()
            if not self.claim([{"job": j.id, "tag": j.tag, "identity": j.identity}]): return False
        if self._used.setdefault(j.tag, tag) != tag: return False
        self.says(j.tag, tag, J.job_id(request))
        return True

    def _sign(self, tag, checked):
        _, approval, semantic, unsigned, handoff = checked
        binding = his._release_binding(
            request_digest=his._sha(semantic), handoff_digest=handoff, intent_digest=approval["intent_sha256"],
            unsigned_payload_sha256=hashlib.sha256(unsigned).hexdigest(), approval_id=approval["approval_id"], signer=self.signer,
            network_identity_sha256=approval["network_identity_sha256"],
            destination_commitment_sha256=semantic["intent"]["destination_commitment_sha256"], signed_at=datetime.now(timezone.utc))
        try: signature = self.signer.sign_release(his._canonical(binding))
        except Exception as e:                               # it stays executing and stays this signer's: nobody signs it again
            J.said("%s: the signer failed on request %s: %s: %s" % (self.who, tag, type(e).__name__, e)); return
        receipt = dict(binding, state="SIGNED_CUSTODY_RELEASE_ATTESTATION", signature_b64url=his._b64encode(signature),
                       claims_boundary="External custody release attestation only. Not a chain transaction signature.")
        receipt["receipt_sha256"] = his._sha(receipt)
        text = json.dumps(receipt, sort_keys=True)
        # Kept first, then written on the session there is. With none, or one that ends under it, the next session asserts it.
        bag = {"provider_id": tag, "result": text, "result_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}
        self._said[tag] = bag
        m = self.memory
        if m is not None:
            try: m.write(J.PROVIDER, self.who, tag, bag)
            except ribbit.RibbitError as e: J.said("%s: the RAM went as request %s was signed (%s); its receipt is asserted in the next" % (self.who, tag, str(e)[:120]))
