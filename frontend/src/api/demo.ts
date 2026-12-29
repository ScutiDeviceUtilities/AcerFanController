import { DEMO_HISTORY } from './demo-history'
import { DEFAULT_GAUGE } from '../gauge/gauge-colors'
import type { Api, AppState, EngineState, Events, HardwareReport, Mcp, Preset, Settings } from './api'
import { ApiError } from './host'

export type DemoCase = 'fans' | 'missing' | 'starting' | 'hot'

const LEVELS = { Light: 30, Medium: 50, Strong: 70, Maximum: 100 }
const MAX_RPM = 5880, AUTO_RPM = 2600
/** As the AN515-57: extra speed moves the fan from its automatic speed towards its maximum. */
const rpmOf = (pct: number | null) => Math.round(AUTO_RPM + (MAX_RPM - AUTO_RPM) * (pct ?? 0) / 100)

const REPORT: HardwareReport = {
  model: 'Acer Nitro AN515-57', bios: 'V1.17', error: '', fans: ['CPU fan', 'GPU fan'], performanceMode: 'Balanced',
  answers: [{ name: 'Supported sensors', raw: '0x227000000' }, { name: 'CPU_TEMP', raw: '0x3A00' }, { name: 'CPU_FAN', raw: '0xA2800' }, { name: 'GPU_FAN', raw: '0xA2800' }, { name: 'GPU_TEMP', raw: '0x3400' }, { name: 'CPU fan mode', raw: '0x100' }, { name: 'GPU fan mode', raw: '0x4000' }, { name: 'Performance mode', raw: '0x100' }],
}

const sampleMcp = (): Mcp => ({
  enabled: false, running: false, error: '', url: 'http://127.0.0.1:26516/mcp',
  categories: [
    { id: 'read', title: 'Read', hint: 'See temperature, fans and settings. Changes nothing.', on: true, tools: [{ name: 'get_fans', title: 'Fans now', on: true }, { name: 'get_fan_settings', title: 'Settings', on: true }] },
    { id: 'control', title: 'Control fans', hint: 'Change mode, speed and preset.', on: false, tools: [{ name: 'set_fan_mode', title: 'Set the mode', on: true }, { name: 'set_fan_speed', title: 'Set a speed', on: false }, { name: 'apply_fan_preset', title: 'Use a preset', on: true }] },
  ],
})

/** Sample data for `pnpm dev`. `?demo=missing`, `starting` or `hot` shows the other states. */
export function demoApi(delay = 150, sample = (new URLSearchParams(location.search).get('demo') ?? 'fans') as DemoCase): Api {
  const handlers = new Set<(data: AppState) => void>(), mcpHandlers = new Set<(data: Mcp) => void>()
  let mcp = sampleMcp()
  function showMcp(next: Partial<Mcp>) {
    mcp = { ...mcp, ...next }
    mcpHandlers.forEach((handler) => handler(mcp))
  }
  const builtin = Object.entries(LEVELS).map(([name, pct]): Preset => ({ name, speeds: [pct, pct], builtin: true }))
  let engine: EngineState = {
    ready: true, error: '', mode: 'automatic', preset: null, temp: 58, cpuTemp: 58, gpuTemp: 52,
    fans: [{ name: 'CPU fan', rpm: AUTO_RPM, pct: null }, { name: 'GPU fan', rpm: AUTO_RPM, pct: null }],
    curve: [[60, 0], [75, 50], [85, 100]], presets: [...builtin, { name: 'Late evening', speeds: [40, 30], builtin: false }],
    pollMs: 2000, minRpm: 3000, maxRpm: 6000, detecting: null,
    lighting: { enabled: true, source: 'cpu', transition: true, brightness: 80, own: false, gauge: DEFAULT_GAUGE, ranges: [[0, '#0050ff'], [50, '#00ff40'], [65, '#ffd000'], [75, '#ff5000'], [85, '#ff0000']], error: '' },
  }
  if (sample === 'starting') engine = { ...engine, ready: false, error: 'This PC has no Acer gaming firmware, so its fans can\'t be controlled.', temp: null, cpuTemp: null, gpuTemp: null, fans: [], presets: [] }
  if (sample === 'hot') engine = { ...engine, mode: 'manual', temp: 92, cpuTemp: 84, gpuTemp: 92 }
  let detection: ReturnType<typeof setTimeout> | undefined
  let settings: Settings = { autostart: true, nitroKey: sample === 'starting' ? null : true }

  const state = (): AppState => ({ engine: sample === 'missing' ? null : engine })
  const wait = () => new Promise((resolve) => setTimeout(resolve, delay))
  function show(next: Partial<EngineState>) {
    engine = { ...engine, ...next }
    handlers.forEach((handler) => handler(state()))
  }
  async function reach() {
    await wait()
    if (sample === 'missing') throw new ApiError('offline', 'The fan engine is not running.')
    if (!engine.ready) throw new ApiError('busy', 'The fans are not ready yet.')
  }
  const run = (speeds: (number | null)[], preset: string | null) => show({ mode: 'manual', preset, fans: engine.fans.map((fan, n) => ({ ...fan, rpm: rpmOf(speeds[n]), pct: speeds[n] })) })

  if (delay) setInterval(() => {
    if (!engine.ready) return
    const cpuTemp = (sample === 'hot' ? 84 : 58) + Math.round(6 * Math.sin(Date.now() / 20_000)), gpuTemp = sample === 'hot' ? 91 : 52
    show({ cpuTemp, gpuTemp, temp: Math.max(cpuTemp, gpuTemp), fans: engine.fans.map((fan, n) => ({ ...fan, rpm: rpmOf(fan.pct) + Math.round(60 * Math.sin(Date.now() / 7000 + n)) })) })
  }, 2000)

  return {
    getState: async () => { await wait(); return state() },
    getHistory: async () => { await wait(); return engine.ready ? DEMO_HISTORY : [] },
    getReport: async () => { await wait(); if (sample === 'missing') throw new ApiError('offline', 'The fan engine is not running.'); return sample === 'starting' ? { ...REPORT, model: 'Another laptop', fans: [], answers: [], performanceMode: '', error: engine.error } : REPORT },
    setMode: async (mode) => { await reach(); show({ mode, preset: null, fans: engine.fans.map((fan) => ({ ...fan, pct: mode === 'automatic' ? null : 0, rpm: AUTO_RPM })) }) },
    setSpeed: async (fan, pct) => { await reach(); run(engine.fans.map((one, n) => n === fan ? pct : one.pct), null) },
    applyPreset: async (name) => { await reach(); run(engine.presets.find((preset) => preset.name === name)!.speeds, name) },
    savePreset: async (name, speeds) => { await reach(); show({ presets: [...engine.presets.filter((preset) => preset.name !== name), { name, speeds, builtin: false }] }) },
    deletePreset: async (name) => { await reach(); show({ presets: engine.presets.filter((preset) => preset.name !== name) }) },
    setCurve: async (curve) => { await reach(); show({ curve }) },
    setPoll: async (pollMs) => { await reach(); show({ pollMs }) },
    setRpmRange: async (minRpm, maxRpm) => { await reach(); show({ minRpm, maxRpm }) },
    detectRpm: async (on) => {
      await reach()
      clearTimeout(detection)
      const speedOf = (pct: number | null) => engine.fans.map((fan) => ({ ...fan, rpm: rpmOf(pct), pct }))
      if (!on) return show({ detecting: null, fans: speedOf(null) })
      show({ detecting: 'lowest', fans: speedOf(null) })
      detection = setTimeout(() => {
        show({ detecting: 'highest', fans: speedOf(100) })
        detection = setTimeout(() => show({ detecting: null, fans: speedOf(null), minRpm: AUTO_RPM, maxRpm: 5900 }), 4000)
      }, 4000)
    },
    setLighting: async (lighting) => { await reach(); show({ lighting }) },
    getSettings: async () => { await wait(); return settings },
    saveSettings: async (next) => { await wait(); settings = next },
    getVersion: async () => { await wait(); return '0.1.1' },
    checkUpdate: async () => { await wait(); return { latest: '0.2.0', newer: true } },
    openRelease: async () => { await wait() },
    getMcp: async () => { await wait(); return mcp },
    setMcp: async (on) => { await wait(); showMcp({ enabled: on, running: on }) },
    setMcpCategory: async (id, on) => { await wait(); showMcp({ categories: mcp.categories.map((one) => one.id === id ? { ...one, on } : one) }) },
    setMcpTool: async (name, on) => { await wait(); showMcp({ categories: mcp.categories.map((one) => ({ ...one, tools: one.tools.map((tool) => tool.name === name ? { ...tool, on } : tool) })) }) },
    copyMcp: async () => { await wait() },
    newMcpKey: async () => { await wait() },
    on: (event, handler) => {
      if (event === 'history' || event === 'settings') return () => {}
      const group = (event === 'mcp' ? mcpHandlers : handlers) as Set<(data: Events[typeof event]) => void>
      group.add(handler)
      return () => { group.delete(handler) }
    },
  }
}
