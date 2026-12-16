import type { ReactNode } from 'react'
import { percent } from '../format'

export type Bar = { key: string | number; name: ReactNode; jobs: number; required?: number; detail?: string; onClick?: () => void; active?: boolean }

/** Ranked horizontal bars: share of all jobs. With `required`, the bar is split in two steps of one hue. */
export function Bars({ bars, total, minimum = 5 }: { bars: Bar[]; total: number; minimum?: number }) {
  const max = Math.max(...bars.map(b => b.jobs), 1)
  return (
    <ul className="space-y-0.5">
      {bars.map(b => {
        const required = b.required ?? b.jobs
        const title = b.detail ?? `${b.jobs} of ${total} jobs${b.required === undefined ? '' : `, required in ${b.required}`}`
        const row = (
          <>
            <span className="w-40 shrink-0 truncate text-left md:w-48">{b.name}</span>
            <span className="flex h-3 min-w-0 flex-1 gap-0.5" aria-hidden>
              {required > 0 && <span className={`bg-accent ${required === b.jobs ? 'rounded-r' : ''}`} style={{ width: `${88 * required / max}%` }} />}
              {b.jobs > required && <span className="rounded-r bg-accent-dim" style={{ width: `${88 * (b.jobs - required) / max}%` }} />}
              <span className="-mt-0.5 pl-1.5 text-xs leading-4 text-muted">{percent(b.jobs, total)}</span>
            </span>
          </>)
        const className = `flex w-full items-center gap-3 rounded-md px-2 py-1 text-sm ${b.jobs < minimum ? 'opacity-55' : ''} ${b.active ? 'bg-surface-2' : ''}`
        return (
          <li key={b.key} title={title}>
            {b.onClick ? <button className={`${className} hover:bg-surface-2`} onClick={b.onClick} aria-pressed={b.active}>{row}</button>
              : <div className={className}>{row}</div>}
            <span className="sr-only">{title}</span>
          </li>)
      })}
    </ul>
  )
}

export const RequiredLegend = () => (
  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
    <span className="inline-flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-accent" />required</span>
    <span className="inline-flex items-center gap-1.5"><i className="size-2.5 rounded-sm bg-accent-dim" />optional or only mentioned</span>
    <span>faded: fewer than 5 jobs</span>
  </div>
)
