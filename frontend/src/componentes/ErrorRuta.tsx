import { Link, useRouteError } from 'react-router'
import { Boton } from './ui'

export function ErrorRuta() {
  const e = useRouteError()
  console.error(e)
  return (
    <main className="pagina vacio">
      <h3>Esta sección no se ha podido abrir</h3>
      <p>Si acabas de actualizar la plataforma, recargar la página suele bastar.</p>
      <Boton tono="principal" onClick={() => location.reload()}>Recargar</Boton>
    </main>
  )
}

export function NoEncontrada() {
  return (
    <main className="pagina vacio">
      <h3>Esta página no existe</h3>
      <Link to="/">Volver a los proyectos</Link>
    </main>
  )
}
