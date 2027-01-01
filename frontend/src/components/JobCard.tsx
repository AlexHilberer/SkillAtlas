import type { Job } from '../api'
import { day, industryName, levelNote, place } from '../format'
import { t } from '../i18n'
import { useChange } from '../navigation'
import { Score } from './Score'
import { QualificationBadge } from './ui'

/** One job as a tappable card; opens the job panel. */
export function JobCard({ job: j }: { job: Job }) {
  const change = useChange()
  return (
    <li><button className="flex w-full items-start gap-3 py-3 text-left" onClick={() => change({ job: j.id })}>
      <Score score={j.score} size="sm" />
      <span className="min-w-0 flex-1"><span className="block font-medium leading-snug">{j.title}{j.status === 'retired' && <span className="ml-2 text-xs text-unfit-text">{t('Inactive')}</span>}{j.dismissed && <span className="ml-2 text-xs text-muted">{t('Not interested')}</span>}</span>
        <span className="mt-0.5 block text-sm text-muted">{j.company ?? '–'} · {industryName(j.industry)}</span>
        <span className="mt-0.5 block text-xs text-muted">{place(j)} · {day(j.posted_on)}</span>
        <span className="mt-1.5 flex flex-wrap items-center gap-2"><QualificationBadge value={j.qualification} />{levelNote(j) && <span className="sub">{levelNote(j)}</span>}</span></span>
    </button></li>
  )
}
