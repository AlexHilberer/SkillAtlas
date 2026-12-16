import type { DeepDive } from '../api'
import { percent } from '../format'
import { useSelection } from '../pages/deepdive/selection'

/** Who asks for one skill usually also asks for the other. The thin line is how often all jobs name it. */
export function SkillPairs({ d }: { d: DeepDive }) {
  const s = useSelection()
  if (!d.pairs.length) return <p className="py-6 text-sm text-muted">{s.uses('skills') ? 'No other skill stands out in these jobs.' : 'Too few jobs for reliable pairs.'}</p>
  return (
    <ul className="divide-y divide-line">{d.pairs.map(p => {
      const a = { dim: 'skills' as const, value: p.a, label: p.a_name }, b = { dim: 'skills' as const, value: p.b, label: p.b_name }
      return (
        <li key={`${p.a}-${p.b}`}>
          <button className="block w-full px-2 py-2.5 text-left hover:bg-surface-2" title={`${p.jobs} of ${p.a_jobs} jobs`} onClick={() => s.toggle(...(s.has('skills', p.a) ? [b] : [a, b]))}>
            <span className="flex items-baseline gap-3"><span className="num w-11 shrink-0 text-lg">{percent(p.jobs, p.a_jobs)}</span>
              <span className="text-sm leading-snug">of the <b className="font-medium">{p.a_name}</b> jobs also name <b className="font-medium">{p.b_name}</b><span className="text-muted">, {percent(p.b_jobs, p.total)} of all jobs do</span></span></span>
            <span className="relative ml-14 mt-1.5 block h-1.5 bg-line" aria-hidden><span className="absolute inset-y-0 left-0 bg-market transition-[width] duration-500" style={{ width: percent(p.jobs, p.a_jobs) }} /><span className="absolute -inset-y-0.5 w-0.5 bg-ink" style={{ left: percent(p.b_jobs, p.total) }} /></span>
          </button>
        </li>)
    })}</ul>
  )
}
