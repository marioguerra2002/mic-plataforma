import { Redo2, Save, Undo2 } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { useBlocker } from 'react-router'
import { urlDocumento } from '../api/cliente'
import { useAccion } from '../api/consultas'
import type { Documento } from '../api/tipos'
import { Boton, Modal } from '../componentes/ui'
import { cambiar, descartar, deshacer, rehacer, seleccionar, useRed } from './almacen'
import { sinElemento } from './geometria'
import type { useEditorRed } from './usarRed'

type Guardar = ReturnType<typeof useEditorRed>['guardar']

/** Deshacer, rehacer y guardar, con sus atajos de teclado y el aviso al salir con cambios. */
export function BarraRed({ id, guardar }: { id: string; guardar: Guardar }) {
  const { pasado, futuro, sucio } = useRed()
  const bloqueo = useBlocker(({ nextLocation }) => useRed.getState().sucio && !new RegExp(`^/proyectos/${id}/(planos|3d)$`).test(nextLocation.pathname))
  useEffect(() => {
    const tecla = (e: KeyboardEvent) => {
      const escribiendo = (e.target as HTMLElement).closest?.('input, textarea, select, dialog')
      const mando = e.ctrlKey || e.metaKey
      if (mando && e.key.toLowerCase() === 's') {
        e.preventDefault()
        if (useRed.getState().sucio && !guardar.isPending) guardar.mutate(undefined)
      } else if (escribiendo) return
      else if (mando && e.key.toLowerCase() === 'z') {
        e.preventDefault()
        if (e.shiftKey) rehacer()
        else deshacer()
      } else if (mando && e.key.toLowerCase() === 'y') {
        e.preventDefault()
        rehacer()
      } else if (e.key === 'Delete' || e.key === 'Backspace') {
        const s = useRed.getState().seleccion
        if (s) {
          cambiar((r) => sinElemento(r, s))
          seleccionar(null)
        }
      }
    }
    const avisa = (e: BeforeUnloadEvent) => { if (useRed.getState().sucio) e.preventDefault() }
    addEventListener('keydown', tecla)
    addEventListener('beforeunload', avisa)
    return () => {
      removeEventListener('keydown', tecla)
      removeEventListener('beforeunload', avisa)
    }
  }, [guardar])
  return (
    <>
      <button type="button" className="icono" title="Deshacer (Ctrl+Z)" aria-label="Deshacer" disabled={!pasado.length} onClick={deshacer}><Undo2 size={17} /></button>
      <button type="button" className="icono" title="Rehacer (Ctrl+Y)" aria-label="Rehacer" disabled={!futuro.length} onClick={rehacer}><Redo2 size={17} /></button>
      <Boton icono={<Save size={16} />} disabled={!sucio} ocupado={guardar.isPending} onClick={() => guardar.mutate(undefined)}>{sucio ? 'Guardar' : 'Guardado'}</Boton>
      {bloqueo.state === 'blocked' && (
        <Modal titulo="El trazado tiene cambios sin guardar" enviar="Salir sin guardar" peligro alCerrar={() => bloqueo.reset()}
          alEnviar={() => { descartar(); bloqueo.proceed() }}>
          <p>Si sales ahora, se pierden los cambios desde la última vez que guardaste.</p>
        </Modal>
      )}
    </>
  )
}

export function ModalGenerar({ id, titulo, descripcion, formatos, guardar, crear, children, alCerrar }: {
  id: string; titulo: string; descripcion: string; formatos: { id: string; nombre: string; uso: string }[]; guardar: Guardar
  crear: (formatos: string[]) => Promise<Documento[]>; children?: ReactNode; alCerrar: () => void
}) {
  const [elegidos, setElegidos] = useState(formatos.slice(0, 2).map((f) => f.id))
  const generar = useAccion(async () => {
    if (useRed.getState().sucio) await guardar.mutateAsync(undefined)
    return crear(elegidos)
  }, { proyecto: id })
  if (generar.data) {
    return (
      <Modal titulo="Archivos generados" descripcion="También están en Documentos, en la carpeta 05 Planos." alCerrar={alCerrar}>
        {generar.data[0].situacion?.startsWith('BORRADOR') && (
          <div className="mensaje mensaje-aviso">Salen marcados como borrador porque la ficha no está aprobada o faltan medidas.</div>
        )}
        <div className="opciones">
          {generar.data.map((d) => <a key={d.id} className="boton" href={urlDocumento(id, d.id)}>Descargar {d.nombre}</a>)}
        </div>
      </Modal>
    )
  }
  return (
    <Modal titulo={titulo} descripcion={descripcion} enviar="Generar" alCerrar={alCerrar} bloqueado={!elegidos.length} error={generar.error} ocupado={generar.isPending}
      alEnviar={() => generar.mutate(undefined)}>
      <fieldset className="opciones">
        <legend>Formatos</legend>
        {formatos.map((f) => (
          <label key={f.id} className="opcion">
            <input type="checkbox" checked={elegidos.includes(f.id)} onChange={(e) => setElegidos((x) => e.target.checked ? [...x, f.id] : x.filter((y) => y !== f.id))} />
            <span>{f.nombre}<small>{f.uso}</small></span>
          </label>
        ))}
      </fieldset>
      {children}
    </Modal>
  )
}
