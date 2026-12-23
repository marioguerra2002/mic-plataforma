import type { Incidencia } from '../api/tipos'

export function ListaIncidencias({ lista }: { lista: Incidencia[] }) {
  const orden = [...lista].sort((a, b) => Number(a.criticidad !== 'critico') - Number(b.criticidad !== 'critico'))
  return (
    <ul className="lista">
      {orden.map((i, k) => (
        <li key={k} className="incidencia">
          <span className={`estado estado-${i.criticidad === 'critico' ? 'mal' : 'aviso'}`}>{i.criticidad === 'critico' ? 'Crítica' : 'Aviso'}</span>
          <p><strong className="codigo">{i.dato || i.puerta}</strong> {i.discrepancia}</p>
          <p className="tenue">{i.accion}</p>
        </li>
      ))}
    </ul>
  )
}
