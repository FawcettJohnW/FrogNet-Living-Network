#!/usr/bin/env python3
"""docs/spec from the site's specification pages: python3 spec_from_site.py SITE_TREE REPO DATE"""
import re, os, sys, glob, subprocess
from bs4 import BeautifulSoup
S, R, D = sys.argv[1:4]; U = "https://fawcettinnovations.com/"
for md in sorted(glob.glob(R + "/docs/spec/*.md")):
    b = os.path.basename(md)[:-3]; pg = "technicalhome" if b == "README" else b
    m = BeautifulSoup(open(f"{S}/{pg}.html", encoding="utf-8"), "html.parser").find("main")
    for x in m.find_all(["script", "style", "svg", "iframe", "nav"]): x.decompose()
    for x in m.select(".breadcrumbs"): x.decompose()
    for x in m.find_all("figure"): x.decompose() if not x.get_text(strip=True) else None
    for x in m.find_all(True):
        for k in ("href", "src"):
            v = x.get(k)
            if v and not re.match(r"[a-z]+:|#", v):
                f = v.split("#")[0]
                x[k] = v.replace(".html", ".md") if re.match(r"spec-[\w-]+\.html$", f) and os.path.exists(f"{R}/docs/spec/{f[:-5]}.md") and "#" not in v else U + v.lstrip("/")
        x.attrs = {k: v for k, v in x.attrs.items() if k in ("href", "src", "alt", "colspan", "rowspan", "start")}
    for x in m.find_all(["div", "section", "article", "span"]): x.unwrap()
    for c in m.find_all(["td", "th"]):
        for br in c.find_all("br"): br.replace_with(" ")
        for y in c.find_all(["p", "ul", "ol", "li", "pre", "div"]): y.insert_after(" "); y.unwrap()
        for k in ("colspan", "rowspan"): c.attrs.pop(k, None)
    t = subprocess.run(["pandoc", "-f", "html", "-t", "gfm-raw_html", "--wrap=none"], input=str(m), capture_output=True, text=True, check=True).stdout
    assert "[TABLE]" not in t, b
    open(md, "w", encoding="utf-8").write(f"<!-- Generated from the site page {pg}.html ({U}{pg}.html) on {D}. The site is the rendered edition; this is the same text for reading in the repository. -->\n\n" + t)
