"""Suggest skills for a one-line request by plain keywords. No model.

  rank(text, skills, aliases) -> [(id, score)] best first; skills = {id: description}, aliases = {id: [phrase, ...]}

A skill is suggested only if the request has every word of its name, or every word of one of its aliases. Descriptions never
suggest a skill (they also mention what it is not for); they only order the ones that qualified.
"""
import json, re, unicodedata
from pathlib import Path


GREEK_END = re.compile(r"(.{3,}?)(ιου|ιων|ιοσ|ιο|ια|εισ|εων|εωσ|ου|ων|οσ|ησ|εσ|ασ|ισ|οι|αι|[αεηιουω])$")
QUOTES = "`'\"()[]<>«»,;:!?"


def no_paths(text):
    """A path or web address says where, not what: only its file type stays ("~/dev/omarchy-x/list.pdf" -> "pdf")."""
    out = []
    for t in text.split():
        p = t.lstrip(QUOTES).rstrip(QUOTES + ".")
        ext = re.search(r"\.(\w{2,5})$", p)
        if "/" in p and (p[0] in "~./" or "://" in p or p.count("/") > 1 or ext):   # "pdf/docx" is two words, not a path
            t = ext[1] if ext else ""
        out.append(t)
    return " ".join(out)


def words(text):
    """Lower case, no accents, light stemming, so "widgets" meets "widget" and "reviewing" meets "review"."""
    t = "".join(c for c in unicodedata.normalize("NFD", text.lower()) if unicodedata.category(c) != "Mn").replace("ς", "σ")
    out = []
    for w in re.findall(r"[^\W_]+", t):
        if not w.isascii():
            w = GREEK_END.sub(r"\1", w)[:9]       # πλάνο, πλάνα, πλάνου -> πλαν
        else:
            if w.endswith("ies") and len(w) > 5:
                w = w[:-3] + "y"
            elif re.search(r"(s|x|z|ch|sh)es$", w) and len(w) > 4:
                w = w[:-2]
            elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
                w = w[:-1]
            m = re.match(r"(.{3,}[^aeiou])(ing|ed)$", w)
            if m:
                w = m[1][:-1] if m[1][-1] == m[1][-2] and m[1][-1] not in "sl" else m[1]   # planning -> plan
            elif len(w) > 5 and w.endswith("e"):
                w = w[:-1]                       # create, created, creating -> creat
        out.append(w)
    return out


def describe(skill_md):
    """The description in a SKILL.md header, one line (plain, quoted and folded YAML forms)."""
    try:
        head = Path(skill_md).read_text(errors="replace").split("\n---", 1)[0]
    except OSError:
        return ""
    m = re.search(r"^description:[ \t]*(.*(?:\n[ \t]+.*)*)", head, re.M)
    if not m:
        return ""
    s = re.sub(r"\s+", " ", re.sub(r"^[>|][+-]?\s", "", m[1])).strip()
    return s[1:-1] if len(s) > 1 and s[0] == s[-1] and s[0] in "\"'" else s


def load_aliases(path):
    """{skill: [phrase, ...]} from a JSON file; a missing or broken file, or a wrong entry, counts as empty."""
    try:
        d = json.loads(Path(path).read_text())
        return {k: [a for a in v if isinstance(a, str)] for k, v in d.items() if isinstance(v, list)}
    except (OSError, ValueError, AttributeError):
        return {}


def rank(text, skills, aliases=None):
    q, out = set(words(no_paths(text))), []
    for s, desc in skills.items():
        phrases = {tuple(sorted(set(words(p)))) for p in [s, *(aliases or {}).get(s, [])]} - {()}
        hits = [p for p in phrases if q.issuperset(p)]
        if hits:                                 # a longer phrase says more; then more phrases; then the description
            out.append((s, max(map(len, hits)) + .1 * min(len(hits), 5) + .01 * min(len(q & set(words(desc[:300]))), 9)))
    return sorted(((s, round(v, 3)) for s, v in out), key=lambda x: (-x[1], x[0]))
