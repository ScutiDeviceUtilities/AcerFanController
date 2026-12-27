<script setup lang="ts">
import type { LightRange } from '../api/api'
import { moveStart, paint, rangeName } from './light-ranges'

const props = defineProps<{ ranges: LightRange[]; disabled?: boolean }>()
const emit = defineEmits<{ save: [ranges: LightRange[]] }>()

function setStart(event: Event, index: number) {
  const input = event.target as HTMLInputElement
  const next = moveStart(props.ranges, index, input.valueAsNumber)
  // The value may have been limited, and Vue sees no change then.
  input.value = String(next[index][0])
  if (next[index][0] !== props.ranges[index][0]) emit('save', next)
}
const setColor = (event: Event, index: number) => emit('save', paint(props.ranges, index, (event.target as HTMLInputElement).value))
</script>

<template>
  <ol>
    <li v-for="([start, color], index) in ranges" :key="index">
      <input type="color" :value="color" :disabled="disabled" :aria-label="`Colour for ${rangeName(ranges, index)}`" title="Choose a colour" @change="setColor($event, index)">
      <span class="name">{{ rangeName(ranges, index) }}</span>
      <label v-if="index" class="input-group">
        <span>From</span>
        <input type="number" min="1" max="100" step="1" inputmode="numeric" :value="start" :disabled="disabled" :aria-label="`First temperature of range ${index + 1}`" @change="setStart($event, index)">
        <span>°C</span>
      </label>
    </li>
  </ol>
</template>

<style scoped>
ol { display: grid; gap: 8px; margin: 0; padding: 0; list-style: none; }
li { display: grid; grid-template-columns: 44px minmax(0, 1fr) 150px; align-items: center; gap: 12px; min-height: 36px; }
.name { font-weight: 600; }
input[type=color] { width: 44px; height: 36px; padding: 4px; border: 0; border-radius: var(--radius); background: var(--field); cursor: pointer; }
input[type=color]:disabled { opacity: .5; cursor: not-allowed; }
input[type=color]::-webkit-color-swatch-wrapper { padding: 0; }
input[type=color]::-webkit-color-swatch { border: 1px solid var(--edge); border-radius: var(--radius); }
@media (max-width: 767px) { input[type=color] { height: 44px; } }
</style>
