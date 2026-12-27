import type { EngineState, HardwareReport } from '../api/api'
import { celsius, extra, rpm } from '../lib/units'

/** Modes in which Acer's own software may raise the GPU clocks. */
const FAST = ['Performance', 'Turbo']

export const reportFacts = ({ model, bios, fans, performanceMode }: HardwareReport) => [
  { name: 'Model', value: model || 'Not known' },
  { name: 'BIOS version', value: bios || 'Not known' },
  { name: 'Fans', value: fans.join(', ') || 'None found' },
  {
    name: 'Acer performance mode', value: performanceMode || 'Not reported',
    hint: FAST.includes(performanceMode) ? 'Left by Acer\'s software. This app cannot change it: choose the default mode in NitroSense.' : 'Only shown. This app never changes it.',
  },
]

export function reportText(report: HardwareReport, engine?: EngineState): string {
  const now = engine?.ready ? [
    `Mode: ${engine.mode}`,
    `CPU: ${engine.cpuTemp === null ? 'no reading' : celsius(engine.cpuTemp)}`,
    `GPU: ${engine.gpuTemp === null ? 'off' : celsius(engine.gpuTemp)}`,
    `Keyboard light: ${engine.lighting.enabled ? engine.lighting.error || 'on' : 'off'}`,
    ...engine.fans.map((fan) => `${fan.name}: ${rpm(fan.rpm)}, ${extra(fan.pct)}`),
  ] : []
  return [
    ...reportFacts(report).map(({ name, value }) => `${name}: ${value}`),
    ...now,
    ...report.answers.map(({ name, raw }) => `${name} = ${raw}`),
    ...(report.error ? [`Error: ${report.error}`] : []),
  ].join('\n')
}
