import { Check, Undo2, X } from 'lucide-react'
import { useState } from 'react'
import { pedir } from '../../api/cliente'
import { useAccion, useCatalogo } from '../../api/consultas'
import type { Hallazgo, RevisionMemoria, TextosMemoria } from '../../api/tipos'
import { fechaHora } from '../../componentes/formato'
import { Boton, Modal } from '../../componentes/ui'

/** Pide la revisión. Sin clave explica qué falta, para que el botón no parezca averiado. */
export function ModalRevisar({ id, textos, alCerrar }: { id: string; textos: Record<string, string>; alCerrar: () => void }) {
  const activa = useCatalogo().data!.ia
  const [permiso, setPermiso] = useState(false)
  const revisar = useAccion(async () => {
    await pedir(`/proyectos/${id}/memoria`, { metodo: 'PUT', cuerpo: { textos } })
    return pedir<TextosMemoria>(`/proyectos/${id}/memoria/revision`, { metodo: 'POST' })
  }, { proyecto: id, hecho: 'Revisión terminada' })
  const descripcion = 'Busca contradicciones, explicaciones incompletas, frases confusas, faltas de ortografía y texto que no encaja con el proyecto.'
  if (!activa) {
    return (
      <Modal titulo="Revisar la memoria con IA" descripcion={descripcion} alCerrar={alCerrar}>
        <div className="mensaje mensaje-aviso"><div><strong>Desactivada: falta la clave de la API de Claude.</strong>
          <div>Es de pago por uso. Cuando la tengas, ponla en <code>MIC_CLAVE_IA</code>, en el archivo <code>.env</code>, y ejecuta <code>docker compose up -d</code>. Mientras tanto, la página ya avisa de las cifras y normas escritas a mano, y la auditoría compara el Word con la ficha.</div></div></div>
      </Modal>
    )
  }
  return (
    <Modal titulo="Revisar la memoria con IA" descripcion={descripcion} enviar="Revisar" bloqueado={!permiso} ocupado={revisar.isPending} error={revisar.error}
      alCerrar={alCerrar} alEnviar={() => revisar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>No cambia nada por su cuenta: tú aceptas o descartas cada propuesta. Puede tardar unos minutos.</p>
      <label className="opcion">
        <input type="checkbox" checked={permiso} onChange={(e) => setPermiso(e.target.checked)} />
        <span>El despacho permite enviar esta memoria a Anthropic
          <small>Se envían los textos y los datos de la ficha, salvo el titular, el emplazamiento y el técnico. Anthropic los conserva 30 días. Si has escrito nombres a mano en el texto, también se envían.</small></span>
      </label>
    </Modal>
  )
}

const RESULTADO: Record<string, string> = { aceptado: 'Corregido', descartado: 'Descartado', cambiado: 'Texto ya cambiado' }

export function PanelRevision({ id, revision, sucio, alIr, alAplicar }: {
  id: string; revision: RevisionMemoria; sucio: boolean; alIr: (apartado: string, frase: string) => void; alAplicar: (t: TextosMemoria) => void
}) {
  const secciones = useCatalogo().data!.secciones_memoria
  const decidir = useAccion((e: { h: Hallazgo; decision: 'aceptado' | 'descartado' | 'pendiente' }) =>
    pedir<TextosMemoria>(`/proyectos/${id}/memoria/revision/${e.h.id}`, { metodo: 'POST', cuerpo: { decision: e.decision } }), { proyecto: id, fallo: 'aviso' })
  const pendientes = revision.hallazgos.filter((h) => h.estado === 'pendiente')
  const resueltos = revision.hallazgos.filter((h) => h.estado !== 'pendiente')
  return (
    <section className="panel" aria-label="Revisión con IA">
      <div className="panel-cabecera">
        <h2>Revisión con IA</h2>
        <span className="tenue">{pendientes.length ? `${pendientes.length} sin resolver` : 'Nada pendiente'} · {fechaHora(revision.creada)}</span>
      </div>
      {!revision.al_dia && <p className="panel-cuerpo tenue">El texto ha cambiado desde esta revisión. Lo nuevo no está revisado.</p>}
      {sucio && pendientes.some((h) => h.propuesta) && <p className="panel-cuerpo tenue">Guarda tus cambios para poder aceptar propuestas.</p>}
      {revision.hallazgos.length === 0 && <p className="panel-cuerpo">La IA no ha señalado ningún problema. Puede equivocarse: no sustituye la lectura del técnico.</p>}
      <ul className="lista">
        {pendientes.map((h) => (
          <li key={h.id} className="hallazgo">
            <div className="hallazgo-tipo"><span className="estado estado-aviso">{h.tipo}</span>
              <button type="button" className="enlace" onClick={() => alIr(h.apartado, h.frase)}>{secciones[h.apartado]}</button></div>
            <p>{h.problema}</p>
            {h.propuesta ? <><p className="antes">{h.frase}</p><p className="despues">{h.propuesta}</p></>
              : <><p className="antes sin-tachar">{h.frase}</p><p className="tenue">Se corrige a mano: falta información o afecta a una cifra, una norma o un dato.</p></>}
            <div className="acciones">
              {h.propuesta && <Boton icono={<Check size={15} />} disabled={sucio || decidir.isPending} onClick={() => decidir.mutate({ h, decision: 'aceptado' }, { onSuccess: alAplicar })}>Aceptar</Boton>}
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
