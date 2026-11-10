/** Vigencia en memoria; el servidor responde con `Cache-Control: max-age=60`. */
const CACHE_TTL_MS = 60_000

export interface CatalogEntryBase { code: string, name: string }

export function isCatalogEntryBase(entry: unknown): entry is CatalogEntryBase {
  return !!entry && typeof (entry as CatalogEntryBase).code === 'string' && typeof (entry as CatalogEntryBase).name === 'string'
}

interface CatalogDefinition<Entry, Item> {
  /** Ruta bajo la base de la API, p. ej. `/document-types`. */
  path: string
  /** Valida la forma de cada entrada recibida. */
  isEntry: (entry: unknown) => entry is Entry
  /** Convierte cada entrada al valor que expone el composable. */
  map: (entry: Entry) => Item
}

/**
 * Fábrica de composables de catálogos servidos por la API (el catálogo vive en
 * BD, nunca en el código). Cada catálogo tiene su caché en memoria de 60 s y
 * comparte una sola petición en vuelo. Si no carga (502, red), `error` trae un
 * mensaje legible, `items` queda vacío y `load()` reintenta; los fallos no se cachean.
 */
export function defineCatalog<Entry, Item>(definition: CatalogDefinition<Entry, Item>) {
  let cached: { items: Item[], at: number } | null = null
  let inFlight: Promise<Item[]> | null = null

  function clearCache() {
    cached = null
    inFlight = null
  }

  function useCatalog() {
    const api = useLeoAppApi()
    const fresh = () => (cached && Date.now() - cached.at < CACHE_TTL_MS ? cached.items : null)
    const initial = fresh()
    const items = ref<Item[]>(initial ?? [])
    const loading = ref(!initial)
    const error = ref<string | null>(null)

    async function fetchItems(): Promise<Item[]> {
      const value = await api.get<unknown>(definition.path)
      if (!Array.isArray(value) || !value.every(definition.isEntry)) throw new Error(`Respuesta inválida de ${definition.path}`)
      const loaded = value.map(definition.map)
      cached = { items: loaded, at: Date.now() }
      return loaded
    }

    async function load(): Promise<void> {
      const hit = fresh()
      if (hit) {
        items.value = hit
        loading.value = false
        error.value = null
        return
      }
      loading.value = true
      error.value = null
      try {
        inFlight ??= fetchItems().finally(() => { inFlight = null })
        items.value = await inFlight
      } catch (err) {
        items.value = []
        error.value = leoErrorMessage(err)
      } finally {
        loading.value = false
      }
    }

    void load()

    return { items, loading, error, load }
  }

  return { useCatalog, clearCache }
}
