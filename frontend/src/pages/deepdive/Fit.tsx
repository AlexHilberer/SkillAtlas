import type { DeepDive, SkillDemand } from '../../api'
import { FitFlow } from '../../charts/FitFlow'
import { Bars, RequiredLegend } from '../../components/Bars'
import { Card } from '../../components/ui'
import { QUALIFICATION } from '../../format'
import { t } from '../../i18n'
import { useSelection } from './selection'

const ORDER = ['qualified', 'stretch', 'not_yet', 'unclear'] as const
const COLOUR = { qualified: 'bg-you', stretch: 'bg-market', not_yet: 'bg-unfit', unclear: 'hatched' }

export function FitTab({ d }: { d: DeepDive }) {
  const s = useSelection()
  const value = (name: string) => d.fit.items.find(q => q.name === name) ?? { jobs: 0, base: 0 }
  const toggle = (k: typeof ORDER[number]) => s.toggle({ dim: 'fit', value: k, label: QUALIFICATION[k].label })
  const skill = (k: { id: number; name: string }) => s.toggle({ dim: 'skills', value: k.id, label: k.name })
  const bar = (k: SkillDemand) => ({ key: k.id, name: k.name, jobs: k.jobs, base: k.base, required: k.required, known: k.known, selected: s.has('skills', k.id), onClick: () => skill(k) })
  return (
    <>
      <Card open title={t('Your position')} className="lg:col-span-6" onBlank={() => s.clear('fit')}>
        <div className="flex h-5 gap-0.5" aria-hidden>{ORDER.map(k => <span key={k} className={`min-w-0 cursor-pointer transition-[flex-grow,opacity] duration-500 ${COLOUR[k]} ${s.uses('fit') && !s.has('fit', k) ? 'opacity-40' : ''}`} data-pick style={{ flexGrow: value(k).jobs, flexBasis: 0 }} onClick={() => toggle(k)} />)}</div>
        <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-2 md:grid-cols-4">{ORDER.map(k => (
          <button key={k} aria-pressed={s.has('fit', k)} onClick={() => toggle(k)} className={`flex flex-col border-l-2 p-3 text-left hover:bg-surface-2 ${s.has('fit', k) ? 'border-ink bg-surface-2' : 'border-transparent'} ${s.uses('fit') && !s.has('fit', k) ? 'opacity-50' : ''}`}>
            <span className="num block text-4xl">{value(k).jobs}{value(k).jobs !== value(k).base && <span className="text-base text-faint"> {t('of {n}', { n: value(k).base })}</span>}</span><span className="mt-1 block text-sm"><i className={`mr-2 inline-block size-2.5 ${COLOUR[k]}`} />{QUALIFICATION[k].label}</span><span className="sub mt-1 block max-w-60">{QUALIFICATION[k].hint}</span></button>))}</div>
      </Card>
      <Card title={t('Where your chances are')} sub={t('From the industry over the level to your fit. Select a stage or a band between two of them.')} className="lg:col-span-6" onBlank={() => (['industries', 'levels', 'fit'] as const).forEach(dim => s.clear(dim))}><FitFlow d={d} /></Card>
      <Card title={t('What to learn next')} sub={t("Required skills you don't have. Jobs unlocked means: with this one skill you would qualify.")} className="lg:col-span-3" onBlank={() => s.clear('skills', d.gaps.map(g => g.id))}>
        {d.gaps.length ? <table className="tbl"><thead><tr><th>{t('Skill')}</th><th className="!text-right">{t('Required in')}</th><th className="!text-right">{t('Jobs unlocked')}</th></tr></thead>
          <tbody>{d.gaps.map(g => <tr key={g.id} data-pick className={`cursor-pointer hover:bg-surface-2 ${s.has('skills', g.id) ? 'bg-surface-2' : ''}`} onClick={() => skill(g)}>
            <td><button aria-pressed={s.has('skills', g.id)} className={`text-left ${s.has('skills', g.id) ? 'font-semibold underline underline-offset-4' : ''}`}>{g.name}</button></td><td className="num text-right text-muted">{g.required}</td>
            <td className={`num text-right ${g.unlocks ? 'text-you-text' : 'text-faint'}`}>{g.unlocks ? `+${g.unlocks}` : '0'}</td></tr>)}</tbody></table> : <p className="text-sm text-muted">{t('You have every required skill in these jobs.')}</p>}
      </Card>
      <Card title={t('General skills')} sub={t('What is expected beyond technology')} className="lg:col-span-3" onBlank={() => s.clear('skills', d.general.map(k => k.id))}><Bars total={d.total} baseTotal={d.base_total} bars={d.general.map(bar)} /><RequiredLegend /></Card>
    </>
  )
}
