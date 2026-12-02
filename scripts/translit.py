"""Devanagari to Roman letters, and a lossy phonetic key for matching lyrics to a transcript.

Whisper writes Hindi in Devanagari; lyrics are often typed in Roman letters with loose
spelling ("Hazaroon"/"Hazaaron", "Woh"/"Wo"). Both sides are reduced to the same key:
devanagari_to_roman() first, then phonetic_key() collapses the spelling differences.

The romanisation is a small table plus two schwa-deletion rules (word-final, and the
vowel-consonant_consonant-vowel rule). It is good enough to match words, not to publish.
"""
from __future__ import annotations

import re
import unicodedata

CONSONANTS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n",
    "च": "ch", "छ": "chh", "ज": "j", "झ": "jh", "ञ": "n",
    "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n",
    "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n",
    "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m",
    "य": "y", "र": "r", "ल": "l", "ळ": "l", "व": "v",
    "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
NUKTA_FORMS = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f", "य": "y"}
VOWELS = {
    "अ": "a", "आ": "aa", "इ": "i", "ई": "ee", "उ": "u", "ऊ": "oo", "ऋ": "ri",
    "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऍ": "e", "ऑ": "o",
}
MATRAS = {
    "ा": "aa", "ि": "i", "ी": "ee", "ु": "u", "ू": "oo", "ृ": "ri",
    "े": "e", "ै": "ai", "ो": "o", "ौ": "au", "ॅ": "e", "ॉ": "o",
}
MODIFIERS = {"ं": "n", "ँ": "n", "ः": "h"}
NUKTA = "़"
HALANT = "्"
_DEVANAGARI_RUN = re.compile(r"[ऀ-ॿ]+")
_DANDA = re.compile(r"[।॥]")


def _has_vowel(u: dict) -> bool:
    return bool(u["v"]) or (u["v"] is None and not u["drop"])


def _word(word: str) -> str:
    units: list[dict] = []   # c: consonant ("" for a bare vowel); v: None inherent, "" none, else vowel
    i = 0
    while i < len(word):
        ch = word[i]
        if ch in CONSONANTS:
            c = CONSONANTS[ch]
            if i + 1 < len(word) and word[i + 1] == NUKTA:
                c, i = NUKTA_FORMS.get(ch, c), i + 1
            units.append({"c": c, "v": None, "m": "", "drop": False})
        elif ch in MATRAS and units and units[-1]["c"] and units[-1]["v"] is None:
            units[-1]["v"] = MATRAS[ch]
        elif ch == HALANT and units and units[-1]["v"] is None:
            units[-1]["v"] = ""
        elif ch in VOWELS:
            units.append({"c": "", "v": VOWELS[ch], "m": "", "drop": False})
        elif ch in MODIFIERS and units:
            units[-1]["m"] += MODIFIERS[ch]
        i += 1

    n = len(units)
    last = units[-1] if units else None
    if n > 1 and last["c"] and last["v"] is None and not last["m"]:
        last["drop"] = True                                   # word-final schwa
    for k in range(1, n - 1):                                 # V C(a) C V: medial schwa
        u = units[k]
        if u["c"] and u["v"] is None and not u["m"] and not u["drop"]:
            nxt = units[k + 1]
            if _has_vowel(units[k - 1]) and nxt["c"] and _has_vowel(nxt):
                u["drop"] = True
    return "".join(u["c"] + ("a" if u["v"] is None and not u["drop"] else (u["v"] or "")) + u["m"]
                   for u in units)


def devanagari_to_roman(text: str) -> str:
    """Romanise every Devanagari run in text; everything else passes through unchanged."""
    text = _DANDA.sub(" ", unicodedata.normalize("NFD", text))
    return unicodedata.normalize("NFC", _DEVANAGARI_RUN.sub(lambda m: _word(m.group()), text))


def phonetic_key(token: str) -> str:
    """A lossy key that spelling variants of one sung word share.

    Tokens in a script other than Latin or Devanagari are returned casefolded, untouched.
    """
    s = devanagari_to_roman(token).casefold()
    if any(c.isalpha() and not ("a" <= c <= "z") for c in s):
        return s
    s = re.sub(r"[^a-z]", "", s)
    s = s.replace("ph", "f").replace("w", "v").replace("q", "k").replace("z", "j").replace("x", "ks")
    s = re.sub(r"(?<=[bcdfgjklmnprstv])h", "", s)        # kh->k, sh->s, bh->b ...
    s = re.sub(r"(?<=[aeiou])h$", "", s)                 # woh -> wo
    s = s.replace("ee", "i").replace("o", "u")
    s = re.sub(r"(?<=[aeiu])y(?=[aeiu])", "", s)         # gaye -> gae, huya -> hua
    return re.sub(r"(.)\1+", r"\1", s)                   # aa->a, nn->n
