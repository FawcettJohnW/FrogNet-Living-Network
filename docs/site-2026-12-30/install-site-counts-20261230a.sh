#!/bin/bash
# install-site-counts-20261230a.sh -- run as root on the web server for fawcettinnovations.com.
# Lays a program that adds up the site's own web log by the day, a timer that runs it every hour, and runs it once.
# It keeps totals only: no address and no identifier of a person. It changes nothing in Apache and no page of the site.
set -e
[ "$(id -u)" = 0 ] || { echo "run this as root (sudo bash $0)"; exit 1; }
for x in python3 systemctl; do command -v $x >/dev/null || { echo "$x is not on this machine; nothing was changed"; exit 1; }; done
mkdir -p /opt/site-counts
cat > /opt/site-counts/site_counts.py <<'SITE_COUNTS_PY_END'
#!/usr/bin/env python3
"""site_counts.py -- site-counts-v1-20261230a. Daily totals for fawcettinnovations.com, made from the web server's own log.

What is kept is numbers for a day: how many visitors, which pages, how far they were read, where people came from. No
address, name, cookie or identifier of a person is written anywhere by this program. An address is used in memory while a
day is being added up, so that one visitor is counted once, and is gone when the program ends.

It finds the site's log and document root from Apache's own configuration. It changes nothing in Apache.
Kept:    /var/lib/site-counts/days.json   one entry for each day
Written: DOCUMENT_ROOT/counts-<random>.html, which nothing links to
"""
import sys, os, re, gzip, glob, json, html, socket, subprocess, secrets, datetime, collections, urllib.parse
BUILD = "site-counts-v1-20261230a"; SITE = "fawcettinnovations.com"; STATE = os.environ.get("SITE_COUNTS_STATE", "/var/lib/site-counts")
LINE = re.compile(r'^(\S+) \S+ \S+ \[(\d\d)/(\w{3})/(\d{4}):(\d\d)[^\]]*\] "(\S+) (\S+)[^"]*" (\d{3}) \S+(?: "([^"]*)" "([^"]*)")?')
BOT = re.compile(r"bot|crawl|spider|slurp|scan|curl|wget|python|go-http|headless|monitor|preview|fetch|feed|http-client|libwww|okhttp|java/|^-?$", re.I)
MON = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
FILES = re.compile(r"\.(tgz|gz|zip|run|pdf|docx|md|mp4|webm|apk|exe)$", re.I)
WHAT = {"read", "time", "out", "play"}

def die(m): print("[SITE-COUNTS] %s STOPPED: %s" % (BUILD, m), file=sys.stderr); sys.exit(1)

def vhost():
    """(document root, [log paths]) of the virtual host that serves SITE"""
    ctl = next((c for c in ("apache2ctl", "apachectl", "httpd") if subprocess.run(["sh", "-c", "command -v " + c], capture_output=True).returncode == 0), None)
    if not ctl: die("no apache2ctl, apachectl or httpd on this machine's PATH")
    r = subprocess.run([ctl, "-S"], capture_output=True, text=True); files = sorted(set(re.findall(r"\(([^():]+):\d+\)", r.stdout + r.stderr)))
    if not files: die("'%s -S' named no configuration file" % ctl)
    env = {}
    if os.path.exists("/etc/apache2/envvars"):
        e = subprocess.run(["sh", "-c", ". /etc/apache2/envvars >/dev/null 2>&1; env"], capture_output=True, text=True).stdout
        env = dict(l.split("=", 1) for l in e.splitlines() if "=" in l)
    root, logs = None, []
    for f in files:
        for b in re.findall(r"<VirtualHost[^>]*>(.*?)</VirtualHost>", open(f, errors="replace").read(), re.S | re.I):
            if SITE not in " ".join(re.findall(r"^\s*Server(?:Name|Alias)\s+(.+)$", b, re.M | re.I)).split(): continue
            sv = lambda s: re.sub(r"\$\{(\w+)\}", lambda m: env.get(m.group(1), m.group(0)), s.strip().strip('"'))
            d = re.search(r"^\s*DocumentRoot\s+(\S+)", b, re.M | re.I); root = sv(d.group(1)) if d else root
            logs += [sv(x) for x in re.findall(r'^\s*CustomLog\s+("[^"]+"|\S+)', b, re.M | re.I)]
    logs = sorted(set(l for l in logs if not l.startswith("|")))
    if not root or not logs: die("found no DocumentRoot and CustomLog for %s in %s" % (SITE, ", ".join(files)))
    return root, logs

def lines(logs):
    for l in logs:
        for f in sorted(glob.glob(l + "*"), key=os.path.getmtime):
            with (gzip.open(f, "rt", errors="replace") if f.endswith(".gz") else open(f, errors="replace")) as h: yield from h

def page(u):
    p = urllib.parse.unquote(urllib.parse.urlsplit(u).path)
    p = p[1:] or "index.html"
    if "." not in p.rsplit("/", 1)[-1]: p += ".html" if not p.endswith("/") else "index.html"
    return p if re.fullmatch(r"[\w./ ()&+-]{1,120}", p) and p.endswith(".html") else None

def add_up(rows, root, final):
    """one day's lines -> its totals. Addresses live in `seen` and end with this call."""
    C = collections.Counter; T = {k: C() for k in "pages finished time from first last next depth device hours missing files out plays networks".split()}
    seen = collections.defaultdict(lambda: {"real": False, "pages": [], "dev": ""}); events = []; known = set(os.listdir(root))
    for a, hour, meth, url, st, ref, ua in rows:
        if BOT.search(ua): continue
        v = seen[(a, ua)]; path = urllib.parse.urlsplit(url).path
        if path.endswith(("/assets/site.js", "/assets/site.css")): v["real"] = True; v["dev"] = "phone or tablet" if re.search(r"Mobi|Android|iPhone|iPad", ua) else "computer"; continue
        if path.endswith("/assets/count.txt"):
            q = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(url).query))
            if q.get("what") in WHAT and q.get("page") in known: events.append(((a, ua), q["what"], q["page"], q.get("which", "")[:160]))
            continue
        if meth != "GET": continue
        rh = (urllib.parse.urlsplit(ref).hostname or "").lower() if ref and ref != "-" else ""; own = rh.removeprefix("www.") == SITE
        p = page(url)
        if st == "404" and rh: v.setdefault("miss", []).append(urllib.parse.unquote(path)[:120] + (" (linked from %s)" % (page(ref) or "a page here") if own else " (linked from %s)" % rh)); continue
        if st not in ("200", "304", "206"): continue
        if p and re.match(r"(visitors|counts)-", p): continue
        if p: v["pages"].append((p, hour, "" if own else rh, page(ref) if own else None))
        elif FILES.search(path) and st != "206": v.setdefault("files", []).append(path.lstrip("/")[:120])
    people = {k: v for k, v in seen.items() if v["real"] and v["pages"]}
    for v in people.values():
        ps = v["pages"]; T["first"][ps[0][0]] += 1; T["last"][ps[-1][0]] += 1; T["device"][v["dev"]] += 1; T["hours"]["%02d" % ps[0][1]] += 1
        n = len(ps); T["depth"]["1" if n == 1 else "2 to 4" if n < 5 else "5 to 9" if n < 10 else "10 or more"] += 1
        T["from"][next((r for _, _, r, _ in ps if r), "typed, a bookmark, or not said")] += 1
        for p, _, _, prev in ps:
            T["pages"][p] += 1
            if prev and prev != p: T["next"][prev + " > " + p] += 1
        for x in v.get("miss", []): T["missing"][x] += 1
        for x in v.get("files", []): T["files"][x] += 1
    for k, what, p, which in events:
        if k not in people: continue
        if what == "read": T["finished"][p] += 1
        elif what == "time" and which in ("under 10 s", "10 to 60 s", "1 to 5 min", "over 5 min"): T["time"][p + " | " + which] += 1
        elif what == "out" and re.fullmatch(r"[\w./:%()+-]+", which): T["out"][which] += 1
        elif what == "play" and re.fullmatch(r"[\w./ -]+", which): T["plays"][which] += 1
    if final:                                   # what kind of network, by the last word of its name; the name is not kept
        socket.setdefaulttimeout(3)
        for a in {k[0] for k in people}:
            try: w = socket.gethostbyaddr(a)[0].rsplit(".", 1)[-1].lower()
            except OSError: w = ""
            T["networks"][{"mil": "military (.mil)", "gov": "government (.gov)", "edu": "university (.edu)"}.get(w, "other")] += 1
    return dict({k: dict(c.most_common(400)) for k, c in T.items()}, visitors=len(people), views=sum(T["pages"].values()), final=final)

def report(days):
    e = html.escape; ds = sorted(days, reverse=True)[:30]; S = collections.defaultdict(collections.Counter)
    for d in ds:
        for k, v in days[d].items():
            if isinstance(v, dict): S[k].update(v)
    def t(h, head, rows): return "<h2>%s</h2>" % e(h) + ("<table><tr>%s</tr>%s</table>" % ("".join("<th>%s</th>" % e(x) for x in head), "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % e(str(x)) for x in r) for r in rows)) if rows else "<p>None yet.</p>")
    top = lambda k, n=25: S[k].most_common(n)
    B = ("under 10 s", "10 to 60 s", "1 to 5 min", "over 5 min")
    pages = [(p, n, S["first"][p], "%d%%" % round(100 * min(S["finished"][p], n) / n) if S["finished"][p] else "-") + tuple(S["time"][p + " | " + b] or "-" for b in B) + (S["last"][p],) for p, n in top("pages", 80)]
    return ("<!doctype html><meta charset=utf-8><meta name=robots content=noindex><meta name=viewport content='width=device-width'><title>Counts</title><style>body{font:15px system-ui;margin:20px;max-width:1100px}table{border-collapse:collapse;display:block;overflow-x:auto}td,th{border-bottom:1px solid #ccc;padding:4px 12px 4px 0;text-align:left}h2{margin-top:28px}</style>"
        "<h1>fawcettinnovations.com, the last 30 days</h1><p>%s, written %s. Totals only: no address or identifier is kept.</p>" % (BUILD, datetime.datetime.now().strftime("%d %b %Y %H:%M"))
        + t("By day", ["day", "visitors", "pages"], [(d, days[d]["visitors"], days[d]["views"]) for d in ds])
        + t("Pages", ["page", "times opened", "arrived here first", "read to the end"] + list(B) + ["left from here"], pages)
        + t("Where they came from", ["site", "visitors"], top("from")) + t("How many pages a visitor read", ["pages", "visitors"], [(k, S["depth"][k]) for k in ("1", "2 to 4", "5 to 9", "10 or more")])
        + t("From one page to the next", ["", "times"], top("next", 40)) + t("Links followed out of the site", ["to", "times"], top("out", 40))
        + t("Videos started", ["", "times"], top("plays")) + t("Files taken", ["", "times"], top("files")) + t("Device", ["", "visitors"], top("device"))
        + t("Kind of network", ["", "visitors"], top("networks")) + t("Hour they arrived (the server's clock)", ["hour", "visitors"], sorted(S["hours"].items())) + t("Pages asked for that are not there", ["", "times"], top("missing", 40)))

def main():
    root, logs = vhost(); os.makedirs(STATE, mode=0o700, exist_ok=True); f = STATE + "/days.json"
    days = json.load(open(f)) if os.path.exists(f) else {}; today = datetime.date.today().isoformat(); rows = collections.defaultdict(list); bad = n = 0
    for l in lines(logs):
        m = LINE.match(l); n += 1
        if not m or m.group(10) is None: bad += 1; continue
        a, dd, mo, yy, hh, meth, url, st, ref, ua = m.groups(); d = "%s-%02d-%s" % (yy, MON[mo], dd)
        if not days.get(d, {}).get("final"): rows[d].append((a, int(hh), meth, url, st, ref, ua))
    if n and bad > n / 2: die("%d of %d lines have no referring page and browser in them: the site's CustomLog needs Apache's 'combined' format" % (bad, n))
    for d, r in rows.items(): days[d] = add_up(r, root, d < today)
    json.dump(days, open(f + ".new", "w")); os.replace(f + ".new", f)
    nf = STATE + "/name"
    if not os.path.exists(nf): open(nf, "w").write("counts-%s.html" % secrets.token_hex(12))
    name = open(nf).read().strip(); p = os.path.join(root, name); open(p + ".new", "w").write(report(days)); os.chmod(p + ".new", 0o644); os.replace(p + ".new", p)
    print("[SITE-COUNTS] %s: %d day(s), today %d visitor(s); https://%s/%s" % (BUILD, len(days), days.get(today, {}).get("visitors", 0), SITE, name))
main()
SITE_COUNTS_PY_END
cat > /etc/systemd/system/site-counts.service <<'UNIT_END'
[Unit]
Description=Daily totals for fawcettinnovations.com from the web server's log (site-counts-v1-20261230a)
[Service]
Type=oneshot
ExecStart=/usr/bin/env python3 /opt/site-counts/site_counts.py
UNIT_END
cat > /etc/systemd/system/site-counts.timer <<'UNIT_END'
[Unit]
Description=Every hour: the totals for fawcettinnovations.com
[Timer]
OnCalendar=*:07
Persistent=true
[Install]
WantedBy=timers.target
UNIT_END
systemctl daemon-reload
systemctl enable --now site-counts.timer
python3 /opt/site-counts/site_counts.py
