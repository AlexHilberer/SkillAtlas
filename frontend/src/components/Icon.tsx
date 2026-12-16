import { Check, ChevronDown, CircleAlert, ExternalLink, LogOut, Globe, ListFilter, Pause, Play, Plus, RotateCcw, Archive, Settings, Trash2, X, type LucideIcon } from 'lucide-react'

const ICONS = {
  check: Check, down: ChevronDown, alert: CircleAlert, external: ExternalLink, logout: LogOut, plus: Plus, undo: RotateCcw, retire: Archive,
  settings: Settings, globe: Globe, filter: ListFilter, pause: Pause, play: Play, trash: Trash2, close: X,
} satisfies Record<string, LucideIcon>

export type IconName = keyof typeof ICONS

export function Icon({ name, className = 'size-4' }: { name: IconName; className?: string }) {
  const C = ICONS[name]
  return <C className={`${className} shrink-0`} strokeWidth={1.8} aria-hidden />
}
