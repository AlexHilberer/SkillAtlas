"""Skill agent: an LLM that looks into the dictionary before it proposes anything.

Read tools run directly. Write tools are only checked and returned as proposals; from `AUTO_APPLY` confidence a batch
run applies them, below it they wait in Review. A chat applies nothing until the user confirms.
"""
import difflib
import json
import re
from collections import Counter

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert

from .. import foundry
from ..dictionary import _careful
from ..models import AgentLog, Posting, PostingSkill, ProfileSkill, Skill, SkillAlias, SkillDecision
from ..taxonomy import CATEGORIES, add_skill, bump_version, find_skill
from .clean import parse_lines

KINDS = ['technical', 'tool', 'methodology', 'soft']
AUTO_APPLY = 0.8
MAX_ROUNDS = 8
MAX_JOBS = 100  # a term in more postings than this is too generic to be one skill
MAX_WORDS = 5
MATCHES = 12
SPARSE_TEXT = 1800

INSTRUCTIONS = """You maintain the skill dictionary of a job market tool for German, English and French IT job postings.
Look into the dictionary before you propose anything: search_skills finds skills and aliases (also similar spellings and
other languages), get_skill shows one skill with its aliases and the postings it occurs in. Call several tools at once.

Kinds, decided in this order:
1. tool: something concrete you use to solve problems: a programming, query or markup language, an operating system, a product, framework
   or library (Python, SQL, Java, JSON, Linux, Windows, Excel, Docker, Kubernetes, PostgreSQL, Power BI, React, SAP, Jira, Microsoft Teams).
2. technical: a general field or concept, not a thing you use (Machine Learning, Cybersecurity, Networking, DNS, Cloud Computing, Statistics,
   Data Engineering, ERP and CRM as classes of systems). Interface and protocol standards are technical too (REST APIs, SOAP, gRPC,
   TCP/IP, OAuth); concrete software and languages are tools.
3. methodology: a practice, discipline or way of working, also a technical one (Agile, CI/CD, Software Architecture, Software Testing,
   Security Monitoring, Incident Management, Technical Documentation, ITIL, Data Governance).
4. soft: personal traits and business, legal, finance or industry knowledge outside IT (Communication, Compliance, Accounting, Sales, IFRS,
   FinTech, Payment Processing, KPI).
Categories (not for soft): platform (one concrete cloud, data or business platform such as Azure, SAP, Salesforce or ServiceNow; operating systems,
  office and collaboration suites such as Microsoft 365, Microsoft Office, OneDrive and Google Workspace, and infrastructure concepts are not platforms), database, bi, pipeline,
  ai, devops, language, other.

Rules:
- A term that already is an alias or a spelling of a skill gets propose_alias, never a second skill. Search first, also for the
  English name and for translations.
- A new skill is one concrete skill. Collective words such as "Management", "Documentation" or "Testing" alone, degrees, job titles,
  years of experience, spoken languages and company facts are no skills. Use the established English name.
- The term of an alias or a new skill must stand in the posting letter by letter, one to five words.
- confidence: 0 to 1. From 0.8 the change is applied, below it a person reviews it.
- A tool error says what was wrong: correct it and try again. Without anything worth proposing, propose nothing and say so briefly."""

SPARSE = """Task: the posting below has few skills the dictionary knows. Read what the candidate must bring and propose every skill,
knowledge, method, tool, field of work or personal trait that is missing. Skip skills named in `known`."""
KIND_REVIEW = """Task: check the kind of the skills below against the kinds above. Look at get_skill when a name alone does not tell. Propose
propose_kind only where the kind is wrong."""
CLEAN_REVIEW = """Task: go through the skills below, which are learned and sorted by name. For every skill decide: keep it, or
- propose_merge into the established skill when it is the same thing under another name or a narrower variant that nobody asks for on its own
  (search_skills finds the candidate, also among skills outside the list);
- propose_remove when it is not a skill in this form: a made-up compound, a fragment, a job title, a degree, a collective word or something no
  posting would name like that;
- propose_kind or propose_category when kind or category are wrong.
Keep a skill when in doubt."""
CATEGORY_REVIEW = """Task: the skills below are filed under the category platform. Propose propose_category (usually other) for every one that is
not one concrete cloud, data or business platform, such as an operating system, an office or collaboration suite or an infrastructure concept."""


def _fn(name: str, description: str, properties: dict) -> dict:
    return {'type': 'function', 'name': name, 'description': description, 'strict': True,
            'parameters': {'type': 'object', 'additionalProperties': False, 'required': list(properties), 'properties': properties}}


STR, NUM = {'type': 'string'}, {'type': 'number'}
TOOLS = [
    _fn('search_skills', 'Finds skills and aliases by name, also in other languages and similar spellings.', {'query': STR}),
    _fn('get_skill', 'One skill: kind, category, origin, aliases and the number of postings.', {'name': STR}),
    _fn('propose_alias', 'Proposes another spelling or translation of an existing skill.',
        {'term': STR, 'skill': STR, 'confidence': NUM}),
    _fn('propose_skill', 'Proposes a new skill with the spellings it is found under.',
        {'name': STR, 'kind': {'type': 'string', 'enum': KINDS}, 'category': {'type': 'string', 'enum': CATEGORIES},
         'aliases': {'type': 'array', 'items': STR}, 'confidence': NUM}),
    _fn('propose_category', 'Proposes another category for an existing skill.',
        {'skill': STR, 'category': {'type': 'string', 'enum': CATEGORIES}, 'confidence': NUM}),
    _fn('propose_merge', 'Proposes to merge a learned skill into another skill: its spellings and postings move over.',
        {'skill': STR, 'into': STR, 'confidence': NUM}),
    _fn('propose_remove', 'Proposes to delete a learned skill that does not exist in this form.', {'skill': STR, 'confidence': NUM}),
    _fn('propose_kind', 'Proposes another kind for an existing skill.',
        {'skill': STR, 'kind': {'type': 'string', 'enum': KINDS}, 'confidence': NUM}),
]


class ToolError(ValueError):
    pass


def _words(text: str) -> list[str]:
    return re.findall(r'\w+', text.lower())


class Turn:
    """State of one conversation: the posting it is about, what it looked at and what it proposes."""

    def __init__(self, db, posting_text: str | None = None):
        self.db, self.text = db, (posting_text or '').lower() or None
        self.proposals: list[dict] = []
        self.steps: list[str] = []
        self.rounds = self.errors = 0
        self._index: list[tuple[str, str, int]] | None = None

    def _aliases(self) -> list[tuple[str, str, int]]:
        if self._index is None:
            self._index = list(self.db.execute(select(SkillAlias.key, SkillAlias.alias, SkillAlias.skill_id)
                                               .join(Skill).where(Skill.active)).all())
        return self._index

    def _jobs(self, skill_id: int) -> int:
        return self.db.scalar(select(func.count()).select_from(PostingSkill).where(PostingSkill.skill_id == skill_id)) or 0

    def _in_postings(self, term: str) -> int:
        return self.db.scalar(select(func.count()).select_from(Posting).where(
            Posting.text.is_not(None), func.lower(Posting.text).contains(term.lower(), autoescape=True))) or 0

    def _skill(self, name: str) -> Skill:
        skill = find_skill(self.db, name)
        if skill is None or not skill.active:
            raise ToolError(f'no skill {name!r}: search_skills first, or propose a new skill')
        return skill

    # read tools
    def search_skills(self, query: str):
        query = query.strip().lower()
        if len(query) < 2:
            raise ToolError('query too short')
        words, scored = set(_words(query)), {}
        for key, alias, skill_id in self._aliases():
            if key == query:
                score = 100
            elif len(key) >= 4 and (key in query or query in key):
                score = 80
            else:
                overlap = len(words & set(_words(key))) / max(1, len(words | set(_words(key))))
                score = max(overlap * 70, difflib.SequenceMatcher(None, key, query).ratio() * 75)
            if score >= 50 and score > scored.get(skill_id, (0, ''))[0]:
                scored[skill_id] = (score, alias)
        best = sorted(scored.items(), key=lambda kv: -kv[1][0])[:MATCHES]
        skills = {s.id: s for s in self.db.scalars(select(Skill).where(Skill.id.in_([i for i, _ in best])))}
        return [{'skill': skills[i].name, 'kind': skills[i].kind, 'category': skills[i].category, 'matched': alias,
                 'jobs': self._jobs(i)} for i, (_, alias) in best]

    def get_skill(self, name: str):
        skill = self._skill(name)
        aliases = self.db.scalars(select(SkillAlias.alias).where(SkillAlias.skill_id == skill.id).limit(40)).all()
        return {'skill': skill.name, 'kind': skill.kind, 'category': skill.category, 'origin': skill.origin,
                'aliases': aliases, 'jobs': self._jobs(skill.id)}

    # proposals, checked here and never applied here
    def _in_text(self, term: str) -> None:
        words = _words(term)
        if not 1 <= len(words) <= MAX_WORDS or len(term.strip()) < 2:
            raise ToolError(f'{term!r}: one to {MAX_WORDS} words')
        if self.text is not None and term.strip().lower() not in self.text:
            raise ToolError(f'{term!r} does not stand in the posting letter by letter')

    def _propose(self, proposal: dict, label: str, confidence: float):
        self.proposals.append({**proposal, 'confidence': max(0.0, min(1.0, confidence)), 'label': label})
        return {'ok': True, 'proposal': label}

    def propose_alias(self, term: str, skill: str, confidence: float):
        term = re.sub(r'\s+', ' ', term).strip()
        self._in_text(term)
        target = self._skill(skill)
        if (owner := find_skill(self.db, term)) is not None:
            raise ToolError(f'{term!r} already is a spelling of {owner.name!r}')
        if self._in_postings(term) > MAX_JOBS:
            raise ToolError(f'{term!r} is in more than {MAX_JOBS} postings: too generic for an alias')
        return self._propose({'type': 'alias', 'term': term, 'skill': target.name}, f'{term!r} is {target.name}', confidence)

    def propose_skill(self, name: str, kind: str, category: str, aliases: list[str], confidence: float):
        name = re.sub(r'\s+', ' ', name).strip()
        if not name or len(name) > 80:
            raise ToolError('name empty or too long')
        if (owner := find_skill(self.db, name)) is not None:
            raise ToolError(f'{name!r} already exists as {owner.name!r}: use propose_alias')
        terms = [re.sub(r'\s+', ' ', a).strip() for a in aliases if a.strip()]
        for term in terms:
            self._in_text(term)
            if (owner := find_skill(self.db, term)) is not None:
                raise ToolError(f'{term!r} already is a spelling of {owner.name!r}')
        if self.text is not None and not terms:
            raise ToolError('give the spelling from the posting in aliases')
        for term in terms or [name]:
            if self._in_postings(term) > MAX_JOBS:
                raise ToolError(f'{term!r} is in more than {MAX_JOBS} postings: too generic for one skill, be more specific')
        return self._propose({'type': 'skill', 'name': name, 'kind': kind, 'category': None if kind == 'soft' else category,
                              'aliases': terms}, f'new {kind} skill {name!r}', confidence)

    def propose_kind(self, skill: str, kind: str, confidence: float):
        target = self._skill(skill)
        if target.kind == kind:
            raise ToolError(f'{target.name!r} already is {kind}')
        return self._propose({'type': 'kind', 'skill': target.name, 'kind': kind}, f'{target.name!r}: {target.kind} -> {kind}', confidence)

    def propose_category(self, skill: str, category: str, confidence: float):
        target = self._skill(skill)
        if target.origin == 'seed':
            raise ToolError(f'{target.name!r} comes from the seed: its category changes in taxonomy/categories.yaml')
        if target.kind == 'soft' or target.category == category:
            raise ToolError(f'{target.name!r} has no category to change to {category}')
        return self._propose({'type': 'category', 'skill': target.name, 'category': category},
                             f'{target.name!r}: {target.category} -> {category}', confidence)

    def _learned(self, name: str) -> Skill:
        skill = self._skill(name)
        if skill.origin in ('seed', 'manual'):
            raise ToolError(f'{skill.name!r} comes from the seed or was set by hand: it is not changed here')
        if self.db.get(ProfileSkill, skill.id):
            raise ToolError(f'{skill.name!r} is in the profile')
        return skill

    def propose_merge(self, skill: str, into: str, confidence: float):
        source, target = self._learned(skill), self._skill(into)
        if source.id == target.id:
            raise ToolError('a skill cannot be merged into itself')
        return self._propose({'type': 'merge', 'skill': source.name, 'into': target.name}, f'{source.name!r} -> {target.name!r}', confidence)

    def propose_remove(self, skill: str, confidence: float):
        target = self._learned(skill)
        return self._propose({'type': 'remove', 'skill': target.name}, f'remove {target.name!r}', confidence)

    def call(self, name: str, args: dict):
        if name not in {t['name'] for t in TOOLS}:
            raise ToolError(f'unknown tool {name}')
        return getattr(self, name)(**args)


def converse(db, settings, instructions: str, message: str, turn: Turn, history: list[dict] | None = None) -> tuple[str, int]:
    """The tool loop. Returns the reply and the tokens used."""
    items, tokens = (history or []) + [{'role': 'user', 'content': message}], 0
    for _ in range(MAX_ROUNDS):
        turn.rounds += 1
        res = foundry.respond(settings, instructions=f'{INSTRUCTIONS}\n\n{instructions}', input=items, tools=TOOLS)
        tokens += (res.get('usage') or {}).get('total_tokens', 0)
        output = res.get('output') or []
        calls = [o for o in output if o.get('type') == 'function_call']
        if not calls:
            return foundry.output_text(output), tokens
        items += output
        for call in calls:
            try:
                args = json.loads(call.get('arguments') or '{}')
                result = turn.call(call['name'], args)
                turn.steps.append(f"{call['name']}({', '.join(str(v) for v in args.values() if isinstance(v, str))})")
            except (ToolError, TypeError, json.JSONDecodeError) as e:
                turn.errors += 1
                result = {'error': str(e)}
            items.append({'type': 'function_call_output', 'call_id': call['call_id'],
                          'output': json.dumps(result, ensure_ascii=False, default=str)})
    return 'No result within the allowed rounds.', tokens


# ---------------------------------------------------------------- applying
def apply_proposal(db, proposal: dict, decided_by: str, status: str = 'applied') -> bool:
    """Applies one proposal, or for status 'pending' stores it for Review. Returns whether the dictionary changed."""
    kind = proposal['type']
    if kind == 'kind':
        skill = find_skill(db, proposal['skill'])
        if skill is None:
            return False
        skill.kind = proposal['kind']
        skill.category = None if skill.kind == 'soft' else skill.category or 'other'
        return True
    if kind in ('merge', 'remove'):
        return _fold(db, proposal)
    if kind == 'category':
        skill = find_skill(db, proposal['skill'])
        if skill is None or skill.origin == 'seed' or skill.kind == 'soft':
            return False
        skill.category = proposal['category']
        return True
    if kind == 'alias':
        skill, terms = find_skill(db, proposal['skill']), [proposal['term']]
    else:
        skill, terms = None, proposal['aliases'] or [proposal['name']]
    for term in terms:
        if db.get(SkillDecision, term.lower()) is None:
            db.add(SkillDecision(term=term.lower(), display=term, verdict='alias' if skill else 'skill',
                                 target=skill.name if skill else proposal['name'], kind=skill.kind if skill else proposal['kind'],
                                 category=skill.category if skill else proposal['category'], confidence=proposal['confidence'],
                                 postings=1, status=status, decided_by='llm'))
    if status != 'applied':
        return False
    if skill:
        add_skill(db, skill.name, skill.kind, [_careful(proposal['term'])], origin='llm', category=skill.category)
    else:
        add_skill(db, proposal['name'], proposal['kind'], [_careful(proposal['name']), *map(_careful, proposal['aliases'])],
                  origin='llm', category=proposal['category'])
    return True


def _fold(db, proposal: dict) -> bool:
    """Merges a learned skill into another or deletes it; a removed spelling is remembered as noise."""
    source = find_skill(db, proposal['skill'])
    if source is None or source.origin in ('seed', 'manual') or db.get(ProfileSkill, source.id):
        return False
    if proposal['type'] == 'merge':
        target = find_skill(db, proposal['into'])
        if target is None or target.id == source.id:
            return False
        db.execute(SkillAlias.__table__.update().where(SkillAlias.skill_id == source.id).values(skill_id=target.id))
        db.execute(delete(PostingSkill).where(PostingSkill.skill_id == source.id))
    else:
        for alias in db.scalars(select(SkillAlias.alias).where(SkillAlias.skill_id == source.id)):
            db.execute(insert(SkillDecision).values(term=alias.lower(), display=alias, verdict='noise', target=alias, confidence=proposal['confidence'],
                                                    postings=0, status='applied', decided_by='llm').on_conflict_do_nothing(index_elements=['term']))
    db.execute(delete(Skill).where(Skill.id == source.id))
    db.flush()
    db.expire_all()
    return True


def settle(db, proposals: list[dict], decided_by: str = 'llm') -> tuple[list[dict], int]:
    """Batch run: confident proposals apply, the others wait in Review. Returns what was applied and the number waiting."""
    applied, waiting = [], 0
    for proposal in proposals:
        sure = proposal['confidence'] >= AUTO_APPLY
        changed = apply_proposal(db, proposal, decided_by, 'applied' if sure else 'pending')
        if sure and changed:
            applied.append(proposal)
        elif proposal['type'] in ('alias', 'skill'):
            waiting += not sure
    if applied:
        bump_version(db)
    return applied, waiting


def _terms(proposal: dict) -> set[str]:
    return {proposal['term'].lower()} if proposal['type'] == 'alias' else {a.lower() for a in [proposal['name'], *proposal['aliases']]}


def agree(first: list[dict], second: list[dict]) -> tuple[list[dict], list[dict]]:
    """Proposals both of two runs make (same type, a shared term, same target or kind) and those only one of them makes."""
    def alike(a, b):
        return (a['type'] == b['type'] and _terms(a) & _terms(b)
                and (a['skill'].lower() == b['skill'].lower() if a['type'] == 'alias' else a['kind'] == b['kind']))
    agreed = [p for p in first if any(alike(p, q) for q in second)]
    return agreed, [p for p in first if p not in agreed] + [q for q in second if not any(alike(p, q) for p in first)]


def _log(db, purpose: str, subject: str, turn: Turn, applied: list[dict], tokens: int) -> None:
    db.add(AgentLog(purpose=purpose, subject=subject[:200], steps=turn.steps, proposals=turn.proposals,
                    applied=[p['label'] for p in applied], tokens=tokens))


# ---------------------------------------------------------------- jobs with few skills
def read_sparse_job(db, settings, posting: Posting) -> dict:
    known = list(db.scalars(select(Skill.name).join(PostingSkill).where(PostingSkill.posting_id == posting.id)))
    body = ' '.join(line.text for line in parse_lines(posting.text) if line.section not in ('about', 'benefits'))[:SPARSE_TEXT]
    turn = Turn(db, posting.text)
    _, tokens = converse(db, settings, SPARSE, json.dumps({'title': posting.title, 'known': known, 'text': body}, ensure_ascii=False), turn)
    applied, waiting = settle(db, turn.proposals)
    _log(db, 'sparse_job', posting.title, turn, applied, tokens)
    db.flush()
    return {'tokens': tokens, 'proposed': len(turn.proposals), 'applied': len(applied), 'waiting': waiting}


# ---------------------------------------------------------------- kinds
def _review(db, settings, marker: str, task: str, candidates, limit: int, batch: int) -> dict:
    checked = set(db.scalars(select(AgentLog.subject).where(AgentLog.purpose == marker)))
    names = [n for n in candidates if n not in checked][:limit]
    totals = Counter()
    for start in range(0, len(names), batch):
        part = names[start:start + batch]
        turn = Turn(db)
        _, tokens = converse(db, settings, task, json.dumps({'skills': part}, ensure_ascii=False), turn)
        applied, _ = settle(db, turn.proposals)
        db.add_all(AgentLog(purpose=marker, subject=name) for name in part)
        _log(db, f'{marker}_batch', f'{len(part)} skills', turn, applied, tokens)
        totals.update(checked=len(part), changed=len(applied), tokens=tokens)
        db.flush()
    return dict(totals)


def review_kinds(db, settings, limit: int = 60, batch: int = 20) -> dict:
    """Checks the kind of technical skills and tools against the rules. Returns what changed."""
    names = db.scalars(select(Skill.name).where(Skill.kind.in_(['technical', 'tool']), Skill.active).order_by(Skill.id))
    return _review(db, settings, 'kinds3', KIND_REVIEW, names, limit, batch)


def review_dictionary(db, settings, limit: int = 200, batch: int = 40) -> dict:
    """Merges, removes and corrects learned skills, going through them by name."""
    names = db.scalars(select(Skill.name).where(Skill.origin == 'llm', Skill.active).order_by(func.lower(Skill.name)))
    return _review(db, settings, 'cleanup', CLEAN_REVIEW, names, limit, batch)


def review_platforms(db, settings, limit: int = 100, batch: int = 25) -> dict:
    """Checks the learned skills filed as platform."""
    names = db.scalars(select(Skill.name).where(Skill.origin == 'llm', Skill.category == 'platform', Skill.active).order_by(Skill.id))
    return _review(db, settings, 'platforms', CATEGORY_REVIEW, names, limit, batch)


# ---------------------------------------------------------------- chat
def chat(db, settings, messages: list[dict], posting_id: int | None = None) -> dict:
    """The user talks to the agent. Nothing is applied here."""
    posting = db.get(Posting, posting_id) if posting_id else None
    turn = Turn(db, posting.text if posting else None)
    context = f'Context: posting "{posting.title}" with the text below.\n{(posting.text or "")[:3000]}' if posting else 'Context: none.'
    *history, last = [{'role': m['role'], 'content': m['content']} for m in messages]
    reply, tokens = converse(db, settings, context, last['content'], turn, history)
    _log(db, 'chat', last['content'], turn, [], tokens)
    return {'reply': reply, 'proposals': turn.proposals, 'steps': turn.steps}


def _check(proposal: dict) -> None:
    kind = proposal.get('type')
    texts = {'alias': ('term', 'skill'), 'skill': ('name', 'kind'), 'kind': ('skill', 'kind'), 'category': ('skill', 'category'), 'merge': ('skill', 'into'), 'remove': ('skill',)}.get(kind)
    if texts is None or not all(isinstance(proposal.get(k), str) and proposal[k].strip() for k in texts):
        raise ValueError(f'unknown or incomplete proposal {kind!r}')
    if proposal.get('kind', 'technical') not in KINDS or proposal.get('category') not in (*CATEGORIES, None):
        raise ValueError('unknown kind or category')
    if kind == 'skill' and not all(isinstance(a, str) for a in proposal.get('aliases', [])):
        raise ValueError('aliases must be texts')


def apply_confirmed(db, proposals: list[dict]) -> list[str]:
    """The user confirmed these proposals in the chat."""
    done = []
    for proposal in proposals:
        _check(proposal)
        proposal.setdefault('aliases', [])
        proposal.setdefault('category', None)
        proposal = {**proposal, 'confidence': 1.0}
        if apply_proposal(db, proposal, 'user'):
            done.append(proposal.get('label') or proposal['type'])
    if done:
        bump_version(db)
    return done
