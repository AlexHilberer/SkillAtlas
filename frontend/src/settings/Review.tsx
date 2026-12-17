import { useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { api, type Decision, type Kind } from '../api'
import { Card, Empty, Loaded } from '../components/ui'
import { KINDS, LANGUAGES, SENIORITY, plural } from '../format'
import { t } from '../i18n'
import { Compare } from './review/Compare'
import { LevelEvidence, TermEvidence, TitleEvidence } from './review/Evidence'
import { ReviewRow } from './review/ReviewRow'

const List = ({ children, empty }: { children: ReactNode[]; empty: string }) =>
  children.length ? <ul className="divide-y divide-line">{children}</ul> : <Empty>{empty}</Empty>

export function ReviewSettings() {
  const query = useQuery({ queryKey: ['review'], queryFn: api.review })
  return (
    <Loaded query={query}>{r => (
      <div className="grid gap-4">
        <Card title={t('New terms to decide')} sub={t('Accepted skills are searched in all stored postings with the next daily run')}>
          <List empty={t('Nothing to decide.')}>{r.pending.map(d => <Term key={d.term} d={d} />)}</List>
        </Card>
        <Card title={t('Maybe outside IT')} sub={t('The model was unsure. These jobs still count until you decide.')}>
          <List empty={t('Nothing to decide.')}>{r.off_topic_pending.map(o => (
            <ReviewRow key={o.title_key} title={o.title} hint={o.hint}
              meta={`${plural(o.jobs, 'job')}, ${t('model, {p}% sure', { p: Math.round(o.confidence * 100) })}`}
              choices={[{ key: 'off_topic', label: t('Hide'), run: () => api.hideTitle(o.title_key) }, { key: 'on_topic', label: t('Keep'), run: () => api.onTopic(o.title_key) }]}
              detail={() => <TitleEvidence titleKey={o.title_key} />} />))}</List>
        </Card>
        <Card title={t('Level suggestions')} sub={t('The model was unsure about the level of these jobs.')}>
          <List empty={t('Nothing to decide.')}>{r.level_suggestions.map(l => (
            <ReviewRow key={l.id} title={l.title} hint={l.hint} sources={l.sources}
              meta={`${l.company ? `${l.company}, ` : ''}${t('maybe {level}', { level: SENIORITY[l.level] ?? l.level })}`}
              choices={[{ key: 'accept', label: t('Accept'), run: () => api.answerLevel(l.id, 'accept') }, { key: 'reject', label: t('Not stated'), run: () => api.answerLevel(l.id, 'reject') }]}
              detail={() => <LevelEvidence id={l.id} level={l.level} />} />))}</List>
        </Card>
        <Card title={t('Learned skills')} sub={t('Added automatically or by you. Undo removes the term and its matches.')}>
          <List empty={t('Nothing learned yet.')}>{r.learned.map(d => <Term key={d.term} d={d} learned />)}</List>
        </Card>
        <Card title={t('Possible duplicates')} sub={t('These ads are similar, but not similar enough to merge automatically')}>
          <List empty={t('No open cases.')}>{r.duplicates.map(d => (
            <ReviewRow key={`${d.posting_a}-${d.posting_b}`} hint={d.hint} sources={[...d.sources_a, ...d.sources_b]}
              title={<>{d.title_a}<span className="text-muted"> {d.company_a}{d.language_a && t(', in {language}', { language: LANGUAGES[d.language_a] })}</span><br />
                {d.title_b}<span className="text-muted"> {d.company_b}{d.language_b && t(', in {language}', { language: LANGUAGES[d.language_b] })}</span></>}
              meta={`${t('{p}% same wording', { p: Math.round(d.text_similarity * 100) })}${d.cosine !== null ? t(', {p}% same meaning', { p: Math.round(d.cosine * 100) }) : ''}`}
              choices={[{ key: 'same', label: t('Same job'), run: () => api.mergeJobs(d.posting_a, d.posting_b) }, { key: 'different', label: t('Different jobs'), run: () => api.different(d.posting_a, d.posting_b) }]}
              detail={() => <Compare a={d.posting_a} b={d.posting_b} />} />))}</List>
        </Card>
        <details className="card"><summary className="title">{t('Hidden as outside the field ({n})', { n: r.off_topic.length })}</summary>
          <p className="sub mt-1">{t('The model judged these job titles to be outside IT. Their jobs count nowhere.')}</p>
          <div className="mt-2"><List empty={t('Nothing hidden.')}>{r.off_topic.map(o => (
            <ReviewRow key={o.title_key} title={o.title} hint={o.hint}
              meta={`${plural(o.jobs, 'job')}, ${o.decided_by === 'rule' ? t('by rule') : o.decided_by === 'manual' ? t('decided by you') : t('model, {p}% sure', { p: Math.round(o.confidence * 100) })}`}
              choices={[{ key: 'on_topic', label: t('Show again'), run: () => api.onTopic(o.title_key) }]}
              detail={() => <TitleEvidence titleKey={o.title_key} />} />))}</List></div></details>
        <details className="card"><summary className="title">{t('Ignored terms ({n})', { n: r.noise.length })}</summary>
          <div className="mt-2"><List empty={t('Nothing to decide.')}>{r.noise.map(d => <Term key={d.term} d={d} ignored />)}</List></div></details>
      </div>)}
    </Loaded>
  )
}

/** A term with editable name and type. Learned and ignored terms use the same row. */
function Term({ d, learned = false, ignored = false }: { d: Decision; learned?: boolean; ignored?: boolean }) {
  const [target, setTarget] = useState(d.target ?? d.display)
  const [kind, setKind] = useState<Kind>(d.kind ?? 'technical')
  const changed = target !== d.target || kind !== d.kind
  const accept = { key: 'accept', label: learned ? t('Save') : t('Accept'), run: () => api.accept(d.term, { target, kind }) }
  const reject = { key: 'reject', label: learned ? t('Undo') : t('Ignore'), run: () => api.reject(d.term) }
  const choices = ignored ? [accept] : learned ? [...changed ? [accept] : [], reject] : [accept, reject]
  return (
    <ReviewRow title={d.display} hint={ignored ? undefined : d.hint} choices={choices}
      meta={`${plural(d.postings, 'job')}, ${d.decided_by === 'llm' ? t('model, {p}% sure', { p: Math.round(d.confidence * 100) }) : t('decided by you')}`}
      before={<>
        <input aria-label={t('Skill name for {term}', { term: d.display })} className="input w-44" value={target} onChange={e => setTarget(e.target.value)} />
        <select aria-label={t('Type of {term}', { term: d.display })} className="input" value={kind} onChange={e => setKind(e.target.value as Kind)}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select>
      </>}
      detail={() => <TermEvidence term={d.term} />} />
  )
}
