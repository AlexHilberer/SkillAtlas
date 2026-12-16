import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'

export type Option = { value: string; label: string; jobs: number; group?: string }
const SEARCH_FROM = 12

/** Everything is ticked while nothing is filtered. "Select all" clears or restores that. */
export function MultiSelect({ label, all, value, options, onChange, hint }: {
  label: string; all: string; value?: string[]; options: Option[]; onChange: (v: string[] | undefined) => void; hint?: string
}) {
  const [open, setOpen] = useState(false)
  const [cleared, setCleared] = useState(false)  // nothing ticked yet, so the filter is still off
  const [text, setText] = useState('')
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const close = () => { setOpen(false); setCleared(false); setText('') }
    const outside = (e: Event) => { if (!box.current?.contains(e.target as Node)) close() }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') close() }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape) }
  }, [open])
  const ticked = new Set(value ?? (cleared ? [] : options.map(o => o.value)))
  const shown = options.filter(o => o.label.toLowerCase().includes(text.toLowerCase()))
  const groups = [...new Set(shown.map(o => o.group))]

  function set(changed: Option[], on: boolean) {
    const next = new Set(ticked)
    changed.forEach(o => on ? next.add(o.value) : next.delete(o.value))
    setCleared(next.size === 0)
    onChange(next.size === 0 || options.every(o => next.has(o.value)) ? undefined : options.filter(o => next.has(o.value)).map(o => o.value))
  }
  const box3 = (list: Option[], name: string, className: string) => {
    const count = list.filter(o => ticked.has(o.value)).length
    return (
      <label className={`flex items-center gap-2.5 px-2 py-1.5 font-mono text-xs hover:bg-line ${className}`}>
        <input type="checkbox" className="size-4 accent-market" checked={count === list.length} ref={e => { if (e) e.indeterminate = count > 0 && count < list.length }} onChange={() => set(list, count < list.length)} />{name}</label>)
  }
  const summary = !value ? all : value.length === 1 ? options.find(o => o.value === value[0])?.label ?? value[0] : `${value.length} of ${options.length}`
  return (
    <div ref={box} className="label relative">{label}
      <button type="button" aria-haspopup="true" aria-expanded={open} aria-label={`${label}: ${summary}`} title={hint} onClick={() => setOpen(!open)}
              className={`input inline-flex w-full min-w-36 items-center justify-between gap-2 font-sans ${value ? '!border-market' : ''}`}><span className="truncate">{summary}</span><Icon name="down" className="size-3.5 text-muted" /></button>
      {open && (
        <div className="absolute left-0 top-full z-40 mt-1 w-72 max-w-[85vw] border border-[#4a5462] bg-surface-2 font-sans text-sm text-ink shadow-2xl">
          {options.length > SEARCH_FROM && <input type="search" autoFocus className="input w-full !border-0 !border-b" placeholder="Search" aria-label={`Search ${label.toLowerCase()}`} value={text} onChange={e => setText(e.target.value)} />}
          {!!shown.length && box3(shown, text ? 'Select all found' : 'Select all', 'border-b border-line')}
          <div className="max-h-72 overflow-y-auto py-1">
            {groups.map(group => (
              <div key={group ?? ''}>
                {group && box3(shown.filter(o => o.group === group), group, 'text-muted')}
                {shown.filter(o => o.group === group).map(o => (
                  <label key={o.value} className={`flex items-center gap-2.5 px-2 py-1.5 hover:bg-line ${group ? 'pl-6' : ''}`}>
                    <input type="checkbox" className="size-4 shrink-0 accent-market" checked={ticked.has(o.value)} onChange={() => set([o], !ticked.has(o.value))} />
                    <span className="min-w-0 flex-1">{o.label}</span><span className="num text-xs text-muted">{o.jobs}</span></label>))}
              </div>))}
            {!shown.length && <p className="px-3 py-2 text-muted">Nothing found</p>}
          </div>
          {hint && <p className="sub border-t border-line px-3 py-2">{hint}</p>}
        </div>)}
    </div>
  )
}
