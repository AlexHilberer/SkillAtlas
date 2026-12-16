import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { Link, useParams, useSearch } from '@tanstack/react-router'
import type { ComponentType } from 'react'
import { api, type DeepDive } from '../api'
import { JobTable } from '../components/JobTable'
import { SelectionBar } from '../components/SelectionBar'
import { ErrorText, Loaded } from '../components/ui'
import { onlyFilters } from '../navigation'
import { ConditionsTab } from './deepdive/Conditions'
import { FitTab } from './deepdive/Fit'
import { HistoryTab } from './deepdive/History'
import { MarketTab } from './deepdive/Market'
import { TAB_OF, useSelection } from './deepdive/selection'
import { SkillsTab } from './deepdive/Skills'
import { DEFAULT_TAB, isTab, TABS, type Tab } from './deepdive/tabs'

const CHARTS: Partial<Record<Tab, ComponentType<{ d: DeepDive }>>> = { skills: SkillsTab, fit: FitTab, market: MarketTab, conditions: ConditionsTab }

export function DeepDivePage() {
  const filter = onlyFilters(useSearch({ from: '__root__' }))
  const { tab: name } = useParams({ from: '/deep-dive/$tab' })
  const tab = isTab(name) ? name : DEFAULT_TAB
  const { query: selection, picks, period } = useSelection()
  const Charts = CHARTS[tab]
  const params = { ...filter, ...selection }
  const query = useQuery({ queryKey: ['deepdive', params], queryFn: () => api.deepdive(params), placeholderData: keepPreviousData })
  const marked = new Set([...picks.map(p => TAB_OF[p.dim]), period && 'history'])
  return (
    <div className="mx-auto max-w-[92rem] px-4 pt-6 md:px-8">
      <h1 className="sr-only">Deep dive</h1>
      <nav aria-label="Deep dive" className="-mx-4 flex gap-1 overflow-x-auto border-b border-line px-4 md:mx-0 md:px-0">
        {(Object.keys(TABS) as Tab[]).map(t => (
          <Link key={t} to="/deep-dive/$tab" params={{ tab: t }} search={onlyFilters} resetScroll={false} aria-current={t === tab ? 'page' : undefined}
                className={`-mb-px flex shrink-0 items-center gap-2 border-b-2 px-3 py-3 font-mono text-[13px] md:px-5 ${t === tab ? 'border-market-text bg-surface text-ink' : 'border-transparent text-muted hover:text-ink'}`}>
            {TABS[t]}{marked.has(t) && <i className="size-1.5 bg-ink" title="Something is selected here" />}</Link>))}
      </nav>
      {query.data ? <SelectionBar jobs={query.data.total} of={query.data.base_total} filter={filter} />
        : <div className="min-h-11 border-b border-line">{!Charts && query.isError && <ErrorText error={query.error} />}</div>}
      <div key={tab} className="animate-rise pt-6">
        {Charts && <Loaded query={query}>{d => d.base_total ? <div className="grid gap-6 lg:grid-cols-6"><Charts d={d} /></div>
          : <div className="card py-12 text-center text-sm text-muted">No job matches these filters. Remove one or choose a longer period.</div>}</Loaded>}
        {tab === 'history' && <HistoryTab filter={filter} />}
        {tab === 'jobs' && <JobTable key={JSON.stringify(params)} filter={params} />}
      </div>
    </div>
  )
}
