// Typed client for the API.
export type Importance = 'required' | 'alternative' | 'preferred' | 'unspecified'
export type Kind = 'technical' | 'tool' | 'methodology' | 'soft'
export type Qualification = 'qualified' | 'stretch' | 'not_yet' | 'unclear'
export type Status = 'open' | 'offline' | 'retired'
export type Category = 'platform' | 'database' | 'bi' | 'pipeline' | 'ai' | 'devops' | 'language' | 'other'
type Count = { name: string; jobs: number }
export type Filters = {
  searches: (Count & { place: string | null; term: string | null })[]; sites: Count[]; industries: Count[]; cities: { id: number; name: string; country: string; jobs: number }[]
  skills: { id: number; name: string; jobs: number }[]; languages: Count[]
}
/** The filter of both pages. */
export type JobQuery = {
  days?: number; searches?: string[]; sites?: string[]; industries?: string[]; cities?: number[]; languages?: string[]; skills?: number[]
  seniority?: string; working_model?: string
}
export type JobList = JobQuery & SelectionQuery & { q?: string; sort?: string; company_id?: number; field?: Field; country?: Country; offset?: number; limit?: number }
export type Language = { language: string; level: string | null; importance: Importance }
export type Job = {
  id: number; title: string; company_id: number | null; company: string | null; industry: string | null
  seniority: string | null; years_min: number | null; years_max: number | null; education: string | null
  employment_type: string | null; workload: string | null; working_model: string | null
  ad_language: string | null
  posted_on: string; first_seen: string; last_seen: string; status: Status; dismissed: boolean; sites: string[]
  score: number | null; qualification: Qualification | null; level_fit: 'fits' | 'over' | 'under' | null; gaps: string[] | null; matched: string[] | null; missing: string[] | null
  required_coverage: number | null; similarity: number | null; cities: string[] | null; languages: Language[] | null
}
export type JobDetail = Job & {
  text: string | null; responsibilities: string[]; seniority_source: string | null; certifications: string[]
  sources: { id: number; site: string; url: string; first_seen: string; last_seen: string; match_rule: string; score: number | null; splittable: boolean }[]
  skills: { id: number; name: string; kind: Kind; category: Category | null; importance: Importance; known: boolean }[]
}
export type SkillDemand = { id: number; name: string; kind: Kind; category: Category | null; jobs: number; base: number; required: number; known: boolean }
export type CityJobs = { id: number; name: string; country: string; lat: number; lon: number; jobs: number; companies: number; ages: number[] }
export type Overview = {
  days: number; sample: number; daily: { date: string; jobs: number }[]; skills: SkillDemand[]; tools: SkillDemand[]; methods: SkillDemand[]; platforms: SkillDemand[]
  kpis: { jobs: number; open: number; companies: number; repeated_ads: number; week: number; week_before: number; tracking_since: string | null; updated_at: string | null }
  cities: CityJobs[]; without_place: number
}
/** One element of a chart. `base` counts without what is selected in the charts. */
export type ChartValue = { name: string; jobs: number; base: number }
type Chart = { total: number; items: ChartValue[] }
type Compared<T> = T & { base: number }
/** What is selected in the charts, see ChartSelection in the API. */
export type SelectionQuery = { [k in `s_${'skills' | 'industries' | 'tasks' | 'fit' | 'levels' | 'years' | 'work' | 'education' | 'language_sets' | 'job_types' | 'companies' | 'cities'}`]?: (string | number)[] } & { s_from?: string; s_to?: string }
export type CompanyOverview = { days: number; companies: {
  id: number; name: string; industry: string | null; jobs: number; per_week: number; last_posted: string; weeks: number[]
  salary_min: number | null; salary_max: number | null; salary_jobs: number; skills: SkillShare[]
  qualified: number; stretch: number; not_yet: number; score_avg: number }[]
  industry_skills: Record<string, { jobs: number; skills: (SkillShare & { others: number })[] }> }
export type Field = 'all' | 'data' | 'platform' | 'software'
export type Country = 'all' | 'lu' | 'de'
type TopSkills = Record<'skills' | 'tools' | 'methods', { id: number; name: string; jobs: number }[]>
export type Employers = { jobs: number; de: number; fr: number; en: number; english_only: number
  stacks: { name: string; jobs: number }[]; top: TopSkills; certifications: { name: string; vendor: string | null; jobs: number }[]
  employers: { id: number; name: string; industry: string | null; jobs: number; last_posted: string; qualified: number; stretch: number; score_avg: number | null
    de: number; fr: number; en: number; english_only: number; stacks: { name: string; jobs: number }[]; top: TopSkills }[] }
export type CertificationList = { jobs: number; naming: number
  vendors: { name: string | null; jobs: number; certifications: {
    id: number; name: string; origin: 'seed' | 'llm'; vendor_manual: boolean; is_general: boolean; jobs: number
    postings: { id: number; title: string; company: string | null; posted_on: string; score: number | null; qualification: Qualification | null }[] }[] }[]
  choices: { id: number; name: string; vendor: string | null }[] }
type SkillShare = { id: number; name: string; known: boolean; jobs: number; share: number }
export type DeepDive = {
  total: number; base_total: number; network_skills: number; skills: SkillDemand[]; general: SkillDemand[]; links: Compared<{ a: number; b: number; jobs: number }>[]
  gaps: { id: number; name: string; required: number; unlocks: number }[]; platform_industry: { platform: number; industry: string; jobs: number }[]
  fit: Chart; tasks: Chart; industries: Chart; levels: Chart; education: Chart; work: Chart; years: Chart; language_sets: Chart; job_types: Chart
  level_gap: { total: number; junior: number; senior: number; skills: { id: number; name: string; known: boolean; junior: number; senior: number; clear: boolean }[] }
  focus: { skills: { id: number; name: string; known: boolean; jobs: number }[]; links: { a: number; b: number; name: string; known: boolean; jobs: number }[] }
  pairs: { a: number; a_name: string; a_jobs: number; b: number; b_name: string; b_jobs: number; jobs: number; total: number }[]
  flow: Compared<{ industry: string; level: string; fit: Qualification; jobs: number }>[]
}
export type History = { step: 'week' | 'month'; tracking_since: string | null; points: { date: string; jobs: number; base: number }[] }
export type TrendLine = { key: string | number; name: string; total: number; jobs: number[] }
export type Trends = {
  step: History['step']; dates: string[]; job_types: TrendLine[]; companies: TrendLine[]
  skills: { before: number; now: number; totals: number[]; items: { id: number; name: string; known: boolean; before: number; now: number; weeks: number[]; clear: boolean }[] }
}
export type Health = {
  llm_tokens: number; embedding_tokens: number; database_bytes: number
  run: { started_at: string; status: string; error: string | null; new_jobs: number; sites: Record<string, { searches: number; problems: string[] }> } | null
}
export type Profile = {
  summary: string; years_experience: number | null; education: string | null; languages: Record<string, string>; levels: string[]; stale: boolean
  skills: { id: number; name: string; kind: Kind; focus: boolean; jobs: number }[]
}
export type Override = { name?: string | null; industry?: string | null; size?: string | null; website?: string | null; address?: string | null; notes?: string | null }
export type Company = {
  id: number; name: string; industry: string | null; industry_source: string | null; size: string | null; revenue: string | null
  website: string | null; address: string | null; description: string | null; notes: string | null; jobs: number; cities: string[] | null
}
export type CompanyDetail = Omit<Company, 'jobs' | 'cities'> & {
  scraped: Override & { industry_raw: string | null }; override: Override; aliases: string[]; skills: { name: string; jobs: number }[]
}
export type Hint = { action: string; why: string } & Record<string, string | number | null>
export type Source = { site: string; url: string | null }
export type Decision = { term: string; display: string; verdict: string; target: string | null; kind: Kind | null; confidence: number; postings: number; status: string; decided_by: string; hint: Hint }
export type Duplicate = {
  posting_a: number; posting_b: number; text_similarity: number; cosine: number | null; title_a: string; title_b: string
  company_a: string | null; company_b: string | null; language_a: string | null; language_b: string | null
  same_company: boolean; same_title: boolean; sources_a: Source[]; sources_b: Source[]; hint: Hint
}
export type OffTopic = { title_key: string; title: string; confidence: number; decided_by: string; jobs: number; avg_skills: number | null; hint: Hint }
export type LevelSuggestion = { id: number; title: string; company: string | null; level: string; years_min: number | null; sources: Source[]; hint: Hint }
export type Review = { pending: Decision[]; learned: Decision[]; noise: Decision[]; duplicates: Duplicate[]; off_topic: OffTopic[]; off_topic_pending: OffTopic[]; level_suggestions: LevelSuggestion[] }
export type TermExample = { id: number; title: string; company: string | null; before: string; match: string; after: string; sources: Source[] }
export type TitleJob = { id: number; title: string; company: string | null; start: string | null; sources: Source[] }
export type SearchRole = { id: number; term: string; enabled: boolean; sites: string[] }
export type SearchLocation = { id: number; name: string; linkedin_location: string; indeed_country: string; indeed_location: string | null; radius_km: number; enabled: boolean; sites: string[] }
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
  history: (q: JobQuery & SelectionQuery & { years: number }) => req<History>('GET', `/api/history${qs(q)}`),
  filters: () => req<Filters>('GET', '/api/filters'),
  certifications: (q: JobQuery & SelectionQuery) => req<CertificationList>('GET', `/api/certifications${qs(q)}`),
  employers: (q: JobQuery & { field: Field; country: Country; in_house: boolean }) => req<Employers>('GET', `/api/employers${qs({ ...q, in_house: String(q.in_house) })}`),
  companyOverview: (q: JobQuery & SelectionQuery) => req<CompanyOverview>('GET', `/api/companies/overview${qs(q)}`),
  deepdive: (q: JobQuery & SelectionQuery) => req<DeepDive>('GET', `/api/deepdive${qs(q)}`),
  health: () => req<Health>('GET', '/api/status'),
  trends: (q: JobQuery & SelectionQuery & { years: number }) => req<Trends>('GET', `/api/trends${qs(q)}`),
  recommendations: (q: JobQuery) => req<Job[]>('GET', `/api/recommendations${qs(q)}`),
  jobs: (q: JobList) => req<{ total: number; jobs: Job[] }>('GET', `/api/jobs${qs(q)}`),
  job: (id: number) => req<JobDetail>('GET', `/api/jobs/${id}`),
  setStatus: (id: number, action: 'retire' | 'reopen' | 'dismiss' | 'undismiss') => req<JobDetail>('POST', `/api/jobs/${id}/${action}`),
  regrade: (id: number) => req<JobDetail & { regraded: { model: boolean; tokens: number } }>('POST', `/api/jobs/${id}/regrade`),
  setCertificationVendor: (id: number, vendor: string | null) => req('PUT', `/api/certifications/${id}/vendor`, { vendor }),
  renameCertificationVendor: (current: string | null, vendor: string | null) => req('PUT', '/api/certifications/vendors', { current, vendor }),
  mergeCertification: (id: number, into: number) => req('POST', `/api/certifications/${id}/merge/${into}`),
  hideCertification: (id: number) => req('POST', `/api/certifications/${id}/hide`),
  setLevel: (id: number, seniority: string) => req<JobDetail>('PUT', `/api/jobs/${id}/level`, { seniority }),
  setIndustry: (companyId: number, industry: string | null) => req<{ industry: string | null }>('PUT', `/api/companies/${companyId}/industry`, { industry }),
  mergeJobs: (keep: number, drop: number) => req('POST', `/api/jobs/${keep}/merge/${drop}`),
  different: (a: number, b: number) => req('POST', `/api/duplicates/${a}/${b}/different`),
  split: (id: number) => req('POST', `/api/sources/${id}/split`),
  companies: (q: { q?: string; industry?: string }) => req<{ companies: Company[]; industries: string[] }>('GET', `/api/companies${qs(q)}`),
  company: (id: number) => req<CompanyDetail>('GET', `/api/companies/${id}`),
  saveCompany: (id: number, body: Override) => req<CompanyDetail>('PUT', `/api/companies/${id}`, body),
  mergeCompanies: (keep: number, drop: number) => req('POST', `/api/companies/${keep}/merge/${drop}`),
  profile: () => req<Profile>('GET', '/api/profile'),
  saveProfile: (body: Pick<Profile, 'summary' | 'years_experience' | 'education' | 'languages' | 'levels'>) => req<Profile>('PUT', '/api/profile', body),
  addSkill: (name: string, kind: Kind) => req<Profile>('POST', '/api/profile/skills', { name, kind }),
  focusSkill: (id: number, focus: boolean) => req<Profile>('PATCH', `/api/profile/skills/${id}`, { focus }),
  removeSkill: (id: number) => req<Profile>('DELETE', `/api/profile/skills/${id}`),
  dictionary: (q: string) => req<{ id: number; name: string; kind: Kind; jobs: number }[]>('GET', `/api/dictionary${qs({ q })}`),
  review: () => req<Review>('GET', '/api/review'),
  accept: (t: string, body: { target: string; kind: Kind }) => req<Review>('POST', `/api/decisions/${term(t)}/accept`, body),
  reject: (t: string) => req<Review>('POST', `/api/decisions/${term(t)}/reject`),
  examples: (t: string) => req<TermExample[]>('GET', `/api/decisions/${term(t)}/examples`),
  titleJobs: (key: string) => req<TitleJob[]>('GET', `/api/titles/${term(key)}/jobs`),
  onTopic: (key: string) => req<Review>('POST', `/api/titles/${term(key)}/on-topic`),
  hideTitle: (key: string) => req<Review>('POST', `/api/titles/${term(key)}/hide`),
  answerLevel: (id: number, answer: 'accept' | 'reject') => req<Review>('POST', `/api/jobs/${id}/level/${answer}`),
  searches: () => req<Searches>('GET', '/api/searches'),
  saveSearch: (kind: 'roles' | 'locations', id: number | null, body: unknown) => req<Searches>(id ? 'PUT' : 'POST', `/api/searches/${kind}${id ? `/${id}` : ''}`, body),
  deleteSearch: (kind: 'roles' | 'locations', id: number) => req<Searches>('DELETE', `/api/searches/${kind}/${id}`),
}
