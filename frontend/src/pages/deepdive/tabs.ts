export const TABS = { skills: 'Skills', fit: 'My fit', market: 'Market', conditions: 'Conditions', history: 'History', jobs: 'Jobs', pipeline: 'Pipeline' } as const
export type Tab = keyof typeof TABS
export const DEFAULT_TAB: Tab = 'skills'
export const isTab = (t: string): t is Tab => t in TABS
