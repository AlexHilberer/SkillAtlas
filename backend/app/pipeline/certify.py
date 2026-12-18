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
# The edited file comes first, so its entries win over the seed's.
FILES = ('certifications_learned.yaml', 'certifications.yaml')
NO_VENDOR, HIDDEN = '_no_vendor', '_hidden'
INSTRUCTIONS = """List the named professional certifications each job asks for or names as an advantage, from its sentences.
Use the usual official name, such as "AWS Certified Solutions Architect" or "PRINCE2", and the vendor or body behind it.
Leave out: training or certifications the employer offers without a name, criminal records, school or university
certificates, diplomas, and certifications of the employer itself such as ISO 9001. Leave the vendor empty if it is unclear.
Answer an empty list if none is named. Known vendors, written like this when one fits: """


@dataclass
class Rule:
    pattern: re.Pattern
    name: str | None  # None takes the matched text, such as an exam code
    vendor: str | None
    is_unnamed: bool = False
    is_seed: bool = True


@dataclass
class Taxonomy:
    version: str
    rules: list[Rule]
    spellings: dict[str, str]  # every spelling of a vendor, lower case, to its name
    hidden: set[str]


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


def load_taxonomy(db) -> Taxonomy:
    """Rules, vendors and hidden names from the files and the database. The version changes with every edit."""
    raw, rules, spellings, hidden, merged = b'', [], {}, set(), set()
    skills = set(db.scalars(select(SkillAlias.key)))
    for file in FILES:
        path = get_settings().taxonomy_dir / file
        if not path.exists():
            continue
        raw += path.read_bytes()
        for key, entries in (yaml.safe_load(path.read_bytes()) or {}).items():
            if key == HIDDEN:
                hidden |= {name.lower() for name in entries}
                continue
            vendor, *other = [None] if key == NO_VENDOR else [part.strip() for part in key.split(' | ')]
            spellings |= {v.lower(): vendor for v in (vendor, *other) if v}
            for entry in entries:
                name, *aliases = [part.strip() for part in entry.split(' | ')]
                is_unnamed = name.startswith('*')
                name = name.lstrip('*')
                if name == '{code}':
                    rules.append(Rule(_pattern(aliases), None, vendor))
                elif (file == FILES[0] and name.lower() in skills) or name.lower().lstrip('~') in merged:
                    continue
                else:
                    patterns = aliases if any(a.startswith('re:') for a in aliases) else [name, *aliases]
                    if file == FILES[0]:
                        merged |= {a.lower().lstrip('~') for a in aliases if not a.startswith('re:')}
                    rules.append(Rule(_pattern(patterns), name.lstrip('~'), vendor, is_unnamed))
    # A learned name that is also a skill, such as ITIL or Scrum, mostly means the method, so only the LLM links it.
    is_skill = select(SkillAlias.key).where(SkillAlias.key == func.lower(Certification.name)).exists()
    learned = db.execute(select(Certification.name, Certification.vendor).where(
        Certification.origin == 'llm', Certification.hidden.is_(False), ~is_skill).order_by(Certification.id)).all()
    rules += [Rule(_pattern([r.name]), r.name, r.vendor, is_seed=False) for r in learned]
    edits = db.execute(select(Certification.name, Certification.merged_into, Certification.hidden).where(
        (Certification.merged_into.is_not(None)) | Certification.hidden).order_by(Certification.id)).all()
    state = '\n'.join([r.name for r in learned] + [f'{r.name}>{r.merged_into}:{r.hidden}' for r in edits]).encode()
    return Taxonomy(hashlib.sha256(raw + state).hexdigest()[:16], rules, spellings, hidden)


def load_rules(db) -> tuple[str, list[Rule]]:
    taxonomy = load_taxonomy(db)
    return taxonomy.version, taxonomy.rules


def canonical_vendor(db, raw: str | None, spellings: dict[str, str]) -> str | None:
    """The taxonomy's name for a vendor, also when written out with its abbreviation in brackets; else the one stored."""
    raw = (raw or '').strip()
    if not raw or raw.lower() in UNKNOWN:
        return None
    for candidate in (raw, *re.findall(r'\(([^)]+)\)', raw), re.sub(r'\s*\([^)]*\)', '', raw).strip()):
        if candidate.lower() in spellings:
            return spellings[candidate.lower()]
    return db.scalar(select(Certification.vendor).where(func.lower(Certification.vendor) == raw.lower()).limit(1)) or raw


def find(text: str, rules: list[Rule]) -> dict[str, str | None]:
    """Name and vendor of every certification in the text."""
    found: dict[str, tuple[str | None, bool]] = {}
    for rule in rules:
        for match in rule.pattern.finditer(text):
            found.setdefault(rule.name or match.group(0).upper(), (rule.vendor, rule.is_unnamed))
    named_vendors = {vendor for vendor, is_unnamed in found.values() if not is_unnamed}
    return {name: vendor for name, (vendor, is_unnamed) in found.items() if not (is_unnamed and vendor in named_vendors)}


def _link(db, posting_id: int, name: str, vendor: str | None, origin: str, source: str) -> bool:
    """Links the certification, or the one it was merged into, stored first if it is new. Whether it was new."""
    known = db.execute(select(Certification.id, Certification.merged_into, Certification.hidden)
                       .where(func.lower(Certification.name) == name.lower())).first()
    if known and known.hidden:
        return False
    new_id = None if known else db.scalar(insert(Certification).values(name=name, vendor=vendor, origin=origin)
                                          .on_conflict_do_nothing(index_elements=['name']).returning(Certification.id))
    certification_id = (known and (known.merged_into or known.id)) or new_id or db.scalar(select(Certification.id).where(Certification.name == name))
    db.execute(insert(PostingCertification).values(posting_id=posting_id, certification_id=certification_id, source=source)
               .on_conflict_do_nothing())
    return new_id is not None


def _tidy(db, taxonomy: Taxonomy) -> None:
    """Vendors not set by hand follow the taxonomy; names it hides are hidden."""
    seed_vendors: dict[str, str | None] = {}
    for rule in taxonomy.rules:
        if rule.is_seed and rule.name:
            seed_vendors.setdefault(rule.name.lower(), rule.vendor)
    for certification in db.scalars(select(Certification).order_by(Certification.id)):
        key = certification.name.lower()
        if key in taxonomy.hidden and not certification.hidden:
            certification.hidden = True
            db.execute(delete(PostingCertification).where(PostingCertification.certification_id == certification.id))
        if not certification.vendor_manual:
            vendor = seed_vendors[key] if key in seed_vendors else canonical_vendor(db, certification.vendor, taxonomy.spellings)
            if vendor != certification.vendor:
                certification.vendor = vendor
    db.flush()


def certify(db, ids: list[int] | None = None) -> dict:
    """Finds the certifications of every job checked with older rules. Rows in id order, like every bulk update of jobs."""
    taxonomy = load_taxonomy(db)
    _tidy(db, taxonomy)
    version, rules = taxonomy.version, taxonomy.rules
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
    taxonomy = load_taxonomy(db)
    vendors = sorted({v for v in taxonomy.spellings.values() if v} | set(db.scalars(select(Certification.vendor).where(Certification.vendor.is_not(None)))))
    verdicts = ask(settings, usage, 'certifications', INSTRUCTIONS + ', '.join(vendors) + '.',
                   [{'id': i, 'title': p.title, 'sentences': cue_sentences(p.text)} for i, p in enumerate(postings)], {'names': names})
    rules, learned = taxonomy.rules, 0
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
                if name.lower() not in taxonomy.hidden:
                    learned += _link(db, posting.id, name, canonical_vendor(db, named['vendor'], taxonomy.spellings), 'llm', 'llm')
    for posting in postings:
        posting.certifications_asked = True
    db.flush()
    return {'certifications_asked': len(postings), 'certifications_learned': learned}


def export(db) -> str:
    """Learned and edited certifications in the format of the seed file, for certifications_learned.yaml."""
    rows = db.scalars(select(Certification).order_by(Certification.vendor, Certification.name)).all()
    aliases: dict[int, list[str]] = {}
    for certification in rows:
        if certification.merged_into:
            aliases.setdefault(certification.merged_into, []).append(certification.name)
    by_vendor: dict[str, list[str]] = {}
    for certification in rows:
        if certification.hidden or certification.merged_into:
            continue
        if certification.origin == 'llm' or certification.vendor_manual or certification.id in aliases:
            entry = ' | '.join([certification.name, *aliases.get(certification.id, [])])
            by_vendor.setdefault(certification.vendor or NO_VENDOR, []).append(entry)
    hidden = [c.name for c in rows if c.hidden]
    head = '# Written by `cli export-certifications` from the database. Entries here win over certifications.yaml.\n'
    return head + yaml.safe_dump(by_vendor | ({HIDDEN: hidden} if hidden else {}), allow_unicode=True, sort_keys=False, width=1000)
