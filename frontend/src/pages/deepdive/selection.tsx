import { useLocation } from '@tanstack/react-router'
import { createContext, use, useEffect, useMemo, useState, type ReactNode } from 'react'
import type { SelectionQuery } from '../../api'
import type { Tab } from './tabs'

/** Chart by chart, what can be clicked. Each one is also a parameter of the API with the prefix "s_". */
export type Dimension = 'skills' | 'industries' | 'tasks' | 'fit' | 'levels' | 'years' | 'work' | 'education' | 'language_sets' | 'job_types' | 'companies' | 'cities'
/** `group` names the cell or band that added it together with others. */
export type Pick = { dim: Dimension; value: string | number; label: string; group?: string }
export type Period = { from: string; to: string; label: string }
export const TAB_OF: Partial<Record<Dimension, Tab>> = {
  skills: 'skills', fit: 'fit', industries: 'market', tasks: 'market', job_types: 'history', companies: 'companies', language_sets: 'conditions', levels: 'conditions', years: 'conditions', work: 'conditions', education: 'conditions',
}

type Selection = {
  picks: Pick[]; period?: Period; query: SelectionQuery; isEmpty: boolean
  has: (dim: Dimension, value: string | number) => boolean; uses: (dim: Dimension) => boolean
  toggle: (...picks: Pick[]) => void; clear: (dim: Dimension, values?: (string | number)[]) => void; clearAll: () => void; setPeriod: (p: Period | undefined) => void
  years: number; setYears: (n: number) => void
}
const Context = createContext<Selection | null>(null)
export const useSelection = () => use(Context)!

const same = (a: Pick, b: Pick) => a.dim === b.dim && a.value === b.value
const TYPING = 'input:not([type=range], [type=checkbox]), textarea, select'

/** Adds what is missing. If nothing is, removes what the same click added before, or else everything named. */
function toggled(old: Pick[], changed: Pick[]): Pick[] {
  const group = changed.map(c => `${c.dim}:${c.value}`).join('|')
  const missing = changed.filter(c => !old.some(p => same(p, c)))
  if (missing.length) return [...old, ...missing.map(p => ({ ...p, group }))]
  const added = old.filter(p => p.group === group)
  const gone = added.length ? added : changed
  return old.filter(p => !gone.some(g => same(p, g)))
}

/** Keeps what was clicked in the charts until the deep dive is left. Nothing of it is stored. */
export function SelectionProvider({ children }: { children: ReactNode }) {
  const [picks, setPicks] = useState<Pick[]>([])
  const [period, setPeriod] = useState<Period>()
  const [years, setYears] = useState(1)
  const inDeepDive = useLocation({ select: l => l.pathname.startsWith('/deep-dive') })
  useEffect(() => {
    if (!inDeepDive) return
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape' && !(e.target as Element).matches?.(TYPING) && !document.querySelector('dialog[open], [aria-expanded=true][aria-haspopup]')) { setPicks([]); setPeriod(undefined) } }
    addEventListener('keydown', escape, true)  // before an open list closes itself with the same key
    return () => { removeEventListener('keydown', escape, true); setPicks([]); setPeriod(undefined); setYears(1) }
  }, [inDeepDive])
  const value = useMemo<Selection>(() => {
    const query: SelectionQuery = period ? { s_from: period.from, s_to: period.to } : {}
    for (const p of picks) (query[`s_${p.dim}`] ??= []).push(p.value)
    return {
      picks, period, query, isEmpty: !picks.length && !period, setPeriod, years, setYears,
      has: (dim, v) => picks.some(p => p.dim === dim && p.value === v), uses: dim => picks.some(p => p.dim === dim),
      toggle: (...changed) => setPicks(old => toggled(old, changed)),
      clear: (dim, values) => setPicks(old => old.filter(p => p.dim !== dim || (values && !values.includes(p.value)))), clearAll: () => { setPicks([]); setPeriod(undefined) },
    }
  }, [picks, period, years])
  return <Context value={value}>{children}</Context>
}
