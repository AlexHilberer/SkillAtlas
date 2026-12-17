import { useMemo } from 'react'
import type { DeepDive } from '../api'
import { Icon } from '../components/Icon'
import { percent, plural } from '../format'
import { t } from '../i18n'
import { useSelection, type Pick } from '../pages/deepdive/selection'

const FEWEST_JOBS = 10, ROWS = 8, TENDENCY = .05
const LEVELS: Record<'junior' | 'senior', Pick[]> = {
  junior: [{ dim: 'levels', value: 'intern', label: t('Intern') }, { dim: 'levels', value: 'junior', label: t('Junior') }],
  senior: [{ dim: 'levels', value: 'senior', label: t('Senior') }, { dim: 'levels', value: 'lead', label: t('Lead') }],
}
type Row = DeepDive['level_gap']['skills'][number] & { low: number; high: number; diff: number }

/** Which skills separate junior from senior jobs: a bar to the left is asked more of juniors, to the right more of seniors. */
export function LevelGap({ gap }: { gap: DeepDive['level_gap'] }) {
  const s = useSelection()
  const { rows, both, most } = useMemo(() => {
    const all: Row[] = gap.skills.map(k => {
      const low = k.junior / (gap.junior || 1), high = k.senior / (gap.senior || 1)
      return { ...k, low, high, diff: high - low }
    })
    const leaning = all.filter(k => k.clear || Math.abs(k.diff) >= TENDENCY)
    // Clear differences first, then the ones that may be chance.
    const side = (sign: number) => leaning.filter(k => Math.sign(k.diff) === sign).toSorted((a, b) => Number(b.clear) - Number(a.clear) || sign * (b.diff - a.diff)).slice(0, ROWS)
    const rows = [...side(-1).toSorted((a, b) => a.diff - b.diff), ...side(1).toSorted((a, b) => a.diff - b.diff)]
    const both = all.filter(k => !k.clear && Math.abs(k.diff) < TENDENCY).toSorted((a, b) => Math.min(b.low, b.high) - Math.min(a.low, a.high)).slice(0, ROWS)
    return { rows, both, most: Math.max(.1, ...rows.map(k => Math.abs(k.diff))) }
  }, [gap])
  if (gap.junior < FEWEST_JOBS || gap.senior < FEWEST_JOBS) return (
    <p className="py-10 text-center text-sm text-muted">{t('A comparison needs at least {n} junior and {n} senior jobs. Here are {junior} and {senior}. Choose a longer period or remove a part of the selection.', { n: FEWEST_JOBS, junior: gap.junior, senior: gap.senior })}</p>)
  const levelButton = (side: 'junior' | 'senior') => {
    const selected = LEVELS[side].every(p => s.has('levels', p.value))
    return <button aria-pressed={selected} className={`chip !px-3 !py-1.5 hover:border-faint ${selected ? '!border-ink bg-line' : ''}`} onClick={() => s.toggle(...LEVELS[side])}>
      {side === 'junior' && <span aria-hidden>←</span>}{side === 'junior' ? t('Junior and intern') : t('Senior and lead')}<span className="num text-muted">{plural(gap[side], 'job')}</span>{side === 'senior' && <span aria-hidden>→</span>}</button>
  }
  const skill = (k: Row) => ({ dim: 'skills' as const, value: k.id, label: k.name })
  return (
    <>
      <div className="mb-4 flex flex-wrap justify-between gap-2">{levelButton('junior')}{levelButton('senior')}</div>
      {rows.length ? <ul className="space-y-0.5">{rows.map(k => {
        const selected = s.has('skills', k.id), unsure = !k.clear, width = `${50 * Math.abs(k.diff) / most}%`
        return (
          <li key={k.id}>
            <button aria-pressed={selected} aria-label={t('{skill}: {junior} of junior jobs, {senior} of senior jobs', { skill: k.name, junior: percent(k.junior, gap.junior), senior: percent(k.senior, gap.senior) })} onClick={() => s.toggle(skill(k))}
                    className={`grid w-full grid-cols-[8rem_1fr_auto] items-center gap-3 border-l-2 px-2 py-1 text-left text-sm hover:bg-surface-2 sm:grid-cols-[minmax(8rem,13rem)_1fr_6rem] ${selected ? 'border-ink bg-surface-2' : 'border-transparent'}`}>
              <span className="flex min-w-0 items-center gap-1.5"><span className={`truncate ${unsure ? 'text-muted' : ''}`}>{k.name}</span>{k.known && <Icon name="check" className="size-3.5 shrink-0 text-you-text" />}</span>
              <span className="relative block h-4" aria-hidden>
                <span className="absolute inset-y-0 left-1/2 w-px bg-faint" />
                <span className={`absolute inset-y-0.5 transition-all duration-500 ${unsure ? 'hatched opacity-60' : 'bg-market'} ${k.diff < 0 ? 'rounded-l-sm' : 'rounded-r-sm'}`}
                      style={k.diff < 0 ? { right: '50%', width } : { left: '50%', width }} />
              </span>
              <span className="num whitespace-nowrap text-right text-xs text-muted">{percent(k.junior, gap.junior)} <span className="text-faint">/</span> <span className="text-ink">{percent(k.senior, gap.senior)}</span></span>
            </button>
          </li>)
      })}</ul> : <p className="py-6 text-center text-sm text-muted">{t('No clear difference in these jobs.')}</p>}
      <div className="mt-2 grid grid-cols-[8rem_1fr_auto] gap-3 px-2 text-xs text-faint sm:grid-cols-[minmax(8rem,13rem)_1fr_6rem]">
        <span className="hidden sm:block" /><span className="col-span-3 flex justify-between gap-2 sm:col-span-1"><span>{t('← {n} pp more often junior', { n: Math.round(100 * most) })}</span><span className="text-right">{t('more often senior {n} pp →', { n: Math.round(100 * most) })}</span></span><span className="hidden text-right sm:inline">{t('junior / senior')}</span></div>
      <p className="sub mt-1">{t('Hatched bars may be chance.')}</p>
      {both.length > 0 && <div className="mt-5"><h3 className="text-sm font-medium">{t('Asked of both')}</h3><p className="sub">{t('About the same share at every level')}</p>
        <ul className="mt-2 flex flex-wrap gap-1.5">{both.map(k => <li key={k.id}><button aria-pressed={s.has('skills', k.id)} aria-label={t('{skill}: {junior} of junior jobs, {senior} of senior jobs', { skill: k.name, junior: percent(k.junior, gap.junior), senior: percent(k.senior, gap.senior) })} onClick={() => s.toggle(skill(k))}
          className={`chip hover:border-faint ${s.has('skills', k.id) ? '!border-ink bg-line' : ''}`}>{k.known && <Icon name="check" className="size-3 text-you-text" />}{k.name}<span className="num text-muted">{percent(k.junior, gap.junior)}</span></button></li>)}</ul></div>}
    </>
  )
}
