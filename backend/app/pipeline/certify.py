"""Certifications a job names. Rules from taxonomy/certifications.yaml and the names the LLM learned find them in every
job; the LLM reads the certificate sentences of the jobs once, for the names the rules don't know yet."""
import hashlib
import re
from dataclasses import dataclass

import yaml
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert

from ..config import get_settings
from ..models import Certification, Posting, PostingCertification, SkillAlias, TitleDecision

CUE = re.compile(r'certif|zertifi', re.I)
MAX_ASKED, SENTENCES = 100, 800
UNKNOWN = {'not specified', 'unknown', 'n/a', 'none'}
BATCH_ROWS = 200
INSTRUCTIONS = """List the named professional certifications each job asks for or names as an advantage, from its sentences.
Use the usual official name, such as "AWS Certified Solutions Architect" or "PRINCE2", and the vendor or body behind it.
Leave out: training or certifications the employer offers without a name, criminal records, school or university
certificates, diplomas, and certifications of the employer itself such as ISO 9001. Leave the vendor empty if it is unclear.
Answer an empty list if none is named."""


@dataclass
class Rule:
    pattern: re.Pattern
    name: str | None  # None takes the matched text, such as an exam code
    vendor: str | None
    is_unnamed: bool = False


def _pattern(aliases: list[str]) -> re.Pattern:
    parts = []
    for alias in aliases:
        if alias.startswith('re:'):
            parts.append(alias[3:])
        elif alias.startswith('~'):
            parts.append(rf'(?<!\w)(?-i:{re.escape(alias[1:])})(?!\w)')
        else:
            parts.append(rf'(?<!\w){re.escape(alias)}(?!\w)')
    return re.compile('|'.join(f'(?:{p})' for p in parts), re.I)


def load_rules(db) -> tuple[str, list[Rule]]:
    """The rules and a version that changes with the seed file and with every learned name."""
    raw = (get_settings().taxonomy_dir / 'certifications.yaml').read_bytes()
    rules = []
    for vendor, entries in yaml.safe_load(raw).items():
        for entry in entries:
            name, *aliases = [part.strip() for part in entry.split(' | ')]
            is_unnamed = name.startswith('*')
            name = name.lstrip('*')
            if name == '{code}':
                rules.append(Rule(_pattern(aliases), None, vendor))
            else:
                patterns = aliases if any(a.startswith('re:') for a in aliases) else [name, *aliases]
                rules.append(Rule(_pattern(patterns), name.lstrip('~'), vendor, is_unnamed))
    # A learned name that is also a skill, such as ITIL or Scrum, mostly means the method, so only the LLM links it.
    is_skill = select(SkillAlias.key).where(SkillAlias.key == func.lower(Certification.name)).exists()
    learned = db.execute(select(Certification.name, Certification.vendor)
                         .where(Certification.origin == 'llm', ~is_skill).order_by(Certification.id)).all()
    rules += [Rule(_pattern([r.name]), r.name, r.vendor) for r in learned]
    names = '\n'.join(r.name for r in learned).encode()
    return hashlib.sha256(raw + names).hexdigest()[:16], rules


def find(text: str, rules: list[Rule]) -> dict[str, str | None]:
    """Name and vendor of every certification in the text."""
    found: dict[str, tuple[str | None, bool]] = {}
    for rule in rules:
        for match in rule.pattern.finditer(text):
            found.setdefault(rule.name or match.group(0).upper(), (rule.vendor, rule.is_unnamed))
    named_vendors = {vendor for vendor, is_unnamed in found.values() if not is_unnamed}
    return {name: vendor for name, (vendor, is_unnamed) in found.items() if not (is_unnamed and vendor in named_vendors)}


def _link(db, posting_id: int, name: str, vendor: str | None, origin: str, source: str) -> bool:
    """Links the certification, stored first if it is new. Whether it was new."""
    known = db.scalar(select(Certification.id).where(func.lower(Certification.name) == name.lower()))
    new_id = None if known else db.scalar(insert(Certification).values(name=name, vendor=vendor, origin=origin)
                                          .on_conflict_do_nothing(index_elements=['name']).returning(Certification.id))
    certification_id = known or new_id or db.scalar(select(Certification.id).where(Certification.name == name))
    db.execute(insert(PostingCertification).values(posting_id=posting_id, certification_id=certification_id, source=source)
               .on_conflict_do_nothing())
    return new_id is not None


def certify(db, ids: list[int] | None = None) -> dict:
    """Finds the certifications of every job checked with older rules. Rows in id order, like every bulk update of jobs."""
    version, rules = load_rules(db)
    postings = db.execute(select(Posting.id, Posting.text).where(
        Posting.text.is_not(None), Posting.certifications_version.is_distinct_from(version),
        Posting.id.in_(ids) if ids is not None else True).order_by(Posting.id)).all()
    found = 0
    for start in range(0, len(postings), BATCH_ROWS):
        batch = postings[start:start + BATCH_ROWS]
        ids = [p.id for p in batch]
        db.execute(delete(PostingCertification).where(PostingCertification.posting_id.in_(ids), PostingCertification.source == 'rule'))
        for posting in batch:
            for name, vendor in find(posting.text, rules).items():
                _link(db, posting.id, name, vendor, 'seed', 'rule')
                found += 1
        db.execute(update(Posting).where(Posting.id.in_(ids)).values(certifications_version=version))
        db.flush()
    return {'certifications_checked': len(postings), 'certifications_found': found}


def cue_sentences(text: str) -> str:
    sentences = [s.strip(' *-•') for s in re.split(r'\n+|(?<=[.;!?])\s+', text) if CUE.search(s)]
    return ' | '.join(sentences)[:SENTENCES]


def ask_certifications(db, settings, usage, ids: list[int] | None = None) -> dict:
    """The LLM reads the certificate sentences of each job once. A name the rules know links that certification."""
    from .judge import ask
    hidden = select(TitleDecision.title_key).where(TitleDecision.on_topic.is_(False))
    postings = db.scalars(select(Posting).where(
        Posting.text.is_not(None), Posting.certifications_asked.is_(False), Posting.text.op('~*')('certif|zertifi'),
        Posting.title_key.not_in(hidden), Posting.id.in_(ids) if ids is not None else True).order_by(Posting.first_seen.desc()).limit(MAX_ASKED)).all()
    if not postings:
        return {'certifications_asked': 0, 'certifications_learned': 0}
    names = {'type': 'array', 'items': {'type': 'object', 'additionalProperties': False, 'required': ['name', 'vendor'],
                                        'properties': {'name': {'type': 'string'}, 'vendor': {'type': 'string'}}}}
    verdicts = ask(settings, usage, 'certifications', INSTRUCTIONS,
                   [{'id': i, 'title': p.title, 'sentences': cue_sentences(p.text)} for i, p in enumerate(postings)], {'names': names})
    _, rules = load_rules(db)
    learned = 0
    for verdict in verdicts:
        if not 0 <= verdict['id'] < len(postings):
            continue
        posting = postings[verdict['id']]
        for named in verdict['names']:
            name = named['name'].strip()[:120]
            if known := find(name, rules):
                for known_name, vendor in known.items():
                    _link(db, posting.id, known_name, vendor, 'seed', 'llm')
            elif name:
                vendor = named['vendor'].strip()
                learned += _link(db, posting.id, name, None if vendor.lower() in UNKNOWN else vendor or None, 'llm', 'llm')
    for posting in postings:
        posting.certifications_asked = True
    db.flush()
    return {'certifications_asked': len(postings), 'certifications_learned': learned}
