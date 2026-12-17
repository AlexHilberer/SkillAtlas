import { useQuery } from '@tanstack/react-query'
import { api, type JobDetail } from '../../api'
import { Loaded } from '../../components/ui'
import { PostingText } from '../../components/PostingText'
import { SourceLinks } from '../../components/SourceLinks'
import { LANGUAGES } from '../../format'
import { t } from '../../i18n'

const norm = (line: string) => line.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, ' ').trim()
const lines = (text: string | null) => new Set((text ?? '').split('\n').map(norm).filter(Boolean))

/** Two ads side by side. Lines that the other ad lacks are marked. */
export function Compare({ a, b }: { a: number; b: number }) {
  const first = useQuery({ queryKey: ['job', a], queryFn: () => api.job(a) })
  const second = useQuery({ queryKey: ['job', b], queryFn: () => api.job(b) })
  return <Loaded query={first}>{x => <Loaded query={second}>{y => (
    <div className="grid gap-4 lg:grid-cols-2"><Side job={x} other={y} /><Side job={y} other={x} /></div>)}</Loaded>}</Loaded>
}

function Side({ job, other }: { job: JobDetail; other: JobDetail }) {
  const theirs = lines(other.text)
  const ownSkills = new Set(other.skills.map(s => s.id))
  const extra = job.skills.filter(s => !ownSkills.has(s.id))
  return (
    <div className="min-w-0 space-y-2">
      <p className="font-medium">{job.title}</p>
      <p className="sub">{[job.company, job.languages?.map(l => LANGUAGES[l.language] ?? l.language).join(', '), job.cities?.join(', ')].filter(Boolean).join(' · ')}</p>
      <div className="flex flex-wrap gap-2"><SourceLinks sources={job.sources} light /></div>
      {extra.length > 0 && <p className="sub">{t('Only here:')} {extra.map(s => <span key={s.id} className="chip mr-1">{s.name}</span>)}</p>}
      {job.text ? <div className="max-h-[60vh] overflow-y-auto border border-line p-3"><PostingText text={job.text} mark={line => !theirs.has(norm(line))} /></div>
        : <p className="sub">{t('The text of this ad is no longer stored.')}</p>}
    </div>
  )
}
