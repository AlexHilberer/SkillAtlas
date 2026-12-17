import type { ReactNode } from 'react'

/** Renders the markdown subset job boards deliver. Everything is text, nothing is inserted as HTML. */
export function PostingText({ text, mark }: { text: string; mark?: (line: string) => boolean }) {
  return (
    <div className="space-y-1.5 text-sm leading-relaxed">
      {text.split('\n').map((raw, i) => {
        const line = raw.trim()
        if (!line || /^[-=_*]{3,}$/.test(line)) return null
        if (line.startsWith('#')) return <h3 key={i} className="pt-3 font-semibold">{bold(line.replace(/^#+\s*/, ''))}</h3>
        const bullet = line.match(/^(?:[*+\-•·]|\d+[.)])\s+(.*)/)
        const marked = mark?.(line) ? ' bg-market-dim/30' : ''
        return bullet ? <p key={i} className={`relative pl-4 before:absolute before:left-1 before:text-muted before:content-['•']${marked}`}>{bold(bullet[1])}</p>
          : <p key={i} className={marked.trim()}>{bold(line)}</p>
      })}
    </div>
  )
}

const bold = (line: string): ReactNode[] =>
  line.split(/\*\*/).map((part, i) => i % 2 ? <strong key={i}>{part}</strong> : part)
