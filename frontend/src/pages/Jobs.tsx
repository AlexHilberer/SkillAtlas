import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useNavigate, useSearch } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Job, type JobQuery } from '../api'
import { FilterBar } from '../components/FilterBar'
import { Card, Empty, LanguageList, Loaded, Page, QualificationBadge, Select } from '../components/ui'
import { facts, gapText, plural, QUALIFICATION } from '../format'

const PAGE = 30

export function Jobs() {
  const search = useSearch({ from: '/jobs' })
  const navigate = useNavigate({ from: '/jobs' })
  const [text, setText] = useState(search.q ?? '')
  const change = (c: JobQuery) => void navigate({ search: s => ({ ...s, offset: undefined, ...c }) })
  const query = useQuery({ queryKey: ['jobs', search], queryFn: () => api.jobs(search), placeholderData: keepPreviousData })
  const { role_id, city_id, country, days, seniority, language, working_model, industry } = search
  const scope = { role_id, city_id, country, days, seniority, language, working_model, industry }
  const learn = useQuery({ queryKey: ['learn', scope], queryFn: () => api.learnNext(scope) }).data
  const offset = search.offset ?? 0
  return (
    <Page title="Jobs for me" sub={query.data && `${plural(query.data.total, 'job')}, compared with your profile`}
          actions={<Link to="/profile" className="btn-light">Edit my profile</Link>}>
      <FilterBar value={search} onChange={change}>
        <Select label="Fit" value={search.qualification} onChange={qualification => change({ qualification })} options={Object.entries(QUALIFICATION).map(([k, v]) => [k, v.label])} />
        <Select label="Sort by" value={search.sort ?? 'fit'} onChange={sort => change({ sort })} all={null} options={[['fit', 'Qualified first'], ['score', 'Highest score'], ['new', 'Newest']]} />
        <form onSubmit={e => { e.preventDefault(); change({ q: text || undefined }) }}>
          <label className="label">Title or company<input className="input" type="search" value={text} onChange={e => { setText(e.target.value); if (!e.target.value) change({ q: undefined }) }} placeholder="Press Enter to search" /></label>
        </form>
        {(search.skill_id || search.company_id) && <button className="btn-light" onClick={() => change({ skill_id: undefined, company_id: undefined })}>Clear {search.skill_id ? 'skill' : 'company'} filter</button>}
      </FilterBar>
      {!!learn?.length && (
        <Card title="Learn next" sub="Skills you lack that your 50 best matching jobs ask for most">
          <ul className="flex flex-wrap gap-1.5">{learn.map(s => (
            <li key={s.id}><Link to="/jobs" search={{ ...scope, skill_id: s.id }} className="chip hover:border-faint" title={`Required in ${s.required}`}>{s.name}<span className="text-muted">{plural(s.jobs, 'job')}</span></Link></li>))}</ul>
        </Card>)}
      <Loaded query={query}>{d => (
        <div className="space-y-3">
          {d.jobs.map(j => <JobCard key={j.id} j={j} />)}
          {!d.jobs.length && <div className="card"><Empty>No jobs match. Remove a filter or choose a longer period.</Empty></div>}
          {d.total > PAGE && (
            <div className="flex items-center justify-between text-sm">
              <button className="btn-light" disabled={!offset} onClick={() => change({ offset: offset - PAGE || undefined })}>Previous</button>
              <span className="text-muted">{offset + 1}–{Math.min(offset + PAGE, d.total)} of {d.total}</span>
              <button className="btn-light" disabled={offset + PAGE >= d.total} onClick={() => change({ offset: offset + PAGE })}>Next</button>
            </div>)}
        </div>)}
      </Loaded>
    </Page>
  )
}

function JobCard({ j }: { j: Job }) {
  return (
    <article className="card">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="font-semibold"><Link to="/jobs/$id" params={{ id: String(j.id) }} className="hover:underline">{j.title}</Link></h2>
          <p className="mt-0.5 text-sm text-muted">{j.company ?? 'Company not named'}{j.industry && `, ${j.industry}`}</p>
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1"><QualificationBadge value={j.qualification} />{j.score !== null && <span className="text-sm text-muted" title="70% skills, 30% similarity of content">{j.score} / 100</span>}</div>
      </div>
      <p className="mt-2 text-sm">{facts(j)}</p>
      <p className="mt-1 text-sm"><span className="text-muted">Languages: </span><LanguageList languages={j.languages} /></p>
      {!!j.matched?.length && <p className="mt-1 text-sm"><span className="text-muted">You have: </span>{j.matched.join(', ')}</p>}
      {!!j.missing?.length && <p className="mt-1 text-sm"><span className="text-muted">Missing: </span>{j.missing.slice(0, 8).join(', ')}{j.missing.length > 8 && ` and ${j.missing.length - 8} more`}</p>}
      {!!j.gaps?.length && <p className="mt-1 text-sm text-warn">Not met: {j.gaps.map(gapText).join(', ')}</p>}
    </article>
  )
}
