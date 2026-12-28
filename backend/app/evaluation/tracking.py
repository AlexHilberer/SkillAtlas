"""Logs an evaluation run to MLflow (experiment skillatlas-classification). Without a tracking address nothing is sent."""
import math
import re

from . import metrics

EXPERIMENT = 'skillatlas-classification'


def _key(*parts) -> str:
    return re.sub(r'[^A-Za-z0-9_\-. /]', '_', '.'.join(str(p) for p in parts))


def flat_metrics(report: dict) -> dict[str, float]:
    out = {}
    for task, splits in report['tasks'].items():
        for split, part in splits.items():
            if task == 'skills':
                for kind in ('required', 'named'):
                    out.update({_key(task, split, kind, m): v for m, v in part[kind].items()})
                out[_key(task, split, 'n')] = part['n']
                continue
            for name in ('n', 'accuracy', 'accuracy_low', 'accuracy_high', 'macro_f1', 'kappa', 'ece'):
                out[_key(task, split, name)] = part[name]
            for cls, s in part['classes'].items():
                out[_key(task, split, 'f1', cls)] = s['f1']
            for source, s in part['by_source'].items():
                out[_key(task, split, 'accuracy_by_source', source)] = s['accuracy']
    for task, part in report['llm'].items():
        for name in ('tokens', 'seconds', 'flip_rate'):
            out[_key('llm', task, name)] = part[name]
        for split in ('dev', 'test'):
            if split in part:
                out[_key('llm', task, split, 'accuracy_mean')] = part[split]['accuracy_mean']
                out[_key('llm', task, split, 'accuracy_sd')] = part[split]['accuracy_sd']
                out[_key('llm', task, split, 'macro_f1')] = part[split]['majority']['macro_f1']
    for split in ('dev', 'test'):
        if split in report.get('skills_llm', {}):
            out[_key('llm', 'skills', split, 'required_f1')] = report['skills_llm'][split]['required']['f1']
    if 'skills_llm' in report:
        out[_key('llm', 'skills', 'tokens')] = report['skills_llm']['tokens']
    for name in ('verdict_accuracy', 'applied_accuracy', 'review_share', 'alias_target_accuracy', 'skill_kind_accuracy', 'flip_rate', 'tokens', 'rounds', 'tool_calls', 'tool_errors', 'cases'):
        if report.get('agent', {}).get(name) is not None:
            out[_key('agent', name)] = report['agent'][name]
    return {k: float(v) for k, v in out.items() if v is not None and not math.isnan(v)}


def compare(report: dict, baseline: dict) -> dict[str, float]:
    """Paired difference to a baseline run on the jobs both labelled: change in accuracy with its interval, and McNemar's p."""
    out = {}
    for task, now in report['predictions'].items():
        before = baseline.get(task, {})
        keys = sorted(set(now) & set(before))
        if not keys:
            continue
        a = [before[k][0] == before[k][1] for k in keys]
        b = [now[k][0] == now[k][1] for k in keys]
        diff, low, high = metrics.paired_bootstrap(a, b)
        out.update({_key('vs_baseline', task, 'accuracy_diff'): diff, _key('vs_baseline', task, 'diff_low'): low,
                    _key('vs_baseline', task, 'diff_high'): high, _key('vs_baseline', task, 'mcnemar_p'): metrics.mcnemar(a, b),
                    _key('vs_baseline', task, 'n'): len(keys)})
    return {k: float(v) for k, v in out.items()}


def log_report(settings, report: dict, params: dict, tag_baseline: bool = False, baseline_run: str | None = None) -> str | None:
    if not settings.mlflow_tracking_uri:
        return None
    import mlflow
    from mlflow import MlflowClient
    mlflow.set_tracking_uri(settings.mlflow_tracking_uri)
    mlflow.set_experiment(EXPERIMENT)
    client = MlflowClient()
    if baseline_run is None:
        experiment = client.get_experiment_by_name(EXPERIMENT)
        tagged = client.search_runs([experiment.experiment_id], "tags.baseline = 'true'", order_by=['start_time DESC'], max_results=1)
        baseline_run = tagged[0].info.run_id if tagged else None
    with mlflow.start_run(run_name=f"dict{params['dictionary_version']}-rules{params['rules_hash']}") as run:
        mlflow.log_params(params)
        mlflow.set_tags({'labelset_version': str(report['labelset_version']), 'baseline': 'true' if tag_baseline else 'false',
                         'problems': str(len(report['problems']))})
        mlflow.log_metrics(flat_metrics(report))
        if baseline_run:
            mlflow.log_metrics(compare(report, mlflow.artifacts.load_dict(f'runs:/{baseline_run}/predictions.json')))
            mlflow.set_tag('baseline_run', baseline_run)
        mlflow.log_dict(report['predictions'], 'predictions.json')
        mlflow.log_dict({t: {s: p['confusion'] for s, p in splits.items()} for t, splits in report['tasks'].items() if t != 'skills'},
                        'confusion.json')
        mlflow.log_dict(report['problems'], 'problems.json')
        return run.info.run_id
