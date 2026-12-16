import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { api, type Kind, type Profile } from '../api'
import { Icon } from '../components/Icon'
import { Card, Empty, ErrorText, Loaded, Page, Select } from '../components/ui'
import { EDUCATION, KINDS, LANGUAGES, LEVELS, plural } from '../format'

export function ProfilePage() {
  const query = useQuery({ queryKey: ['profile'], queryFn: api.profile })
  return <Page title="My profile" sub="What you know decides which jobs count as qualified"><Loaded query={query}>{p => (
    <div className="grid items-start gap-4 lg:grid-cols-2"><Skills p={p} /><Details p={p} /></div>)}</Loaded></Page>
}

function useProfileChange<A>(mutationFn: (a: A) => Promise<Profile>) {
  const qc = useQueryClient()
  return useMutation({ mutationFn, onSuccess: p => { void qc.invalidateQueries(); qc.setQueryData(['profile'], p) } })
}

function Skills({ p }: { p: Profile }) {
  const [name, setName] = useState('')
  const [kind, setKind] = useState<Kind>('technical')
  const found = useQuery({ queryKey: ['dictionary', name], queryFn: () => api.dictionary(name), enabled: name.trim().length > 0 }).data
  const add = useProfileChange((v: { name: string; kind: Kind }) => api.addSkill(v.name, v.kind))
  const remove = useProfileChange(api.removeSkill)
  const mine = new Set(p.skills.map(s => s.id))
  const submit = (value: string, k: Kind) => value.trim() && add.mutate({ name: value.trim(), kind: k }, { onSuccess: () => setName('') })
  const exact = found?.some(s => s.name.toLowerCase() === name.trim().toLowerCase())
  return (
    <Card title={`My skills (${p.skills.length})`} sub="The number shows how many collected jobs name the skill">
      <label className="label">Add a skill<input className="input" value={name} onChange={e => setName(e.target.value)} placeholder="For example Terraform"
             onKeyDown={e => { if (e.key === 'Enter' && found?.length) submit(exact ? name : found[0].name, 'technical') }} /></label>
      {name.trim() && found && (
        <div className="mt-2 flex flex-wrap items-end gap-1.5">
          {found.filter(s => !mine.has(s.id)).map(s => <button key={s.id} className="chip hover:border-faint" onClick={() => submit(s.name, s.kind)}><Icon name="plus" className="size-3" />{s.name}<span className="text-muted">{s.jobs}</span></button>)}
          {!exact && (
            <div className="mt-2 flex w-full flex-wrap items-end gap-2 border-t border-line pt-2">
              <Select label="Not in the list? Choose a type" all={null} value={kind} onChange={v => setKind(v as Kind)} options={Object.entries(KINDS)} />
              <button className="btn-light" disabled={add.isPending} onClick={() => submit(name, kind)}>Add “{name.trim()}” as a new skill</button>
            </div>)}
        </div>)}
      <ErrorText error={add.error ?? remove.error} />
      {(Object.keys(KINDS) as Kind[]).map(k => {
        const skills = p.skills.filter(s => s.kind === k)
        return !!skills.length && (
          <div key={k} className="mt-4"><h3 className="sub mb-1.5">{KINDS[k]}</h3>
            <ul className="flex flex-wrap gap-1.5">{skills.map(s => (
              <li key={s.id} className="chip" title={plural(s.jobs, 'job')}>{s.name}<span className="text-muted">{s.jobs}</span>
                <button className="-mr-1 rounded p-0.5 text-faint hover:text-ink" aria-label={`Remove ${s.name}`} onClick={() => remove.mutate(s.id)}><Icon name="close" className="size-3" /></button></li>))}</ul></div>)
      })}
      {!p.skills.length && <Empty>Add your first skill above, or import your resume with the command in the README.</Empty>}
      {p.stale && <p className="sub mt-4">Skill matches are up to date. The content similarity, and new skills in older postings, follow with the next daily run.</p>}
    </Card>
  )
}

function Details({ p }: { p: Profile }) {
  const [draft, setDraft] = useState(p)
  const save = useProfileChange(api.saveProfile)
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save.mutate({ summary: draft.summary, years_experience: draft.years_experience, education: draft.education, languages: draft.languages })
  }
  const setLanguage = (code: string, level?: string) => {
    const { [code]: _, ...rest } = draft.languages
    setDraft({ ...draft, languages: level ? { ...rest, [code]: level } : rest })
  }
  return (
    <form onSubmit={submit}><Card title="Languages, experience and degree" sub="A job with an unmet requirement is never marked as qualified">
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {Object.entries(LANGUAGES).map(([code, label]) => <Select key={code} label={label} value={draft.languages[code]} onChange={v => setLanguage(code, v)} all="None" options={LEVELS.map(l => [l, l])} />)}
      </div>
      <p className="sub mt-2">B2 is good working knowledge, C1 is fluent, C2 is native. Postings that ask for “fluent” count as C1.</p>
      <div className="mt-4 grid grid-cols-2 gap-3">
        <label className="label">Years of experience<input className="input" type="number" min={0} max={60} step={0.5} value={draft.years_experience ?? ''}
               onChange={e => setDraft({ ...draft, years_experience: e.target.value ? Number(e.target.value) : null })} /></label>
        <Select label="Highest degree" value={draft.education ?? undefined} onChange={v => setDraft({ ...draft, education: v ?? null })} all="None" options={Object.entries(EDUCATION)} />
      </div>
      <label className="label mt-4">What you have worked on<textarea className="input min-h-40" value={draft.summary} maxLength={8000} onChange={e => setDraft({ ...draft, summary: e.target.value })} /></label>
      <p className="sub mt-1">Sent to your Foundry model to compare it with job descriptions. Leave out personal details.</p>
      <div className="mt-4 flex items-center gap-3"><button className="btn" disabled={save.isPending}>Save</button>{save.isSuccess && <span role="status" className="text-sm text-good">Saved</span>}<ErrorText error={save.error} /></div>
    </Card></form>
  )
}
