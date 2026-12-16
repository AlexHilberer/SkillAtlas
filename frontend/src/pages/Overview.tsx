import { useQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { api, type Overview as Data, type Run } from '../api'
import { Bars } from '../components/Bars'
import { Icon } from '../components/Icon'
import { Card, Empty, Loaded, Page, Stat } from '../components/ui'
import { day, KINDS, plural, SITES, size } from '../format'

export function Overview() {
  const query = useQuery({ queryKey: ['overview'], queryFn: api.overview })
  return <Page title="Overview" sub="New jobs for your searches, each counted once"><Loaded query={query}>{d => <Content d={d} />}</Loaded></Page>
}

function Content({ d }: { d: Data }) {
  const copies = d.kpis.sources - d.kpis.jobs
  return (
    <div className="grid gap-4">
      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Posted in the last 7 days" value={d.kpis.new_week} hint={`${d.kpis.new_month} in 30 days`} />
        <Stat label="You qualify for" value={<Link to="/jobs" search={{ qualification: 'qualified', days: 30 }} className="link">{d.qualification.qualified ?? 0}</Link>}
              hint={`of the last 30 days, plus ${d.qualification.stretch ?? 0} within reach`} />
        <Stat label="Jobs collected" value={d.kpis.jobs.toLocaleString('en')} hint={`${plural(copies, 'repeated ad')} not counted again`} />
        <Stat label="Skills in the dictionary" value={d.kpis.skills} hint={`${d.kpis.learned_skills} learned from postings`} />
      </div>
      <RunHealth runs={d.runs} />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card title="Jobs by role" sub="Posted in the last 30 days">
          {d.roles.length ? <Bars total={d.kpis.new_month} bars={d.roles.map(r => ({
            key: r.role, jobs: r.jobs, name: r.role_id ? <Link to="/roles" search={{ role_id: r.role_id }} className="link">{r.role}</Link> : 'Other roles' }))} />
            : <Empty>No jobs yet. They appear after the first daily run.</Empty>}
        </Card>
        <div className="grid content-start gap-4">
          <Card title="Rising skills" sub="Share of jobs in the last 4 weeks, compared with the 12 weeks before">
            {d.emerging.skills.length ? (
              <table className="tbl"><tbody>{d.emerging.skills.map(s => (
                <tr key={s.id}><td>{s.name}</td><td className="text-right text-muted">{Math.round((s.share_before ?? 0) * 100)}% → <span className="text-ink">{Math.round(s.share * 100)}%</span></td></tr>))}
              </tbody></table>) : <p className="text-sm text-muted">This needs more than four weeks of collected jobs.</p>}
          </Card>
          <Card title="Recently learned" sub="New terms the system found in postings and added to its dictionary">
            {d.learned.length ? <ul className="flex flex-wrap gap-1.5">{d.learned.map(s => (
              <li key={s.id} className="chip" title={`${KINDS[s.kind]}, added ${day(s.created_at)}`}>{s.name}<span className="text-muted">{s.jobs}</span></li>))}</ul>
              : <p className="text-sm text-muted">Nothing new yet. A term is considered once three companies use it.</p>}
            <Link to="/review" className="link mt-3 inline-block text-sm">Review new terms</Link>
          </Card>
          <Storage s={d.storage} />
        </div>
      </div>
    </div>
  )
}

function RunHealth({ runs }: { runs: Run[] }) {
  const last = runs.find(r => r.status !== 'running')
  if (!last) return <Card title="Daily run"><p className="text-sm text-muted">No run yet. Start the jobs container to collect the first postings.</p></Card>
  const troubled = Object.entries(last.sites).filter(([, s]) => s.problem)
  return (
    <Card title="Daily run" sub={`Last run ${new Date(last.started_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })}`}>
      {last.status === 'ok' ? <p className="flex items-center gap-2 text-sm"><Icon name="check" className="size-4 text-good" />All searches worked.</p> : (
        <div className="space-y-1 text-sm">
          {last.error && <p className="flex gap-2 text-bad"><Icon name="alert" className="mt-0.5 size-4" />{last.error === 'interrupted' ? 'The run was stopped before it finished.' : last.error}</p>}
          {troubled.map(([site, s]) => (
            <details key={site}><summary className="text-warn">{SITES[site] ?? site}: {s.problem} of {s.problem + s.ok} searches were incomplete. The next run covers the same period again.</summary>
              <ul className="mt-1 space-y-0.5 pl-4 text-xs text-muted">{s.errors.map(e => <li key={e}>{e}</li>)}</ul></details>))}
        </div>)}
      <details className="mt-3"><summary className="text-sm text-muted">Earlier runs</summary>
        <div className="overflow-x-auto"><table className="tbl mt-2"><thead><tr><th>Start</th><th>Status</th><th>Ads found</th><th>New jobs</th><th>Repeated ads</th><th>New skills</th><th>LLM tokens</th><th>Embedding tokens</th></tr></thead>
          <tbody>{runs.map(r => (
            <tr key={r.id}><td className="whitespace-nowrap">{new Date(r.started_at).toLocaleString('en-GB', { dateStyle: 'short', timeStyle: 'short' })}</td><td>{r.status}</td>
              <td>{r.counts.scraped ?? '–'}</td><td>{r.counts.new_jobs ?? '–'}</td><td>{r.counts.duplicates ?? '–'}</td><td>{r.counts.new_skills ?? '–'}</td>
              <td>{r.llm_tokens.toLocaleString('en')}</td><td>{r.embedding_tokens.toLocaleString('en')}</td></tr>))}
          </tbody></table></div>
      </details>
    </Card>
  )
}

function Storage({ s }: { s: Data['storage'] }) {
  return (
    <Card title="Storage" sub={s.text_retention_days ? `Posting texts are deleted after ${s.text_retention_days} days` : 'Posting texts are kept forever'}>
      <dl className="grid grid-cols-[1fr_auto] gap-y-1 text-sm">
        <dt className="text-muted">Database now</dt><dd>{size(s.database_bytes)}</dd>
        <dt className="text-muted">Texts stored ({s.texts})</dt><dd>{size(s.text_bytes)}</dd>
        <dt className="text-muted">Keeping every text would add</dt><dd>{size(s.text_bytes_per_year)} per year</dd>
      </dl>
      <p className="sub mt-2">Projected from {size(s.bytes_per_text)} per text and {s.month_jobs} jobs in the last 30 days.</p>
    </Card>
  )
}

