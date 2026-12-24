import { Scale } from 'lucide-react'
import { Link, NavLink, Outlet, ScrollRestoration, useNavigation } from 'react-router'
import { useNormativa } from '../api/consultas'

export function Marco() {
  const avisos = useNormativa().data?.avisos ?? 0
  const navegando = useNavigation().state !== 'idle'
  return (
    <>
      <header className="cabecera">
        <Link to="/" className="marca">
          <img src="/icono.svg" alt="" width={26} height={26} /> Plataforma MIC
        </Link>
        <NavLink to="/normativa" className="cabecera-enlace"><Scale size={16} aria-hidden /> Normativa BOE{avisos > 0 && <span className="cuenta" title="Normas con cambios que revisar">{avisos}</span>}</NavLink>
        <span className="cabecera-empresa">Martín Ingenieros Canarios</span>
        {navegando && <div className="progreso" role="progressbar" aria-label="Cargando sección" />}
      </header>
      <Outlet />
      <ScrollRestoration />
    </>
  )
}
