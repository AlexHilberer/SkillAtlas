import { useQuery } from '@tanstack/react-query'
import { api } from '../api'
import { industryName, siteName } from '../format'
import { MultiSelect } from './MultiSelect'

type Value = { industries?: string[]; sites?: string[] }

/** Industry and job board. Both lists come from the data, so a new board appears without a change here. */
export function SourceFilters({ value, onChange }: { value: Value; onChange: (change: Value) => void }) {
  const f = useQuery({ queryKey: ['filters'], queryFn: api.filters }).data
  return (
    <>
      <MultiSelect label="Industries" all="All industries" value={value.industries} onChange={industries => onChange({ industries })}
                   options={(f?.industries ?? []).map(i => ({ value: i.name, label: industryName(i.name), jobs: i.jobs }))} />
      <MultiSelect label="Source" all="All sources" value={value.sites} onChange={sites => onChange({ sites })}
                   options={(f?.sites ?? []).map(s => ({ value: s.name, label: siteName(s.name), jobs: s.jobs }))} />
    </>
  )
}
