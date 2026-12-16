import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { api, type JobQuery } from '../api'
import { LANGUAGES, SENIORITY, WORKING } from '../format'
import { Select } from './ui'

const PERIODS: [number, string][] = [[7, 'Last 7 days'], [30, 'Last 30 days'], [90, 'Last 90 days'], [365, 'Last year']]

/** One row of filters, shared by the role and job pages. The values live in the address. */
export function FilterBar({ value, onChange, children }: { value: JobQuery; onChange: (change: JobQuery) => void; children?: ReactNode }) {
  const f = useQuery({ queryKey: ['filters'], queryFn: api.filters }).data
  const countries = [...new Set(f?.cities.map(c => c.country))]
  const place = value.city_id ?? (value.country ? `country:${value.country}` : undefined)
  const number = (v: string | undefined) => v === undefined ? undefined : Number(v)
  return (
    <div className="card flex flex-wrap items-end gap-3">
      <Select label="Role" value={value.role_id} onChange={v => onChange({ role_id: number(v) })} all="All roles"
              options={(f?.roles ?? []).filter(r => r.jobs || r.id === value.role_id).map(r => [r.id, `${r.name} (${r.jobs})`])} />
      <Select label="Place" value={place} all="All places"
              onChange={v => onChange(v?.startsWith('country:') ? { country: v.slice(8), city_id: undefined } : { city_id: number(v), country: undefined })}
              options={countries.flatMap(country => [[`country:${country}`, country] as [string, string],
                ...(f?.cities ?? []).filter(c => c.country === country).map(c => [c.id, `  ${c.name} (${c.jobs})`] as [number, string])])} />
      <Select label="Level" value={value.seniority} onChange={seniority => onChange({ seniority })} options={Object.entries(SENIORITY)} />
      <Select label="Requires language" value={value.language} onChange={language => onChange({ language })} all="Any"
              options={(f?.languages ?? []).map(l => [l, LANGUAGES[l] ?? l])} />
      <Select label="Work" value={value.working_model} onChange={working_model => onChange({ working_model })} options={Object.entries(WORKING)} />
      <Select label="Industry" value={value.industry} onChange={industry => onChange({ industry })} options={(f?.industries ?? []).map(i => [i, i])} />
      <Select label="Posted" value={value.days ?? 90} onChange={v => onChange({ days: number(v) })} options={PERIODS} all={null} />
      {children}
    </div>
  )
}
