import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, type CertificationList, type JobQuery, type SelectionQuery } from '../../api'
import { Icon } from '../../components/Icon'
import { ErrorText, Loaded, QualificationBadge } from '../../components/ui'
import { day, percent, plural } from '../../format'
import { t } from '../../i18n'
import { useChange } from '../../navigation'

const FIRST = 10
type Vendor = CertificationList['vendors'][number]
type Certification = Vendor['certifications'][number]

const Chevron = ({ open }: { open: boolean }) => <Icon name="down" className={`size-3.5 shrink-0 text-muted transition-transform ${open ? '' : '-rotate-90'}`} />
const EditButton = ({ label, onClick }: { label: string; onClick: () => void }) => (
  <button className="shrink-0 p-2 text-faint hover:text-ink" aria-label={label} title={label} onClick={onClick}><Icon name="edit" className="size-3.5" /></button>)

/** Saves a correction and reloads everything that counts certifications. */
function useEdit<T>(save: (value: T) => Promise<unknown>, done: () => void) {
  const qc = useQueryClient()
  return useMutation({ mutationFn: save, onSuccess: () => { done(); void qc.invalidateQueries() } })
}

/** Vendors by the jobs that name one of their certifications; a vendor opens its certifications, a certification its jobs. */
export function Certifications({ filter }: { filter: JobQuery & SelectionQuery }) {
  const query = useQuery({ queryKey: ['certifications', filter], queryFn: () => api.certifications(filter), placeholderData: keepPreviousData })
  const [open, setOpen] = useState<string | null | undefined>(undefined)
  const [editing, setEditing] = useState<string | null | undefined>(undefined)
  const [all, setAll] = useState(false)
  return (
    <Loaded query={query}>{d => {
      if (!d.vendors.length) return <p className="py-6 text-sm text-muted">{t('No certification named in these jobs.')}</p>
      const most = Math.max(1, ...d.vendors.map(v => v.jobs))
      const vendorNames = [...new Set(d.choices.map(c => c.vendor).filter((v): v is string => !!v))].sort()
      return (
        <>
          <p className="mb-3 text-sm">{t('{n} of {total} jobs name a certification', { n: d.naming, total: d.jobs })}</p>
          <datalist id="certification-vendors">{vendorNames.map(v => <option key={v} value={v} />)}</datalist>
          <ol>{(all ? d.vendors : d.vendors.slice(0, FIRST)).map((v, rank) => {
            const isOpen = open === v.name
            return (
              <li key={v.name ?? ''}>
                <div className={`flex items-center ${isOpen ? 'bg-surface-2' : ''}`}>
                  <button className="grid min-w-0 flex-1 grid-cols-[1.5rem_minmax(0,1fr)] items-center gap-x-2 px-2 py-2 text-left hover:bg-surface-2 sm:grid-cols-[1.5rem_minmax(0,14rem)_minmax(0,1fr)]"
                          aria-expanded={isOpen} onClick={() => setOpen(isOpen ? undefined : v.name)}>
                    <span className="num text-xs text-faint">{rank + 1}</span>
                    <span className="flex min-w-0 items-center gap-1.5"><Chevron open={isOpen} />
                      <span className={`truncate text-sm font-medium ${v.name ? '' : 'text-muted'}`}>{v.name ?? t('Provider unknown')}</span>
                      <span className="sub shrink-0">{plural(v.certifications.length, 'certificate')}</span></span>
                    <span className="col-start-2 flex items-center gap-2 sm:col-start-3">
                      <i className="h-2.5 bg-market" style={{ width: `${Math.max(2, 75 * v.jobs / most)}%` }} />
                      <span className="num shrink-0 text-xs">{plural(v.jobs, 'job')} · {percent(v.jobs, d.jobs)}</span></span>
                  </button>
                  <EditButton label={t('Rename provider')} onClick={() => setEditing(editing === v.name ? undefined : v.name)} />
                </div>
                {editing === v.name && <VendorForm vendor={v.name} done={() => setEditing(undefined)} />}
                {isOpen && <Certificates vendor={v} choices={d.choices} />}
              </li>)
          })}</ol>
          {!all && d.vendors.length > FIRST && <button className="btn-light mt-3" onClick={() => setAll(true)}>{t('Show all {n}', { n: d.vendors.length })}</button>}
        </>)
    }}</Loaded>
  )
}

function VendorForm({ vendor, done }: { vendor: string | null; done: () => void }) {
  const [name, setName] = useState(vendor ?? '')
  const save = useEdit((value: string) => api.renameCertificationVendor(vendor, value || null), done)
  return (
    <form className="mb-2 ml-8 flex flex-wrap items-end gap-2 border-l border-line py-2 pl-3" onSubmit={e => { e.preventDefault(); save.mutate(name.trim()) }}>
      <label className="label">{t('Provider')}<input className="input" list="certification-vendors" value={name} onChange={e => setName(e.target.value)} /></label>
      <button className="btn-light" disabled={save.isPending}>{t('Save')}</button>
      <button type="button" className="btn-light" onClick={done}>{t('Cancel')}</button>
      <p className="sub w-full">{t('Choosing an existing provider merges both. Applies to all its certifications and stays after the next run.')}</p>
      <ErrorText error={save.error} />
    </form>)
}

function Certificates({ vendor, choices }: { vendor: Vendor; choices: CertificationList['choices'] }) {
  const [open, setOpen] = useState<number | null>(null)
  const [editing, setEditing] = useState<number | null>(null)
  const change = useChange()
  return (
    <ul className="mb-3 ml-8 border-l border-line pl-3">{vendor.certifications.map(c => {
      const isOpen = open === c.id
      return (
        <li key={c.id}>
          <div className="flex items-center">
            <button className="grid min-w-0 flex-1 grid-cols-[minmax(0,1fr)] items-center gap-x-3 gap-y-1 px-2 py-1.5 text-left hover:bg-surface-2 sm:grid-cols-[minmax(0,18rem)_minmax(0,1fr)]"
                    aria-expanded={isOpen} onClick={() => setOpen(isOpen ? null : c.id)}>
              <span className="flex min-w-0 items-center gap-1.5"><Chevron open={isOpen} /><span className="truncate text-sm">{c.name}</span>
                {c.is_general && <span className="sub shrink-0">{t('(general)')}</span>}
                {c.origin === 'llm' && <span className="shrink-0 border border-line px-1 text-[10px] text-muted">{t('learned')}</span>}</span>
              <span className="flex items-center gap-2"><i className="h-1.5 bg-market/70" style={{ width: `${Math.max(2, 60 * c.jobs / vendor.jobs)}%` }} />
                <span className="num shrink-0 text-xs text-muted">{plural(c.jobs, 'job')}</span></span>
            </button>
            <EditButton label={t('Correct certificate')} onClick={() => setEditing(editing === c.id ? null : c.id)} />
          </div>
          {editing === c.id && <CertificateForm certification={c} vendor={vendor.name} choices={choices} done={() => setEditing(null)} />}
          {isOpen && <ul className="mb-2 ml-6 space-y-0.5">{c.postings.map(j => (
            <li key={j.id}><button className="flex w-full flex-wrap items-baseline gap-x-3 gap-y-1 px-2 py-1 text-left text-sm hover:bg-surface-2" onClick={() => change({ job: j.id })}>
              <span className="font-medium hover:underline">{j.title}</span><span className="text-muted">{j.company ?? t('Company not named')}</span>
              <span className="text-muted">{day(j.posted_on)}</span><QualificationBadge value={j.qualification} /></button></li>))}
            {c.jobs > c.postings.length && <li className="sub px-2">{t('The {n} newest are shown.', { n: c.postings.length })}</li>}
          </ul>}
        </li>)
    })}</ul>
  )
}

function CertificateForm({ certification, vendor, choices, done }: {
  certification: Certification; vendor: string | null; choices: CertificationList['choices']; done: () => void
}) {
  const [name, setName] = useState(vendor ?? '')
  const [into, setInto] = useState('')
  const provider = useEdit((value: string) => api.setCertificationVendor(certification.id, value || null), done)
  const merge = useEdit((target: number) => api.mergeCertification(certification.id, target), done)
  const hide = useEdit(() => api.hideCertification(certification.id), done)
  const others = choices.filter(c => c.id !== certification.id)
  return (
    <div className="mb-2 ml-6 space-y-3 border-l border-line py-2 pl-3">
      <form className="flex flex-wrap items-end gap-2" onSubmit={e => { e.preventDefault(); provider.mutate(name.trim()) }}>
        <label className="label">{t('Provider')}<input className="input" list="certification-vendors" value={name} onChange={e => setName(e.target.value)} /></label>
        <button className="btn-light" disabled={provider.isPending}>{t('Save')}</button>
      </form>
      <form className="flex flex-wrap items-end gap-2" onSubmit={e => { e.preventDefault(); if (into) merge.mutate(Number(into)) }}>
        <label className="label">{t('Same as')}
          <select className="input" value={into} onChange={e => setInto(e.target.value)}>
            <option value="">{t('Choose a certificate')}</option>
            {others.map(c => <option key={c.id} value={c.id}>{c.vendor ? `${c.name} · ${c.vendor}` : c.name}</option>)}
          </select></label>
        <button className="btn-light" disabled={!into || merge.isPending}>{t('Merge')}</button>
      </form>
      <div className="flex flex-wrap items-center gap-2">
        <button className="btn-light" disabled={hide.isPending} onClick={() => hide.mutate(undefined)}>{t('Not a certificate')}</button>
        <button className="btn-light" onClick={done}>{t('Cancel')}</button>
      </div>
      <p className="sub">{t('Corrections stay after the next run and also apply to ads found later.')}</p>
      <ErrorText error={provider.error ?? merge.error ?? hide.error} />
    </div>)
}
