import { Link, Outlet, ScrollRestoration, useNavigation } from 'react-router'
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
        <Link to="/normativa" className="cabecera-enlace">Normativa{avisos > 0 && <span className="cuenta" title="Normas que revisar">{avisos}</span>}</Link>
        <span className="cabecera-empresa">Martín Ingenieros Canarios</span>
        {navegando && <div className="progreso" role="progressbar" aria-label="Cargando sección" />}
      </header>
      <Outlet />
      <ScrollRestoration />
    </>
  )
}
