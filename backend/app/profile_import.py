"""Reads skills, languages, experience and education from a Resume_Builder YAML file. Personal details are ignored."""
import re
from datetime import date
from pathlib import Path

import yaml
from sqlalchemy.dialects.postgresql import insert

from .models import Profile, ProfileSkill
from .pipeline import signals
from .pipeline.skills import build_matcher
from .scales import EDUCATION

NATIVE = re.compile(r'native|mutter', re.I)


def import_profile(db, path: Path) -> dict:
    resume = yaml.safe_load(path.read_text(encoding='utf-8'))
    matcher = build_matcher(db)
    items = [item for group in resume.get('skills', []) for item in group['items']]
    work = [f'{job["role"]}. {" ".join(job.get("bullets", []))}' for job in resume.get('experience', [])]
    certificates = [c['name'] for c in resume.get('certifications', [])]
    skill_ids, unknown = set(), []
    for text in items + work + certificates:
        hits = matcher.find(text)
        skill_ids |= hits.keys()
        if not hits and text in items:
            unknown.append(text)
    profile = db.get(Profile, 1) or Profile(id=1)
    db.add(profile)
    profile.summary = '\n'.join(work)
    profile.years_experience = _years(resume.get('experience', []))
    profile.education = next((level for level in reversed(EDUCATION) for e in resume.get('education', [])
                              if signals.DEGREES[level].search(e['degree'])), None)
    profile.languages = _languages(resume.get('languages', []))
    profile.embedding_stale = True
    db.flush()
    for skill_id in skill_ids:
        db.execute(insert(ProfileSkill).values(skill_id=skill_id).on_conflict_do_nothing())
    return {'skills': len(skill_ids), 'unknown': unknown, 'years': profile.years_experience,
            'education': profile.education, 'languages': profile.languages}


def _languages(entries: list[dict]) -> dict[str, str]:
    result = {}
    for entry in entries:
        name = signals.LANGUAGE.search(entry['language'])
        level = signals.LEVEL.search(entry['proficiency'])
        if name:
            result[name.lastgroup] = 'C2' if NATIVE.search(entry['proficiency']) else \
                (level['cefr'] or level.lastgroup).upper() if level else 'B2'
    return result


def _years(jobs: list[dict]) -> float:
    """Months with at least one job, internships included."""
    months = set()
    for job in jobs:
        start, end = _month(job['start']), _month(job.get('end'))
        months |= set(range(start, end + 1))
    return round(len(months) / 12, 1)


def _month(value) -> int:
    m = re.search(r'(\d{4})-(\d{1,2})|(\d{1,2})/(\d{4})|(\d{4})', str(value or ''))
    if not m:
        return date.today().year * 12 + date.today().month
    year, month = (m[1], m[2]) if m[1] else (m[4], m[3]) if m[3] else (m[5], 1)
    return int(year) * 12 + int(month)
