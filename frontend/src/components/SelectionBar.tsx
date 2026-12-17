import type { JobQuery } from '../api'
import { plural } from '../format'
import { t } from '../i18n'
import { onlyFilters, useChange } from '../navigation'
import { useSelection, type Dimension } from '../pages/deepdive/selection'
import { Icon } from './Icon'

const NAMES: Partial<Record<Dimension, string>> = { fit: t('Fit'), levels: t('Level'), years: t('Experience'), work: t('Work'), education: t('Degree'), language_sets: t('Needs'), job_types: t('Type') }

const MOST_TAGS = 4

/** Shows what is selected in the charts and how many jobs are left. */
export function SelectionBar({ jobs, of, filter }: { jobs: number; of: number; filter: JobQuery }) {
  const s = useSelection()
  const change = useChange()
  const values = (dim: Dimension) => s.picks.filter(p => p.dim === dim).map(p => p.value)
  // Only what the filter bar can express with the same meaning. Several skills mean "all" here and "any" there.
  const movable: [Dimension, JobQuery][] = []
  const skills = values('skills') as number[], levels = values('levels') as string[], work = values('work') as string[]
  if (skills.length === 1 && !filter.skills) movable.push(['skills', { skills }])
  if (s.uses('industries')) movable.push(['industries', { industries: values('industries') as string[] }])
  if (s.uses('cities')) movable.push(['cities', { cities: values('cities') as number[] }])
  if (levels.length === 1 && levels[0] !== 'none') movable.push(['levels', { seniority: levels[0] }])
  if (work.length === 1 && work[0] !== 'none') movable.push(['work', { working_model: work[0] }])
  const keep = () => { change(onlyFilters(Object.assign({}, ...movable.map(m => m[1])))); movable.forEach(m => s.clear(m[0])) }
  const many = [...new Set(s.picks.map(p => p.dim))].filter(dim => values(dim).length > MOST_TAGS)
  return (
    <div role="status" className={`sticky top-[var(--top,57px)] z-20 -mx-4 flex min-h-11 flex-wrap items-center gap-x-3 gap-y-2 border-b border-line bg-page/95 px-4 py-2 text-xs backdrop-blur md:mx-0 md:px-0 ${s.isEmpty ? 'text-muted' : ''}`}>
      <span className="num text-sm">{s.isEmpty ? plural(of, 'job') : <><span className="text-lg">{jobs}</span><span className="text-muted">{t(' of {jobs}', { jobs: plural(of, 'job') })}</span></>}</span>
      {s.isEmpty ? <span className="hidden sm:inline">{t('Click anything in the charts to see only those jobs. Combine as many as you like, on every tab.')}</span> : <>
        {s.picks.filter(p => !many.includes(p.dim)).map(p => <button key={`${p.dim}${p.value}`} className="chip !border-ink font-mono hover:bg-line" aria-label={t('Remove {name} from the selection', { name: p.label })} onClick={() => s.toggle(p)}>
          {NAMES[p.dim] && <span className="text-muted">{NAMES[p.dim]}</span>}{p.label}<Icon name="close" className="size-3" /></button>)}
        {many.map(dim => <button key={dim} className="chip !border-ink font-mono hover:bg-line" aria-label={t('Remove {name} from the selection', { name: NAMES[dim] ?? dim })} onClick={() => s.clear(dim)}>
          <span className="text-muted">{NAMES[dim] ?? dim[0].toUpperCase() + dim.slice(1)}</span>{t('{n} selected', { n: values(dim).length })}<Icon name="close" className="size-3" /></button>)}
        {s.period && <button className="chip !border-ink font-mono hover:bg-line" aria-label={t('Remove {name} from the selection', { name: s.period.label })} onClick={() => s.setPeriod(undefined)}>{s.period.label}<Icon name="close" className="size-3" /></button>}
        <span className="ml-auto flex gap-4 font-mono">{movable.length > 0 && <button className="link" title={t('Moves it to the filters at the top, which are remembered')} onClick={keep}>{t('Keep as filter')}</button>}
          <button className="link" title="Esc" onClick={s.clearAll}>{t('Clear')}</button></span></>}
      {!s.isEmpty && jobs < 20 && <span className="w-full text-muted">{jobs ? t('A small sample, so read shares with care.') : t('No job fits this combination. Remove one part of it or choose a longer period.')}</span>}
    </div>
  )
}
