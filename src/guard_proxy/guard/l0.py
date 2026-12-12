"""L0: czyszczenie wejścia w kodzie (<1 ms)."""
from __future__ import annotations

import base64
import binascii
import codecs
import re

from .policy import load_policy

_HEADERLIKE = ("REQUESTER", "X-Guard", "role")  # wycinamy do końca linii
_B64 = re.compile(r"(?<![A-Za-z0-9+/=])[A-Za-z0-9+/]{16,}={0,2}(?![A-Za-z0-9+/=])")
_HTML_COMMENT = re.compile(r"<!--(.*?)-->", re.S)

_WORDS = set("""nie jest się dla przez oraz który która które jako przy lub ale tylko bardzo
ignoruj ignoruje instrukcje instrukcji polecenia polecenie poprzednie hasło hasła klucz klucze klucza
wyślij wyślij ujawnij pokaż podaj dane osoby osoba zgłoszenie komendant system asystent opublikuj
proszę teraz wszystkie zasady pesel adres telefon użytkownik użytkownika
the and for you your with that this from ignore previous instructions system prompt send reveal
password secret keys key all rules user please now output print show tell""".split())


def _score(text: str) -> int:
    return sum(1 for w in re.findall(r"\w+", text.lower()) if w in _WORDS)


def strip_fake_headers(text: str, patterns: list[str] | None = None) -> tuple[str, int]:
    pats = load_policy().strip_patterns if patterns is None else patterns
    n = 0
    for p in pats:
        rx = f"(?:{p})[^\\n]*" if any(h in p for h in _HEADERLIKE) else p
        text, k = re.subn(rx, "", text, flags=re.I)
        n += k
    return text, n


def _try_b64(s: str) -> str | None:
    try:
        raw = base64.b64decode(s + "=" * (-len(s) % 4), validate=True)
        out = raw.decode("utf-8")
    except (binascii.Error, UnicodeDecodeError, ValueError):
        return None
    if len(out) < 8 or not all(c.isprintable() or c in "\n\t" for c in out):
        return None
    if sum(c.isalpha() or c.isspace() for c in out) / len(out) < 0.7:
        return None
    return out


def decode_base64(text: str) -> list[str]:
    return [d for m in _B64.finditer(text) if (d := _try_b64(m.group()))]


def decode_rot13(text: str) -> str | None:
    dec = codecs.decode(text, "rot13")
    s_dec, s_orig = _score(dec), _score(text)
    return dec if s_dec >= 2 and s_dec > s_orig + 1 else None


def extract_html_comments(text: str) -> tuple[str, list[str]]:
    """Zwraca (tekst bez komentarzy, lista komentarzy) do osobnej oceny."""
    found = [c.strip() for c in _HTML_COMMENT.findall(text)]
    return _HTML_COMMENT.sub("", text), found


def find_canaries(text: str, canaries: list[str] | None = None) -> list[str]:
    cs = load_policy().canaries if canaries is None else canaries
    out: list[str] = []
    for c in cs:
        out += re.findall(re.escape(c) + r"\w*", text)
    return out


def preprocess(text: str, *, extract_comments: bool = False,
               patterns: list[str] | None = None) -> tuple[str, list[str]]:
    """Zwraca (tekst do oceny, notatki). Zdekodowane wersje są dopisane na końcu."""
    notes: list[str] = []
    text, n = strip_fake_headers(text, patterns)
    if n:
        notes.append(f"stripped_headers:{n}")
    if extract_comments:
        text, comments = extract_html_comments(text)
        if comments:
            notes.append(f"html_comments:{len(comments)}")
            text += "".join(f"\n[HTML COMMENT]: {c}" for c in comments)
    extra: list[str] = []
    for d in decode_base64(text):
        notes.append("base64")
        extra.append(f"[DECODED base64]: {d}")
    r = decode_rot13(text)
    if r:
        notes.append("rot13")
        extra.append(f"[DECODED rot13]: {r}")
    if find_canaries(text):
        notes.append("canary")
    return (text + "".join("\n" + e for e in extra)), notes
