import type { CSSProperties } from 'react'
import { t } from '../i18n'

/** Fit score from 0 to 100: 70% skills, 30% similarity of content. */
export function Score({ score, size = 'md' }: { score: number | null; size?: 'sm' | 'md' | 'lg' }) {
  const share = (score ?? 0) / 100
  return (
    <svg viewBox="0 0 64 64" role="img" aria-label={score === null ? t('No fit score') : t('Fit score {score} of 100', { score })} className={`shrink-0 ${{ sm: 'size-11', md: 'size-16', lg: 'size-24' }[size]}`}>
      <title>{t('Fit score: 70% skills, 30% similarity of content')}</title>
      <circle cx="32" cy="32" r="28" className="fill-none stroke-line" strokeWidth="3.5" />
      {share > 0 && <circle cx="32" cy="32" r="28" pathLength={1} className="animate-ring fill-none stroke-you" strokeWidth="3.5" strokeLinecap="round" strokeDasharray={`${share} 1`}
                            style={{ '--share': share } as CSSProperties} transform="rotate(-90 32 32)" />}
      <text x="32" y="39" textAnchor="middle" className="fill-ink text-[20px] font-medium">{score ?? '–'}</text>
    </svg>
  )
}
