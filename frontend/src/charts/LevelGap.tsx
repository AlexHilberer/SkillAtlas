import { useMemo } from 'react'
import type { DeepDive } from '../api'
import { Icon } from '../components/Icon'
import { percent, plural } from '../format'
import { t } from '../i18n'
import { useSelection, type Pick } from '../pages/deepdive/selection'

const FEWEST_JOBS = 10, ROWS = 10, TENDENCY = .05
const LEVELS: Record<'junior' | 'senior', Pick[]> = {
  junior: [{ dim: 'levels', value: 'intern', label: 'Intern' }, { dim: 'levels', value: 'junior', label: 'Junior' }],
  senior: [{ dim: 'levels', value: 'senior', label: 'Senior' }, { dim: 'levels', value: 'lead', label: 'Lead' }],
}
type Row = DeepDive['level_gap']['skills'][number] & { low: number; high: number }

/** Which skills separate junior from senior jobs. A hollow dot is the junior share, a filled one the senior share. All three columns share one colour strength. */
export function LevelGap({ gap }: { gap: DeepDive['level_gap'] }) {
  const s = useSelection()
  const { groups, most } = useMemo(() => {
    const rows: Row[] = gap.skills.map(k => ({ ...k, low: k.junior / (gap.junior || 1), high: k.senior / (gap.senior || 1) }))
    const top = (list: Row[], by: (k: Row) => number) => list.toSorted((a, b) => by(b) - by(a)).slice(0, ROWS)
    // Clear differences first, then the ones that may be chance.
    const side = (lead: (k: Row) => number) => top(rows.filter(k => lead(k) > 0 && (k.clear || lead(k) >= TENDENCY)), k => lead(k) + Number(k.clear))
    const groups: [string, string, Row[]][] = [
      ['Asked more of juniors', 'Learn these to get in', side(k => k.low - k.high)],
      ['Asked of both', 'About the same share', top(rows.filter(k => !k.clear && Math.abs(k.low - k.high) < TENDENCY), k => Math.min(k.low, k.high))],
      ['Asked more of seniors', 'Learn these to move up', side(k => k.high - k.low)],
    ]
    return { groups, most: Math.max(.1, ...groups.flatMap(g => g[2].flatMap(k => [k.low, k.high]))) }
  }, [gap])
  if (gap.junior < FEWEST_JOBS || gap.senior < FEWEST_JOBS) return (
    <p className="py-10 text-center text-sm text-muted">{t('A comparison needs at least {n} junior and {n} senior jobs. Here are {junior} and {senior}. Choose a longer period or remove a part of the selection.', { n: FEWEST_JOBS, junior: gap.junior, senior: gap.senior })}</p>)
  return (
    <>
      <div className="mb-5 flex flex-wrap gap-2">{(['junior', 'senior'] as const).map(side => {
        const selected = LEVELS[side].every(p => s.has('levels', p.value))
        return <button key={side} aria-pressed={selected} className={`chip !px-3 !py-1.5 hover:border-faint ${selected ? '!border-ink bg-line' : ''}`} onClick={() => s.toggle(...LEVELS[side])}>
          <i className={`size-2.5 rounded-full border-2 border-market-text ${side === 'senior' ? 'bg-market-text' : ''}`} />{t(side === 'junior' ? 'Junior and intern' : 'Senior and lead')}<span className="num text-muted">{plural(gap[side], 'job')}</span></button>
      })}</div>
      <div className="grid gap-x-10 gap-y-8 lg:grid-cols-3">{groups.map(([title, hint, rows]) => (
        <section key={title}>
          <h3 className="text-sm font-medium">{t(title)}</h3><p className="sub">{t(hint)}</p>
          {rows.length ? <ul className="mt-2">{rows.map(k => {
            const selected = s.has('skills', k.id), unsure = !k.clear && Math.abs(k.low - k.high) >= TENDENCY, x = (v: number) => `${100 * v / most}%`
            return (
              <li key={k.id}>
                <button aria-pressed={selected} aria-label={t('{skill}: {junior} of junior jobs, {senior} of senior jobs', { skill: k.name, junior: percent(k.junior, gap.junior), senior: percent(k.senior, gap.senior) })} onClick={() => s.toggle({ dim: 'skills', value: k.id, label: k.name })}
                        className={`block w-full border-l-2 px-2 py-1.5 text-left hover:bg-surface-2 ${selected ? 'border-ink bg-surface-2' : 'border-transparent'}`}>
                  <span className="flex items-baseline gap-2 text-sm"><span className="truncate">{k.name}</span>{k.known && <Icon name="check" className="size-3.5 shrink-0 self-center text-you-text" />}{unsure && <span className="shrink-0 text-xs text-faint">{t('may be chance')}</span>}
                    <span className="num ml-auto shrink-0 text-xs text-muted">{percent(k.junior, gap.junior)} <span className="text-faint">/</span> <span className="text-ink">{percent(k.senior, gap.senior)}</span></span></span>
                  <span className="relative mx-1.5 mt-1 block h-3" aria-hidden>
                    <span className="absolute inset-x-0 top-1/2 h-px bg-line" />
                    <span className="absolute top-1/2 h-0.5 -translate-y-1/2 bg-market transition-all duration-500" style={{ left: x(Math.min(k.low, k.high)), width: x(Math.abs(k.low - k.high)) }} />
                    <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full bg-market-text transition-[left] duration-500" style={{ left: x(k.high) }} />
                    <span className="absolute top-1/2 size-3 -translate-x-1/2 -translate-y-1/2 rounded-full border-2 border-market-text bg-surface transition-[left] duration-500" style={{ left: x(k.low) }} />
                  </span>
                </button>
              </li>)
          })}</ul> : <p className="mt-4 text-sm text-muted">{t('No clear case in these jobs.')}</p>}
        </section>))}</div>
    </>
  )
}
