import { ArrowUpDown, CircleDashed, Trash2 } from 'lucide-react'
import { type ReactNode, useEffect, useState } from 'react'
import { Link } from 'react-router'
import { useCatalogo } from '../api/consultas'
import type { Equipo, Escena, Medidas, Nodo, Red, Tramo } from '../api/tipos'
import { leerNumero, valor } from '../componentes/formato'
import { Boton, Campo, Modal } from '../componentes/ui'
import { cambiar, seleccionar, useRed } from './almacen'
import { conAnillo, conTramo, crearNodo, distancia, medidas, sinElemento } from './geometria'

type Lista = keyof Red
const editar = <T extends Nodo | Tramo | Equipo>(lista: Lista, id: string, c: Partial<T>) =>
  cambiar((r) => ({ ...r, [lista]: (r[lista] as T[]).map((x) => (x.id === id ? { ...x, ...c } : x)) }))

/** Número que se confirma al salir del campo o pulsar Intro. Si no se entiende, vuelve al valor anterior. */
export function Numero({ etiqueta, v, alCambiar, min, max, vacio }: { etiqueta: string; v: number | null; alCambiar: (n: number | null) => void; min?: number; max?: number; vacio?: boolean }) {
  const [t, setT] = useState(valor(v))
  const [mal, setMal] = useState(false)
  useEffect(() => setT(valor(v)), [v])
  const confirmar = () => {
    const n = t.trim() === '' && vacio ? null : leerNumero(t)
    const valido = (n !== null || (vacio && t.trim() === '')) && (n === null || ((min === undefined || n >= min) && (max === undefined || n <= max)))
    setMal(!valido)
    if (valido && n !== v) alCambiar(n)
    if (!valido) setT(valor(v))
  }
  return (
    <Campo etiqueta={etiqueta} ayuda={mal ? 'Valor no válido. Se ha dejado el anterior.' : undefined}>
      <input inputMode="decimal" value={t} onChange={(e) => setT(e.target.value)} onBlur={confirmar} onKeyDown={(e) => e.key === 'Enter' && confirmar()} />
    </Campo>
  )
}

function Etiqueta({ lista, x }: { lista: Lista; x: { id: string; etiqueta: string } }) {
  const [t, setT] = useState(x.etiqueta)
  const otras = useRed((s) => s.red[lista])
  useEffect(() => setT(x.etiqueta), [x.etiqueta])
  const repetida = otras.some((o) => o.id !== x.id && o.etiqueta === t.trim())
  return (
    <Campo etiqueta="Etiqueta" ayuda={repetida ? 'Ya hay otro elemento con esta etiqueta.' : undefined}>
      <input maxLength={30} value={t} onChange={(e) => setT(e.target.value)}
        onBlur={() => (t.trim() && !repetida ? t.trim() !== x.etiqueta && editar(lista, x.id, { etiqueta: t.trim() }) : setT(x.etiqueta))} />
    </Campo>
  )
}

const Borrar = ({ id, texto }: { id: string; texto: string }) => (
  <Boton icono={<Trash2 size={15} />} onClick={() => { cambiar((r) => sinElemento(r, id)); seleccionar(null) }}>{texto}</Boton>
)

export function Propiedades({ proyecto, escena }: { proyecto: string; escena: Escena }) {
  const { red, seleccion } = useRed()
  const nodo = red.nodos.find((n) => n.id === seleccion)
  const tramo = red.tramos.find((t) => t.id === seleccion)
  const equipo = red.equipos.find((e) => e.id === seleccion)
  return (
    <aside className="propiedades" aria-label="Propiedades">
      {nodo ? <DeNodo key={nodo.id} n={nodo} red={red} escena={escena} /> : tramo ? <DeTramo key={tramo.id} t={tramo} red={red} />
        : equipo ? <DeEquipo key={equipo.id} e={equipo} escena={escena} proyecto={proyecto} /> : <General red={red} escena={escena} proyecto={proyecto} />}
    </aside>
  )
}

function Cabecera({ titulo, sub }: { titulo: string; sub: ReactNode }) {
  return <header><h2>{titulo}</h2><p className="tenue">{sub}</p></header>
}

function General({ red, escena, proyecto }: { red: Red; escena: Escena; proyecto: string }) {
  const sucio = useRed((s) => s.sucio)
  const nodos = new Map(red.nodos.map((n) => [n.id, n]))
  const metros = red.tramos.reduce((s, t) => s + distancia(nodos.get(t.desde)!, nodos.get(t.hasta)!), 0)
  const r = escena.recinto
  const fila = (x: { id: string; etiqueta: string }, detalle: string) => (
    <li key={x.id}><button type="button" onClick={() => seleccionar(x.id)}><span>{x.etiqueta}</span><span className="tenue">{detalle}</span></button></li>
  )
  const { tipos_nodo, tipos_equipo } = useCatalogo().data!
  return (
    <>
      <Cabecera titulo="Instalación" sub={r.largo && r.ancho ? `Recinto de ${valor(r.largo)} × ${valor(r.ancho)} m` : 'Recinto sin medidas'} />
      {escena.contraste.length > 0 && <div className="mensaje mensaje-aviso"><div>{escena.contraste.map((c) => <div key={c.dato}>{c.texto}</div>)}<small>Se actualiza al guardar el plano.</small></div></div>}
      {escena.faltan.filter((f) => !f.dato.startsWith('GEO') ? red.equipos.some((e) => e.etiqueta === f.dato) : true).length > 0 && (
        <div className="mensaje mensaje-aviso"><div>{escena.faltan.map((f) => <div key={f.dato}>{f.texto}</div>)}<Link to={`/proyectos/${proyecto}/ficha`}>Completar la ficha</Link></div></div>
      )}
      <dl className="ficha-resumen">
        <dt>Boquillas</dt><dd>{red.nodos.filter((n) => n.tipo === 'boquilla').length}</dd>
        <dt>Tubería</dt><dd>{valor(Math.round(metros * 100) / 100)} m en {red.tramos.length} tramos</dd>
      </dl>
      <details><summary>Equipos ({red.equipos.length})</summary><ul>{red.equipos.map((e) => fila(e, tipos_equipo[e.tipo]))}</ul></details>
      <details><summary>Puntos ({red.nodos.length})</summary><ul>{red.nodos.map((n) => fila(n, tipos_nodo[n.tipo]))}</ul></details>
      <details><summary>Tramos ({red.tramos.length})</summary><ul>{red.tramos.map((t) => fila(t, `DN${t.dn}`))}</ul></details>
      <Separaciones lista={escena.separaciones} sucio={sucio} />
    </>
  )
}

function TextoLibre({ etiqueta, v, alCambiar, ayuda }: { etiqueta: string; v: string | null; alCambiar: (v: string | null) => void; ayuda?: string }) {
  return (
    <Campo etiqueta={etiqueta} ayuda={ayuda}>
      <input key={v} defaultValue={v ?? ''} maxLength={300} onBlur={(e) => { const t = e.target.value.trim() || null; if (t !== v) alCambiar(t) }} />
    </Campo>
  )
}

function Separaciones({ lista, sucio }: { lista: Escena['separaciones']; sucio: boolean }) {
  if (!lista.length) return null
  return (
    <details>
      <summary>Separaciones ({lista.length})</summary>
      {sucio && <p className="tenue">Se actualizan al guardar.</p>}
      <ul className="separaciones">
        {lista.map((s) => (
          <li key={`${s.a}|${s.b}`}>
            <span>{s.a} y {s.b.toLowerCase().startsWith('pared') ? s.b.toLowerCase() : s.b}</span>
            <span className="tenue">{s.plano === null ? 'Sin comparar con el plano' : `${valor(s.plano)} m en el plano`}{s.medida !== null && `, ${valor(s.medida)} m en ${s.dato}`}</span>
            {s.difiere && <span className="estado estado-aviso">No coinciden</span>}
          </li>
        ))}
      </ul>
    </details>
  )
}

function Accesorio({ n, escena }: { n: Nodo; escena: Escena }) {
  const sucio = useRed((s) => s.sucio)
  const [otro, setOtro] = useState(false)
  const modo = otro ? 'otro' : n.accesorio === null ? '' : n.accesorio === 'Ninguno' ? 'ninguno' : 'otro'
  const pon = (accesorio: string | null) => editar<Nodo>('nodos', n.id, { accesorio })
  return (
    <>
      <Campo etiqueta="Accesorio" ayuda={modo ? undefined : sucio ? 'Se deduce del trazado al guardar.' : (escena.accesorios[n.id]?.join(', ') ?? 'Según el trazado, no lleva ninguno.')}>
        <select value={modo} onChange={(e) => { setOtro(e.target.value === 'otro'); if (e.target.value !== 'otro') pon(e.target.value ? 'Ninguno' : null) }}>
          <option value="">Según el trazado</option><option value="ninguno">Ninguno</option><option value="otro">Otro</option>
        </select>
      </Campo>
      {modo === 'otro' && <TextoLibre etiqueta="Cuál" v={n.accesorio === 'Ninguno' ? null : n.accesorio} ayuda="Por ejemplo: tapón DN50." alCambiar={(v) => { setOtro(false); pon(v) }} />}
    </>
  )
}

function DeNodo({ n, red, escena }: { n: Nodo; red: Red; escena: Escena }) {
  const tipos = useCatalogo().data!.tipos_nodo
  const [montante, setMontante] = useState(false)
  const pon = (k: keyof Nodo) => (v: number | null) => editar<Nodo>('nodos', n.id, { [k]: v })
  const tubos = red.tramos.filter((t) => t.desde === n.id || t.hasta === n.id)
  return (
    <>
      <Cabecera titulo={n.etiqueta} sub={tubos.length ? `Conectado a ${tubos.map((t) => t.etiqueta).join(', ')}` : 'Sin conectar'} />
      <div className="campos-2">
        <Etiqueta lista="nodos" x={n} />
        <Campo etiqueta="Tipo">
          <select value={n.tipo} onChange={(e) => editar<Nodo>('nodos', n.id, { tipo: e.target.value as Nodo['tipo'] })}>
            {Object.entries(tipos).map(([k, t]) => <option key={k} value={k}>{t}</option>)}
          </select>
        </Campo>
        <Numero etiqueta="X (m)" v={n.x} alCambiar={pon('x')} />
        <Numero etiqueta="Y (m)" v={n.y} alCambiar={pon('y')} />
        <Numero etiqueta="Altura (m)" v={n.z} alCambiar={pon('z')} />
        {n.tipo === 'boquilla' && <><Numero etiqueta="Giro (°)" v={n.giro} alCambiar={pon('giro')} />
          <Numero etiqueta="Inclinación (°)" v={n.inclinacion} min={-90} max={90} alCambiar={pon('inclinacion')} /></>}
      </div>
      {n.tipo !== 'union' && <TextoLibre etiqueta="Descripción" v={n.descripcion} ayuda="Modelo o tipo. Sale en las mediciones." alCambiar={(descripcion) => editar<Nodo>('nodos', n.id, { descripcion })} />}
      <Accesorio n={n} escena={escena} />
      {n.tipo === 'boquilla' && <small className="tenue">Inclinación: −90 apunta hacia abajo, 0 en horizontal y 90 hacia arriba.</small>}
      <Boton icono={<ArrowUpDown size={15} />} onClick={() => setMontante(true)}>Añadir tubo vertical</Boton>
      <Borrar id={n.id} texto={tubos.length ? 'Eliminar con sus tubos' : 'Eliminar'} />
      {montante && <Montante n={n} alCerrar={() => setMontante(false)} />}
    </>
  )
}

function Montante({ n, alCerrar }: { n: Nodo; alCerrar: () => void }) {
  const [t, setT] = useState('')
  const [error, setError] = useState<Error | null>(null)
  const { dn, material } = useRed()
  const crear = () => {
    const z = leerNumero(t)
    if (z === null || Math.abs(z - n.z) < 0.01) return setError(new Error('Escribe una altura distinta de la actual, por ejemplo 3,2.'))
    let id = ''
    cambiar((r) => {
      const m = crearNodo(r, 'union', n, z)
      id = m.id
      return conTramo({ ...r, nodos: [...r.nodos, m] }, n.id, m.id, dn, material)
    })
    seleccionar(id)
    alCerrar()
  }
  return (
    <Modal titulo={`Tubo vertical desde ${n.etiqueta}`} descripcion={`Este punto está a ${valor(n.z)} m. El tubo será DN${dn}.`} enviar="Añadir" alCerrar={alCerrar} alEnviar={crear} error={error}>
      <Campo etiqueta="Altura del otro extremo (m)"><input required autoFocus inputMode="decimal" value={t} onChange={(e) => setT(e.target.value)} /></Campo>
    </Modal>
  )
}

function DeTramo({ t, red }: { t: Tramo; red: Red }) {
  const diametros = useCatalogo().data!.diametros
  const [a, b] = [t.desde, t.hasta].map((i) => red.nodos.find((n) => n.id === i)!)
  return (
    <>
      <Cabecera titulo={t.etiqueta} sub={`De ${a.etiqueta} a ${b.etiqueta}, ${valor(Math.round(distancia(a, b) * 1000) / 1000)} m`} />
      <div className="campos-2">
        <Etiqueta lista="tramos" x={t} />
        <Campo etiqueta="Diámetro">
          <select value={t.dn} onChange={(e) => { const dn = Number(e.target.value); editar<Tramo>('tramos', t.id, { dn }); useRed.setState({ dn }) }}>
            {Object.keys(diametros).map((d) => <option key={d} value={d}>DN{d}</option>)}
          </select>
        </Campo>
      </div>
      <Campo etiqueta="Material">
        <input key={t.material} defaultValue={t.material ?? ''} maxLength={60} onBlur={(e) => {
          const material = e.target.value.trim() || null
          if (material !== t.material) { editar<Tramo>('tramos', t.id, { material }); useRed.setState({ material }) }
        }} />
      </Campo>
      <small className="tenue">Diámetro exterior de {valor(diametros[t.dn])} mm (tubo de acero, serie 1).</small>
      <Borrar id={t.id} texto="Eliminar tubo" />
    </>
  )
}

function DeEquipo({ e, escena, proyecto }: { e: Equipo; escena: Escena; proyecto: string }) {
  const tipos = useCatalogo().data!.tipos_equipo
  const [anillo, setAnillo] = useState(false)
  const m = medidas(e, escena.transformadores)
  const completas = Boolean(m.largo && m.ancho && m.alto)
  const pon = (k: keyof Equipo) => (v: number | null) => editar<Equipo>('equipos', e.id, { [k]: v })
  const redondo = e.tipo === 'deposito'
  return (
    <>
      <Cabecera titulo={e.etiqueta} sub={tipos[e.tipo]} />
      <div className="campos-2">
        <Etiqueta lista="equipos" x={e} />
        {e.tipo === 'transformador' && (
          <Campo etiqueta="En la ficha">
            <select value={e.referencia ?? 'T1'} onChange={(x) => editar<Equipo>('equipos', e.id, { referencia: x.target.value })}>
              {Object.keys(escena.transformadores).map((t) => <option key={t}>{t}</option>)}
            </select>
          </Campo>
        )}
        <Numero etiqueta="X del centro (m)" v={e.x} alCambiar={pon('x')} />
        <Numero etiqueta="Y del centro (m)" v={e.y} alCambiar={pon('y')} />
        <Numero etiqueta="Altura de la base (m)" v={e.z} alCambiar={pon('z')} />
        {!redondo && <Numero etiqueta="Giro (°)" v={e.giro} alCambiar={pon('giro')} />}
        {(e.tipo === 'bomba' || e.tipo === 'obstaculo') && <><Numero etiqueta="Largo (m)" v={e.largo} min={0.01} vacio alCambiar={pon('largo')} /><Numero etiqueta="Ancho (m)" v={e.ancho} min={0.01} vacio alCambiar={pon('ancho')} /></>}
        {redondo && <Numero etiqueta="Diámetro (m)" v={e.largo} min={0.01} vacio alCambiar={(v) => editar<Equipo>('equipos', e.id, { largo: v, ancho: v })} />}
        {e.tipo !== 'transformador' && <Numero etiqueta="Alto (m)" v={e.alto} min={0.01} vacio alCambiar={pon('alto')} />}
      </div>
      <TextoLibre etiqueta="Descripción" v={e.descripcion} alCambiar={(descripcion) => editar<Equipo>('equipos', e.id, { descripcion })} />
      {e.tipo === 'transformador' && (
        <p className="tenue">
          {completas ? `Mide ${valor(m.largo)} × ${valor(m.ancho)} × ${valor(m.alto)} m según la ficha. ` : 'Faltan sus medidas en la ficha, así que no se puede dibujar a escala. '}
          <Link to={`/proyectos/${proyecto}/ficha`}>Abrir la ficha</Link>
        </p>
      )}
      {!completas && e.tipo !== 'transformador' && <div className="mensaje mensaje-aviso">Escribe sus medidas para que salga en el plano y en el 3D.</div>}
      {e.tipo === 'transformador' && <Boton icono={<CircleDashed size={15} />} disabled={!completas} onClick={() => setAnillo(true)}>Rodear con un anillo</Boton>}
      <Borrar id={e.id} texto="Eliminar" />
      {anillo && <Anillo e={e} m={m} alCerrar={() => setAnillo(false)} />}
    </>
  )
}

function Anillo({ e, m, alCerrar }: { e: Equipo; m: Medidas; alCerrar: () => void }) {
  const diametros = useCatalogo().data!.diametros
  const { dn: ultimo, material } = useRed()
  const [d, setD] = useState({ separacion: '', altura: '', boquillas: '' })
  const [dn, setDn] = useState(ultimo)
  const [error, setError] = useState<Error | null>(null)
  const pon = (k: keyof typeof d) => (x: { target: { value: string } }) => setD((o) => ({ ...o, [k]: x.target.value }))
  const crear = () => {
    const [separacion, altura, boquillas] = [d.separacion, d.altura, d.boquillas].map(leerNumero)
    if (!separacion || separacion <= 0 || altura === null || !boquillas || !Number.isInteger(boquillas) || boquillas < 1 || boquillas > 100)
      return setError(new Error('Revisa los números: la separación debe ser mayor que cero y las boquillas, entre 1 y 100.'))
    cambiar((r) => conAnillo(r, e, m, { separacion, altura, boquillas, dn, material }))
    alCerrar()
  }
  return (
    <Modal titulo={`Anillo alrededor de ${e.etiqueta}`} enviar="Crear anillo" alCerrar={alCerrar} alEnviar={crear} error={error}
      descripcion="Coloca la tubería y reparte las boquillas mirando al transformador. Los valores los decide el técnico: aquí no se calcula si son suficientes.">
      <div className="campos">
        <Campo etiqueta="Separación al transformador (m)"><input required autoFocus inputMode="decimal" value={d.separacion} onChange={pon('separacion')} /></Campo>
        <Campo etiqueta="Altura del anillo (m)"><input required inputMode="decimal" value={d.altura} onChange={pon('altura')} /></Campo>
        <Campo etiqueta="Número de boquillas"><input required inputMode="numeric" value={d.boquillas} onChange={pon('boquillas')} /></Campo>
        <Campo etiqueta="Diámetro del tubo"><select value={dn} onChange={(x) => setDn(Number(x.target.value))}>{Object.keys(diametros).map((k) => <option key={k} value={k}>DN{k}</option>)}</select></Campo>
      </div>
    </Modal>
  )
}
