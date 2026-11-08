import { mockNuxtImport, mountSuspended } from '@nuxt/test-utils/runtime'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { enableAutoUnmount } from '@vue/test-utils'
import { LeoApiError } from '#leo-client/lib/errors'
import ProfilePasswordCard from './ProfilePasswordCard.vue'

enableAutoUnmount(afterEach)

mockNuxtImport('usePasswordPolicy', async () => {
  const { ref } = await import('vue')
  const policy = ref({ min_length: 12, max_length: 128, require_lowercase: true, require_uppercase: true, require_digit: true, require_symbol: true })
  return () => ({ policy, load: vi.fn() })
})

// vee-validate valida de forma asíncrona: se espera a que termine.
const settle = () => new Promise<void>(resolve => setTimeout(resolve, 30))

async function mountCard(change = vi.fn().mockResolvedValue(undefined)) {
  const wrapper = await mountSuspended(ProfilePasswordCard, { props: { change } })
  return { wrapper, change }
}
type W = Awaited<ReturnType<typeof mountCard>>['wrapper']
const inputs = (wrapper: W) => ({
  current: wrapper.get('input[autocomplete="current-password"]'),
  next: wrapper.findAll('input[autocomplete="new-password"]')[0]!,
  confirm: wrapper.findAll('input[autocomplete="new-password"]')[1]!
})
async function fill(wrapper: W, current = 'Vieja#Clave1', next = 'Nueva#Clave12', confirm = next) {
  const fields = inputs(wrapper)
  await fields.current.setValue(current)
  await fields.next.setValue(next)
  await fields.confirm.setValue(confirm)
  await wrapper.get('form').trigger('submit')
  await settle()
}

describe('ProfilePasswordCard', () => {
  it('muestra los requisitos en vivo', async () => {
    const { wrapper } = await mountCard()
    expect(wrapper.get('[data-testid="password-requirements"]').text()).toContain('(pendiente)')
    await inputs(wrapper).next.setValue('Nueva#Clave12')
    await settle()
    expect(wrapper.get('[data-testid="password-requirements"]').text()).not.toContain('(pendiente)')
  })

  it('contraseña débil o sin confirmar no se envía', async () => {
    const { wrapper, change } = await mountCard()
    await fill(wrapper, 'Vieja#Clave1', 'corta', 'otra')
    expect(change).not.toHaveBeenCalled()
    expect(wrapper.text()).toContain('aún no cumple todos los requisitos')
  })

  it('éxito: envía, limpia los campos y avisa del cierre de otras sesiones', async () => {
    const { wrapper, change } = await mountCard()
    await fill(wrapper)
    expect(change).toHaveBeenCalledWith({ current_password: 'Vieja#Clave1', new_password: 'Nueva#Clave12' })
    const fields = inputs(wrapper)
    for (const el of [fields.current, fields.next, fields.confirm]) expect((el.element as HTMLInputElement).value).toBe('')
    expect(wrapper.get('[data-testid="password-success"]').text()).toContain('otras sesiones')
  })

  it('403 invalid_credentials marca la contraseña actual y la vacía', async () => {
    const { wrapper } = await mountCard(vi.fn().mockRejectedValue(new LeoApiError(403, 'invalid_credentials', 'x')))
    await fill(wrapper)
    expect(wrapper.text()).toContain('La contraseña actual no es correcta.')
    expect((inputs(wrapper).current.element as HTMLInputElement).value).toBe('')
    expect(wrapper.find('[data-testid="password-success"]').exists()).toBe(false)
  })

  it('422 con details[].code de la política muestra el requisito en la contraseña nueva', async () => {
    const err = new LeoApiError(422, 'validation_error', 'Revisa los datos enviados.', [{ field: 'new_password', message: 'x', code: 'no_symbol' }])
    const { wrapper } = await mountCard(vi.fn().mockRejectedValue(err))
    await fill(wrapper)
    expect(wrapper.text()).toContain('La contraseña debe incluir un símbolo.')
  })

  it('429 bloquea el botón con cuenta regresiva', async () => {
    const { wrapper } = await mountCard(vi.fn().mockRejectedValue(new LeoApiError(429, 'rate_limited', 'x', null, 30)))
    await fill(wrapper)
    expect(wrapper.get('[data-testid="password-save"]').attributes('disabled')).toBeDefined()
    expect(wrapper.get('[data-testid="password-wait"]').text()).toContain('30')
  })
})
