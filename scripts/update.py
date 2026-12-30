#!/usr/bin/env python3
"""Refresh data/papers.json from arXiv and Crossref.

  update.py            daily run: newest arXiv papers and recently indexed Crossref records
  update.py --full     walk the whole result list of both sources
  update.py --offline  no network: rebuild labels, BibTeX and feeds from data/records.json
"""
import argparse, datetime as dt, difflib, json, pathlib, re, sys, time, urllib.parse
from xml.sax.saxutils import escape

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import bibtex, classify, sources  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
CR_QUERIES = ["composed image retrieval", "zero-shot composed image retrieval", "composed video retrieval",
              "image retrieval with text feedback", "text-guided image retrieval",
              "compositional image retrieval", "composed retrieval multimodal"]
RECHECK_DAYS, MAX_LOOKUPS = 21, 40
TODAY = dt.datetime.now(dt.timezone.utc).date().isoformat()


def load(name, default):
    f = DATA / name
    return json.loads(f.read_text()) if f.exists() else default


def save(name, obj):
    (DATA / name).write_text(json.dumps(obj, ensure_ascii=False, indent=1, sort_keys=name != "papers.json") + "\n")


# ---------- turning source records into one shape ----------

def from_arxiv(a):
    return {"id": a["arxiv"], "arxiv": a["arxiv"], "title": bibtex.text(a["title"]), "authors": a["authors"],
            "abstract": a["abstract"], "date": a["date"], "comment": a.get("comment", ""),
            "journal_ref": a.get("journal_ref", ""), "category": a.get("category", "")}


def crossref_pub(it):
    names = [bibtex.text(n) for n in it.get("container-title") or []]
    name = names[-1] if names else ""
    kind = "journal" if it.get("type") == "journal-article" else "proceedings"
    if kind == "journal" and re.match(r"Proceedings of the", name):
        kind = "journal"
    return {"name": name, "short": bibtex.short_venue(name) if name else "", "kind": kind,
            "volume": it.get("volume", ""), "number": it.get("issue", ""), "pages": it.get("page", ""),
            "publisher": bibtex.text(it.get("publisher", "")), "doi": it["DOI"],
            "year": (it["issued"]["date-parts"][0] or [None])[0]}


def from_crossref(it):
    parts = [x for x in (it["issued"]["date-parts"][0] or []) if x]
    created = (it.get("created") or {}).get("date-time", "")[:10]
    issued = "-".join(f"{x:02d}" for x in parts)
    # The issue date can lie in the future; the index date says when it appeared.
    date = min(filter(None, [created, issued + "-01" * (3 - len(parts)) if parts else ""]), default=TODAY)
    title = bibtex.text((it.get("title") or [""])[0])
    sub = bibtex.text((it.get("subtitle") or [""])[0])
    if sub and sub.lower() not in title.lower():
        title = f"{title}: {sub}"
    r = {"id": it["DOI"].lower(), "title": title, "date": date, "doi": it["DOI"],
         "authors": [bibtex.text(f"{a.get('given', '')} {a['family']}") for a in it.get("author", []) if a.get("family")],
         "abstract": re.sub(r"^(Abstract|ABSTRACT)[:.\s]*", "", bibtex.text(it.get("abstract", "")))}
    if it.get("type") != "posted-content":
        r["pub"] = crossref_pub(it)
    return r


def same(a, b):
    """Is this the same paper under a slightly different title?"""
    ta, tb = sources.norm(a["title"]), sources.norm(b["title"])
    sa = {sources.norm(x).split()[-1] for x in a["authors"] if sources.norm(x)}
    sb = {sources.norm(x).split()[-1] for x in b["authors"] if sources.norm(x)}
    if not sa or not sb:
        return ta == tb
    overlap = len(sa & sb) / min(len(sa), len(sb))
    if ta == tb:
        return overlap >= .3
    return overlap >= .6 and difflib.SequenceMatcher(None, ta, tb).ratio() >= .8


def merge(records):
    """Fold Crossref records into the matching arXiv record; drop duplicate preprints."""
    order = sorted(records.values(), key=lambda r: ("arxiv" not in r, "pub" not in r, r["id"]))
    kept = []
    for r in order:
        hit = next((k for k in kept if same(k, r)), None)
        if not hit:
            kept.append(dict(r))
            continue
        old = hit.get("pub")
        if r.get("pub") and (not old or (old["short"] == old["name"] and r["pub"]["short"] != r["pub"]["name"])):
            hit["pub"], hit["doi"] = r["pub"], r["doi"]
        if not hit.get("abstract"):
            hit["abstract"] = r.get("abstract", "")
        hit["date"] = min(hit["date"], r["date"])
        hit.setdefault("also", []).append(r["id"])
    return kept


VENUES = (r"CVPR|ICCV|ECCV|WACV|ACCV|BMVC|NeurIPS|ICLR|ICML|AAAI|IJCAI|SIGIR|ACM ?MM|MM|ICMR|ICME|ICASSP|ICIP|ICPR|"
          r"EMNLP|NAACL|EACL|ACL|COLING|KDD|WWW|CIKM|WSDM|ECIR|TMLR|TPAMI|TIP|TMM|TOMM|TCSVT|TOIS")
FULL = {"ICLR": "International Conference on Learning Representations", "ICML": "International Conference on Machine Learning",
        "TMLR": "Transactions on Machine Learning Research", "NeurIPS": "Advances in Neural Information Processing Systems",
        "AAAI": "Proceedings of the AAAI Conference on Artificial Intelligence",
        "CVPR": "Proceedings of the IEEE/CVF Conference on Computer Vision and Pattern Recognition",
        "ICCV": "Proceedings of the IEEE/CVF International Conference on Computer Vision",
        "ECCV": "European Conference on Computer Vision", "ACCV": "Proceedings of the Asian Conference on Computer Vision",
        "WACV": "Proceedings of the IEEE/CVF Winter Conference on Applications of Computer Vision",
        "BMVC": "Proceedings of the British Machine Vision Conference",
        "ACL": "Proceedings of the Annual Meeting of the Association for Computational Linguistics",
        "EMNLP": "Proceedings of the Conference on Empirical Methods in Natural Language Processing",
        "SIGIR": "Proceedings of the International ACM SIGIR Conference on Research and Development in Information Retrieval",
        "ACM MM": "Proceedings of the ACM International Conference on Multimedia", "WWW": "Proceedings of the ACM Web Conference",
        "ICMR": "Proceedings of the International Conference on Multimedia Retrieval",
        "ICME": "IEEE International Conference on Multimedia and Expo",
        "ICASSP": "IEEE International Conference on Acoustics, Speech and Signal Processing",
        "TPAMI": "IEEE Transactions on Pattern Analysis and Machine Intelligence", "TIP": "IEEE Transactions on Image Processing",
        "TMM": "IEEE Transactions on Multimedia", "TCSVT": "IEEE Transactions on Circuits and Systems for Video Technology",
        "TOMM": "ACM Transactions on Multimedia Computing, Communications, and Applications", "TOIS": "ACM Transactions on Information Systems"}


def comment_venue(r):
    """'Accepted to CVPR 2026' in the arXiv comment, when no publisher record exists yet."""
    c = f"{r.get('journal_ref', '')} {r.get('comment', '')}"
    if re.search(r"submitted to|under review|rejected", c, re.I):
        return None
    m = re.search(rf"\b({VENUES})\b[\s'’`,-]*((?:Findings|Workshops?|Main)?)[\s'’`,-]*(20\d\d|\d\d)?\b", c)
    if not m or not (m.group(3) or re.search(r"accept|appear|publish|camera|present|oral|poster|spotlight", c, re.I)):
        return None
    year = m.group(3) or r["date"][:4]
    year = int(year if len(year) == 4 else "20" + year)
    s = {"MM": "ACM MM", "ACMMM": "ACM MM"}.get(m.group(1), m.group(1))
    extra = " " + m.group(2) if m.group(2) and m.group(2) != "Main" else ""
    if re.search(r"workshop", c, re.I) and not extra:
        extra = " Workshop"
    journal = s in ("TMLR", "TPAMI", "TIP", "TMM", "TOMM", "TCSVT", "TOIS")
    return {"name": FULL.get(s, s) + extra, "short": {"TPAMI": "IEEE ", "TIP": "IEEE ", "TMM": "IEEE ", "TCSVT": "IEEE ", "TOMM": "ACM ", "TOIS": "ACM "}.get(s, "") + s + extra, "kind": "journal" if journal else "proceedings",
            "year": year, "from_comment": True}


def plain(a):
    """LaTeX punctuation and simple markup in arXiv abstracts, as ordinary text."""
    a = re.sub(r"\\(?:textit|textbf|emph|texttt|textsc|text)\{([^{}]*)\}", r"\1", a)
    a = a.replace("``", "\u201c").replace("''", "\u201d").replace("---", "\u2014").replace("\\%", "%").replace("\\&", "&")
    return re.sub(r"\$\s*([\w.,%+\-\s]*?)\s*\$", r"\1", a)


def code_link(r):
    m = re.search(r"https?://(?:www\.)?(github\.com/[\w.-]+/[\w.-]+|[\w-]+\.github\.io(?:/[\w.-]+)*|huggingface\.co/[\w./-]+)",
                  f"{r.get('abstract', '')} {r.get('comment', '')}")
    return "https://" + m.group(1).rstrip("./") if m else ""


# ---------- network steps ----------

def crossref_search(full):
    out = []
    since = (dt.date.today() - dt.timedelta(days=10)).isoformat()
    for q in CR_QUERIES:
        for off in ((0, 200) if full else (0,)):
            url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
                "query.title": q, "rows": 200 if full else 60, "offset": off,
                "filter": "from-pub-date:2018" + ("" if full else f",from-created-date:{since}")})
            for it in json.loads(sources.get(url, tries=4, wait=5))["message"]["items"]:
                if it.get("type") in ("journal-article", "proceedings-article", "book-chapter", "posted-content") \
                        and it.get("title") and it.get("author"):
                    out.append(it)
            time.sleep(1)
    return out


def fetch(records, full, extra, status):
    new = 0

    def take(r):
        nonlocal new
        old = records.get(r["id"])
        if not old:
            new += 1
        records[r["id"]] = {**(old or {}), **{k: v for k, v in r.items() if v}, "first_seen": (old or {}).get("first_seen", TODAY)}

    def step(name, fn):
        try:
            fn()
            status[name] = {"ok": True, "checked": TODAY}
        except Exception as e:  # one source failing must not lose the other
            print(f"::warning::{name}: {e}")
            status[name] = {"ok": False, "checked": (status.get(name) or {}).get("checked", ""), "error": str(e)[:200]}

    def arxiv():
        for a in sources.arxiv_search(None if full else 50):
            if classify.relevant(a["title"], a["abstract"]):
                take(from_arxiv(a))

    def hand_picked():
        want = [i for i in extra.get("arxiv", []) if i not in records]
        for a in sources.arxiv_ids(want) if want else []:
            take(from_arxiv(a))
        for doi in extra.get("doi", []):
            if doi.lower() not in records:
                url = "https://api.crossref.org/works/" + urllib.parse.quote(doi)
                take(from_crossref(json.loads(sources.get(url, tries=4, wait=5))["message"]))
                time.sleep(.5)

    def crossref():
        for it in crossref_search(full):
            r = from_crossref(it)
            if classify.relevant(r["title"], r["abstract"]):
                take(r)

    def published():
        """Has a preprint been published since we last looked?"""
        cutoff = (dt.date.today() - dt.timedelta(days=RECHECK_DAYS)).isoformat()
        have = {i for m in merge(records) if m.get("pub") for i in [m["id"], *m.get("also", [])]}
        todo = [r for r in records.values() if r.get("arxiv") and r["id"] not in have and r.get("looked_up", "") < cutoff]
        todo.sort(key=lambda r: (r.get("looked_up", ""), r["date"]))
        for r in todo[:None if full else MAX_LOOKUPS]:
            it = sources.crossref_match(r["title"], r["authors"][0] if r["authors"] else "")
            r["looked_up"] = TODAY
            if it:
                r["pub"], r["doi"] = crossref_pub(it), it["DOI"]
            time.sleep(.3)

    step("arXiv", arxiv)
    step("Hand-picked papers", hand_picked)
    step("Crossref", crossref)
    step("Crossref (publication check)", published)
    return new


# ---------- output ----------

def venue_name(pub):
    """Full venue name, or nothing when the short label already says it."""
    n = re.sub(r"\s*\([A-Z][^()]*\)\s*$", "", pub.get("name", ""))
    n = re.sub(r"^(?:[A-Z]+ )?20\d\d (?:- 20\d\d )?|^Proceedings of the 20\d\d ", "", n)
    n = re.sub(r"^Computer Vision \u2013 (?=[A-Z]{4})", "", n)
    if n.startswith("ECCV"):
        n = n.replace("ECCV", "European Conference on Computer Vision")
    if n.startswith("ACCV"):
        n = n.replace("ACCV", "Asian Conference on Computer Vision")
    n = re.sub(r"\s+20\d\d$", "", n)
    return "" if n == pub.get("short") else n[:1].upper() + n[1:]


def build(records, overrides):
    papers, keys = [], {}
    ranks = load("venues.json", {})
    manual = {m["id"]: m for m in load("extra.json", {}).get("manual", [])}
    for r in merge({**records, **manual}):
        fix = {}
        for i in [r["id"], *r.get("also", [])]:
            fix.update(overrides.get(i, {}))
        if fix.get("hide"):
            continue
        r.update({k: fix[k] for k in ("title", "abstract", "code", "pub") if k in fix})
        if not r.get("pub"):
            v = comment_venue(r)
            if v:
                r["pub"] = v
        pub = r.get("pub") or {}
        if pub.get("doi"):  # publisher record: apply the current abbreviations
            pub["short"] = bibtex.short_venue(pub["name"])
        r["year"] = pub.get("year") or int(r["date"][:4])
        lab = classify.labels(r["title"], r.get("abstract", ""))
        lab.update({k: fix[k] for k in ("task", "domains", "training", "method") if k in fix})
        assert lab["method"] in classify.ALLOWED[lab["training"]], (r["id"], lab)
        links = {}
        if r.get("arxiv"):
            links["arxiv"] = f"https://arxiv.org/abs/{r['arxiv']}"
            links["pdf"] = f"https://arxiv.org/pdf/{r['arxiv']}"
        if fix.get("pdf") or r.get("pdf"):
            links["pdf"] = fix.get("pdf") or r["pdf"]
        if r.get("doi"):
            links["doi"] = f"https://doi.org/{r['doi']}"
        if fix.get("url") or r.get("url"):
            links["page"] = fix.get("url") or r["url"]
        if r.get("code") or code_link(r):
            links["code"] = r.get("code") or code_link(r)
        links["scholar"] = "https://scholar.google.com/scholar?" + urllib.parse.urlencode({"q": f'"{r["title"]}"'})
        bib = bibtex.entry(r)
        k = re.match(r"@\w+\{([^,]+)", bib).group(1)
        n = keys[k] = keys.get(k, 0) + 1
        if n > 1:  # keep citation keys unique
            bib = bib.replace("{" + k + ",", "{" + k + chr(96 + n) + ",", 1)
        papers.append({"id": r["id"], "title": r["title"], "authors": r["authors"], "abstract": plain(r.get("abstract", "")),
                       "date": r["date"], "year": r["year"], "added": r.get("first_seen", TODAY),
                       "venue": (f"{pub['short']} {r['year']}" if pub.get("short") else
                                 f"arXiv {r['year']}" if r.get("arxiv") else f"Preprint {r['year']}"),
                       "venue_name": venue_name(pub), "rank": ranks.get(pub.get("short", ""), {}),
                       "published": bool(pub.get("short")), "links": links, "bibtex": bib,
                       "checked": bool({"training", "method"} & set(fix)), **lab})
    papers.sort(key=lambda p: (p["date"], p["id"]), reverse=True)
    return papers


def feed(papers, site):
    items = "".join(
        f"<item><title>{escape(p['title'])}</title><link>{escape(next(iter(p['links'].values())))}</link>"
        f"<guid isPermaLink=\"false\">{escape(p['id'])}</guid>"
        f"<pubDate>{dt.date.fromisoformat(p['added']).strftime('%a, %d %b %Y')} 00:00:00 GMT</pubDate>"
        f"<description>{escape(classify.TRAINING[p['training']][0] + ' / ' + classify.METHODS[p['method']] + '. ' + p['abstract'])}</description></item>\n"
        for p in sorted(papers, key=lambda p: (p["added"], p["date"]), reverse=True)[:40])
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<rss version="2.0"><channel><title>Composed Retrieval Index</title>'
            f"<link>{escape(site)}</link><description>New papers on composed image and video retrieval</description>\n{items}</channel></rss>\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--offline", action="store_true")
    ap.add_argument("--site", default="")
    a = ap.parse_args()
    records, status = load("records.json", {}), load("status.json", {}).get("sources", {})
    before = set(records)
    if not a.offline:
        fetch(records, a.full, load("extra.json", {}), status)
        if not any(s["ok"] for s in status.values()):
            sys.exit("Every source failed; leaving the data as it was.")
    papers = build(records, load("overrides.json", {}))
    old = load("papers.json", {}).get("papers", [])
    if old and len(papers) < .9 * len(old):
        sys.exit(f"Paper count fell from {len(old)} to {len(papers)}; refusing to write.")
    save("records.json", records)
    updated = load("status.json", {}).get("updated", "") if a.offline else dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
    save("status.json", {"updated": updated, "sources": status})
    save("papers.json", {"updated": updated or TODAY,
                         "training": {k: {"name": n, "about": d, "methods": classify.ALLOWED[k]} for k, (n, d) in classify.TRAINING.items()},
                         "methods": classify.METHODS, "papers": papers})
    (DATA / "papers.bib").write_text("\n\n".join(p["bibtex"] for p in papers) + "\n")
    (ROOT / "feed.xml").write_text(feed(papers, a.site))
    print(f"{len(papers)} papers, {len(set(records) - before)} new records")


if __name__ == "__main__":
    main()
