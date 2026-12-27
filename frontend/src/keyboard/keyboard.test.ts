import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, expect, test, vi } from 'vitest'
import { apiKey } from '../api/api'
import type { LightRange } from '../api/api'
import { demoApi } from '../api/demo'
import { ApiError } from '../api/host'
import { clearData, put } from '../lib/data'
import KeyboardView from '../views/KeyboardView.vue'
import { moveStart, rangeName } from './light-ranges'

const RANGES: LightRange[] = [[0, '#0000ff'], [50, '#00ff00'], [70, '#ff0000']]

beforeEach(clearData)

test('a range always starts between its neighbours', () => {
  expect(moveStart(RANGES, 1, 90)[1]).toEqual([69, '#00ff00'])
  expect(moveStart(RANGES, 1, -4)[1]).toEqual([1, '#00ff00'])
  expect(moveStart(RANGES, 2, 300)[2]).toEqual([100, '#ff0000'])
  expect([moveStart(RANGES, 0, 9), moveStart(RANGES, 1, NaN)]).toEqual([RANGES, RANGES])
  expect(RANGES.map((_, index) => rangeName(RANGES, index))).toEqual(['Below 50 °C', '50 to 69 °C', '70 °C and hotter'])
})

test('a change sends all settings, and a refused one goes back', async () => {
  const setLighting = vi.fn(async () => {}), api = { ...demoApi(0), setLighting }
  put(api, 'state', await api.getState())
  const page = mount(KeyboardView, { global: { provide: { [apiKey as symbol]: api } } })
  await page.get('input[type=range]').setValue(40)
  await page.findAll('input[type=color]')[1]!.setValue('#123456')
  await flushPromises()
  expect(setLighting).toHaveBeenLastCalledWith(expect.objectContaining({ enabled: true, source: 'cpu', brightness: 40, ranges: expect.arrayContaining([[50, '#123456']]) }))

  setLighting.mockRejectedValueOnce(new ApiError('failed', 'No.'))
  const smooth = page.findAll<HTMLInputElement>('input[role=switch]')[1]!
  await smooth.setValue(false)
  await flushPromises()
  expect([smooth.element.checked, page.get('.error').text()]).toEqual([true, 'The change was not saved. No.'])
  page.unmount()
})
