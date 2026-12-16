import { useNavigate } from '@tanstack/react-router'
import type { JobQuery } from './api'

/** Everything that is open or filtered lives in the address. */
export type Search = JobQuery & { job?: number; settings?: SettingsTab }
export const SETTINGS_TABS = ['profile', 'companies', 'searches', 'review'] as const
export type SettingsTab = typeof SETTINGS_TABS[number]

const NUMBERS = ['days', 'city_id', 'skill_id', 'job'] as const
const TEXTS = ['country', 'seniority', 'language', 'working_model'] as const
const LISTS = ['sites', 'industries'] as const

export function readSearch(s: Record<string, unknown>): Search {
  const out: Search = {}
  for (const k of NUMBERS) if (s[k] !== undefined && Number.isInteger(Number(s[k]))) out[k] = Number(s[k])
  for (const k of TEXTS) if (typeof s[k] === 'string' && s[k]) out[k] = s[k]
  for (const k of LISTS) if (Array.isArray(s[k]) && s[k].length) out[k] = s[k].map(String)
  out.settings = SETTINGS_TABS.find(t => t === s.settings)
  return out
}

/** Changes parts of the address and keeps the page and the scroll position. */
export function useChange() {
  const navigate = useNavigate()
  return (change: Search) => void navigate({ to: '.', search: (old: Search) => ({ ...old, ...change }), resetScroll: false })
}
