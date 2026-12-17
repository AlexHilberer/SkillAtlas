import { useRef, type PointerEvent } from 'react'
import { t } from '../i18n'

/** First and last position shown. */
export type Span = [from: number, to: number]
const MOST_BARS = 120

/** Chooses a part of a timeline with two handles or moves the whole part. `values` are the bars behind it. */
export function SpanSlider({ values, span: [from, to], onSpan, label }: { values: number[]; span: Span; onSpan: (s: Span) => void; label: (i: number) => string }) {
  const length = values.length, last = length - 1
  const track = useRef<HTMLDivElement>(null)
  const width = Math.ceil(length / MOST_BARS)
  const bars = Array.from({ length: Math.ceil(length / width) }, (_, i) => values.slice(i * width, (i + 1) * width).reduce((n, v) => n + v, 0))
  const most = Math.max(...bars, 1)

  function grab(e: PointerEvent<HTMLDivElement>) {
    const box = track.current!.getBoundingClientRect(), at = (x: number) => Math.min(last, Math.max(0, Math.floor((x - box.left) / box.width * length)))
    const start = at(e.clientX)
    if (start < from || start > to || to - from === last) return onSpan(Math.abs(start - from) <= Math.abs(start - to) ? [Math.min(start, to), to] : [from, Math.max(start, from)])
    const move = (m: globalThis.PointerEvent) => { const by = Math.min(last - to, Math.max(-from, at(m.clientX) - start)); onSpan([from + by, to + by]) }
    const stop = () => { removeEventListener('pointermove', move); removeEventListener('pointerup', stop); removeEventListener('pointercancel', stop) }
    addEventListener('pointermove', move); addEventListener('pointerup', stop); addEventListener('pointercancel', stop)
  }
  const percent = (n: number) => `${100 * n / length}%`
  return (
    <div ref={track} className="relative h-12 touch-none select-none" onPointerDown={e => e.target === e.currentTarget && grab(e)}>
      <div className="pointer-events-none flex h-full items-end gap-px pt-2" aria-hidden>{bars.map((v, i) => (
        <span key={i} className={i * width + width > from && i * width <= to ? 'bg-market' : 'bg-line'} style={{ flex: 1, height: v ? `${14 + 86 * v / most}%` : '2px' }} />))}</div>
      <span className="pointer-events-none absolute inset-y-0 border-x border-ink bg-ink/[.04]" style={{ left: percent(from), width: percent(to - from + 1) }} />
      <input type="range" className="handle" min={0} max={length} value={from} aria-label={t('Start of the span')} aria-valuetext={label(from)} onChange={e => onSpan([Math.min(Number(e.target.value), to), to])} />
      <input type="range" className="handle" min={0} max={length} value={to + 1} aria-label={t('End of the span')} aria-valuetext={label(to)} onChange={e => onSpan([from, Math.min(last, Math.max(Number(e.target.value) - 1, from))])} />
    </div>
  )
}
