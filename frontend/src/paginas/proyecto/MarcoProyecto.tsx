import { Box, Calculator, ClipboardCheck, ClipboardList, FileText, FolderOpen, LayoutDashboard, PencilRuler, Ruler, Scale } from 'lucide-react'
import { useEffect, useRef } from 'react'
import { NavLink, Outlet, useLocation, useParams } from 'react-router'
import { useCatalogo, useNormativa, useProyecto } from '../../api/consultas'
import { Cargando, MensajeError } from '../../componentes/ui'

const SECCIONES = [
  { a: '', texto: 'Resumen', icono: LayoutDashboard },
  { a: 'ficha', texto: 'Ficha maestra', icono: ClipboardList },
  { a: 'normativa', texto: 'Normativa', icono: Scale },
  { a: 'visita', texto: 'Visita', icono: Ruler },
  { a: 'planos', texto: 'Planos', icono: PencilRuler },
  { a: '3d', texto: 'Modelo 3D', icono: Box },
  { a: 'mediciones', texto: 'Mediciones', icono: Calculator },
  { a: 'memoria', texto: 'Memoria', icono: FileText },
  { a: 'auditoria', texto: 'Auditoría', icono: ClipboardCheck },
  { a: 'documentos', texto: 'Documentos', icono: FolderOpen },
]

export function Component() {
  const id = useParams().id!
  const proyecto = useProyecto(id)
  const catalogo = useCatalogo()
  const cambiosBoe = useNormativa().data?.normas.flatMap((n) => n.usos).filter((u) => u.proyecto === id && u.aviso).length ?? 0
  const menu = useRef<HTMLElement>(null)
  const { pathname } = useLocation()
  const listo = !!proyecto.data && !!catalogo.data
  // En el móvil el menú se desplaza en horizontal: la sección abierta debe quedar a la vista.
  useEffect(() => {
    const nav = menu.current
    const activo = nav?.querySelector<HTMLElement>('.active')
    if (nav && activo) nav.scrollLeft += activo.getBoundingClientRect().left - nav.getBoundingClientRect().left - (nav.clientWidth - activo.offsetWidth) / 2
  }, [pathname, listo])
  const error = proyecto.error ?? catalogo.error
  // Si se corta la conexión con la página ya abierta, se sigue trabajando con lo que hay.
  if (!proyecto.data || !catalogo.data) return error ? <main className="pagina"><MensajeError error={error} /></main> : <Cargando />
  const p = proyecto.data
  return (
    <div className="proyecto">
      <title>{`${p.codigo} · Plataforma MIC`}</title>
      <aside className="lateral">
        <div>
          <div className="lateral-nombre"><strong>{p.nombre}</strong><span>{p.codigo}</span></div>
          <nav ref={menu} aria-label="Secciones del proyecto">
            {SECCIONES.map(({ a, texto, icono: Icono }) => (
              <NavLink key={a} to={a} end={a === ''}>
                <Icono size={17} aria-hidden /> {texto}
                {a === 'ficha' && p.criticas > 0 && <span className="cuenta" title="Datos críticos sin cerrar">{p.criticas}</span>}
                {a === 'normativa' && cambiosBoe > 0 && <span className="cuenta" title="Normas con cambios que revisar">{cambiosBoe}</span>}
              </NavLink>
            ))}
          </nav>
        </div>
      </aside>
      <Outlet key={id} />
    </div>
  )
}
