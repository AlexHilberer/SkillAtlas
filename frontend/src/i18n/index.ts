import { DE_CHARTS } from './de-charts'
import { DE_COMMON } from './de-common'
import { DE_COMPONENTS } from './de-components'
import { DE_PAGES } from './de-pages'
import { DE_SETTINGS } from './de-settings'

export type Lang = 'de' | 'en'
const KEY = 'skillatlas-lang'
const DE: Record<string, string> = { ...DE_COMMON, ...DE_COMPONENTS, ...DE_SETTINGS, ...DE_PAGES, ...DE_CHARTS }

/** Fixed at start, so module-level labels can be translated too. Switching reloads the page. */
export const lang: Lang = localStorage.getItem(KEY) === 'en' ? 'en' : 'de'
export const locale = lang === 'de' ? 'de-DE' : 'en-GB'
document.documentElement.lang = lang

export function setLang(next: Lang) {
  localStorage.setItem(KEY, next)
  location.reload()
}

/** For values from the data, which may have no translation. */
export const translateData = (value: string) => lang === 'de' ? DE[value] ?? value : value

const reported = new Set<string>()
/** The English text is the key. Placeholders such as {n} are filled from `vars`. */
export function t(text: string, vars?: Record<string, string | number>): string {
  let out = lang === 'de' ? DE[text] : text
  if (out === undefined) {
    out = text
    if (import.meta.env.DEV && !reported.has(text)) { reported.add(text); console.warn(`Missing German text: ${text}`) }
  }
  return vars ? out.replace(/\{(\w+)\}/g, (all, name: string) => name in vars ? String(typeof vars[name] === 'number' ? vars[name].toLocaleString(locale) : vars[name]) : all) : out
}
