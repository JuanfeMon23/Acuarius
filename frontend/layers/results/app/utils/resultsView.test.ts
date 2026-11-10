import { describe, expect, it } from 'vitest'
import { displayValue, flagInfo, listQuery, patientOptions, pdfFilename, reportableRows, statusLabel, testsSummary } from './resultsView'

const STATUSES = [
  { code: 'finalizada', name: 'Finalizada', is_terminal: true },
  { code: 'en_laboratorio', name: 'En laboratorio', is_terminal: false }
]
const FLAGS = [
  { code: 'normal', name: 'Normal', variant: 'success' as const, show_in_report: false },
  { code: 'critical_high', name: 'Muy alto', variant: 'danger' as const, show_in_report: true },
  { code: 'low', name: 'Bajo', variant: 'warning' as const, show_in_report: true }
]

describe('resultsView', () => {
  it('estado: etiqueta por name y color por is_terminal', () => {
    expect(statusLabel('finalizada', STATUSES)).toEqual({ label: 'Finalizada', variant: 'success' })
    expect(statusLabel('en_laboratorio', STATUSES)).toEqual({ label: 'En laboratorio', variant: 'warning' })
  })
  it('estado ausente del catálogo muestra el code crudo en neutro', () => {
    expect(statusLabel('otro', STATUSES)).toEqual({ label: 'otro', variant: 'neutral' })
    expect(statusLabel('finalizada', [])).toEqual({ label: 'finalizada', variant: 'neutral' })
  })
  it('resumen de pruebas', () => {
    expect(testsSummary([])).toBe('Sin pruebas registradas')
    expect(testsSummary(['A', 'B'])).toBe('A, B')
    expect(testsSummary(['A', 'B', 'C', 'D', 'E'])).toBe('A, B, C y 2 más')
  })
  it('marcas: name y variant del catálogo; show_in_report=false no se muestra', () => {
    expect(flagInfo('normal', FLAGS)).toBeNull()
    expect(flagInfo(null, FLAGS)).toBeNull()
    expect(flagInfo('critical_high', FLAGS)).toEqual({ label: 'Muy alto', tone: 'danger' })
    expect(flagInfo('low', FLAGS)).toEqual({ label: 'Bajo', tone: 'warning' })
  })
  it('marca ausente del catálogo muestra el code crudo en neutro', () => {
    expect(flagInfo('rara', FLAGS)).toEqual({ label: 'rara', tone: 'neutral' })
  })
  it('valor mostrado', () => {
    const base = { code: 'x', name: 'x' }
    expect(displayValue({ ...base, value: 5.2, unit: 'mg/dL' })).toBe('5.2 mg/dL')
    expect(displayValue({ ...base, value: true })).toBe('Positivo')
    expect(displayValue({ ...base, value: null })).toBe('Sin valor')
    expect(displayValue({ ...base, value: 'o1', options: [{ id: 'o1', label: 'Reactivo' }] })).toBe('Reactivo')
  })
  it('filtra no publicables', () => {
    expect(reportableRows([{ code: 'a', name: 'a', value: 1, is_reportable: false }, { code: 'b', name: 'b', value: 1 }]).map((row) => row.code)).toEqual(['b'])
  })
  it('nombre de PDF seguro', () => {
    expect(pdfFilename('A-001/../x')).toBe('resultados-A-001..x.pdf')
  })
  it('selector y query', () => {
    expect(patientOptions([{ patient_id: 'p1', display_name: 'Ana' }])).toEqual([{ value: '', label: 'Yo' }, { value: 'p1', label: 'Ana' }])
    expect(listQuery(2, '')).toEqual({ page: 2, page_size: 10 })
    expect(listQuery(1, 'p1')).toEqual({ page: 1, page_size: 10, patient_id: 'p1' })
  })
})
