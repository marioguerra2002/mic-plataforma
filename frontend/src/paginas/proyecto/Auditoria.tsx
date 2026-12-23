import { ClipboardCheck, Download } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router'
import { pedir, urlDocumento } from '../../api/cliente'
import { useAccion, useAuditorias, useCatalogo, useDocumentos } from '../../api/consultas'
import type { Auditoria } from '../../api/tipos'
import { fechaHora } from '../../componentes/formato'
import { ListaIncidencias } from '../../componentes/Incidencias'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../../componentes/ui'

const PUERTAS: Record<string, string> = { G1: 'Datos', G2: 'Bases', G3: 'Cálculo', G4: 'Coordinación', G5: 'Emisión' }
const rev = (n: number) => `R${String(n).padStart(2, '0')}`

export function Component() {
  const id = useParams().id!
  const lista = useAuditorias(id)
  const [elegida, setElegida] = useState<string | null>(null)
  const [nueva, setNueva] = useState(false)
  const a = lista.data?.find((x) => x.id === elegida) ?? lista.data?.[0]
  return (
    <main className="pagina">
      <div className="titular">
        <div><h1>Auditoría</h1><p>Compara los documentos con la ficha maestra y busca contradicciones. Ayuda al técnico; no sustituye su aprobación.</p></div>
        <Boton tono="principal" icono={<ClipboardCheck size={16} />} onClick={() => setNueva(true)}>Pasar auditoría</Boton>
      </div>
      {lista.isPending && <Cargando />}
      {lista.error && <MensajeError error={lista.error} />}
      {lista.data?.length === 0 && <Vacio titulo="Todavía no se ha auditado este proyecto"><p>Genera la memoria y pasa la primera auditoría. También puedes revisar solo la ficha.</p></Vacio>}
      {a && (
        <div className="pila">
          <section className="panel">
            <div className="panel-cabecera">
              <div>
                <h2>{a.veredicto}</h2>
                <span className="tenue">{rev(a.revision)}, {fechaHora(a.creado)}, con la ficha {rev(a.ficha_revision)}</span>
              </div>
              <div className="acciones">
                {lista.data!.length > 1 && (
                  <select aria-label="Auditoría" value={a.id} onChange={(e) => setElegida(e.target.value)} style={{ width: 'auto' }}>
                    {lista.data!.map((x) => <option key={x.id} value={x.id}>{rev(x.revision)} · {fechaHora(x.creado)}</option>)}
                  </select>
                )}
                {a.documento_id && <a className="boton" href={urlDocumento(id, a.documento_id)}><Download size={16} /> Excel</a>}
              </div>
            </div>
            <div className="puertas">
              {Object.entries(PUERTAS).map(([g, n]) => <div key={g}><span>{g} {n}</span><Estado>{a.puertas[g]}</Estado></div>)}
            </div>
          </section>
          <section className="panel">
            <div className="panel-cabecera"><h2>Incidencias</h2><span className="tenue">{a.incidencias.length}</span></div>
            {a.incidencias.length ? <ListaIncidencias lista={a.incidencias} /> : <Vacio titulo="Sin incidencias en lo comprobado" />}
          </section>
          <div className="dos-columnas" style={{ gridTemplateColumns: 'repeat(auto-fit, minmax(min(100%, 320px), 1fr))' }}>
            <Lista titulo="No se ha comprobado" lineas={a.no_comprobado} />
            <Lista titulo="Se ha comprobado" lineas={a.comprobado} />
          </div>
        </div>
      )}
      {nueva && <Nueva id={id} alCerrar={() => setNueva(false)} alCrear={(x) => { setElegida(x.id); setNueva(false) }} />}
    </main>
  )
}

function Lista({ titulo, lineas }: { titulo: string; lineas: string[] }) {
  return (
    <section className="panel">
      <div className="panel-cabecera"><h2>{titulo}</h2></div>
      <ul className="lista">{lineas.map((l) => <li key={l}>{l}</li>)}</ul>
    </section>
  )
}

function Nueva({ id, alCerrar, alCrear }: { id: string; alCerrar: () => void; alCrear: (a: Auditoria) => void }) {
  const documentos = useDocumentos(id)
  const auditables = useCatalogo().data!.tipos_auditables
  const memorias = documentos.data?.filter((d) => d.tipo === 'Memoria' && d.nombre.endsWith('.docx')) ?? []
  const otros = documentos.data?.filter((d) => auditables.includes(d.tipo) && /\.(pdf|docx|xlsx|csv|txt|md)$/i.test(d.nombre)) ?? []
  const [memoria, setMemoria] = useState<string | null>(null)
  const [marcados, setMarcados] = useState<string[]>([])
  const elegida = memoria ?? memorias[0]?.id ?? ''
  const auditar = useAccion(() => pedir<Auditoria>(`/proyectos/${id}/auditorias`, { metodo: 'POST', cuerpo: { memoria: elegida || null, otros: marcados } }),
    { proyecto: id, hecho: 'Auditoría terminada' })
  return (
    <Modal titulo="Pasar auditoría" descripcion="La ficha se revisa siempre. Elige qué documentos se comparan con ella." enviar="Auditar" alCerrar={alCerrar}
      bloqueado={!documentos.data} error={auditar.error ?? documentos.error} ocupado={auditar.isPending} alEnviar={() => auditar.mutate(undefined, { onSuccess: alCrear })}>
      <Campo etiqueta="Memoria">
        <select value={elegida} onChange={(e) => setMemoria(e.target.value)}>
          {memorias.map((d) => <option key={d.id} value={d.id}>{d.nombre}{d.desactualizado ? ' (desactualizada)' : ''}</option>)}
          <option value="">Ninguna</option>
        </select>
      </Campo>
      <fieldset className="opciones">
        <legend>Otros documentos</legend>
        {otros.map((d) => (
          <label key={d.id} className="opcion">
            <input type="checkbox" checked={marcados.includes(d.id)} onChange={(e) => setMarcados((m) => e.target.checked ? [...m, d.id] : m.filter((x) => x !== d.id))} />
            <span>{d.nombre}<small>{d.tipo}</small></span>
          </label>
        ))}
        {!otros.length && <p className="tenue">Sube el anexo de cálculo, las mediciones, el presupuesto o los planos en Documentos para incluirlos.</p>}
      </fieldset>
    </Modal>
  )
}
