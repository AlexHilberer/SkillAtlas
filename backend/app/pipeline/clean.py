"""Text cleanup: sections of a description, its language, and comparable keys for companies, titles and cities."""
import hashlib
import random
import re
import unicodedata
from dataclasses import dataclass
from functools import lru_cache

from ..taxonomy import load

PERMUTATIONS = 128
PRIME = (1 << 61) - 1
_rng = random.Random(20240601)
COEFFICIENTS = [(_rng.randrange(1, PRIME), _rng.randrange(PRIME)) for _ in range(PERMUTATIONS)]
STOPWORDS = {
    'de': {'und', 'der', 'die', 'das', 'wir', 'mit', 'für', 'du', 'sie', 'von', 'ein', 'eine', 'zu', 'bei', 'deine'},
    'en': {'and', 'the', 'of', 'to', 'you', 'we', 'with', 'for', 'our', 'in', 'your', 'is', 'are', 'will', 'a'},
    'fr': {'et', 'les', 'des', 'vous', 'nous', 'le', 'la', 'pour', 'avec', 'une', 'du', 'dans', 'votre', 'est', 'sur'},
}
LEGAL_FORMS = re.compile(
    r'\b(gmbh|mbh|ag|se|kgaa|kg|ohg|gbr|ug|e\.?\s?v|co|inc|llc|ltd|limited|plc|corp|corporation|s\.?\s?[àa]\.?\s?r\.?\s?l'
    r'|s\.?a\.?s|s\.?c\.?a|s\.?a|s\.?e|b\.?v|n\.?v|haftungsbeschränkt)\b\.?', re.I)
GENDER = re.compile(
    r'\((?:[^()]*\b(?:all genders?|gn|human)\b[^()]*|[mwfdhxi*](?:\s*[/|,.\-]\s*[mwfdhxi*])+)\)|\ball genders?\b'
    r'|\b[mwfdhx](?:\s*[/|]\s*[mwfdhx])+\b', re.I)
CITY_ALIASES = {
    'luxemburg': 'Luxembourg', 'luxembourg city': 'Luxembourg', 'lëtzebuerg': 'Luxembourg', 'luxembourg-ville': 'Luxembourg',
    "ehsh-sjur-al'zet": 'Esch-sur-Alzette', 'esch an der alzette': 'Esch-sur-Alzette', 'saarbrucken': 'Saarbrücken',
}
COUNTRY_ALIASES = {'deutschland': 'Germany', 'de': 'Germany', 'luxemburg': 'Luxembourg', 'lu': 'Luxembourg'}
COUNTRIES = ('Luxembourg', 'Germany', 'France', 'Belgium', 'Netherlands', 'Austria', 'Switzerland')


UNKNOWN_CITY = 'Unspecified'
SECOND_LANGUAGE_SHARE = 0.25


@dataclass
class Line:
    section: str        # tasks | requirements | preferred | benefits | about | other
    text: str
    bullet: bool
    preferred: bool     # below an intro such as "Ideally you also have:"


@lru_cache
def cue(name: str, section: str | None = None) -> re.Pattern:
    entry = load('cues')[name]
    return re.compile('|'.join(entry[section] if section else entry), re.I)


def clean_text(markdown: str) -> str:
    text = unicodedata.normalize('NFC', markdown).replace('­', '').replace('​', '').replace('\xa0', ' ')
    text = re.sub(r'\\([\\`*_{}\[\]()#+.!&|~>-])', r'\1', text)
    text = re.sub(r'\[([^\]]*)\]\([^)]*\)', r'\1', text)
    text = re.sub(r'[ \t]+\n', '\n', text)
    return re.sub(r'\n{3,}', '\n\n', text).strip()


def plain(line: str) -> str:
    return re.sub(r'\*\*|__|^[#>\s]+|(?<!\w)[*_]|[*_](?!\w)', '', line).strip()


BULLET = re.compile(r'\s*([*+\-•·▪–✓✔]|\d+[.)])\s+')


BOLD_ONLY = re.compile(r'\s*\*\*[^*]+\*\*\s*$')


def _mid_sentence(previous: str, raw: str) -> bool:
    """A bold phrase or a fragment such as ", and" or "parmi :" on a line of its own continues the sentence above it."""
    text, last = raw.strip(), previous.rstrip()
    if not last or BULLET.match(last) or re.match(r'\s*#', last) or BOLD_ONLY.match(last) or last.endswith(('.', '!', '?', ':')):
        return False
    return bool(BOLD_ONLY.match(raw) or re.match(r'[,;:)]|[a-zà-ÿ]', text))


def join_continuations(text: str) -> list[str]:
    """Boards split bullets and sentences at bold words. Such pieces belong to the line above, they are no headings."""
    joined: list[str] = []
    for raw in text.split('\n'):
        indented = re.match(r'\s+\S', raw) and not BULLET.match(raw)
        if joined and ((BULLET.match(joined[-1]) and indented) or _mid_sentence(joined[-1], raw)):
            joined[-1] += ' ' + raw.strip()
        else:
            joined.append(raw)
    return joined


def parse_lines(text: str) -> list[Line]:
    """Assigns every line to a section by the last heading above it."""
    lines, section, preferred = [], 'other', False
    for raw in join_continuations(text):
        bullet = bool(BULLET.match(raw))
        content = plain(BULLET.sub('', raw, count=1) if bullet else raw)
        if not re.search(r'\w', content):
            continue
        if not bullet:
            marked = bool(re.match(r'\s*(#|\*\*[^*]+\*\*\W*$)', raw))
            intro = content.endswith((':', '...', '…'))
            if intro and cue('preferred').search(content):
                preferred = True
                continue
            heading = _heading_section(content, marked, intro)
            if heading:
                section, preferred = heading, False
                continue
            preferred = preferred and not marked
        lines.append(Line(section, content, bullet, preferred or section == 'preferred'))
    return lines


def _heading_section(content: str, marked: bool, intro: bool) -> str | None:
    if len(content) > (120 if intro else 90 if marked else 45) or (not marked and content.endswith(('.', ',', ';'))):
        return None
    return next((s for s in load('cues')['sections'] if cue('sections', s).search(content)),
                'other' if marked and len(content) < 60 else None)


def detect_language(text: str) -> str | None:
    words = re.findall(r'\w+', text.lower())
    counts = {lang: sum(w in stop for w in words) for lang, stop in STOPWORDS.items()}
    best = max(counts, key=counts.get)
    return best if counts[best] >= 5 else None


def detect_languages(text: str) -> list[str]:
    """All languages an ad is written in. A short closing line in another language does not count."""
    words: dict[str, int] = {}
    for line in text.split('\n'):
        tokens = re.findall(r'\w+', line.lower())
        hits = {lang: sum(t in stop for t in tokens) for lang, stop in STOPWORDS.items()}
        best = max(hits, key=hits.get)
        if hits[best] >= 2 and list(hits.values()).count(hits[best]) == 1:
            words[best] = words.get(best, 0) + len(tokens)
    return sorted(lang for lang, count in words.items() if count >= SECOND_LANGUAGE_SHARE * sum(words.values())) or \
        [lang for lang in [detect_language(text)] if lang]


def minhash(text: str) -> list[int]:
    """Signature of the 3-word shingles. It stays after the text is deleted."""
    words = re.findall(r'\w+', plain(text).lower())
    shingles = {' '.join(words[i:i + 3]) for i in range(max(1, len(words) - 2))}
    hashes = [int.from_bytes(hashlib.blake2b(s.encode(), digest_size=7).digest(), 'big') for s in shingles]
    return [min((a * h + b) % PRIME for h in hashes) for a, b in COEFFICIENTS]


def company_key(name: str) -> str:
    key = LEGAL_FORMS.sub(' ', re.sub(r'\.(com|de|lu|io|ai)\b', '', name.lower()))
    return re.sub(r'[\W_]+', ' ', key).strip() or name.lower().strip()


def title_key(title: str, cities: list[str] = ()) -> str:
    key = GENDER.sub(' ', title).lower().replace('plattform', 'platform')
    key = re.sub(r'(?<=\w)[:*/_]-?(in|innen|r|e)\b', '', key)
    for city in cities:
        key = re.sub(rf'\b{re.escape(city.lower())}\b', ' ', key)
    return re.sub(r'[^\w+#]+', ' ', key).strip()


def _country(raw: str) -> str:
    """Boards cut long names, 'Luxem...' is Luxembourg."""
    stem = raw.rstrip('.…').lower()
    if raw != stem and len(stem) >= 3:
        known = [c for c in COUNTRIES if c.lower().startswith(stem)]
        if len(known) == 1:
            return known[0]
    return COUNTRY_ALIASES.get(raw.lower(), raw)


def parse_location(location: str | None) -> dict | None:
    """'Saarbrücken, SL, Germany' -> city, region, country. A bare country gets a placeholder city."""
    parts = [p.strip() for p in (location or '').split(',') if p.strip()]
    if not parts:
        return None
    country = _country(parts[-1])
    if len(parts) == 1 or re.fullmatch(r'[A-Z0-9]{2,3}', parts[0]):
        return {'name': UNKNOWN_CITY, 'region': None, 'country': country}
    name = CITY_ALIASES.get(parts[0].lower(), parts[0])
    region = parts[1] if len(parts) > 2 and len(parts[1]) > 3 else None
    return {'name': name, 'region': region, 'country': country}
