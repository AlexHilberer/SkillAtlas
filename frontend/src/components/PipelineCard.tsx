import { useQuery } from '@tanstack/react-query'
import { api, type Pipeline } from '../api'
import { PipelineFlow } from '../charts/PipelineFlow'
import { CATEGORIES, day, plural, siteName, size } from '../format'
import { Card, Loaded } from './ui'

const RULES: Record<string, string> = { text: 'same text', title_city: 'same title and town', embedding: 'same meaning', manual: 'by you' }

export function PipelineCard() {
  const query = useQuery({ queryKey: ['pipeline'], queryFn: api.pipeline })
  return <Card title="How the data is made" sub="From every ad ever scraped to real jobs. These numbers ignore the filters above."><Loaded query={query}>{p => <Content p={p} />}</Loaded></Card>
}

function Content({ p }: { p: Pipeline }) {
  const layers: [string, string, string][] = [
    ['Bronze', plural(p.sources.reduce((n, s) => n + s.jobs + s.repeated + s.waiting, 0), 'ad'), 'stored exactly as the job boards deliver them'],
    ['Silver', plural(p.counts.jobs, 'job'), `cleaned and counted once${p.merged_by.length ? `. Repeated ads found by ${p.merged_by.map(m => `${RULES[m.rule] ?? m.rule} (${m.ads})`).join(', ')}` : ''}`],
    ['Gold', plural(p.counts.skill_links, 'skill mention'), `${p.counts.skills} skills in a star schema, ${p.counts.learned} of them learned from ads`]]
  return (
    <div className="grid gap-6 lg:grid-cols-[1.4fr_1fr]">
      <div className="min-w-0"><PipelineFlow p={p} />
        <ol className="mt-4 grid gap-4 sm:grid-cols-3">{layers.map(([name, value, text]) => <li key={name} className="border-t-2 border-market pt-2"><span className="sub">{name}</span><p className="font-display text-2xl">{value}</p><p className="sub mt-1">{text}</p></li>)}</ol></div>
      <div className="space-y-5 text-sm"><Runs p={p} />
        {!!p.learned.length && <div><h3 className="sub mb-2">Recently learned skills</h3><ul className="flex flex-wrap gap-1.5">{p.learned.map(s => <li key={s.id} className="chip" title={s.category ? CATEGORIES[s.category] : undefined}>{s.name}<span className="text-muted">{s.jobs}</span></li>)}</ul></div>}
        <dl className="grid grid-cols-[1fr_auto] gap-y-1.5">
          <dt className="text-muted">Tokens for the language model, all runs</dt><dd>{p.counts.llm_tokens.toLocaleString('en')}</dd>
          <dt className="text-muted">Tokens for embeddings, all runs</dt><dd>{p.counts.embedding_tokens.toLocaleString('en')}</dd>
          <dt className="text-muted">Database size</dt><dd>{size(p.storage.database_bytes)}</dd>
          <dt className="text-muted">Job descriptions add per year</dt><dd>{size(p.storage.text_bytes_per_year)}</dd>
          <dt className="text-muted">Job descriptions are kept</dt><dd>{p.storage.text_retention_days ? `${p.storage.text_retention_days} days` : 'forever'}</dd>
        </dl></div>
    </div>
  )
}

function Runs({ p }: { p: Pipeline }) {
  const last = p.runs.find(r => r.status !== 'running')
  if (!last) return <p className="text-muted">No finished run yet.</p>
  const troubled = Object.entries(last.sites).filter(([, s]) => s.problem)
  return (
    <div><h3 className="sub mb-1">Last run, {day(last.started_at)}</h3>
      {last.error && <p className="text-bad">{last.error === 'interrupted' ? 'The run was stopped before it finished.' : last.error}</p>}
      {!last.error && !troubled.length && <p className="text-you-text">All searches worked.</p>}
      {troubled.map(([site, s]) => (
        <details key={site}><summary className="text-market-text">{siteName(site)}: {s.problem} of {s.problem + s.ok} searches were incomplete</summary>
          <ul className="sub mt-1 space-y-0.5 pl-4"><li>The next run covers the same period again.</li>{s.errors.map(e => <li key={e}>{e}</li>)}</ul></details>))}
      <details className="mt-1"><summary className="text-muted">All runs</summary><div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Start</th><th>Status</th><th>Ads</th><th>New jobs</th><th>Tokens</th></tr></thead>
        <tbody>{p.runs.map(r => <tr key={r.id}><td className="whitespace-nowrap">{new Date(r.started_at).toLocaleString('en-GB', { dateStyle: 'short', timeStyle: 'short' })}</td><td>{r.status}</td><td>{r.counts.scraped ?? '–'}</td><td>{r.counts.new_jobs ?? '–'}</td><td>{(r.llm_tokens + r.embedding_tokens).toLocaleString('en')}</td></tr>)}</tbody></table></div></details>
    </div>
  )
}
