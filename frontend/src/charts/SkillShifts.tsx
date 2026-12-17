import type { Trends } from '../api'
import { Icon } from '../components/Icon'
import { percent } from '../format'
import { t } from '../i18n'
import { useSelection } from '../pages/deepdive/selection'

const ROWS = 8, FEWEST_JOBS = 20, W = 92, H = 24
type Item = Trends['skills']['items'][number] & { change: number }

/** Skills whose share of the jobs grew or shrank the most. */
export function SkillShifts({ t: trend }: { t: Trends['skills'] }) {
  if (trend.before < FEWEST_JOBS || trend.now < FEWEST_JOBS) return <p className="py-8 text-center text-sm text-muted">{t('A comparison needs at least {n} jobs in each period. Here are {before} before and {now} in the last 4 weeks.', { n: FEWEST_JOBS, before: trend.before, now: trend.now })}</p>
  const items: Item[] = trend.items.map(k => ({ ...k, change: k.now / trend.now - k.before / trend.before }))
  const rising = items.filter(k => k.change > 0).sort((a, b) => Number(b.clear) - Number(a.clear) || b.change - a.change).slice(0, ROWS)
  const falling = items.filter(k => k.change < 0).sort((a, b) => Number(b.clear) - Number(a.clear) || a.change - b.change).slice(0, ROWS)
  return <div className="grid grid-cols-1 gap-x-10 gap-y-8 lg:grid-cols-2">{([[t('Rising'), rising], [t('Falling'), falling]] as const).map(([title, rows]) => <Side key={title} title={title} rows={rows} trend={trend} />)}</div>
}

function Side({ title, rows, trend }: { title: string; rows: Item[]; trend: Trends['skills'] }) {
  const s = useSelection()
  return (
    <section className="min-w-0">
      <h3 className="mb-1 px-2 text-sm font-medium">{title}</h3>
      {rows.length ? <ul className="divide-y divide-line">{rows.map(k => {
        const selected = s.has('skills', k.id), points = Math.round(100 * k.change)
        return (
          <li key={k.id}>
            <button aria-pressed={selected} onClick={() => s.toggle({ dim: 'skills', value: k.id, label: k.name })} title={t('{a} of {b} jobs before, {c} of {d} in the last 4 weeks', { a: k.before, b: trend.before, c: k.now, d: trend.now })}
                    className={`flex w-full items-center gap-3 px-2 py-2 text-left hover:bg-surface-2 ${selected ? 'bg-surface-2 shadow-[inset_2px_0_0_var(--color-ink)]' : ''}`}>
              <span className="min-w-0 flex-1"><span className={`flex items-center gap-2 text-sm ${k.clear ? '' : 'text-muted'}`}><span className="truncate">{k.name}</span>{k.known && <Icon name="check" className="size-3.5 shrink-0 text-you-text" />}</span>
                <span className="num text-xs text-muted">{percent(k.before, trend.before)} → {percent(k.now, trend.now)}{!k.clear && <span className="font-sans text-faint"> · {t('may be chance')}</span>}</span></span>
              <Curve weeks={k.weeks} totals={trend.totals} clear={k.clear} />
              <span className={`num w-16 shrink-0 text-right text-sm ${k.clear ? 'text-market-text' : 'text-faint'}`}>{t('{n} pt', { n: `${points > 0 ? '+' : points < 0 ? '−' : '±'}${Math.abs(points)}` })}</span>
            </button>
          </li>)
      })}</ul> : <p className="px-2 py-4 text-sm text-muted">{t('None in these jobs.')}</p>}
    </section>
  )
}

/** Share per week, smoothed over three weeks, because single weeks have few jobs. */
function Curve({ weeks, totals, clear }: { weeks: number[]; totals: number[]; clear: boolean }) {
  const near = (list: number[], i: number) => list.slice(Math.max(0, i - 1), i + 2).reduce((a, b) => a + b, 0)
  const shares = weeks.map((_, i) => near(weeks, i) / (near(totals, i) || 1)), most = Math.max(...shares, .01)
  const at = (v: number, i: number) => `${2 + (W - 4) * i / (weeks.length - 1)} ${H - 3 - (H - 6) * v / most}`
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="h-6 w-16 shrink-0 sm:w-[92px]" aria-hidden>
      <rect x={2 + (W - 4) * 7.5 / 11} width={(W - 4) * 3.5 / 11} height={H} className="fill-[#ffffff0a]" />
      <path d={`M${shares.map(at).join('L')}`} className={`fill-none ${clear ? 'stroke-market-text' : 'stroke-faint'}`} strokeWidth={1.5} strokeLinejoin="round" />
    </svg>
  )
}
