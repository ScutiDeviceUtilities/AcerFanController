/** The extra speeds the engine sends. 10 and 20 are missing: on some firmware they could nearly stop a fan. */
export const EXTRA_STEPS = [0, 30, 40, 50, 60, 70, 80, 90, 100]

/** Place of the nearest step. */
export const stepOf = (pct: number) => EXTRA_STEPS.reduce((best, step, index) => Math.abs(step - pct) < Math.abs(EXTRA_STEPS[best] - pct) ? index : best, 0)
export const toStep = (pct: number) => EXTRA_STEPS[stepOf(pct)]
/** The step `by` places away, within the ends. */
export const nextStep = (pct: number, by: number) => EXTRA_STEPS[Math.min(EXTRA_STEPS.length - 1, Math.max(0, stepOf(pct) + by))]
