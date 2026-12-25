"""Skill agent: an LLM that looks into the dictionary before it proposes anything.

Read tools run directly. Write tools are only checked and returned as proposals; from `AUTO_APPLY` confidence a batch
run applies them, below it they wait in Review. A chat applies nothing until the user confirms.
"""
import difflib
import json
import re
from collections import Counter

from sqlalchemy import func, select

from .. import foundry
from ..dictionary import _careful
from ..models import AgentLog, Posting, PostingSkill, Skill, SkillAlias, SkillDecision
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

Kinds:
- technical: programming language, technology, protocol, data format or concept of a technical field (Python, SQL, TCP/IP, Machine Learning, Linux).
- tool: a concrete product, platform or library (PostgreSQL, Power BI, Docker, Jira).
- methodology: a practice, discipline or standard of working, also a technical one (Agile, CI/CD, Software Architecture, Software Testing,
  Security Monitoring, Incident Management, Technical Documentation, ITIL, Data Governance).
- soft: personal traits and business, legal, finance or regulatory knowledge outside IT (Communication, Compliance, Accounting, Sales).
Categories (not for soft): platform, database, bi, pipeline, ai, devops, language, other.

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
        if target.origin == 'seed':
            raise ToolError(f'{target.name!r} comes from the seed: its kind changes in taxonomy/skills.yaml')
        if target.kind == kind:
            raise ToolError(f'{target.name!r} already is {kind}')
        return self._propose({'type': 'kind', 'skill': target.name, 'kind': kind}, f'{target.name!r}: {target.kind} -> {kind}', confidence)

    def call(self, name: str, args: dict):
        if name not in {t['name'] for t in TOOLS}:
            raise ToolError(f'unknown tool {name}')
        return getattr(self, name)(**args)


def converse(db, settings, instructions: str, message: str, turn: Turn, history: list[dict] | None = None) -> tuple[str, int]:
    """The tool loop. Returns the reply and the tokens used."""
    items, tokens = (history or []) + [{'role': 'user', 'content': message}], 0
    for _ in range(MAX_ROUNDS):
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
        if skill is None or skill.origin == 'seed':
            return False
        skill.kind = proposal['kind']
        skill.category = None if skill.kind == 'soft' else skill.category or 'other'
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


def settle(db, proposals: list[dict], decided_by: str = 'llm') -> tuple[list[dict], int]:
    """Batch run: confident proposals apply, the others wait in Review. Returns what was applied and the number waiting."""
    applied, waiting = [], 0
    for proposal in proposals:
        sure = proposal['confidence'] >= AUTO_APPLY
        changed = apply_proposal(db, proposal, decided_by, 'applied' if sure else 'pending')
        if sure and changed:
            applied.append(proposal)
        elif proposal['type'] != 'kind':
            waiting += not sure
    if applied:
        bump_version(db)
    return applied, waiting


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
def review_kinds(db, settings, limit: int = 60, batch: int = 20) -> dict:
    """Checks the kind of learned skills against the rules, oldest unchecked first. Returns what changed."""
    checked = set(db.scalars(select(AgentLog.subject).where(AgentLog.purpose == 'kinds')))
    names = [n for n in db.scalars(select(Skill.name).where(Skill.origin == 'llm', Skill.kind != 'soft', Skill.active)
                                   .order_by(Skill.id)) if n not in checked][:limit]
    totals = Counter()
    for start in range(0, len(names), batch):
        part = names[start:start + batch]
        turn = Turn(db)
        _, tokens = converse(db, settings, KIND_REVIEW, json.dumps({'skills': part}, ensure_ascii=False), turn)
        applied, _ = settle(db, turn.proposals)
        for name in part:
            db.add(AgentLog(purpose='kinds', subject=name, tokens=0))
        _log(db, 'kinds_batch', f'{len(part)} skills', turn, applied, tokens)
        totals.update(checked=len(part), changed=len(applied), tokens=tokens)
        db.flush()
    return dict(totals)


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
    texts = {'alias': ('term', 'skill'), 'skill': ('name', 'kind'), 'kind': ('skill', 'kind')}.get(kind)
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
