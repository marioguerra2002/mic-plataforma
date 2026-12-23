import { expect, test } from 'vitest'
import type { Equipo, Red } from '../api/tipos'
import { conAnillo, conTramo, crearNodo, distancia, medidas, partirTramo, siguienteEtiqueta, sinElemento } from './geometria'

const vacia: Red = { nodos: [], tramos: [], equipos: [] }
const trafo: Equipo = { id: 'e', etiqueta: 'TR-1', tipo: 'transformador', referencia: 'T1', x: 5, y: 4, z: 0, giro: 0, largo: null, ancho: null, alto: null, descripcion: null }
const m = { largo: 2, ancho: 1, alto: 2 }

function dosNodos() {
  const a = crearNodo(vacia, 'union', { x: 0, y: 0 }, 0)
  const b = crearNodo({ ...vacia, nodos: [a] }, 'union', { x: 4, y: 0 }, 2)
  return conTramo({ ...vacia, nodos: [a, b] }, a.id, b.id, 50, 'Acero')
}

test('las etiquetas siguen a la más alta, sin reutilizar huecos', () => {
  expect(siguienteEtiqueta([{ etiqueta: 'B-01' }, { etiqueta: 'B-07' }, { etiqueta: 'BO-09' }], 'B')).toBe('B-08')
})

test('no se duplica un tubo ni se une un punto consigo mismo', () => {
  const r = dosNodos()
  expect(conTramo(r, r.nodos[1].id, r.nodos[0].id, 80, null)).toBe(r)
  expect(conTramo(r, r.nodos[0].id, r.nodos[0].id, 80, null)).toBe(r)
})

test('partir un tubo conserva longitud, diámetro y pendiente', () => {
  const r = dosNodos()
  const total = distancia(r.nodos[0], r.nodos[1])
  const { red, nodo } = partirTramo(r, r.tramos[0], 0.25, 'boquilla')
  expect([nodo.x, nodo.y, nodo.z]).toEqual([1, 0, 0.5])
  const largo = red.tramos.map((t) => distancia(red.nodos.find((n) => n.id === t.desde)!, red.nodos.find((n) => n.id === t.hasta)!))
  expect(largo[0] + largo[1]).toBeCloseTo(total, 3)
  expect(red.tramos.map((t) => t.dn)).toEqual([50, 50])
})

test('borrar un nodo borra sus tubos', () => {
  const r = dosNodos()
  expect(sinElemento(r, r.nodos[0].id)).toMatchObject({ nodos: [r.nodos[1]], tramos: [] })
})

test.each([1, 4, 6, 8, 16])('anillo cerrado con %i boquillas a la separación pedida', (n) => {
  const r = conAnillo(vacia, trafo, m, { separacion: 0.5, altura: 2.5, boquillas: n, dn: 50, material: null })
  expect(r.nodos.filter((x) => x.tipo === 'boquilla')).toHaveLength(n)
  expect(r.tramos).toHaveLength(r.nodos.length)
  for (const x of r.nodos) {
    expect(Math.min(Math.abs(Math.abs(x.x - 5) - 1.5), Math.abs(Math.abs(x.y - 4) - 1))).toBeLessThan(0.002)
    expect(x.z).toBe(2.5)
    expect(r.tramos.filter((t) => t.desde === x.id || t.hasta === x.id)).toHaveLength(2)
  }
  const largo = r.tramos.reduce((s, t) => s + distancia(r.nodos.find((q) => q.id === t.desde)!, r.nodos.find((q) => q.id === t.hasta)!), 0)
  expect(Math.abs(largo - 10)).toBeLessThan(0.3)
  expect(new Set(r.nodos.map((x) => x.etiqueta)).size).toBe(r.nodos.length)
})

test('las boquillas del anillo miran hacia el equipo y hacia abajo', () => {
  const r = conAnillo(vacia, trafo, m, { separacion: 0.5, altura: 2.5, boquillas: 6, dn: 50, material: null })
  for (const b of r.nodos.filter((x) => x.tipo === 'boquilla')) {
    const g = (b.giro * Math.PI) / 180
    expect(Math.cos(g) * (5 - b.x) + Math.sin(g) * (4 - b.y)).toBeGreaterThan(0)
    expect(b.inclinacion).toBeLessThan(0)
  }
})

test('las medidas de un transformador salen de la ficha', () => {
  expect(medidas({ ...trafo, referencia: 'T2', largo: 99 }, { T1: m, T2: { largo: 3, ancho: null, alto: 1 } })).toEqual({ largo: 3, ancho: null, alto: 1 })
})
