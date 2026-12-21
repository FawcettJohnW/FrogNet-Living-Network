################################################################
#  Copyright (C) 2016-2026 Fawcett Innovations LLC             #
#  SPDX-License-Identifier: GPL-2.0-only                       #
################################################################
"""fdf_appram -- [APP_SERVICES_V1] where an app's AppRam is served now, for the programs on a node (openeoc-post309, openeoc-sim):
its AppHost, the line the election writes into /etc/hosts (FDF_HOSTS) -- <app>Host.frognet for the general AppRam,
<team>Host.<app> for a Team's -- and its port, in the app's one configuration tuple (this machine's copy in FDF_APPS,
or the tuple in databasehost-control when the app is not installed here). HOSTS is the file whose writing is the event."""
import json
import os

import fdfram

HOSTS = os.environ.get("FDF_HOSTS", "/etc/hosts")
APPS = os.environ.get("FDF_APPS", "/opt/fdf/apps")


def host_name(app, ram):
    return "%sHost.frognet" % app if ram == "general" else "%sHost.%s" % (ram, app)


def host_of(name):
    try:
        for line in open(HOSTS):
            p = line.split("#", 1)[0].split()
            if len(p) >= 2 and name in p[1:]:
                return p[0]
    except FileNotFoundError:
        pass
    return ""


def config_of(app):
    """the app's configuration: this machine's copy, or the one tuple in databasehost-control; {} when neither"""
    try:
        with open(os.path.join(APPS, app + ".json")) as f:
            return json.load(f)
    except (OSError, ValueError):
        pass
    try:
        for c in fdfram.control_ram().read("fdf-app", "config", app):   # [ROLES_ON_API_V1] api.php
            return json.loads(str((c.get("bag") or {}).get("config") or "{}"))
    except (fdfram.RamError, ValueError):
        pass
    return {}


def rams_of(app):
    return list(config_of(app).get("rams") or [])


def port_of(app, ram):
    return int((config_of(app).get("ports") or {}).get(ram) or 0)


def where(app, ram):
    """host:port of APP's AppRam RAM now, or "" """
    h, p = host_of(host_name(app, ram)), port_of(app, ram)
    return "%s:%d" % (h, p) if h and p else ""


NOT_HELD = "not held"                               # wait_served's answer when the SystemRam did not take the read


def wait_served(app, ram, seen=None):
    """[A_PROGRAM_WAITS_FOR_ITS_RAM_BY_EVENTS_V1] Block until where APP's RAM is served may have changed, and return what
    fdf-app says is served now (pass it back as `seen` the next time). Two events end the wait, whichever comes first:
    the family (fdf-app, serving, <app>.<ram>.*) in the SystemRam changes -- a held read; fdf-app writes its own cell
    there when its RAM manager is listening and removes it when it serves the RAM no longer -- or this machine's hosts
    file is written (the election naming the RAM's host). With seen=None it returns at once with what is so now.
    A Role's program calls this, then where(app, ram), then opens its RAM; when a call on the RAM fails it comes back
    here. Nothing is tried on a clock. (John Fawcett: held reads, events, never a polling loop.)"""
    import select
    import threading
    import frognet_held
    import fdf_watch
    like = "serving.%s.%s.%%" % (app, ram)
    if seen is None:
        try:
            return frognet_held.signature(frognet_held.wait_change("fdf-app", fdfram.system_ram().host, None, name_like=like, wait_s=0))
        except (frognet_held.HoldError, fdfram.RamError, OSError):
            return NOT_HELD                           # the SystemRam did not answer: the hosts file alone says where
    since = __import__("time").time()
    r, w = os.pipe()
    out = {}

    def hold():
        try:
            out["seen"] = frognet_held.signature(frognet_held.wait_change("fdf-app", fdfram.system_ram().host, seen, name_like=like, wait_s=fdfram.HOLD_S))
        except (frognet_held.HoldError, fdfram.RamError, OSError):
            return                                    # not taken: the hosts file being written is the event then
        try:
            os.write(w, b"x")
        except OSError:
            pass
    if seen != NOT_HELD:
        threading.Thread(target=hold, daemon=True, name="wait-served").start()
    ino = fdf_watch.Inotify(os.path.dirname(HOSTS) or ".")
    try:
        while True:
            ready, _, _ = select.select([r, ino.fd], [], [])
            if r in ready:
                return out.get("seen", seen)
            if os.path.basename(HOSTS) in ino.read() and fdf_watch._newer(HOSTS, since):
                return wait_served(app, ram) if seen == NOT_HELD else seen       # the SystemRam is asked again at this event
    finally:
        ino.close(); os.close(r); os.close(w)

