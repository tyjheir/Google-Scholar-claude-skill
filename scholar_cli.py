#!/usr/bin/env python3
"""
`scholar` CLI backed by the OpenAlex API (https://openalex.org).

Exposes the google-scholar skill's interface -- search / lookup / cite / auth /
download, with --json / --bibtex / --title-only / -c -- but sources data from
OpenAlex, a free official scholarly API with no key and no CAPTCHA/rate-limit
wall. All metadata (incl. BibTeX) is built from the API response, never from
model memory.
"""
import sys
import os
import re
import json
import argparse
import urllib.parse
import urllib.request

# Force UTF-8 console output so accented author/title names neither crash
# (Windows cp1252) nor render as mojibake.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

API = "https://api.openalex.org"
CONFIG_DIR = os.path.expanduser("~/.google-scholar")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")
UA = ("scholar-cli/openalex (+https://openalex.org; "
      "Mozilla/5.0 compatible)")


def _load_mailto():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as fh:
            return json.load(fh).get("mailto")
    except Exception:
        return None


MAILTO = _load_mailto()


# --------------------------------------------------------------------------- #
# HTTP
# --------------------------------------------------------------------------- #
def _api_get(path, params=None):
    params = dict(params or {})
    if MAILTO:
        params.setdefault("mailto", MAILTO)
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8", "replace"))


# --------------------------------------------------------------------------- #
# Field extraction
# --------------------------------------------------------------------------- #
def _short_id(work):
    wid = work.get("id") or ""
    return wid.rstrip("/").split("/")[-1] or None


def _authors(work):
    return [a.get("author", {}).get("display_name")
            for a in work.get("authorships", [])
            if a.get("author", {}).get("display_name")]


def _venue(work):
    loc = work.get("primary_location") or {}
    src = loc.get("source") or {}
    return src.get("display_name")


def _pdf_direct(work):
    """A direct PDF URL (best_oa_location / any location pdf_url), or None."""
    locs = []
    if work.get("best_oa_location"):
        locs.append(work["best_oa_location"])
    locs.extend(work.get("locations") or [])
    for loc in locs:
        if loc and loc.get("pdf_url"):
            return loc["pdf_url"]
    return None


def _pdf_url(work):
    """Best link for display: a direct PDF if known, else a landing/oa page."""
    direct = _pdf_direct(work)
    if direct:
        return direct
    best = work.get("best_oa_location") or {}
    oa = work.get("open_access") or {}
    return best.get("landing_page_url") or oa.get("oa_url")


def _abstract(work):
    inv = work.get("abstract_inverted_index")
    if not inv:
        return None
    positions = []
    for word, idxs in inv.items():
        for i in idxs:
            positions.append((i, word))
    positions.sort()
    text = " ".join(w for _, w in positions)
    return text or None


def _work_to_dict(work):
    return {
        "title": work.get("display_name"),
        "authors": ", ".join(_authors(work)) or None,
        "year": work.get("publication_year"),
        "citations": work.get("cited_by_count"),
        "venue": _venue(work),
        "doi": work.get("doi"),
        "clusterId": _short_id(work),          # OpenAlex work id (W...)
        "url": work.get("doi") or work.get("id"),
        "pdfUrl": _pdf_url(work),
        "snippet": _abstract(work),
    }


# --------------------------------------------------------------------------- #
# BibTeX (constructed from API fields)
# --------------------------------------------------------------------------- #
_TYPE_MAP = {
    "article": "article",
    "journal-article": "article",
    "book-chapter": "incollection",
    "book": "book",
    "monograph": "book",
    "dissertation": "phdthesis",
    "report": "techreport",
    "proceedings-article": "inproceedings",
}


def _bibtex_key(work):
    auths = _authors(work)
    last = "anon"
    if auths:
        last = re.sub(r"[^A-Za-z]", "", auths[0].split()[-1]) or "anon"
    year = work.get("publication_year") or "n.d."
    first_word = ""
    title = work.get("display_name") or ""
    for tok in re.findall(r"[A-Za-z]+", title):
        if tok.lower() not in ("the", "a", "an", "on", "of", "in"):
            first_word = tok.lower()
            break
    return "%s%s%s" % (last.lower(), year, first_word)


def _bibtex(work):
    etype = _TYPE_MAP.get((work.get("type") or "").lower(), "misc")
    fields = []
    title = work.get("display_name")
    if title:
        fields.append(("title", title))
    auths = _authors(work)
    if auths:
        fields.append(("author", " and ".join(auths)))
    venue = _venue(work)
    if venue:
        # Only attach a venue under the field name BibTeX expects for that type;
        # books/theses/misc don't take journal/booktitle.
        if etype == "article":
            fields.append(("journal", venue))
        elif etype in ("incollection", "inproceedings"):
            fields.append(("booktitle", venue))
    year = work.get("publication_year")
    if year:
        fields.append(("year", str(year)))
    biblio = work.get("biblio") or {}
    if biblio.get("volume"):
        fields.append(("volume", biblio["volume"]))
    if biblio.get("issue"):
        fields.append(("number", biblio["issue"]))
    fp, lp = biblio.get("first_page"), biblio.get("last_page")
    if fp and lp:
        fields.append(("pages", "%s--%s" % (fp, lp)))
    elif fp:
        fields.append(("pages", str(fp)))
    doi = work.get("doi")
    if doi:
        fields.append(("doi", doi.replace("https://doi.org/", "")))
    body = ",\n".join("  %s={%s}" % (k, v) for k, v in fields)
    return "@%s{%s,\n%s\n}" % (etype, _bibtex_key(work), body)


# --------------------------------------------------------------------------- #
# Output
# --------------------------------------------------------------------------- #
def _print_table(works):
    if not works:
        print("No results.")
        return
    for i, w in enumerate(works, 1):
        d = _work_to_dict(w)
        print("[%d] %s  (%s)  cited-by=%s" % (
            i, d["title"], d["year"] or "n/a", d["citations"]))
        if d["authors"]:
            print("     authors: %s" % d["authors"])
        if d["venue"]:
            print("     venue: %s" % d["venue"])
        print("     id: %s%s" % (d["clusterId"],
              ("  doi: " + d["doi"].replace("https://doi.org/", "")) if d["doi"] else ""))
        if d["pdfUrl"]:
            print("     pdf: %s" % d["pdfUrl"])
        if d["snippet"]:
            s = d["snippet"]
            print("     %s" % (s[:280] + ("..." if len(s) > 280 else "")))
        print("")


def _emit(works, as_json, bibtex):
    if as_json:
        out = []
        for w in works:
            d = _work_to_dict(w)
            d["bibtex"] = _bibtex(w)
            out.append(d)
        print(json.dumps(out, indent=2, ensure_ascii=False))
    elif bibtex:
        for w in works:
            print(_bibtex(w) + "\n")
    else:
        _print_table(works)


# --------------------------------------------------------------------------- #
# Commands
# --------------------------------------------------------------------------- #
def _safe_filename(work):
    short = _short_id(work) or "work"
    title = (work.get("display_name") or "").strip()
    slug = re.sub(r"[^\w\s-]", "", title).strip()
    slug = re.sub(r"\s+", "_", slug)[:60]
    return ("%s_%s.pdf" % (short, slug)).rstrip("_.") + ("" if slug else ".pdf")


def _download_pdfs(works, dest_dir):
    """Download the open-access PDF for each result that has one."""
    os.makedirs(dest_dir, exist_ok=True)
    got, skipped = 0, 0
    for w in works:
        url = _pdf_direct(w)
        title = w.get("display_name") or _short_id(w)
        if not url:
            landing = _pdf_url(w)
            note = " (landing page only: %s)" % landing if landing else ""
            print("  - skip (no direct free PDF)%s: %s" % (note, title))
            skipped += 1
            continue
        out = os.path.join(dest_dir, _safe_filename(w))
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=60) as r:
                data = r.read()
            if not data[:5].startswith(b"%PDF"):
                print("  - skip (link was not a PDF): %s" % title)
                skipped += 1
                continue
            with open(out, "wb") as f:
                f.write(data)
            print("  - saved: %s  (%s)" % (out, title))
            got += 1
        except Exception as e:
            print("  - FAILED: %s  (%s)" % (title, e))
            skipped += 1
    print("Downloaded %d PDF(s); %d skipped -> %s" % (got, skipped, dest_dir))


def _run_search(query_str, count, bibtex, as_json, title_only=False,
                download=False, dest_dir=None):
    words, author = [], None
    for tok in query_str.split():
        if tok.lower().startswith("author:"):
            author = tok.split(":", 1)[1].strip('"')
        else:
            words.append(tok)
    q = " ".join(words).strip()

    params = {"per-page": str(max(1, min(count or 10, 50)))}
    filters = []
    if title_only and q:
        filters.append("title.search:" + q)
    elif q:
        params["search"] = q
    if author:
        filters.append("raw_author_name.search:" + author)
    if filters:
        params["filter"] = ",".join(filters)

    data = _api_get("/works", params)
    works = data.get("results", [])[:count] if count else data.get("results", [])
    _emit(works, as_json, bibtex)
    if download:
        print("")
        _download_pdfs(works, dest_dir or os.path.join(os.getcwd(), "scholar-pdfs"))
    return 0 if works else 1


def _resolve_work(token):
    """Accept an OpenAlex id (W...), a DOI, or a doi.org URL."""
    token = token.strip()
    if token.lower().startswith("w") and token[1:].isdigit():
        path = "/works/" + token
    elif token.startswith("http") and "doi.org" in token:
        path = "/works/" + token
    elif token.startswith("10."):
        path = "/works/https://doi.org/" + token
    else:
        path = "/works/" + token
    return _api_get(path)


def _run_cite(ids, as_json):
    works, found = [], False
    for tok in ids:
        try:
            works.append(_resolve_work(tok))
            found = True
        except Exception as e:
            sys.stderr.write("could not resolve '%s': %s\n" % (tok, e))
    _emit(works, as_json, bibtex=not as_json)
    return 0 if found else 1


def _run_download(url, output):
    if not output:
        output = url.rstrip("/").split("/")[-1] or "download.pdf"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=60) as r, open(output, "wb") as f:
        f.write(r.read())
    print("Saved: %s" % output)
    return 0


def _run_auth(email=None):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    if email:
        with open(CONFIG_FILE, "w", encoding="utf-8") as fh:
            json.dump({"mailto": email}, fh)
        print("Saved polite-pool contact (%s) -> %s" % (email, CONFIG_FILE))
        print("OpenAlex needs no API key; this just gives you faster rate limits.")
        return 0
    print("Backend: OpenAlex (%s)" % API)
    print("No authentication or API key is required, and it does not CAPTCHA-block.")
    print("Optional: 'scholar auth --email you@example.com' joins the faster "
          "polite pool.")
    print("Polite-pool contact currently: %s" % (MAILTO or "(unset)"))
    return 0


# --------------------------------------------------------------------------- #
def main(argv=None):
    argv = argv if argv is not None else sys.argv[1:]
    p = argparse.ArgumentParser(prog="scholar", add_help=True)
    sub = p.add_subparsers(dest="cmd", required=True)

    for name in ("search", "lookup"):
        sp_ = sub.add_parser(name)
        sp_.add_argument("query")
        sp_.add_argument("--json", action="store_true")
        sp_.add_argument("--bibtex", action="store_true")
        sp_.add_argument("--title-only", action="store_true")
        sp_.add_argument("--download", action="store_true",
                         help="Download open-access PDFs for the results")
        sp_.add_argument("--output-dir", default=None,
                         help="Directory for --download (default: ./scholar-pdfs)")
        sp_.add_argument("-c", "--count", type=int, default=10)

    c = sub.add_parser("cite")
    c.add_argument("ids", nargs="+", help="OpenAlex ids (W...), DOIs, or doi.org URLs")
    c.add_argument("--json", action="store_true")

    d = sub.add_parser("download")
    d.add_argument("url")
    d.add_argument("--output", default=None)

    a = sub.add_parser("auth")
    a.add_argument("--email", default=None, help="Contact email for OpenAlex polite pool")

    args = p.parse_args(argv)
    try:
        if args.cmd in ("search", "lookup"):
            return _run_search(args.query, args.count, args.bibtex, args.json,
                               title_only=args.title_only,
                               download=args.download, dest_dir=args.output_dir)
        if args.cmd == "cite":
            return _run_cite(args.ids, args.json)
        if args.cmd == "download":
            return _run_download(args.url, args.output)
        if args.cmd == "auth":
            return _run_auth(email=args.email)
    except urllib.error.HTTPError as e:
        sys.stderr.write("ERROR: OpenAlex HTTP %s for request\n" % e.code)
        return 2
    except urllib.error.URLError as e:
        sys.stderr.write("ERROR: network error: %s\n" % e.reason)
        return 2
    return 1


if __name__ == "__main__":
    sys.exit(main())
