"""Rule-based labels: task, type, training, method. Edit data/overrides.json to correct a paper.

Order matters: the first rule that matches wins. Each rule is (key, regex).
"""
import re

TRAINING = {
    "supervised": ("Supervised", "Trained on human-annotated triplets: reference, modification text, target."),
    "synthetic": ("Weakly, semi- or few-shot supervised", "Trained on generated, mined or few labelled triplets instead of a full annotated set."),
    "zeroshot": ("Zero-shot, with training", "Learns from images, captions or text alone, then composes at test time without labelled triplets."),
    "trainingfree": ("Training-free", "No parameters are learned. Frozen models do all the work."),
    "resource": ("Benchmarks and surveys", "Datasets, evaluation studies and literature reviews."),
    "unsorted": ("Not yet sorted", "The abstract does not say how the method is trained, or none is available."),
}

METHODS = {
    # supervised
    "fusion": "Feature fusion and composition",
    "alignment": "Representation alignment and matching",
    "vlmtune": "Fine-tuned vision-language models",
    "mllm": "Multimodal LLM based",
    "robust": "Noise and uncertainty",
    "interactive": "Multi-turn and interactive",
    # zero-shot with training
    "inversion": "Textual inversion (image to pseudo-word)",
    "textonly": "Language-only training",
    "pretrain": "Self-supervised pre-training and adapters",
    # synthetic
    "synthesis": "Triplet synthesis",
    "fewshot": "Few-shot and semi-supervised learning",
    # training-free
    "embedding": "Embedding or score fusion",
    "caption": "Caption, then edit with an LLM",
    "description": "Target description by a multimodal LLM",
    "imagined": "Imagined target image",
    "rerank": "Re-ranking, verification and agents",
    "plugin": "Plug-ins and test-time adjustment",
    # resources
    "benchmark": "Benchmarks and datasets",
    "survey": "Surveys",
    "analysis": "Analysis, tools and attacks",
    "other": "Other",
}

ALLOWED = {
    "supervised": ["fusion", "alignment", "vlmtune", "mllm", "robust", "interactive", "other"],
    "synthetic": ["synthesis", "fewshot", "mllm", "other"],
    "zeroshot": ["inversion", "textonly", "pretrain", "mllm", "other"],
    "trainingfree": ["embedding", "caption", "description", "imagined", "rerank", "plugin", "other"],
    "resource": ["benchmark", "survey", "analysis"],
    "unsorted": ["other"],
}

R = lambda p: re.compile(p, re.I | re.S)

RELEVANT = R(
    r"compos(ed|itional)[- ](\w+[- ]){0,3}?(retriev|search)"
    r"|(text|language|sentence|attribute|caption)[- ](guided|conditioned|based|driven)[- ](\w+[- ]){0,2}?(image|video|fashion)[- ](\w+[- ])?(retriev|search)"
    r"|(image|video)[- ](retriev\w*|search) (with|using|via|by) (\w+ ){0,3}?(text|language|linguistic|attribute|modif)\w*"
    r"|text(ual)?[- ]feedback|modif(ication|ying) text|fashion-?iq|\bcirr\b|\bcirco\b|covr\b|egocvr"
    r"|composed (query|queries)|image[- ]text compos|composing text and image|\bCIR\b.{0,80}retriev")
# A paper must also look like visual retrieval.
VISUAL = R(r"\b(image|images|video|videos|visual|fashion|photo|pose|motion|sketch|multi-?modal)\b")
RETRIEVAL = R(r"retriev|\bsearch\b|ranking|\bCIR\b")
# Strong signal: the topic is in the title.
TITLE = R(
    r"compos\w*[- ](\w+[- ]){0,4}?(retriev|search)|\bco?[- ]?cir\b|\bcir\b|covr|cvr\b|fashion-?iq"
    r"|(text|language|dialog|attribute|sentence)[- ](guided|conditioned|driven)[- ](\w+[- ]){0,2}?(image|video|fashion)[- ](\w+[- ])?(retriev|search)"
    r"|(image|video|fashion)[- ](\w+[- ])?(retriev\w*|search) (with|using|via|by|from|through) (\w+[- ]){0,4}?(text|language|linguistic|feedback|modif|dialog)"
    r"|text(ual)?[- ]feedback|compos\w* (text and image|image and text|image[- ]text|quer)")
CORE = R(r"composed[- ](\w+[- ]){0,3}?retriev|compositional (image|video|visual) retriev|image retrieval (with|using) text(ual)? feedback"
         r"|text[- ]guided image retriev|retriev\w* .{0,60}reference (image|video).{0,120}(text|modif)")

VIDEO = R(r"compos\w*[- ](\w+[- ]){0,3}?(video|moment\b|motion)|covr|egocvr|\bcvr\b|video[- ](\w+[- ])?retriev\w* with")
DOMAINS = [
    ("Remote sensing", R(r"remote[- ]sensing|earth observation|satellite|aerial")),
    ("Person", R(r"person (retriev|re-?id|search)|pedestrian")),
    ("Fashion", R(r"\bfashion(?!-?\s?iq)|garment|clothing|outfit")),
    ("Medical", R(r"medical|patholog|radiolog|clinical")),
    ("Sketch", R(r"\bsketch")),
    ("Pose and motion", R(r"pose retriev|motion retriev|human motion|human pose")),
    ("Egocentric", R(r"egocentric|\bego4d|egocvr")),
    ("Cultural heritage", R(r"thangka|cultural heritage|\bglam\b|museum|historical image")),
]


def labels(title, abstract):
    t, a = title, abstract or ""
    full = f"{t}. {a}"
    task = "video" if VIDEO.search(t) or (VIDEO.search(full) and re.search(r"video|\bmoment\b", t, re.I)) else "image"
    if task == "image" and re.search(r"composed video retriev|\bcovr\b", a, re.I):
        task = "both"
    domains = [n for n, r in DOMAINS if r.search(full)]
    training, method = _training(t, a, full)
    return {"task": task, "domains": domains, "training": training, "method": method}


def _training(t, a, full):
    has = lambda p, s=full: re.search(p, s, re.I | re.S)
    if has(r"\bsurvey\b|\breview of\b|: a review", t):
        return "resource", "survey"
    if has(r"benchmark(?!s)|dataset|\bevaluat(ion|ing)\b|corpus for|: a new task", t) and not has(r"without|dataset-free", t):
        return "resource", "benchmark"
    if has(r"\battack|backdoor|analysis\b|reproduc|user interface|demo\b", t):
        return "resource", "analysis"
    tf = has(r"training[- ]free|without (any |additional |further |extra )?(training|fine-?tuning)|no (additional |extra )?training|zero training|test[- ]time|plug[- ]and[- ]play|post[- ]hoc")
    zs = has(r"zero[- ]shot")
    if has(r"training[- ]free") or (tf and zs):
        return "trainingfree", _free(has, t)
    synth = has(r"synthe(tic|si[sz])\w*[^.]{0,60}(triplet|data|quer|caption)|pseudo[- ]?triplet|(generat|construct|min)\w*[^.]{0,60}triplet|triplet[^.]{0,40}(generat|synthe|construct)|automatic\w* (data|triplet|construct)")
    if has(r"few[- ]shot|semi[- ]supervised|weakly[- ]supervised|self[- ]training"):
        return "synthetic", "fewshot"
    if zs:
        if has(r"textual inversion|pseudo[- ]?(word|token)|mapping (network|image|picture)|image[- ]to[- ]word|\w+-I2W|word embedding|inversion"):
            return "zeroshot", "inversion"
        if has(r"(language|text|caption)[- ]only (training|data|supervis)|only (language|text)\b[^.]{0,30}train"):
            return "zeroshot", "textonly"
        if synth:
            return "synthetic", "synthesis"
        if has(r"\btrain|fine-?tun|pre-?train|learnable|adapter|distill|self-supervis|\blearn"):
            return "zeroshot", "mllm" if has(r"MLLM|multimodal large language|large multimodal") else "pretrain"
        if has(r"LLM|large language|chain[- ]of[- ]thought|GPT|agent|caption"):
            return "trainingfree", _free(has, t)
        return "zeroshot", "other"
    if synth and has(r"synthe|pseudo|generat|automatic", t):
        return "synthetic", "synthesis"
    if has(r"multi-?turn|conversation|dialog|interactive|iterative feedback", t):
        return "supervised", "interactive"
    if has(r"nois[ye]|uncertain|probabilis|robust|ambigu|false negative", t):
        return "supervised", "robust"
    if not a and not has(r"fusion|align|match|compos\w+ learning|network|learning|embedding|fine-?tun|attention", t):
        return "unsorted", "other"
    if has(r"MLLM|multimodal large language|large multimodal|\bLMM|large vision-language|large language"):
        return "supervised", "mllm"
    if has(r"nois[ye] (triplet|correspond)|uncertain|probabilistic"):
        return "supervised", "robust"
    if has(r"\bCLIP\b|\bBLIP|vision[- ]language (pre|model)|prompt (tun|learn)|foundation model|pre-?trained"):
        return "supervised", "vlmtune"
    if has(r"fusion|fuse|compos(er|ition) (module|network)|gating|residual|attention|transformer"):
        return "supervised", "fusion"
    if has(r"align|match|contrastive|metric learning|similarity|consisten"):
        return "supervised", "alignment"
    return ("supervised", "other") if a else ("unsorted", "other")


def _free(has, t):
    if has(r"re-?rank|verif|agent|critic|iterative refine|self-reflect"):
        return "rerank"
    if has(r"(generat|synthe|imagin|edit)\w*[^.]{0,50}(proxy|target|mental|pseudo)[- ]?(target )?image|imagin|diffusion|paracosm|proxy image|text-to-image"):
        return "imagined"
    if has(r"plug[- ]and[- ]play|post[- ]hoc|plug-?in|test[- ]time"):
        return "plugin"
    if has(r"chain[- ]of[- ]thought|MLLM|multimodal large language|large multimodal|large vision-language|LVLM|reason"):
        return "description"
    if has(r"LLM|large language|GPT|caption"):
        return "caption"
    return "embedding"


def relevant(title, abstract):
    full = f"{title}. {abstract or ''}"
    if re.search(r"composed (\w+[- ]){0,3}?retriev|zero-shot compositional retriev", title, re.I):
        return True
    if not (VISUAL.search(full) and RETRIEVAL.search(full)):
        return False
    return bool(TITLE.search(title) or CORE.search(full))
