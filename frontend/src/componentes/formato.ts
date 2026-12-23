import type { Dato, Valor } from '../api/tipos'

const numero = new Intl.NumberFormat('es-ES', { maximumFractionDigits: 3, useGrouping: 'always' })

export const hoy = () => {
  const d = new Date()
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

export function fecha(v: string | null | undefined) {
  const k = /^(\d{4})-(\d{2})-(\d{2})/.exec(v ?? '')
  return k ? `${k[3]}/${k[2]}/${k[1]}` : ''
}

export const fechaHora = (v: string) => new Date(v).toLocaleString('es-ES', { dateStyle: 'medium', timeStyle: 'short' })

export function valor(v: Valor) {
  if (v === null || v === '') return ''
  if (typeof v === 'number') return numero.format(v)
  return /^\d{4}-\d{2}-\d{2}$/.test(v) ? fecha(v) : v
}

export const conUnidad = (d: Pick<Dato, 'valor' | 'unidad'>) => `${valor(d.valor)} ${d.unidad ?? ''}`.trim()

/** «1.850», «1850» o «12,5» -> número. Devuelve null si no se entiende, para no guardar algo distinto de lo escrito. */
export function leerNumero(s: string): number | null {
  const t = s.trim().replace(/\s/g, '')
  if (/^-?\d{1,3}(\.\d{3})+(,\d+)?$/.test(t)) return Number(t.replaceAll('.', '').replace(',', '.'))
  if (/^-?\d+([.,]\d+)?$/.test(t)) return Number(t.replace(',', '.'))
  return null
}

export function tamano(bytes: number) {
  if (bytes < 1024) return `${bytes} B`
  const kb = bytes / 1024
  return kb < 1024 ? `${numero.format(Math.round(kb))} KB` : `${numero.format(Math.round(kb / 102.4) / 10)} MB`
}
