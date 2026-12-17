import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import type { Hint, Source } from '../../api'
import { ErrorText } from '../../components/ui'
import { Icon } from '../../components/Icon'
import { SourceLinks } from '../../components/SourceLinks'
import { t } from '../../i18n'
import { reason } from './hints'

export type Choice = { key: string; label: string; run: () => Promise<unknown> }

const NAMES: Record<string, () => string> = {
  accept: () => t('Recommended: accept'), reject: () => t('Recommended: ignore'), unsure: () => t('No clear recommendation'),
  on_topic: () => t('Recommended: keep'), off_topic: () => t('Recommended: hide'), same: () => t('Recommended: same job'), different: () => t('Recommended: different jobs'),
}

/** One case of the review. The recommended choice is the filled button, the others are quiet. */
export function ReviewRow({ title, meta, hint, choices, sources = [], detail, before }: {
  title: ReactNode; meta?: ReactNode; hint?: Hint; choices: Choice[]; sources?: Source[]; detail?: () => ReactNode; before?: ReactNode
}) {
  const [open, setOpen] = useState(false)
  const qc = useQueryClient()
  const run = useMutation({ mutationFn: (c: Choice) => c.run(), onSuccess: () => qc.invalidateQueries() })
  const ranked = [...choices].sort((a, b) => Number(b.key === hint?.action) - Number(a.key === hint?.action))
  const first = ranked[0]?.key === hint?.action ? hint?.action : undefined
  return (
    <li className="py-3">
      <div className="grid items-start gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
        <div className="min-w-0">
          <p className="break-words text-sm font-medium">{title}</p>
          {meta && <p className="sub">{meta}</p>}
          {hint && <p className="sub mt-1"><span className="chip mr-2">{(NAMES[hint.action] ?? NAMES.unsure)()}</span>{reason(hint)}</p>}
          {before && <div className="mt-2 flex flex-wrap gap-2">{before}</div>}
        </div>
        <div className="flex shrink-0 gap-2 whitespace-nowrap sm:justify-end">
          {ranked.map(c => <button key={c.key} className={c.key === first ? 'btn' : 'btn-light'} disabled={run.isPending} onClick={() => run.mutate(c)}>{c.label}</button>)}
        </div>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-2">
        {detail && <button className="btn-light" aria-expanded={open} onClick={() => setOpen(!open)}>{t('Details')}<Icon name="down" className={`size-3.5 transition-transform ${open ? 'rotate-180' : ''}`} /></button>}
        <SourceLinks sources={sources} light />
      </div>
      {open && detail && <div className="mt-3 border-l border-line pl-4">{detail()}</div>}
      <ErrorText error={run.error} />
    </li>
  )
}
