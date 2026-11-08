import { mountSuspended } from '@nuxt/test-utils/runtime'
import { describe, expect, it } from 'vitest'
import OrderPdfButton from './OrderPdfButton.vue'

describe('OrderPdfButton', () => {
  it('emite la orden al pulsar y tiene nombre accesible', async () => {
    const wrapper = await mountSuspended(OrderPdfButton, { props: { orderNumber: 'A-1' } })
    const btn = wrapper.get('button')
    expect(btn.attributes('aria-label')).toBe('Descargar PDF de la orden A-1')
    await btn.trigger('click')
    expect(wrapper.emitted('download')![0]).toEqual(['A-1'])
  })

  it('en descarga muestra el estado y no emite de nuevo', async () => {
    const wrapper = await mountSuspended(OrderPdfButton, { props: { orderNumber: 'A-1', loading: true } })
    expect(wrapper.text()).toContain('Descargando')
    expect(wrapper.get('button').attributes('aria-busy')).toBe('true')
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('download')).toBeUndefined()
  })
})
