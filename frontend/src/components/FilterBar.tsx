import { useQuery } from '@tanstack/react-query'
import { useSearch } from '@tanstack/react-router'
import { useEffect, useState } from 'react'
import { api, type Filters, type JobQuery } from '../api'
import { industryName, LANGUAGES, SENIORITY, siteName, WORKING } from '../format'
import { activeFilters, DEFAULT_DAYS, NO_FILTER, onlyFilters, useChange } from '../navigation'
import { Icon } from './Icon'
import { MultiSelect, type Option } from './MultiSelect'
import { Select } from './ui'

const PERIODS: [number, string][] = [[7, '7 days'], [30, '30 days'], [90, '90 days'], [365, '1 year'], [3650, '10 years']]
const LISTS = ['searches', 'industries', 'sites', 'cities', 'languages', 'skills'] as const
type List = typeof LISTS[number]
const NAMES: Record<List, [label: string, all: string, hint?: string]> = {
  searches: ['Search term', 'All terms', 'The search that found the job'], industries: ['Industry', 'All industries'], sites: ['Source', 'All sources'], cities: ['Place', 'All places'],
  languages: ['Languages', 'All languages', 'Hides jobs that need a language you did not tick. The language of the ad counts as C1.'], skills: ['Skills', 'All skills', 'Jobs that name at least one of them'],
}

function optionsOf(f: Filters): Record<List, Option[]> {
  const named = (list: { name: string; jobs: number }[], label: (n: string) => string) => list.map(x => ({ value: x.name, label: label(x.name), jobs: x.jobs }))
  return {
    searches: named(f.searches, n => n === 'none' ? 'Not recorded' : n), industries: named(f.industries, industryName), sites: named(f.sites, siteName),
    languages: named(f.languages, n => LANGUAGES[n] ?? n), skills: f.skills.map(s => ({ value: String(s.id), label: s.name, jobs: s.jobs })),
    cities: f.cities.map(c => ({ value: String(c.id), label: c.name === 'Unspecified' ? 'Town not stated' : c.name, jobs: c.jobs, group: c.country })),
  }
}

/** One filter for both pages. */
export function FilterBar() {
  const value = onlyFilters(useSearch({ from: '__root__' }))
  const change = useChange()
  const f = useQuery({ queryKey: ['filters'], queryFn: api.filters }).data
  const [open, setOpen] = useState(false)
  const [more, setMore] = useState(false)
  const options = f && optionsOf(f)
  const active = activeFilters(value)
  const set = (k: List, v: string[] | undefined) => change({ [k]: v && (k === 'cities' || k === 'skills') ? v.map(Number) : v })

  // A remembered value can be gone, for example after a search term was deleted.
  useEffect(() => {
    if (!options) return
    const gone: JobQuery = {}
    for (const k of LISTS) {
      const kept = value[k]?.filter(v => options[k].some(o => o.value === String(v)))
      if (kept && kept.length < value[k]!.length) Object.assign(gone, { [k]: kept.length ? kept : undefined })
    }
    if (Object.keys(gone).length) change(gone, true)
  })

  const list = (k: List) => <MultiSelect key={k} label={NAMES[k][0]} all={NAMES[k][1]} hint={NAMES[k][2]} value={value[k]?.map(String)} options={options?.[k] ?? []} onChange={v => set(k, v)} />
  const tag = (k: typeof active[number]) => {
    if (k === 'days') return PERIODS.find(([d]) => d === value.days)?.[1] ?? `${value.days} days`
    if (k === 'seniority') return SENIORITY[value.seniority!]
    if (k === 'working_model') return WORKING[value.working_model!]
    const chosen = value[k]!.map(v => options?.[k].find(o => o.value === String(v))?.label ?? String(v))
    return chosen.length > 2 ? `${NAMES[k][0]}: ${chosen.length} chosen` : chosen.join(', ')
  }
  const hiddenActive = active.some(k => k === 'skills' || k === 'seniority' || k === 'working_model')
  // Stays open once used, otherwise removing the last skill would close the list under the cursor.
  useEffect(() => { if (hiddenActive) setMore(true) }, [hiddenActive])
  return (
    <div className="border-b border-line bg-page">
      <div className="mx-auto max-w-[92rem] px-4 py-3 md:px-8">
        <button className="btn-light w-full md:hidden" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="filter" className="size-3.5" />Filters{active.length > 0 && ` (${active.length})`}</button>
        <div className={`${open ? 'mt-3 grid max-h-[calc(100dvh-8rem)] grid-cols-2 overflow-y-auto' : 'hidden'} gap-3 md:mt-0 md:flex md:max-h-none md:flex-wrap md:items-end md:overflow-visible`}>
          {list('searches')}{list('industries')}{list('cities')}{list('languages')}{list('sites')}
          <Select label="Posted in the last" value={value.days ?? DEFAULT_DAYS} onChange={v => change({ days: Number(v) === DEFAULT_DAYS ? undefined : Number(v) })} options={PERIODS} all={null} />
          {(more || hiddenActive) ? <>{list('skills')}
            <Select label="Level" value={value.seniority} onChange={seniority => change({ seniority })} options={Object.entries(SENIORITY)} />
            <Select label="Work" value={value.working_model} onChange={working_model => change({ working_model })} options={Object.entries(WORKING)} /></>
            : <button className="btn-light h-9 self-end" onClick={() => setMore(true)}><Icon name="plus" className="size-3.5" />Skills and more</button>}
          <button className="btn col-span-2 md:hidden" onClick={() => setOpen(false)}>Show jobs</button>
        </div>
        {active.length > 0 && (
          <div className={`mt-3 flex-wrap items-center gap-2 ${open ? 'flex' : 'hidden md:flex'}`} aria-label="Active filters">
            {active.map(k => <button key={k} className="chip !border-market/60 font-mono hover:!border-market-text" aria-label={`Remove filter ${tag(k)}`} onClick={() => change({ [k]: undefined })}>{tag(k)}<Icon name="close" className="size-3" /></button>)}
            <button className="link font-mono text-xs" onClick={() => change(NO_FILTER)}>Reset</button>
          </div>)}
      </div>
    </div>
  )
}
