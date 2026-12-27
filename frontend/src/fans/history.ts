import { shallowRef } from 'vue'
import type { AppState } from '../api/api'

export const KEEP_S = 600
/** The engine also reports every change; one reading per poll is enough. */
const LEAST_S = .4

export interface Reading { at: number; cpu: number; gpu: number | null; rpms: number[] }

/** The last ten minutes, as long as the window is open. */
export const history = shallowRef<Reading[]>([])

export function record({ engine }: AppState, at = Date.now() / 1000) {
  if (!engine?.ready || engine.cpuTemp === null || at - (history.value.at(-1)?.at ?? 0) < LEAST_S) return
  history.value = [...history.value.filter((reading) => reading.at > at - KEEP_S), { at, cpu: engine.cpuTemp, gpu: engine.gpuTemp, rpms: engine.fans.map(({ rpm }) => rpm) }]
}
