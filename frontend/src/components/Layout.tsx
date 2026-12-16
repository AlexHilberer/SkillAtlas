import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, Outlet, useSearch } from '@tanstack/react-router'
import { useEffect } from 'react'
import { api } from '../api'
import { onlyFilters, storeFilters, useChange, type Search } from '../navigation'
import { SettingsDrawer } from '../settings/SettingsDrawer'
import { FilterBar } from './FilterBar'
import { Icon } from './Icon'
import { JobPanel } from './JobPanel'

export function Layout() {
  const search = useSearch({ from: '__root__' })
  const { job, settings } = search
  const change = useChange()
  const qc = useQueryClient()
  const me = useQuery({ queryKey: ['me'], queryFn: api.me }).data
  const review = useQuery({ queryKey: ['review'], queryFn: api.review }).data
  const open = (review?.pending.length ?? 0) + (review?.duplicates.length ?? 0)
  useEffect(() => storeFilters(search), [search])
  const keep = (old: Search) => onlyFilters(old)
  const tab = 'border-b border-transparent py-1 font-mono text-xs text-muted hover:text-ink'
  const active = { className: '!border-market-text !text-ink' }
  return (
    <div className="min-h-screen">
      <header className="sticky top-0 z-30 border-b border-line bg-page/90 backdrop-blur">
        <div className="mx-auto flex max-w-[92rem] items-center gap-5 px-4 py-3 md:gap-8 md:px-8">
          <Link to="/" search={keep} className="num text-[15px] !font-semibold">SKILL<span className="text-market-text">ATLAS</span></Link>
          <nav aria-label="Main" className="flex gap-4 md:gap-6">
            <Link to="/" search={keep} className={tab} activeProps={active} activeOptions={{ exact: true, includeSearch: false }}>Overview</Link>
            <Link to="/deep-dive" search={keep} className={tab} activeProps={active} activeOptions={{ includeSearch: false }}>Deep dive</Link>
          </nav>
          <div className="ml-auto flex items-center gap-1">
            <button className="relative p-2 text-muted hover:bg-surface-2 hover:text-ink" aria-label={`Settings${open ? `, ${open} to review` : ''}`} title="Profile, companies, searches and review"
                    onClick={() => change({ settings: 'profile' })}><Icon name="settings" className="size-5" />
              {open > 0 && <span className="absolute right-0 top-0 bg-market-text px-1 font-mono text-[10px] font-bold text-page">{open}</span>}</button>
            {me?.enabled && <button className="p-2 text-muted hover:bg-surface-2 hover:text-ink" aria-label="Log out" title="Log out"
                                    onClick={() => void api.logout().then(() => qc.setQueryData(['me'], null))}><Icon name="logout" className="size-5" /></button>}
          </div>
        </div>
      </header>
      <FilterBar />
      <main><Outlet /></main>
      <footer className="mx-auto max-w-[92rem] px-4 py-10 text-xs text-faint md:px-8">
        Boundaries © EuroGraphics (GISCO) and geoBoundaries. Town coordinates from GeoNames, CC BY 4.0.
      </footer>
      {job !== undefined && <JobPanel key={job} id={job} onClose={() => change({ job: undefined })} />}
      {settings && <SettingsDrawer tab={settings} onTab={t => change({ settings: t })} onClose={() => change({ settings: undefined })} />}
    </div>
  )
}
