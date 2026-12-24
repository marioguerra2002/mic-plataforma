import { Check, Undo2, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { pedir } from '../../api/cliente'
import { useAccion, useCatalogo } from '../../api/consultas'
import { avisar } from '../../componentes/avisos'
import type { Hallazgo, RevisionMemoria, TextosMemoria } from '../../api/tipos'
import { fechaHora } from '../../componentes/formato'
import { Boton, Modal } from '../../componentes/ui'

const minutos = (segundos: number) => {
  const n = Math.max(1, Math.round(segundos / 60))
  return n === 1 ? '1 minuto' : `${n} minutos`
}

export function EnMarcha({ hechas, total, segundos }: { hechas: number; total: number; segundos: number | undefined }) {
  return (
    <div className="mensaje" role="status"><div>
      <strong>Revisando la memoria con IA{total > 1 && `: lectura ${Math.min(hechas + 1, total)} de ${total}`}</strong>
      {total > 1 && <progress max={total} value={hechas} aria-label="Lecturas terminadas" />}
      <div>{segundos ? `En total suele tardar unos ${minutos(segundos)}.` : 'Puede tardar unos minutos.'} Puedes salir de esta pantalla: seguirá trabajando.</div>
    </div></div>
  )
}

/** Avisa cuando acaba la revisión que estaba en marcha, la haya pedido esta ventana u otra. */
export function useFinRevision(t: TextosMemoria) {
  const antes = useRef(t)
  useEffect(() => {
    const a = antes.current
    antes.current = t
    if (!a.revisando || t.revisando || t.fallo_revision) return
    if (!t.revision || new Date(t.revision.creada) < new Date(a.revisando.desde)) return avisar('La revisión con IA se ha interrumpido. Vuelve a pedirla.', 'error')
    const n = t.revision.hallazgos.filter((h) => h.estado === 'pendiente' && h.motivos.length).length
    avisar(`Revisión terminada.${n ? ` Hay que comprobar a mano ${n === 1 ? '1 aviso' : `${n} avisos`}.` : ''}`)
  }, [t])
}

/** Pide la revisión. Sin clave explica qué falta, para que el botón no parezca averiado. */
export function ModalRevisar({ id, lectura, guardar, alCerrar }: { id: string; lectura: TextosMemoria['lectura_local']; guardar: () => Promise<void>; alCerrar: () => void }) {
  const ia = useCatalogo().data!.ia
  const [permiso, setPermiso] = useState(false)
  const revisar = useAccion(async () => {
    await guardar()
    return pedir<TextosMemoria>(`/proyectos/${id}/memoria/revision`, { metodo: 'POST' })
  }, { proyecto: id })
  const descripcion = 'Busca contradicciones, explicaciones incompletas, frases confusas, faltas de ortografía y texto que no encaja con el proyecto.'
  if (!ia.memoria) {
    return (
      <Modal titulo="Revisar la memoria con IA" descripcion={descripcion} alCerrar={alCerrar}>
        <div className="mensaje mensaje-aviso"><div><strong>Desactivada: falta configurar la IA.</strong>
          <div>Puede ser un modelo en vuestro ordenador o la API de Claude, que es de pago por uso. El README explica cómo activar cada una en el archivo <code>.env</code>. Mientras tanto, la página ya avisa de las cifras y normas escritas a mano, y la auditoría compara el Word con la ficha.</div></div></div>
      </Modal>
    )
  }
  return (
    <Modal titulo="Revisar la memoria con IA" descripcion={descripcion} enviar="Revisar" bloqueado={ia.memoria === 'claude' && !permiso} ocupado={revisar.isPending} error={revisar.error}
      alCerrar={alCerrar} alEnviar={() => revisar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>No cambia nada por su cuenta: tú aceptas o descartas cada propuesta.</p>
      {ia.memoria === 'local' ? <>
        <p>La lee un modelo que funciona en vuestro propio ordenador. El texto no se envía a internet. {!!lectura?.segundos && `Con lo que hay escrito, suele tardar unos ${minutos(lectura.segundos)}.`}</p>
        <p>Puede dejarse errores: en las pruebas, 1 o 2 de cada 10.</p>
        {(lectura?.partes ?? 0) > 1 && <div className="mensaje mensaje-aviso"><div>Es una memoria larga y se leerá por partes. No se compararán las frases de una parte con las de otra.</div></div>}
      </> : <label className="opcion">
        <input type="checkbox" checked={permiso} onChange={(e) => setPermiso(e.target.checked)} />
        <span>El despacho permite enviar esta memoria a Anthropic
          <small>Se envían los textos y los datos de la ficha, salvo el titular, el emplazamiento y el técnico. Anthropic los conserva 30 días. Si has escrito nombres a mano en el texto, también se envían.</small></span>
      </label>}
    </Modal>
  )
}

const RESULTADO: Record<string, string> = { aceptado: 'Corregido', descartado: 'Descartado', cambiado: 'Texto ya cambiado' }

export function PanelRevision({ id, revision, sucio, alIr, alAplicar }: {
  id: string; revision: RevisionMemoria; sucio: boolean; alIr: (apartado: string, frase: string) => void; alAplicar: (t: TextosMemoria) => void
}) {
  const secciones = useCatalogo().data!.secciones_memoria
  const [comprobados, setComprobados] = useState<number[]>([])
  const decidir = useAccion((e: { h: Hallazgo; decision: 'aceptado' | 'descartado' | 'pendiente' }) =>
    pedir<TextosMemoria>(`/proyectos/${id}/memoria/revision/${e.h.id}`, { metodo: 'POST', cuerpo: { decision: e.decision, comprobado: comprobados.includes(e.h.id) } }), { proyecto: id, fallo: 'aviso' })
  const pendientes = revision.hallazgos.filter((h) => h.estado === 'pendiente')
  const manuales = pendientes.filter((h) => h.motivos.length).length
  const resueltos = revision.hallazgos.filter((h) => h.estado !== 'pendiente')
  return (
    <section className="panel" aria-label="Revisión con IA">
      <div className="panel-cabecera">
        <h2>Revisión con IA</h2>
        <span className="tenue">{pendientes.length ? `${pendientes.length} sin resolver` : 'Nada pendiente'} · {fechaHora(revision.creada)}{revision.modelo && ` · ${revision.modelo}`}</span>
      </div>
      {(manuales > 0 || revision.poco_segura) && (
        <div className="mensaje mensaje-aviso revision-manual"><div><strong>Hace falta revisión manual</strong>
          <ul>
            {manuales > 0 && <li>{manuales === 1 ? 'Hay 1 aviso' : `Hay ${manuales} avisos`} que comprobar antes de darlos por buenos.</li>}
            {revision.partes !== null ? <li>El modelo local puede dejarse errores: en las pruebas, 1 o 2 de cada 10. Relee la memoria entera.</li>
              : revision.poco_segura && <li>La IA no está segura de haberlo encontrado todo{revision.confianza !== null && ` (${revision.confianza} %)`}. Relee la memoria entera.</li>}
            {(revision.partes ?? 0) > 1 && <li>Se leyó en {revision.partes} partes: las frases de una no se han comparado con las de otra.</li>}
          </ul></div></div>
      )}
      {!revision.al_dia && <p className="panel-cuerpo tenue">El texto ha cambiado desde esta revisión. Lo nuevo no está revisado.</p>}
      {sucio && pendientes.some((h) => h.propuesta) && <p className="panel-cuerpo tenue">Guarda tus cambios para poder aceptar propuestas.</p>}
      {revision.hallazgos.length === 0 && <p className="panel-cuerpo">La IA no ha señalado ningún problema. Puede equivocarse: no sustituye la lectura del técnico.</p>}
      <ul className="lista">
        {pendientes.map((h) => (
          <li key={h.id} className="hallazgo">
            <div className="hallazgo-tipo"><span className="estado estado-aviso">{h.tipo}</span>
              <button type="button" className="enlace" onClick={() => alIr(h.apartado, h.frase)}>{secciones[h.apartado]}</button>
              {h.confianza !== null && <span className="tenue">Confianza: {h.confianza} %</span>}</div>
            <p>{h.problema}</p>
            {h.propuesta ? <><p className="antes">{h.frase}</p><p className="despues">{h.propuesta}</p></>
              : <><p className="antes sin-tachar">{h.frase}</p><p className="tenue">Se corrige a mano: falta información o afecta a una cifra, una norma o un dato.</p></>}
            {h.motivos.length > 0 && (h.propuesta
              ? <label className="marcar comprobar"><input type="checkbox" checked={comprobados.includes(h.id)} onChange={(e) => setComprobados((c) => e.target.checked ? [...c, h.id] : c.filter((x) => x !== h.id))} /> Lo he comprobado a mano: {h.motivos.join(' y ')}</label>
              : <p className="comprobar">Compruébalo a mano: {h.motivos.join(' y ')}.</p>)}
            <div className="acciones">
              {h.propuesta && <Boton icono={<Check size={15} />} disabled={sucio || decidir.isPending || (h.motivos.length > 0 && !comprobados.includes(h.id))} onClick={() => decidir.mutate({ h, decision: 'aceptado' }, { onSuccess: alAplicar })}>Aceptar</Boton>}
              <Boton tono="suave" icono={<X size={15} />} disabled={decidir.isPending} onClick={() => decidir.mutate({ h, decision: 'descartado' })}>Descartar</Boton>
            </div>
          </li>
        ))}
      </ul>
      {resueltos.length > 0 && (
        <details className="panel-cuerpo">
          <summary>Resueltos ({resueltos.length})</summary>
          <ul className="lista">
            {resueltos.map((h) => (
              <li key={h.id} className="hallazgo">
                <div className="hallazgo-tipo"><span className="estado estado-neutro">{RESULTADO[h.estado]}</span> {h.tipo}, {secciones[h.apartado]}</div>
                <p className="tenue">{h.problema}</p>
                {h.estado === 'descartado' && <Boton tono="suave" icono={<Undo2 size={15} />} disabled={decidir.isPending} onClick={() => decidir.mutate({ h, decision: 'pendiente' })}>Recuperar</Boton>}
              </li>
            ))}
          </ul>
        </details>
      )}
    </section>
  )
}
