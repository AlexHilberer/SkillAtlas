import { t } from '../../i18n'

export const TABS = { skills: t('Skills'), fit: t('My fit'), market: t('Market'), conditions: t('Conditions'), history: t('History'), companies: t('Companies'), jobs: t('Jobs') }
export type Tab = keyof typeof TABS
export const DEFAULT_TAB: Tab = 'skills'
export const isTab = (t: string): t is Tab => t in TABS
