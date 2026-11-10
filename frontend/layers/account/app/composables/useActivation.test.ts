import { mockNuxtImport } from '@nuxt/test-utils/runtime'
import { flushPromises } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { LeoApiError } from '#leo-client/lib/errors'
import { useActivation } from './useActivation'

const { get, post } = vi.hoisted(() => ({ get: vi.fn(), post: vi.fn() }))
mockNuxtImport('useLeoAppApi', () => () => ({ get, post }))

describe('useActivation', () => {
  it('un 422 sobre document_type queda en ese campo y devuelve al paso de los datos', async () => {
    get.mockResolvedValue(null)
    post.mockRejectedValue(new LeoApiError(422, 'validation_error', 'Algunos datos no son válidos.', [
      { field: 'document_type', message: 'Tipo de documento no válido.' }
    ]))
    const { form, step, failure, submit } = useActivation()
    form.resetForm({
      values: {
        code: 'ABCDE-FGHJK', document_type: 'ZZ', document_number: '123456789', birth_date: '1990-05-17',
        username: 'ana.perez', email: 'ana@correo.com', password: 'Clave-Segura-2026', password_confirm: 'Clave-Segura-2026'
      }
    })
    step.value = 2
    await flushPromises() // deja asentarse la validación inicial y la política antes de enviar
    await submit()
    await flushPromises()
    expect(form.errors.value.document_type).toBe('Tipo de documento no válido.')
    expect(failure.value?.kind).toBe('validation')
    expect(step.value).toBe(1)
  })
})
