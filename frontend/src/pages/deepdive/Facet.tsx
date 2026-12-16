import type { ReactNode } from 'react'
import type { ChartValue, DeepDive } from '../../api'
import { Bars } from '../../components/Bars'
import { Card } from '../../components/ui'
import { useSelection, type Dimension } from './selection'

/** A card with bars that select. A click beside them clears only this chart. */
export function Facet({ dim, chart, d, name, detail, order, title, sub, open, className, empty, most }: {
  dim: Dimension; chart: { total: number; items: ChartValue[] }; d: DeepDive; name: (v: ChartValue) => string; detail?: (v: ChartValue) => string; order?: string[]
  title: string; sub?: ReactNode; open?: boolean; className?: string; empty?: string; most?: number
}) {
  const s = useSelection()
  const rank = (v: ChartValue) => v.name === 'none' ? Infinity : order ? order.indexOf(v.name) : 0
  const sorted = chart.items.toSorted((a, b) => rank(a) === rank(b) ? b.base - a.base : rank(a) - rank(b))
  const unset = sorted.filter(v => v.name === 'none'), stated = sorted.filter(v => v.name !== 'none')
  const bars = [...stated.slice(0, most), ...unset].map(v => ({ key: v.name, name: name(v) + (detail?.(v) ?? ''), jobs: v.jobs, base: v.base, selected: s.has(dim, v.name), onClick: () => s.toggle({ dim, value: v.name, label: name(v) }) }))
  return <Card open={open} title={title} sub={sub} className={className} onBlank={() => s.clear(dim)}><Bars bars={bars} total={chart.total} baseTotal={d.base_total} empty={empty} /></Card>
}
