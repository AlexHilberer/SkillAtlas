/** Fit score from 0 to 100: 70% skills, 30% similarity of content. */
export function Score({ score, large = false }: { score: number | null; large?: boolean }) {
  return (
    <span role="img" aria-label={score === null ? 'No fit score' : `Fit score ${score} of 100`} title="Fit score: 70% skills, 30% similarity of content" className={`block shrink-0 ${large ? 'w-24' : 'w-16'}`}>
      <span className={`num block leading-none ${large ? 'text-5xl' : 'text-3xl'}`}>{score ?? '–'}</span>
      <span className="mt-2 flex gap-0.5">{Array.from({ length: 10 }, (_, i) => <span key={i} className={`h-1.5 flex-1 ${(score ?? 0) >= i * 10 + 5 ? 'bg-you' : 'bg-line'}`} />)}</span>
    </span>
  )
}
