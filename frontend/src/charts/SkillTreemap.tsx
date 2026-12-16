import { useMemo } from 'react'
import type { Category, DeepDive } from '../api'
import { CATEGORIES, plural } from '../format'
import { EChart } from './EChart'
import { C, tip, tooltip } from './theme'

const SMALLEST = 3

export function SkillTreemap({ d, onSkill }: { d: DeepDive; onSkill: (id: number) => void }) {
  const option = useMemo(() => ({
    tooltip: { ...tooltip, formatter: (p: { data: { name: string; jobs?: number; required?: number; known?: boolean }; value: number }) =>
      p.data.jobs === undefined ? tip(p.data.name) : tip(p.data.name, `${p.data.jobs} of ${plural(d.total, 'job')}, required in ${p.data.required}`, p.data.known ? 'in your profile' : 'not in your profile') },
    series: [{
      type: 'treemap', roam: false, nodeClick: false, breadcrumb: { show: false }, left: 0, right: 0, top: 0, bottom: 0, visibleMin: 60,
      label: { color: '#fff', fontSize: 11, lineHeight: 14, overflow: 'truncate', ellipsis: '…', padding: 2, formatter: (p: { data: { name: string; jobs?: number } }) => `${p.data.jobs && p.data.name.length > 11 ? p.data.name.replaceAll(' ', '\n') : p.data.name}\n${p.data.jobs ?? ''}` },
      upperLabel: { show: true, height: 24, color: C.muted, fontSize: 12 },
      itemStyle: { borderColor: C.surface, borderWidth: 2, gapWidth: 2, borderRadius: 4 },
      levels: [{ itemStyle: { borderWidth: 0, gapWidth: 8 }, upperLabel: { show: false } }, { itemStyle: { color: C.surface2, borderColor: C.surface2, borderWidth: 3, gapWidth: 2 } }],
      data: (Object.keys(CATEGORIES) as Category[]).map(c => ({
        name: CATEGORIES[c],
        children: d.skills.filter(s => s.category === c && (s.jobs >= SMALLEST || d.total < 40)).map(s => ({ name: s.name, value: s.jobs, jobs: s.jobs, required: s.required, known: s.known, id: String(s.id),
          itemStyle: { color: s.known ? '#177a6d' : '#8f5c17' } })),
      })).filter(c => c.children.length),
    }],
  }), [d])
  return <EChart option={option} className="h-[34rem]" label="Skills by category, sized by the number of jobs"
                 onClick={data => (data as { id?: string }).id && onSkill(Number((data as { id: string }).id))} />
}
