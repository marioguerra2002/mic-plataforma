import type { Equipo, Escena, Medidas, Nodo, Red, Tramo } from '../api/tipos'

export interface Punto { x: number; y: number }
export const PASO = 0.1
export const redondear = (v: number, paso = 0.001) => Math.round(Math.round(v / paso) * paso * 1000) / 1000
export const nuevoId = () => {
  // randomUUID solo existe en https o localhost; así funciona también desde otro equipo de la red.
  const b = crypto.getRandomValues(new Uint8Array(16))
  b[6] = (b[6] & 15) | 64
  b[8] = (b[8] & 63) | 128
  const h = [...b].map((x) => x.toString(16).padStart(2, '0')).join('')
  return `${h.slice(0, 8)}-${h.slice(8, 12)}-${h.slice(12, 16)}-${h.slice(16, 20)}-${h.slice(20)}`
}

export const PREFIJO = { union: 'N', boquilla: 'B', valvula: 'VA', suministro: 'S', transformador: 'TR', bomba: 'BO', deposito: 'DP', obstaculo: 'OB' } as const

export function siguienteEtiqueta(lista: { etiqueta: string }[], prefijo: string, cifras = 2) {
  const n = Math.max(0, ...lista.map((x) => Number(new RegExp(`^${prefijo}-(\\d+)$`).exec(x.etiqueta)?.[1] ?? 0))) + 1
  return `${prefijo}-${String(n).padStart(cifras, '0')}`
}

export const distancia = (a: Nodo, b: Nodo) => Math.hypot(b.x - a.x, b.y - a.y, b.z - a.z)

/** Las medidas de un transformador vienen siempre de la ficha. */
export function medidas(e: Equipo, transformadores: Escena['transformadores']): Medidas {
  return e.tipo === 'transformador' ? (transformadores[e.referencia ?? 'T1'] ?? { largo: null, ancho: null, alto: null }) : e
}

export function contorno(e: Equipo, m: Medidas): Punto[] {
  const g = (e.giro * Math.PI) / 180
  const [l, a] = [m.largo ?? 1, m.ancho ?? 1]
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([i, j]) => ({
    x: e.x + ((i * l) / 2) * Math.cos(g) - ((j * a) / 2) * Math.sin(g),
    y: e.y + ((i * l) / 2) * Math.sin(g) + ((j * a) / 2) * Math.cos(g),
  }))
}

export function crearNodo(red: Red, tipo: Nodo['tipo'], p: Punto, z: number): Nodo {
  return { id: nuevoId(), etiqueta: siguienteEtiqueta(red.nodos, PREFIJO[tipo]), tipo, x: redondear(p.x), y: redondear(p.y), z, giro: 0, inclinacion: tipo === 'boquilla' ? -90 : 0, descripcion: null, accesorio: null }
}

/** Añade un tubo, salvo que ya exista uno entre los mismos puntos o los dos coincidan. */
export function conTramo(red: Red, desde: string, hasta: string, dn: number, material: string | null): Red {
  if (desde === hasta || red.tramos.some((t) => (t.desde === desde && t.hasta === hasta) || (t.desde === hasta && t.hasta === desde))) return red
  const [a, b] = [desde, hasta].map((i) => red.nodos.find((n) => n.id === i)!)
  if (distancia(a, b) < 0.001) return red
  return { ...red, tramos: [...red.tramos, { id: nuevoId(), etiqueta: siguienteEtiqueta(red.tramos, 'T'), desde, hasta, dn, material }] }
}

/** Punto del tubo más cercano a `p` en planta: t va de 0 (inicio) a 1 (final). */
export function proyectar(a: Punto, b: Punto, p: Punto) {
  const [dx, dy] = [b.x - a.x, b.y - a.y]
  const l2 = dx * dx + dy * dy
  const t = l2 ? Math.min(1, Math.max(0, ((p.x - a.x) * dx + (p.y - a.y) * dy) / l2)) : 0
  return { t, distancia: Math.hypot(a.x + t * dx - p.x, a.y + t * dy - p.y) }
}

/** Inserta un nodo en medio de un tubo, que queda dividido en dos con el mismo diámetro. */
export function partirTramo(red: Red, tramo: Tramo, t: number, tipo: Nodo['tipo']): { red: Red; nodo: Nodo } {
  const [a, b] = [tramo.desde, tramo.hasta].map((i) => red.nodos.find((n) => n.id === i)!)
  const en = (k: 'x' | 'y' | 'z') => redondear(a[k] + (b[k] - a[k]) * t)
  const nodo = crearNodo(red, tipo, { x: en('x'), y: en('y') }, en('z'))
  const tramos = red.tramos.map((x) => (x.id === tramo.id ? { ...x, hasta: nodo.id } : x))
  return { red: conTramo({ ...red, nodos: [...red.nodos, nodo], tramos }, nodo.id, b.id, tramo.dn, tramo.material), nodo }
}

export function sinElemento(red: Red, id: string): Red {
  return {
    nodos: red.nodos.filter((n) => n.id !== id),
    tramos: red.tramos.filter((t) => t.id !== id && t.desde !== id && t.hasta !== id),
    equipos: red.equipos.filter((e) => e.id !== id),
  }
}

export interface DatosAnillo { separacion: number; altura: number; boquillas: number; dn: number; material: string | null }

/**
 * Anillo rectangular de tubería alrededor de un equipo, con las boquillas repartidas a distancias iguales y mirando a su centro.
 * Solo coloca piezas donde se le dice: no decide cuántas hacen falta ni comprueba caudales.
 */
export function conAnillo(red: Red, e: Equipo, m: Medidas, d: DatosAnillo): Red {
  const l = m.largo! + 2 * d.separacion
  const a = m.ancho! + 2 * d.separacion
  const perimetro = 2 * (l + a)
  const esquinas = [0, l, l + a, 2 * l + a]
  const boquillas = Array.from({ length: d.boquillas }, (_, i) => ((i + 0.5) / d.boquillas) * perimetro)
  const paradas = [
    ...boquillas.map((s) => ({ s, tipo: 'boquilla' as const })),
    ...esquinas.filter((s) => !boquillas.some((b) => Math.min(Math.abs(b - s), perimetro - Math.abs(b - s)) < 0.05)).map((s) => ({ s, tipo: 'union' as const })),
  ].sort((x, y) => x.s - y.s)
  const local = (s: number): [number, number] =>
    s < l ? [s - l / 2, -a / 2] : s < l + a ? [l / 2, s - l - a / 2] : s < 2 * l + a ? [l / 2 - (s - l - a), a / 2] : [-l / 2, a / 2 - (s - 2 * l - a)]
  const g = (e.giro * Math.PI) / 180
  let r = red
  const ids: string[] = []
  for (const { s, tipo } of paradas) {
    const [u, v] = local(s)
    const n = crearNodo(r, tipo, { x: e.x + u * Math.cos(g) - v * Math.sin(g), y: e.y + u * Math.sin(g) + v * Math.cos(g) }, d.altura)
    if (tipo === 'boquilla') {
      const [dx, dy, dz] = [e.x - n.x, e.y - n.y, e.z + m.alto! / 2 - n.z]
      n.giro = redondear((Math.atan2(dy, dx) * 180) / Math.PI, 0.1)
      n.inclinacion = redondear((Math.atan2(dz, Math.hypot(dx, dy)) * 180) / Math.PI, 0.1)
    }
    r = { ...r, nodos: [...r.nodos, n] }
    ids.push(n.id)
  }
  ids.forEach((i, k) => { r = conTramo(r, i, ids[(k + 1) % ids.length], d.dn, d.material) })
  return r
}

/** Rectángulo que contiene todo lo dibujado. */
export function limites(red: Red, recinto: Medidas, transformadores: Escena['transformadores']) {
  const p: Punto[] = [...red.nodos, ...red.equipos.flatMap((e) => contorno(e, medidas(e, transformadores)))]
  if (recinto.largo && recinto.ancho) p.push({ x: 0, y: 0 }, { x: recinto.largo, y: recinto.ancho })
  if (!p.length) return { x0: 0, y0: 0, x1: 10, y1: 8 }
  return { x0: Math.min(...p.map((q) => q.x)), y0: Math.min(...p.map((q) => q.y)), x1: Math.max(...p.map((q) => q.x)), y1: Math.max(...p.map((q) => q.y)) }
}
