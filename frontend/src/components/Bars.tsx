import type { ReactNode } from 'react'
import { percent } from '../format'
import { t } from '../i18n'
import { Icon } from './Icon'

export type Bar = { key: string | number; name: string; jobs: number; base?: number; required?: number; known?: boolean; selected?: boolean; mark?: ReactNode; onClick?: () => void }

/** Bars with the share of all jobs, the bright part is required. `highest` is the share that fills the width. With `baseTotal`, an outline shows the share before the selection. */
export function Bars({ bars, total, baseTotal, highest, ranks = false, empty = t('None found in these jobs.') }: { bars: Bar[]; total: number; baseTotal?: number; highest?: number; ranks?: boolean; empty?: ReactNode }) {
  if (!bars.length) return <p className="py-6 text-sm text-muted">{empty}</p>
  const share = (b: Bar) => b.jobs / (total || 1), before = (b: Bar) => baseTotal ? (b.base ?? b.jobs) / baseTotal : share(b)
  const most = highest ?? Math.max(...bars.flatMap(b => [share(b), before(b)]), .01)
  const choosing = bars.some(b => b.selected)
  const compared = baseTotal !== undefined && bars.some(b => Math.abs(share(b) - before(b)) > .004)
  return (
    <ol className="space-y-1">
      {bars.map((b, i) => {
        const required = Math.min(b.required ?? b.jobs, b.jobs), unset = b.key === 'none'
        const text = t('{name}: {jobs} of {total} jobs', { name: b.name, jobs: b.jobs, total }) + (b.required === undefined ? '' : t(', required in {n}', { n: required })) + (b.known ? t(', in your profile') : '') + (compared ? t('. Without the selection: {share}', { share: percent(b.base ?? 0, baseTotal!) }) : '')
        const row = (
          <>
            <span className="flex items-baseline gap-2 text-sm">
              {ranks && <span className="w-5 shrink-0 text-xs text-faint">{i + 1}</span>}
              {b.mark}<span className={`min-w-0 truncate ${unset ? 'text-muted' : ''}`}>{b.name}</span>
              {b.known && <Icon name="check" className="size-3.5 self-center text-you-text" />}
              <span className="num ml-auto pl-2 text-xs text-muted">{compared && <span className="mr-2 text-faint">{percent(b.base ?? 0, baseTotal!)} →</span>}<span className={b.selected ? 'text-ink' : ''}>{percent(b.jobs, total)}</span></span>
            </span>
            <span className={`relative mt-1 flex h-2 ${ranks ? 'ml-7' : ''}`} aria-hidden>
              {compared && <span className="absolute inset-y-0 left-0 border border-edge transition-[width] duration-500" style={{ width: `${100 * before(b) / most}%` }} />}
              <span className="flex origin-left animate-grow gap-0.5 transition-[width] duration-500" style={{ width: `${100 * share(b) / most}%`, animationDelay: `${i * 35}ms` }}>
                {required > 0 && <span className={unset ? 'bg-faint' : 'bg-market'} style={{ flex: required }} />}
                {b.jobs > required && <span className="bg-market-dim" style={{ flex: b.jobs - required }} />}
              </span>
            </span>
          </>)
        const className = `block w-full border-l-2 px-2 py-1.5 text-left transition-opacity ${b.selected ? 'border-ink bg-surface-2' : 'border-transparent'} ${choosing && !b.selected ? 'opacity-45 hover:opacity-100' : ''}`
        return (
          <li key={b.key} title={text}>
            {b.onClick ? <button className={`${className} hover:bg-surface-2`} aria-pressed={baseTotal === undefined ? undefined : !!b.selected} onClick={b.onClick}>{row}</button> : <div className={className}>{row}</div>}
          </li>)
      })}
    </ol>
  )
}

export const RequiredLegend = () => (
  <p className="sub mt-3 flex flex-wrap gap-x-4 gap-y-1 px-2">
    <span><i className="mr-1.5 inline-block size-2 bg-market" />{t('required')}</span>
    <span><i className="mr-1.5 inline-block size-2 bg-market-dim" />{t('optional or only mentioned')}</span>
    <span className="inline-flex items-center gap-1"><Icon name="check" className="size-3 text-you-text" />{t('in your profile')}</span>
  </p>
)

export const KnownLegend = () => (
  <p className="sub flex flex-wrap gap-x-4">
    <span><i className="mr-1.5 inline-block size-2.5 bg-you" />{t('in your profile')}</span>
    <span><i className="mr-1.5 inline-block size-2.5 bg-market" />{t('not in your profile')}</span>
  </p>
)
