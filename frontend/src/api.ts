// Typed client for the API.
export type Importance = 'required' | 'alternative' | 'preferred' | 'unspecified'
export type Kind = 'technical' | 'tool' | 'methodology' | 'soft'
export type Qualification = 'qualified' | 'stretch' | 'not_yet' | 'unclear'
export type Status = 'open' | 'offline' | 'retired'
export type Category = 'platform' | 'database' | 'bi' | 'pipeline' | 'ai' | 'devops' | 'language' | 'other'
type Count = { name: string; jobs: number }
export type Filters = {
  searches: Count[]; sites: Count[]; industries: Count[]; cities: { id: number; name: string; country: string; jobs: number }[]
  skills: { id: number; name: string; jobs: number }[]; languages: Count[]
}
/** The filter of both pages. */
export type JobQuery = {
  days?: number; searches?: string[]; sites?: string[]; industries?: string[]; cities?: number[]; languages?: string[]; skills?: number[]
  seniority?: string; working_model?: string
}
export type JobList = JobQuery & { q?: string; status?: Status; sort?: string; company_id?: number; offset?: number; limit?: number }
export type Language = { language: string; level: string | null; importance: Importance }
export type Job = {
  id: number; title: string; company_id: number | null; company: string | null; industry: string | null
  seniority: string | null; years_min: number | null; years_max: number | null; education: string | null
  employment_type: string | null; workload: string | null; working_model: string | null
  salary_min: number | null; salary_max: number | null; salary_source: string | null; ad_language: string | null
  posted_on: string; first_seen: string; last_seen: string; status: Status; sites: string[]
  score: number | null; qualification: Qualification | null; gaps: string[] | null; matched: string[] | null; missing: string[] | null
  required_coverage: number | null; similarity: number | null; cities: string[] | null; languages: Language[] | null
}
export type JobDetail = Job & {
  text: string | null; responsibilities: string[]
  sources: { id: number; site: string; url: string; first_seen: string; last_seen: string; match_rule: string; score: number | null; splittable: boolean }[]
  skills: { id: number; name: string; kind: Kind; category: Category | null; importance: Importance; known: boolean }[]
}
export type SkillDemand = { id: number; name: string; kind: Kind; category: Category | null; jobs: number; required: number; known: boolean }
export type CityJobs = { id: number; name: string; country: string; lat: number; lon: number; jobs: number; companies: number; ages: number[] }
export type Overview = {
  days: number; sample: number; daily: { date: string; jobs: number }[]; skills: SkillDemand[]; platforms: SkillDemand[]
  kpis: { jobs: number; open: number; companies: number; repeated_ads: number; week: number; week_before: number; tracking_since: string | null; updated_at: string | null }
  cities: CityJobs[]; without_place: number
}
export type DeepDive = {
  total: number; skills: SkillDemand[]; general: SkillDemand[]; links: { a: number; b: number; jobs: number }[]; network_skills: number
  gaps: { id: number; name: string; required: number; unlocks: number }[]; qualification: { name: Qualification; jobs: number }[]
  tasks: Count[]; platform_industry: { platform: string; industry: string; jobs: number }[]; industries: Count[]
  languages: { language: string; required: number; alternative: number; preferred: number; usual_level: string | null }[]
  seniority: Unset[]; education: Unset[]; working_model: Unset[]; years: { name: number | null; jobs: number }[]
  salary: { low: number | null; high: number | null; jobs: number }
}
type Unset = { name: string | null; jobs: number }
export type History = { step: 'week' | 'month'; tracking_since: string | null; points: { date: string; jobs: number }[] }
export type Trend = { name: string; weeks: { week: string; total: number; jobs: number; approximate?: boolean }[] }
export type Run = {
  id: number; started_at: string; finished_at: string | null; status: string; error: string | null; counts: Record<string, number>
  llm_tokens: number; embedding_tokens: number; sites: Record<string, { ok: number; problem: number; rows: number; errors: string[] }>
}
export type Pipeline = {
  sources: { site: string; jobs: number; repeated: number; waiting: number }[]; status: { name: Status; jobs: number }[]
  counts: { jobs: number; companies: number; skill_links: number; skills: number; learned: number; llm_tokens: number; embedding_tokens: number }
  merged_by: { rule: string; ads: number }[]; learned: { id: number; name: string; category: Category | null; jobs: number }[]; runs: Run[]
  storage: { texts: number; bytes_per_text: number; month_jobs: number; database_bytes: number; text_bytes_per_year: number; text_retention_days: number }
}
export type Profile = {
  summary: string; years_experience: number | null; education: string | null; languages: Record<string, string>; stale: boolean
  skills: { id: number; name: string; kind: Kind; jobs: number }[]
}
export type Override = { name?: string | null; industry?: string | null; size?: string | null; website?: string | null; address?: string | null; notes?: string | null }
export type Company = {
  id: number; name: string; industry: string | null; industry_source: string | null; size: string | null; revenue: string | null
  website: string | null; address: string | null; description: string | null; notes: string | null; jobs: number; cities: string[] | null
}
export type CompanyDetail = Omit<Company, 'jobs' | 'cities'> & {
  scraped: Override & { industry_raw: string | null }; override: Override; aliases: string[]; skills: { name: string; jobs: number }[]
}
export type Decision = { term: string; display: string; verdict: string; target: string | null; kind: Kind | null; confidence: number; postings: number; status: string; decided_by: string }
export type Duplicate = {
  posting_a: number; posting_b: number; text_similarity: number; cosine: number | null; title_a: string; title_b: string
  company_a: string | null; company_b: string | null; language_a: string | null; language_b: string | null
}
export type Review = { pending: Decision[]; learned: Decision[]; noise: Decision[]; duplicates: Duplicate[] }
export type SearchRole = { id: number; term: string; enabled: boolean }
export type SearchLocation = { id: number; name: string; linkedin_location: string; indeed_country: string; indeed_location: string | null; radius_km: number; enabled: boolean }
export type Searches = { roles: SearchRole[]; locations: SearchLocation[] }
export type Me = { enabled: boolean; user: { name: string | null; email: string | null } | null }

async function req<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method, headers: { 'X-Requested-With': 'SkillAtlas', ...(body === undefined ? {} : { 'Content-Type': 'application/json' }) },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) {
    const detail = await res.json().then(j => typeof j.detail === 'string' ? j.detail : j.detail?.[0]?.msg, () => null)
    throw new Error(detail ?? `The server answered with ${res.status}`)
  }
  return res.json()
}

const qs = (p: Record<string, string | number | (string | number)[] | undefined>) => {
  const s = new URLSearchParams()
  for (const [k, v] of Object.entries(p)) {
    if (Array.isArray(v)) v.forEach(x => s.append(k, String(x)))
    else if (v !== undefined && v !== '') s.set(k, String(v))
  }
  return s.size ? `?${s}` : ''
}
const term = (t: string) => t.split('/').map(encodeURIComponent).join('/')

export const api = {
  me: async (): Promise<Me | null> => {
    const res = await fetch('/api/auth/me')
    if (res.status === 401) return null
    if (!res.ok) throw new Error(`The server answered with ${res.status}`)
    return res.json()
  },
  logout: () => req('POST', '/auth/logout'),
  overview: (q: JobQuery) => req<Overview>('GET', `/api/overview${qs(q)}`),
  history: (q: JobQuery, years: number) => req<History>('GET', `/api/history${qs({ ...q, years })}`),
  filters: () => req<Filters>('GET', '/api/filters'),
  deepdive: (q: JobQuery) => req<DeepDive>('GET', `/api/deepdive${qs(q)}`),
  pipeline: () => req<Pipeline>('GET', '/api/pipeline'),
  trend: (id: number) => req<Trend>('GET', `/api/trend/${id}`),
  recommendations: (q: JobQuery) => req<Job[]>('GET', `/api/recommendations${qs(q)}`),
  jobs: (q: JobList) => req<{ total: number; jobs: Job[] }>('GET', `/api/jobs${qs(q)}`),
  job: (id: number) => req<JobDetail>('GET', `/api/jobs/${id}`),
  setStatus: (id: number, action: 'retire' | 'reopen') => req<JobDetail>('POST', `/api/jobs/${id}/${action}`),
  mergeJobs: (keep: number, drop: number) => req('POST', `/api/jobs/${keep}/merge/${drop}`),
  different: (a: number, b: number) => req('POST', `/api/duplicates/${a}/${b}/different`),
  split: (id: number) => req('POST', `/api/sources/${id}/split`),
  companies: (q: { q?: string; industry?: string }) => req<{ companies: Company[]; industries: string[] }>('GET', `/api/companies${qs(q)}`),
  company: (id: number) => req<CompanyDetail>('GET', `/api/companies/${id}`),
  saveCompany: (id: number, body: Override) => req<CompanyDetail>('PUT', `/api/companies/${id}`, body),
  mergeCompanies: (keep: number, drop: number) => req('POST', `/api/companies/${keep}/merge/${drop}`),
  profile: () => req<Profile>('GET', '/api/profile'),
  saveProfile: (body: Pick<Profile, 'summary' | 'years_experience' | 'education' | 'languages'>) => req<Profile>('PUT', '/api/profile', body),
  addSkill: (name: string, kind: Kind) => req<Profile>('POST', '/api/profile/skills', { name, kind }),
  removeSkill: (id: number) => req<Profile>('DELETE', `/api/profile/skills/${id}`),
  dictionary: (q: string) => req<{ id: number; name: string; kind: Kind; jobs: number }[]>('GET', `/api/dictionary${qs({ q })}`),
  review: () => req<Review>('GET', '/api/review'),
  accept: (t: string, body: { target: string; kind: Kind }) => req<Review>('POST', `/api/decisions/${term(t)}/accept`, body),
  reject: (t: string) => req<Review>('POST', `/api/decisions/${term(t)}/reject`),
  searches: () => req<Searches>('GET', '/api/searches'),
  saveSearch: (kind: 'roles' | 'locations', id: number | null, body: unknown) => req<Searches>(id ? 'PUT' : 'POST', `/api/searches/${kind}${id ? `/${id}` : ''}`, body),
  deleteSearch: (kind: 'roles' | 'locations', id: number) => req<Searches>('DELETE', `/api/searches/${kind}/${id}`),
}
