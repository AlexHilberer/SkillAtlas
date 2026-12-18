from datetime import datetime, timezone

from sqlalchemy import select

from app import foundry
from app.config import get_settings
from app.models import Certification, Posting, PostingCertification
from app.pipeline.certify import ask_certifications, certify, find, load_rules
from app.pipeline.judge import Tokens


def _job(db, text, title='Data Engineer'):
    now = datetime.now(timezone.utc)
    posting = Posting(title=title, title_key=title.lower(), text=text, first_seen=now, last_seen=now)
    db.add(posting)
    db.flush()
    return posting


def _names(db, posting):
    return sorted(db.scalars(select(Certification.name).join(PostingCertification)
                             .where(PostingCertification.posting_id == posting.id)))


def test_rules_find_named_certifications_and_skip_noise(db):
    _, rules = load_rules(db)
    assert find('* ISTQB Foundation certification is an asset', rules) == {'ISTQB': 'ISTQB'}
    assert find('Eine PL-600-Zertifizierung ist von Vorteil, ebenso AZ-104.', rules) == {'PL-600': 'Microsoft', 'AZ-104': 'Microsoft'}
    assert find('AWS Certified Solutions Architect or another AWS certification', rules) == {'AWS Certified Solutions Architect': 'AWS'}
    assert find('Any AWS certification is a plus', rules) == {'AWS certification': 'AWS'}
    assert find('We may ask for a criminal record certificate. Our ISO 27001 certified data centre.', rules) == {}
    assert find('Feel safe with SAFe and a cka', rules) == {}, 'short names count only in their own spelling'
    assert find('Architecture frameworks such as TOGAF', rules) == {} and find('* TOGAF or ArchiMate certification', rules) == {'TOGAF': 'The Open Group'}


def test_rules_rerun_only_when_they_change(db, monkeypatch, tmp_path):
    job = _job(db, 'Your profile: PMP or PRINCE2 certification.')
    assert certify(db)['certifications_checked'] >= 1 and _names(db, job) == ['PRINCE2', 'Project Management Professional']
    assert certify(db)['certifications_checked'] == 0
    db.add(Certification(name='Zorblax Certified Wizard', vendor='Zorblax', origin='llm'))
    other = _job(db, 'Zorblax Certified Wizard required.')
    assert certify(db)['certifications_checked'] >= 2, 'a learned name checks every job again'
    assert _names(db, other) == ['Zorblax Certified Wizard']


def test_the_llm_learns_names_once_per_job(db, monkeypatch):
    calls = []

    def structured(settings, *, instructions, content, schema):
        import json
        [(task, items)] = json.loads(content).items()
        calls.append(items)
        return {task: [{'id': i['id'], 'names': [{'name': 'Zorblax Wizard', 'vendor': 'Zorblax'},
                                                  {'name': 'Certified Kubernetes Administrator (CKA)', 'vendor': 'CNCF'},
                                                  {'name': 'Scrum', 'vendor': 'Not specified'}, {'name': 'zorblax wizard', 'vendor': ''}]} for i in items]}, 100
    monkeypatch.setattr(foundry, 'structured', structured)
    asked = _job(db, 'Intro.\n* A Zorblax certification (Wizard level) is a plus.\nWe offer a great team.')
    plain = _job(db, 'Python and SQL in a Scrum team.')
    later = _job(db, 'Zorblax Wizard welcome.')
    settings = get_settings()
    result = ask_certifications(db, settings, Tokens())
    assert result == {'certifications_asked': 1, 'certifications_learned': 2}, 'Scrum is new, the lower case Zorblax is not'
    assert [i['sentences'] for i in calls[0]] == ['A Zorblax certification (Wizard level) is a plus.']
    assert _names(db, asked) == ['Certified Kubernetes Administrator', 'Scrum', 'Zorblax Wizard'], 'a known name links the known one'
    assert db.scalar(select(Certification.vendor).where(Certification.name == 'Scrum')) is None
    assert ask_certifications(db, settings, Tokens())['certifications_asked'] == 0, 'asked once'
    certify(db)
    assert _names(db, later) == ['Zorblax Wizard'] and _names(db, plain) == []
    assert _names(db, asked) == ['Certified Kubernetes Administrator', 'Scrum', 'Zorblax Wizard'], 'rules keep what the LLM linked'
