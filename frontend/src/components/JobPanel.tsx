import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, type JobDetail } from '../api'
import { day, EDUCATION, EMPLOYMENT, facts, gapText, industryName, LANGUAGES, plural, SENIORITY, siteName } from '../format'
import { t } from '../i18n'
import { Drawer } from './Drawer'
import { Icon } from './Icon'
import { PostingText } from './PostingText'
import { Score } from './Score'
import { SourceLinks } from './SourceLinks'
import { ErrorText, LanguageList, Loaded, QualificationBadge, Select } from './ui'

const LEVEL_SOURCE: Record<string, string> = { title: t('in the title'), years: t('from the years of experience'), text: t('in the text'), llm: t('by the language model') }

export function JobPanel({ id, onClose }: { id: number; onClose: () => void }) {
  const query = useQuery({ queryKey: ['job', id], queryFn: () => api.job(id) })
  return <Drawer label={t('Job details')} onClose={onClose}><Loaded query={query}>{j => <Content j={j} />}</Loaded></Drawer>
}

function Content({ j }: { j: JobDetail }) {
  const qc = useQueryClient()
  const status = useMutation({ mutationFn: (action: 'retire' | 'reopen' | 'dismiss' | 'undismiss') => api.setStatus(j.id, action),
    onSuccess: d => { qc.setQueryData(['job', j.id], d); void qc.invalidateQueries({ predicate: q => q.queryKey[0] !== 'job' }) } })
  const known = (name: string, value: boolean) => qc.setQueryData<JobDetail>(['job', j.id], d => d && { ...d, skills: d.skills.map(s => s.name === name ? { ...s, known: value } : s) })
  // The chip turns green at once; scores and charts reload once, after the last of several quick adds.
  const add = useMutation({
    mutationKey: ['add-skill'],
    mutationFn: (name: string) => api.addSkill(name, 'technical'),
    onMutate: name => { void qc.cancelQueries({ queryKey: ['job', j.id] }); known(name, true) },
    onError: (_error, name) => known(name, false),
    onSuccess: p => qc.setQueryData(['profile'], p),
    onSettled: () => { if (qc.isMutating({ mutationKey: ['add-skill'] }) === 1) void qc.invalidateQueries() },
  })
  const regrade = useMutation({ mutationFn: () => api.regrade(j.id),
    onSuccess: d => { qc.setQueryData(['job', j.id], d); void qc.invalidateQueries({ predicate: q => q.queryKey[0] !== 'job' }) } })
  const split = useMutation({ mutationFn: api.split, onSuccess: () => qc.invalidateQueries() })
  const level = useMutation({ mutationFn: (value: string) => api.setLevel(j.id, value),
    onSuccess: d => { qc.setQueryData(['job', j.id], d); void qc.invalidateQueries({ predicate: q => q.queryKey[0] !== 'job' }) } })
  const industry = useMutation({ mutationFn: (value: string | null) => api.setIndustry(j.company_id!, value), onSuccess: () => qc.invalidateQueries() })
  const industries = useQuery({ queryKey: ['companies', '', undefined], queryFn: () => api.companies({}) }).data?.industries ?? []
  const inactive = j.status === 'retired'
  const conditions: [string, string][] = [
    [t('Experience'), j.years_min ? j.years_max ? t('{from}–{to} years', { from: j.years_min, to: j.years_max }) : t('{n}+ years', { n: j.years_min }) : t('Not stated')],
    [t('Degree'), j.education ? t('{degree} or higher', { degree: EDUCATION[j.education] }) : t('Not stated')],
    [t('Certifications'), j.certifications.join(', ') || t('Not stated')],
    [t('Contract'), [j.employment_type, j.workload].filter(Boolean).map(v => EMPLOYMENT[v!] ?? v).join(', ') || t('Not stated')],
    [t('Written in'), j.ad_language ? LANGUAGES[j.ad_language] ?? j.ad_language : t('Unknown')],
  ]
  return (
    <article>
      <header className="pr-10">
        <p className="text-sm text-muted">{j.company ?? t('Company not named')} · {industryName(j.industry)}</p>
        <h2 className="mt-1 num text-2xl leading-tight md:text-3xl">{j.title}</h2>
        <p className="mt-2 text-sm">{facts(j)}</p>
        <p className="mt-1 text-sm text-muted">{t('Posted {date}', { date: day(j.posted_on) })}{inactive && <> · <span className="text-unfit-text">{t('Inactive')}</span></>}{j.dismissed && <> · <span>{t('Not interested')}</span></>}</p>
      </header>
      <div className="mt-5 flex flex-wrap gap-2">
        <SourceLinks sources={j.sources} />
        {inactive
          ? <button className="btn-light" disabled={status.isPending} onClick={() => status.mutate('reopen')}><Icon name="undo" className="size-3.5" />{t('Undo')}</button>
          : <button className="btn-light" disabled={status.isPending} title={t('Removes the job from your recommendations. It stays in the statistics.')} onClick={() => status.mutate('retire')}><Icon name="retire" className="size-3.5" />{t('Mark as inactive')}</button>}
        {j.dismissed
          ? <button className="btn-light" disabled={status.isPending} onClick={() => status.mutate('undismiss')}><Icon name="undo" className="size-3.5" />{t('Interested again')}</button>
          : <button className="btn-light" disabled={status.isPending} title={t('Never recommended again. The job stays in the statistics and in the list.')} onClick={() => status.mutate('dismiss')}><Icon name="dismiss" className="size-3.5" />{t('Not interested')}</button>}
        <button className="btn-light" disabled={regrade.isPending} title={t('Reads the ad again: rules, then the model. Values you set stay.')} onClick={() => regrade.mutate()}>
          <Icon name="refresh" className={`size-3.5 ${regrade.isPending ? 'animate-spin' : ''}`} />{regrade.isPending ? t('Regrading…') : t('Regrade')}</button>
      </div>
      {regrade.data && <p className="sub mt-2" role="status">{regrade.data.regraded.model ? t('Regraded with the rules and the model.') : t('Model not configured: regraded with the rules only.')}</p>}
      <ErrorText error={status.error ?? regrade.error} />

      <section className="card mt-6">
        <div className="flex items-center gap-6"><Score score={j.score} size="lg" /><div><QualificationBadge value={j.qualification} />
          {j.gaps?.length ? <p className="mt-1.5 text-sm text-market-text">{t('Not met: {gaps}', { gaps: j.gaps.map(gapText).join(', ') })}</p> : <p className="mt-1.5 text-sm text-muted">{t('Languages, experience and degree fit.')}</p>}
          {j.level_fit === 'over' && <p className="mt-1 text-sm text-market-text">{t('Overqualified: the level is below your experience, so the score is lower.')}</p>}</div></div>
        {(['required', 'unspecified', 'preferred'] as const).map(level => {
          const skills = j.skills.filter(s => s.importance === level).sort((a, b) => Number(b.known) - Number(a.known))
          return !!skills.length && (
            <div key={level} className="mt-4"><h3 className="sub mb-2">{{ required: t('Required'), unspecified: t('Mentioned'), preferred: t('Optional') }[level]}</h3>
              <ul className="flex flex-wrap gap-1.5">{skills.map(s => (
                <li key={s.id}>{s.known ? <span className="chip !border-you/60 text-you-text"><Icon name="check" className="size-3" />{s.name}</span>
                  : <button className="chip text-muted hover:border-faint hover:text-ink" title={t('Add to my profile')} onClick={() => add.mutate(s.name)}><Icon name="plus" className="size-3" />{s.name}</button>}</li>))}</ul></div>)
        })}
        <p className="sub mt-4">{t('You have one of the missing skills? Select it to add it to your profile.')}</p><ErrorText error={add.error} />
      </section>

      <dl className="mt-6 grid grid-cols-2 gap-x-6 gap-y-4 text-sm sm:grid-cols-3"><div><dt className="sub">{t('Languages')}</dt><dd className="mt-0.5"><LanguageList languages={j.languages} /></dd></div>{conditions.map(([k, v]) => <div key={k}><dt className="sub">{k}</dt><dd className="mt-0.5">{v}</dd></div>)}</dl>
      <section className="mt-6 border-t border-line pt-5"><h3 className="sub mb-2">{t('Classification')}</h3>
        <div className="grid gap-3 sm:grid-cols-2">
          <Select label={t('Level')} value={j.seniority ?? undefined} all={j.seniority ? null : t('Not set')} options={Object.entries(SENIORITY)}
                  onChange={v => v && level.mutate(v)} />
          {j.company_id && <Select label={t('Industry of {company}', { company: j.company ?? '' })} value={j.industry ?? undefined} all={t('Automatic')}
                                   options={industries.map(i => [i, industryName(i)])} onChange={v => industry.mutate(v ?? null)} />}
        </div>
        <p className="sub mt-2">{j.seniority_source === 'manual' ? t('Level set by you. ') : j.seniority_source ? t('Level found {how}. ', { how: LEVEL_SOURCE[j.seniority_source] ?? j.seniority_source }) : ''}
          {t('Your choice wins over the automatic one and stays after the next run. The industry applies to all jobs of the company.')}</p>
        <ErrorText error={level.error ?? industry.error} />
      </section>
      {!!j.responsibilities.length && <div className="mt-5"><h3 className="sub mb-2">{t('Typical tasks')}</h3><ul className="flex flex-wrap gap-1.5">{j.responsibilities.map(r => <li key={r} className="chip">{r}</li>)}</ul></div>}

      <section className="mt-8 border-t border-line pt-6"><h3 className="title mb-3">{t('Full description')}</h3>
        {j.text ? <PostingText text={j.text} /> : <p className="text-sm text-muted">{t('No description is stored. LinkedIn sometimes blocks it. Use the link to the original ad.')}</p>}</section>

      {j.sources.length > 1 && (
        <section className="mt-8 border-t border-line pt-6"><h3 className="title">{t('Found as {ads}', { ads: plural(j.sources.length, 'ad') })}</h3><p className="sub mt-1">{t('Counted as one job. Separate an ad if it is a different job.')}</p>
          <ul className="mt-3 space-y-2 text-sm">{j.sources.map(s => (
            <li key={s.id} className="flex items-center justify-between gap-2"><span>{t('{site}, first seen {date}', { site: siteName(s.site), date: day(s.first_seen) })}</span>
              {s.splittable && <button className="btn-light" disabled={split.isPending} onClick={() => split.mutate(s.id)}>{t('Separate')}</button>}</li>))}</ul><ErrorText error={split.error} />
        </section>)}
    </article>
  )
}
