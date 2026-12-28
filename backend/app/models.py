"""Tables by layer: configuration, bronze (raw), silver (one row per real job), dictionary."""
from datetime import date, datetime, timedelta

from pgvector.sqlalchemy import Vector
from sqlalchemy import (ARRAY, BigInteger, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, Text,
                        UniqueConstraint, func, text as sql)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base

EMBEDDING_DIM = 512
ONLINE_DAYS = 30  # an ad counts as offline this long after it was last seen; also in the view fact_posting


def fk(target: str, ondelete: str = 'CASCADE', **kw):
    return mapped_column(ForeignKey(target, ondelete=ondelete), **kw)


def timestamp(**kw):
    return mapped_column(DateTime(timezone=True), **kw)


# ---- configuration

class SearchRole(Base):
    """A search term. Jobs are never grouped by it."""
    __tablename__ = 'search_role'
    id: Mapped[int] = mapped_column(primary_key=True)
    term: Mapped[str] = mapped_column(Text, unique=True)
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=sql('true'))
    sites: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql("'{linkedin,indeed,glassdoor,jobslu,stepstone,moovijob}'"))  # job boards that search it


class SearchLocation(Base):
    __tablename__ = 'search_location'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    linkedin_location: Mapped[str] = mapped_column(Text)
    indeed_country: Mapped[str] = mapped_column(Text)
    indeed_location: Mapped[str | None] = mapped_column(Text)
    radius_km: Mapped[int] = mapped_column(Integer, server_default='40')
    enabled: Mapped[bool] = mapped_column(Boolean, server_default=sql('true'))
    sites: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default=sql("'{linkedin,indeed,glassdoor}'"))  # job boards that search here


class Profile(Base):
    __tablename__ = 'profile'
    id: Mapped[int] = mapped_column(primary_key=True)
    summary: Mapped[str] = mapped_column(Text, server_default='')
    years_experience: Mapped[float | None] = mapped_column(Float)
    seniority: Mapped[str | None] = mapped_column(Text)
    education: Mapped[str | None] = mapped_column(Text)
    languages: Mapped[dict] = mapped_column(JSONB, server_default='{}')  # {"de": "C2"}
    levels: Mapped[list[str]] = mapped_column(ARRAY(Text), server_default='{}')  # jobs at other levels score lower
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    embedding_stale: Mapped[bool] = mapped_column(Boolean, server_default=sql('true'))  # renewed by the next run


class ProfileSkill(Base):
    __tablename__ = 'profile_skill'
    skill_id: Mapped[int] = fk('skill.id', primary_key=True)
    focus: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))  # counts three times in the fit


# ---- bronze

class Run(Base):
    __tablename__ = 'run'
    id: Mapped[int] = mapped_column(primary_key=True)
    started_at: Mapped[datetime] = timestamp(server_default=func.now())
    finished_at: Mapped[datetime | None] = timestamp()
    status: Mapped[str] = mapped_column(Text, server_default='running')  # running | ok | partial | failed
    error: Mapped[str | None] = mapped_column(Text)
    counts: Mapped[dict] = mapped_column(JSONB, server_default='{}')
    llm_tokens: Mapped[int] = mapped_column(Integer, server_default='0')
    embedding_tokens: Mapped[int] = mapped_column(Integer, server_default='0')
    searches: Mapped[list['RunSearch']] = relationship(order_by='RunSearch.id')


class RunSearch(Base):
    __tablename__ = 'run_search'
    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = fk('run.id')
    search_role_id: Mapped[int] = fk('search_role.id')
    search_location_id: Mapped[int] = fk('search_location.id')
    site: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)  # ok | partial | failed | skipped
    started_at: Mapped[datetime] = timestamp()
    hours_old: Mapped[int] = mapped_column(Integer)
    rows: Mapped[int] = mapped_column(Integer, server_default='0')
    new_rows: Mapped[int] = mapped_column(Integer, server_default='0')
    error: Mapped[str | None] = mapped_column(Text)
    __table_args__ = (Index('ix_run_search_last', 'search_role_id', 'search_location_id', 'site', 'started_at'),)


class BronzePosting(Base):
    __tablename__ = 'bronze_posting'
    id: Mapped[int] = mapped_column(primary_key=True)
    site: Mapped[str] = mapped_column(Text)
    source_id: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    payload: Mapped[dict | None] = mapped_column(JSONB)
    payload_hash: Mapped[str] = mapped_column(Text)
    languages: Mapped[list[str] | None] = mapped_column(ARRAY(Text))  # languages of the text, kept after the payload is gone
    processed: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    first_seen: Mapped[datetime] = timestamp(server_default=func.now())
    last_seen: Mapped[datetime] = timestamp(server_default=func.now())
    __table_args__ = (UniqueConstraint('site', 'source_id'),)


class DetailQueue(Base):
    """LinkedIn postings whose page still has to be read."""
    __tablename__ = 'bronze_detail_queue'
    bronze_id: Mapped[int] = fk('bronze_posting.id', primary_key=True)
    status: Mapped[str] = mapped_column(Text, server_default='pending', index=True)  # pending | done | gave_up
    attempts: Mapped[int] = mapped_column(Integer, server_default='0')
    last_error: Mapped[str | None] = mapped_column(Text)
    queued_at: Mapped[datetime] = timestamp(server_default=func.now())
    done_at: Mapped[datetime | None] = timestamp()


class PostingSearch(Base):
    """Searches (a term at a place) that found an ad."""
    __tablename__ = 'bronze_posting_search'
    bronze_id: Mapped[int] = fk('bronze_posting.id', primary_key=True)
    search_role_id: Mapped[int] = fk('search_role.id', primary_key=True, index=True)
    search_location_id: Mapped[int] = fk('search_location.id', primary_key=True)


# ---- silver

class Company(Base):
    __tablename__ = 'silver_company'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(Text)
    industry_source: Mapped[str | None] = mapped_column(Text)  # source | name | llm | manual
    industry_raw: Mapped[str | None] = mapped_column(Text)
    size: Mapped[str | None] = mapped_column(Text)
    revenue: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)


class CompanyAlias(Base):
    __tablename__ = 'company_alias'
    key: Mapped[str] = mapped_column(Text, primary_key=True)
    company_id: Mapped[int] = fk('silver_company.id', index=True)


class CompanyOverride(Base):
    """Values entered in the web app. Scrapes never write here."""
    __tablename__ = 'company_override'
    company_id: Mapped[int] = fk('silver_company.id', primary_key=True)
    name: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(Text)
    size: Mapped[str | None] = mapped_column(Text)
    website: Mapped[str | None] = mapped_column(Text)
    address: Mapped[str | None] = mapped_column(Text)
    notes: Mapped[str | None] = mapped_column(Text)


class City(Base):
    __tablename__ = 'city'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(Text)
    country: Mapped[str] = mapped_column(Text)
    lat: Mapped[float | None] = mapped_column(Float)  # from taxonomy/places.csv
    lon: Mapped[float | None] = mapped_column(Float)
    __table_args__ = (UniqueConstraint('name', 'country'),)


class Posting(Base):
    __tablename__ = 'silver_posting'
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    title_key: Mapped[str] = mapped_column(Text)
    company_id: Mapped[int | None] = fk('silver_company.id', 'SET NULL', index=True)
    seniority: Mapped[str | None] = mapped_column(Text)
    seniority_source: Mapped[str | None] = mapped_column(Text)  # title | years | text | llm | suggested | manual, llm also when asked but unsure
    seniority_suggested: Mapped[str | None] = mapped_column(Text)  # an unsure LLM level that waits for review
    job_type: Mapped[str | None] = mapped_column(Text)
    years_min: Mapped[int | None] = mapped_column(Integer)
    years_max: Mapped[int | None] = mapped_column(Integer)
    education: Mapped[str | None] = mapped_column(Text)
    employment_type: Mapped[str | None] = mapped_column(Text)
    workload: Mapped[str | None] = mapped_column(Text)
    working_model: Mapped[str | None] = mapped_column(Text)
    salary_min: Mapped[int | None] = mapped_column(Integer)  # EUR per year
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_source: Mapped[str | None] = mapped_column(Text)  # source | text | estimated
    language: Mapped[str | None] = mapped_column(Text)
    minhash: Mapped[list[int] | None] = mapped_column(ARRAY(BigInteger))
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))
    date_posted: Mapped[date | None] = mapped_column(Date)
    first_seen: Mapped[datetime] = timestamp()
    last_seen: Mapped[datetime] = timestamp()
    text: Mapped[str | None] = mapped_column(Text)  # cleaned markdown, emptied after the retention period
    extracted_version: Mapped[int | None] = mapped_column(Integer)  # dictionary version, NULL = extract again
    retired_at: Mapped[datetime | None] = timestamp()  # set by hand, scrapes never change it
    terms_counted: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    certifications_version: Mapped[str | None] = mapped_column(Text)  # rules the certifications were found with, NULL = again
    certifications_asked: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    requirements_asked: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))  # the LLM read a job with few skills
    seniority_model: Mapped[str | None] = mapped_column(Text)  # the model's sure level, wins over the rules but not over a manual one
    level_asked: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    skills_model: Mapped[dict | None] = mapped_column(JSONB)  # what the model read in the ad: required and preferred skill names as it wrote them
    job_type_model: Mapped[str | None] = mapped_column(Text)  # the model's type from title, company and the start of the text
    job_type_asked: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    company: Mapped[Company | None] = relationship()

    @classmethod
    def is_open(cls):
        return cls.retired_at.is_(None) & (cls.last_seen > func.now() - timedelta(days=ONLINE_DAYS))

    __table_args__ = (Index('ix_silver_posting_first_seen', 'first_seen'),)


class PostingDismissal(Base):
    """A job marked as uninteresting: never recommended, and the mark follows merges and reposts."""
    __tablename__ = 'posting_dismissal'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    dismissed_at: Mapped[datetime] = timestamp(server_default=func.now())


class PostingSource(Base):
    __tablename__ = 'silver_posting_source'
    bronze_id: Mapped[int] = fk('bronze_posting.id', primary_key=True)
    posting_id: Mapped[int] = fk('silver_posting.id', index=True)
    match_rule: Mapped[str] = mapped_column(Text)  # new | text | title_city | embedding | manual
    score: Mapped[float | None] = mapped_column(Float)


class DuplicateCandidate(Base):
    __tablename__ = 'duplicate_candidate'
    posting_a: Mapped[int] = fk('silver_posting.id', primary_key=True)
    posting_b: Mapped[int] = fk('silver_posting.id', primary_key=True)
    text_similarity: Mapped[float] = mapped_column(Float)
    cosine: Mapped[float | None] = mapped_column(Float)
    status: Mapped[str] = mapped_column(Text, server_default='pending')  # pending | different


class PostingCity(Base):
    __tablename__ = 'posting_city'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    city_id: Mapped[int] = fk('city.id', primary_key=True, index=True)


class PostingSkill(Base):
    __tablename__ = 'posting_skill'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    skill_id: Mapped[int] = fk('skill.id', primary_key=True, index=True)
    importance: Mapped[str] = mapped_column(Text)  # required | preferred | unspecified
    dictionary_version: Mapped[int] = mapped_column(Integer)


class Certification(Base):
    __tablename__ = 'certification'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    vendor: Mapped[str | None] = mapped_column(Text)
    origin: Mapped[str] = mapped_column(Text)  # seed | llm
    vendor_manual: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    merged_into: Mapped[int | None] = mapped_column(ForeignKey('certification.id', ondelete='SET NULL'))
    hidden: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))


class PostingCertification(Base):
    __tablename__ = 'posting_certification'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    certification_id: Mapped[int] = fk('certification.id', primary_key=True, index=True)
    source: Mapped[str] = mapped_column(Text)  # rule | llm


class PostingLanguage(Base):
    __tablename__ = 'posting_language'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    language: Mapped[str] = mapped_column(Text, primary_key=True)
    level: Mapped[str | None] = mapped_column(Text)  # A1..C2
    importance: Mapped[str] = mapped_column(Text)


class Responsibility(Base):
    __tablename__ = 'responsibility'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    description: Mapped[str] = mapped_column(Text)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_DIM))


class PostingResponsibility(Base):
    __tablename__ = 'posting_responsibility'
    posting_id: Mapped[int] = fk('silver_posting.id', primary_key=True)
    responsibility_id: Mapped[int] = fk('responsibility.id', primary_key=True, index=True)
    score: Mapped[float] = mapped_column(Float)


# ---- dictionary

class DictionaryState(Base):
    __tablename__ = 'dictionary_state'
    id: Mapped[int] = mapped_column(primary_key=True)
    version: Mapped[int] = mapped_column(Integer)
    seed_hash: Mapped[str] = mapped_column(Text)


class Skill(Base):
    __tablename__ = 'skill'
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(Text, unique=True)
    kind: Mapped[str] = mapped_column(Text)  # technical | tool | methodology | soft
    category: Mapped[str | None] = mapped_column(Text)  # see CATEGORIES in taxonomy.py, NULL for soft
    origin: Mapped[str] = mapped_column(Text)  # seed | llm | manual
    active: Mapped[bool] = mapped_column(Boolean, server_default=sql('true'))
    created_at: Mapped[datetime] = timestamp(server_default=func.now())
    aliases: Mapped[list['SkillAlias']] = relationship(cascade='all, delete-orphan', passive_deletes=True)


class SkillAlias(Base):
    __tablename__ = 'skill_alias'
    key: Mapped[str] = mapped_column(Text, primary_key=True)  # lower case
    alias: Mapped[str] = mapped_column(Text)
    ambiguous: Mapped[bool] = mapped_column(Boolean, server_default=sql('false'))
    skill_id: Mapped[int] = fk('skill.id', index=True)


class AgentLog(Base):
    """One conversation of the skill agent: what it looked at, what it proposed and what was applied."""
    __tablename__ = 'agent_log'
    id: Mapped[int] = mapped_column(primary_key=True)
    created_at: Mapped[datetime] = timestamp(server_default=func.now())
    purpose: Mapped[str] = mapped_column(Text)  # sparse_job | kinds | chat
    subject: Mapped[str | None] = mapped_column(Text)
    steps: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    proposals: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    applied: Mapped[list] = mapped_column(JSONB, server_default=sql("'[]'::jsonb"))
    tokens: Mapped[int] = mapped_column(Integer, server_default=sql('0'))


class EvaluationLabel(Base):
    """Reference answer for the evaluation, written by hand. Only ids and answers, never ad text."""
    __tablename__ = 'evaluation_label'
    id: Mapped[int] = mapped_column(primary_key=True)
    subject: Mapped[str] = mapped_column(Text)  # posting | company | term
    subject_key: Mapped[str] = mapped_column(Text)
    task: Mapped[str] = mapped_column(Text)  # on_topic | job_type | level | industry | skills | agent
    label: Mapped[dict | list | str | bool | None] = mapped_column(JSONB)
    split: Mapped[str] = mapped_column(Text)  # dev | test, fixed by the key
    labelset_version: Mapped[int] = mapped_column(Integer, server_default=sql('1'))
    labelled_by: Mapped[str] = mapped_column(Text)
    labelled_at: Mapped[datetime] = timestamp(server_default=func.now())
    __table_args__ = (UniqueConstraint('subject', 'subject_key', 'task'),)


class SkillDecision(Base):
    """One verdict per term, kept forever so that no term is sent to the LLM twice."""
    __tablename__ = 'skill_decision'
    term: Mapped[str] = mapped_column(Text, primary_key=True)  # lower case
    display: Mapped[str] = mapped_column(Text)
    verdict: Mapped[str] = mapped_column(Text)  # skill | alias | noise
    target: Mapped[str | None] = mapped_column(Text)  # canonical skill name
    kind: Mapped[str | None] = mapped_column(Text)
    category: Mapped[str | None] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column(Float)
    postings: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(Text)  # applied | pending | rejected
    decided_by: Mapped[str] = mapped_column(Text)  # llm | user
    decided_at: Mapped[datetime] = timestamp(server_default=func.now())


class TitleDecision(Base):
    """Whether a job title belongs to the field at all, kept forever so that no title is sent to the LLM twice."""
    __tablename__ = 'title_decision'
    title_key: Mapped[str] = mapped_column(Text, primary_key=True)
    title: Mapped[str] = mapped_column(Text)
    on_topic: Mapped[bool] = mapped_column(Boolean)
    confidence: Mapped[float] = mapped_column(Float)
    decided_by: Mapped[str] = mapped_column(Text)  # rule | llm | manual
    job_type: Mapped[str | None] = mapped_column(Text)  # an older model verdict per title, the fallback for jobs not asked per job yet
    status: Mapped[str] = mapped_column(Text, server_default='applied')  # applied | pending (maybe outside, waits for review)
    decided_at: Mapped[datetime] = timestamp(server_default=func.now())


class TermWeek(Base):
    """Weekly job counts of terms the dictionary does not know."""
    __tablename__ = 'term_week'
    term: Mapped[str] = mapped_column(Text, primary_key=True)
    week: Mapped[date] = mapped_column(Date, primary_key=True)
    postings: Mapped[int] = mapped_column(Integer)
