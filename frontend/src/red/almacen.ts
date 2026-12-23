import { create } from 'zustand'
import type { Escena, Red } from '../api/tipos'

/**
 * Red que se está editando. La comparten el plano y el 3D: un cambio en uno se ve en el otro,
 * y no se pierde al pasar de una sección a otra. Se guarda en el servidor al pulsar Guardar.
 */
interface EstadoRed {
  proyecto: string | null
  version: number
  red: Red
  pasado: Red[]
  futuro: Red[]
  sucio: boolean
  seleccion: string | null
  dn: number
  material: string | null
}

const VACIA: Red = { nodos: [], tramos: [], equipos: [] }
const MAXIMO = 100

export const useRed = create<EstadoRed>(() => ({
  proyecto: null, version: 0, red: VACIA, pasado: [], futuro: [], sucio: false, seleccion: null, dn: 50, material: 'Acero',
}))
const { setState: set, getState: get } = useRed

export function cargar(proyecto: string, e: Escena) {
  const s = get()
  if (s.proyecto === proyecto && (s.sucio || s.version === e.version)) return
  const misma = s.proyecto === proyecto
  set({
    proyecto, version: e.version, red: { nodos: e.nodos, tramos: e.tramos, equipos: e.equipos }, pasado: misma ? s.pasado : [], futuro: misma ? s.futuro : [],
    sucio: false, seleccion: misma ? s.seleccion : null,
  })
}

/** Cambia la red y lo apunta para poder deshacerlo. */
export function cambiar(f: (r: Red) => Red) {
  const s = get()
  const red = f(s.red)
  if (red !== s.red) set({ red, pasado: [...s.pasado.slice(-MAXIMO), s.red], futuro: [], sucio: true })
}

/** Movimiento continuo (arrastrar): `anotar` al empezar y `mover` en cada paso, para que deshacer lo trate como uno solo. */
export function anotar() {
  const s = get()
  set({ pasado: [...s.pasado.slice(-MAXIMO), s.red], futuro: [] })
}
export function mover(f: (r: Red) => Red) {
  set((s) => ({ red: f(s.red), sucio: true }))
}

export function deshacer() {
  const s = get()
  const red = s.pasado.at(-1)
  if (red) set({ red, pasado: s.pasado.slice(0, -1), futuro: [s.red, ...s.futuro], sucio: true })
}
export function rehacer() {
  const s = get()
  const [red, ...futuro] = s.futuro
  if (red) set({ red, pasado: [...s.pasado, s.red], futuro, sucio: true })
}

export const seleccionar = (seleccion: string | null) => set({ seleccion })
export const fijarVersion = (version: number) => set({ version })
/** Tras guardar: si se ha seguido editando mientras tanto, los cambios nuevos siguen pendientes. */
export const guardada = (version: number, enviada: Red) => set((s) => ({ version, sucio: s.red !== enviada }))
export const descartar = () => set({ proyecto: null, red: VACIA, pasado: [], futuro: [], sucio: false, seleccion: null })
