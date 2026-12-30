"""What a visitor's text is flagged for, before the owner reads it: insults, accusations, links, ways to be contacted.

Nothing is refused here. Every experience waits for the owner (finops_submit.experience), and a flag only says where
to look, so a wrong one costs a glance and a missed one is still read. The text is flattened before it is matched:
Arabic forms of Persian letters, half-spaces, vowel marks, stretched and repeated letters and spaced-out words all
come down to the same string, and words written in Latin letters ("dozd") have their own entries.

The owner adds words without a release: one a line in the state folder's experience-words.txt.
"""

from __future__ import annotations

import re
from pathlib import Path

FLAGS = ("word", "accusation", "link", "contact")

# insults and swearing: Persian, Persian in Latin letters, English
WORDS = (
    "احمق", "ابله", "بیشعور", "بیشرف", "کثافت", "عوضی", "آشغال", "مزخرف", "لعنتی", "حرومزاده", "حرامزاده",
    "پدرسگ", "پفیوز", "دیوث", "لاشی", "جاکش", "جنده", "قحبه", "کونی", "کسکش", "کصکش", "کسخل", "کصخل", "کیر", "کیری",
    "گوه", "ریدم", "ریدن", "ریدین", "شاشیدم",
    "ahmagh", "ablah", "bishoor", "bishour", "bisharaf", "kesafat", "avazi", "ashghal", "mozakhraf", "lanati",
    "haroomzade", "haromzade", "haramzade", "pedarsag", "dayus", "lashi", "jakesh", "jende", "kooni", "koskesh",
    "kir", "kiri", "goh", "ridam",
    "fuck", "shit", "bitch", "asshole", "bastard", "idiot",
)
# a claim that a company cheats: it may be true, and it is the line the owner has to weigh
ACCUSATIONS = (
    "کلاهبردار", "دزد", "شیاد", "دروغگو", "متقلب", "تقلب", "فریبکار", "کلاش",
    "kolahbardar", "dozd", "shayad", "doroughgoo", "dorooghgoo", "scam", "fraud", "thief", "liar",
)

_DROPPED = dict.fromkeys(map(ord, "\u200c\u200d\u200e\u200f\u202a\u202b\u202c\u2066\u2067\u2068\u2069\u0640"))
_MARKS = re.compile(r"[\u064b-\u065f\u0670]")
_LETTERS = str.maketrans({"ي": "ی", "ى": "ی", "ئ": "ی", "ك": "ک", "ة": "ه", "ۀ": "ه", "أ": "ا", "إ": "ا", "ؤ": "و"})
_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "01234567890123456789")
_SPLIT = re.compile(r"[^\w]+|_+")
_REPEATED = re.compile(r"(.)\1+")
# endings a word still counts with: plurals, "is", "you are", a Latin -e or -an
_ENDINGS = ("", "ها", "های", "ه", "ی", "یها", "ا", "ن", "ان", "ید", "ین", "ند", "م", "تر", "ترین", "e", "i", "a", "an",
            "ha", "s", "es", "ing", "ed", "er", "ers", "y")
#: a word this long is also looked for across spaces and dots, where a shorter one would turn up by accident
_ACROSS_FROM = 5

_LINK = re.compile(r"https?://|www\.|\bt\.me/|\b[\w-]{2,}\.(?:ir|com|net|org|io|app|cloud|dev|co|info|me|xyz)\b",
                   re.IGNORECASE)
_HANDLE = re.compile(r"(?<![\w.])@\w{4,}")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?98|0)?9\d{9}(?!\d)|(?<!\d)0\d{10}(?!\d)")


def flatten(text: str) -> str:
    """A word as the lists hold it: no half-spaces, marks or stretching, one spelling of each letter, lowercase,
    and a held-down letter once."""
    text = _MARKS.sub("", text.translate(_DROPPED)).translate(_LETTERS).translate(_DIGITS).lower()
    return _REPEATED.sub(r"\1", text)


def _tokens(text: str) -> list[str]:
    """The text's words, flattened; letters written one by one ("ا ح م ق") come back as one word."""
    out: list[str] = []
    singles = ""
    for part in _SPLIT.split(_MARKS.sub("", text.translate(_DROPPED))):
        if not part:
            continue
        if len(part) == 1 and not part.isdigit():
            singles += part
            continue
        if singles:
            out.append(flatten(singles))
            singles = ""
        out.append(flatten(part))
    if singles:
        out.append(flatten(singles))
    return out


def _has(words: tuple[str, ...], tokens: list[str], squashed: str) -> bool:
    for word in map(flatten, words):
        if any(tok.startswith(word) and tok[len(word):] in _ENDINGS for tok in tokens):
            return True
        if len(word) >= _ACROSS_FROM and word in squashed:
            return True
    return False


def extra_words(state_dir: Path | None) -> tuple[str, ...]:
    """The owner's own additions (experience-words.txt in the state folder, one a line; # starts a comment)."""
    if state_dir is None:
        return ()
    try:
        lines = (state_dir / "experience-words.txt").read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeDecodeError):
        return ()
    return tuple(w for w in (line.split("#")[0].strip() for line in lines) if len(w) >= 2)


def flags(*texts: str, state_dir: Path | None = None) -> list[str]:
    """Which of FLAGS these texts raise, in that order."""
    raw = "\n".join(texts)
    tokens = _tokens(raw)
    squashed = "".join(tokens)
    plain = raw.translate(_DROPPED).translate(_DIGITS)
    digits = re.sub(r"(?<=\d)[\s\-.()]+(?=\d)", "", plain)
    found = {
        "word": _has(WORDS + extra_words(state_dir), tokens, squashed),
        "accusation": _has(ACCUSATIONS, tokens, squashed),
        "link": bool(_LINK.search(plain)),
        "contact": bool(_HANDLE.search(plain) or _EMAIL.search(plain) or _PHONE.search(digits)),
    }
    return [f for f in FLAGS if found[f]]
