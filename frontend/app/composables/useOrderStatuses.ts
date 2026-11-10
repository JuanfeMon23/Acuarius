export interface OrderStatusEntry {
  code: string
  name: string
  sort_order: number
  is_active: boolean
  is_terminal: boolean
}

function isOrderStatusEntry(entry: unknown): entry is OrderStatusEntry {
  return isCatalogEntryBase(entry) && typeof (entry as OrderStatusEntry).is_terminal === 'boolean'
}

const orderStatuses = defineCatalog<OrderStatusEntry, OrderStatusEntry>({
  path: '/catalogs/order-statuses',
  isEntry: isOrderStatusEntry,
  map: (entry) => entry
})

/** Descarta el valor en memoria (pruebas). */
export const clearOrderStatusesCache = orderStatuses.clearCache

/**
 * Estados de orden (incluye inactivos) desde `GET /catalogs/order-statuses`;
 * requiere sesión y `acuarius.results.view`. La etiqueta sale de `name`.
 */
export function useOrderStatuses() {
  const { items, loading, error, load } = orderStatuses.useCatalog()
  return { statuses: items, loading, error, load }
}
