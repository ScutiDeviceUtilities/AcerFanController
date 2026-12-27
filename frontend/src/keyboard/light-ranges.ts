import type { LightRange } from '../api/api'

const HIGHEST = 100

/** The start stops one degree before its neighbours. The first range always starts at 0. */
export function moveStart(ranges: LightRange[], index: number, start: number): LightRange[] {
  if (!index || !Number.isFinite(start)) return ranges
  const low = ranges[index - 1][0] + 1, high = index < ranges.length - 1 ? ranges[index + 1][0] - 1 : HIGHEST
  return ranges.map(([old, color], at) => [at === index ? Math.min(high, Math.max(low, Math.round(start))) : old, color])
}

export const paint = (ranges: LightRange[], index: number, color: string): LightRange[] => ranges.map(([start, old], at) => [start, at === index ? color : old])

export const rangeName = (ranges: LightRange[], index: number) =>
  !index ? `Below ${ranges[1][0]} °C` : index === ranges.length - 1 ? `${ranges[index][0]} °C and hotter` : `${ranges[index][0]} to ${ranges[index + 1][0] - 1} °C`
