import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, Outlet, useSearch } from '@tanstack/react-router'
import { api } from '../api'
import { useChange } from '../navigation'
import { SettingsDrawer } from '../settings/SettingsDrawer'
import { Icon } from './Icon'
import { JobPanel } from './JobPanel'

export function Layout() {
  const { job, settings } = useSearch({ from: '__root__' })
  const change = useChange()
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const review = useQuery({ queryKey: ['review'], queryFn: api.review }).data
  const open = (review?.pending.length ?? 0) + (review?.duplicates.length ?? 0)
  const tab = 'border-b-2 border-transparent px-1 py-1 text-sm text-muted hover:text-ink'
  const active = { className: '!border-market-text !text-ink' }
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-line bg-page/85 backdrop-blur">
        <div className="mx-auto flex max-w-[88rem] items-center gap-5 px-4 py-3 md:px-8">
          <Link to="/" className="font-display text-2xl leading-none">Skill<i className="text-market-text">Atlas</i></Link>
          <nav aria-label="Main" className="flex gap-4">
            <Link to="/" className={tab} activeProps={active} activeOptions={{ exact: true, includeSearch: false }}>Overview</Link>
            <Link to="/deep-dive" className={tab} activeProps={active} activeOptions={{ includeSearch: false }}>Deep dive</Link>
          </nav>
          <div className="ml-auto flex items-center gap-1">
            <button className="relative rounded-full p-2 text-muted hover:bg-surface-2 hover:text-ink" aria-label={`Settings${open ? `, ${open} to review` : ''}`} title="Profile, companies, searches and review"
                    onClick={() => change({ settings: 'profile' })}><Icon name="settings" className="size-5" />
              {open > 0 && <span className="absolute right-0 top-0 rounded-full bg-market-text px-1.5 text-[10px] font-bold text-page">{open}</span>}</button>
            {me?.enabled && <button className="rounded-full p-2 text-muted hover:bg-surface-2 hover:text-ink" aria-label="Log out" title="Log out"
                                    onClick={() => void api.logout().then(() => qc.setQueryData(['me'], null))}><Icon name="logout" className="size-5" /></button>}
          </div>
        </div>
      </header>
      <main><Outlet /></main>
      <footer className="mx-auto max-w-[88rem] px-4 py-10 text-xs text-faint md:px-8">
        Boundaries © EuroGraphics (GISCO) and geoBoundaries. Town coordinates from GeoNames, CC BY 4.0.
      </footer>
      {job !== undefined && <JobPanel key={job} id={job} onClose={() => change({ job: undefined })} />}
      {settings && <SettingsDrawer tab={settings} onTab={t => change({ settings: t })} onClose={() => change({ settings: undefined })} />}
    </div>
  )
}
