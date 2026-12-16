import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from '@tanstack/react-router'
import { api, type JobDetail } from '../api'
import { Icon } from '../components/Icon'
import { PostingText } from '../components/PostingText'
import { Card, ErrorText, LanguageList, Loaded, Page, QualificationBadge } from '../components/ui'
import { day, EDUCATION, EMPLOYMENT, facts, gapText, LANGUAGES, plural, SITES } from '../format'

export function JobPage() {
  const { id } = useParams({ from: '/jobs/$id' })
  const query = useQuery({ queryKey: ['job', id], queryFn: () => api.job(Number(id)) })
  return <Loaded query={query}>{j => <Content j={j} />}</Loaded>
}

function Content({ j }: { j: JobDetail }) {
  const qc = useQueryClient()
  const add = useMutation({ mutationFn: (name: string) => api.addSkill(name, 'technical'), onSuccess: () => qc.invalidateQueries() })
  const split = useMutation({ mutationFn: api.split, onSuccess: () => qc.invalidateQueries() })
  const experience = j.years_min ? `${j.years_min}${j.years_max ? `–${j.years_max}` : '+'} years` : 'Not stated'
  const contract = [j.employment_type, j.workload].filter(Boolean).map(v => EMPLOYMENT[v!] ?? v).join(', ') || 'Not stated'
  return (
    <Page title={j.title} sub={<>{j.company_id ? <Link to="/companies/$id" params={{ id: String(j.company_id) }} className="link">{j.company}</Link> : 'Company not named'} · {facts(j)}</>}
          actions={<div className="flex flex-wrap gap-2">{j.sources.map(s => (
            <a key={s.id} href={s.url} target="_blank" rel="noreferrer" className="btn">Open on {SITES[s.site] ?? s.site}<Icon name="external" className="size-3.5" /></a>))}</div>}>
      <div className="grid items-start gap-4 lg:grid-cols-[1fr_22rem]">
        <Card title="Posting" className="order-2 lg:order-1">
          {j.text ? <PostingText text={j.text} /> : <p className="text-sm text-muted">The text was deleted after the retention period. The signals on this page are kept, and the original may still be online.</p>}
        </Card>
        <div className="order-1 grid gap-4 lg:order-2">
          <Card title="How you fit">
            <div className="flex items-center gap-2"><QualificationBadge value={j.qualification} />{j.score !== null && <span className="text-sm text-muted">{j.score} / 100</span>}</div>
            {!!j.gaps?.length && <p className="mt-2 text-sm text-warn">Not met: {j.gaps.map(gapText).join(', ')}</p>}
            {(['required', 'unspecified', 'preferred'] as const).map(level => {
              const skills = j.skills.filter(s => s.importance === level)
              return !!skills.length && (
                <div key={level} className="mt-3"><h3 className="sub mb-1.5">{{ required: 'Required', unspecified: 'Mentioned', preferred: 'Optional' }[level]}</h3>
                  <ul className="flex flex-wrap gap-1.5">{skills.map(s => (
                    <li key={s.id}>{s.known ? <span className="chip" title="In your profile"><Icon name="check" className="size-3 text-good" />{s.name}</span>
                      : <button className="chip text-muted hover:border-faint" title="Add to my profile" disabled={add.isPending} onClick={() => add.mutate(s.name)}><Icon name="plus" className="size-3" />{s.name}</button>}</li>))}</ul></div>)
            })}
            <p className="sub mt-3">Select a skill to add it to your profile.</p><ErrorText error={add.error} />
          </Card>
          <Card title="Conditions">
            <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1.5 text-sm">
              <dt className="text-muted">Languages</dt><dd><LanguageList languages={j.languages} /></dd>
              <dt className="text-muted">Written in</dt><dd>{j.ad_language ? LANGUAGES[j.ad_language] : 'Unknown'}</dd>
              <dt className="text-muted">Experience</dt><dd>{experience}</dd>
              <dt className="text-muted">Degree</dt><dd>{j.education ? `${EDUCATION[j.education]} or higher` : 'Not stated'}</dd>
              <dt className="text-muted">Contract</dt><dd>{contract}</dd>
              <dt className="text-muted">Last seen</dt><dd>{day(j.last_seen)}</dd>
            </dl>
          </Card>
          {!!j.responsibilities.length && <Card title="Tasks"><ul className="flex flex-wrap gap-1.5">{j.responsibilities.map(r => <li key={r} className="chip">{r}</li>)}</ul></Card>}
          {j.sources.length > 1 && (
            <Card title={`Found as ${plural(j.sources.length, 'ad')}`} sub="Counted as one job. Separate an ad if it is a different job.">
              <ul className="space-y-2 text-sm">{j.sources.map(s => (
                <li key={s.id} className="flex items-center justify-between gap-2"><span>{SITES[s.site] ?? s.site}, {day(s.first_seen)}</span>
                  {s.splittable && <button className="btn-light" disabled={split.isPending} onClick={() => split.mutate(s.id)}>Separate</button>}</li>))}</ul>
              <ErrorText error={split.error} />
            </Card>)}
        </div>
      </div>
    </Page>
  )
}
