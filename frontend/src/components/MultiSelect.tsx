import { useEffect, useRef, useState } from 'react'
import { Icon } from './Icon'

export function MultiSelect({ label, all, value = [], options, onChange }: {
  label: string; all: string; value?: string[]; options: { value: string; label: string; jobs: number }[]; onChange: (v: string[] | undefined) => void
}) {
  const [open, setOpen] = useState(false)
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!open) return
    const outside = (e: Event) => { if (!box.current?.contains(e.target as Node)) setOpen(false) }
    const escape = (e: KeyboardEvent) => { if (e.key === 'Escape') setOpen(false) }
    document.addEventListener('pointerdown', outside)
    document.addEventListener('keydown', escape)
    return () => { document.removeEventListener('pointerdown', outside); document.removeEventListener('keydown', escape) }
  }, [open])
  const toggle = (v: string) => {
    const next = value.includes(v) ? value.filter(x => x !== v) : [...value, v]
    onChange(next.length ? next : undefined)
  }
  const text = !value.length ? all : value.length === 1 ? options.find(o => o.value === value[0])?.label ?? value[0] : `${value.length} selected`
  return (
    <div ref={box} className="label relative">{label}
      <button type="button" aria-haspopup="true" aria-expanded={open} aria-label={`${label}: ${text}`} onClick={() => setOpen(!open)}
              className={`input inline-flex min-w-32 items-center justify-between gap-2 ${value.length ? '!border-market' : ''}`}><span className="truncate">{text}</span><Icon name="down" className="size-3.5 text-muted" /></button>
      {open && (
        <div className="absolute left-0 top-full z-40 mt-1 max-h-80 w-64 overflow-y-auto rounded-xl border border-[#36515a] bg-surface-2 p-1.5 text-sm text-ink shadow-2xl">
          {value.length > 0 && <button type="button" className="link w-full px-2 py-1.5 text-left text-xs" onClick={() => onChange(undefined)}>Clear selection</button>}
          {options.map(o => (
            <label key={o.value} className="flex items-center gap-2.5 rounded-lg px-2 py-1.5 hover:bg-line">
              <input type="checkbox" className="size-4 accent-market" checked={value.includes(o.value)} onChange={() => toggle(o.value)} />
              <span className="flex-1">{o.label}</span><span className="text-xs text-muted">{o.jobs}</span></label>))}
        </div>)}
    </div>
  )
}
