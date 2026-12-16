import type { ChartValue } from '../api'
import { percent } from '../format'

const SQUARES = 100
const COLOUR: Record<string, string> = { remote: 'bg-market-text', hybrid: 'bg-market', onsite: 'bg-market-dim', none: 'border border-[#3b434e]' }

/** Splits 100 squares fairly: whole ones first, the rest to the largest remainders. */
function share(items: ChartValue[], total: number) {
  const exact = items.map(i => SQUARES * i.jobs / (total || 1)), whole = exact.map(Math.floor)
  const order = exact.map((e, i) => [e - whole[i], i]).sort((a, b) => b[0] - a[0])
  for (let left = (total ? SQUARES : 0) - whole.reduce((a, b) => a + b, 0), k = 0; left > 0; left--, k++) whole[order[k][1]]++
  return whole
}

/** One square is one percent of the jobs. */
export function Waffle({ items, total, name, isSelected, choosing, onPick }: { items: ChartValue[]; total: number; name: (v: ChartValue) => string; isSelected: (v: ChartValue) => boolean; choosing: boolean; onPick: (v: ChartValue) => void }) {
  const squares = share(items, total).flatMap((n, i) => Array.from({ length: n }, () => items[i]))
  const dim = (v: ChartValue) => choosing && !isSelected(v) ? 'opacity-35' : ''
  return (
    <div className="grid gap-6 sm:grid-cols-[minmax(0,15rem)_1fr] sm:items-center">
      <div className="grid grid-cols-10 gap-1" aria-hidden>{squares.map((v, i) => <span key={i} data-pick title={name(v)} className={`aspect-square cursor-pointer transition-colors duration-500 ${COLOUR[v.name]} ${dim(v)}`} onClick={() => onPick(v)} />)}</div>
      <div className="space-y-1">{items.map(v => (
        <button key={v.name} aria-pressed={isSelected(v)} aria-label={`${name(v)}: ${v.jobs} of ${total} jobs`} onClick={() => onPick(v)} className={`flex w-full items-baseline gap-3 border-l-2 px-3 py-1.5 text-left hover:bg-surface-2 ${isSelected(v) ? 'border-ink bg-surface-2' : 'border-transparent'} ${dim(v)}`}>
          <i className={`size-3 shrink-0 self-center ${COLOUR[v.name]}`} /><span className={`text-sm ${v.name === 'none' ? 'text-muted' : ''}`}>{name(v)}</span><span className="num ml-auto text-2xl">{percent(v.jobs, total)}</span></button>))}</div>
    </div>
  )
}
