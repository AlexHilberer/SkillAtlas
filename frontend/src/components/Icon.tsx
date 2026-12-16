import {
  Briefcase, Building2, ChartColumn, Check, CircleAlert, CircleCheck, ExternalLink, LogOut, Plus, Search, Settings, Sparkles, Trash2, User, X,
  type LucideIcon,
} from 'lucide-react'

const ICONS = {
  overview: ChartColumn, roles: Sparkles, jobs: Briefcase, profile: User, companies: Building2, review: CircleCheck, settings: Settings,
  check: Check, alert: CircleAlert, external: ExternalLink, logout: LogOut, plus: Plus, search: Search, trash: Trash2, close: X,
} satisfies Record<string, LucideIcon>

export type IconName = keyof typeof ICONS

export function Icon({ name, className = 'size-4' }: { name: IconName; className?: string }) {
  const C = ICONS[name]
  return <C className={`${className} shrink-0`} strokeWidth={1.8} aria-hidden />
}
