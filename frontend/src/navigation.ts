import { defaultParseSearch, defaultStringifySearch, useNavigate } from '@tanstack/react-router'
import type { JobQuery } from './api'

/** Everything that is open or filtered lives in the address. Filters are also remembered in the browser. */
export type Search = JobQuery & { job?: number; settings?: SettingsTab }
export const SETTINGS_TABS = ['profile', 'companies', 'searches', 'review'] as const
export type SettingsTab = typeof SETTINGS_TABS[number]
export const FILTERS = ['days', 'searches', 'industries', 'sites', 'cities', 'languages', 'skills', 'seniority', 'working_model'] as const
export const NO_FILTER = Object.fromEntries(FILTERS.map(k => [k, undefined])) as Pick<JobQuery, typeof FILTERS[number]>

const TEXTS = ['seniority', 'working_model'] as const
const TEXT_LISTS = ['searches', 'industries', 'sites', 'languages'] as const
const NUMBER_LISTS = ['cities', 'skills'] as const
export const DEFAULT_DAYS = 30  // same as PERIOD_DAYS in the API
const MOST_DAYS = 3650
const STORE = 'skillatlas.filters'

export function readSearch(s: Record<string, unknown>): Search {
  const out: Search = { ...NO_FILTER, job: undefined }  // the router keeps raw values of keys that are missing here
  for (const k of ['days', 'job'] as const) if (s[k] !== undefined && Number.isInteger(Number(s[k]))) out[k] = Number(s[k])
  if (out.days !== undefined && (out.days < 1 || out.days > MOST_DAYS || out.days === DEFAULT_DAYS)) out.days = undefined
  for (const k of TEXTS) if (typeof s[k] === 'string' && s[k]) out[k] = s[k]
  if (out.seniority === 'executive') out.seniority = 'lead'  // one level since the job types came
  for (const k of TEXT_LISTS) if (Array.isArray(s[k]) && s[k].length) out[k] = s[k].map(String)
  for (const k of NUMBER_LISTS) if (Array.isArray(s[k])) { const ids = s[k].map(Number).filter(Number.isInteger); if (ids.length) out[k] = ids }
  out.settings = SETTINGS_TABS.find(t => t === s.settings)
  return out
}

export const onlyFilters = ({ job: _job, settings: _settings, ...filter }: Search): JobQuery => filter
export const activeFilters = (s: JobQuery) => FILTERS.filter(k => s[k] !== undefined)

export function storeFilters(s: Search) {
  localStorage.setItem(STORE, JSON.stringify(onlyFilters(s)))
}

/** Filters in the address win. Without any, the remembered ones are put there before the app starts. */
export function restoreFilters() {
  const address = defaultParseSearch(location.search) as Record<string, unknown>
  if (activeFilters(readSearch(address)).length) return
  let stored: JobQuery
  try { stored = onlyFilters(readSearch(JSON.parse(localStorage.getItem(STORE) ?? '{}'))) } catch { return localStorage.removeItem(STORE) }
  if (activeFilters(stored).length) history.replaceState(history.state, '', location.pathname + defaultStringifySearch({ ...address, ...stored }))
}

/** Changes parts of the address and keeps the page and the scroll position. */
export function useChange() {
  const navigate = useNavigate()
  return (change: Search, replace = false) => void navigate({ to: '.', search: (old: Search) => ({ ...old, ...change }), resetScroll: false, replace })
}
