/** Fit score from 0 to 100: 70% skills, 30% similarity of content. */
export function ScoreRing({ score, size = 64 }: { score: number | null; size?: number }) {
  const r = 27, length = 2 * Math.PI * r
  return (
    <svg viewBox="0 0 64 64" width={size} height={size} role="img" aria-label={score === null ? 'No fit score' : `Fit score ${score} of 100`} className="shrink-0">
      <title>Fit score: 70% skills, 30% similarity of content</title>
      <circle cx="32" cy="32" r={r} className="fill-none stroke-line" strokeWidth="4" />
      {!!score && <circle cx="32" cy="32" r={r} className="fill-none stroke-you" strokeWidth="4" strokeLinecap="round" strokeDasharray={`${length * score / 100} ${length}`} transform="rotate(-90 32 32)" />}
      <text x="32" y="40" textAnchor="middle" className="fill-ink font-display text-[25px]">{score ?? '–'}</text>
    </svg>
  )
}
