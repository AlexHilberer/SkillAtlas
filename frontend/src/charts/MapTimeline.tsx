import type { Overview } from '../api'
import { Icon } from '../components/Icon'
import { day, shortDay } from '../format'
import { t } from '../i18n'
import { SpanSlider, type Span } from './SpanSlider'

/** Narrows the days shown on the map. */
export function MapTimeline({ daily, span, onSpan, onIntro }: { daily: Overview['daily']; span: Span; onSpan: (s: Span) => void; onIntro: () => void }) {
  const label = (i: number) => (daily.length > 360 ? day : shortDay)(daily[i].date)
  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-3 sm:flex-nowrap">
      <div className="order-last w-full min-w-0 sm:order-none sm:w-auto sm:flex-1"><SpanSlider values={daily.map(d => d.jobs)} span={span} onSpan={onSpan} label={label} /></div>
      <output className="num ml-auto shrink-0 pb-2.5 text-right text-xs text-muted sm:ml-0">{label(span[0])} – {label(span[1])}</output>
      <button className="btn-light h-10 !px-3" title={t('Play the intro again')} aria-label={t('Play the intro again')} onClick={onIntro}><Icon name="globe" className="size-4" /></button>
    </div>
  )
}
