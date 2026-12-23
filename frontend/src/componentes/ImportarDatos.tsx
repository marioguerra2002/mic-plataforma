import { Download } from 'lucide-react'
import { useState } from 'react'
import { pedir } from '../api/cliente'
import { useAccion } from '../api/consultas'
import type { AccionHoja, Entrada, Ficha, Importacion } from '../api/tipos'
import { Modal } from './ui'
import { ZonaArchivo } from './ZonaArchivo'

const TITULOS: Record<AccionHoja, [string, string]> = {
  contradice: ['Contradicen la ficha', 'Se guardan los dos valores y el técnico decide. En la ficha, el dato queda por validar.'],
  corrige: ['Se corrigen', 'Ya entraron con una hoja del mismo técnico y fecha. El valor nuevo sustituye al anterior.'],
  conserva: ['No se cambian', 'En el proyecto ya hay algo distinto y se deja como está.'],
  nuevo: ['Nuevos', ''],
  pendiente: ['Quedan pendientes', 'Sin valor, con el motivo anotado en la hoja.'],
  igual: ['Ya estaban', ''],
}

export function EnlacePlantilla({ proyecto }: { proyecto?: string }) {
  return (
    <a className="enlace-icono" href={`/api${proyecto ? `/proyectos/${proyecto}` : ''}/hoja-de-datos`} download>
      <Download size={16} aria-hidden /> Descargar la plantilla de Excel
    </a>
  )
}

export function ModalImportarDatos({ proyecto, alCerrar }: { proyecto: string; alCerrar: () => void }) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const [previa, setPrevia] = useState<Importacion | null>(null)
  const json = /\.json$/i.test(archivo?.name ?? '')
  const enviarHoja = (huella?: string) => {
    const f = new FormData()
    f.append('archivo', archivo!)
    if (huella) f.append('huella', huella)
    return pedir<Importacion>(`/proyectos/${proyecto}/hoja-de-datos`, { metodo: 'POST', cuerpo: f })
  }
  const revisar = useAccion(() => enviarHoja())
  const guardar = useAccion(async () => {
    if (!json) return void (await enviarHoja(previa!.huella))
    let entrada: Entrada
    try {
      entrada = JSON.parse(await archivo!.text())
    } catch {
      throw new Error('El archivo no es un JSON válido.')
    }
    await pedir<Ficha>(`/proyectos/${proyecto}/ficha/cambios`, { metodo: 'POST', cuerpo: entrada })
  }, { proyecto, hecho: 'Datos importados' })
  const elegir = (f: File) => {
    setArchivo(f)
    setPrevia(null)
    revisar.reset()
    guardar.reset()
  }
  const paso = json || previa ? guardar : revisar
  return (
    <Modal titulo="Importar datos" ancho={previa ? 'amplio' : 'normal'} alCerrar={alCerrar} error={paso.error} ocupado={revisar.isPending || guardar.isPending}
      descripcion={previa ? 'Todavía no se ha guardado nada.' : 'Rellena la plantilla y súbela aquí. Antes de guardar verás qué cambia.'}
      enviar={json || previa ? 'Importar' : 'Revisar'} bloqueado={!archivo || (previa !== null && !previa.cambia)}
      alEnviar={() => (json || previa ? guardar.mutate(undefined, { onSuccess: alCerrar, onError: () => setPrevia(null) }) : revisar.mutate(undefined, { onSuccess: setPrevia }))}>
      {!previa && <EnlacePlantilla proyecto={proyecto} />}
      <ZonaArchivo archivo={archivo} alElegir={elegir} acepta=".xlsx,.json" />
      {!previa && <p className="tenue">También admite el JSON que prepara Claude con la skill de la ficha maestra.</p>}
      {previa && <Resumen r={previa} />}
    </Modal>
  )
}

function Resumen({ r }: { r: Importacion }) {
  const filas = [...r.datos, ...r.equipos.map((e) => ({ ...e, valor: `en el plano como ${e.codigo}`, antes: null }))]
  return (
    <>
      {!r.cambia && <div className="mensaje">{filas.length ? 'No hay nada nuevo que importar.' : 'La hoja está vacía. Rellena las celdas amarillas y guárdala antes de subirla.'}</div>}
      {r.cambia && r.abre_revision && <div className="mensaje mensaje-aviso">La revisión actual de la ficha ya está cerrada. Al importar se abre la siguiente y habrá que aprobarla de nuevo.</div>}
      {(Object.keys(TITULOS) as AccionHoja[]).map((a) => {
        const suyas = filas.filter((x) => x.accion === a)
        const [titulo, texto] = TITULOS[a]
        return suyas.length > 0 && (
          <details key={a} className="importacion" open={a === 'contradice' || a === 'corrige' || a === 'conserva'}>
            <summary>{titulo} ({suyas.length})</summary>
            {texto && <p className="tenue">{texto}</p>}
            <ul>
              {suyas.map((x) => (
                <li key={`${x.codigo}-${x.nombre}`}>
                  <span>{x.nombre}</span>
                  <span>{a === 'conserva' ? `Sigue ${x.antes ?? x.valor}` : a === 'contradice' ? `En la ficha, ${x.antes}. En la hoja, ${x.valor}` : <>{a !== 'igual' && x.antes && <><span className="tenue">{x.antes}</span> → </>}{x.valor ?? 'Sin valor'}</>}</span>
                </li>
              ))}
            </ul>
          </details>
        )
      })}
    </>
  )
}
