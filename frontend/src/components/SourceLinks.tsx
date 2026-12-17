import type { Source } from '../api'
import { safeUrl, siteName } from '../format'
import { t } from '../i18n'
import { Icon } from './Icon'

/** Links to the original ads. `light` is the quiet style for lists. */
export function SourceLinks({ sources, light = false }: { sources: Source[]; light?: boolean }) {
  return <>{sources.map((s, i) => (
    <a key={i} href={safeUrl(s.url)} target="_blank" rel="noreferrer" className={light ? 'btn-light' : 'btn'}>
      {t('Open on {site}', { site: siteName(s.site) })}{sources.filter(o => o.site === s.site).length > 1 && t(', ad {n}', { n: sources.slice(0, i + 1).filter(o => o.site === s.site).length })}
      <Icon name="external" className="size-3.5" />
    </a>))}</>
}
