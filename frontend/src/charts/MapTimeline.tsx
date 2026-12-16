import { useEffect, useRef, useState } from 'react'
import type { Overview } from '../api'
import { Icon } from '../components/Icon'
import { day } from '../format'

const REPLAY_MS = 9000
const MOST_BARS = 120

/** Replays the period. `index` is the last day shown. */
export function MapTimeline({ daily, index, onIndex, onIntro }: { daily: Overview['daily']; index: number; onIndex: (i: number) => void; onIntro: () => void }) {
  const [playing, setPlaying] = useState(false)
  const last = daily.length - 1, width = Math.ceil(daily.length / MOST_BARS)
  const bars = Array.from({ length: Math.ceil(daily.length / width) }, (_, i) => daily.slice(i * width, (i + 1) * width).reduce((n, d) => n + d.jobs, 0))
  const most = Math.max(...bars, 1)
  const change = useRef(onIndex)
  useEffect(() => { change.current = onIndex })
  useEffect(() => {
    if (!playing) return
    const from = performance.now()
    let frame = requestAnimationFrame(function tick(now) {
      const i = Math.min(last, Math.max(0, Math.floor((now - from) / REPLAY_MS * daily.length)))
      change.current(i)
      if (i < last) frame = requestAnimationFrame(tick)
      else setPlaying(false)
    })
    return () => cancelAnimationFrame(frame)
  }, [playing, last, daily.length])
  return (
    <div className="flex items-end gap-3">
      <button className="btn-light h-10 shrink-0 !px-3" aria-label={playing ? 'Pause the replay' : `Play ${daily.length} days`} title="Replay when the jobs were posted" onClick={() => setPlaying(!playing)}>
        <Icon name={playing ? 'pause' : 'play'} className="size-4" /><span className="hidden sm:inline">{playing ? 'Pause' : `Play ${daily.length} days`}</span></button>
      <div className="relative min-w-0 flex-1">
        <div className="flex h-8 items-end gap-px" aria-hidden>{bars.map((jobs, i) => (
          <span key={i} className={i * width <= index ? 'bg-market' : 'bg-line'} style={{ flex: 1, height: jobs ? `${14 + 86 * jobs / most}%` : '2px' }} />))}</div>
        <span className="pointer-events-none absolute -top-1 bottom-0 w-px bg-ink" style={{ left: `${100 * (index + .5) / daily.length}%` }} />
        <input type="range" min={0} max={last} value={index} aria-label="Show jobs posted until this day" aria-valuetext={day(daily[index].date)}
               className="absolute inset-0 h-full w-full cursor-ew-resize opacity-0 [&:focus-visible]:opacity-30" onChange={e => { setPlaying(false); onIndex(Number(e.target.value)) }} />
      </div>
      <output className="num w-24 shrink-0 text-right text-xs text-muted">{day(daily[index].date)}</output>
      <button className="btn-light h-10 !px-3" title="Play the intro again" aria-label="Play the intro again" onClick={onIntro}><Icon name="globe" className="size-4" /></button>
    </div>
  )
}
