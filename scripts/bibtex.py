"""BibTeX in the style of Google Scholar, built from arXiv and Crossref records."""
import html, re, unicodedata

STOP = {"a", "an", "the", "on", "of", "for", "in", "to", "and", "with", "from", "is", "are", "at", "by", "via"}
PARTICLES = {"van", "von", "de", "der", "den", "del", "della", "di", "da", "dos", "du", "la", "le", "bin", "ibn", "al", "el", "ter", "ten"}

SHORT = [  # full container name -> (short label, is workshop)
    (r"Computer Vision and Pattern Recognition.*FINDINGS", "CVPR Findings"),
    (r"Computer Vision and Pattern Recognition Workshops", "CVPRW"),
    (r"Conference on Computer Vision and Pattern Recognition", "CVPR"),
    (r"International Conference on Computer Vision Workshops", "ICCVW"),
    (r"International Conference on Computer Vision", "ICCV"),
    (r"ECCV \d+ Workshops", "ECCVW"), (r"\bECCV\b", "ECCV"), (r"\bACCV\b", "ACCV"),
    (r"Winter Conference on Applications of Computer Vision", "WACV"),
    (r"British Machine Vision", "BMVC"),
    (r"Neural Information Processing Systems", "NeurIPS"),
    (r"AAAI Conference", "AAAI"), (r"Joint Conferences? on Artificial Intelligence", "IJCAI"),
    (r"^ECAI|\bECAI \d", "ECAI"),
    (r"International Conference on Multimedia Retrieval", "ICMR"),
    (r"Conference on Multimedia in Asia|Multimedia Asia", "MM Asia"),
    (r"ACM International Conference on Multimedia", "ACM MM"),
    (r"SIGIR", "SIGIR"), (r"SIGKDD", "KDD"), (r"ACM Web Conference", "WWW"),
    (r"Information and Knowledge Management", "CIKM"),
    (r"Findings of the Association for Computational Linguistics:? ?EMNLP", "EMNLP Findings"),
    (r"Findings of the Association for Computational Linguistics:? ?NAACL", "NAACL Findings"),
    (r"Findings of the Association for Computational Linguistics", "ACL Findings"),
    (r"North American Chapter", "NAACL"),
    (r"Annual Meeting of the Association for Computational Linguistics", "ACL"),
    (r"Empirical Methods in Natural Language", "EMNLP"),
    (r"Acoustics, Speech", "ICASSP"), (r"Multimedia and Expo Workshops", "ICMEW"),
    (r"Multimedia and Expo", "ICME"), (r"Joint Conference on Neural Networks", "IJCNN"),
    (r"Conference on Image Processing", "ICIP"), (r"International Conference on Pattern Recognition", "ICPR"),
    (r"^Advanced Intelligent Computing|International\s+Conference on Intelligent Computing", "ICIC"),
    (r"^Neural Information Processing$", "ICONIP"), (r"^Artificial Neural Networks and Machine Learning", "ICANN"),
    (r"Intelligent Cross-Data Analysis", "ICDAR Workshop, ICMR"), (r"Generative Models Meet Multimodal", "LGM3A Workshop, ACM MM"),
    (r"heritAge Contents", "SUMAC Workshop, ACM MM"), (r"^IEEE Transactions on Knowledge", "IEEE TKDE"),
    (r"Content-Based Multimedia Indexing", "CBMI"), (r"Systems, Man,? and Cybernetics", "SMC"),
    (r"Geoscience and Remote Sensing Symposium", "IGARSS"), (r"Conference on Data Mining", "ICDM"),
    (r"^IEEE Transactions on Multimedia", "IEEE TMM"), (r"^IEEE Transactions on Image Processing", "IEEE TIP"),
    (r"^IEEE Transactions on Pattern Analysis", "IEEE TPAMI"),
    (r"^IEEE Transactions on Circuits and Systems for Video", "IEEE TCSVT"),
    (r"^IEEE Transactions on Geoscience", "IEEE TGRS"),
    (r"^ACM Transactions on Multimedia", "ACM TOMM"), (r"^ACM Transactions on Information Systems", "ACM TOIS"),
]


def text(s):
    s = html.unescape(html.unescape(s or ""))
    s = re.sub(r"<su[bp]>\s*[‡†*]+\s*</su[bp]>", "", s)
    s = re.sub(r"\s*<su[bp]>\s*(.*?)\s*</su[bp]>\s*", r"\1", s, flags=re.S)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", s)).strip()


def short_venue(name):
    for pat, short in SHORT:
        if re.search(pat, name, re.I):
            return short
    m = re.search(r"\(([A-Z][A-Za-z0-9 -]{2,14})\)", name)
    return re.sub(r"\s+20\d\d$", "", m.group(1) if m else name)


def ascii_word(s):
    s = unicodedata.normalize("NFKD", s.replace("ł", "l").replace("ø", "o").replace("đ", "d").replace("Đ", "D"))
    return re.sub(r"[^a-z0-9]", "", s.encode("ascii", "ignore").decode().lower())


def last_first(name):
    if "," in name:
        return name
    parts = name.split()
    if len(parts) < 2:
        return name
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in PARTICLES:
        i -= 1
    return f"{' '.join(parts[i:])}, {' '.join(parts[:i])}"


def key(authors, year, title):
    last = ascii_word(last_first(authors[0]).split(",")[0]) if authors else "anon"
    words = [ascii_word(w) for w in re.split(r"[\s\-–—:/]+", title)]
    first = next((w for w in words if w and w not in STOP), "paper")
    return f"{last}{year}{first}"


def esc(s):
    return re.sub(r"(?<!\\)([&%#_])", r"\\\1", s)


def entry(p):
    """p needs title, authors, year; optionally pub (publication details), arxiv."""
    pub = p.get("pub") or {}
    f = [("title", esc(p["title"])),
         ("author", esc(" and ".join(map(last_first, p["authors"]))))]
    if pub.get("name"):
        kind = "article" if pub["kind"] == "journal" else "inproceedings"
        f.append(("journal" if kind == "article" else "booktitle", esc(pub["name"])))
        f += [(k, esc(str(pub[k]))) for k in ("volume", "number") if pub.get(k)]
        if pub.get("pages"):
            f.append(("pages", re.sub(r"\s*[-–—]+\s*", "--", pub["pages"])))
    elif p.get("arxiv"):
        kind = "article"
        f.append(("journal", f"arXiv preprint arXiv:{p['arxiv']}"))
    else:
        kind = "misc"
    f.append(("year", str(p["year"])))
    if pub.get("publisher"):
        f.append(("organization" if kind == "inproceedings" else "publisher", esc(pub["publisher"])))
    if p.get("doi"):
        f.append(("doi", p["doi"]))
    body = ",\n".join(f"  {k}={{{v}}}" for k, v in f)
    return f"@{kind}{{{key(p['authors'], p['year'], p['title'])},\n{body}\n}}"
