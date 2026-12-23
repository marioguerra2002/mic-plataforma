export class ErrorApi extends Error {
  constructor(mensaje: string, readonly estado: number) {
    super(mensaje)
  }
}

export async function pedir<T>(ruta: string, opciones: { metodo?: string; cuerpo?: unknown } = {}): Promise<T> {
  const { metodo = 'GET', cuerpo } = opciones
  const formulario = cuerpo instanceof FormData
  let r: Response
  try {
    r = await fetch(`/api${ruta}`, {
      method: metodo,
      headers: cuerpo && !formulario ? { 'Content-Type': 'application/json' } : undefined,
      body: formulario ? cuerpo : cuerpo === undefined ? undefined : JSON.stringify(cuerpo),
    })
  } catch {
    throw new ErrorApi('No hay conexión con el servidor. Comprueba que la plataforma está en marcha.', 0)
  }
  if (!r.ok) {
    const detalle = await r.json().then((j) => j.detail, () => null)
    throw new ErrorApi(typeof detalle === 'string' ? detalle : `El servidor ha fallado (error ${r.status}). Vuelve a intentarlo.`, r.status)
  }
  return r.status === 204 ? (undefined as T) : r.json()
}

export const urlDocumento = (proyecto: string, documento: string, ver = false) =>
  `/api/proyectos/${proyecto}/documentos/${documento}${ver ? '?ver=1' : ''}`
