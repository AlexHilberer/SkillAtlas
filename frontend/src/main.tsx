import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { createRootRoute, createRoute, createRouter, RouterProvider } from '@tanstack/react-router'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import '@fontsource-variable/inter'
import './index.css'
import { api, type JobQuery } from './api'
import { Layout } from './components/Layout'
import { Companies, CompanyPage } from './pages/Companies'
import { JobPage } from './pages/JobPage'
import { Jobs } from './pages/Jobs'
import { Overview } from './pages/Overview'
import { ProfilePage } from './pages/Profile'
import { ReviewPage } from './pages/Review'
import { Roles } from './pages/Roles'
import { SearchesPage } from './pages/Searches'

const NUMBERS = ['role_id', 'city_id', 'days', 'company_id', 'skill_id', 'offset'] as const
const TEXTS = ['country', 'seniority', 'industry', 'working_model', 'language', 'q', 'qualification', 'sort'] as const

function jobQuery(s: Record<string, unknown>): JobQuery {
  const out: JobQuery = {}
  for (const k of NUMBERS) if (Number.isInteger(Number(s[k] ?? NaN))) out[k] = Number(s[k])
  for (const k of TEXTS) if (s[k] !== undefined && s[k] !== '') out[k] = String(s[k])
  return out
}

const root = createRootRoute({ component: Layout, notFoundComponent: () => <p className="card text-sm">This page does not exist.</p> })
const routes = [
  createRoute({ getParentRoute: () => root, path: '/', component: Overview }),
  createRoute({ getParentRoute: () => root, path: '/roles', component: Roles, validateSearch: jobQuery }),
  createRoute({ getParentRoute: () => root, path: '/jobs', component: Jobs, validateSearch: jobQuery }),
  createRoute({ getParentRoute: () => root, path: '/jobs/$id', component: JobPage }),
  createRoute({ getParentRoute: () => root, path: '/profile', component: ProfilePage }),
  createRoute({ getParentRoute: () => root, path: '/companies', component: Companies }),
  createRoute({ getParentRoute: () => root, path: '/companies/$id', component: CompanyPage }),
  createRoute({ getParentRoute: () => root, path: '/review', component: ReviewPage }),
  createRoute({ getParentRoute: () => root, path: '/settings', component: SearchesPage }),
]
const router = createRouter({ routeTree: root.addChildren(routes), scrollRestoration: true })
declare module '@tanstack/react-router' { interface Register { router: typeof router } }

function App() {
  const me = useQuery({ queryKey: ['me'], queryFn: api.me, retry: false, staleTime: 60000 })
  if (me.isPending) return null
  if (me.isError || me.data === null) return (
    <main className="grid min-h-screen place-items-center p-4">
      <div className="card w-full max-w-sm text-center">
        <img src="/icon.svg" alt="" className="mx-auto size-12" /><h1 className="mt-3 text-xl font-semibold">SkillAtlas</h1>
        {me.isError ? <p role="alert" className="mt-4 text-sm text-bad">The server cannot be reached. Reload the page in a moment.</p>
          : <a href="/auth/login" className="btn mt-5 w-full">Log in</a>}
      </div>
    </main>)
  return <RouterProvider router={router} />
}

createRoot(document.getElementById('root')!).render(
  <StrictMode><QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { staleTime: 30000, retry: 1 } } })}><App /></QueryClientProvider></StrictMode>,
)
