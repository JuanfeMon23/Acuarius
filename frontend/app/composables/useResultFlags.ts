export type ResultFlagVariant = 'success' | 'warning' | 'danger'

export interface ResultFlagEntry {
  code: string
  name: string
  sort_order: number
  is_active: boolean
  variant: ResultFlagVariant
  show_in_report: boolean
}

const VARIANTS: readonly string[] = ['success', 'warning', 'danger']

function isResultFlagEntry(entry: unknown): entry is ResultFlagEntry {
  return isCatalogEntryBase(entry)
    && VARIANTS.includes((entry as ResultFlagEntry).variant)
    && typeof (entry as ResultFlagEntry).show_in_report === 'boolean'
}

const resultFlags = defineCatalog<ResultFlagEntry, ResultFlagEntry>({
  path: '/catalogs/result-flags',
  isEntry: isResultFlagEntry,
  map: (entry) => entry
})

/** Descarta el valor en memoria (pruebas). */
export const clearResultFlagsCache = resultFlags.clearCache

/**
 * Marcas de resultado (incluye inactivas) desde `GET /catalogs/result-flags`;
 * requiere sesión y `acuarius.results.view`. Etiqueta por `name`, color por `variant`.
 */
export function useResultFlags() {
  const { items, loading, error, load } = resultFlags.useCatalog()
  return { flags: items, loading, error, load }
}
