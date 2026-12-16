import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type JobDetail } from '../api'
import { day, EDUCATION, EMPLOYMENT, facts, gapText, industryName, LANGUAGES, plural, safeUrl, siteName, STATUS } from '../format'
import { Drawer } from './Drawer'
import { Icon } from './Icon'
import { PostingText } from './PostingText'
import { ScoreRing } from './ScoreRing'
import { ErrorText, LanguageList, Loaded, QualificationBadge } from './ui'

export function JobPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const query = useQuery({ queryKey: ['job', id], queryFn: () => api.job(id) })
  return <Drawer label="Job details" onClose={onClose}><Loaded query={query}>{j => <Content j={j} />}</Loaded></Drawer>
}

function Content({ j }: { j: JobDetail }) {
  const qc = useQueryClient()
  const status = useMutation({ mutationFn: (action: 'retire' | 'reopen') => api.setStatus(j.id, action),
    onSuccess: d => { qc.setQueryData(['job', j.id], d); void qc.invalidateQueries({ predicate: q => q.queryKey[0] !== 'job' }) } })
  const add = useMutation({ mutationFn: (name: string) => api.addSkill(name, 'technical'), onSuccess: () => qc.invalidateQueries() })
  const split = useMutation({ mutationFn: api.split, onSuccess: () => qc.invalidateQueries() })
  const conditions: [string, string][] = [
    ['Experience', j.years_min ? `${j.years_min}${j.years_max ? `–${j.years_max}` : '+'} years` : 'Not stated'],
    ['Degree', j.education ? `${EDUCATION[j.education]} or higher` : 'Not stated'],
    ['Contract', [j.employment_type, j.workload].filter(Boolean).map(v => EMPLOYMENT[v!] ?? v).join(', ') || 'Not stated'],
    ['Written in', j.ad_language ? LANGUAGES[j.ad_language] ?? j.ad_language : 'Unknown'],
    ['Last seen online', day(j.last_seen)],
  ]
  return (
    <article>
      <header className="pr-10">
        <p className="text-sm text-muted">{j.company ?? 'Company not named'} · {industryName(j.industry)}</p>
        <h2 className="mt-1 font-display text-3xl leading-tight md:text-4xl">{j.title}</h2>
        <p className="mt-2 text-sm">{facts(j)}</p>
        <p className="mt-1 text-sm text-muted">Posted {day(j.posted_on)} · <span title={STATUS[j.status].hint} className={j.status === 'open' ? 'text-you-text' : 'text-bad'}>{STATUS[j.status].label}</span></p>
      </header>
      <div className="mt-5 flex flex-wrap gap-2">
        {j.sources.map((s, i) => <a key={s.id} href={safeUrl(s.url)} target="_blank" rel="noreferrer" className={j.status === 'open' ? 'btn' : 'btn-light'}>Open on {siteName(s.site)}{j.sources.filter(o => o.site === s.site).length > 1 && `, ad ${j.sources.slice(0, i + 1).filter(o => o.site === s.site).length}`}<Icon name="external" className="size-3.5" /></a>)}
        {j.status === 'open'
          ? <button className="btn-light" disabled={status.isPending} title="Removes the job from your recommendations. It stays in the statistics." onClick={() => status.mutate('retire')}><Icon name="retire" className="size-3.5" />Retire: no longer online</button>
          : <button className="btn-light" disabled={status.isPending} onClick={() => status.mutate('reopen')}><Icon name="undo" className="size-3.5" />{j.status === 'retired' ? 'Undo retire' : 'Still online'}</button>}
      </div>
      <ErrorText error={status.error} />

      <section className="card mt-6">
        <div className="flex items-center gap-4"><ScoreRing score={j.score} /><div><QualificationBadge value={j.qualification} />
          {j.gaps?.length ? <p className="mt-1.5 text-sm text-market-text">Not met: {j.gaps.map(gapText).join(', ')}</p> : <p className="mt-1.5 text-sm text-muted">Languages, experience and degree fit.</p>}</div></div>
        {(['required', 'unspecified', 'preferred'] as const).map(level => {
          const skills = j.skills.filter(s => s.importance === level).sort((a, b) => Number(b.known) - Number(a.known))
          return !!skills.length && (
            <div key={level} className="mt-4"><h3 className="sub mb-2">{{ required: 'Required', unspecified: 'Mentioned', preferred: 'Optional' }[level]}</h3>
              <ul className="flex flex-wrap gap-1.5">{skills.map(s => (
                <li key={s.id}>{s.known ? <span className="chip !border-you/60 text-you-text"><Icon name="check" className="size-3" />{s.name}</span>
                  : <button className="chip text-muted hover:border-faint hover:text-ink" title="Add to my profile" disabled={add.isPending} onClick={() => add.mutate(s.name)}><Icon name="plus" className="size-3" />{s.name}</button>}</li>))}</ul></div>)
        })}
        <p className="sub mt-4">You have one of the missing skills? Select it to add it to your profile.</p><ErrorText error={add.error} />
      </section>

      <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 text-sm sm:grid-cols-3"><div><dt className="sub">Languages</dt><dd className="mt-0.5"><LanguageList languages={j.languages} /></dd></div>{conditions.map(([k, v]) => <div key={k}><dt className="sub">{k}</dt><dd className="mt-0.5">{v}</dd></div>)}</dl>
      {!!j.responsibilities.length && <div className="mt-5"><h3 className="sub mb-2">Typical tasks</h3><ul className="flex flex-wrap gap-1.5">{j.responsibilities.map(r => <li key={r} className="chip">{r}</li>)}</ul></div>}

      <section className="mt-8 border-t border-line pt-6"><h3 className="title mb-3">Full description</h3>
        {j.text ? <PostingText text={j.text} /> : <p className="text-sm text-muted">No description is stored. LinkedIn sometimes blocks it. Use the link to the original ad.</p>}</section>

      {j.sources.length > 1 && (
        <section className="mt-8 border-t border-line pt-6"><h3 className="title">Found as {plural(j.sources.length, 'ad')}</h3><p className="sub mt-1">Counted as one job. Separate an ad if it is a different job.</p>
          <ul className="mt-3 space-y-2 text-sm">{j.sources.map(s => (
            <li key={s.id} className="flex items-center justify-between gap-2"><span>{siteName(s.site)}, first seen {day(s.first_seen)}</span>
              {s.splittable && <button className="btn-light" disabled={split.isPending} onClick={() => split.mutate(s.id)}>Separate</button>}</li>))}</ul><ErrorText error={split.error} />
        </section>)}
    </article>
  )
}
