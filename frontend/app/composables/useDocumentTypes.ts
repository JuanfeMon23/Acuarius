export interface DocumentTypeOption { value: string, label: string }

const documentTypes = defineCatalog<CatalogEntryBase, DocumentTypeOption>({
  path: '/document-types',
  isEntry: isCatalogEntryBase,
  map: (entry) => ({ value: entry.code, label: `${entry.code} · ${entry.name}` })
})

/** Descarta el valor en memoria (pruebas). */
export const clearDocumentTypesCache = documentTypes.clearCache

/**
 * Tipos de documento activos desde `GET /document-types` (pública).
 * `options` sirve directo a `UiSelect` (`CC · Cédula de ciudadanía`). Si no
 * carga, `error` trae un mensaje legible y `load()` reintenta. El backend valida el valor enviado.
 */
export function useDocumentTypes() {
  const { items, loading, error, load } = documentTypes.useCatalog()
  return { options: items, loading, error, load }
}
