"""Fetch paper metadata from arXiv and Crossref. Standard library only."""
import json, os, re, time, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET

UA = "composed-retrieval-papers/1.0 (GitHub Actions; daily literature index)"
NS = {"a": "http://www.w3.org/2005/Atom", "x": "http://arxiv.org/schemas/atom",
      "o": "http://a9.com/-/spec/opensearch/1.1/"}

# Phrases searched on arXiv (title, abstract, comments).
PHRASES = [
    "composed image retrieval", "composed video retrieval", "composed retrieval",
    "composed multi-modal retrieval", "composed multimodal retrieval",
    "compositional image retrieval", "compositional video retrieval",
    "composed query image retrieval", "composed person retrieval", "composed pose retrieval",
    "composed moment retrieval", "composed fashion retrieval", "composed fashion image retrieval",
    "composed query retrieval", "composed visual retrieval", "composed object retrieval",
    "text-guided image retrieval", "text-conditioned image retrieval",
    "image retrieval with text feedback", "image retrieval with text modification",
    "language-guided image retrieval", "text feedback image retrieval",
    "FashionIQ", "Fashion-IQ", "CIRCO dataset", "WebVid-CoVR", "EgoCVR", "modification text",
]


class SourceError(RuntimeError):
    pass


def get(url, tries=8, timeout=60, wait=15):
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return r.read()
        except urllib.error.HTTPError as e:
            err = e
            if e.code not in (429, 500, 502, 503, 504):
                raise SourceError(f"{e.code} for {url}") from e
        except (OSError, TimeoutError) as e:
            err = e
        if i < tries - 1:
            time.sleep(min(wait * (i + 1), 90))
    raise SourceError(f"gave up on {url}: {err}")


def clean(s):
    return re.sub(r"\s+", " ", s or "").strip()


def parse_entry(e):
    raw = e.findtext("a:id", "", NS)
    m = re.search(r"abs/(.+?)(?:v\d+)?$", raw)
    if not m or not clean(e.findtext("a:title", "", NS)):
        return None
    cat = e.find("x:primary_category", NS)
    return {
        "arxiv": m.group(1),
        "title": clean(e.findtext("a:title", "", NS)),
        "authors": [clean(a.findtext("a:name", "", NS)) for a in e.findall("a:author", NS)],
        "abstract": clean(e.findtext("a:summary", "", NS)),
        "date": e.findtext("a:published", "", NS)[:10],
        "revised": e.findtext("a:updated", "", NS)[:10],
        "category": cat.get("term") if cat is not None else "",
        "comment": clean(e.findtext("x:comment", "", NS)),
        "journal_ref": clean(e.findtext("x:journal_ref", "", NS)),
        "doi": clean(e.findtext("x:doi", "", NS)),
    }


def arxiv_query(params):
    url = "https://export.arxiv.org/api/query?" + urllib.parse.urlencode(params)
    try:
        root = ET.fromstring(get(url))
    except ET.ParseError as e:
        raise SourceError(f"arXiv sent a page that is not XML: {e}") from e
    total = int(root.findtext("o:totalResults", "0", NS))
    return total, [p for p in map(parse_entry, root.findall("a:entry", NS)) if p]


def arxiv_search(limit=None):
    """Newest first within each group of phrases. limit=None walks every page."""
    out, failed = {}, None
    for g in range(0, len(PHRASES), 7):  # short queries: arXiv is slow on long ones
        q = " OR ".join(f'all:"{p}"' for p in PHRASES[g:g + 7])
        start, size = 0, min(limit or 100, 100)
        while True:
            try:
                total, page = arxiv_query({"search_query": q, "start": start, "max_results": size,
                                           "sortBy": "submittedDate", "sortOrder": "descending"})
            except SourceError as e:  # keep what the other groups return; tomorrow's run overlaps this one
                failed = e
                break
            out.update((p["arxiv"], p) for p in page)
            start += size
            time.sleep(5)
            if start >= total or not page or (limit and start >= limit):
                break
    if not out and failed:
        raise failed
    if not out:
        raise SourceError("arXiv returned no results for a query that always has some")
    return list(out.values())


def arxiv_ids(ids):
    out = []
    for i in range(0, len(ids), 50):
        out += arxiv_query({"id_list": ",".join(ids[i:i + 50]), "max_results": 50})[1]
        time.sleep(4)
    return out


def norm(t):
    return re.sub(r"[^a-z0-9]+", " ", t.lower()).strip()


def crossref_match(title, first_author):
    """Published version of a preprint: exact title and same first-author surname, or None."""
    url = "https://api.crossref.org/works?" + urllib.parse.urlencode({
        "query.bibliographic": f"{title} {first_author}", "rows": 5,
        "select": "DOI,title,subtitle,author,container-title,short-container-title,type,issued,"
                  "volume,issue,page,publisher,event"})
    surname = norm(first_author).split()[-1] if norm(first_author) else ""
    for it in json.loads(get(url, tries=4, wait=5))["message"]["items"]:
        if it.get("type") not in ("proceedings-article", "journal-article", "book-chapter"):
            continue
        t = (it.get("title") or [""])[0]
        full = t + " " + (it.get("subtitle") or [""])[0]
        if norm(title) not in (norm(t), norm(full)):
            continue
        fam = norm(((it.get("author") or [{}])[0]).get("family", ""))
        if surname and fam and surname not in fam.split():
            continue
        return it
    return None
