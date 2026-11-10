import { mockNuxtImport } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LeoApiError } from '#leo-client/lib/errors'
import { clearOrderStatusesCache, useOrderStatuses } from './useOrderStatuses'
import { clearResultFlagsCache, useResultFlags } from './useResultFlags'

const { get } = vi.hoisted(() => ({ get: vi.fn() }))
mockNuxtImport('useLeoAppApi', () => () => ({ get }))

const STATUSES = [{ code: 'finalizada', name: 'Finalizada', sort_order: 1, is_active: true, is_terminal: true }]
const FLAGS = [{ code: 'low', name: 'Bajo', sort_order: 1, is_active: true, variant: 'warning', show_in_report: true }]

beforeEach(() => {
  get.mockReset()
  clearOrderStatusesCache()
  clearResultFlagsCache()
})

describe('useOrderStatuses', () => {
  it('carga /catalogs/order-statuses', async () => {
    get.mockResolvedValue(STATUSES)
    const { statuses, error } = useOrderStatuses()
    await flushPromises()
    expect(get).toHaveBeenCalledWith('/catalogs/order-statuses')
    expect(statuses.value).toEqual(STATUSES)
    expect(error.value).toBeNull()
  })

  it('ante un 502 deja error legible y load() reintenta', async () => {
    get.mockRejectedValueOnce(new LeoApiError(502, 'upstream_unavailable', 'Servicio no disponible'))
    const { statuses, error, load } = useOrderStatuses()
    await flushPromises()
    expect(statuses.value).toEqual([])
    expect(error.value).toBeTruthy()
    get.mockResolvedValue(STATUSES)
    await load()
    expect(error.value).toBeNull()
    expect(statuses.value).toEqual(STATUSES)
  })

  it('rechaza entradas sin is_terminal', async () => {
    get.mockResolvedValue([{ code: 'a', name: 'A' }])
    const { statuses, error } = useOrderStatuses()
    await flushPromises()
    expect(statuses.value).toEqual([])
    expect(error.value).toBeTruthy()
  })
})

describe('useResultFlags', () => {
  it('carga /catalogs/result-flags y cachea', async () => {
    get.mockResolvedValue(FLAGS)
    const first = useResultFlags()
    await flushPromises()
    const second = useResultFlags()
    expect(get).toHaveBeenCalledWith('/catalogs/result-flags')
    expect(get).toHaveBeenCalledTimes(1)
    expect(first.flags.value).toEqual(FLAGS)
    expect(second.flags.value).toEqual(FLAGS)
  })

  it('rechaza un variant fuera de success/warning/danger', async () => {
    get.mockResolvedValue([{ ...FLAGS[0], variant: 'purple' }])
    const { flags, error } = useResultFlags()
    await flushPromises()
    expect(flags.value).toEqual([])
    expect(error.value).toBeTruthy()
  })
})
