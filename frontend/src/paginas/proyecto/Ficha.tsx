import { Check, Plus, Save, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useCatalogo, useFicha } from '../../api/consultas'
import type { Dato, Discrepancia, Fuente, Norma } from '../../api/tipos'
import { conUnidad, fecha, valor } from '../../componentes/formato'
import { ModalImportarDatos } from '../../componentes/ImportarDatos'
import { ListaIncidencias } from '../../componentes/Incidencias'
import { Boton, Cargando, Estado, MensajeError, Pestanas, Vacio } from '../../componentes/ui'
import { ModalAprobar, ModalDato, ModalDatoNuevo, ModalDiscrepancia, ModalFuente, ModalNorma, ModalRevision } from './ModalesFicha'

const GRUPOS: Record<string, string> = {
  IDENTIFICACION: 'Identificación', GEOMETRIA: 'Recinto y medidas', TRANSFORMADORES: 'Transformadores', EXISTENTE: 'Instalación existente',
  BOMBEO: 'Bomba y depósito', DISENO: 'Diseño', CALCULO: 'Resultados de cálculo', DOCUMENTOS: 'Documentación',
}
type Abierto =
  | { m: 'dato'; dato: Dato } | { m: 'discrepancia'; d: Discrepancia } | { m: 'fuente'; f?: Fuente } | { m: 'norma'; n?: Norma }
  | { m: 'nuevo' } | { m: 'importar' } | { m: 'aprobar' } | { m: 'revision' }

export function Component() {
  const id = useParams().id!
  const ficha = useFicha(id)
  const catalogo = useCatalogo().data!
  const [pestana, setPestana] = useState<'datos' | 'pendientes' | 'discrepancias' | 'normativa' | 'fuentes' | 'cambios'>(useSearchParams()[0].get('ver') === 'normativa' ? 'normativa' : 'datos')
  const [abierto, setAbierto] = useState<Abierto | null>(null)
  const [busqueda, setBusqueda] = useState('')
  const [soloPendientes, setSoloPendientes] = useState(false)
  if (!ficha.data) return ficha.error ? <main className="pagina"><MensajeError error={ficha.error} /></main> : <Cargando />
  const f = ficha.data
  const cerrar = () => setAbierto(null)
  const abiertas = f.discrepancias.filter((d) => d.estado !== 'CERRADA')
  const criticas = f.incidencias.filter((i) => i.criticidad === 'critico' && i.codigo !== 'ficha_sin_aprobar').length
  const parametro = (i: string) => f.datos.find((d) => d.id === i)?.parametro ?? ''

  const texto = busqueda.trim().toLowerCase()
  const visibles = f.datos.filter((d) =>
    (!soloPendientes || ['PENDIENTE', 'BLOQUEADO', 'POR VALIDAR'].includes(d.estado)) &&
    `${d.id} ${d.parametro} ${d.valor ?? ''}`.toLowerCase().includes(texto))
  const orden = new Map(catalogo.campos.map((c, k) => [c.id, k]))
  const grupos = [...new Set([...Object.keys(GRUPOS), ...f.datos.map((d) => d.grupo)])]
  const siguienteTrafo = Math.max(1, ...f.datos.map((d) => Number(/-T(\d+)$/.exec(d.id)?.[1] ?? 1))) + 1
  const nuevoTransformador = () => {
    const c = catalogo.campos.find((x) => x.id === 'PCI-001')!
    setAbierto({ m: 'dato', dato: { ...c, id: `PCI-001-T${siguienteTrafo}`, parametro: `${c.parametro} (T${siguienteTrafo})`, valor: null, estado: 'PENDIENTE',
      fuente: null, origen: null, fecha: null, validado_por: null, fecha_validacion: null, observaciones: null } })
  }

  return (
    <main className="pagina">
      <div className="titular">
        <div>
          <h1>Ficha maestra {f.revision}</h1>
          <p>
            <Estado>{f.estado}</Estado>{' '}
            {f.aprobado_por ? `Aprobada por ${f.aprobado_por} el ${fecha(f.fecha_aprobacion)}. Cualquier cambio abrirá la revisión siguiente.`
              : f.cerrada ? 'Revisión guardada. El próximo cambio abrirá la siguiente.' : 'Lo que cambies aquí llega a los planos, el 3D, la memoria y la auditoría.'}
          </p>
        </div>
        <div className="acciones">
          <Boton icono={<Upload size={16} />} onClick={() => setAbierto({ m: 'importar' })}>Importar datos</Boton>
          <Boton icono={<Save size={16} />} disabled={f.cerrada} onClick={() => setAbierto({ m: 'revision' })}>Guardar revisión</Boton>
          <Boton tono="principal" icono={<Check size={16} />} disabled={f.estado === 'APROBADO' || criticas > 0}
            title={criticas > 0 ? 'Primero hay que cerrar los asuntos críticos' : undefined} onClick={() => setAbierto({ m: 'aprobar' })}>Aprobar</Boton>
        </div>
      </div>
      <Pestanas activa={pestana} alCambiar={setPestana} opciones={[
        { id: 'datos', texto: 'Datos' }, { id: 'pendientes', texto: 'Qué falta', cuenta: criticas }, { id: 'discrepancias', texto: 'Contradicciones', cuenta: abiertas.length },
        { id: 'normativa', texto: 'Normativa', cuenta: f.normativa.filter((n) => n.aviso).length }, { id: 'fuentes', texto: 'Fuentes' }, { id: 'cambios', texto: 'Historial' }]} />

      {pestana === 'datos' && (
        <div className="pila">
          <div className="filtros">
            <input type="search" aria-label="Buscar datos" placeholder="Buscar un dato" value={busqueda} onChange={(e) => setBusqueda(e.target.value)} />
            <label className="marcar"><input type="checkbox" checked={soloPendientes} onChange={(e) => setSoloPendientes(e.target.checked)} /> Solo sin cerrar</label>
            <Boton icono={<Plus size={15} />} onClick={() => setAbierto({ m: 'nuevo' })}>Añadir otro dato</Boton>
          </div>
          {grupos.map((g) => {
            const filas = visibles.filter((d) => d.grupo === g).sort((a, b) =>
              a.id.slice(7).localeCompare(b.id.slice(7), 'es', { numeric: true }) || (orden.get(a.id.slice(0, 7)) ?? 999) - (orden.get(b.id.slice(0, 7)) ?? 999))
            if (!filas.length) return null
            return (
              <section key={g} className="panel">
                <div className="panel-cabecera">
                  <h2>{GRUPOS[g] ?? g}</h2>
                  {g === 'TRANSFORMADORES' && <Boton tono="suave" icono={<Plus size={15} />} onClick={nuevoTransformador}>Añadir transformador</Boton>}
                </div>
                <table className="apilable">
                  <thead><tr><th style={{ width: 118 }}>ID</th><th style={{ width: '32%' }}>Dato</th><th>Valor</th><th style={{ width: 185 }}>Estado</th><th style={{ width: '20%' }}>Origen</th></tr></thead>
                  <tbody>
                    {filas.map((d) => (
                      <tr key={d.id} className="fila-boton" onClick={() => setAbierto({ m: 'dato', dato: d })}>
                        <td className="codigo">{d.id}</td>
                        <td>
                          <button type="button" className="enlace" onClick={(e) => { e.stopPropagation(); setAbierto({ m: 'dato', dato: d }) }}>{d.parametro}</button>
                          {d.criticidad === 'critico' && <span className="tenue"> · crítico</span>}
                        </td>
                        <td>{conUnidad({ valor: d.valor, unidad: d.valor === null ? '' : d.unidad })}</td>
                        <td><Estado>{d.estado}</Estado></td>
                        <td className="tenue">{[d.fuente, d.origen].filter(Boolean).join(' · ')}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </section>
            )
          })}
          {!visibles.length && <Vacio titulo="Ningún dato coincide" />}
        </div>
      )}

      {pestana === 'pendientes' && (
        <section className="panel">
          {f.incidencias.length ? <ListaIncidencias lista={f.incidencias} /> : <Vacio titulo="La ficha está completa y aprobada" />}
        </section>
      )}

      {pestana === 'discrepancias' && (
        <section className="panel">
          {!f.discrepancias.length && <Vacio titulo="No hay contradicciones"><p>Si dos fuentes dan valores distintos para el mismo dato, aparecerán aquí para que el técnico decida.</p></Vacio>}
          {f.discrepancias.length > 0 && (
            <table className="apilable">
              <thead><tr><th>Dato</th><th>Una fuente dice</th><th>Otra dice</th><th>Estado</th><th>Decisión</th></tr></thead>
              <tbody>
                {f.discrepancias.map((d) => (
                  <tr key={d.id}>
                    <td className="linea-entera"><span className="codigo">{d.dato}</span> {parametro(d.dato)}</td>
                    <td><strong>{valor(d.valor_a)}</strong><div className="tenue">{d.fuente_a}</div></td>
                    <td><strong>{valor(d.valor_b)}</strong><div className="tenue">{d.fuente_b}</div></td>
                    <td><Estado>{d.estado}</Estado></td>
                    <td>{d.estado === 'CERRADA' ? <>{d.resolucion}<div className="tenue">{d.decidido_por}</div></> : <Boton onClick={() => setAbierto({ m: 'discrepancia', d })}>Decidir</Boton>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {pestana === 'normativa' && (
        <section className="panel">
          <div className="panel-cabecera"><h2>Matriz normativa</h2><div className="acciones"><Link to="/normativa">Normas vigiladas</Link><Boton icono={<Plus size={15} />} onClick={() => setAbierto({ m: 'norma' })}>Añadir norma</Boton></div></div>
          {!f.normativa.length && <Vacio titulo="Sin normas todavía"><p>El técnico indica qué normas aplican, con su edición y apartado, y la evidencia de que se cumplen.</p></Vacio>}
          {f.normativa.length > 0 && (
            <table className="apilable">
              <thead><tr><th>ID</th><th>Norma</th><th>Requisito</th><th>Evidencia</th><th>Aplica</th><th>Verificación</th><th>En el BOE</th></tr></thead>
              <tbody>
                {f.normativa.map((n) => (
                  <tr key={n.id} className="fila-boton" onClick={() => setAbierto({ m: 'norma', n })}>
                    <td className="codigo">{n.id}</td>
                    <td><button type="button" className="enlace">{n.referencia}</button><div className="tenue">{[n.edicion, n.apartado && `apartado ${n.apartado}`].filter(Boolean).join(', ')}</div></td>
                    <td>{n.requisito}</td><td>{n.evidencia}</td><td>{n.aplicabilidad}</td><td>{n.verificacion && <Estado>{n.verificacion}</Estado>}</td>
                    <td>{n.aviso ? <span className="texto-aviso">{n.aviso}</span> : <span className="tenue">{!n.vigilada ? 'No se vigila' : n.comprobada ? 'Sin cambios' : 'Sin consultar'}</span>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {pestana === 'fuentes' && (
        <section className="panel">
          <div className="panel-cabecera"><h2>De dónde salen los datos</h2><Boton icono={<Plus size={15} />} onClick={() => setAbierto({ m: 'fuente' })}>Añadir fuente</Boton></div>
          {!f.fuentes.length && <Vacio titulo="Sin fuentes todavía"><p>Registra aquí el presupuesto, la visita, las fichas técnicas o los planos de los que salen los datos.</p></Vacio>}
          {f.fuentes.length > 0 && (
            <table className="apilable">
              <thead><tr><th>ID</th><th>Documento</th><th>Tipo</th><th>Revisión</th><th>Fecha</th></tr></thead>
              <tbody>
                {f.fuentes.map((x) => (
                  <tr key={x.id} className="fila-boton" onClick={() => setAbierto({ m: 'fuente', f: x })}>
                    <td className="codigo">{x.id}</td>
                    <td><button type="button" className="enlace">{x.documento}</button>{x.archivo && <div className="tenue">{x.archivo}</div>}</td>
                    <td>{x.tipo}</td><td>{x.revision}</td><td>{fecha(x.fecha)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </section>
      )}

      {pestana === 'cambios' && (
        <section className="panel">
          <table className="apilable">
            <thead><tr><th>Revisión</th><th>Fecha</th><th>Dato</th><th>Antes</th><th>Después</th><th>Motivo</th></tr></thead>
            <tbody>
              {f.cambios.map((c, k) => (
                <tr key={k}>
                  <td>{c.revision}</td><td className="sin-corte">{fecha(c.fecha)}</td><td className="codigo">{c.dato}</td>
                  <td className="tenue">{c.antes}</td><td>{c.despues}</td>
                  <td>{c.motivo}{c.decidido_por && <div className="tenue">{c.decidido_por}</div>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}

      {abierto?.m === 'dato' && <ModalDato proyecto={id} ficha={f} dato={abierto.dato} alCerrar={cerrar} />}
      {abierto?.m === 'discrepancia' && <ModalDiscrepancia proyecto={id} ficha={f} d={abierto.d} alCerrar={cerrar} />}
      {abierto?.m === 'fuente' && <ModalFuente proyecto={id} ficha={f} fuente={abierto.f} alCerrar={cerrar} />}
      {abierto?.m === 'norma' && <ModalNorma proyecto={id} ficha={f} norma={abierto.n} alCerrar={cerrar} />}
      {abierto?.m === 'nuevo' && <ModalDatoNuevo proyecto={id} ficha={f} grupos={GRUPOS} alCerrar={cerrar} />}
      {abierto?.m === 'importar' && <ModalImportarDatos proyecto={id} alCerrar={cerrar} />}
      {abierto?.m === 'aprobar' && <ModalAprobar proyecto={id} ficha={f} alCerrar={cerrar} />}
      {abierto?.m === 'revision' && <ModalRevision proyecto={id} ficha={f} criticas={criticas} alCerrar={cerrar} />}
    </main>
  )
}
