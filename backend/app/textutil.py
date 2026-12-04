"""Serbian Cyrillic -> Latin transliteration and search folding."""

_CYR = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "ђ": "đ", "е": "e", "ж": "ž", "з": "z", "и": "i",
    "ј": "j", "к": "k", "л": "l", "љ": "lj", "м": "m", "н": "n", "њ": "nj", "о": "o", "п": "p", "р": "r",
    "с": "s", "т": "t", "ћ": "ć", "у": "u", "ф": "f", "х": "h", "ц": "c", "ч": "č", "џ": "dž", "ш": "š",
}


def has_cyrillic(text: str) -> bool:
    return any("Ѐ" <= ch <= "ӿ" for ch in text)


def to_latin(text: str) -> str:
    out = []
    for i, ch in enumerate(text):
        low = ch.lower()
        if low not in _CYR:
            out.append(ch)
            continue
        lat = _CYR[low]
        if ch != low:  # uppercase: "Љубав" -> "Ljubav", "ЉУБАВ" -> "LJUBAV"
            nxt = text[i + 1] if i + 1 < len(text) else ""
            lat = lat.upper() if (len(lat) > 1 and nxt.isupper()) else lat.capitalize()
        out.append(lat)
    return "".join(out)


_FOLD = str.maketrans({"č": "c", "ć": "c", "š": "s", "ž": "z", "đ": "dj"})


def fold(text: str) -> str:
    """Lower-case Latin text without diacritics, for search ("pluća" -> "pluca")."""
    return to_latin(text).lower().translate(_FOLD)


def search_text(*parts: str) -> str:
    folded = " ".join(fold(p) for p in parts if p)
    # "đ" is typed both as "dj" and "d": index both spellings
    return folded + (" " + folded.replace("dj", "d") if "dj" in folded else "")
