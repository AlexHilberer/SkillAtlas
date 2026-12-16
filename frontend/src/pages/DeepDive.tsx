import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearch } from '@tanstack/react-router'
import type { ComponentType } from 'react'
import { api, type DeepDive, type JobQuery } from '../api'
import { JobTable } from '../components/JobTable'
import { PipelineCard } from '../components/PipelineCard'
import { Loaded } from '../components/ui'
import { plural } from '../format'
import { onlyFilters } from '../navigation'
import { ConditionsTab } from './deepdive/Conditions'
import { FitTab } from './deepdive/Fit'
import { HistoryTab } from './deepdive/History'
import { MarketTab } from './deepdive/Market'
import { SkillsTab } from './deepdive/Skills'
import { DEFAULT_TAB, isTab, TABS, type Tab } from './deepdive/tabs'

const CHARTS: Partial<Record<Tab, ComponentType<{ d: DeepDive; filter: JobQuery }>>> = { skills: SkillsTab, fit: FitTab, market: MarketTab, conditions: ConditionsTab }

export function DeepDivePage() {
  const filter = onlyFilters(useSearch({ from: '__root__' }))
  const { tab: name } = useParams({ from: '/deep-dive/$tab' })
  const tab = isTab(name) ? name : DEFAULT_TAB
  const Charts = CHARTS[tab]
  const key = JSON.stringify(filter)
  return (
    <div className="mx-auto max-w-[92rem] px-4 pt-6 md:px-8">
      <h1 className="sr-only">Deep dive</h1>
      <nav aria-label="Deep dive" className="-mx-4 flex gap-1 overflow-x-auto border-b border-line px-4 md:mx-0 md:px-0">
        {(Object.keys(TABS) as Tab[]).map(t => (
          <Link key={t} to="/deep-dive/$tab" params={{ tab: t }} search={onlyFilters} resetScroll={false} aria-current={t === tab ? 'page' : undefined}
                className={`-mb-px shrink-0 border-b-2 px-3 py-3 font-mono text-[13px] md:px-5 ${t === tab ? 'border-market-text bg-surface text-ink' : 'border-transparent text-muted hover:text-ink'}`}>{TABS[t]}</Link>))}
      </nav>
      <div key={tab} className="animate-rise pt-6">
        {Charts && <WithJobs filter={filter} Charts={Charts} />}
        {tab === 'history' && <HistoryTab filter={filter} />}
        {tab === 'jobs' && <JobTable key={key} filter={filter} />}
        {tab === 'pipeline' && <PipelineCard />}
      </div>
    </div>
  )
}

function WithJobs({ filter, Charts }: { filter: JobQuery; Charts: ComponentType<{ d: DeepDive; filter: JobQuery }> }) {
  const query = useQuery({ queryKey: ['deepdive', filter], queryFn: () => api.deepdive(filter), placeholderData: keepPreviousData })
  return (
    <Loaded query={query}>{d => d.total ? (
      <>
        <p className="sub mb-5">{plural(d.total, 'job')} with a description match your filters.{d.total < 20 && ' This is a small sample, so read shares with care.'}</p>
        <div className="grid gap-6 lg:grid-cols-6"><Charts d={d} filter={filter} /></div>
      </>) : <div className="card py-12 text-center text-sm text-muted">No job matches these filters. Remove one or choose a longer period.</div>}</Loaded>)
}
