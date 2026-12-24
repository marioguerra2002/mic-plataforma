import { ExternalLink, Plus, RefreshCw, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { Link } from 'react-router'
import { pedir } from '../api/cliente'
import { useAccion, useNormativa } from '../api/consultas'
import type { NormaVigilada } from '../api/tipos'
import { avisar } from '../componentes/avisos'
import { fecha, fechaHora } from '../componentes/formato'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../componentes/ui'

interface Resultado { comprobadas: number; cambiadas: number; fallidas: number }

export function Component() {
  const q = useNormativa()
  const [anadir, setAnadir] = useState(false)
  const [quitar, setQuitar] = useState<NormaVigilada | null>(null)
  const comprobar = useAccion(() => pedir<Resultado>('/normativa/comprobar', { metodo: 'POST' }), { fallo: 'aviso', normativa: true })
  if (!q.data) return q.error ? <main className="pagina"><MensajeError error={q.error} /></main> : <Cargando />
  const p = q.data
  const conAviso = (n: NormaVigilada) => n.usos.some((u) => u.aviso)
  const normas = [...p.normas].sort((a, b) => Number(conAviso(b)) - Number(conAviso(a)))
  const alComprobar = (r: Resultado) => {
    if (r.fallidas) avisar(r.comprobadas ? `No se han podido consultar ${r.fallidas} normas.` : 'No se ha podido consultar el BOE.', 'error')
    else avisar(r.cambiadas ? `Normas con cambios: ${r.cambiadas}` : 'Consultado. No hay cambios.')
  }
  return (
    <main className="pagina">
      <div className="titular">
        <div>
          <h1>Normativa BOE</h1>
          <p>{p.dias ? `Se consulta en el BOE cada ${p.dias} días${p.proxima ? `. Próxima consulta: ${fecha(p.proxima)}` : ''}.` : 'La consulta automática está desactivada.'} Las normas que aplican a cada proyecto están dentro del proyecto, en «Normativa».</p>
        </div>
        <div className="acciones">
          <Boton icono={<Plus size={16} />} onClick={() => setAnadir(true)}>Vigilar otra</Boton>
          <Boton tono="principal" icono={<RefreshCw size={16} />} ocupado={comprobar.isPending} disabled={!p.normas.length} onClick={() => comprobar.mutate(undefined, { onSuccess: alComprobar })}>Comprobar ahora</Boton>
        </div>
      </div>
      <div className="pila">
        <div className="mensaje">Solo se vigila el BOE. Las normas UNE y NFPA, y lo que publique el Boletín Oficial de Canarias, hay que comprobarlos a mano.</div>
        {!p.normas.length && <section className="panel"><Vacio titulo="No se vigila ninguna norma"><p>Añade las que uses con su identificador del BOE.</p></Vacio></section>}
        {normas.map((n) => (
          <section key={n.id} className="panel">
            <div className="panel-cabecera">
              <h2 className="norma-titulo">{n.titulo}</h2>
              <Boton tono="suave" aria-label={`Dejar de vigilar ${n.id}`} title="Dejar de vigilar" icono={<Trash2 size={15} />} onClick={() => setQuitar(n)} />
            </div>
            <div className="panel-cuerpo norma-vigilada">
              <p>
                {n.situacion && <><Estado>{n.situacion}</Estado> </>}
                {n.actualizada && <>Última modificación: {fecha(n.actualizada)}. </>}
                <span className="tenue">{n.consultada ? `Consultada el ${fechaHora(n.consultada)}.` : 'Todavía no se ha consultado.'}</span>{' '}
                <a href={n.url} target="_blank" rel="noreferrer">Ver en el BOE <ExternalLink size={13} aria-hidden /></a>
              </p>
              {n.error && <div className="mensaje mensaje-aviso">La última consulta ha fallado. {n.error}</div>}
              {n.cambios.length > 0 && (
                <details>
                  <summary>Cambios detectados ({n.cambios.length})</summary>
                  <ul>{n.cambios.map((c) => <li key={c.detectado}><strong>{fecha(c.detectado)}</strong><ul>{c.textos.map((t) => <li key={t}>{t}</li>)}</ul></li>)}</ul>
                </details>
              )}
              {n.usos.length > 0
                ? <ul className="usos">{n.usos.map((u) => <li key={`${u.proyecto}-${u.norma}`}><Link to={`/proyectos/${u.proyecto}/normativa`}>{u.codigo}, {u.norma}</Link>{u.aviso && <span className="texto-aviso">{u.aviso}</span>}</li>)}</ul>
                : <p className="tenue">Ningún proyecto la tiene en su matriz.</p>}
            </div>
          </section>
        ))}
        {p.consultas.length > 0 && (
          <section className="panel">
            <div className="panel-cabecera"><h2>Últimas consultas</h2></div>
            <table className="apilable">
              <thead><tr><th>Cuándo</th><th>Origen</th><th>Resultado</th></tr></thead>
              <tbody>{p.consultas.map((c) => (
                <tr key={c.momento}><td className="sin-corte">{fechaHora(c.momento)}</td><td>{c.automatica ? 'Automática' : 'A mano'}</td>
                  <td>{[`Comprobadas: ${c.comprobadas}`, `con cambios: ${c.cambiadas}`, c.fallidas > 0 && `sin respuesta: ${c.fallidas}`].filter(Boolean).join(', ')}</td></tr>
              ))}</tbody>
            </table>
          </section>
        )}
      </div>
      {anadir && <Anadir alCerrar={() => setAnadir(false)} />}
      {quitar && <Quitar n={quitar} alCerrar={() => setQuitar(null)} />}
    </main>
  )
}

function Anadir({ alCerrar }: { alCerrar: () => void }) {
  const [boe, setBoe] = useState('')
  const guardar = useAccion(() => pedir('/normativa', { metodo: 'POST', cuerpo: { boe } }), { hecho: 'Norma añadida', normativa: true })
  return (
    <Modal titulo="Vigilar otra norma" descripcion="Se consulta en el BOE antes de añadirla." enviar="Añadir" alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending}
      alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      <Campo etiqueta="Identificador del BOE" ayuda="También vale pegar el enlace de la página de la norma, si lo incluye.">
        <input required autoFocus maxLength={300} value={boe} onChange={(e) => setBoe(e.target.value)} placeholder="BOE-A-2017-6606" />
      </Campo>
    </Modal>
  )
}

function Quitar({ n, alCerrar }: { n: NormaVigilada; alCerrar: () => void }) {
  const borrar = useAccion(() => pedir(`/normativa/${n.id}`, { metodo: 'DELETE' }), { hecho: 'Ya no se vigila', normativa: true })
  return (
    <Modal titulo="Dejar de vigilar" enviar="Dejar de vigilar" peligro alCerrar={alCerrar} error={borrar.error} ocupado={borrar.isPending} alEnviar={() => borrar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>{n.titulo}</p>
      <p className="tenue">Se borra también el registro de los cambios detectados. Los proyectos conservan su matriz normativa.</p>
    </Modal>
  )
}
