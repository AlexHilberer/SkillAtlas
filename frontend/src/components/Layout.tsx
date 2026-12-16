import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, Outlet } from '@tanstack/react-router'
import { api } from '../api'
import { Icon } from './Icon'

const NAV = [
  { to: '/', label: 'Overview', icon: 'overview' }, { to: '/roles', label: 'Roles', icon: 'roles' }, { to: '/jobs', label: 'Jobs for me', icon: 'jobs' },
  { to: '/profile', label: 'My profile', icon: 'profile' }, { to: '/companies', label: 'Companies', icon: 'companies' },
  { to: '/review', label: 'Review', icon: 'review' }, { to: '/settings', label: 'Searches', icon: 'settings' },
] as const

export function Layout() {
  const review = useQuery({ queryKey: ['review'], queryFn: api.review }).data
  const open = (review?.pending.length ?? 0) + (review?.duplicates.length ?? 0)
  const me = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const qc = useQueryClient()
  return (
    <div className="min-h-screen md:pl-56">
      <nav aria-label="Main" className="flex gap-1 overflow-x-auto border-b border-line bg-surface px-2 py-2
                      md:fixed md:inset-y-0 md:left-0 md:w-56 md:flex-col md:border-b-0 md:border-r md:px-3 md:py-5">
        <div className="hidden items-center gap-2.5 px-2 pb-5 md:flex"><img src="/icon.svg" alt="" className="size-8" /><span className="font-semibold">SkillAtlas</span></div>
        {NAV.map(n => (
          <Link key={n.to} to={n.to} activeOptions={{ exact: n.to === '/', includeSearch: false }}
                className="flex shrink-0 items-center gap-2.5 rounded-lg px-2.5 py-2 text-sm text-muted hover:text-ink"
                activeProps={{ className: 'bg-surface-2 !text-ink' }}>
            <Icon name={n.icon} />{n.label}
            {n.to === '/review' && open > 0 && <span className="badge ml-auto bg-warn/15 text-warn">{open}</span>}
          </Link>))}
        {me?.enabled && (
          <button className="mt-auto flex items-center gap-2.5 px-2.5 py-2 text-sm text-muted hover:text-ink"
                  onClick={() => void api.logout().then(() => qc.setQueryData(['me'], null))}><Icon name="logout" />Log out</button>)}
      </nav>
      <main className="mx-auto max-w-6xl p-3 md:p-6"><Outlet /></main>
    </div>
  )
}
