import type { ChartValue } from '../api'
import { Icon, type IconName } from '../components/Icon'
import { percent } from '../format'
import { t } from '../i18n'

const SQUARES = 100
const ICONS: Record<string, IconName[]> = { onsite: ['office'], hybrid: ['home', 'office'], remote: ['home'] }

/** Splits 100 squares fairly: whole ones first, the rest to the largest remainders. */
function share(items: ChartValue[], total: number) {
  const exact = items.map(i => SQUARES * i.jobs / (total || 1)), whole = exact.map(Math.floor)
  const order = exact.map((e, i) => [e - whole[i], i]).sort((a, b) => b[0] - a[0])
  for (let left = (total ? SQUARES : 0) - whole.reduce((a, b) => a + b, 0), k = 0; left > 0; left--, k++) whole[order[k][1]]++
  return whole
}

/** One band per answer with its name beside it. One square is one percent of the jobs. */
export function Waffle({ items, total, name, isSelected, choosing, onPick }: { items: ChartValue[]; total: number; name: (v: ChartValue) => string; isSelected: (v: ChartValue) => boolean; choosing: boolean; onPick: (v: ChartValue) => void }) {
  const squares = share(items, total)
  return (
    <div className="space-y-2">{items.map((v, i) => (
      <button key={v.name} aria-pressed={isSelected(v)} aria-label={t('{label}: {n} of {total} jobs', { label: name(v), n: v.jobs, total })} onClick={() => onPick(v)}
              className={`group grid w-full grid-cols-[7.5rem_1fr] items-center gap-4 border-l-2 px-3 py-2.5 text-left transition-opacity hover:bg-surface-2 hover:opacity-100 ${isSelected(v) ? 'border-ink bg-surface-2' : 'border-transparent'} ${choosing && !isSelected(v) ? 'opacity-45' : ''}`}>
        <span className={v.name === 'none' ? 'text-muted' : ''}>
          <span className="flex items-center gap-1.5 text-sm">{ICONS[v.name]?.map(icon => <Icon key={icon} name={icon} className="size-4 text-market-text" />)}{name(v)}</span>
          <span className="num mt-0.5 block text-2xl">{percent(v.jobs, total)}</span>
        </span>
        <span className="grid grid-cols-10 gap-1 sm:grid-cols-20" aria-hidden>{Array.from({ length: squares[i] }, (_, n) => <span key={n} className={`aspect-square ${v.name === 'none' ? 'border border-edge' : 'bg-market group-hover:bg-market-text'}`} />)}</span>
      </button>))}</div>
  )
}
