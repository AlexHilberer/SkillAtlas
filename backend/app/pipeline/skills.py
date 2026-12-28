"""Finds dictionary skills in a description and how important they are."""
import re
from dataclasses import dataclass

from sqlalchemy import select

from ..models import Skill, SkillAlias
from .clean import Line, cue

RANK = {'required': 3, 'unspecified': 2, 'preferred': 1}
START, END = r'(?<![\w+#/.])', r'(?![\w+#])(?!\.\w)'
AMBIGUOUS_START, AMBIGUOUS_END = r'(?<![\w+#&/.\-])', r'(?![\w+#&])(?!\.\w)(?!-(?!Kennt|Programm|Entwickl|Know))'


@dataclass
class Matcher:
    plain: re.Pattern
    ambiguous: re.Pattern | None
    skill_ids: dict[str, int]

    def find(self, line: str) -> dict[int, int]:
        """skill id -> position. Ambiguous names need another skill in the same line."""
        hits = {}
        for m in self.plain.finditer(line):
            hits.setdefault(self.skill_ids[m.group().lower()], m.start())
        if self.ambiguous:
            extra = {self.skill_ids[m.group().lower()]: m.start() for m in self.ambiguous.finditer(line)}
            if hits or len(extra) > 1:
                hits = extra | hits
        return hits


def build_matcher(db) -> Matcher:
    rows = db.execute(select(SkillAlias.key, SkillAlias.alias, SkillAlias.skill_id, SkillAlias.ambiguous)
                      .join(Skill).where(Skill.active)).all()
    by_length = sorted(rows, key=lambda r: -len(r.alias))
    plain = '|'.join(re.escape(r.alias) for r in by_length if not r.ambiguous)
    ambiguous = '|'.join(re.escape(r.alias) for r in by_length if r.ambiguous)
    return Matcher(re.compile(f'{START}(?:{plain}){END}', re.I),
                   re.compile(f'{AMBIGUOUS_START}(?:{ambiguous}){AMBIGUOUS_END}') if ambiguous else None,
                   {r.key: r.skill_id for r in rows})


def importance(line: Line, position: int = 0) -> str:
    """Cues count within the sentence of the hit, then the section decides."""
    start = max(line.text.rfind(s, 0, position) for s in ('. ', '; ', '! ')) + 1
    ends = [i for s in ('. ', '; ', '! ') if (i := line.text.find(s, position)) >= 0]
    sentence = line.text[start:min(ends, default=len(line.text))]
    if line.preferred or cue('preferred').search(sentence):
        return 'preferred'
    if line.section == 'requirements' or cue('required').search(sentence):
        return 'required'
    return 'unspecified'


def model_skills(answer: dict, matcher: Matcher) -> dict[int, str]:
    """The skills the model named that the dictionary knows; a skill it names both ways counts as required."""
    found: dict[int, str] = {}
    for level in ('preferred', 'required'):
        for name in answer.get(level) or []:
            if (skill_id := matcher.skill_ids.get(name.strip().lower())) is not None:
                found[skill_id] = level
    return found


def extract_skills(lines: list[Line], matcher: Matcher) -> dict[int, str]:
    """skill id -> highest importance. Benefits and company presentation do not describe the job."""
    found: dict[int, str] = {}
    # Without a requirements section nothing separates the wish list from the tasks, so everything named is required.
    unsectioned = not any(line.section == 'requirements' for line in lines)
    for line in lines:
        if line.section in ('benefits', 'about'):
            continue
        for skill_id, position in matcher.find(line.text).items():
            level = importance(line, position)
            if unsectioned and level == 'unspecified':
                level = 'required'
            if RANK[level] > RANK.get(found.get(skill_id), 0):
                found[skill_id] = level
    return found
