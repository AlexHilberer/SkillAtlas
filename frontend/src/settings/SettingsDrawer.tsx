import { Drawer } from '../components/Drawer'
import { t } from '../i18n'
import { SETTINGS_TABS, type SettingsTab } from '../navigation'
import { Companies } from './Companies'
import { ProfileSettings } from './Profile'
import { ReviewSettings } from './Review'
import { SearchSettings } from './Searches'

const LABELS: Record<SettingsTab, string> = { profile: t('My profile'), companies: t('Companies'), searches: t('Searches'), review: t('Review') }
const CONTENT: Record<SettingsTab, () => React.ReactNode> = { profile: ProfileSettings, companies: Companies, searches: SearchSettings, review: ReviewSettings }

export function SettingsDrawer({ tab, onTab, onClose }: { tab: SettingsTab; onTab: (t: SettingsTab) => void; onClose: () => void }) {
  const Content = CONTENT[tab]
  return (
    <Drawer label={t('Settings')} onClose={onClose} wide={tab === 'review'}>
      <h2 className="num text-2xl">{t('Settings')}</h2>
      <div className="mb-6 mt-5 flex gap-5 overflow-x-auto border-b border-line" role="tablist">
        {SETTINGS_TABS.map(t => <button key={t} role="tab" aria-selected={t === tab} onClick={() => onTab(t)}
          className={`-mb-px shrink-0 border-b-2 pb-2.5 text-sm ${t === tab ? 'border-market-text text-ink' : 'border-transparent text-muted hover:text-ink'}`}>{LABELS[t]}</button>)}
      </div>
      <div role="tabpanel" className="grid grid-cols-[minmax(0,1fr)] gap-5"><Content /></div>
    </Drawer>
  )
}
