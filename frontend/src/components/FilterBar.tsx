import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { LANGUAGES, SENIORITY, WORKING } from '../format'
import type { Search } from '../navigation'
import { SourceFilters } from './SourceFilters'
import { Select } from './ui'

const PERIODS: [number, string][] = [[7, '7 days'], [30, '30 days'], [90, '90 days'], [365, '1 year']]
const CLEAR: Search = { days: undefined, sites: undefined, industries: undefined, city_id: undefined, country: undefined, seniority: undefined,
                        language: undefined, working_model: undefined, skill_id: undefined }

export function FilterBar({ value, onChange }: { value: Search; onChange: (change: Search) => void }) {
  const f = useQuery({ queryKey: ['filters'], queryFn: api.filters }).data
  const countries = [...new Set(f?.cities.map(c => c.country))]
  const number = (v: string | undefined) => v === undefined ? undefined : Number(v)
  const filtered = (Object.keys(CLEAR) as (keyof Search)[]).some(k => value[k] !== undefined)
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Select label="Posted in the last" value={value.days ?? 90} onChange={v => onChange({ days: number(v) })} options={PERIODS} all={null} />
      <SourceFilters value={value} onChange={onChange} />
      <Select label="Place" value={value.city_id ?? (value.country ? `country:${value.country}` : undefined)} all="All places"
              onChange={v => onChange(v?.startsWith('country:') ? { country: v.slice(8), city_id: undefined } : { city_id: number(v), country: undefined })}
              options={countries.flatMap(country => [[`country:${country}`, country] as [string, string],
                ...(f?.cities ?? []).filter(c => c.country === country).map(c => [c.id, `  ${c.name === 'Unspecified' ? 'Town not stated' : c.name} (${c.jobs})`] as [number, string])])} />
      <Select label="Skill" value={value.skill_id} onChange={v => onChange({ skill_id: number(v) })} all="Any skill" options={(f?.skills ?? []).map(s => [s.id, `${s.name} (${s.jobs})`])} />
      <Select label="Level" value={value.seniority} onChange={seniority => onChange({ seniority })} options={Object.entries(SENIORITY)} />
      <Select label="Requires language" value={value.language} onChange={language => onChange({ language })} all="Any" options={(f?.languages ?? []).map(l => [l, LANGUAGES[l] ?? l])} />
      <Select label="Work" value={value.working_model} onChange={working_model => onChange({ working_model })} options={Object.entries(WORKING)} />
      {filtered && <button className="link pb-2 text-sm" onClick={() => onChange(CLEAR)}>Reset filters</button>}
    </div>
  )
}
