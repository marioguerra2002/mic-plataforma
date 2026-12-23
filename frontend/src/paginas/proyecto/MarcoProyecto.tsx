import { Box, ClipboardCheck, ClipboardList, FileText, FolderOpen, LayoutDashboard, PencilRuler } from 'lucide-react'
import { NavLink, Outlet, useParams } from 'react-router'
import { useCatalogo, useProyecto } from '../../api/consultas'
import { Cargando, MensajeError } from '../../componentes/ui'

const SECCIONES = [
  { a: '', texto: 'Resumen', icono: LayoutDashboard },
  { a: 'ficha', texto: 'Ficha maestra', icono: ClipboardList },
  { a: 'planos', texto: 'Planos', icono: PencilRuler },
  { a: '3d', texto: 'Modelo 3D', icono: Box },
  { a: 'memoria', texto: 'Memoria', icono: FileText },
  { a: 'auditoria', texto: 'Auditoría', icono: ClipboardCheck },
  { a: 'documentos', texto: 'Documentos', icono: FolderOpen },
]

export function Component() {
  const id = useParams().id!
  const proyecto = useProyecto(id)
  const catalogo = useCatalogo()
  const error = proyecto.error ?? catalogo.error
  if (error) return <main className="pagina"><MensajeError error={error} /></main>
  if (!proyecto.data || !catalogo.data) return <Cargando />
  const p = proyecto.data
  return (
    <div className="proyecto">
      <title>{`${p.codigo} · Plataforma MIC`}</title>
      <aside className="lateral">
        <div>
          <div className="lateral-nombre"><strong>{p.nombre}</strong><span>{p.codigo}</span></div>
          <nav aria-label="Secciones del proyecto">
            {SECCIONES.map(({ a, texto, icono: Icono }) => (
              <NavLink key={a} to={a} end={a === ''}>
                <Icono size={17} aria-hidden /> {texto}
                {a === 'ficha' && p.criticas > 0 && <span className="cuenta" title="Datos críticos sin cerrar">{p.criticas}</span>}
              </NavLink>
            ))}
          </nav>
        </div>
      </aside>
      <Outlet key={id} />
    </div>
  )
}
