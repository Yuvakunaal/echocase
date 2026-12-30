import { BarChart as Bars } from "echarts/charts"
import { GridComponent } from "echarts/components"
import * as echarts from "echarts/core"
import { SVGRenderer } from "echarts/renderers"
import { useEffect, useRef } from "react"

echarts.use([Bars, GridComponent, SVGRenderer])

export default function BarChart({ labels, values }: { labels: string[]; values: number[] }) {
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const chart = echarts.init(box.current!)
    chart.setOption({
      animation: false,
      grid: { left: 170, right: 40, top: 8, bottom: 8 },
      xAxis: { type: "value", show: false },
      yAxis: { type: "category", data: labels, inverse: true, axisTick: { show: false }, axisLabel: { color: "#12233E", fontSize: 13 } },
      series: [{ type: "bar", data: values, itemStyle: { color: "#4F46E5", borderRadius: 4 }, label: { show: true, position: "right", color: "#12233E" } }],
    })
    const observer = new ResizeObserver(() => chart.resize())
    observer.observe(box.current!)
    return () => {
      observer.disconnect()
      chart.dispose()
    }
  }, [labels, values])
  // The table beside this chart holds the same numbers for screen readers.
  return <div ref={box} aria-hidden className="h-52 w-full" />
}
