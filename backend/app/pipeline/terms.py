"""Terms that look like skill names but are not in the dictionary."""
import re

from .clean import Line
from .signals import DEGREES, LANGUAGE
from .skills import Matcher

WORD = r"[A-Za-zÀ-ÿ][\wÀ-ÿ+#./\-]*[\wÀ-ÿ+#]|[A-Z]"
LEADING = {'die', 'der', 'das', 'du', 'sie', 'ihr', 'wir', 'the', 'you', 'we', 'your', 'our', 'a', 'an', 'in', 'mit', 'ein',
           'eine', 'kenntnisse', 'erfahrung', 'experience', 'knowledge', 'strong', 'good', 'gute', 'sehr', 'fundierte',
           'and', 'und', 'or', 'oder', 'et', 'le', 'la', 'les', 'un', 'une', 'vous', 'for', 'of', 'to', 'z.b', 'e.g', 'deine'}


def candidate_terms(lines: list[Line], matcher: Matcher) -> dict[str, str]:
    """lower-case term -> spelling, from requirements and tasks. 1 to 3 words that start in upper case."""
    found: dict[str, str] = {}
    for line in lines:
        if line.section not in ('requirements', 'preferred', 'tasks'):
            continue
        for n, chunk in enumerate(re.split(r'[,;:()!?"“”„]|\.\s|\s[–\-/&]\s', _hide_known(line.text, matcher))):
            words = re.findall(WORD, chunk)
            if n == 0 and words and not _is_distinctive(words[0]):
                words = words[1:]
            for size in (1, 2, 3):
                for i in range(len(words) - size + 1):
                    gram = words[i:i + size]
                    if not all(_looks_like_name(w) for w in gram) or gram[0].lower() in LEADING or gram[-1].lower() in LEADING:
                        continue
                    term = ' '.join(gram)
                    if len(term) > 1 and term.lower() not in matcher.skill_ids:
                        found.setdefault(term.lower(), term)
    return found


def _hide_known(text: str, matcher: Matcher) -> str:
    """Removes known skills, languages and degrees, so that their parts are not taken for new terms."""
    for pattern in (matcher.plain, LANGUAGE, *DEGREES.values()):
        text = pattern.sub(' , ', text)
    return text


def _looks_like_name(word: str) -> bool:
    return word[0].isupper() or _is_distinctive(word)


def _is_distinctive(word: str) -> bool:
    """Spelled like a product or acronym, unlike a capitalized first word."""
    return any(c.isdigit() or c.isupper() for c in word[1:])
