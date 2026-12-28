import math
import sys
import types
from datetime import datetime, timezone

import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.evaluation import agent_suite, commands, holdout, metrics, run, sample, tracking
from app.evaluation.labels import import_labels, load_labels
from app.models import Company, EvaluationLabel, Posting, PostingSkill, Skill, SkillDecision, TitleDecision
from app.pipeline import judge
from app.taxonomy import add_skill, find_skill


def _job(db, title, job_type='software', level='senior', source='title', text='Build things with Python.', company=None, key=None):
    now = datetime.now(timezone.utc)
    posting = Posting(title=title, title_key=key or title.lower(), text=text, first_seen=now, last_seen=now, job_type=job_type,
                      seniority=level, seniority_source=source if level else None, company_id=company.id if company else None)
    db.add(posting)
    db.flush()
    return posting


def test_scores_match_a_hand_calculation():
    labels, preds = ['a', 'a', 'a', 'b', 'b', 'c'], ['a', 'a', 'b', 'b', 'b', 'a']
    assert metrics.accuracy(labels, preds) == pytest.approx(4 / 6)
    scores = metrics.per_class(labels, preds)
    assert scores['a'] == {'precision': pytest.approx(2 / 3), 'recall': pytest.approx(2 / 3), 'f1': pytest.approx(2 / 3), 'support': 3}
    assert scores['b']['precision'] == pytest.approx(2 / 3) and scores['b']['recall'] == 1
    assert scores['c']['f1'] == 0 and scores['c']['support'] == 1
    assert metrics.macro_f1(scores) == pytest.approx((2 / 3 + 0.8 + 0) / 3)
    assert metrics.confusion(labels, preds) == {'a': {'a': 2, 'b': 1}, 'b': {'b': 2}, 'c': {'a': 1}}
    assert metrics.kappa(labels, preds) == pytest.approx((4 / 6 - 15 / 36) / (1 - 15 / 36))


def test_wilson_interval_and_empty_cases():
    low, high = metrics.wilson(8, 10)
    assert (round(low, 2), round(high, 2)) == (0.49, 0.94)
    assert all(math.isnan(v) for v in metrics.wilson(0, 0))
    assert math.isnan(metrics.accuracy([], []))


def test_two_runs_are_compared_on_the_same_jobs():
    worse, better = [True] * 4 + [False] * 6, [True] * 10
    assert metrics.mcnemar(worse, better) == pytest.approx(2 / 64)
    assert metrics.mcnemar(worse, worse) == 1
    diff, low, high = metrics.paired_bootstrap(worse, better)
    assert diff == pytest.approx(0.6) and 0.2 < low < diff < high <= 0.9


def test_calibration_set_scores_and_flip_rate():
    error, table = metrics.calibration([0.9, 0.9, 0.9, 0.9, 0.5], [True, True, True, False, True])
    assert error == pytest.approx(0.8 * abs(0.9 - 0.75) + 0.2 * abs(0.5 - 1))
    assert [row['n'] for row in table] == [1, 4]
    assert metrics.set_scores([{'a', 'b'}, {'c'}], [{'a'}, {'c', 'd'}]) == {'precision': pytest.approx(2 / 3), 'recall': pytest.approx(2 / 3),
                                                                           'f1': pytest.approx(2 / 3)}
    assert metrics.flip_rate([{'x': 'a', 'y': 'a'}, {'x': 'a', 'y': 'b'}, {'x': 'a', 'y': 'a'}]) == 0.5


def test_the_test_part_is_fixed_by_the_key():
    assert sample.split_of('posting', '42') == sample.split_of('posting', '42')
    share = sum(sample.split_of('posting', str(i)) == 'test' for i in range(1000)) / 1000
    assert 0.35 < share < 0.45


def test_the_sample_takes_at_most_n_per_class_and_the_export_hides_the_predictions(db):
    for i in range(6):
        _job(db, f'Python Developer {i}', 'software', 'senior')
    for i in range(3):
        _job(db, f'Data Analyst {i}', 'analytics', 'junior')
    _job(db, 'Cloud Engineer', 'cloud', None)
    db.add(TitleDecision(title_key='cloud engineer', title='Cloud Engineer', on_topic=False, confidence=0.9, decided_by='llm'))
    db.commit()
    ids = sample.draw_postings(db, per_class=2)
    classes = sample.predicted_classes(db)
    for task in ('on_topic', 'job_type', 'level'):
        for cls in {c[task] for c in classes.values()}:
            available = sum(c[task] == cls for c in classes.values())
            assert sum(classes[i][task] == cls for i in ids) >= min(2, available), f'{task} {cls} is covered'
    assert len(ids) <= 6, 'one job serves several classes, so far fewer jobs than classes times n are needed'
    exported = sample.export_postings(db, ids)
    assert set(exported[0]) == {'id', 'title', 'company', 'text'}
    assert len(sample.export_postings(db, ids[:1])[0]['text']) <= sample.TEXT_CHARS


def test_companies_are_drawn_per_industry(db):
    for n, industry in enumerate(['Retail'] * 3 + ['Legal'] * 2 + [None]):
        company = Company(name=f'Muster {n}', industry=industry)
        db.add(company)
        db.flush()
        _job(db, f'Job {n}', company=company)
    db.commit()
    ids = sample.draw_companies(db, per_class=2)
    industries = [db.get(Company, i).industry for i in ids]
    assert sorted(map(str, industries)) == ['Legal', 'Legal', 'None', 'Retail', 'Retail']


def test_labels_are_checked_and_importing_twice_changes_nothing(db):
    add_skill(db, 'Python', 'tool', origin='seed')
    posting = _job(db, 'Data Engineer')
    rows = [{'task': 'job_type', 'key': posting.id, 'label': 'data_engineering'},
            {'task': 'skills', 'key': posting.id, 'label': {'required': ['python'], 'preferred': ['Zorblax']}}]
    assert import_labels(db, rows) == 2
    assert import_labels(db, rows) == 2
    assert db.scalar(select(func.count()).select_from(EvaluationLabel)) == 2
    assert load_labels(db, 'skills')[str(posting.id)][0] == {'required': ['Python'], 'preferred': ['Zorblax']}
    with pytest.raises(ValueError, match="'wizard' is no level class"):
        import_labels(db, [{'task': 'level', 'key': posting.id, 'label': 'wizard'}])
    import_labels(db, [{'task': 'job_type', 'key': posting.id, 'label': 'cloud'}])
    assert load_labels(db, 'job_type')[str(posting.id)][0] == 'cloud', 'a new label replaces the old one'


def _labelled(db):
    """Four jobs: the system is right on three levels, wrong on one, and on the title of one."""
    jobs = [_job(db, 'Senior Python Developer', 'software', 'senior', 'title'), _job(db, 'Junior Analyst', 'analytics', 'junior', 'title'),
            _job(db, 'Data Person', 'other', 'mid', 'llm'), _job(db, 'Sales Manager', 'consulting', None, None, key='sales manager')]
    db.add(TitleDecision(title_key='sales manager', title='Sales Manager', on_topic=False, confidence=0.9, decided_by='llm'))
    answers = [('yes', 'software', 'senior'), ('yes', 'analytics', 'junior'), ('yes', 'data', 'senior'), ('no', 'consulting', 'none')]
    rows = []
    for job, (topic, kind, level) in zip(jobs, answers):
        rows += [{'task': 'on_topic', 'key': job.id, 'label': topic}, {'task': 'job_type', 'key': job.id, 'label': kind},
                 {'task': 'level', 'key': job.id, 'label': level}]
    import_labels(db, rows)
    db.commit()
    return jobs


def test_the_report_splits_by_who_decided(db):
    _labelled(db)
    report = run.evaluate(db, get_settings())
    level = {s: p for s, p in report['tasks']['level'].items()}
    items = sum(p['n'] for p in level.values())
    assert items == 4
    merged = {}
    for part in level.values():
        for source, s in part['by_source'].items():
            merged[source] = merged.get(source, 0) + s['n']
    assert merged == {'title': 2, 'llm': 1, 'none': 1}
    assert sum(p['n'] for p in report['tasks']['on_topic'].values()) == 4
    assert report['predictions']['job_type'][next(iter(report['predictions']['job_type']))][0] in {'software', 'analytics', 'data', 'consulting'}
    assert not report['llm'], 'the model is only asked on request'


def test_skills_are_scored_on_required_and_named(db):
    python = add_skill(db, 'Python', 'tool', origin='seed')
    sql = add_skill(db, 'SQL', 'tool', origin='seed')
    job = _job(db, 'Data Engineer')
    db.add_all([PostingSkill(posting_id=job.id, skill_id=python.id, importance='required', dictionary_version=1),
                PostingSkill(posting_id=job.id, skill_id=sql.id, importance='preferred', dictionary_version=1)])
    import_labels(db, [{'task': 'skills', 'key': job.id, 'label': {'required': ['Python', 'SQL'], 'preferred': []}}])
    db.commit()
    part = next(iter(run.skills_score(db).values()))
    assert part['required'] == {'precision': 1.0, 'recall': 0.5, 'f1': pytest.approx(2 / 3)}
    assert part['named']['recall'] == 1.0


def test_a_skill_label_counts_under_the_name_the_dictionary_has_today(db):
    zorbing = add_skill(db, 'Zorbing', 'tool', origin='seed', category='other')
    job = _job(db, 'Data Engineer')
    db.add(PostingSkill(posting_id=job.id, skill_id=zorbing.id, importance='required', dictionary_version=1))
    import_labels(db, [{'task': 'skills', 'key': job.id, 'label': {'required': ['Zorb'], 'preferred': []}}])
    db.commit()
    assert next(iter(run.skills_score(db).values()))['required']['f1'] == 0
    add_skill(db, 'Zorbing', 'tool', ['Zorb'], origin='seed')
    db.commit()
    assert next(iter(run.skills_score(db).values()))['required']['f1'] == 1.0


def test_the_model_is_asked_again_without_storing_anything(db, monkeypatch):
    jobs = _labelled(db)
    add_skill(db, 'Python', 'tool', origin='seed')
    import_labels(db, [{'task': 'skills', 'key': jobs[0].id, 'label': {'required': ['Python'], 'preferred': []}}])
    db.commit()
    calls = []

    def ask(settings, usage, task, instructions, items, fields):
        calls.append(task)
        usage.spent += 10
        flip = len(calls) % 2 == 0
        if task == 'skills':
            return [{'id': i['id'], 'required': ['python'], 'preferred': []} for i in items]
        if task == 'titles':
            return [{'id': i['id'], 'on_topic': not (i['title'].startswith('Sales') or (flip and i['id'] == jobs[0].id)), 'confidence': 0.9} for i in items]
        if task == 'job_types':
            return [{'id': i['id'], 'job_type': 'software', 'confidence': 0.8} for i in items]
        return [{'id': i['id'], 'level': 'senior', 'confidence': 0.8} for i in items]

    monkeypatch.setattr(judge, 'ask', ask)
    report = run.evaluate(db, get_settings(), rerun=True, runs=2)
    assert calls.count('titles') == 2 and calls.count('levels') == 2 and calls.count('job_types') == 2
    assert report['llm']['on_topic']['tokens'] == 20 and report['llm']['on_topic']['flip_rate'] == 0.25
    level = report['llm']['level']
    assert {s: level[s]['n'] for s in ('dev', 'test') if s in level} and level['flip_rate'] == 0
    assert db.get(Posting, jobs[3].id).seniority is None, 'nothing is written back'
    part = next(report['skills_llm'][s] for s in ('dev', 'test') if s in report['skills_llm'])
    assert part['required']['f1'] == 1.0 and report['skills_llm']['tokens'] == 10 and calls.count('skills') == 1, 'the dearest task is asked once'


def test_a_task_below_its_threshold_is_reported(db, tmp_path, monkeypatch):
    minimums = tmp_path / 'thresholds.yaml'
    minimums.write_text('level:\n  accuracy: 0.5\n')
    monkeypatch.setattr(run, 'THRESHOLDS', minimums)
    _labelled(db)
    report = run.evaluate(db, get_settings())
    assert report['problems'] == []
    report['tasks']['level'] = {'test': {'accuracy': 0.1}}
    assert any(p.startswith('level accuracy 0.100 is below') for p in run.check_thresholds(report))


class FakeMlflow(types.ModuleType):
    def __init__(self, baseline=None):
        super().__init__('mlflow')
        self.logged = {'params': {}, 'metrics': {}, 'tags': {}, 'dicts': {}}
        self.artifacts = types.SimpleNamespace(load_dict=lambda uri: baseline)
        self.client = types.SimpleNamespace(get_experiment_by_name=lambda name: types.SimpleNamespace(experiment_id='1'),
                                            search_runs=lambda *a, **k: [types.SimpleNamespace(info=types.SimpleNamespace(run_id='base'))])
        self.MlflowClient = lambda: self.client

    def set_tracking_uri(self, uri):
        self.logged['uri'] = uri

    def set_experiment(self, name):
        self.logged['experiment'] = name

    def start_run(self, run_name):
        self.logged['run_name'] = run_name
        return _Run()

    def log_params(self, params):
        self.logged['params'].update(params)

    def set_tags(self, tags):
        self.logged['tags'].update(tags)

    def set_tag(self, key, value):
        self.logged['tags'][key] = value

    def log_metrics(self, values):
        self.logged['metrics'].update(values)

    def log_dict(self, content, name):
        self.logged['dicts'][name] = content


class _Run:
    def __enter__(self):
        return types.SimpleNamespace(info=types.SimpleNamespace(run_id='r1'))

    def __exit__(self, *args):
        return False


def test_a_run_is_logged_to_mlflow_with_the_baseline_comparison(db, monkeypatch):
    _labelled(db)
    report = run.evaluate(db, get_settings())
    before = {task: {k: [label, label] for k, (label, _) in zip(preds, preds.values())} for task, preds in report['predictions'].items()}
    fake = FakeMlflow(before)
    monkeypatch.setitem(sys.modules, 'mlflow', fake)
    settings = get_settings().model_copy(update={'mlflow_tracking_uri': 'http://mlflow.test'})
    params = {'dictionary_version': 3, 'rules_hash': 'abc'}
    assert tracking.log_report(settings, report, params, tag_baseline=True) == 'r1'
    logged = fake.logged
    assert logged['uri'] == 'http://mlflow.test' and logged['experiment'] == 'skillatlas-classification'
    assert logged['run_name'] == 'dict3-rulesabc' and logged['tags']['baseline'] == 'true' and logged['tags']['baseline_run'] == 'base'
    names = set(logged['metrics'])
    assert {'level.dev.accuracy', 'on_topic.test.accuracy', 'vs_baseline.level.accuracy_diff', 'vs_baseline.level.mcnemar_p'} & names
    assert 'predictions.json' in logged['dicts'] and 'confusion.json' in logged['dicts']
    assert all(isinstance(v, float) for v in logged['metrics'].values())


def test_nothing_is_logged_without_a_tracking_address(db, monkeypatch):
    _labelled(db)
    monkeypatch.delitem(sys.modules, 'mlflow', raising=False)
    assert tracking.log_report(get_settings().model_copy(update={'mlflow_tracking_uri': ''}), run.evaluate(db, get_settings()), {}) is None


def test_the_commands_write_batches_and_import_labels(db, tmp_path, monkeypatch, capsys):
    from contextlib import contextmanager
    for i in range(3):
        _job(db, f'Developer {i}')
    db.commit()

    @contextmanager
    def same_session():
        yield db
        db.flush()

    monkeypatch.setattr(commands, 'session_scope', same_session)
    assert commands.eval_sample(str(tmp_path / 'out'), per_class=2) == 0
    assert sorted(p.name for p in (tmp_path / 'out').iterdir()) == ['agent-01.json', 'postings-01.json', 'skill_jobs.json']
    labels = tmp_path / 'labels.jsonl'
    labels.write_text('{"task": "on_topic", "key": 1, "label": "yes"}\n')
    assert commands.eval_import(str(labels)) == 0
    assert 'labels written' in capsys.readouterr().out


def test_agent_answers_are_read_from_its_proposals():
    proposals = [{'type': 'alias', 'term': 'Phyton', 'skill': 'Python'}, {'type': 'skill', 'name': 'Zorblax', 'kind': 'tool', 'aliases': ['Zorb']}]
    assert agent_suite.predicted(proposals, 'phyton') == {'verdict': 'alias', 'target': 'Python'}
    assert agent_suite.predicted(proposals, 'zorb') == {'verdict': 'skill', 'kind': 'tool'}
    assert agent_suite.predicted(proposals, 'teamwork') == {'verdict': 'noise'}


def test_agent_labels_are_checked(db):
    add_skill(db, 'Python', 'tool', origin='seed')
    import_labels(db, [{'task': 'agent', 'key': 'phyton', 'label': {'verdict': 'alias', 'target': 'python'}},
                       {'task': 'agent', 'key': 'zorb', 'label': {'verdict': 'skill', 'kind': 'tool'}}])
    assert load_labels(db, 'agent')['phyton'][0] == {'verdict': 'alias', 'target': 'Python'}
    for bad in ({'verdict': 'alias'}, {'verdict': 'skill', 'kind': 'gadget'}, {'verdict': 'maybe'}):
        with pytest.raises(ValueError):
            import_labels(db, [{'task': 'agent', 'key': 'x', 'label': bad}])


def test_the_agent_is_scored_on_verdict_target_and_kind(db, monkeypatch):
    add_skill(db, 'Python', 'tool', ['Python', 'Phyton'], origin='seed')
    add_skill(db, 'Zorblax', 'tool', ['Zorblax', 'Zorb'], origin='llm')
    add_skill(db, 'Autodesk Zed 3D', 'tool', ['Autodesk Zed 3D', 'zed 3d'], origin='llm')
    now = datetime.now(timezone.utc)
    for term in ('phyton', 'zorb', 'teamwork', 'wobble', 'zed 3d'):
        db.add(Posting(title='Job', title_key='job', text=f'We need {term} experience here.', first_seen=now, last_seen=now))
    import_labels(db, [{'task': 'agent', 'key': 'phyton', 'label': {'verdict': 'alias', 'target': 'Python'}},
                       {'task': 'agent', 'key': 'zorb', 'label': {'verdict': 'skill', 'kind': 'tool'}},
                       {'task': 'agent', 'key': 'teamwork', 'label': {'verdict': 'noise'}},
                       {'task': 'agent', 'key': 'wobble', 'label': {'verdict': 'skill', 'kind': 'technical'}},
                       {'task': 'agent', 'key': 'zed 3d', 'label': {'verdict': 'skill', 'kind': 'tool'}}])
    db.commit()

    def converse(db, settings, instructions, message, turn, history=None):
        assert find_skill(db, 'phyton') is None and find_skill(db, 'zorb') is None, 'the labelled terms are unknown while the agent is asked'
        assert find_skill(db, 'zed 3d') is None and find_skill(db, 'Autodesk Zed 3D') is None, 'so is the skill the agent made from one of them'
        turn.rounds, turn.errors, turn.steps = 2, 1, ['search_skills(x)']
        turn.proposals = [{'type': 'alias', 'term': 'Phyton', 'skill': 'Python'}, {'type': 'skill', 'name': 'Zorblax', 'kind': 'tool', 'aliases': ['Zorb']},
                          {'type': 'skill', 'name': 'Wobble', 'kind': 'tool', 'aliases': ['Wobble']},
                          {'type': 'skill', 'name': 'Autodesk Zed 3D', 'kind': 'tool', 'aliases': ['zed 3d']}]
        return 'ok', 100

    monkeypatch.setattr(agent_suite, 'converse', converse)
    result = agent_suite.run_agent(db, get_settings(), runs=2)
    assert find_skill(db, 'phyton').name == 'Python' and find_skill(db, 'zorb').name == 'Zorblax' and find_skill(db, 'zed 3d'), 'rolled back afterwards'
    assert result['cases'] == 5 and result['verdict_accuracy'] == 1.0
    assert sum(result[split]['n'] for split in ('dev', 'test') if split in result) == 5
    assert result['alias_target_accuracy'] == 1.0 and result['skill_kind_accuracy'] == 2 / 3
    assert (result['tokens'], result['rounds'], result['tool_errors'], result['tool_calls']) == (200, 4, 2, 2) and result['flip_rate'] == 0
    assert result['review_share'] == 0 and result['applied_accuracy'] == 1.0


def test_a_term_the_two_runs_disagree_on_is_counted_as_review(db, monkeypatch):
    add_skill(db, 'Python', 'tool', ['Python'], origin='seed')
    now = datetime.now(timezone.utc)
    db.add(Posting(title='Job', title_key='job', text='We need zorb experience here.', first_seen=now, last_seen=now))
    import_labels(db, [{'task': 'agent', 'key': 'zorb', 'label': {'verdict': 'skill', 'kind': 'tool'}}])
    db.commit()
    calls = []

    def converse(db, settings, instructions, message, turn, history=None):
        calls.append(1)
        turn.proposals = [{'type': 'skill', 'name': 'Zorb', 'kind': 'tool' if len(calls) % 2 else 'technical', 'aliases': ['Zorb']}]
        return 'ok', 10

    monkeypatch.setattr(agent_suite, 'converse', converse)
    result = agent_suite.run_agent(db, get_settings(), runs=1)
    assert result['review_share'] == 1.0 and result['verdict_accuracy'] == 0.0 and result['applied_accuracy'] == 0.0


def test_agent_cases_hide_the_old_verdict(db):
    now = datetime.now(timezone.utc)
    db.add(Posting(title='Job', title_key='job', text='We use Zorblax every day in this team.', first_seen=now, last_seen=now))
    db.add(SkillDecision(term='zorblax', display='Zorblax', verdict='skill', kind='tool', confidence=0.9, postings=3, status='applied', decided_by='llm'))
    db.commit()
    cases = agent_suite.draw_cases(db, n=3)
    assert cases == [{'term': 'zorblax', 'display': 'Zorblax', 'context': cases[0]['context']}] and 'Zorblax' in cases[0]['context']


def test_the_skills_export_has_whole_texts_spread_over_the_types_and_keeps_labelled_jobs(db, tmp_path, monkeypatch):
    from contextlib import contextmanager
    long_text = 'Python and SQL. ' * 400
    kept = _job(db, 'Kept Developer', 'software', text=long_text)
    for i in range(4):
        _job(db, f'Software Developer {i}', 'software')
    _job(db, 'Cloud Engineer', 'cloud')
    _job(db, 'Data Analyst', 'analytics')
    db.add(SkillDecision(term='zorblax', display='Zorblax', verdict='skill', kind='tool', confidence=0.9, postings=3, status='applied', decided_by='llm'))
    db.add(SkillDecision(term='quuxlib', display='Quuxlib', verdict='skill', kind='tool', confidence=0.9, postings=3, status='applied', decided_by='llm'))
    db.commit()
    import_labels(db, [{'task': 'skills', 'key': kept.id, 'label': {'required': ['Python'], 'preferred': []}},
                       {'task': 'agent', 'key': 'zorblax', 'label': {'verdict': 'noise'}}])
    ids = sample.draw_skill_jobs_by_type(db, count=4, keep=[kept.id])
    assert kept.id in ids and len(ids) == 4
    assert {p.job_type for p in db.scalars(select(Posting).where(Posting.id.in_(ids)))} == {'software', 'cloud', 'analytics'}
    assert len(sample.export_postings(db, [kept.id], chars=None)[0]['text']) == len(long_text)

    @contextmanager
    def same_session():
        yield db
        db.flush()

    monkeypatch.setattr(commands, 'session_scope', same_session)
    assert commands.eval_sample_skills(str(tmp_path), jobs=4, terms=1) == 0
    assert sorted(p.name for p in tmp_path.iterdir()) == ['agent-02.json', 'skills-01.json']


def test_the_random_draw_takes_one_job_per_title_and_skips_labelled_titles(db, tmp_path, monkeypatch):
    labelled = _job(db, 'Data Engineer', key='data engineer')
    _job(db, 'Data Engineer', key='data engineer')
    for n in range(6):
        _job(db, f'Analyst {n}', key=f'analyst {n}')
        _job(db, f'Analyst {n}', key=f'analyst {n}')
    import_labels(db, [{'task': 'level', 'key': labelled.id, 'label': 'senior'}])
    ids = sample.draw_random_postings(db, 4)
    keys = [db.get(Posting, i).title_key for i in ids]
    assert len(ids) == 4 and len(set(keys)) == 4 and 'data engineer' not in keys
    assert sample.draw_random_postings(db, 4) == ids
    assert len(sample.draw_random_postings(db, 100)) == 6


def test_the_holdout_is_scored_against_the_snapshot_without_touching_the_labels(db, tmp_path):
    jobs = [_job(db, f'Engineer {n}', job_type='software', level='senior') for n in range(4)]
    db.commit()
    snapshot = tmp_path / 'snap.csv'
    snapshot.write_text('id,title_key,job_type,seniority,seniority_source,years_min,on_topic\n' + ''.join(
        f'{j.id},k,{"cloud" if n < 2 else "software"},senior,title,,True\n' for n, j in enumerate(jobs)))
    labels = tmp_path / 'holdout.jsonl'
    labels.write_text(''.join(f'{{"task":"job_type","key":{j.id},"label":"software"}}\n{{"task":"level","key":{j.id},"label":"senior"}}\n'
                              f'{{"task":"on_topic","key":{j.id},"label":"yes"}}\n' for j in jobs))
    labels.write_text(labels.read_text() + '{"task":"skills","key":1,"label":{"required":[],"preferred":[]}}\n')
    result = holdout.score_holdout(db, str(labels), str(snapshot))
    assert result['job_type']['before'] == 0.5 and result['job_type']['after'] == 1.0 and result['job_type']['difference'] == pytest.approx(0.5)
    assert result['level']['after'] == 1.0 and result['on_topic']['n'] == 4
    assert db.scalar(select(func.count()).select_from(EvaluationLabel)) == 0


def test_holdout_skills_are_scored_against_the_snapshot_rows(db, tmp_path):
    python, sql = add_skill(db, 'Python', 'tool', origin='seed'), add_skill(db, 'SQL', 'tool', origin='seed')
    job = _job(db, 'Data Engineer')
    db.add(PostingSkill(posting_id=job.id, skill_id=python.id, importance='required', dictionary_version=1))
    db.add(PostingSkill(posting_id=job.id, skill_id=sql.id, importance='required', dictionary_version=1))
    db.commit()
    snapshot = tmp_path / 'skills.csv'
    snapshot.write_text(f'posting_id,skill_id,importance\n{job.id},{python.id},required\n')
    labels = tmp_path / 'h.jsonl'
    labels.write_text(f'{{"task":"skills","key":{job.id},"label":{{"required":["Python","SQL"],"preferred":[]}}}}\n')
    result = holdout.score_holdout_skills(db, str(labels), str(snapshot))
    assert result['before']['recall'] == 0.5 and result['after']['recall'] == 1.0 and result['after']['precision'] == 1.0
