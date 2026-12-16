import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { useState } from 'react'
import { api, type Decision, type Duplicate, type Kind } from '../api'
import { Card, Empty, ErrorText, Loaded, Page } from '../components/ui'
import { KINDS, LANGUAGES } from '../format'

export function ReviewPage() {
  const query = useQuery({ queryKey: ['review'], queryFn: api.review })
  return (
    <Page title="Review" sub="Terms the system is unsure about, what it learned on its own, and possible duplicates">
      <Loaded query={query}>{r => (
        <div className="grid gap-4">
          <Card title="New terms to decide" sub="Accepted skills are searched in all stored postings with the next daily run">
            {r.pending.length ? <Terms list={r.pending} /> : <Empty>Nothing to decide.</Empty>}
          </Card>
          <Card title="Possible duplicates" sub="These ads are similar, but not similar enough to merge automatically">
            {r.duplicates.length ? <ul className="divide-y divide-line">{r.duplicates.map(d => <Pair key={`${d.posting_a}-${d.posting_b}`} d={d} />)}</ul> : <Empty>No open cases.</Empty>}
          </Card>
          <Card title="Learned skills" sub="Added automatically or by you. Undo removes the term and its matches.">
            {r.learned.length ? <Terms list={r.learned} learned /> : <Empty>Nothing learned yet.</Empty>}
          </Card>
          <details className="card"><summary className="title">Ignored terms ({r.noise.length})</summary><div className="mt-3"><Terms list={r.noise} /></div></details>
        </div>)}
      </Loaded>
    </Page>
  )
}

function Terms({ list, learned = false }: { list: Decision[]; learned?: boolean }) {
  return (
    <div className="overflow-x-auto"><table className="tbl"><thead><tr><th>Term</th><th>Skill name</th><th>Type</th><th>Jobs</th><th /></tr></thead>
      <tbody>{list.map(d => <Term key={d.term} d={d} learned={learned} />)}</tbody></table></div>
  )
}

function Term({ d, learned }: { d: Decision; learned: boolean }) {
  const [target, setTarget] = useState(d.target ?? d.display)
  const [kind, setKind] = useState<Kind>(d.kind ?? 'technical')
  const qc = useQueryClient()
  const done = { onSuccess: () => qc.invalidateQueries() }
  const accept = useMutation({ mutationFn: () => api.accept(d.term, { target, kind }), ...done })
  const reject = useMutation({ mutationFn: () => api.reject(d.term), ...done })
  const changed = target !== d.target || kind !== d.kind
  return (
    <tr>
      <td className="font-medium">{d.display}<span className="sub block font-normal">{d.decided_by === 'llm' ? `model, ${Math.round(d.confidence * 100)}% sure` : 'decided by you'}</span></td>
      <td><input aria-label={`Skill name for ${d.display}`} className="input w-44" value={target} onChange={e => setTarget(e.target.value)} /></td>
      <td><select aria-label={`Type of ${d.display}`} className="input" value={kind} onChange={e => setKind(e.target.value as Kind)}>{Object.entries(KINDS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
      <td>{d.postings}</td>
      <td><div className="flex justify-end gap-2">
        {(!learned || changed) && <button className="btn" disabled={accept.isPending || !target.trim()} onClick={() => accept.mutate()}>{learned ? 'Save' : 'Accept'}</button>}
        {(learned || d.status === 'pending') && <button className="btn-light" disabled={reject.isPending} onClick={() => reject.mutate()}>{learned ? 'Undo' : 'Ignore'}</button>}
      </div><ErrorText error={accept.error ?? reject.error} /></td>
    </tr>
  )
}

function Pair({ d }: { d: Duplicate }) {
  const qc = useQueryClient()
  const done = { onSuccess: () => qc.invalidateQueries() }
  const merge = useMutation({ mutationFn: () => api.mergeJobs(d.posting_a, d.posting_b), ...done })
  const keep = useMutation({ mutationFn: () => api.different(d.posting_a, d.posting_b), ...done })
  const side = (id: number, title: string, company: string | null, language: string | null) => (
    <p className="text-sm"><Link to="/jobs/$id" params={{ id: String(id) }} className="link">{title}</Link> <span className="text-muted">{company}{language && `, in ${LANGUAGES[language]}`}</span></p>)
  return (
    <li className="flex flex-wrap items-center justify-between gap-3 py-3">
      <div>{side(d.posting_a, d.title_a, d.company_a, d.language_a)}{side(d.posting_b, d.title_b, d.company_b, d.language_b)}
        <p className="sub mt-1">{Math.round(d.text_similarity * 100)}% same wording{d.cosine !== null && `, ${Math.round(d.cosine * 100)}% same meaning`}</p></div>
      <div className="flex gap-2"><button className="btn" disabled={merge.isPending} onClick={() => merge.mutate()}>Same job</button><button className="btn-light" disabled={keep.isPending} onClick={() => keep.mutate()}>Different jobs</button></div>
      <ErrorText error={merge.error ?? keep.error} />
    </li>
  )
}

