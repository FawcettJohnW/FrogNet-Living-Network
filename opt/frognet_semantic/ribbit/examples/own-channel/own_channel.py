# Copyright (C) 2016-2026 Fawcett Innovations LLC
# SPDX-License-Identifier: GPL-2.0-only
"""own_channel.py -- the names own_channel.cpp registers, told to the Python side: the administrator's command, which
offers them, and the proxy and the daemon, which hand the frame library the messages. The library does the work."""


def _in_the_library(*_):
    raise RuntimeError("padded and two-ciphers are done by the frame library (own_channel.cpp), not here")


def register() -> None:
    from core import channel_protection, homa_transport
    homa_transport.register_driver("padded", "homa")            # carried on the framed connection, as chorus is
    homa_transport.ON_CHORUS.add("padded")
    homa_transport.FRAMED.add("padded")
    channel_protection.register_protection("two-ciphers", _in_the_library, _in_the_library)
