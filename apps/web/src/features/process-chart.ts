import { BarChart, LineChart, PieChart } from 'echarts/charts';
import { GridComponent, LegendComponent, TooltipComponent } from 'echarts/components';
import { init, use } from 'echarts/core';
import { CanvasRenderer } from 'echarts/renderers';
import type { ChartData, ChartSpec } from '../data/process-analytics';

use([BarChart, LineChart, PieChart, GridComponent, LegendComponent, TooltipComponent, CanvasRenderer]);

/** Draws one chart into the element; returns a disposer. Loaded lazily by the chart card. */
export function drawChart(element: HTMLElement, spec: ChartSpec, data: ChartData): () => void {
  const chart = init(element);
  const common = { tooltip: { trigger: spec.type === 'pie' ? 'item' : 'axis' }, legend: { top: 0 } };
  chart.setOption(spec.type === 'pie'
    ? { ...common, series: [{ type: 'pie', radius: '60%', data: data.categories.map((name, index) => ({ name, value: data.series[0]?.values[index] ?? 0 })) }] }
    : { ...common, grid: { left: 48, right: 16, top: 40, bottom: 40 }, xAxis: { type: 'category', data: data.categories }, yAxis: { type: 'value' },
        series: data.series.map(item => ({ name: item.name, type: spec.type, data: item.values })) });
  const resize = () => chart.resize();
  window.addEventListener('resize', resize);
  return () => { window.removeEventListener('resize', resize); chart.dispose(); };
}
