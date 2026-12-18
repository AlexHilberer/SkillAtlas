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


def test_vendors_follow_the_taxonomy_spelling(db):
    from app.pipeline.certify import canonical_vendor, load_taxonomy
    spellings = load_taxonomy(db).spellings
    assert canonical_vendor(db, 'Project Management Institute (PMI)', spellings) == 'PMI'
    assert canonical_vendor(db, 'International Organization for Standardization (ISO)', spellings) == 'ISO'
    assert canonical_vendor(db, 'google cloud', spellings) == 'Google'
    assert canonical_vendor(db, 'Zorblax Guild', spellings) == 'Zorblax Guild', 'an unknown vendor becomes a new one'
    assert canonical_vendor(db, 'Not specified', spellings) is None


def test_certify_tidies_vendors_but_keeps_those_set_by_hand(db):
    db.add_all([Certification(name='PMI Agile Certified Practitioner', vendor='Project Management Institute (PMI)', origin='llm'),
                Certification(name='PRINCE2', vendor='Somebody', origin='seed'),
                Certification(name='CISSP', vendor='My Choice', origin='seed', vendor_manual=True)])
    db.flush()
    certify(db)
    vendors = dict(db.execute(select(Certification.name, Certification.vendor)).all())
    assert (vendors['PMI Agile Certified Practitioner'], vendors['PRINCE2'], vendors['CISSP']) == ('PMI', 'PeopleCert', 'My Choice')


def test_merged_and_hidden_names_stay_so_and_export_to_the_taxonomy(db, monkeypatch, tmp_path):
    import shutil

    import yaml

    from app.pipeline import certify as module
    from app.pipeline.certify import export
    azure = Certification(name='Azure Administrator Associate', vendor='Microsoft', origin='llm')
    standard = Certification(name='ISO/IEC 27001', vendor='ISO', origin='llm')
    db.add_all([azure, standard])
    job = _job(db, 'AZ-104 or Azure Administrator Associate, ISO/IEC 27001 and PMP.')
    certify(db)
    az104 = db.scalar(select(Certification).where(Certification.name == 'AZ-104'))
    azure.merged_into, standard.hidden = az104.id, True
    db.flush()
    certify(db)
    assert _names(db, job) == ['AZ-104', 'Project Management Professional']
    exported = yaml.safe_load(export(db))
    assert exported == {'Microsoft': ['AZ-104 | Azure Administrator Associate'], '_hidden': ['ISO/IEC 27001']}

    shutil.copy(get_settings().taxonomy_dir / 'certifications.yaml', tmp_path)
    (tmp_path / 'certifications_learned.yaml').write_text(export(db), encoding='utf-8')
    monkeypatch.setattr(module, 'get_settings', lambda: get_settings().model_copy(update={'taxonomy_dir': tmp_path}))
    db.query(PostingCertification).delete()
    db.query(Certification).delete()
    other = _job(db, 'Azure Administrator Associate and ISO/IEC 27001 required.')
    certify(db)
    assert _names(db, other) == ['AZ-104'], 'a fresh database learns the edits from the file'


def test_rules_know_the_certifications_of_the_exam_catalogue(db):
    _, rules = load_rules(db)
    vendors = lambda text: find(text, rules)  # noqa: E731
    assert vendors('CompTIA Security+ or Network+, ideally CySA+') == {
        'CompTIA Security+': 'CompTIA', 'CompTIA Network+': 'CompTIA', 'CompTIA Cybersecurity Analyst': 'CompTIA'}
    assert vendors('CCNA, CCDE or a Cisco Certified Support Technician') == {
        'CCNA': 'Cisco', 'CCDE': 'Cisco', 'Cisco Certified Support Technician': 'Cisco'}
    assert vendors('SnowPro Advanced: Architect') == {'SnowPro Advanced Architect': 'Snowflake'}
    assert vendors('SnowPro certification') == {'SnowPro Core': 'Snowflake'}
    assert vendors('Azure Administrator Associate and GH-100') == {'Azure Administrator Associate': 'Microsoft', 'GH-100': 'Microsoft'}
    assert vendors('Google Cloud Professional Cloud Security Engineer') == {'Google Cloud Professional Cloud Security Engineer': 'Google'}
    assert vendors('Google Professional Cloud Architect') == {'Google Cloud Professional Cloud Architect': 'Google'}
    assert vendors('Oracle Certified Professional, Java SE 17 Developer') == {'Oracle Certified Professional Java SE': 'Oracle'}
    assert vendors('Oracle is our client, with Java and SQL') == {}
    assert vendors('PSPO II and PSK I') == {'Professional Scrum Product Owner': 'Scrum', 'Professional Scrum with Kanban': 'Scrum'}
    assert vendors('ISTQB CTAL or NVIDIA-Certified Associate') == {'ISTQB Advanced Level': 'ISTQB', 'NVIDIA-Certified Associate': 'NVIDIA'}
    assert vendors('ISTQB Foundation and CTFL-AT') == {'ISTQB': 'ISTQB', 'ISTQB Agile Tester': 'ISTQB'}
    assert vendors('dbt Analytics Engineering certification, Claude Certified Architect') == {
        'dbt Analytics Engineering': 'dbt Labs', 'Claude Certified Architect': 'Anthropic'}
