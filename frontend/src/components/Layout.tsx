import { useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, Outlet, useRouterState, useSearch } from '@tanstack/react-router'
import { useEffect, useRef } from 'react'
import { api } from '../api'
import { lang, setLang, t } from '../i18n'
import { onlyFilters, storeFilters, useChange, type Search } from '../navigation'
import { SelectionProvider } from '../pages/deepdive/selection'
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
  const top = useRef<HTMLDivElement>(null)
  const page = useRouterState({ select: s => s.location.pathname })
  // On a narrow screen the main navigation scrolls, so the open page is brought into view.
  useEffect(() => {
    const show = () => document.querySelector('header nav [aria-current=page]')?.scrollIntoView({ inline: 'center', block: 'nearest' })
    show()
    void document.fonts.ready.then(show)
  }, [page])
  // Bars further down stick right below the header and filters, whose height changes with the active filters.
  useEffect(() => {
    const block = top.current!
    const observer = new ResizeObserver(() => document.documentElement.style.setProperty('--top', `${block.offsetHeight}px`))
    observer.observe(block)
    return () => observer.disconnect()
  }, [])
  useEffect(() => storeFilters(search), [search])
  const keep = (old: Search) => onlyFilters(old)
  const tab = 'shrink-0 whitespace-nowrap border-b border-transparent py-1 font-mono text-[11px] text-muted hover:text-ink sm:text-xs'
  const active = { className: '!border-market-text !text-ink' }
  return (
    <div className="min-h-screen">
      <div ref={top} className="sticky top-0 z-30">
      <header className="border-b border-line bg-page/90 backdrop-blur">
        <div className="mx-auto flex max-w-[92rem] flex-wrap items-center gap-x-2 gap-y-1 px-3 py-2 sm:flex-nowrap sm:gap-5 sm:px-4 sm:py-3 md:gap-8 md:px-8">
          <Link to="/" search={keep} className="num text-[13px] !font-semibold sm:text-[15px]">SKILL<span className="text-market-text">ATLAS</span></Link>
          <nav aria-label={t('Main')} className="order-last flex w-full min-w-0 gap-4 overflow-x-auto sm:order-none sm:w-auto sm:gap-4 md:gap-6">
            <Link to="/" search={keep} className={tab} activeProps={active} activeOptions={{ exact: true, includeSearch: false }}>{t('Overview')}</Link>
            <Link to="/deep-dive" search={keep} className={tab} activeProps={active} activeOptions={{ includeSearch: false }}>{t('Deep dive')}</Link>
            <Link to="/employers" search={keep} className={tab} activeProps={active} activeOptions={{ includeSearch: false }}>{t('Employers')}</Link>
          </nav>
          <div className="ml-auto flex shrink-0 items-center sm:gap-1">
            <div className="flex font-mono text-xs sm:mr-1" role="group" aria-label={t('Language')}>{(['de', 'en'] as const).map(l => (
              <button key={l} aria-pressed={lang === l} className={`px-0.5 py-2 sm:px-1.5 ${lang === l ? 'text-ink' : 'text-faint hover:text-muted'}`} onClick={() => lang !== l && setLang(l)}>{l.toUpperCase()}</button>))}</div>
            <button className="relative p-1.5 text-muted sm:p-2 hover:bg-surface-2 hover:text-ink" aria-label={open ? t('Settings, {n} to review', { n: open }) : t('Settings')} title={t('Profile, companies, searches and review')}
                    onClick={() => change({ settings: 'profile' })}><Icon name="settings" className="size-5" />
              {open > 0 && <span className="absolute right-0 top-0 bg-market-text px-1 font-mono text-[10px] font-bold text-page">{open}</span>}</button>
            {me?.enabled && <button className="p-1.5 text-muted sm:p-2 hover:bg-surface-2 hover:text-ink" aria-label={t('Log out')} title={t('Log out')}
                                    onClick={() => void api.logout().then(() => qc.setQueryData(['me'], null))}><Icon name="logout" className="size-5" /></button>}
          </div>
        </div>
      </header>
      <FilterBar />
      </div>
      <SelectionProvider><main className="pb-16"><Outlet /></main></SelectionProvider>
      {job !== undefined && <JobPanel key={job} id={job} onClose={() => change({ job: undefined })} />}
      {settings && <SettingsDrawer tab={settings} onTab={t => change({ settings: t })} onClose={() => change({ settings: undefined })} />}
    </div>
  )
}
