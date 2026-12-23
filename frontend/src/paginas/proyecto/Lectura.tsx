import { ScanSearch, X } from 'lucide-react'
import { useEffect, useState } from 'react'
import { useNavigate, useParams } from 'react-router'
import { pedir } from '../../api/cliente'
import { useAccion, useCatalogo, useDocumentos, useEscena } from '../../api/consultas'
import type { Documento, Propuesta } from '../../api/tipos'
import { leerNumero, valor } from '../../componentes/formato'
import { Boton, Campo, Cargando, MensajeError, Modal } from '../../componentes/ui'
import { ZonaArchivo } from '../../componentes/ZonaArchivo'

const FORMATOS = '.dxf,.dwg,.pdf,.png,.jpg,.jpeg,.webp'
const legible = (n: string) => FORMATOS.split(',').some((x) => n.toLowerCase().endsWith(x))
const esCad = (n: string) => /\.(dxf|dwg)$/i.test(n)
interface Leida { documento: string; nombre: string; propuesta: Propuesta }

/** La lectura se paga: se guarda en el navegador para no perderla al recargar o salir. */
function useLeida(id: string) {
  const clave = `mic-lectura-2-${id}`
  const [l, setL] = useState<Leida | null>(() => {
    try { return JSON.parse(localStorage.getItem(clave) ?? 'null') } catch { return null }
  })
  useEffect(() => {
    if (l) localStorage.setItem(clave, JSON.stringify(l))
    else localStorage.removeItem(clave)
  }, [clave, l])
  return [l, setL] as const
}

export function Component() {
  const id = useParams().id!
  const activa = useCatalogo().data!.ia.planos !== null
  const [leida, setLeida] = useLeida(id)
  return (
    <main className="pagina">
      <div className="titular"><div>
        <h1>Leer un plano con IA</h1>
        <p>{leida ? `Propuesta sacada de ${leida.nombre}. Compárala con el plano y corrige lo que haga falta. Nada se guarda en el proyecto hasta que la añadas.`
          : 'Claude propone el recinto, los equipos y las tuberías de un plano que te han enviado. Tú lo revisas, y de ahí salen el plano editable y el 3D.'}</p>
      </div></div>
      {leida ? <Revisar id={id} l={leida} alCambiar={(propuesta) => setLeida({ ...leida, propuesta })} alTerminar={() => setLeida(null)} />
        : <div className="pila">
          {!activa && (
            <div className="mensaje mensaje-aviso"><div><strong>Desactivada: falta la clave de la API de Claude.</strong>
              <div>Es de pago por uso. Cuando la tengas, ponla en <code>MIC_CLAVE_IA</code>, en el archivo <code>.env</code>, y ejecuta <code>docker compose up -d</code>. Mientras tanto puedes dibujar en Planos con el plano del cliente de fondo.</div></div></div>
          )}
          <Elegir id={id} activa={activa} alLeer={setLeida} />
        </div>}
    </main>
  )
}

function Elegir({ id, activa, alLeer }: { id: string; activa: boolean; alLeer: (l: Leida) => void }) {
  const planos = useDocumentos(id).data?.filter((d) => !d.generado && !d.dato && legible(d.nombre)) ?? []
  const [elegido, setElegido] = useState('')
  const [archivo, setArchivo] = useState<File | null>(null)
  const [subido, setSubido] = useState<string | null>(null)
  const [unidad, setUnidad] = useState('')
  const [permiso, setPermiso] = useState(false)
  const nombre = planos.find((d) => d.id === elegido)?.nombre ?? archivo?.name ?? ''
  const leer = useAccion(async () => {
    let documento = elegido || subido
    if (!documento) {
      const f = new FormData()
      f.append('tipo', 'Plano recibido')
      f.append('archivo', archivo!)
      documento = (await pedir<Documento>(`/proyectos/${id}/documentos`, { metodo: 'POST', cuerpo: f })).id
      setSubido(documento) // si falla la lectura, no hay que volver a subirlo
    }
    return { documento, nombre, propuesta: await pedir<Propuesta>(`/proyectos/${id}/lectura`, { metodo: 'POST', cuerpo: { documento_id: documento, unidad: unidad || null } }) }
  }, { proyecto: id })
  return (
    <section className="panel">
      <form className="panel-cuerpo pila" onSubmit={(e) => { e.preventDefault(); leer.mutate(undefined, { onSuccess: alLeer }) }}>
        <fieldset className="opciones" disabled={!activa || leer.isPending}>
          {planos.length > 0 && <Campo etiqueta="Del expediente"><select value={elegido} onChange={(e) => setElegido(e.target.value)}><option value="">Subir otro</option>{planos.map((d) => <option key={d.id} value={d.id}>{d.nombre}</option>)}</select></Campo>}
          {!elegido && <ZonaArchivo archivo={archivo} alElegir={(f) => { setArchivo(f); setSubido(null) }} acepta={FORMATOS} />}
          <p className="tenue">Con DXF o DWG debería acertar más, porque contienen las medidas exactas. Una foto o un escaneado hay que revisarlos con más cuidado.</p>
          {esCad(nombre) && <Campo etiqueta="Unidad del dibujo" ayuda="Casi siempre la indica el propio archivo."><select value={unidad} onChange={(e) => setUnidad(e.target.value)}>
            <option value="">La que indique el archivo</option><option value="mm">Milímetros</option><option value="cm">Centímetros</option><option value="m">Metros</option></select></Campo>}
          <label className="marcar"><input type="checkbox" required checked={permiso} onChange={(e) => setPermiso(e.target.checked)} /> El despacho autoriza enviar este plano a Anthropic, la empresa de Claude</label>
        </fieldset>
        {leer.error && <MensajeError error={leer.error} />}
        <div className="acciones"><Boton type="submit" tono="principal" icono={<ScanSearch size={16} />} disabled={!activa || !nombre || !permiso} ocupado={leer.isPending}>Leer plano</Boton>
          {leer.isPending && <span className="tenue" role="status">Puede tardar varios minutos. Deja esta página abierta.</span>}</div>
      </form>
    </section>
  )
}

function Comprobar({ c, hecho, que, critico, alCambiar }: { c: number; hecho?: boolean; que: string; critico?: boolean; alCambiar: (v: boolean) => void }) {
  const minimo = useCatalogo().data!.ia.confianza_minima
  if (c >= minimo && !critico) return <span className="tenue">{c} %</span>
  return (
    <label className={`marcar comprobar ${hecho ? 'hecho' : ''}`} title={c < minimo ? 'La IA no está segura' : 'Dato crítico: se comprueba siempre'}>
      <input type="checkbox" checked={Boolean(hecho)} aria-label={`Comprobado: ${que}`} onChange={(e) => alCambiar(e.target.checked)} /> {c} %{c >= minimo && ' · crítico'}
    </label>
  )
}

function Celda({ v, etiqueta, falta, alCambiar }: { v: number | null; etiqueta: string; falta?: boolean; alCambiar: (n: number | null) => void }) {
  const [t, setT] = useState(valor(v))
  useEffect(() => setT(valor(v)), [v])
  const confirmar = () => {
    const n = t.trim() ? leerNumero(t) : null
    if (t.trim() && n === null) setT(valor(v))
    else if (n !== v) alCambiar(n)
  }
  return <input className={falta && v === null ? 'celda falta' : 'celda'} aria-label={etiqueta} inputMode="decimal" value={t} placeholder={falta ? 'Falta' : ''} onChange={(e) => setT(e.target.value)} onBlur={confirmar} />
}

function Revisar({ id, l, alCambiar, alTerminar }: { id: string; l: Leida; alCambiar: (p: Propuesta) => void; alTerminar: () => void }) {
  const catalogo = useCatalogo().data!
  const escena = useEscena(id)
  const ir = useNavigate()
  const p = l.propuesta
  const [altura, setAltura] = useState('')
  const [quien, setQuien] = useState('')
  const [descartar, setDescartar] = useState(false)
  const aplicar = useAccion(() => pedir(`/proyectos/${id}/lectura/aplicar`, { metodo: 'POST',
    cuerpo: { documento_id: l.documento, version: escena.data!.version, revisado_por: quien, propuesta: p } }), { proyecto: id, hecho: 'Añadido al plano y al 3D' })
  const cambiar = <K extends 'equipos' | 'nodos' | 'tramos'>(k: K, i: number, c: Partial<Propuesta[K][number]>) =>
    alCambiar({ ...p, [k]: p[k].map((x, j) => (j === i ? { ...x, ...c } : x)) })
  const quitar = (k: 'equipos' | 'tramos', i: number) => alCambiar({ ...p, [k]: (p[k] as unknown[]).filter((_, j) => j !== i) })
  const quitarNodo = (clave: string) => alCambiar({ ...p, nodos: p.nodos.filter((n) => n.clave !== clave), tramos: p.tramos.filter((t) => t.desde !== clave && t.hasta !== clave) })
  const sinAltura = p.nodos.filter((n) => n.z === null).length + p.equipos.filter((e) => e.z === null).length
  const sinDn = p.tramos.filter((t) => t.dn === null).length
  const dudoso = (x: { confianza: number }) => x.confianza < catalogo.ia.confianza_minima
  const critico = (e: { tipo: string }) => e.tipo !== 'obstaculo'
  const hayRecinto = [p.recinto.largo, p.recinto.ancho, p.recinto.alto].some((v) => v !== null)
  const sinComprobar = Number(hayRecinto && !p.recinto.comprobado) + p.equipos.filter((e) => !e.comprobado && (critico(e) || dudoso(e))).length
    + [...p.nodos, ...p.tramos].filter((x) => !x.comprobado && dudoso(x)).length + Number(dudoso(p) && !p.comprobado)
  const Quitar = ({ que, alPulsar }: { que: string; alPulsar: () => void }) => <button type="button" className="icono" aria-label={`Quitar ${que}`} title="Quitar" onClick={alPulsar}><X size={16} /></button>
  if (!escena.data) return escena.error ? <MensajeError error={escena.error} /> : <Cargando />
  const hay = escena.data.nodos.length + escena.data.equipos.length > 0
  return (
    <div className="pila lectura">
      {(sinComprobar > 0 || dudoso(p)) && <div className={`mensaje ${sinComprobar ? 'mensaje-aviso' : ''}`} role="status"><div><strong>Revisión manual: {sinComprobar === 0 ? 'todo comprobado' : sinComprobar === 1 ? 'queda 1 cosa por comprobar' : `quedan ${sinComprobar} cosas por comprobar`}</strong>
        <div>Compáralas con el plano y marca su casilla. Son las que la IA ve con menos del {catalogo.ia.confianza_minima} % de confianza y, siempre, el recinto y los equipos. La confianza la estima la propia IA y también puede equivocarse.</div>
        {dudoso(p) && <label className="marcar"><input type="checkbox" checked={Boolean(p.comprobado)} onChange={(e) => alCambiar({ ...p, comprobado: e.target.checked })} /> No falta ningún elemento del plano (la IA lo ve al {p.confianza} %)</label>}</div></div>}
      {p.dudas.length > 0 && <div className="mensaje mensaje-aviso"><div><strong>Dudas de la lectura</strong><ul>{p.dudas.map((d, i) => <li key={i}>{d}</li>)}</ul></div></div>}
      <section className="panel panel-cuerpo"><Croquis p={p} /></section>
      <section className="panel">
        <div className="panel-cabecera"><h2>Recinto</h2><span className="tenue">Pasa a la ficha. Si contradice lo que hay, se guardan los dos valores</span></div>
        <div className="panel-cuerpo campos">{(['largo', 'ancho', 'alto'] as const).map((k) => (
          <Campo key={k} etiqueta={`${k[0].toUpperCase()}${k.slice(1)} (m)`}><Celda v={p.recinto[k]} etiqueta={`${k} del recinto`} alCambiar={(v) => alCambiar({ ...p, recinto: { ...p.recinto, [k]: v } })} /></Campo>))}
          {hayRecinto && <Comprobar critico c={p.recinto.confianza} hecho={p.recinto.comprobado} que="recinto" alCambiar={(comprobado) => alCambiar({ ...p, recinto: { ...p.recinto, comprobado } })} />}</div>
      </section>
      {p.equipos.length > 0 && <section className="panel">
        <div className="panel-cabecera"><h2>Equipos y obstáculos</h2></div>
        <div className="tabla-marco"><table>
          <thead><tr><th>Nombre</th><th>Confianza</th><th>Tipo</th><th>X</th><th>Y</th><th>Altura base</th><th>Giro (°)</th><th>Largo</th><th>Ancho</th><th>Alto</th><th /></tr></thead>
          <tbody>{p.equipos.map((e, i) => <tr key={i}>
            <td><input aria-label="Nombre" className="celda-texto" value={e.nombre} onChange={(x) => cambiar('equipos', i, { nombre: x.target.value })} /></td>
            <td><Comprobar critico={critico(e)} c={e.confianza} hecho={e.comprobado} que={e.nombre} alCambiar={(comprobado) => cambiar('equipos', i, { comprobado })} /></td>
            <td><select aria-label="Tipo" value={e.tipo} onChange={(x) => cambiar('equipos', i, { tipo: x.target.value as typeof e.tipo })}>{Object.entries(catalogo.tipos_equipo).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></td>
            {(['x', 'y'] as const).map((k) => <td key={k}><Celda v={e[k]} etiqueta={`${k} de ${e.nombre}`} alCambiar={(v) => v !== null && cambiar('equipos', i, { [k]: v })} /></td>)}
            <td><Celda v={e.z} falta etiqueta={`Altura de ${e.nombre}`} alCambiar={(z) => cambiar('equipos', i, { z })} /></td>
            <td><Celda v={e.giro} etiqueta={`Giro de ${e.nombre}`} alCambiar={(v) => v !== null && cambiar('equipos', i, { giro: v })} /></td>
            {(['largo', 'ancho', 'alto'] as const).map((k) => <td key={k}><Celda v={e[k]} etiqueta={`${k} de ${e.nombre}`} alCambiar={(v) => cambiar('equipos', i, { [k]: v })} /></td>)}
            <td><Quitar que={e.nombre} alPulsar={() => quitar('equipos', i)} /></td></tr>)}</tbody>
        </table></div>
      </section>}
      {p.nodos.length > 0 && <section className="panel">
        <div className="panel-cabecera"><h2>Puntos</h2>
          {sinAltura > 0 && <form className="en-fila" onSubmit={(e) => { e.preventDefault(); const z = leerNumero(altura); if (z !== null) alCambiar({ ...p, nodos: p.nodos.map((n) => ({ ...n, z: n.z ?? z })) }) }}>
            <input aria-label="Altura para los puntos sin ella (m)" placeholder="Altura (m)" required inputMode="decimal" value={altura} onChange={(e) => setAltura(e.target.value)} /><Boton type="submit">Poner a los que falta</Boton></form>}</div>
        <div className="tabla-marco"><table>
          <thead><tr><th>Punto</th><th>Confianza</th><th>Tipo</th><th>X</th><th>Y</th><th>Altura</th><th /></tr></thead>
          <tbody>{p.nodos.map((n, i) => <tr key={n.clave}><td className="codigo">{n.clave}</td>
            <td><Comprobar c={n.confianza} hecho={n.comprobado} que={n.clave} alCambiar={(comprobado) => cambiar('nodos', i, { comprobado })} /></td>
            <td><select aria-label={`Tipo de ${n.clave}`} value={n.tipo} onChange={(x) => cambiar('nodos', i, { tipo: x.target.value as typeof n.tipo })}>{Object.entries(catalogo.tipos_nodo).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></td>
            {(['x', 'y'] as const).map((k) => <td key={k}><Celda v={n[k]} etiqueta={`${k} de ${n.clave}`} alCambiar={(v) => v !== null && cambiar('nodos', i, { [k]: v })} /></td>)}
            <td><Celda v={n.z} falta etiqueta={`Altura de ${n.clave}`} alCambiar={(z) => cambiar('nodos', i, { z })} /></td>
            <td><Quitar que={`${n.clave} y sus tubos`} alPulsar={() => quitarNodo(n.clave)} /></td></tr>)}</tbody>
        </table></div>
      </section>}
      {p.tramos.length > 0 && <section className="panel">
        <div className="panel-cabecera"><h2>Tubos</h2>
          {sinDn > 0 && <select className="corto" aria-label="Diámetro para los tubos sin él" value="" onChange={(e) => alCambiar({ ...p, tramos: p.tramos.map((t) => ({ ...t, dn: t.dn ?? Number(e.target.value) })) })}>
            <option value="" disabled>Diámetro para los que falta</option>{Object.keys(catalogo.diametros).map((d) => <option key={d} value={d}>DN{d}</option>)}</select>}</div>
        <div className="tabla-marco"><table>
          <thead><tr><th>De</th><th>A</th><th>Confianza</th><th>Diámetro</th><th>Material</th><th /></tr></thead>
          <tbody>{p.tramos.map((t, i) => <tr key={`${t.desde}|${t.hasta}|${i}`}><td className="codigo">{t.desde}</td><td className="codigo">{t.hasta}</td>
            <td><Comprobar c={t.confianza} hecho={t.comprobado} que={`tubo de ${t.desde} a ${t.hasta}`} alCambiar={(comprobado) => cambiar('tramos', i, { comprobado })} /></td>
            <td><select aria-label={`Diámetro de ${t.desde} a ${t.hasta}`} className={t.dn === null ? 'falta' : ''} value={t.dn ?? ''} onChange={(e) => cambiar('tramos', i, { dn: Number(e.target.value) })}>
              <option value="" disabled>Falta</option>{t.dn !== null && !(t.dn in catalogo.diametros) && <option value={t.dn}>DN{t.dn} (no válido)</option>}{Object.keys(catalogo.diametros).map((d) => <option key={d} value={d}>DN{d}</option>)}</select></td>
            <td><input aria-label="Material" className="celda-texto" value={t.material ?? ''} onChange={(e) => cambiar('tramos', i, { material: e.target.value || null })} /></td>
            <td><Quitar que={`tubo de ${t.desde} a ${t.hasta}`} alPulsar={() => quitar('tramos', i)} /></td></tr>)}</tbody>
        </table></div>
      </section>}
      <form className="panel panel-cuerpo pila" onSubmit={(e) => { e.preventDefault(); aplicar.mutate(undefined, { onSuccess: () => { alTerminar(); ir(`/proyectos/${id}/planos`) } }) }}>
        {hay && <p>El proyecto ya tiene elementos en el plano. Lo leído se añade, sin quitar nada.</p>}
        <Campo etiqueta="Técnico que lo ha revisado"><input required maxLength={100} value={quien} onChange={(e) => setQuien(e.target.value)} /></Campo>
        {(sinAltura > 0 || sinDn > 0) && <p className="tenue">Falta por completar: {[sinAltura > 0 && `${sinAltura} ${sinAltura === 1 ? 'altura' : 'alturas'}`, sinDn > 0 && `${sinDn} ${sinDn === 1 ? 'diámetro' : 'diámetros'}`].filter(Boolean).join(' y ')}.</p>}
        {sinComprobar > 0 && <p className="tenue">Queda por comprobar a mano: {sinComprobar}.</p>}
        {aplicar.error && <MensajeError error={aplicar.error} />}
        <div className="acciones"><Boton type="submit" tono="principal" disabled={sinAltura > 0 || sinDn > 0 || sinComprobar > 0} ocupado={aplicar.isPending}>Añadir al plano</Boton><Boton onClick={() => setDescartar(true)}>Descartar lectura</Boton></div>
      </form>
      {descartar && <Modal titulo="¿Descartar esta lectura?" enviar="Descartar" peligro alCerrar={() => setDescartar(false)} alEnviar={alTerminar}><p>Para recuperarla habría que volver a leer el plano, y eso se paga otra vez.</p></Modal>}
    </div>
  )
}

function Croquis({ p }: { p: Propuesta }) {
  const nodos = new Map(p.nodos.map((n) => [n.clave, n]))
  const xs = [0, p.recinto.largo ?? 0, ...p.nodos.map((n) => n.x), ...p.equipos.flatMap((e) => [e.x - (e.largo ?? 1) / 2, e.x + (e.largo ?? 1) / 2])]
  const ys = [0, p.recinto.ancho ?? 0, ...p.nodos.map((n) => n.y), ...p.equipos.flatMap((e) => [e.y - (e.ancho ?? 1) / 2, e.y + (e.ancho ?? 1) / 2])]
  const [x0, x1, y0, y1] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const u = Math.max(x1 - x0, y1 - y0, 1) / 100
  return (
    <svg className="croquis" role="img" aria-label="Croquis de lo leído, en planta" viewBox={`${x0 - 4 * u} ${-y1 - 4 * u} ${x1 - x0 + 8 * u} ${y1 - y0 + 8 * u}`} style={{ fontSize: 2.4 * u }}>
      {p.recinto.largo && p.recinto.ancho && <rect className="croquis-recinto" x={0} y={-p.recinto.ancho} width={p.recinto.largo} height={p.recinto.ancho} />}
      {p.equipos.map((e, i) => <g key={i} transform={`translate(${e.x} ${-e.y}) rotate(${-e.giro})`}>
        <rect className={`croquis-equipo ${e.largo && e.ancho ? '' : 'sin-medidas'}`} x={-(e.largo ?? 1) / 2} y={-(e.ancho ?? 1) / 2} width={e.largo ?? 1} height={e.ancho ?? 1} rx={e.tipo === 'deposito' ? (e.largo ?? 1) / 2 : 0} />
        <text textAnchor="middle" dy="0.35em">{e.nombre}</text></g>)}
      {p.tramos.map((t, i) => { const [a, b] = [nodos.get(t.desde), nodos.get(t.hasta)]; return a && b && <line key={i} x1={a.x} y1={-a.y} x2={b.x} y2={-b.y} /> })}
      {p.nodos.map((n) => <g key={n.clave}><circle cx={n.x} cy={-n.y} r={(n.tipo === 'union' ? 0.5 : 0.9) * u} /><text x={n.x + 1.2 * u} y={-n.y - 1.2 * u}>{n.clave}</text></g>)}
    </svg>
  )
}
