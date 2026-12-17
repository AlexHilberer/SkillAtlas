import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type Decision, type Duplicate, type Kind, type LevelSuggestion, type OffTopic } from '../api'
import { Card, Empty, ErrorText, Loaded } from '../components/ui'
import { KINDS, LANGUAGES, SENIORITY, plural } from '../format'
import { t } from '../i18n'
import { useChange } from '../navigation'

export function ReviewSettings() {
  const query = useQuery({ queryKey: ['review'], queryFn: api.review })
  return (
      <Loaded query={query}>{r => (
        <div className="grid gap-4">
          <Card title={t('New terms to decide')} sub={t('Accepted skills are searched in all stored postings with the next daily run')}>
            {r.pending.length ? <Terms list={r.pending} /> : <Empty>{t('Nothing to decide.')}</Empty>}
          </Card>
          <Card title={t('Possible duplicates')} sub={t('These ads are similar, but not similar enough to merge automatically')}>
            {r.duplicates.length ? <ul className="divide-y divide-line">{r.duplicates.map(d => <Pair key={`${d.posting_a}-${d.posting_b}`} d={d} />)}</ul> : <Empty>{t('No open cases.')}</Empty>}
          </Card>
          {r.off_topic_pending.length > 0 && <Card title={t('Maybe outside IT')} sub={t('The model was unsure. These jobs still count until you decide.')}>
            <ul className="divide-y divide-line">{r.off_topic_pending.map(o => <Hidden key={o.title_key} o={o} pending />)}</ul></Card>}
          {r.level_suggestions.length > 0 && <Card title={t('Level suggestions')} sub={t('The model was unsure about the level of these jobs.')}>
            <ul className="divide-y divide-line">{r.level_suggestions.map(l => <Suggestion key={l.id} l={l} />)}</ul></Card>}
          <Card title={t('Learned skills')} sub={t('Added automatically or by you. Undo removes the term and its matches.')}>
            {r.learned.length ? <Terms list={r.learned} learned /> : <Empty>{t('Nothing learned yet.')}</Empty>}
          </Card>
          <details className="card"><summary className="title">{t('Hidden as outside the field ({n})', { n: r.off_topic.length })}</summary>
            <p className="sub mt-1">{t('The model judged these job titles to be outside IT. Their jobs count nowhere.')}</p>
            {r.off_topic.length ? <ul className="mt-2 divide-y divide-line">{r.off_topic.map(o => <Hidden key={o.title_key} o={o} />)}</ul> : <Empty>{t('Nothing hidden.')}</Empty>}</details>
          <details className="card"><summary className="title">{t('Ignored terms ({n})', { n: r.noise.length })}</summary><div className="mt-3"><Terms list={r.noise} /></div></details>
        </div>)}
      </Loaded>
  )
}

function Terms({ list, learned = false }: { list: Decision[]; learned?: boolean }) {
  return (
    <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>{t('Term')}</th><th>{t('Skill name')}</th><th>{t('Type')}</th><th>{t('Jobs')}</th><th /></tr></thead>
      <tbody>{list.map(d => <Term key={d.term} d={d} learned={learned} />)}</tbody></table></div>
  )
}

function Term({ d, learned }: { d: Decision; learned: boolean }) {
  const [target, setTarget] = useState(d.target ?? d.display)
  const [kind, setKind] = useState<Kind>(d.kind ?? 'technical')
  const qc = useQueryClient()
  const done = { onSuccess: () => qc.invalidateQueries() }
  const accept = useMutation({ mutationFn: () => api.accept(d.term, { target, kind }), ...done })
  const reject = useMutation({ mutationFn: () => api.reject(d.term), ...done })
  const changed = target !== d.target || kind !== d.kind
  return (
    <tr>
      <td className="font-medium">{d.display}<span className="sub block font-normal">{d.decided_by === 'llm' ? t('model, {p}% sure', { p: Math.round(d.confidence * 100) }) : t('decided by you')}</span></td>
      <td><input aria-label={t('Skill name for {term}', { term: d.display })} className="input w-44" value={target} onChange={e => setTarget(e.target.value)} /></td>
      <td><select aria-label={t('Type of {term}', { term: d.display })} className="input" value={kind} onChange={e => setKind(e.target.value as Kind)}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
      <td>{d.postings}</td>
      <td><div className="flex justify-end gap-2">
        {(!learned || changed) && <button className="btn" disabled={accept.isPending || !target.trim()} onClick={() => accept.mutate()}>{learned ? t('Save') : t('Accept')}</button>}
        {(learned || d.status === 'pending') && <button className="btn-light" disabled={reject.isPending} onClick={() => reject.mutate()}>{learned ? t('Undo') : t('Ignore')}</button>}
      </div><ErrorText error={accept.error ?? reject.error} /></td>
    </tr>
  )
}

function Hidden({ o, pending = false }: { o: OffTopic; pending?: boolean }) {
  const qc = useQueryClient()
  const done = { onSuccess: () => qc.invalidateQueries() }
  const show = useMutation({ mutationFn: () => api.onTopic(o.title_key), ...done })
  const hide = useMutation({ mutationFn: () => api.hideTitle(o.title_key), ...done })
  const by = o.decided_by === 'rule' ? t('by rule') : o.decided_by === 'manual' ? t('decided by you') : t('model, {p}% sure', { p: Math.round(o.confidence * 100) })
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-2">
      <p className="text-sm">{o.title} <span className="sub">{plural(o.jobs, 'job')}, {by}</span></p>
      <div className="flex gap-2">
        {pending && <button className="btn" disabled={hide.isPending} onClick={() => hide.mutate()}>{t('Hide')}</button>}
        <button className="btn-light" disabled={show.isPending} onClick={() => show.mutate()}>{pending ? t('Keep') : t('Show again')}</button>
      </div>
      <ErrorText error={show.error ?? hide.error} />
    </li>)
}

function Suggestion({ l }: { l: LevelSuggestion }) {
  const qc = useQueryClient()
  const answer = useMutation({ mutationFn: (a: 'accept' | 'reject') => api.answerLevel(l.id, a), onSuccess: () => qc.invalidateQueries() })
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-2">
      <p className="text-sm">{l.title} <span className="sub">{l.company && `${l.company}, `}{t('maybe {level}', { level: SENIORITY[l.level] ?? l.level })}</span></p>
      <div className="flex gap-2">
        <button className="btn" disabled={answer.isPending} onClick={() => answer.mutate('accept')}>{t('Accept')}</button>
        <button className="btn-light" disabled={answer.isPending} onClick={() => answer.mutate('reject')}>{t('Not stated')}</button>
      </div>
      <ErrorText error={answer.error} />
    </li>)
}

function Pair({ d }: { d: Duplicate }) {
  const qc = useQueryClient()
  const change = useChange()
  const done = { onSuccess: () => qc.invalidateQueries() }
  const merge = useMutation({ mutationFn: () => api.mergeJobs(d.posting_a, d.posting_b), ...done })
  const keep = useMutation({ mutationFn: () => api.different(d.posting_a, d.posting_b), ...done })
  const side = (id: number, title: string, company: string | null, language: string | null) => (
    <p className="text-sm"><button className="link text-left" onClick={() => change({ job: id, settings: undefined })}>{title}</button> <span className="text-muted">{company}{language && t(', in {language}', { language: LANGUAGES[language] })}</span></p>)
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div>{side(d.posting_a, d.title_a, d.company_a, d.language_a)}{side(d.posting_b, d.title_b, d.company_b, d.language_b)}
        <p className="sub mt-1">{t('{p}% same wording', { p: Math.round(d.text_similarity * 100) })}{d.cosine !== null && t(', {p}% same meaning', { p: Math.round(d.cosine * 100) })}</p></div>
      <div className="flex gap-2"><button className="btn" disabled={merge.isPending} onClick={() => merge.mutate()}>{t('Same job')}</button><button className="btn-light" disabled={keep.isPending} onClick={() => keep.mutate()}>{t('Different jobs')}</button></div>
      <ErrorText error={merge.error ?? keep.error} />
    </li>
  )
}

