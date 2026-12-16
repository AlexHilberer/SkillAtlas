import type { DeepDive } from '../../api'
import { Bars } from '../../components/Bars'
import { Card } from '../../components/ui'
import { EDUCATION, LANGUAGES, percent, plural, SENIORITY, WORKING } from '../../format'

const named = (names: Record<string, string>, values: { name: string | null; jobs: number }[]) => values.map(v => ({ key: v.name ?? '-', name: v.name ? names[v.name] ?? v.name : 'Not stated', jobs: v.jobs }))

export function ConditionsTab({ d }: { d: DeepDive }) {
  const years = d.years.filter(y => y.name !== null).sort((a, b) => a.name! - b.name!)
  return (
    <>
      <Card title="Languages" sub="An ad written in a language requires C1 in it" className="lg:col-span-6">
        {d.languages.length ? <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Language</th><th>Required</th><th>One of several</th><th>Optional</th><th>Usual level</th></tr></thead>
          <tbody>{d.languages.map(l => <tr key={l.language}><td>{LANGUAGES[l.language] ?? l.language}</td>{[l.required, l.alternative, l.preferred].map((n, i) => <td key={i} className="num" title={plural(n, 'job')}>{n ? percent(n, d.total) : '–'}</td>)}<td className="num">{l.usual_level ?? '–'}</td></tr>)}</tbody></table></div>
          : <p className="text-sm text-muted">No ad names a language.</p>}
      </Card>
      <Card open title="Level" className="lg:col-span-3"><Bars total={d.total} bars={named(SENIORITY, d.seniority)} /></Card>
      <Card open title="Minimum experience" sub={years.length ? `Stated in ${plural(years.reduce((n, y) => n + y.jobs, 0), 'job')}` : undefined} className="lg:col-span-3"><Bars total={d.total} bars={years.map(y => ({ key: y.name!, name: `${y.name}+ years`, jobs: y.jobs }))} empty="No ad states years of experience." /></Card>
      <Card open title="Where the work happens" className="lg:col-span-3"><Bars total={d.total} bars={named(WORKING, d.working_model)} /></Card>
      <Card open title="Lowest accepted degree" className="lg:col-span-3"><Bars total={d.total} bars={named(EDUCATION, d.education)} /></Card>
    </>
  )
}
