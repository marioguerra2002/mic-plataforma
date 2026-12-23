import '../../estilos/visita.css'
import { useQueryClient } from '@tanstack/react-query'
import { CloudUpload, Plus, Printer, Upload } from 'lucide-react'
import { useCallback, useEffect, useState } from 'react'
import { useParams } from 'react-router'
import { useCatalogo, useDocumentos, useEscena, useFicha, useProyecto } from '../../api/consultas'
import type { Dato } from '../../api/tipos'
import { avisar } from '../../componentes/avisos'
import { conUnidad, fecha, hoy, valor } from '../../componentes/formato'
import { ModalImportarDatos } from '../../componentes/ImportarDatos'
import { Boton, Cargando, Estado, MensajeError, Pestanas } from '../../componentes/ui'
import { descartar, recuperar, reintentar, useCola, vaciar } from '../../visita/cola'
import { type DatosVisita, type Medida, ModalEquipo, ModalMedida, ModalVisita, textoSeparacion } from '../../visita/modales'

const REINTENTO = 15_000
type Abierto = { m: 'visita'; despues?: Abierto } | { m: 'importar' } | { m: 'equipo' } | { m: 'medida'; q: Medida; de?: Medida[] }

function useDatosVisita(id: string) {
  const clave = `mic-visita-${id}`
  const [v, setV] = useState<DatosVisita>(() => {
    const vacia = { fecha: hoy(), tecnico: '', instrumento: '' }
    try {
      const g = JSON.parse(localStorage.getItem(clave) ?? 'null')
      return g ? { ...vacia, tecnico: g.tecnico, instrumento: g.instrumento, fecha: g.dia === hoy() ? g.fecha : hoy() } : vacia
    } catch {
      return vacia
    }
  })
  const guardar = (n: DatosVisita) => {
    setV(n)
    localStorage.setItem(clave, JSON.stringify({ ...n, dia: hoy() }))
  }
  return [v, guardar] as const
}

/** Envía lo pendiente al entrar, al recuperar la conexión, al volver a la pestaña y cada pocos segundos. */
function useEnvios(id: string) {
  const qc = useQueryClient()
  const enviar = useCallback(async () => {
    if (await vaciar()) await qc.invalidateQueries({ queryKey: ['proyecto', id] })
  }, [qc, id])
  useEffect(() => {
    recuperar().then(enviar, () => avisar('Este navegador no permite guardar las medidas sin conexión. Prueba fuera del modo privado.', 'error'))
    const visible = () => document.visibilityState === 'visible' && enviar()
    const reloj = setInterval(() => useCola.getState().envios.some((e) => !e.error) && enviar(), REINTENTO)
    addEventListener('online', enviar)
    document.addEventListener('visibilitychange', visible)
    return () => {
      clearInterval(reloj)
      removeEventListener('online', enviar)
      document.removeEventListener('visibilitychange', visible)
    }
  }, [enviar])
  return enviar
}

export function Component() {
  const id = useParams().id!
  const catalogo = useCatalogo().data!
  const proyecto = useProyecto(id).data!
  const [ficha, escena, documentos] = [useFicha(id), useEscena(id), useDocumentos(id)]
  const [visita, setVisita] = useDatosVisita(id)
  const [seccion, setSeccion] = useState('existente')
  const [abierto, setAbierto] = useState<Abierto | null>(null)
  const [extra, setExtra] = useState(0) // transformadores añadidos aquí que aún no tienen ningún dato
  const enviar = useEnvios(id)
  const { envios, enviando } = useCola()
  if (!ficha.data || !escena.data) {
    const error = ficha.error ?? escena.error
    return error ? <main className="pagina"><MensajeError error={error} /></main> : <Cargando />
  }
  const datos = new Map(ficha.data.datos.map((d) => [d.id, d]))
  const mios = envios.filter((e) => e.proyecto === id)
  const conFoto = new Set(documentos.data?.map((d) => d.dato).filter(Boolean))
  const cuantos = Math.max(1, ...ficha.data.datos.map((d) => Number(/-T(\d+)$/.exec(d.id)?.[1] ?? 1))) + extra

  const medida = (campo: string, sufijo = ''): Medida => {
    const c = catalogo.campos.find((x) => x.id === campo)!
    return { clase: 'dato', codigo: campo + sufijo, titulo: c.parametro + (sufijo && ` (${sufijo.slice(1)})`), tipo: c.tipo, unidad: c.unidad ?? '', ayuda: c.como_obtener, dato: datos.get(campo + sufijo) }
  }
  const secciones = catalogo.visita.flatMap((s) => {
    if (s.id !== 'transformadores') return [{ id: s.id, titulo: s.titulo, medidas: s.campos.map((c) => medida(c)) }]
    return Array.from({ length: cuantos }, (_, k) => ({ id: `t${k + 1}`, titulo: cuantos > 1 ? `Transformador ${k + 1}` : s.titulo, medidas: s.campos.map((c) => medida(c, k ? `-T${k + 1}` : '')) }))
  })
  const enCola = (codigo?: string) => mios.some((e) => e.dato === codigo && !e.error)
  const hecha = (q: Medida) => enCola(q.codigo) || (q.dato?.valor ?? null) !== null
  const deCatalogo = new Set(catalogo.campos.map((c) => c.id))
  const otros = ficha.data.datos.filter((d) => !deCatalogo.has(d.id.slice(0, 7)))
  const separaciones = otros.filter((d) => d.parametro.startsWith('Separación entre '))
  const actual = secciones.find((s) => s.id === seccion)
  const abrir = (a: Abierto) => setAbierto(visita.tecnico ? a : { m: 'visita', despues: a })
  const guardado = (siguiente: Abierto | null) => { setAbierto(siguiente); enviar() }
  const siguiente = (q: Medida, de: Medida[]) => de.slice(de.findIndex((x) => x.codigo === q.codigo) + 1).find((x) => !hecha(x))
  const suelta = (clase: 'separacion' | 'otro'): Abierto => ({ m: 'medida', q: {
    clase, titulo: clase === 'separacion' ? 'Medir una separación' : 'Apuntar otro dato', tipo: clase === 'separacion' ? 'numero' : 'texto', unidad: clase === 'separacion' ? 'm' : '',
    ayuda: clase === 'separacion' ? 'El hueco libre entre los dos, en planta.' : 'Para lo que no está en la lista.' } })

  const Extra = ({ d }: { d: Dato }) => (
    <li><button type="button" className="medida-fila" onClick={() => abrir({ m: 'medida', q: { clase: 'dato', codigo: d.id, titulo: d.parametro, tipo: typeof d.valor === 'number' ? 'numero' : 'texto', unidad: d.unidad ?? '', dato: d } })}>
      <span><strong>{d.parametro}</strong><span className="tenue">{conUnidad(d) || 'Sin valor'}</span></span>
      <span>{d.estado === 'MEDIDO' && !conFoto.has(d.id) && <span className="estado estado-neutro">Sin foto</span>}<Estado>{d.estado}</Estado></span>
    </button></li>
  )

  return (
    <main className="pagina visita">
      <div className="titular">
        <div>
          <h1>Visita</h1>
          <p>{visita.tecnico ? <>{fecha(visita.fecha)}, {visita.tecnico}. {visita.instrumento}. </> : 'Apunta aquí lo que mides en la instalación. '}
            <button type="button" className="enlace" onClick={() => setAbierto({ m: 'visita' })}>{visita.tecnico ? 'Cambiar' : 'Poner técnico e instrumento'}</button></p>
        </div>
        <div className="acciones"><Boton icono={<Upload size={16} />} onClick={() => setAbierto({ m: 'importar' })}>Importar Excel</Boton><Boton icono={<Printer size={16} />} onClick={() => print()}>Imprimir hoja</Boton></div>
      </div>

      {mios.length > 0 && (
        <section className="panel pendientes" aria-live="polite">
          <div className="panel-cabecera">
            <span><CloudUpload size={17} aria-hidden /> {mios.length === 1 ? '1 apunte guardado en este dispositivo, sin enviar' : `${mios.length} apuntes guardados en este dispositivo, sin enviar`}</span>
            <Boton ocupado={enviando} onClick={enviar}>Enviar ahora</Boton>
          </div>
          <ul className="lista">
            {mios.map((e) => (
              <li key={e.id}>
                <strong>{e.titulo}</strong> {e.error ? <span className="estado estado-mal">Rechazado</span> : <span className="tenue">{e.codigo ? 'Faltan las fotos' : 'Esperando conexión'}</span>}
                {e.error && <><p>{e.error}</p><div className="acciones">
                  <Boton onClick={() => reintentar(e.id).then(enviar)}>Reintentar</Boton><Boton onClick={() => descartar(e.id)}>Descartar</Boton></div></>}
              </li>
            ))}
          </ul>
        </section>
      )}

      <Pestanas activa={seccion} alCambiar={setSeccion} opciones={[
        ...secciones.map((s) => ({ id: s.id, texto: `${s.titulo} ${s.medidas.filter(hecha).length}/${s.medidas.length}` })),
        { id: 'separaciones', texto: 'Separaciones' }, { id: 'situar', texto: 'Equipos y obstáculos' }, { id: 'otros', texto: 'Otros datos' }]} />

      {actual && (
        <section className="panel">
          <ul className="lista sin-relleno">
            {actual.medidas.map((q) => (
              <li key={q.codigo}><button type="button" className="medida-fila" onClick={() => abrir({ m: 'medida', q, de: actual.medidas })}>
                <span><strong>{q.titulo}</strong>
                  <span className="tenue">{q.dato && q.dato.valor !== null ? conUnidad(q.dato) : q.dato?.observaciones ?? q.ayuda}</span></span>
                <span>
                  {q.dato?.estado === 'MEDIDO' && !conFoto.has(q.codigo!) && <span className="estado estado-neutro">Sin foto</span>}
                  {enCola(q.codigo) ? <span className="estado estado-azul">Por enviar</span> : <Estado>{q.dato?.estado ?? 'PENDIENTE'}</Estado>}
                </span>
              </button></li>
            ))}
          </ul>
        </section>
      )}
      {/^t\d/.test(seccion) && <p className="tras-panel"><Boton icono={<Plus size={15} />} onClick={() => { setExtra(extra + 1); setSeccion(`t${cuantos + 1}`) }}>Añadir otro transformador</Boton></p>}

      {seccion === 'separaciones' && (
        <section className="panel">
          <div className="panel-cabecera"><h2>Huecos entre equipos y a las paredes</h2><Boton tono="principal" icono={<Plus size={15} />} onClick={() => abrir(suelta('separacion'))}>Medir separación</Boton></div>
          <ul className="lista sin-relleno">{separaciones.map((d) => <Extra key={d.id} d={d} />)}</ul>
          {escena.data.separaciones.some((s) => s.difiere) && <div className="panel-cuerpo"><div className="mensaje mensaje-aviso"><div>
            <strong>No coinciden con el plano:</strong>{escena.data.separaciones.filter((s) => s.difiere).map((s) => <div key={s.dato}>{textoSeparacion(s)}: medido {valor(s.medida)} m</div>)}</div></div></div>}
          {!separaciones.length && <p className="panel-cuerpo tenue">Todavía no hay ninguna medida.</p>}
        </section>
      )}
      {seccion === 'situar' && (
        <section className="panel">
          <div className="panel-cabecera"><h2>Qué hay en el recinto y dónde</h2><Boton tono="principal" icono={<Plus size={15} />} onClick={() => abrir({ m: 'equipo' })}>Situar</Boton></div>
          <ul className="lista">
            {escena.data.equipos.map((e) => (
              <li key={e.id}><strong>{e.etiqueta}</strong> {e.descripcion ?? catalogo.tipos_equipo[e.tipo]}
                <div className="tenue">Centro a {valor(e.x)} m de la pared izquierda y {valor(e.y)} m de la de tu lado{e.largo && e.ancho && e.alto ? `. Mide ${valor(e.largo)} × ${valor(e.ancho)} × ${valor(e.alto)} m` : ''}</div></li>
            ))}
          </ul>
          {!escena.data.equipos.length && <p className="panel-cuerpo tenue">Todavía no hay nada situado.</p>}
        </section>
      )}
      {seccion === 'otros' && (
        <section className="panel">
          <div className="panel-cabecera"><h2>Lo que no estaba en la lista</h2><Boton tono="principal" icono={<Plus size={15} />} onClick={() => abrir(suelta('otro'))}>Apuntar otro dato</Boton></div>
          <ul className="lista sin-relleno">{otros.filter((d) => !separaciones.includes(d)).map((d) => <Extra key={d.id} d={d} />)}</ul>
        </section>
      )}

      <section className="hoja-visita" aria-hidden>
        <h1>Hoja de visita {proyecto.codigo}</h1>
        <p>{proyecto.nombre}</p>
        <p>Fecha: ____________ Técnico: ______________________________ Instrumento: ______________________________</p>
        {secciones.map((s) => (
          <table key={s.id}>
            <thead><tr><th>{s.titulo}</th><th>Valor</th><th>Unidad</th><th>Foto</th></tr></thead>
            <tbody>{s.medidas.map((q) => <tr key={q.codigo}><td>{q.codigo} {q.titulo}{q.dato?.criticidad === 'critico' && ' (crítico)'}</td><td>{q.dato && q.dato.valor !== null ? `En ficha: ${conUnidad(q.dato)}` : ''}</td><td>{q.unidad}</td><td>☐</td></tr>)}</tbody>
          </table>
        ))}
        <table><thead><tr><th>Separaciones, obstáculos y otros datos</th><th>Valor</th><th>Unidad</th><th>Foto</th></tr></thead>
          <tbody>{Array.from({ length: 10 }, (_, k) => <tr key={k}><td>&nbsp;</td><td /><td /><td>☐</td></tr>)}</tbody></table>
      </section>

      {abierto?.m === 'visita' && <ModalVisita v={visita} alCerrar={() => setAbierto(null)} alGuardar={(v) => { setVisita(v); setAbierto(abierto.despues ?? null) }} />}
      {abierto?.m === 'importar' && <ModalImportarDatos proyecto={id} alCerrar={() => setAbierto(null)} />}
      {abierto?.m === 'equipo' && <ModalEquipo proyecto={id} escena={escena.data} alCerrar={() => setAbierto(null)} alGuardar={() => guardado(null)} />}
      {abierto?.m === 'medida' && (() => {
        const { q, de } = abierto
        const s = de && siguiente(q, de)
        return <ModalMedida key={q.codigo ?? q.clase} proyecto={id} visita={visita} medida={q} equipos={escena.data.equipos.map((e) => e.etiqueta)} haySiguiente={!!s}
          alCerrar={() => setAbierto(null)} alGuardar={() => guardado(s ? { m: 'medida', q: s, de } : null)} />
      })()}
    </main>
  )
}
