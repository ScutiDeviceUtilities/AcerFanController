export const celsius = (value: number) => `${Math.round(value)} °C`
export const percent = (value: number) => `${Math.round(value)} %`
/** Extra speed over the firmware's own. */
export const extra = (pct: number | null) => pct === null ? 'Automatic' : `+${percent(pct)}`
export const rpm = (value: number) => `${Math.round(value).toLocaleString()} RPM`
