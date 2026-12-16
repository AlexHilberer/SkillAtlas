import type { EChartsCoreOption, EChartsType } from 'echarts/core'
import { useEffect, useRef } from 'react'
import { echarts, FONT, reducedMotion } from './theme'

type Props = { option: EChartsCoreOption; label: string; className?: string; onClick?: (data: unknown, kind?: string, index?: number) => void; onBlank?: () => void; keep?: boolean }

/** `keep` moves elements to their new values instead of drawing the chart again. */
export function EChart({ option, label, className = 'h-80', onClick, onBlank, keep = false }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<EChartsType>(null)
  const calls = useRef({ onClick, onBlank })
  useEffect(() => { calls.current = { onClick, onBlank } })
  useEffect(() => {
    const c = echarts.init(box.current!)
    chart.current = c
    c.on('click', p => calls.current.onClick?.(p.data, p.dataType, p.dataIndex))
    c.getZr().on('click', e => { if (!e.target) calls.current.onBlank?.() })
    const observer = new ResizeObserver(() => c.resize())
    observer.observe(box.current!)
    return () => { observer.disconnect(); c.dispose() }
  }, [])
  useEffect(() => {
    chart.current?.setOption({ textStyle: { fontFamily: FONT }, animation: !reducedMotion(), animationDuration: 900, ...option }, keep ? { replaceMerge: ['series'] } : { notMerge: true })
  }, [option, keep])
  return <div ref={box} role="img" aria-label={label} className={`w-full ${className}`} />
}
