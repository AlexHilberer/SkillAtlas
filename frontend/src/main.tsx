import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { createRootRoute, createRoute, createRouter, redirect, RouterProvider } from '@tanstack/react-router'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/geist'
import '@fontsource-variable/geist-mono'
import './index.css'
import { api } from './api'
import { Layout } from './components/Layout'
import { t } from './i18n'
import { readSearch, restoreFilters } from './navigation'
import { DeepDivePage } from './pages/DeepDive'
import { EmployersPage } from './pages/Employers'
import { DEFAULT_TAB } from './pages/deepdive/tabs'
import { OverviewPage } from './pages/Overview'

restoreFilters()
const root = createRootRoute({ component: Layout, validateSearch: readSearch, notFoundComponent: () => <p className="card m-6 text-sm">{t('This page does not exist.')}</p> })
const router = createRouter({
  routeTree: root.addChildren([
    createRoute({ getParentRoute: () => root, path: '/', component: OverviewPage }),
    createRoute({ getParentRoute: () => root, path: '/deep-dive', beforeLoad: ({ search }) => { throw redirect({ to: '/deep-dive/$tab', params: { tab: DEFAULT_TAB }, search, replace: true }) } }),
    createRoute({ getParentRoute: () => root, path: '/deep-dive/$tab', component: DeepDivePage }),
    createRoute({ getParentRoute: () => root, path: '/employers', component: EmployersPage }),
  ]),
  scrollRestoration: true,
})
declare module '@tanstack/react-router' { interface Register { router: typeof router } }

const LOGIN_ERRORS: Record<string, string> = { login: t('The login did not work. Please try again.'), not_allowed: t('This account has no access.') }

function App() {
  const me = useQuery({ queryKey: ['me'], queryFn: api.me, retry: false, staleTime: 60000 })
  if (me.isPending) return null
  if (me.isError || me.data === null) {
    const error = LOGIN_ERRORS[new URLSearchParams(location.search).get('error') ?? '']
    return (
      <main className="grid h-dvh place-items-center overflow-hidden p-4">
        <div className="w-full max-w-sm text-center">
          <h1 className="num text-4xl">SKILL<span className="text-market-text">ATLAS</span></h1>
          {me.isError ? <p role="alert" className="mt-6 text-sm text-bad">{t('The server cannot be reached. Reload the page in a moment.')}</p>
            : <>{error && <p role="alert" className="mt-6 text-sm text-bad">{error}</p>}<a href="/auth/login" className="btn mt-8 w-full py-2.5">{t('Log in')}</a></>}
        </div>
      </main>)
  }
  return <RouterProvider router={router} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { staleTime: 30000, retry: 1 } } })}><App /></QueryClientProvider></StrictMode>,
)
