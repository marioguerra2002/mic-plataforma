import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { useFicha } from '../../api/consultas'
import type { Norma } from '../../api/tipos'
import { Boton, Cargando, Estado, MensajeError, Vacio } from '../../componentes/ui'
import { ModalNorma } from './ModalesFicha'

export function Component() {
  const id = useParams().id!
  const ficha = useFicha(id)
  const [abierta, setAbierta] = useState<Norma | 'nueva' | null>(null)
  if (!ficha.data) return ficha.error ? <main className="pagina"><MensajeError error={ficha.error} /></main> : <Cargando />
  const f = ficha.data
  return (
    <main className="pagina">
      <div className="titular">
        <div>
          <h1>Normativa del proyecto</h1>
          <p>Las normas que aplican a este proyecto y cómo se justifican. Los cambios publicados se siguen en <Link to="/normativa">Normativa BOE</Link>.</p>
        </div>
        <div className="acciones"><Boton tono="principal" icono={<Plus size={16} />} onClick={() => setAbierta('nueva')}>Añadir norma</Boton></div>
      </div>
      <section className="panel">
        {!f.normativa.length && <Vacio titulo="Sin normas todavía"><p>El técnico indica qué normas aplican, con su edición y apartado, y la evidencia de que se cumplen.</p></Vacio>}
        {f.normativa.length > 0 && (
          <table className="apilable">
            <thead><tr><th>ID</th><th>Norma</th><th>Requisito</th><th>Evidencia</th><th>Aplica</th><th>Verificación</th><th>En el BOE</th></tr></thead>
            <tbody>
              {f.normativa.map((n) => (
                <tr key={n.id} className="fila-boton" onClick={() => setAbierta(n)}>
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
      {abierta && <ModalNorma proyecto={id} ficha={f} norma={abierta === 'nueva' ? undefined : abierta} alCerrar={() => setAbierta(null)} />}
    </main>
  )
}
