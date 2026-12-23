import { useState } from 'react'
import { useCatalogo } from '../api/consultas'
import type { Dato, Escena, TipoEquipo } from '../api/tipos'
import { conUnidad, leerNumero, valor } from '../componentes/formato'
import { Pruebas } from '../componentes/Pruebas'
import { Campo, Modal } from '../componentes/ui'
import { nuevoId } from '../red/geometria'
import { encolar } from './cola'
import { Fotos } from './Fotos'

export interface DatosVisita { fecha: string; tecnico: string; instrumento: string }
/** Lo que se va a medir: un dato de la lista, una separación o algo que no estaba previsto. */
export interface Medida { clase: 'dato' | 'separacion' | 'otro'; codigo?: string; titulo: string; tipo: 'texto' | 'numero' | 'fecha'; unidad: string; ayuda?: string; dato?: Dato }

const PARED = 'Pared más cercana'
const GRUPOS = { GEOMETRIA: 'Recinto y medidas', TRANSFORMADORES: 'Transformadores', EXISTENTE: 'Instalación existente', BOMBEO: 'Bomba y depósito', DOCUMENTOS: 'Documentación' }
const preparar = (fotos: File[]) => Promise.all(fotos.map(async (f) => ({ id: nuevoId(), nombre: f.name || 'foto.jpg', tipo: f.type, datos: await f.arrayBuffer() })))

/** Guarda en el dispositivo y muestra el error en el propio modal si no se puede. */
function useGuardar(alGuardar: () => void) {
  const [error, setError] = useState<Error | null>(null)
  const [ocupado, setOcupado] = useState(false)
  const guardar = async (f: () => Promise<void>) => {
    setOcupado(true)
    setError(null)
    try {
      await f()
      alGuardar()
    } catch (e) {
      setError(e as Error)
      setOcupado(false)
    }
  }
  return { error, ocupado, guardar }
}

export function ModalVisita({ v, alGuardar, alCerrar }: { v: DatosVisita; alGuardar: (v: DatosVisita) => void; alCerrar: () => void }) {
  const [d, setD] = useState(v)
  const pon = (k: keyof DatosVisita) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  return (
    <Modal titulo="Datos de la visita" descripcion="Se añaden a cada medida, para saber quién la tomó, cuándo y con qué." alCerrar={alCerrar}
      alEnviar={() => alGuardar({ ...d, tecnico: d.tecnico.trim(), instrumento: d.instrumento.trim() })}>
      <Campo etiqueta="Técnico"><input required autoFocus maxLength={100} value={d.tecnico} onChange={pon('tecnico')} /></Campo>
      <Campo etiqueta="Fecha"><input required type="date" value={d.fecha} onChange={pon('fecha')} /></Campo>
      <Campo etiqueta="Instrumento de medida" ayuda="Se puede cambiar durante la visita."><input required maxLength={200} value={d.instrumento} onChange={pon('instrumento')} placeholder="Medidor láser, cinta métrica…" /></Campo>
    </Modal>
  )
}

export function ModalMedida({ proyecto, visita, medida: q, equipos, haySiguiente, alGuardar, alCerrar }: {
  proyecto: string; visita: DatosVisita; medida: Medida; equipos: string[]; haySiguiente: boolean; alGuardar: () => void; alCerrar: () => void
}) {
  const conversiones = useCatalogo().data!.conversiones
  const [d, setD] = useState({
    valor: '', unidad: q.unidad, estado: ['m', 'm²'].includes(q.unidad) || q.clase === 'separacion' ? 'MEDIDO' : 'DOCUMENTADO', observaciones: '', nombre: '', grupo: 'GEOMETRIA', a: equipos[0] ?? '', b: PARED,
  })
  const [fotos, setFotos] = useState<File[]>([])
  const [imposible, setImposible] = useState(false)
  const { error, ocupado, guardar } = useGuardar(alGuardar)
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  const tiene = q.dato && q.dato.valor !== null
  const unidades = q.unidad ? [q.unidad, ...(conversiones[q.unidad] ?? [])] : []

  const enviar = () => guardar(async () => {
    let v: string | number = d.valor.trim()
    if (!imposible && (q.tipo === 'numero' || q.clase === 'separacion')) {
      const n = leerNumero(v)
      if (n === null) throw new Error(`No entiendo el número «${v}». Escríbelo como 1850 o 12,5.`)
      v = n
    } else if (q.clase === 'otro') v = leerNumero(v) ?? v
    // El orden de los dos nombres no importa, así que siempre se guarda el mismo.
    const [a, b] = [d.a.trim(), d.b.trim()].sort((x, y) => Number(x === PARED) - Number(y === PARED) || x.localeCompare(y, 'es', { numeric: true }))
    if (q.clase === 'separacion' && a === b) throw new Error('Elige dos elementos distintos.')
    const nuevo = q.clase === 'separacion' ? { grupo: 'GEOMETRIA', parametro: `Separación entre ${a} y ${b}`, unidad: 'm' }
      : q.clase === 'otro' ? { grupo: d.grupo, parametro: d.nombre.trim(), unidad: d.unidad.trim() } : undefined
    await encolar({
      id: nuevoId(), proyecto, dato: q.codigo, titulo: nuevo?.parametro ?? q.titulo, ruta: `/proyectos/${proyecto}/visita/datos`, fotos: await preparar(fotos),
      cuerpo: {
        visita: { ...visita, instrumento: visita.instrumento || null }, ...(nuevo ? { nuevo } : { codigo: q.codigo }), unidad: d.unidad.trim(), estado: d.estado,
        observaciones: d.observaciones.trim() || null, valor: imposible ? null : v,
      },
    })
  })

  return (
    <Modal titulo={q.titulo} descripcion={q.ayuda} enviar={haySiguiente ? 'Guardar y seguir' : 'Guardar'} alCerrar={alCerrar} alEnviar={enviar} error={error} ocupado={ocupado}>
      {tiene && <div className="mensaje">La ficha ya dice {conUnidad(q.dato!)}. Si mides otra cosa, se guardan los dos valores y el técnico decide.</div>}
      {q.codigo && <Pruebas proyecto={proyecto} dato={q.codigo} />}
      {q.clase === 'separacion' && (
        <div className="campos">
          <Campo etiqueta="Entre"><input required list="equipos-visita" value={d.a} onChange={pon('a')} placeholder="TR-1" /></Campo>
          <Campo etiqueta="Y"><input required list="equipos-visita" value={d.b} onChange={pon('b')} /></Campo>
          <datalist id="equipos-visita">{[...equipos, PARED].map((e) => <option key={e} value={e} />)}</datalist>
        </div>
      )}
      {q.clase === 'otro' && (
        <div className="campos">
          <Campo etiqueta="Qué es" ancho="todo"><input required autoFocus maxLength={300} value={d.nombre} onChange={pon('nombre')} placeholder="Ancho de la puerta" /></Campo>
          <Campo etiqueta="Grupo"><select value={d.grupo} onChange={pon('grupo')}>{Object.entries(GRUPOS).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Campo>
        </div>
      )}
      {!imposible && (
        <div className="campos">
          <Campo etiqueta="Valor">
            {q.tipo === 'texto' && q.clase === 'dato' ? <textarea required autoFocus rows={2} value={d.valor} onChange={pon('valor')} />
              : <input required autoFocus={q.clase === 'dato'} inputMode={q.clase === 'otro' ? undefined : 'decimal'} value={d.valor} onChange={pon('valor')} />}
          </Campo>
          {unidades.length > 0 && <Campo etiqueta="Unidad"><select value={d.unidad} onChange={pon('unidad')}>{unidades.map((u) => <option key={u}>{u}</option>)}</select></Campo>}
          {q.clase === 'otro' && <Campo etiqueta="Unidad"><input maxLength={20} value={d.unidad} onChange={pon('unidad')} placeholder="m" /></Campo>}
          <Campo etiqueta="Cómo se ha obtenido">
            <select value={d.estado} onChange={pon('estado')}><option value="MEDIDO">Medido por mí</option><option value="DOCUMENTADO">Leído en placa o documento</option></select>
          </Campo>
        </div>
      )}
      <Fotos fotos={fotos} alCambiar={setFotos} />
      <Campo etiqueta={imposible ? 'Por qué no se puede medir' : 'Observaciones'}><textarea required={imposible} rows={2} maxLength={1000} value={d.observaciones} onChange={pon('observaciones')} /></Campo>
      {q.clase === 'dato' && !tiene && <label className="marcar"><input type="checkbox" checked={imposible} onChange={(e) => setImposible(e.target.checked)} /> No se puede medir ahora</label>}
    </Modal>
  )
}

export function ModalEquipo({ proyecto, escena, alGuardar, alCerrar }: { proyecto: string; escena: Escena; alGuardar: () => void; alCerrar: () => void }) {
  const tipos = useCatalogo().data!.tipos_equipo
  const [tipo, setTipo] = useState<TipoEquipo>('obstaculo')
  const [d, setD] = useState({ descripcion: '', a_izquierda: '', a_abajo: '', altura: '0', largo: '', ancho: '', alto: '', referencia: '' })
  const [fotos, setFotos] = useState<File[]>([])
  const { error, ocupado, guardar } = useGuardar(alGuardar)
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  const situados = escena.equipos.map((e) => e.referencia)
  const libres = Object.keys(escena.transformadores).filter((t) => !situados.includes(t))
  const trafo = tipo === 'transformador'
  const redondo = tipo === 'deposito'
  const enviar = () => guardar(async () => {
    const claves = ['a_izquierda', 'a_abajo', 'altura', ...(trafo ? [] : ['largo', ...(redondo ? [] : ['ancho']), 'alto'])] as (keyof typeof d)[]
    const n = Object.fromEntries(claves.map((k) => [k, leerNumero(d[k])]))
    if (Object.values(n).some((v) => v === null)) throw new Error('Revisa los números. Escríbelos en metros, como 1,25.')
    const id = nuevoId()
    await encolar({
      id, proyecto, titulo: d.descripcion.trim() || tipos[tipo], ruta: `/proyectos/${proyecto}/visita/equipos`, fotos: await preparar(fotos),
      cuerpo: { id, tipo, descripcion: d.descripcion.trim() || null, ...(trafo ? { referencia: d.referencia || libres[0] } : {}), ...n, ...(redondo ? { ancho: n.largo } : {}) },
    })
  })
  const numero = (k: keyof typeof d, etiqueta: string) => <Campo etiqueta={etiqueta}><input required inputMode="decimal" value={d[k]} onChange={pon(k)} /></Campo>
  return (
    <Modal titulo="Situar un equipo u obstáculo" ancho="amplio" alCerrar={alCerrar} alEnviar={enviar} error={error} ocupado={ocupado} bloqueado={trafo && !libres.length}
      descripcion="Colócate siempre en la misma esquina del recinto: el largo va hacia la derecha y el ancho hacia el fondo. Aparecerá en el plano y en el 3D.">
      <div className="campos">
        <Campo etiqueta="Qué es"><select value={tipo} onChange={(e) => setTipo(e.target.value as TipoEquipo)}>{Object.entries(tipos).map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Campo>
        {trafo ? <Campo etiqueta="Cuál"><select value={d.referencia} onChange={pon('referencia')}>{libres.map((t) => <option key={t}>{t}</option>)}</select></Campo>
          : <Campo etiqueta="Descripción"><input maxLength={300} value={d.descripcion} onChange={pon('descripcion')} placeholder={tipo === 'obstaculo' ? 'Pilar, cuadro eléctrico…' : ''} /></Campo>}
      </div>
      {trafo && <div className="mensaje">{libres.length ? 'Sus medidas salen de la ficha: apúntalas antes en su pestaña.' : 'Todos los transformadores de la ficha ya están en el plano.'}</div>}
      <div className="campos">
        {numero('a_izquierda', 'Distancia a la pared izquierda (m)')}{numero('a_abajo', 'Distancia a la pared de tu lado (m)')}{numero('altura', 'Altura de la base sobre el suelo (m)')}
      </div>
      {!trafo && <div className="campos">{numero('largo', redondo ? 'Diámetro (m)' : 'Largo, hacia la derecha (m)')}{!redondo && numero('ancho', 'Ancho, hacia el fondo (m)')}{numero('alto', 'Alto (m)')}</div>}
      <Fotos fotos={fotos} alCambiar={setFotos} />
    </Modal>
  )
}

export const textoSeparacion = (s: Escena['separaciones'][number]) => `${s.a} y ${s.b === PARED ? 'la pared más cercana' : s.b}${s.plano !== null ? ` (${valor(s.plano)} m en el plano)` : ''}`
