import { extra } from '../lib/units'

/** The engine lists them in this order. */
const FAN_NAMES = ['CPU fan', 'GPU fan']

/** "+50 % on every fan", or one speed per fan. */
export const speedsText = (speeds: number[]) => new Set(speeds).size === 1
  ? `${extra(speeds[0])} on every fan`
  : speeds.map((pct, fan) => `${FAN_NAMES[fan] ?? `Fan ${fan + 1}`}: ${extra(pct)}`).join(' · ')
