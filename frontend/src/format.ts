import type { Category, Job, Qualification } from './api'
import { locale, t, translateData } from './i18n'

const tr = <T extends Record<string, string>>(labels: T) => Object.fromEntries(Object.entries(labels).map(([k, v]) => [k, t(v)])) as T
export const LANGUAGES: Record<string, string> = tr({
  de: 'German', en: 'English', fr: 'French', lb: 'Luxembourgish', nl: 'Dutch', it: 'Italian', es: 'Spanish', pl: 'Polish', pt: 'Portuguese',
})
/** "en+de/fr" becomes "English + German or French". */
export const languageSet = (set: string) => {
  const names = set.split('+').map(part => part.split('/').map(code => LANGUAGES[code] ?? code).join(t(' or ')))
  return set === 'none' ? t('Not stated') : names.length > 1 ? names.join(' + ') : set.includes('/') ? names[0] : t('{language} only', { language: names[0] })
}
export const LEVELS = ['A1', 'A2', 'B1', 'B2', 'C1', 'C2']
export const SENIORITY: Record<string, string> = tr({ intern: 'Intern', junior: 'Junior', mid: 'Mid-level', senior: 'Senior', lead: 'Lead' })
export const EDUCATION: Record<string, string> = tr({ vocational: 'Vocational training', bachelor: 'Bachelor', master: 'Master', phd: 'PhD' })
export const JOB_TYPES: Record<string, string> = tr({
  data_engineering: 'Data engineering', ai: 'AI and ML', analytics: 'BI and analysis', data: 'Data management', cloud: 'Cloud and IT operations',
  software: 'Software', engineering: 'Other engineering', consulting: 'Consulting and management', other: 'Other',
})
export const WORKING: Record<string, string> = tr({ remote: 'Remote', hybrid: 'Hybrid', onsite: 'On-site' })
export const EMPLOYMENT: Record<string, string> = tr({
  permanent: 'Permanent', temporary: 'Temporary', freelance: 'Freelance', internship: 'Internship', working_student: 'Working student',
  apprenticeship: 'Apprenticeship', full_time: 'Full-time', part_time: 'Part-time', flexible: 'Full or part-time',
})
const SITES: Record<string, string> = { linkedin: 'LinkedIn', indeed: 'Indeed', jobslu: 'jobs.lu', stepstone: 'StepStone', moovijob: 'Moovijob' }
export const siteName = (site: string) => SITES[site] ?? site.charAt(0).toUpperCase() + site.slice(1)
export const CATEGORIES: Record<Category, string> = tr({
  platform: 'Cloud and data platforms', database: 'Storage and databases', bi: 'BI and analysis', pipeline: 'Data engineering', ai: 'ML and AI',
  devops: 'DevOps and infrastructure', language: 'Programming languages', other: 'Other',
})
export const industryName = (name: string | null) => !name || name === 'none' ? t('Industry not set') : translateData(name)
/** Country names come from the data in English. */
export const countryName = (name: string) => translateData(name)
export const KINDS = tr({ technical: 'Technical', tool: 'Tool or platform', methodology: 'Method', soft: 'General skill' })
export const QUALIFICATION: Record<Qualification, { label: string; hint: string; className: string }> = {
  qualified: { label: t('Qualified'), hint: t('You have at least 60% of the required skills and meet the language, experience and degree requirements'), className: 'border-you/60 text-you-text' },
  stretch: { label: t('Stretch'), hint: t('You have at least 40% of the required skills and at most one gap, over 90% if a language is missing'), className: 'border-market/60 text-market-text' },
  not_yet: { label: t('Not yet'), hint: t('Too many required skills or conditions are missing'), className: 'border-unfit/70 text-unfit-text' },
  unclear: { label: t('Unclear'), hint: t('The ad has no text yet, so it cannot be judged'), className: 'border-faint/60 text-muted' },
}

export const shortDay = (iso: string) => new Date(iso).toLocaleDateString(locale, { day: 'numeric', month: 'short' })
export const percent = (part: number, whole: number) => !whole ? '–' : part > 0 && part / whole < .005 ? t('<1%') : t('{p}%', { p: Math.round(100 * part / whole) })
/** A share as a CSS length; `percent` is for reading and its German form is no valid CSS. */
export const cssShare = (part: number, whole: number) => `${whole ? 100 * part / whole : 0}%`
export const day = (iso: string | null) => iso ? new Date(iso).toLocaleDateString(locale, { day: 'numeric', month: 'short', year: 'numeric' }) : '–'
export const dateTime = (iso: string) => new Date(iso).toLocaleString(locale, { dateStyle: 'medium', timeStyle: 'short' })
export const size = (bytes: number) => bytes >= 1e9 ? `${(bytes / 1e9).toFixed(1)} GB` : bytes >= 1e6 ? `${(bytes / 1e6).toFixed(1)} MB` : `${Math.round(bytes / 1e3)} KB`
/** `plural(3, 'job')` reads "3 jobs". Each word needs both forms in the German texts: "{n} job" and "{n} jobs". */
export const plural = (n: number, word: string) => t(n === 1 ? `{n} ${word}` : `{n} ${word}s`, { n })

export function gapText(gap: string) {
  const [kind, value] = gap.split(':')
  if (kind === 'language') {
    const [code, level] = value.split(' ')
    return `${LANGUAGES[code] ?? code}${level ? ` ${level}` : ''}`
  }
  return kind === 'experience' ? t('{n}+ years of experience', { n: value }) : t('{degree} degree', { degree: EDUCATION[value] ?? value })
}

/** Why the level of a job does not suit my experience, or nothing. */
export function levelNote(j: Job) {
  const years = j.gaps?.find(g => g.startsWith('experience:'))?.split(':')[1]
  return j.level_fit === 'over' ? t('Overqualified') : j.level_fit === 'under' && years ? t('Needs {n}+ years', { n: years }) : undefined
}

/** Links come from job boards, so only web addresses are accepted. */
export const safeUrl = (url: string | null | undefined) => url && /^https?:\/\//i.test(url) ? url : undefined

const AGO = new Intl.RelativeTimeFormat(locale, { numeric: 'auto' })
/** "yesterday", "5 days ago" or "2 weeks ago". */
export function ago(date: string) {
  const days = Math.max(0, Math.floor((Date.now() - Date.parse(date)) / 86_400_000))
  return days < 14 ? AGO.format(-days, 'day') : days < 60 ? AGO.format(-Math.round(days / 7), 'week') : AGO.format(-Math.round(days / 30), 'month')
}

const AND = new Intl.ListFormat(locale, { type: 'conjunction' })
/** What I have and what is missing for a job, as sentences. */
export function match(j: Job): { have?: string; missing?: string } {
  const have = j.matched?.length ?? 0, missing = j.missing ?? [], gaps = (j.gaps ?? []).map(gapText), all = have + missing.length
  const names = missing.length > 4 ? [...missing.slice(0, 3), t('{n} more', { n: missing.length - 3 })] : missing
  return {
    have: !all ? undefined : missing.length ? t('You have {have} of the {all} skills.', { have, all }) : all === 1 ? t('You have the one skill it asks for.') : t('You have all {all} skills.', { all }),
    missing: [names.length && t('Missing: {names}.', { names: AND.format(names) }), gaps.length && t('It also asks for {gaps}.', { gaps: AND.format(gaps) })].filter(Boolean).join(' ') || undefined,
  }
}

/** One line with place, level, and working model. */
export function facts(j: Job) {
  return [j.cities?.map(c => c === 'Unspecified' ? t('Town not stated') : c).join(', '), j.seniority && SENIORITY[j.seniority],
          j.working_model && WORKING[j.working_model]].filter(Boolean).join(' · ')
}

/** The places of a job as text. */
export const place = (j: Job) => j.cities?.map(c => c === 'Unspecified' ? t('Not stated') : c).join(', ') ?? '–'
