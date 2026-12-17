import type { Category, DeepDive } from '../api'
import { Bars, RequiredLegend } from '../components/Bars'
import { CATEGORIES, JOB_TYPES } from '../format'
import { t } from '../i18n'
import { useSelection } from '../pages/deepdive/selection'

const AREAS: Category[] = ['platform', 'database', 'pipeline', 'language', 'devops', 'ai', 'bi', 'other']
const PER_AREA = 6
const isTool = (k: DeepDive['skills'][number]) => k.kind === 'tool' || k.category === 'language'

/** The most requested tools of every area. Concepts such as "DevOps" are left out, because nobody can install them. */
export function ToolBlocks({ d }: { d: DeepDive }) {
  const s = useSelection()
  const tools = d.skills.filter(isTool)
  const highest = Math.max(...tools.map(k => Math.max(k.jobs / (d.total || 1), k.base / (d.base_total || 1))), .01)
  return (
    <>
      <div className="mb-6 flex flex-wrap gap-2" role="group" aria-label={t('Job type')}>{d.job_types.items.map(type => {
        const selected = s.has('job_types', type.name), label = JOB_TYPES[type.name] ?? type.name
        return <button key={type.name} aria-pressed={selected} className={`chip !px-3 !py-1.5 hover:border-faint ${selected ? '!border-ink bg-line' : s.uses('job_types') ? 'opacity-60' : ''}`} onClick={() => s.toggle({ dim: 'job_types', value: type.name, label })}>{label}<span className="num text-muted">{type.jobs}</span></button>
      })}</div>
      <div className="grid gap-x-8 gap-y-7 sm:grid-cols-2 xl:grid-cols-4">{AREAS.map(area => {
        const own = tools.filter(k => k.category === area && (k.jobs || s.has('skills', k.id))).toSorted((a, b) => b.jobs - a.jobs || b.base - a.base).slice(0, PER_AREA)
        return (
          <section key={area}>
            <h3 className="mb-2 px-2 text-sm font-medium">{area === 'other' ? t('Other tools') : CATEGORIES[area]}</h3>
            <Bars total={d.total} baseTotal={d.base_total} highest={highest} empty={t('None in these jobs.')}
                  bars={own.map(k => ({ key: k.id, name: k.name, jobs: k.jobs, base: k.base, required: k.required, known: k.known, selected: s.has('skills', k.id), onClick: () => s.toggle({ dim: 'skills', value: k.id, label: k.name }) }))} />
          </section>)
      })}</div>
      <RequiredLegend />
    </>
  )
}
