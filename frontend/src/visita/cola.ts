import { create } from 'zustand'
import { ErrorApi, pedir } from '../api/cliente'
import { avisar } from '../componentes/avisos'
import type { Documento } from '../api/tipos'

/**
 * Lo apuntado en la visita se guarda primero en el propio móvil y después se envía. Si se corta la conexión,
 * se conserva aquí, aunque se cierre el navegador, y se vuelve a intentar.
 */
export interface Envio {
  id: string
  orden: number
  proyecto: string
  titulo: string
  /** Dato de la lista al que corresponde, para marcarlo como «por enviar». */
  dato?: string
  ruta: string
  cuerpo: unknown
  fotos: { id: string; nombre: string; tipo: string; datos: ArrayBuffer }[]
  /** Lo pone el servidor al aceptar la medida; a partir de ahí solo faltan las fotos. */
  codigo?: string
  /** El servidor lo ha rechazado: repetirlo sin cambios no sirve. */
  error?: string
}

export const useCola = create<{ envios: Envio[]; enviando: boolean }>(() => ({ envios: [], enviando: false }))
const poner = (f: (e: Envio[]) => Envio[]) => useCola.setState((s) => ({ envios: f(s.envios) }))

let abierta: Promise<IDBDatabase> | undefined
const base = () => (abierta ??= new Promise((bien, mal) => {
  const p = indexedDB.open('mic-visita', 1)
  p.onupgradeneeded = () => p.result.createObjectStore('envios', { keyPath: 'id' })
  p.onsuccess = () => bien(p.result)
  p.onerror = () => { abierta = undefined; mal(p.error) }
}))
async function guardada<T>(modo: IDBTransactionMode, f: (s: IDBObjectStore) => IDBRequest<T>): Promise<T> {
  const t = (await base()).transaction('envios', modo)
  const p = f(t.objectStore('envios'))
  return new Promise((bien, mal) => {
    t.oncomplete = () => bien(p.result)
    t.onerror = t.onabort = () => mal(t.error)
  })
}

const actualizar = async (e: Envio) => {
  await guardada('readwrite', (s) => s.put(e))
  poner((l) => l.map((x) => (x.id === e.id ? e : x)))
}
export async function descartar(id: string) {
  await guardada('readwrite', (s) => s.delete(id))
  poner((l) => l.filter((x) => x.id !== id))
}

export async function recuperar() {
  const envios = await guardada('readonly', (s) => s.getAll() as IDBRequest<Envio[]>)
  useCola.setState({ envios: envios.sort((a, b) => a.orden - b.orden) })
}

export async function encolar(e: Omit<Envio, 'orden'>) {
  const nuevo = { ...e, orden: Date.now() }
  try {
    await guardada('readwrite', (s) => s.put(nuevo))
  } catch {
    throw new Error('El navegador no ha podido guardar la medida en este dispositivo. Libera espacio o sal del modo privado y vuelve a intentarlo.')
  }
  poner((l) => [...l, nuevo])
}

async function enviar(e: Envio) {
  if (!e.codigo) {
    const r = await pedir<{ codigo: string; contradiccion: boolean }>(e.ruta, { metodo: 'POST', cuerpo: e.cuerpo })
    if (r.contradiccion) avisar(`${e.titulo}: la ficha tenía otro valor. Se han guardado los dos y hay que decidir en Ficha maestra, Contradicciones.`, 'error')
    e = { ...e, codigo: r.codigo }
    await actualizar(e)
  }
  for (const foto of e.fotos) {
    const f = new FormData()
    f.append('dato', e.codigo!)
    f.append('id', foto.id) // si se repite el envío, el servidor no duplica la foto
    f.append('archivo', new File([foto.datos], foto.nombre, { type: foto.tipo }))
    await pedir<Documento>(`/proyectos/${e.proyecto}/documentos`, { metodo: 'POST', cuerpo: f })
    e = { ...e, fotos: e.fotos.filter((x) => x.id !== foto.id) }
    await actualizar(e)
  }
  await descartar(e.id)
}

/** Envía lo pendiente por orden. Sin conexión, para y lo deja todo guardado. Devuelve cuántos ha enviado. */
export async function vaciar(): Promise<number> {
  if (useCola.getState().enviando) return 0
  useCola.setState({ enviando: true })
  let hechos = 0
  try {
    for (let e; (e = useCola.getState().envios.find((x) => !x.error));) {
      try {
        await enviar(e)
        hechos++
      } catch (x) {
        if (!(x instanceof ErrorApi) || x.estado === 0 || x.estado >= 500) break
        const actual = useCola.getState().envios.find((y) => y.id === e!.id) ?? e
        await actualizar({ ...actual, error: x.message })
      }
    }
  } finally {
    useCola.setState({ enviando: false })
  }
  return hechos
}

export async function reintentar(id: string) {
  const e = useCola.getState().envios.find((x) => x.id === id)
  if (e) await actualizar({ ...e, error: undefined })
}
