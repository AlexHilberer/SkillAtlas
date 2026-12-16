import type { Category, Job, Qualification, Status } from './api'

export const LANGUAGES: Record<string, string> = {
  de: 'German', en: 'English', fr: 'French', lb: 'Luxembourgish', nl: 'Dutch', it: 'Italian', es: 'Spanish', pl: 'Polish', pt: 'Portuguese',
}
/** "en+de/fr" becomes "English + German or French". */
export const languageSet = (set: string) => {
  const names = set.split('+').map(part => part.split('/').map(code => LANGUAGES[code] ?? code).join(' or '))
  return set === 'none' ? 'Not stated' : names.length > 1 ? names.join(' + ') : set.includes('/') ? names[0] : `${names[0]} only`
}
export const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2']
export const SENIORITY: Record<string, string> = { intern: 'Intern', junior: 'Junior', mid: 'Mid-level', senior: 'Senior', lead: 'Lead' }
export const EDUCATION: Record<string, string> = { vocational: 'Vocational training', bachelor: 'Bachelor', master: 'Master', phd: 'PhD' }
export const JOB_TYPES: Record<string, string> = {
  data_engineering: 'Data engineering', ai: 'AI and ML', analytics: 'BI and analysis', data: 'Data management', cloud: 'Cloud and IT operations',
  software: 'Software', engineering: 'Other engineering', consulting: 'Consulting and management', other: 'Other',
}
export const WORKING: Record<string, string> = { remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' }
export const EMPLOYMENT: Record<string, string> = {
  permanent: 'Permanent', temporary: 'Temporary', freelance: 'Freelance', internship: 'Internship', working_student: 'Working student',
  apprenticeship: 'Apprenticeship', full_time: 'Full-time', part_time: 'Part-time', flexible: 'Full or part-time',
}
const SITES: Record<string, string> = { linkedin: 'LinkedIn', indeed: 'Indeed' }
export const siteName = (site: string) => SITES[site] ?? site.charAt(0).toUpperCase() + site.slice(1)
export const CATEGORIES: Record<Category, string> = {
  platform: 'Cloud and data platforms', database: 'Storage and databases', bi: 'BI and analysis', pipeline: 'Data engineering', ai: 'ML and AI',
  devops: 'DevOps and infrastructure', language: 'Programming languages', other: 'Other',
}
export const STATUS: Record<Status, { label: string; hint: string }> = {
  open: { label: 'Online', hint: 'Seen on a job board in the last 30 days' },
  offline: { label: 'Offline', hint: 'Not seen for 30 days, so it is assumed to be offline' },
  retired: { label: 'Retired', hint: 'You marked it as no longer available' },
}
export const industryName = (name: string | null) => !name || name === 'none' ? 'Industry not set' : name
export const KINDS = { technical: 'Technical', tool: 'Tool or platform', methodology: 'Method', soft: 'General skill' } as const
export const QUALIFICATION: Record<Qualification, { label: string; hint: string; className: string }> = {
  qualified: { label: 'Qualified', hint: 'You have at least 60% of the required skills and meet the language, experience and degree requirements', className: 'border-you/60 text-you-text' },
  stretch: { label: 'Stretch', hint: 'You have at least 40% of the required skills, with at most one other gap', className: 'border-market/60 text-market-text' },
  not_yet: { label: 'Not yet', hint: 'Too many required skills or conditions are missing', className: 'border-unfit/70 text-unfit-text' },
  unclear: { label: 'Unclear', hint: 'The posting names fewer than three skills, so it cannot be judged', className: 'border-faint/60 text-muted' },
}

export const shortDay = (iso: string) => new Date(iso).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
export const percent = (part: number, whole: number) => !whole ? '–' : part > 0 && part / whole < .005 ? '<1%' : `${Math.round(100 * part / whole)}%`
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

/** Links come from job boards, so only web addresses are accepted. */
export const safeUrl = (url: string | null | undefined) => url && /^https?:\/\//i.test(url) ? url : undefined

const AGO = new Intl.RelativeTimeFormat('en', { numeric: 'auto' })
/** "yesterday", "5 days ago" or "2 weeks ago". */
export function ago(date: string) {
  const days = Math.max(0, Math.floor((Date.now() - Date.parse(date)) / 86_400_000))
  return days < 14 ? AGO.format(-days, 'day') : days < 60 ? AGO.format(-Math.round(days / 7), 'week') : AGO.format(-Math.round(days / 30), 'month')
}

const AND = new Intl.ListFormat('en', { type: 'conjunction' })
/** What I have and what is missing for a job, as sentences. */
export function match(j: Job): { have?: string; missing?: string } {
  const have = j.matched?.length ?? 0, missing = j.missing ?? [], gaps = (j.gaps ?? []).map(gapText), all = have + missing.length
  const names = missing.length > 4 ? [...missing.slice(0, 3), `${missing.length - 3} more`] : missing
  return {
    have: !all ? undefined : missing.length ? `You have ${have} of the ${all} skills.` : all === 1 ? 'You have the one skill it asks for.' : `You have all ${all} skills.`,
    missing: [names.length && `Missing: ${AND.format(names)}.`, gaps.length && `It also asks for ${AND.format(gaps)}.`].filter(Boolean).join(' ') || undefined,
  }
}

/** One line with place, level, and working model. */
export function facts(j: Job) {
  return [j.cities?.map(c => c === 'Unspecified' ? 'Town not stated' : c).join(', '), j.seniority && SENIORITY[j.seniority],
          j.working_model && WORKING[j.working_model]].filter(Boolean).join(' · ')
}
