import type { ReactNode } from 'react'
import type { ChartValue, DeepDive } from '../../api'
import { Columns, type Column } from '../../charts/Columns'
import { LanguageSets } from '../../charts/LanguageSets'
import { Waffle } from '../../charts/Waffle'
import { Card } from '../../components/ui'
import { cssShare, EDUCATION, percent, SENIORITY, WORKING } from '../../format'
import { t } from '../../i18n'
import { useSelection, type Dimension } from './selection'

const LAST_YEAR = 15
type Chart = { total: number; items: ChartValue[] }

export function ConditionsTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  const find = (chart: Chart, name: string) => chart.items.find(i => i.name === name) ?? { name, jobs: 0, base: 0 }
  const column = (dim: Dimension, v: ChartValue, label: string, tag = label): Column => ({
    key: v.name, label, jobs: v.jobs, base: v.base, selected: s.has(dim, v.name), onClick: v.base || s.has(dim, v.name) ? () => s.toggle({ dim, value: v.name, label: tag }) : undefined })
  const levels = Object.keys(SENIORITY).map(k => column('levels', find(d.levels, k), SENIORITY[k]))
  const most = Math.max(LAST_YEAR, ...d.years.items.map(i => Number(i.name) || 0))
  const years = Array.from({ length: most + 1 }, (_, n) => column('years', find(d.years, String(n)), String(n), t('{n}+ years', { n }))).filter((c, n) => n || c.base)
  let below = 0
  const degrees = Object.keys(EDUCATION).map(k => { const c = { ...column('education', find(d.education, k), EDUCATION[k]), below }; below += c.jobs; return c })
  const work = ['onsite', 'hybrid', 'remote', 'none'].map(k => find(d.work, k))
  const upTo = (n: number) => percent(degrees.slice(0, n).reduce((sum, c) => sum + c.jobs, 0), d.education.total)
  return (
    <>
      <Card title={t('Required languages')} sub={t('The most common combinations a job requires. The language of an ad counts as required at B2.')} className="lg:col-span-6" onBlank={() => s.clear('language_sets')}><LanguageSets d={d} /></Card>
      <Question dim="levels" title={t('Level')} sub={t('Share of jobs per level')} chart={d.levels}><Columns columns={levels} total={d.levels.total} baseTotal={d.base_total} choosing={s.uses('levels')} label={t('Level')} /></Question>
      <Question dim="years" title={t('Minimum experience')} sub={t('Years of experience an ad asks for')} chart={d.years}><Columns columns={years} total={d.years.total} baseTotal={d.base_total} choosing={s.uses('years')} label={t('Years of experience')} /></Question>
      <Question dim="work" title={t('Where the work happens')} sub={t('One square is one percent of the jobs')}><Waffle items={work} total={d.work.total} name={v => v.name === 'none' ? t('Not stated') : WORKING[v.name]} isSelected={v => s.has('work', v.name)} choosing={s.uses('work')}
        onPick={v => s.toggle({ dim: 'work', value: v.name, label: v.name === 'none' ? t('Not stated') : WORKING[v.name] })} /></Question>
      <Question dim="education" title={t('Lowest accepted degree')} sub={t('The steps add up: a bachelor is enough for {bachelor} of the jobs, a master for {master}', { bachelor: upTo(2), master: upTo(3) })} chart={d.education}><Columns columns={degrees} total={d.education.total} baseTotal={d.base_total} choosing={s.uses('education')} label={t('Degree')} /></Question>
    </>
  )
}

/** A chart with a thin line for the jobs that don't answer the question. */
function Question({ dim, title, sub, chart, children }: { dim: Dimension; title: string; sub: string; chart?: Chart; children: ReactNode }) {
  const s = useSelection()
  const unset = chart?.items.find(i => i.name === 'none'), selected = s.has(dim, 'none')
  return (
    <Card title={title} sub={sub} className="lg:col-span-3" onBlank={() => s.clear(dim)}>
      {children}
      {unset && chart && <button aria-pressed={selected} onClick={() => s.toggle({ dim, value: 'none', label: t('Not stated') })} className={`mt-4 block w-full border-l-2 px-2 py-1.5 text-left text-xs text-muted hover:bg-surface-2 ${selected ? 'border-ink bg-surface-2' : 'border-transparent'}`}>
        <span className="flex justify-between"><span>{t('Not stated')}</span><span className="num">{percent(unset.jobs, chart.total)}</span></span>
        <span className="mt-1 block h-0.5 bg-line"><span className="block h-full bg-faint transition-[width] duration-500" style={{ width: cssShare(unset.jobs, chart.total) }} /></span></button>}
    </Card>
  )
}
