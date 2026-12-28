"""Commands:
  python -m app.cli run                          migrate, then the whole daily run
  python -m app.cli backfill 90                  the daily run, but every search reaches back 90 days
  python -m app.cli backfill 90 indeed,glassdoor the same, only on the named job boards
  python -m app.cli process                      the daily run without scraping
  python -m app.cli migrate                      create or update the tables
  python -m app.cli review-kinds                 the skill agent checks the kind of 60 learned skills
  python -m app.cli review-dictionary            the skill agent merges and removes learned skills, 200 at a time
  python -m app.cli rejudge-noise [--limit N] [--dry-run]   judge the terms once stored as noise again (two runs, current prompt)
  python -m app.cli review-platforms             the skill agent checks the learned skills filed as platform
  python -m app.cli eval-sample DIR              write jobs and companies to label by hand (blind, 50 per class)
  python -m app.cli eval-sample-skills DIR       whole ads and agent terms with more context, for a better skills reference
  python -m app.cli eval-sample-random DIR [N]   a uniform random draw with whole texts, for a sealed holdout (400 by default)
  python -m app.cli eval-holdout LABELS.jsonl SNAPSHOT.csv [SKILLS_SNAPSHOT.csv]   score the sealed holdout once against a snapshot taken before the changes
  python -m app.cli eval-import FILE.jsonl       store hand-made labels
  python -m app.cli evaluate [--rerun-llm] [--runs N] [--agent] [--tag-baseline] [--baseline RUN_ID]   compare the classification with the labels, log to MLflow
  python -m app.cli import-profile resume.yaml   read my skills from a Resume_Builder file"""
import logging
import sys
from pathlib import Path

from sqlalchemy import text

from .config import REPO_ROOT, get_settings
from .db import engine, session_scope
from .pipeline import lane_log

MIGRATION_LOCK_ID = 715002


def migrate() -> None:
    """The API and the jobs container may start together, so only one migrates at a time."""
    from alembic import command
    from alembic.config import Config

    from . import taxonomy
    from .pipeline.certify import certify
    from .pipeline.signals import sync_job_types, sync_levels
    with engine().connect() as lock:
        lock.execute(text('SELECT pg_advisory_xact_lock(:id)'), {'id': MIGRATION_LOCK_ID})
        command.upgrade(Config(str(REPO_ROOT / 'backend' / 'alembic.ini')), 'head')
        with session_scope() as db:
            taxonomy.sync(db)
            sync_job_types(db)
            sync_levels(db)
            taxonomy.sync_company_industries(db)
            certify(db)


def main(args: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format=lane_log.FORMAT)
    logging.getLogger('alembic.runtime.plugins').setLevel(logging.WARNING)
    lane_log.install()
    backfill = int(args[1]) if args[:1] == ['backfill'] and len(args) in (2, 3) and args[1].isdigit() else None
    sites = tuple(args[2].split(',')) if backfill and len(args) == 3 else None
    if sites and not set(sites) <= {'linkedin', 'indeed', 'glassdoor', 'jobslu', 'stepstone', 'moovijob'}:  # the backend image has no JobSpy, so SITES is not imported here
        print(f'unknown job board in {args[2]}, choose from linkedin, indeed, glassdoor, jobslu, stepstone, moovijob')
        return 2
    if args in (['run'], ['process']) or backfill:
        from .pipeline.run import run_daily
        migrate()
        status = run_daily(get_settings(), with_scrape=args != ['process'], backfill_days=backfill, sites=sites)
        print(f'run finished: {status}')
        return 1 if status == 'failed' else 0
    if args == ['migrate']:
        migrate()
        return 0
    if args == ['export-certifications']:
        from .pipeline.certify import export
        with session_scope() as db:
            print(export(db), end='')
        return 0
    if args[:1] == ['eval-sample'] and len(args) == 2:
        from .evaluation.commands import eval_sample
        return eval_sample(args[1])
    if args[:1] == ['eval-sample-skills'] and len(args) == 2:
        from .evaluation.commands import eval_sample_skills
        return eval_sample_skills(args[1])
    if args[:1] == ['eval-sample-random'] and len(args) in (2, 3):
        from .evaluation.commands import eval_sample_random
        return eval_sample_random(args[1], *(int(a) for a in args[2:]))
    if args[:1] == ['eval-holdout'] and len(args) in (3, 4):
        from .evaluation.commands import eval_holdout
        return eval_holdout(*args[1:])
    if args[:1] == ['eval-import'] and len(args) == 2:
        from .evaluation.commands import eval_import
        return eval_import(args[1])
    if args[:1] == ['evaluate']:
        from .evaluation.commands import evaluate
        rest = args[1:]
        runs = int(rest[rest.index('--runs') + 1]) if '--runs' in rest else 3
        baseline = rest[rest.index('--baseline') + 1] if '--baseline' in rest else None
        return evaluate('--rerun-llm' in rest, runs, '--tag-baseline' in rest, baseline, '--agent' in rest)
    if args[:1] == ['rejudge-noise']:
        from .pipeline import discover
        rest = args[1:]
        migrate()
        with session_scope() as db:
            result = discover.rejudge_noise(db, get_settings(), int(rest[rest.index('--limit') + 1]) if '--limit' in rest else 100, '--dry-run' in rest)
            print({k: v for k, v in result.items() if k != 'changes'})
            for label, how in result['changes']:
                print(how, label)
            if '--dry-run' in rest:
                db.rollback()
        return 0
    if args in (['review-kinds'], ['review-platforms'], ['review-dictionary']):
        from .pipeline import skill_agent
        migrate()
        with session_scope() as db:
            print(getattr(skill_agent, args[0].replace('-', '_'))(db, get_settings()))
        return 0
    if len(args) == 2 and args[0] == 'import-profile':
        from .profile_import import import_profile
        migrate()
        with session_scope() as db:
            result = import_profile(db, Path(args[1]))
        print(result)
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
