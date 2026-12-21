import { Building2, Check, ChevronDown, CircleAlert, ExternalLink, LogOut, Globe, House, ListFilter, Pencil, Plus, RefreshCw, RotateCcw, Archive, EyeOff, Settings, Star, Trash2, X, type LucideIcon } from 'lucide-react'

const ICONS = {
  check: Check, down: ChevronDown, alert: CircleAlert, external: ExternalLink, logout: LogOut, plus: Plus, undo: RotateCcw, retire: Archive, dismiss: EyeOff,
  settings: Settings, globe: Globe, filter: ListFilter, trash: Trash2, close: X, office: Building2, home: House, star: Star, refresh: RefreshCw, edit: Pencil,
} satisfies Record<string, LucideIcon>

export type IconName = keyof typeof ICONS

export function Icon({ name, className = 'size-4' }: { name: IconName; className?: string }) {
  const C = ICONS[name]
  return <C className={`${className} shrink-0`} strokeWidth={1.8} aria-hidden />
}
