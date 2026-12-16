import type { ReactNode } from 'react'
import { percent } from '../format'
import { Icon } from './Icon'

export type Bar = { key: string | number; name: string; jobs: number; required?: number; known?: boolean; onClick?: () => void }

/** Ranked bars: share of all jobs, the bright part is required. A check marks what is in my profile. */
export function Bars({ bars, total, ranks = false, empty = 'None found in these jobs.' }: { bars: Bar[]; total: number; ranks?: boolean; empty?: ReactNode }) {
  const most = Math.max(...bars.map(b => b.jobs), 1)
  if (!bars.length) return <p className="py-6 text-sm text-muted">{empty}</p>
  return (
    <ol className="space-y-1">
      {bars.map((b, i) => {
        const required = b.required ?? b.jobs
        const text = `${b.name}: ${b.jobs} of ${total} jobs${b.required === undefined ? '' : `, required in ${b.required}`}${b.known ? ', in your profile' : ''}`
        const row = (
          <>
            <span className="flex items-baseline gap-2 text-sm">
              {ranks && <span className="w-5 shrink-0 text-xs text-faint">{i + 1}</span>}
              <span className="min-w-0 truncate">{b.name}</span>
              {b.known && <Icon name="check" className="size-3.5 self-center text-you-text" />}
              <span className="ml-auto pl-2 text-muted">{percent(b.jobs, total)}</span>
            </span>
            <span className={`mt-1 flex h-1.5 gap-0.5 ${ranks ? 'ml-7' : ''}`} aria-hidden>
              <span className="flex origin-left animate-grow gap-0.5" style={{ width: `${100 * b.jobs / most}%`, animationDelay: `${i * 45}ms` }}>
                {required > 0 && <span className="rounded-r-full bg-market" style={{ flex: required }} />}
                {b.jobs > required && <span className="rounded-r-full bg-market-dim" style={{ flex: b.jobs - required }} />}
              </span>
            </span>
          </>)
        const className = `block w-full rounded-lg px-2 py-1.5 text-left ${b.jobs < 5 && total >= 20 ? 'opacity-60' : ''}`
        return (
          <li key={b.key} title={text}>
            {b.onClick ? <button className={`${className} hover:bg-surface-2`} onClick={b.onClick}>{row}</button> : <div className={className}>{row}</div>}
          </li>)
      })}
    </ol>
  )
}

export const RequiredLegend = () => (
  <p className="sub mt-3 flex flex-wrap gap-x-4 gap-y-1 px-2">
    <span><i className="mr-1.5 inline-block size-2 rounded-full bg-market" />required</span>
    <span><i className="mr-1.5 inline-block size-2 rounded-full bg-market-dim" />optional or only mentioned</span>
    <span className="inline-flex items-center gap-1"><Icon name="check" className="size-3 text-you-text" />in your profile</span>
  </p>
)

export const KnownLegend = () => (
  <p className="sub flex flex-wrap gap-x-4">
    <span><i className="mr-1.5 inline-block size-2.5 rounded-full bg-you" />in your profile</span>
    <span><i className="mr-1.5 inline-block size-2.5 rounded-full bg-market" />not in your profile</span>
  </p>
)
