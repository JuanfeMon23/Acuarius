/** Tipos y presentación de resultados (lógica pura, sin datos de salud en URLs ni almacenamiento). */

export interface OrderSummary {
  order_number: string
  date: string
  finalized_at: string | null
  status: string
  tests: string[]
  has_pdf: boolean
}

export interface OrdersPage {
  items: OrderSummary[]
  page: number
  page_size: number
  total: number
}

export interface ResultRow {
  code: string
  name: string
  section?: string | null
  value: string | number | boolean | null
  unit?: string | null
  options?: { id?: string, value?: string, label?: string, name?: string }[] | null
  reference?: string | null
  flag?: string | null
  is_reportable?: boolean
}

export interface OrderTestDetail {
  code: string
  name: string
  area?: string | null
  validated_by?: string | null
  validated_at?: string | null
  results: ResultRow[]
}

export interface OrderDetail {
  order_number: string
  tests: OrderTestDetail[]
}

export const PAGE_SIZE = 10

export type BadgeVariant = 'success' | 'warning' | 'danger' | 'neutral'

export interface CatalogStatus { code: string, name: string, is_terminal: boolean }
export interface CatalogFlag { code: string, name: string, variant: 'success' | 'warning' | 'danger', show_in_report: boolean }

/**
 * Etiqueta del estado de la orden buscando su `code` en el catálogo: `name` como
 * texto; terminal = éxito, el resto = en curso (advertencia). Si el `code` no está
 * (catálogo sin cargar o estado nuevo) se muestra el código crudo, en neutro.
 */
export function statusLabel(status: string, catalog: readonly CatalogStatus[]): { label: string, variant: BadgeVariant } {
  const entry = catalog.find((candidate) => candidate.code === status)
  if (!entry) return { label: status, variant: 'neutral' }
  return { label: entry.name, variant: entry.is_terminal ? 'success' : 'warning' }
}

/** "Hemograma, Glicemia y 2 más" */
export function testsSummary(tests: string[], max = 3): string {
  if (!tests.length) return 'Sin pruebas registradas'
  if (tests.length <= max) return tests.join(', ')
  const more = tests.length - max
  return `${tests.slice(0, max).join(', ')} y ${more} más`
}

/**
 * Marca del resultado según el catálogo: `name` como etiqueta y `variant` como color.
 * `null` si no hay marca o el catálogo indica que no se muestra (`show_in_report: false`,
 * p. ej. normal); un `code` ausente del catálogo se muestra crudo, en neutro.
 */
export function flagInfo(flag: string | null | undefined, catalog: readonly CatalogFlag[]): { label: string, tone: BadgeVariant } | null {
  if (!flag) return null
  const entry = catalog.find((candidate) => candidate.code === flag)
  if (!entry) return { label: flag, tone: 'neutral' }
  return entry.show_in_report ? { label: entry.name, tone: entry.variant } : null
}

/** Valor listo para mostrar: Sí/No, etiqueta de la opción elegida o el valor con su unidad. */
export function displayValue(row: ResultRow): string {
  const rawValue = row.value
  if (rawValue === null || rawValue === undefined || rawValue === '') return 'Sin valor'
  if (typeof rawValue === 'boolean') return rawValue ? 'Positivo' : 'Negativo'
  if (typeof rawValue === 'string' && row.options?.length) {
    const opt = row.options.find((option) => option.id === rawValue || option.value === rawValue)
    const label = opt?.label ?? opt?.name
    if (label) return label
  }
  return row.unit ? `${rawValue} ${row.unit}` : String(rawValue)
}

/** Solo los resultados que el laboratorio marcó como publicables. */
export const reportableRows = (rows: ResultRow[]) => rows.filter((row) => row.is_reportable !== false)

/** Nombre de archivo del PDF (solo caracteres seguros). */
export function pdfFilename(orderNumber: string): string {
  return `resultados-${orderNumber.replace(/[^A-Za-z0-9._-]/g, '')}.pdf`
}

export interface PatientOption { value: string, label: string }

/** Selector "Ver resultados de": yo + familiares que comparten conmigo. Valor `''` = yo. */
export function patientOptions(shares: { patient_id: string, display_name: string }[]): PatientOption[] {
  return [{ value: '', label: 'Yo' }, ...shares.map((share) => ({ value: share.patient_id, label: share.display_name }))]
}

/** Query de la API: `patient_id` solo para otra persona. */
export function listQuery(page: number, patientId: string) {
  return { page, page_size: PAGE_SIZE, ...(patientId ? { patient_id: patientId } : {}) }
}
