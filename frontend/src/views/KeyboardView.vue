<script setup lang="ts">
import { useId } from 'vue'
import type { Lighting } from '../api/api'
import EngineNotice from '../fans/EngineNotice.vue'
import { useEngine } from '../fans/useEngine'
import LightRangeList from '../keyboard/LightRangeList.vue'
import { useLighting } from '../keyboard/useLighting'
import AlertBox from '../ui/AlertBox.vue'
import RangeSlider from '../ui/RangeSlider.vue'
import SelectMenu from '../ui/SelectMenu.vue'

const SOURCES = [{ value: 'cpu', label: 'CPU temperature' }, { value: 'gpu', label: 'GPU temperature' }]
const id = useId()
const { loading, usable } = useEngine()
const { light, brightness, error, save } = useLighting()
const isOn = (event: Event) => (event.target as HTMLInputElement).checked
</script>

<template>
  <div class="page">
    <h2 class="sr-only">Keyboard</h2>
    <EngineNotice />
    <template v-if="light">
      <AlertBox v-if="light.enabled && light.error" tone="warning" title="The keyboard did not take the colour">The engine tries again every 30 seconds. The fans are not affected. {{ light.error }}</AlertBox>
      <p v-if="error" class="error" role="alert">The change was not saved. {{ error }}</p>
      <div class="grid wide">
        <section class="panel">
          <h3>Keyboard light</h3>
          <label class="switch"><span>Colour by temperature<span class="hint">Works without this window. When you turn it off, the keyboard keeps its last colour.</span></span><input type="checkbox" role="switch" :checked="light.enabled" :disabled="!usable" @change="save({ enabled: isOn($event) })"></label>
          <div class="field">
            <span class="label">Follow</span>
            <SelectMenu :value="light.source" label="Follow" :options="SOURCES" :disabled="!usable" @update:value="save({ source: $event as Lighting['source'] })" />
            <p class="hint">While the GPU is off, it counts as cold.</p>
          </div>
          <label class="switch"><span>Smooth colour changes<span class="hint">Fades to the next colour in one second. Off: changes at once.</span></span><input type="checkbox" role="switch" :checked="light.transition" :disabled="!usable" @change="save({ transition: isOn($event) })"></label>
          <div class="field">
            <label :for="`${id}-brightness`">Brightness</label>
            <div class="brightness">
              <RangeSlider :id="`${id}-brightness`" v-model="brightness" :step="5" :disabled="!usable" :aria-valuetext="`${brightness} %`" />
              <output class="number" :for="`${id}-brightness`">{{ brightness }} %</output>
            </div>
          </div>
        </section>
        <section class="panel">
          <h3>Temperature ranges</h3>
          <LightRangeList :ranges="light.ranges" :disabled="!usable" @save="save({ ranges: $event })" />
          <p class="hint line">Changes are saved at once. A colour stays until the chip is 2 °C below its range, so it does not flicker.</p>
        </section>
      </div>
    </template>
    <div v-else-if="loading" class="grid wide" aria-hidden="true"><div v-for="n in 2" :key="n" class="skeleton room" /></div>
    <p class="sr-only" role="status">{{ loading ? 'Loading keyboard settings…' : '' }}</p>
  </div>
</template>

<style scoped>
.line { margin: 0; }
.room { min-height: 320px; }
.brightness { display: grid; grid-template-columns: minmax(0, 1fr) 6ch; align-items: center; gap: 16px; }
.brightness > output { text-align: end; }
</style>
