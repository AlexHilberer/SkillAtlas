import type { Job, Qualification } from './api'

export const LANGUAGES: Record<string, string> = {
  de: 'German', en: 'English', fr: 'French', lb: 'Luxembourgish', nl: 'Dutch', it: 'Italian', es: 'Spanish', pl: 'Polish', pt: 'Portuguese',
}
export const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2']
export const SENIORITY: Record<string, string> = { intern: 'Intern', junior: 'Junior', mid: 'Mid-level', senior: 'Senior', lead: 'Lead', executive: 'Executive' }
export const EDUCATION: Record<string, string> = { vocational: 'Vocational training', bachelor: 'Bachelor', master: 'Master', phd: 'PhD' }
export const WORKING: Record<string, string> = { remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' }
export const EMPLOYMENT: Record<string, string> = {
  permanent: 'Permanent', temporary: 'Temporary', freelance: 'Freelance', internship: 'Internship', working_student: 'Working student',
  apprenticeship: 'Apprenticeship', full_time: 'Full-time', part_time: 'Part-time', flexible: 'Full or part-time',
}
export const SITES: Record<string, string> = { linkedin: 'LinkedIn', indeed: 'Indeed' }
export const KINDS = { technical: 'Technical', tool: 'Tool or platform', methodology: 'Method', soft: 'General skill' } as const
export const QUALIFICATION: Record<Qualification, { label: string; hint: string; className: string }> = {
  qualified: { label: 'Qualified', hint: 'You have at least 60% of the required skills and meet the language, experience and degree requirements', className: 'bg-good/15 text-good' },
  stretch: { label: 'Stretch', hint: 'You have at least 40% of the required skills, with at most one other gap', className: 'bg-warn/15 text-warn' },
  not_yet: { label: 'Not yet', hint: 'Too many required skills or conditions are missing', className: 'bg-surface-2 text-muted' },
  unclear: { label: 'Unclear', hint: 'The posting names fewer than three skills, so it cannot be judged', className: 'bg-surface-2 text-faint' },
}

export const percent = (part: number, whole: number) => whole ? `${Math.round(100 * part / whole)}%` : '–'
export const day = (iso: string | null) => iso ? new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }) : '–'
export const size = (bytes: number) => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e3)} KB`
export const plural = (n: number, word: string) => `${n.toLocaleString('en')} ${word}${n === 1 ? '' : 's'}`

export function gapText(gap: string) {
  const [kind, value] = gap.split(':')
  if (kind === 'language') {
    const [code, level] = value.split(' ')
    return `${LANGUAGES[code] ?? code}${level ? ` ${level}` : ''}`
  }
  return kind === 'experience' ? `${value}+ years of experience` : `${EDUCATION[value] ?? value} degree`
}

export function salary(j: Pick<Job, 'salary_min' | 'salary_max' | 'salary_source'>) {
  if (!j.salary_min) return null
  const k = (n: number) => `${Math.round(n / 1000)}k`
  const range = j.salary_max && j.salary_max !== j.salary_min ? `€${k(j.salary_min)}–${k(j.salary_max)}` : `€${k(j.salary_min)}`
  return j.salary_source === 'estimated' ? `${range} (estimate)` : range
}

/** Links come from job boards, so only web addresses are accepted. */
export const safeUrl = (url: string | null | undefined) => url && /^https?:\/\//i.test(url) ? url : undefined

/** One line with place, role, level, working model, salary and date. */
export function facts(j: Job) {
  return [j.cities?.map(c => c === 'Unspecified' ? 'City not stated' : c).join(', '), j.role !== 'Other' && j.role, j.seniority && SENIORITY[j.seniority], j.working_model && WORKING[j.working_model], salary(j),
          j.date_posted ? `posted ${day(j.date_posted)}` : `found ${day(j.first_seen)}`].filter(Boolean).join(' · ')
}
