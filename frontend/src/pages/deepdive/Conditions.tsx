import type { ChartValue, DeepDive } from '../../api'
import { EDUCATION, LANGUAGES, SENIORITY, WORKING } from '../../format'
import { Facet } from './Facet'

const named = (names: Record<string, string>) => (v: ChartValue) => v.name === 'none' ? 'Not stated' : names[v.name] ?? v.name

export function ConditionsTab({ d }: { d: DeepDive }) {
  const years = d.years.items.map(v => v.name).filter(y => y !== 'none').sort((a, b) => Number(a) - Number(b))
  return (
    <>
      <Facet dim="languages" chart={d.languages} d={d} name={v => LANGUAGES[v.name] ?? v.name} detail={v => v.usual_level ? ` · usually ${v.usual_level}` : ''} title="Required languages" sub="The language of an ad counts as required at C1. Every other language is optional unless the ad asks for it." className="lg:col-span-6" empty="No ad requires a language." />
      <Facet open dim="levels" chart={d.levels} d={d} name={named(SENIORITY)} order={Object.keys(SENIORITY)} title="Level" className="lg:col-span-3" />
      <Facet open dim="years" chart={d.years} d={d} name={v => v.name === 'none' ? 'Not stated' : `${v.name}+ years`} order={years} title="Minimum experience" className="lg:col-span-3" />
      <Facet open dim="work" chart={d.work} d={d} name={named(WORKING)} order={Object.keys(WORKING)} title="Where the work happens" className="lg:col-span-3" />
      <Facet open dim="education" chart={d.education} d={d} name={named(EDUCATION)} order={Object.keys(EDUCATION)} title="Lowest accepted degree" className="lg:col-span-3" />
    </>
  )
}
