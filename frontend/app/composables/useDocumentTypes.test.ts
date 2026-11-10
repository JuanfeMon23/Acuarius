import { mockNuxtImport } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { LeoApiError } from '#leo-client/lib/errors'
import { clearDocumentTypesCache, useDocumentTypes } from './useDocumentTypes'

const { get } = vi.hoisted(() => ({ get: vi.fn() }))
mockNuxtImport('useLeoAppApi', () => () => ({ get }))

const CATALOG = [
  { code: 'CC', name: 'Cédula de ciudadanía', sort_order: 1, is_active: true },
  { code: 'PA', name: 'Pasaporte', sort_order: 2, is_active: true }
]

beforeEach(() => {
  get.mockReset()
  clearDocumentTypesCache()
  vi.useRealTimers()
})

describe('useDocumentTypes', () => {
  it('carga el catálogo y lo expone como opciones "CÓDIGO · nombre"', async () => {
    get.mockResolvedValue(CATALOG)
    const { options, loading, error } = useDocumentTypes()
    expect(loading.value).toBe(true)
    await flushPromises()
    expect(get).toHaveBeenCalledWith('/document-types')
    expect(options.value).toEqual([
      { value: 'CC', label: 'CC · Cédula de ciudadanía' },
      { value: 'PA', label: 'PA · Pasaporte' }
    ])
    expect(loading.value).toBe(false)
    expect(error.value).toBeNull()
  })

  it('si el catálogo no carga (502) deja un error legible y sin opciones', async () => {
    get.mockRejectedValue(new LeoApiError(502, 'upstream_unavailable', 'Servicio no disponible'))
    const { options, error, loading } = useDocumentTypes()
    await flushPromises()
    expect(options.value).toEqual([])
    expect(error.value).toBeTruthy()
    expect(loading.value).toBe(false)
  })

  it('una respuesta con otra forma se trata como error', async () => {
    get.mockResolvedValue({ items: [] })
    const { options, error } = useDocumentTypes()
    await flushPromises()
    expect(options.value).toEqual([])
    expect(error.value).toBeTruthy()
  })

  it('cachea 60 s, no cachea fallos y reload reintenta', async () => {
    vi.useFakeTimers()
    get.mockResolvedValue(CATALOG)
    useDocumentTypes()
    await vi.advanceTimersByTimeAsync(0)
    const second = useDocumentTypes()
    expect(second.options.value).toHaveLength(2)
    expect(get).toHaveBeenCalledTimes(1)
    await vi.advanceTimersByTimeAsync(61_000)
    useDocumentTypes()
    await vi.advanceTimersByTimeAsync(0)
    expect(get).toHaveBeenCalledTimes(2)

    clearDocumentTypesCache()
    get.mockRejectedValueOnce(new Error('red'))
    const failed = useDocumentTypes()
    await vi.advanceTimersByTimeAsync(0)
    expect(failed.error.value).toBeTruthy()
    await failed.load()
    expect(failed.error.value).toBeNull()
    expect(failed.options.value).toHaveLength(2)
  })

  it('peticiones simultáneas comparten una sola llamada', async () => {
    get.mockResolvedValue(CATALOG)
    useDocumentTypes()
    useDocumentTypes()
    await flushPromises()
    expect(get).toHaveBeenCalledTimes(1)
  })
})
