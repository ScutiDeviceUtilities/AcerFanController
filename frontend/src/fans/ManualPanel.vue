<script setup lang="ts">
import { ref, useId, watch } from 'vue'
import { useApi } from '../api/api'
import type { EngineState } from '../api/api'
import { errorText } from '../lib/format'
import { extra } from '../lib/units'
import RangeSlider from '../ui/RangeSlider.vue'
import { EXTRA_STEPS, stepOf } from './extra-speed'
import SavePresetDialog from './SavePresetDialog.vue'
import { throttle } from './throttle'

/** After a move the slider stays where the user put it, until the engine has caught up. */
const HOLD_MS = 1500

const props = defineProps<{ engine: EngineState; disabled?: boolean }>()
const api = useApi()
const id = useId()
const speeds = ref<number[]>([])
const error = ref('')
const saving = ref(false)
const moved: number[] = []
const senders: ((pct: number) => void)[] = []

watch(() => props.engine, ({ fans, heatGuard }) => {
  // The heat guard shows 100 % for every fan, which is not what the user chose.
  if (heatGuard && speeds.value.length === fans.length) return
  speeds.value = fans.map(({ pct }, fan) => Date.now() - (moved[fan] ?? 0) < HOLD_MS ? speeds.value[fan] : pct ?? 0)
}, { immediate: true })

function set(fan: number, pct: number) {
  speeds.value[fan] = pct
  moved[fan] = Date.now()
  senders[fan] ??= throttle((value: number) => {
    api.setSpeed(fan, value).then(() => { error.value = '' }, (caught) => { error.value = errorText(caught) })
  })
  senders[fan](pct)
}
</script>

<template>
  <div class="manual">
    <p class="muted">Moving a slider switches to Manual at once. Extra speed goes on top of Acer's own speed, so +0 % is not a stopped fan. At 90 °C all fans go to full speed until CPU and GPU are below 80 °C.</p>
    <div v-for="(pct, fan) in speeds" :key="fan" class="fan">
      <label :for="`${id}-${fan}`">{{ engine.fans[fan]?.name }}</label>
      <RangeSlider :id="`${id}-${fan}`" :model-value="stepOf(pct)" :max="EXTRA_STEPS.length - 1" :disabled="disabled" :aria-valuetext="extra(pct)" @update:model-value="set(fan, EXTRA_STEPS[$event])" />
      <output class="number" :for="`${id}-${fan}`">{{ extra(pct) }}</output>
    </div>
    <p class="field-error" role="alert">{{ error }}</p>
    <div><button class="primary" type="button" :disabled="disabled" @click="saving = true">Save as preset</button></div>
    <SavePresetDialog v-model:open="saving" :speeds="speeds" :presets="engine.presets" />
  </div>
</template>

<style scoped>
.manual { display: grid; grid-template-columns: minmax(0, 1fr); gap: 12px; }
.fan { display: grid; grid-template-columns: auto minmax(0, 1fr) 7ch; align-items: center; gap: 16px; }
.fan > label { font-weight: 600; }
.fan > output { text-align: end; }
</style>
