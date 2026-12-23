import { Pencil, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { pedir } from '../../api/cliente'
import { useAccion, useCatalogo, useFicha, useProyecto } from '../../api/consultas'
import type { Proyecto } from '../../api/tipos'
import { conUnidad, fecha, fechaHora } from '../../componentes/formato'
import { ListaIncidencias } from '../../componentes/Incidencias'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../../componentes/ui'

const CLAVE = ['IDE-002', 'IDE-003', 'IDE-005', 'PCI-013', 'GEO-002', 'CAL-001', 'CAL-002']

export function Component() {
  const id = useParams().id!
  const p = useProyecto(id).data!
  const etapas = useCatalogo().data!.etapas
  const ficha = useFicha(id)
  const [modal, setModal] = useState<'nombre' | 'borrar' | null>(null)
  const etapa = useAccion((n: number) => pedir<Proyecto>(`/proyectos/${id}`, { metodo: 'PATCH', cuerpo: { etapa: n } }), { proyecto: id, fallo: 'aviso' })
  const activa = etapa.isPending ? etapa.variables : p.etapa
  const criticas = ficha.data?.incidencias.filter((i) => i.criticidad === 'critico') ?? []

  return (
    <main className="pagina">
      <div className="titular">
        <div>
          <h1>{p.nombre}</h1>
          <p>Último cambio: {fechaHora(p.actualizado)}</p>
        </div>
        <div className="acciones">
          <Boton icono={<Pencil size={15} />} onClick={() => setModal('nombre')}>Cambiar nombre</Boton>
          <Boton icono={<Trash2 size={15} />} onClick={() => setModal('borrar')}>Eliminar</Boton>
        </div>
      </div>
      <div className="pila">
        <section className="panel panel-cuerpo" aria-label="Etapa del proyecto">
          <ol className="etapas" style={{ padding: 0, margin: 0 }}>
            {etapas.map((e, k) => (
              <li key={e} className={k + 1 === activa ? 'actual' : k + 1 < activa ? 'hecha' : ''}>
                <button type="button" aria-current={k + 1 === activa ? 'step' : undefined} title={`Marcar la etapa «${e}» como la actual`}
                  onClick={() => k + 1 !== p.etapa && etapa.mutate(k + 1)}>{e}</button>
              </li>
            ))}
          </ol>
        </section>
        {ficha.isPending && <Cargando />}
        {ficha.error && <MensajeError error={ficha.error} />}
        {ficha.data && (
          <div className="dos-columnas">
            <section className="panel">
              <div className="panel-cabecera">
                <h2>{!criticas.length ? 'Nada impide emitir desde la ficha' : p.criticas ? `${p.criticas} ${p.criticas === 1 ? 'asunto crítico' : 'asuntos críticos'} sin cerrar` : 'Solo falta la aprobación'}</h2>
                <Link to="ficha">Abrir la ficha</Link>
              </div>
              {criticas.length ? <ListaIncidencias lista={criticas} /> : <Vacio titulo="Sin fallos críticos"><p>Genera la memoria y pasa la auditoría antes de emitir.</p></Vacio>}
            </section>
            <section className="panel">
              <div className="panel-cabecera"><h2>Datos principales</h2></div>
              <dl className="ficha-resumen panel-cuerpo">
                <dt>Ficha</dt><dd>{p.ficha_revision} <Estado>{p.ficha_estado}</Estado></dd>
                {ficha.data.aprobado_por && <><dt>Aprobada por</dt><dd>{ficha.data.aprobado_por}, {fecha(ficha.data.fecha_aprobacion)}</dd></>}
                {CLAVE.map((c) => {
                  const d = ficha.data.datos.find((x) => x.id === c)
                  return d && [<dt key={c}>{d.parametro}</dt>, <dd key={`${c}v`}>{d.valor === null ? <span className="tenue">Pendiente</span> : conUnidad(d)}</dd>]
                })}
              </dl>
            </section>
          </div>
        )}
      </div>
      {modal === 'nombre' && <CambiarNombre p={p} alCerrar={() => setModal(null)} />}
      {modal === 'borrar' && <Eliminar p={p} alCerrar={() => setModal(null)} />}
    </main>
  )
}

function CambiarNombre({ p, alCerrar }: { p: Proyecto; alCerrar: () => void }) {
  const [nombre, setNombre] = useState(p.nombre)
  const guardar = useAccion(() => pedir(`/proyectos/${p.id}`, { metodo: 'PATCH', cuerpo: { nombre } }), { proyecto: p.id, hecho: 'Nombre cambiado' })
  return (
    <Modal titulo="Cambiar nombre" alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending} alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      <Campo etiqueta="Nombre"><input required autoFocus maxLength={300} value={nombre} onChange={(e) => setNombre(e.target.value)} /></Campo>
    </Modal>
  )
}

function Eliminar({ p, alCerrar }: { p: Proyecto; alCerrar: () => void }) {
  const [codigo, setCodigo] = useState('')
  const navegar = useNavigate()
  const borrar = useAccion(() => pedir(`/proyectos/${p.id}?codigo=${encodeURIComponent(codigo)}`, { metodo: 'DELETE' }), { hecho: 'Proyecto eliminado' })
  return (
    <Modal titulo="Eliminar el proyecto" descripcion="Se borran la ficha, los planos y todos los documentos. No se puede deshacer." enviar="Eliminar proyecto" peligro
      bloqueado={codigo !== p.codigo} alCerrar={alCerrar} error={borrar.error} ocupado={borrar.isPending} alEnviar={() => borrar.mutate(undefined, { onSuccess: () => navegar('/') })}>
      <Campo etiqueta={`Escribe ${p.codigo} para confirmarlo`}><input autoFocus value={codigo} onChange={(e) => setCodigo(e.target.value.toUpperCase())} /></Campo>
    </Modal>
  )
}
