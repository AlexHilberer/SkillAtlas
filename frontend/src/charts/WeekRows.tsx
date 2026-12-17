import type { TrendLine } from '../api'
import { plural } from '../format'
import { t } from '../i18n'

const FEW_JOBS = 10

/** One row per job type or company. Bars show the share of the week, squares the number of jobs. */
export function WeekRows({ lines, dates, shape, dateLabel, name, isSelected, choosing, onPick }: {
  lines: TrendLine[]; dates: string[]; shape: 'share' | 'count'; dateLabel: (iso: string) => string; name: (l: TrendLine) => string
  isSelected: (l: TrendLine) => boolean; choosing: boolean; onPick: (l: TrendLine) => void
}) {
  const totals = dates.map((_, i) => lines.reduce((n, l) => n + l.jobs[i], 0))
  const solid = totals.some(n => n >= FEW_JOBS)
  const share = (l: TrendLine, i: number) => l.jobs[i] / (totals[i] || 1)
  // Weeks with few jobs jump between 0 and 100%, so they don't set the scale.
  const most = Math.max(...lines.flatMap(l => dates.map((_, i) => shape === 'count' ? l.jobs[i] : solid && totals[i] < FEW_JOBS ? 0 : share(l, i))), .01)
  const ticks = new Set([0, Math.floor((dates.length - 1) / 2), dates.length - 1])
  const columns = { gridTemplateColumns: 'minmax(0, 2fr) minmax(0, 3fr) 2rem' }
  return (
    <div>
      {lines.map(l => (
        <button key={l.key} aria-pressed={isSelected(l)} aria-label={`${name(l)}: ${plural(l.total, 'job')}`} onClick={() => onPick(l)} style={columns}
                className={`grid w-full items-center gap-3 border-l-2 px-2 py-1 text-left transition-opacity hover:bg-surface-2 hover:opacity-100 ${isSelected(l) ? 'border-ink bg-surface-2' : 'border-transparent'} ${choosing && !isSelected(l) ? 'opacity-45' : ''}`}>
          <span className="text-sm leading-tight [overflow-wrap:anywhere]">{name(l)}</span>
          <span className={`flex gap-px ${shape === 'share' ? 'h-9 items-end border-b border-line' : 'h-6'}`}>{dates.map((d, i) => {
            const n = l.jobs[i], text = `${dateLabel(d)}: ${shape === 'share' ? t('{n} of {jobs}', { n, jobs: plural(totals[i], 'job') }) : plural(n, 'job')}`
            return shape === 'share'
              ? <span key={d} title={text} className="flex h-full min-w-0 flex-1 items-end"><span className={`w-full bg-market transition-[height] duration-500 ${totals[i] < FEW_JOBS ? 'opacity-35' : ''}`} style={{ height: `${Math.min(100, 100 * share(l, i) / most)}%` }} /></span>
              : <span key={d} title={text} className="h-full min-w-0 flex-1" style={{ background: n ? `color-mix(in oklab, var(--color-market-text) ${25 + 75 * n / most}%, var(--color-empty))` : 'var(--color-empty)' }} />
          })}</span>
          <span className="num text-right text-sm text-muted">{l.total}</span>
        </button>))}
      <div className="mt-1 grid gap-3 px-2.5 font-mono text-[10px] text-faint" style={columns} aria-hidden><span /><span className="flex justify-between">{dates.map((d, i) => ticks.has(i) && <span key={d}>{dateLabel(d)}</span>)}</span><span /></div>
    </div>
  )
}
