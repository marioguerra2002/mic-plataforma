import { FileSpreadsheet, Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { pedir, urlDocumento } from '../../api/cliente'
import { useAccion, useDocumentos, useMediciones } from '../../api/consultas'
import type { Documento, Mediciones, Partida } from '../../api/tipos'
import { leerNumero, valor } from '../../componentes/formato'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../../componentes/ui'

const euros = new Intl.NumberFormat('es-ES', { style: 'currency', currency: 'EUR', useGrouping: 'always' })

export function Component() {
  const id = useParams().id!
  const med = useMediciones(id)
  const ultimo = useDocumentos(id).data?.filter((d) => d.generado && d.tipo === 'Mediciones').sort((a, b) => b.revision! - a.revision!)[0]
  const [abierta, setAbierta] = useState<Partida | 'nueva' | null>(null)
  const generar = useAccion(() => pedir<Documento>(`/proyectos/${id}/mediciones/generar`, { metodo: 'POST' }), { proyecto: id, hecho: 'Mediciones generadas', fallo: 'aviso' })
  if (!med.data) return med.error ? <main className="pagina"><MensajeError error={med.error} /></main> : <Cargando />
  const m = med.data
  const cuentan = m.partidas.filter((p) => !p.excluida && !p.sobrante)
  return (
    <main className="pagina">
      <div className="titular">
        <div><h1>Mediciones</h1><p>Las cantidades salen del plano y cambian con él. Los precios los pones tú, indicando de dónde vienen.</p></div>
        <div className="acciones">
          <Boton icono={<Plus size={16} />} onClick={() => setAbierta('nueva')}>Añadir partida</Boton>
          <Boton tono="principal" icono={<FileSpreadsheet size={16} />} disabled={!cuentan.length} ocupado={generar.isPending} onClick={() => generar.mutate(undefined)}>Generar Excel</Boton>
        </div>
      </div>
      <div className="pila">
        {m.avisos.length > 0 && <div className="mensaje mensaje-aviso"><div>{m.avisos.map((a) => <div key={a}>{a}</div>)}</div></div>}
        {ultimo && <p>Último Excel: <a href={urlDocumento(id, ultimo.id)}>{ultimo.nombre}</a> {ultimo.desactualizado ? <Estado>Desactualizado</Estado> : ultimo.situacion && <Estado>{ultimo.situacion}</Estado>}</p>}
        {!m.partidas.length && <Vacio titulo="No hay nada que medir"><p>Dibuja la instalación en <Link to={`/proyectos/${id}/planos`}>Planos</Link> y las cantidades aparecerán aquí.</p></Vacio>}
        {m.capitulos.map((c) => {
          const filas = m.partidas.filter((p) => p.capitulo === c)
          if (!filas.length) return null
          return (
            <section key={c} className="panel">
              <div className="panel-cabecera"><h2>{c}</h2></div>
              <table className="apilable">
                <thead><tr><th>Partida</th><th className="derecha" style={{ width: 130 }}>Cantidad</th><th className="derecha" style={{ width: 130 }}>Precio</th><th className="derecha" style={{ width: 130 }}>Importe</th></tr></thead>
                <tbody>
                  {filas.map((p) => (
                    <tr key={p.clave ?? p.id} className="fila-boton" onClick={() => setAbierta(p)}>
                      <td className="linea-entera"><button type="button" className="enlace">{p.descripcion}</button>{' '}
                        {p.excluida && <Estado>Excluida</Estado>}{p.sobrante && <span className="estado estado-aviso">Ya no está en el plano</span>}{p.manual && <Estado>Manual</Estado>}
                        <div className="tenue">{p.origen_precio ?? p.criterio}</div></td>
                      <td className="derecha sin-corte">{p.sobrante ? '' : `${valor(p.cantidad)} ${p.unidad}`}</td>
                      <td className="derecha sin-corte">{p.precio === null ? <span className="tenue">Sin precio</span> : euros.format(p.precio)}</td>
                      <td className="derecha sin-corte">{p.importe !== null && euros.format(p.importe)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </section>
          )
        })}
        {cuentan.length > 0 && (
          <section className="panel panel-cuerpo total">
            <div><strong>{m.sin_precio ? 'Total parcial' : 'Total'}</strong><strong>{euros.format(m.total)}</strong></div>
            <p className="tenue">{m.sin_precio > 0 && `${m.sin_precio === 1 ? 'Falta el precio de 1 partida' : `Faltan los precios de ${m.sin_precio} partidas`}, que no se suman. `}{m.nota}</p>
          </section>
        )}
      </div>
      {abierta && <ModalPartida proyecto={id} capitulos={m.capitulos} p={abierta === 'nueva' ? null : abierta} alCerrar={() => setAbierta(null)} />}
    </main>
  )
}

function ModalPartida({ proyecto, capitulos, p, alCerrar }: { proyecto: string; capitulos: string[]; p: Partida | null; alCerrar: () => void }) {
  const texto = (n: number | null | undefined) => (n === null || n === undefined ? '' : valor(n))
  const [d, setD] = useState({
    capitulo: p?.capitulo ?? capitulos.at(-1)!, descripcion: p?.descripcion ?? '', unidad: p?.unidad ?? 'ud', cantidad: texto(p?.cantidad), precio: texto(p?.precio),
    origen_precio: p?.origen_precio ?? '', observaciones: p?.observaciones ?? '',
  })
  const [excluida, setExcluida] = useState(p?.excluida ?? false)
  const manual = !p || p.manual
  const ruta = `/proyectos/${proyecto}/mediciones/partidas`
  const guardar = useAccion(async () => {
    const numero = (s: string, que: string) => {
      const n = leerNumero(s)
      if (n === null || n < 0) throw new Error(`Revisa ${que}: escríbelo como 1850 o 12,50.`)
      return n
    }
    const cuerpo = {
      precio: d.precio.trim() ? numero(d.precio, 'el precio') : null, origen_precio: d.origen_precio.trim() || null, observaciones: d.observaciones.trim() || null, excluida,
      ...(manual ? { capitulo: d.capitulo, descripcion: d.descripcion, unidad: d.unidad, cantidad: numero(d.cantidad, 'la cantidad') } : { clave: p!.clave }),
    }
    return pedir<Mediciones>(manual && p ? `${ruta}/${p.id}` : ruta, { metodo: manual && p ? 'PUT' : 'POST', cuerpo })
  }, { proyecto })
  const borrar = useAccion(() => pedir<Mediciones>(`${ruta}/${p!.id}`, { metodo: 'DELETE' }), { proyecto })
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  if (p?.sobrante) return (
    <Modal titulo={p.descripcion} descripcion="Ya no está en el plano, así que no se suma." enviar="Borrar su precio" peligro alCerrar={alCerrar} error={borrar.error} ocupado={borrar.isPending}
      alEnviar={() => borrar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>Precio guardado: {p.precio === null ? 'ninguno' : `${euros.format(p.precio)}, ${p.origen_precio}`}. Si vuelves a dibujarla, lo recuperará.</p>
    </Modal>
  )
  return (
    <Modal titulo={p?.descripcion ?? 'Añadir partida'} descripcion={p && !manual ? `${valor(p.cantidad)} ${p.unidad}: ${p.elementos.join(', ')}. ${p.criterio}` : 'Para lo que no sale del plano, como la mano de obra.'}
      alCerrar={alCerrar} error={guardar.error ?? borrar.error} ocupado={guardar.isPending || borrar.isPending} alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      {manual && (
        <div className="campos">
          <Campo etiqueta="Descripción" ancho="todo"><input required autoFocus maxLength={300} value={d.descripcion} onChange={pon('descripcion')} /></Campo>
          <Campo etiqueta="Capítulo"><select value={d.capitulo} onChange={pon('capitulo')}>{capitulos.map((c) => <option key={c}>{c}</option>)}</select></Campo>
          <Campo etiqueta="Cantidad"><input required inputMode="decimal" value={d.cantidad} onChange={pon('cantidad')} /></Campo>
          <Campo etiqueta="Unidad"><input required maxLength={20} value={d.unidad} onChange={pon('unidad')} /></Campo>
        </div>
      )}
      <Campo etiqueta="Precio por unidad (€)"><input inputMode="decimal" autoFocus={!manual} value={d.precio} onChange={pon('precio')} /></Campo>
      <Campo etiqueta="De dónde sale el precio" ayuda="Oferta, tarifa o base de precios, con su fecha."><input required={!!d.precio.trim()} maxLength={300} value={d.origen_precio} onChange={pon('origen_precio')} /></Campo>
      <Campo etiqueta="Observaciones"><textarea rows={2} maxLength={1000} value={d.observaciones} onChange={pon('observaciones')} /></Campo>
      <label className="marcar"><input type="checkbox" checked={excluida} onChange={(e) => setExcluida(e.target.checked)} /> No incluir en el total, por ejemplo porque ya existe</label>
      {manual && p && <div><Boton onClick={() => borrar.mutate(undefined, { onSuccess: alCerrar })}>Eliminar partida</Boton></div>}
    </Modal>
  )
}
