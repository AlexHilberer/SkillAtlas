"""Rules for seniority, experience, education, languages, employment, working model and salary (DE, EN, FR)."""
import re

from sqlalchemy import select, text, update

from ..models import Posting, TitleDecision
from ..scales import EDUCATION
from .clean import Line, cue


def rx(pattern: str) -> re.Pattern:
    return re.compile(pattern, re.I)


TITLE_SENIORITY = [
    ('intern', rx(r'\bintern(ship)?\b|prakti(kum|kant)|\bstag(e|iaire)\b|werkstudent|working student|trainee|student assistant'
                  r'|abschlussarbeit|bachelorarbeit|masterarbeit|\bthesis\b|alternan(t|ce)|ausbildung|duales studium')),
    ('lead', rx(r'\b(tech(nical)?[\s-]?|team[\s-]?)?lead(er)?\b|\bhead of\b|leiter|teamleit|leitung|responsable|chef de|director')),
    ('senior', rx(r'\b(senior|sr|principal|staff|expert|experte|expérimenté|confirmé)\b')),
    ('junior', rx(r'\b(junior|jr|graduate|entry[\s-]level|débutant|berufseinsteiger|absolvent)')),
]
JOB_LEVELS = {'internship': 'intern', 'entry level': 'junior', 'associate': 'mid', 'director': 'lead',
              'executive': 'lead'}
# The first type that matches wins, so special ones come before general ones.
JOB_TYPES = [
    ('data_engineering', rx(r'\b(data|daten|big data|analytics|etl|elt|dwh|bi|warehouse|lakehouse|databricks|snowflake|fabric)[\s\-/&]*(platform|warehouse|pipeline|ops)?'
                            r'[\s\-/&]*(engineer|ingenieur|ingénieur|entwickl|developer|architect|architekt|développeur)|ing[ée]nieure?\b.{0,12}\b(data|données)\b|\b(dataops|dwh|etl)\b|business intel(ligence)? engineer')),
    ('ai', rx(r'machine learning|deep learning|data scien|computer vision|\b(ai(?! native)|ki|ia|ml|mlops|llm|llmops|nlp|genai|agentic)\b|\b(ki|ai)-|artificial|generative'
              r'|künstliche|intelligence artificielle|applied scien')),
    ('analytics', rx(r'(?<!soc )analyst|analytics|\bbi\b|business intelligence|power ?bi|tableau|reporting|\banalyse')),
    ('engineering', rx(r'mechanic|maschinenbau|\bcivil\b|electronic|elektr|chemical|process engineer|spacecraft|flight|radar|missile|aviation|\bphy\b|cryogenic|robotics(?!.*software)'
                       r'|\br&d\b|\bmep\b|constellation|geoscience|cooling')),
    ('cloud', rx(r'^(?!.*(embedded|supply chain)).*?(devops|devsecops|\bsre\b|reliability|platform|plateforme|plattform|cloud|kubernetes|openshift|infrastru[ck]t|administrat|\badmin\b|linux|data ?cent(er|re)|security|\bsoc\b|cyber'
                 r'|\b(system|network|systems|netzwerk|it-system)[\s\-]*(engineer|ingenieur|specialist)|\baws\b|\bazure\b)')),
    ('data', rx(r'\bdata\b|\bdaten|données|\bdatenbank|database|\bsql\b|\bfabric\b|\bdbt\b|databricks|snowflake')),
    ('software', rx(r'software|developer|entwickl|développeur|full[\s\-]?stack|front[\s\-]?end|back[\s\-]?end|programm(er|ierer)|\b(java|python|web|sap)\b|(?<!\w)(\.net|c\+\+|c#)(?!\w)'
                    r'|test(ing)?\b.{0,12}\bengineer|\bqa\b|engineer|ingenieur|ingénieur')),
    ('consulting', rx(r'consult|berater|beratung|archite[ck]t|manager|management|\bowner\b|scrum|project|projekt|\bpmo?\b|\blead(?!.*research)|head of|leiter')),
]
# Titles that are outside IT without asking the LLM; only checked for job types the IT rules did not catch.
OFF_TOPIC_TITLES = rx(r'sekret[äa]r|verkäufer|buchhalt|accountant|accounting|controller|controlling|recruit|talent acquisition'
                      r'|einkäufer|\beinkauf|procurement|purchas|marketing|vertrieb|(?<!pre-)(?<!pre)\bsales\b(?!force)|steuerfach|\btax\b'
                      r'|\bhr\b|human resources|personalreferent|finance|finanz|treasury|kundenservice|customer service|innendienst'
                      r'|elektroniker|mechaniker|konstrukteur|jurist|legal counsel|rechtsanwalt|pflege')
IT_WORDS = rx(r'\b(it|sap|erp|crm|dynamics|salesforce|software|data|daten)\b')
# Level from wording in the requirements, most senior first, when neither title nor years give one.
LEVEL_CUES = [
    ('senior', rx(r'langjährige|extensive experience|many years|umfangreiche (berufs)?erfahrung')),
    ('mid', rx(r'mehrjährige|several years|fundierte|solid experience|proven experience|einschlägige berufserfahrung')),
    ('junior', rx(r'erste (praktische |berufliche )?(berufs)?erfahrung|first (professional |practical )?experience|berufseinsteiger'
                  r'|entry[\s-]level|absolvent|young professional|recent graduate')),
]
YEARS = rx(r'(\d{1,2})\s*(?:\+|plus)?\s*(?:(?:-|–|bis|to|à|and|und)\s*(\d{1,2})\s*\+?)?\s*(?:jahre?n?|years?|yrs?|ans|années)\b')
EXPERIENCE = rx(r'erfahrung|experience|expérience|tätigkeit|beruf|background')
COMPANY_HISTORY = rx(r'\bunser|\bour\b|\bwir\b|\bwe\b|seit |since|\bnotre|\bnous\b|founded|gegründet|standort|\bcompany\b')
DEGREES = {
    'phd': rx(r'\bph\.?\s?d\b|promotion\b|doctorate|doctorat|doktor'),
    'master': rx(r"\bmaster(?:'?s|abschluss|studium)?\b(?!\s*data)|\bdiplom\b|\bm\.?\s?sc\b|bac\s?\+\s?5|ingénieur diplômé|école d.ingénieur"),
    'bachelor': rx(r"\bbachelor|\bb\.?\s?sc\b|bac\s?\+\s?3|abgeschlossenes.{0,30}studium|hochschulabschluss|studium|university degree"
                   r"|\bdegree in\b|diplôme universitaire|licence en"),
    'vocational': rx(r'ausbildung|apprenticeship|fachinformatiker|vocational|bac\s?\+\s?2|\bbts\b'),
}
LANGUAGES = {
    'de': r'deutsch|german|allemand', 'en': r'englis[ch]+|anglais', 'fr': r'französisch|french|français',
    'lb': r'luxemburgisch|luxembourgish|luxembourgeois', 'nl': r'niederländisch|dutch|néerlandais',
    'it': r'italienisch|italian|italien', 'es': r'spanisch|spanish|espagnol', 'pl': r'polnisch|polish|polonais',
    'pt': r'portugiesisch|portuguese|portugais',
}
LANGUAGE = rx('|'.join(rf'(?P<{code}>\b(?:{names})(?:e?s|e|-)?(?:[\s-]?(?:sprach|kenntnis)\w*)?(?!\w))'
                       for code, names in LANGUAGES.items()))
LEVEL = rx(r'(?P<cefr>\b[ABC][12]\b)'
           r'|(?P<C2>muttersprach|native|langue maternelle|mother tongue|bilingu)'
           r'|(?P<C1>verhandlungssicher|fließend|fluen|courant|proficien|sehr gute|excellent|ausgezeichnet|stilsicher|très bon|maîtrise'
           r'|advanced|full professional|perfect|parfait|exzellent|strong|sichere)'
           r'|(?P<B2>\bgute|\bgood|\bbonn?e?\b|professional|working knowledge|solide|\bsolid)'
           r'|(?P<A2>grundkenntnisse|\bbasic|notions|elementar)')
LANGUAGE_CONTEXT = rx(r'kenntnis|language|sprach|speak|spoken|written|writing|langue|parl[ée]|wort und schrift|mündlich|oral|écrit'
                      r'|command|niveau|level|communicat|kommunizier|auf deutsch|a plus\b|assets?\b|advantage|atout|von vorteil|mandatory|required')
NOT_REQUIRED = rx(r'not a pre-?requisite|not required|not mandatory|nicht erforderlich|kein muss|pas (requis|obligatoire|nécessaire)')
LIST_GAP = rx(r'[\s,/&\-]*\(?(and/or|und/oder|et/ou|and|und|et|or|oder|ou)?[\s,/&]*(in\s)?')
SINGULAR_VERB = rx(r'\s+(is|ist|est|wäre|would be|serait)\b')
NEARBY = 60
CLAUSE = rx(r'[,;.()/]|\b(und|and|et|as well as|sowie)\b')
OR = rx(r'\b(or|oder|ou|and/or|und/oder|et/ou)\b')


def seniority(title: str, job_level: str | None = None) -> str | None:
    return next((level for level, pattern in TITLE_SENIORITY if pattern.search(title)), None) \
        or JOB_LEVELS.get((job_level or '').lower())


def job_type(title: str) -> str:
    return next((name for name, pattern in JOB_TYPES if pattern.search(title)), 'other')


def sync_job_types(db) -> None:
    """Stored jobs follow a change of the rules; a type the model gave the job (or, before that, its title) stays."""
    rows = db.execute(select(Posting.id, Posting.title, Posting.job_type, Posting.job_type_model, TitleDecision.job_type)
                      .outerjoin(TitleDecision, TitleDecision.title_key == Posting.title_key)).all()
    for posting_id, title, stored, asked, decided in rows:
        if (current := asked or decided or job_type(title)) != stored:
            db.execute(update(Posting).where(Posting.id == posting_id).values(job_type=current))


def level_from_text(lines: list[Line]) -> str | None:
    requirements = ' '.join(line.text for line in lines if line.section in ('requirements', 'preferred'))
    return next((level for level, pattern in LEVEL_CUES if pattern.search(requirements)), None)


def sync_levels(db, posting_id: int | None = None) -> None:
    """A job without a level in its title gets one from its minimum years, lead is a role, so years never give it. A level the model was sure of wins over both."""
    only, params = ('AND id = :id', {'id': posting_id}) if posting_id else ('', {})
    db.execute(text(f"""
        UPDATE silver_posting SET seniority_source = 'years', seniority_suggested = NULL,
               seniority = CASE WHEN years_min <= 1 THEN 'junior' WHEN years_min <= 4 THEN 'mid' ELSE 'senior' END
        WHERE coalesce(seniority_source, '') NOT IN ('title', 'manual') AND years_min IS NOT NULL {only}"""), params)
    db.execute(text(f"UPDATE silver_posting SET seniority = NULL, seniority_source = NULL WHERE seniority_source = 'years' AND years_min IS NULL {only}"), params)
    db.execute(text(f"""
        UPDATE silver_posting SET seniority = seniority_model, seniority_source = 'llm', seniority_suggested = NULL
        WHERE seniority_model IS NOT NULL AND coalesce(seniority_source, '') <> 'manual' {only}"""), params)


def years_of_experience(lines: list[Line]) -> tuple[int | None, int | None]:
    """The first figure in the requirements, otherwise the first one in the rest of the job description."""
    for sections, limit in ((('requirements',), 20), (('other', 'tasks', 'preferred'), 12)):
        for line in lines:
            for m in YEARS.finditer(line.text) if line.section in sections else ():
                low, high = int(m[1]), int(m[2]) if m[2] else None
                around = line.text[max(0, m.start() - 60):m.end() + 60]
                if 0 < low <= limit and EXPERIENCE.search(around) and not COMPANY_HISTORY.search(around):
                    return low, high if high and high >= low else None
    return None, None


def education(lines: list[Line]) -> str | None:
    """The lowest degree that is accepted."""
    text = '\n'.join(line.text for line in lines if line.section in ('requirements', 'other', 'preferred'))
    return next((level for level in EDUCATION if DEGREES[level].search(text)), None)


def languages(lines: list[Line]) -> dict[str, tuple[str | None, str]]:
    """language -> (CEFR level, required | preferred | alternative)."""
    found: dict[str, tuple[str | None, str]] = {}
    order = ['preferred', 'alternative', 'required']
    for line in lines:
        if line.section == 'benefits':
            continue
        for sentence in re.split(r'(?<=[.;!])\s+', line.text):
            if NOT_REQUIRED.search(sentence):
                continue
            for group in _language_groups(sentence):
                start, end = group[0].start(), group[-1].end()
                around = sentence[max(0, start - NEARBY):end + NEARBY]
                levels = [m for m in LEVEL.finditer(sentence) if start - NEARBY <= m.start() and m.end() <= end + NEARBY]
                if not levels and not LANGUAGE_CONTEXT.search(around):
                    continue
                kind = _language_importance(sentence, group, line)
                for mention in group:
                    level = min(levels, key=lambda lv: _distance(sentence, mention, lv), default=None)
                    value = level and (level['cefr'].upper() if level['cefr'] else level.lastgroup)
                    old = found.get(mention.lastgroup)
                    if old is None or order.index(kind) > order.index(old[1]) or (old[1] == kind and not old[0]):
                        found[mention.lastgroup] = (value or (old[0] if old else None), kind)
    return found


def _language_groups(sentence: str) -> list[list[re.Match]]:
    """Mentions that form one list, such as "French, German or English"."""
    groups: list[list[re.Match]] = []
    for mention in LANGUAGE.finditer(sentence):
        gap = sentence[groups[-1][-1].end():mention.start()] if groups else None
        new_clause = gap and gap.strip() == ',' and SINGULAR_VERB.match(sentence, mention.end())
        if groups and LIST_GAP.fullmatch(gap) and not new_clause:
            groups[-1].append(mention)
        else:
            groups.append([mention])
    return groups


def _distance(text: str, a: re.Match, b: re.Match) -> int:
    between = text[a.end():b.start()] if b.start() >= a.end() else text[b.end():a.start()]
    return len(between) + 20 * len(CLAUSE.findall(re.sub(r'^\W+|\W+$', '', between)))


def _language_importance(sentence: str, group: list[re.Match], line: Line) -> str:
    """Cues such as "a plus" count within the clause around the list."""
    before = max(sentence.rfind(c, 0, group[0].start()) for c in ',(;') + 1
    ends = [i for c in ',(;)' if (i := sentence.find(c, group[-1].end())) >= 0]
    if line.preferred or cue('preferred').search(sentence[before:min(ends, default=len(sentence))]):
        return 'preferred'
    return 'alternative' if OR.search(sentence[group[0].start():group[-1].end()]) else 'required'


def employment_type(title: str, text: str) -> str | None:
    rules = [('working_student', title, r'werkstudent|working student|étudiant'),
             ('apprenticeship', title, r'ausbildung|apprentic|duales studium|alternan'),
             ('internship', title, r'\bintern(ship)?\b|prakti(kum|kant)|\bstag(e|iaire)\b'),
             ('freelance', title + '\n' + text, r'\bfreelanc|freiberuf|\bindépendant\b'),
             ('permanent', text, r'unbefristet|festanstellung|permanent (position|contract|role|employment)|\bCDI\b'
                                 r'|durée indéterminée|open-ended'),
             ('temporary', text, r'\bbefristet|fixed[\s-]term|\bCDD\b|temporary (position|contract)|durée déterminée')]
    return next((name for name, where, pattern in rules if rx(pattern).search(where)), None)


def workload(title: str, text: str, job_type: str | None) -> str | None:
    both = rx(r'(voll|full)[\s-]*(zeit|time)?\s*(/|oder|or|und|&)\s*-?\s*(teil|part)[\s-]?(zeit|time)'
              r'|teilzeit (ist )?möglich|temps partiel possible')
    if both.search(text) or both.search(title) or {'fulltime', 'parttime'} <= set(re.split(r',\s*', job_type or '')):
        return 'flexible'
    if rx(r'\b(teilzeit|part[\s-]time|temps partiel)\b').search(title) or 'parttime' in (job_type or ''):
        return 'part_time'
    if 'fulltime' in (job_type or '') or rx(r'vollzeit|full[\s-]time|temps plein').search(text):
        return 'full_time'
    return None


def working_model(title: str, text: str, is_remote: bool) -> str | None:
    if rx(r'(100\s?%|fully|full|completely|vollständig|komplett)[\s-]*remote|remote[\s-]only|100\s?% home').search(text) \
            or rx(r'\bremote\b').search(title):
        return 'remote'
    if rx(r'hybrid(es|e|er)?[\s-]+(work|arbeit|model|setup|role|position|home)|mobile[sn]? arbeiten|home[\s-]?office'
          r'|télétravail|teleworking|(days?|tage?)[^.\n]{0,25}(remote|from home)|remote[\s-](work|arbeit|option|anteil|days|tage)'
          r'|work(ing)? from home|arbeitsmodell[^.\n]{0,20}hybrid|\bhybrid\b(?!\s+(cloud|infra|search))').search(text):
        return 'hybrid'
    if rx(r'\b(on[\s-]?site|vor ort|sur site|präsenz)\b').search(text):
        return 'onsite'
    return 'remote' if is_remote else None


AMOUNT = r'(\d{2,3}(?:[.,\' ]\d{3})|\d[.,]\d{3}|\d{2,3}(?:[.,]\d)?\s?k|\d{4,6})(?:,\d{2}|,-)?'
CURRENCY = r'(?:€|eur\b|euro\b)'
SALARY = rx(rf'(?:{CURRENCY}\s*)?{AMOUNT}\s*{CURRENCY}?\s*(?:-|–|—|bis|to|à|and|und)\s*(?:zu\s*)?{CURRENCY}?\s*{AMOUNT}\s*{CURRENCY}?')
SINGLE_SALARY = rx(rf'(?:{CURRENCY}\s*{AMOUNT}|{AMOUNT}\s*{CURRENCY})')
SALARY_CONTEXT = rx(r'gehalt|salary|salaire|vergütung|rémunération|compensation|brutto|gross|brut\b|package|verdien|per year|p\.\s?a|jahres')
PER_YEAR = {'yearly': 1, 'monthly': 12, 'weekly': 52, 'daily': 220, 'hourly': 2080}


def salary_from_source(payload: dict) -> tuple[int, int] | None:
    factor = PER_YEAR.get(str(payload.get('interval') or '').lower())
    low, high = payload.get('min_amount'), payload.get('max_amount')
    if not factor or not (low or high) or payload.get('currency', 'EUR') != 'EUR':
        return None
    return round((low or high) * factor), round((high or low) * factor)


def salary_from_text(text: str) -> tuple[int, int] | None:
    for line in text.split('\n'):
        if not SALARY_CONTEXT.search(line) or not rx(CURRENCY).search(line):
            continue
        m = SALARY.search(line) or SINGLE_SALARY.search(line)
        values = [_amount(g) for g in m.groups() if g] if m else []
        if values and max(values) < 15000 and rx(r'monat|month|mois').search(line):
            values = [v * 12 for v in values]
        if values and 15000 <= min(values) and max(values) <= 400000:
            return min(values), max(values)
    return None


def _amount(raw: str) -> int:
    if raw.lower().endswith('k'):
        return round(float(raw[:-1].strip().replace(',', '.')) * 1000)
    return int(re.sub(r'\D', '', raw))
