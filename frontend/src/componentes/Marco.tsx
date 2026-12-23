import { Link, Outlet, ScrollRestoration, useNavigation } from 'react-router'

export function Marco() {
  const navegando = useNavigation().state !== 'idle'
  return (
    <>
      <header className="cabecera">
        <Link to="/" className="marca">
          <img src="/icono.svg" alt="" width={26} height={26} /> Plataforma MIC
        </Link>
        <span className="cabecera-empresa">Martín Ingenieros Canarios</span>
        {navegando && <div className="progreso" role="progressbar" aria-label="Cargando sección" />}
      </header>
      <Outlet />
      <ScrollRestoration />
    </>
  )
}
