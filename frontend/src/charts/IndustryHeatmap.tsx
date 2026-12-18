import type { DeepDive } from '../api'
import { industryName, percent } from '../format'
import { t } from '../i18n'
import { useSelection, type Pick } from '../pages/deepdive/selection'
import { useMedia } from '../useMedia'

const ROWS = 9, COLUMNS = 8, COLUMNS_PHONE = 3, BRIGHTEST = .6

/** Share of an industry's jobs that name a platform. A cell selects both, the headings select one. */
export function IndustryHeatmap({ d }: { d: DeepDive }) {
  const s = useSelection()
  const wide = useMedia('(min-width: 768px)')
  const platforms = d.skills.filter(k => k.category === 'platform').sort((a, b) => b.base - a.base).slice(0, ROWS)
  const industries = d.industries.items.filter(i => i.name !== 'none').slice(0, wide ? COLUMNS : COLUMNS_PHONE)
  const most = Math.max(1, ...platforms.map(k => k.jobs))
  const jobs = new Map(d.platform_industry.map(c => [`${c.platform}|${c.industry}`, c.jobs]))
  const platform = (k: typeof platforms[number]): Pick => ({ dim: 'skills', value: k.id, label: k.name })
  const industry = (name: string): Pick => ({ dim: 'industries', value: name, label: industryName(name) })
  const heading = (p: Pick) => `font-mono text-[11px] leading-tight hover:text-ink ${s.has(p.dim, p.value) ? 'font-semibold text-ink underline underline-offset-4' : 'text-muted'}`
  return (
    <div role="group" aria-label={t('Share of jobs per industry that name a platform')} className="grid gap-[3px]" style={{ gridTemplateColumns: `minmax(5.5rem, 1.5fr) ${wide ? 'minmax(5.5rem, 1.2fr)' : 'minmax(3rem, .8fr)'} repeat(${industries.length}, minmax(0, 1fr))` }}>
      <span />
      <span className="flex flex-col justify-end pb-2 font-mono text-[11px] leading-tight text-muted">{t('All')}<span className="text-faint">{d.total}</span></span>
      {industries.map(i => <button key={i.name} aria-pressed={s.has('industries', i.name)} className={`${heading(industry(i.name))} flex min-w-0 flex-col justify-end pb-2 text-center [overflow-wrap:anywhere]`} onClick={() => s.toggle(industry(i.name))}>{industryName(i.name)}<span className="text-faint">{i.jobs}</span></button>)}
      {platforms.flatMap(p => [
        <button key={p.id} aria-pressed={s.has('skills', p.id)} className={`${heading(platform(p))} truncate pr-2 text-right`} onClick={() => s.toggle(platform(p))}>{p.name}</button>,
        <button key={`${p.id}all`} aria-pressed={s.has('skills', p.id)} onClick={() => s.toggle(platform(p))} className="flex h-9 min-w-0 items-center gap-2 pr-2 hover:bg-surface-2"
                aria-label={t('{skill}: {n} of {total} jobs', { skill: p.name, n: p.jobs, total: d.total })} title={t('{skill}: {n} of {total} jobs', { skill: p.name, n: p.jobs, total: d.total })}>
          <i className="h-2 shrink-0 bg-market" style={{ width: `${Math.max(2, 48 * p.jobs / most)}%` }} />
          <span className="num truncate text-[11px] text-ink">{wide ? `${p.jobs} · ${percent(p.jobs, d.total)}` : p.jobs}</span>
        </button>,
        ...industries.map(i => {
          const n = jobs.get(`${p.id}|${i.name}`) ?? 0, share = i.jobs ? n / i.jobs : 0
          const selected = s.has('skills', p.id) && s.has('industries', i.name)
          return (
            <button key={`${p.id}${i.name}`} disabled={!n && !selected} aria-pressed={selected} aria-label={t('{skill} in {industry}: {n} of {total} jobs', { skill: p.name, industry: industryName(i.name), n, total: i.jobs })} title={t('{skill} in {industry}\n{n} of {total} jobs', { skill: p.name, industry: industryName(i.name), n, total: i.jobs })} onClick={() => s.toggle(platform(p), industry(i.name))}
                    className={`num h-9 text-[11px] transition-colors duration-500 ${selected ? 'outline-2 outline-ink' : 'enabled:hover:outline enabled:hover:outline-faint'} ${share > .4 ? 'text-page' : 'text-ink'}`}
                    style={{ background: `color-mix(in oklab, var(--color-market-text) ${Math.round(100 * Math.min(1, share / BRIGHTEST))}%, var(--color-empty))` }}>{n > 0 && percent(n, i.jobs)}</button>)
        })])}
    </div>
  )
}
