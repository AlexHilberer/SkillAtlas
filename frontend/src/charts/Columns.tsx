import { percent } from '../format'
import { t } from '../i18n'

export type Column = { key: string; label: string; jobs: number; base: number; below?: number; selected?: boolean; hint?: string; onClick?: () => void }

/** Upright bars. `below` lifts a column onto the ones before it, so that the columns add up like steps. */
export function Columns({ columns, total, baseTotal, choosing, label }: { columns: Column[]; total: number; baseTotal: number; choosing: boolean; label: string }) {
  const part = (c: Column) => c.jobs / (total || 1), before = (c: Column) => c.base / (baseTotal || 1), lift = (c: Column) => (c.below ?? 0) / (total || 1)
  const most = Math.max(...columns.flatMap(c => [part(c) + lift(c), c.below === undefined ? before(c) : 0]), .01)
  const compared = columns.some(c => c.below === undefined && Math.abs(part(c) - before(c)) > .004)
  return (
    <div role="group" aria-label={label} className="flex gap-1 sm:gap-2">{columns.map(c => {
      const text = t('{label}: {n} of {total} jobs', { label: c.label, n: c.jobs, total }) + (compared ? `. ${t('Without the selection: {share}', { share: percent(c.base, baseTotal) })}` : '')
      return (
        <button key={c.key} disabled={!c.onClick} aria-pressed={!!c.selected} aria-label={text} title={text} onClick={c.onClick}
                className={`group flex min-w-0 flex-1 flex-col justify-start border-b-2 pb-2 transition-opacity enabled:hover:opacity-100 ${c.selected ? 'border-ink' : 'border-transparent'} ${choosing && !c.selected ? 'opacity-45' : ''}`}>
          <span className="relative block h-44 w-full">
            {compared && c.below === undefined && <span className="absolute inset-x-0 bottom-0 border border-edge transition-[height] duration-500" style={{ height: `${88 * before(c) / most}%` }} />}
            {!!c.below && <span className="absolute inset-x-0 bottom-0 bg-market-dim/60 transition-[height] duration-500" style={{ height: `${88 * lift(c) / most}%` }} />}
            <span className="absolute inset-x-0 bg-market transition-all duration-500 group-enabled:group-hover:bg-market-text" style={{ bottom: `${88 * lift(c) / most}%`, height: `max(${c.jobs ? 2 : 0}px, ${88 * part(c) / most}%)` }} />
            {(c.jobs > 0 || c.base > 0) && <span className={`num absolute inset-x-0 whitespace-nowrap text-center transition-[bottom] duration-500 ${columns.length > 8 ? 'text-[9px] tracking-tighter sm:text-xs sm:tracking-normal' : 'text-xs'}`} style={{ bottom: `calc(${88 * Math.max(part(c) + lift(c), compared && c.below === undefined ? before(c) : 0) / most}% + 3px)` }}>{percent(c.jobs + (c.below ?? 0), total)}</span>}
          </span>
          <span className="mt-2 block w-full border-t border-line pt-1.5 text-center text-[11px] leading-tight text-muted [overflow-wrap:anywhere] sm:text-xs">{c.label}</span>
          {c.hint && <span className="block w-full text-center text-[11px] leading-tight text-faint">{c.hint}</span>}
        </button>)
    })}</div>
  )
}
