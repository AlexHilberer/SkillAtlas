import type { EChartsCoreOption, EChartsType } from 'echarts/core'
import { useEffect, useRef } from 'react'
import { echarts, FONT, reducedMotion } from './theme'

type Props = { option: EChartsCoreOption; label: string; className?: string; onClick?: (data: unknown, kind?: string) => void }

export function EChart({ option, label, className = 'h-80', onClick }: Props) {
  const box = useRef<HTMLDivElement>(null)
  const chart = useRef<EChartsType>(null)
  const click = useRef(onClick)
  useEffect(() => { click.current = onClick })
  useEffect(() => {
    const c = echarts.init(box.current!)
    chart.current = c
    c.on('click', p => click.current?.(p.data, p.dataType))
    const observer = new ResizeObserver(() => c.resize())
    observer.observe(box.current!)
    return () => { observer.disconnect(); c.dispose() }
  }, [])
  useEffect(() => {
    chart.current?.setOption({ textStyle: { fontFamily: FONT }, animation: !reducedMotion(), animationDuration: 900, ...option }, true)
  }, [option])
  return <div ref={box} role="img" aria-label={label} className={`w-full ${className}`} />
}
