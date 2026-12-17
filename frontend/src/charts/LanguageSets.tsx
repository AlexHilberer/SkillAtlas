import type { DeepDive } from '../api'
import { Bars } from '../components/Bars'
import { LANGUAGES, languageSet } from '../format'
import { t } from '../i18n'
import { useSelection } from '../pages/deepdive/selection'

const ROWS = 8

/** Which languages a job requires together. */
export function LanguageSets({ d }: { d: DeepDive }) {
  const s = useSelection()
  const sets = d.language_sets.items.filter(i => i.name !== 'none').toSorted((a, b) => b.base - a.base)
  const shown = sets.filter((i, k) => k < ROWS || s.has('language_sets', i.name))
  const codes = [...new Set(shown.flatMap(i => i.name.split(/[+/]/)))].sort()
  const unset = d.language_sets.items.filter(i => i.name === 'none')
  const bars = [...shown, ...unset].map(i => ({
    key: i.name, name: languageSet(i.name), jobs: i.jobs, base: i.base, selected: s.has('language_sets', i.name),
    mark: <span className="mr-1 flex shrink-0 gap-1 self-center" aria-hidden>{codes.map(c => {
      const needed = i.name.split(/[+/]/).includes(c), optional = i.name.split('+').some(part => part.includes('/') && part.includes(c))
      return <span key={c} title={needed ? LANGUAGES[c] ?? c : undefined} className={`num h-5 w-7 place-items-center text-[10px] ${optional ? 'grid border border-dashed border-market-text text-market-text' : needed ? 'grid bg-market-text text-page' : 'hidden border border-line text-transparent sm:grid'}`}>{c.toUpperCase()}</span>
    })}</span>,
    onClick: () => s.toggle({ dim: 'language_sets', value: i.name, label: languageSet(i.name) }),
  }))
  return <Bars bars={bars} total={d.language_sets.total} baseTotal={d.base_total} empty={t('No ad requires a language.')} />
}
