import { useQuery } from '@tanstack/react-query'
import { api } from '../../api'
import { Empty, Loaded } from '../../components/ui'
import { SourceLinks } from '../../components/SourceLinks'
import { PostingText } from '../../components/PostingText'
import { SENIORITY } from '../../format'
import { t } from '../../i18n'

/** The ads that contain a term, with the words around it. */
export function TermEvidence({ term }: { term: string }) {
  const query = useQuery({ queryKey: ['examples', term], queryFn: () => api.examples(term) })
  return <Loaded query={query}>{list => list.length ? (
    <ul className="space-y-3">{list.map(e => (
      <li key={e.id} className="text-sm">
        <p className="font-medium">{e.title}<span className="sub"> {e.company}</span></p>
        <p className="text-muted">…{e.before}<mark className="bg-market-dim/60 px-0.5 text-ink">{e.match}</mark>{e.after}…</p>
        <div className="mt-1 flex flex-wrap gap-2"><SourceLinks sources={e.sources} light /></div>
      </li>))}</ul>) : <Empty>{t('The text of these ads is no longer stored.')}</Empty>}</Loaded>
}

/** Some jobs of a title, with the start of their text. */
export function TitleEvidence({ titleKey }: { titleKey: string }) {
  const query = useQuery({ queryKey: ['title-jobs', titleKey], queryFn: () => api.titleJobs(titleKey) })
  return <Loaded query={query}>{list => (
    <ul className="space-y-3">{list.map(j => (
      <li key={j.id} className="text-sm">
        <p className="font-medium">{j.title}<span className="sub"> {j.company}</span></p>
        {j.start && <p className="line-clamp-3 text-muted">{j.start}</p>}
        <div className="mt-1 flex flex-wrap gap-2"><SourceLinks sources={j.sources} light /></div>
      </li>))}</ul>)}</Loaded>
}

/** The start of the ad text, to judge its level. */
export function LevelEvidence({ id, level }: { id: number; level: string }) {
  const query = useQuery({ queryKey: ['job', id], queryFn: () => api.job(id) })
  return <Loaded query={query}>{j => (
    <div className="space-y-2 text-sm">
      <p className="sub">{t('maybe {level}', { level: SENIORITY[level] ?? level })}{j.years_min !== null && `, ${t('{n} years of experience asked', { n: j.years_min })}`}</p>
      {j.text ? <div className="max-h-72 overflow-y-auto"><PostingText text={j.text} /></div> : <Empty>{t('The text of this ad is no longer stored.')}</Empty>}
    </div>)}</Loaded>
}
