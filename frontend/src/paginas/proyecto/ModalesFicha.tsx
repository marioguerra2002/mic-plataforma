import { useState } from 'react'
import { pedir } from '../../api/cliente'
import { useAccion, useCatalogo, useNormativa } from '../../api/consultas'
import type { Dato, Discrepancia, Documento, Entrada, Ficha, Fuente, Norma } from '../../api/tipos'
import { hoy, leerNumero, valor } from '../../componentes/formato'
import { Campo, Modal } from '../../componentes/ui'
import { Pruebas } from '../../componentes/Pruebas'

interface Base { proyecto: string; ficha: Ficha; alCerrar: () => void }

const useCambios = (proyecto: string, hecho: string) =>
  useAccion((e: Entrada) => pedir<Ficha>(`/proyectos/${proyecto}/ficha/cambios`, { metodo: 'POST', cuerpo: e }), { proyecto, hecho })

/** Quita los campos vacíos: la API distingue «no se ha dicho» de «está en blanco». */
const llenos = (o: Record<string, unknown>) => Object.fromEntries(Object.entries(o).filter(([, v]) => v !== '' && v !== null && v !== undefined))

const siguienteId = (lista: { id: string }[], prefijo: string) =>
  `${prefijo}-${String(Math.max(0, ...lista.map((x) => Number(x.id.slice(4)) || 0)) + 1).padStart(3, '0')}`

export function ModalDato({ proyecto, ficha, dato, alCerrar }: Base & { dato: Dato }) {
  const catalogo = useCatalogo().data!
  const campo = catalogo.campos.find((c) => c.id === dato.id.slice(0, 7))
  const tipo = campo?.tipo ?? (typeof dato.valor === 'number' ? 'numero' : 'texto')
  const tenia = dato.valor !== null
  const inicial = dato.valor === null ? '' : tipo === 'fecha' ? String(dato.valor) : valor(dato.valor)
  const [d, setD] = useState({
    valor: inicial, unidad: dato.unidad ?? '', estado: tenia ? dato.estado : 'DOCUMENTADO', fuente: dato.fuente ?? '', origen: dato.origen ?? '',
    fecha: dato.fecha ?? hoy(), validado_por: dato.validado_por ?? '', observaciones: dato.observaciones ?? '', motivo: '', decidido_por: '',
  })
  const [modo, setModo] = useState<'correccion' | 'contradiccion'>('correccion')
  const [problema, setProblema] = useState<Error | null>(null)
  const guardar = useCambios(proyecto, 'Dato guardado')
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  const cambia = tenia && (d.valor.trim() !== inicial || d.unidad !== (dato.unidad ?? ''))
  const discrepa = ficha.discrepancias.some((x) => x.dato === dato.id && x.estado !== 'CERRADA')
  const conResponsable = catalogo.estados_con_responsable.includes(d.estado)
  const estados = Object.keys(catalogo.estados).filter((e) => e !== 'PENDIENTE' && e !== 'BLOQUEADO')
  const unidades = campo?.unidad ? [campo.unidad, ...(catalogo.conversiones[campo.unidad] ?? [])] : []

  const enviar = () => {
    let v: string | number = d.valor.trim()
    if (tipo === 'numero') {
      const n = leerNumero(v)
      if (n === null) return setProblema(new Error(`No entiendo el número «${v}». Escríbelo como 1850 o 12,5.`))
      v = n
    }
    setProblema(null)
    guardar.mutate({
      datos: [llenos({
        id: dato.id, ...(campo ? {} : { parametro: dato.parametro, grupo: dato.grupo }), valor: v, unidad: d.unidad, estado: d.estado, fuente: d.fuente, origen: d.origen,
        fecha: d.fecha, observaciones: d.observaciones, ...(conResponsable ? { validado_por: d.validado_por, fecha_validacion: hoy() } : {}),
        ...(cambia && modo === 'correccion' ? { motivo: d.motivo, decidido_por: d.decidido_por } : {}),
      })],
    }, { onSuccess: alCerrar })
  }

  return (
    <Modal titulo={dato.parametro} descripcion={<>{dato.id}. {campo?.como_obtener}</>} ancho="amplio" alCerrar={alCerrar} alEnviar={enviar}
      error={problema ?? guardar.error} ocupado={guardar.isPending} bloqueado={discrepa}>
      {discrepa && <div className="mensaje mensaje-aviso">Este dato tiene una contradicción abierta. Decide qué valor es el bueno en la pestaña Contradicciones.</div>}
      <div className="campos">
        <Campo etiqueta="Valor" ancho={tipo === 'texto' ? 'todo' : undefined}>
          {tipo === 'texto' ? <textarea required autoFocus rows={2} value={d.valor} onChange={pon('valor')} />
            : tipo === 'fecha' ? <input required autoFocus type="date" value={d.valor} onChange={pon('valor')} />
              : <input required autoFocus inputMode="decimal" value={d.valor} onChange={pon('valor')} />}
        </Campo>
        {unidades.length > 0 && (
          <Campo etiqueta="Unidad" ayuda={d.unidad !== campo!.unidad ? `Se guardará en ${campo!.unidad} y se anotará el original.` : undefined}>
            <select value={d.unidad} onChange={pon('unidad')}>{unidades.map((u) => <option key={u}>{u}</option>)}</select>
          </Campo>
        )}
        <Campo etiqueta="Estado" ayuda={catalogo.estados[d.estado]}>
          <select value={d.estado} onChange={pon('estado')}>{estados.map((e) => <option key={e} value={e}>{e.charAt(0) + e.slice(1).toLowerCase()}</option>)}</select>
        </Campo>
        {conResponsable && <Campo etiqueta="Técnico que lo decide"><input required value={d.validado_por} onChange={pon('validado_por')} /></Campo>}
        <Campo etiqueta="Fecha del dato"><input type="date" required value={d.fecha} onChange={pon('fecha')} /></Campo>
        <Campo etiqueta="Fuente" ayuda={ficha.fuentes.length ? undefined : 'Las fuentes se registran en su pestaña.'}>
          <select value={d.fuente} onChange={pon('fuente')}>
            <option value="">Sin documento</option>
            {ficha.fuentes.map((f) => <option key={f.id} value={f.id}>{f.id} · {f.documento}</option>)}
          </select>
        </Campo>
        <Campo etiqueta="Dónde aparece" ayuda="Página, placa, foto o instrumento de medida."><input required={!d.fuente} value={d.origen} onChange={pon('origen')} /></Campo>
        <Campo etiqueta="Observaciones" ancho="todo"><textarea rows={2} value={d.observaciones} onChange={pon('observaciones')} /></Campo>
      </div>
      <Pruebas proyecto={proyecto} dato={dato.id} />
      {cambia && (
        <>
          <fieldset className="opciones">
            <legend>El dato ya tenía un valor: {valor(dato.valor)} {dato.unidad}</legend>
            <label className="opcion"><input type="radio" checked={modo === 'correccion'} onChange={() => setModo('correccion')} />
              <span>Lo sustituyo<small>Queda en el historial con el motivo y quién lo ha decidido.</small></span></label>
            <label className="opcion"><input type="radio" checked={modo === 'contradiccion'} onChange={() => setModo('contradiccion')} />
              <span>Otra fuente dice algo distinto<small>Se guardan los dos valores y se abre una contradicción para que el técnico decida.</small></span></label>
          </fieldset>
          {modo === 'correccion' && (
            <div className="campos">
              <Campo etiqueta="Motivo del cambio"><input required value={d.motivo} onChange={pon('motivo')} /></Campo>
              <Campo etiqueta="Decidido por"><input required value={d.decidido_por} onChange={pon('decidido_por')} /></Campo>
            </div>
          )}
        </>
      )}
    </Modal>
  )
}

/** Un dato que no está en la lista. El identificador lo pone el servidor. */
export function ModalDatoNuevo({ proyecto, ficha, grupos, alCerrar }: Base & { grupos: Record<string, string> }) {
  const catalogo = useCatalogo().data!
  const [d, setD] = useState({ grupo: 'GEOMETRIA', parametro: '', valor: '', unidad: '', estado: 'DOCUMENTADO', fuente: '', origen: '', fecha: hoy(), validado_por: '', observaciones: '' })
  const conResponsable = catalogo.estados_con_responsable.includes(d.estado)
  const guardar = useAccion(() => {
    const { fuente, origen, valor: v, ...resto } = d
    const doc = ficha.fuentes.find((f) => f.id === fuente)
    return pedir(`/proyectos/${proyecto}/ficha/datos`, { metodo: 'POST', cuerpo: llenos({
      ...resto, valor: leerNumero(v) ?? v.trim(), origen: [doc && `${doc.id} ${doc.documento}`, origen].filter(Boolean).join(', '), validado_por: conResponsable ? d.validado_por : '' }) })
  }, { proyecto, hecho: 'Dato añadido' })
  const pon = (k: keyof typeof d) => (e: { target: { value: string } }) => setD((x) => ({ ...x, [k]: e.target.value }))
  return (
    <Modal titulo="Añadir otro dato" descripcion="Para lo que no está en la lista. Queda en la ficha con su estado y su origen, como los demás." ancho="amplio" enviar="Añadir"
      alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending} alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      <div className="campos">
        <Campo etiqueta="Nombre del dato" ancho="todo"><input required autoFocus maxLength={300} value={d.parametro} onChange={pon('parametro')} placeholder="Ancho de la puerta" /></Campo>
        <Campo etiqueta="Grupo"><select value={d.grupo} onChange={pon('grupo')}>{Object.entries(grupos).filter(([k]) => k !== 'CALCULO').map(([k, t]) => <option key={k} value={k}>{t}</option>)}</select></Campo>
        <Campo etiqueta="Valor"><input required value={d.valor} onChange={pon('valor')} /></Campo>
        <Campo etiqueta="Unidad" ayuda="Vacía si es un texto."><input maxLength={20} value={d.unidad} onChange={pon('unidad')} /></Campo>
        <Campo etiqueta="Estado" ayuda={catalogo.estados[d.estado]}>
          <select value={d.estado} onChange={pon('estado')}>{Object.keys(catalogo.estados).filter((e) => e !== 'PENDIENTE' && e !== 'BLOQUEADO').map((e) => <option key={e} value={e}>{e.charAt(0) + e.slice(1).toLowerCase()}</option>)}</select>
        </Campo>
        {conResponsable && <Campo etiqueta="Técnico que lo decide"><input required value={d.validado_por} onChange={pon('validado_por')} /></Campo>}
        <Campo etiqueta="Fecha del dato"><input type="date" required value={d.fecha} onChange={pon('fecha')} /></Campo>
        <Campo etiqueta="Fuente"><select value={d.fuente} onChange={pon('fuente')}><option value="">Sin documento</option>{ficha.fuentes.map((f) => <option key={f.id} value={f.id}>{f.id} · {f.documento}</option>)}</select></Campo>
        <Campo etiqueta="Dónde aparece" ayuda="Página, placa, foto o instrumento de medida."><input required={!d.fuente} maxLength={200} value={d.origen} onChange={pon('origen')} /></Campo>
        <Campo etiqueta="Observaciones" ancho="todo"><textarea rows={2} maxLength={1000} value={d.observaciones} onChange={pon('observaciones')} /></Campo>
      </div>
    </Modal>
  )
}

export function ModalDiscrepancia({ proyecto, ficha, d, alCerrar }: Base & { d: Discrepancia }) {
  const dato = ficha.datos.find((x) => x.id === d.dato)!
  const [cual, setCual] = useState<'a' | 'b' | null>(null)
  const [motivo, setMotivo] = useState('')
  const [quien, setQuien] = useState('')
  const guardar = useCambios(proyecto, 'Contradicción cerrada')
  const enviar = () => {
    const [v, origen] = cual === 'a' ? [d.valor_a, d.fuente_a] : [d.valor_b, d.fuente_b]
    guardar.mutate({
      datos: [llenos({ id: d.dato, valor: v, unidad: dato.unidad, estado: 'VALIDADO', origen, fecha: hoy(), validado_por: quien, fecha_validacion: hoy(),
        motivo, decidido_por: quien, parametro: dato.parametro, grupo: dato.grupo })],
    }, { onSuccess: alCerrar })
  }
  const opcion = (k: 'a' | 'b', v: Discrepancia['valor_a'], fuente: string | null) => (
    <label className="opcion"><input type="radio" name="valor" required checked={cual === k} onChange={() => setCual(k)} />
      <span><strong>{valor(v)} {dato.unidad}</strong><small>{fuente}</small></span></label>
  )
  return (
    <Modal titulo={`¿Qué valor es el bueno?`} descripcion={`${d.dato} ${dato.parametro}. Si no vale ninguno de los dos, elige uno y corrige después el dato.`} enviar="Cerrar contradicción"
      alCerrar={alCerrar} alEnviar={enviar} error={guardar.error} ocupado={guardar.isPending} bloqueado={!cual}>
      <div className="opciones">{opcion('a', d.valor_a, d.fuente_a)}{opcion('b', d.valor_b, d.fuente_b)}</div>
      <Campo etiqueta="Motivo"><input required value={motivo} onChange={(e) => setMotivo(e.target.value)} placeholder="Por ejemplo: manda la placa, el listado estaba desactualizado" /></Campo>
      <Campo etiqueta="Técnico que lo decide" ayuda="El dato quedará como validado por esta persona."><input required value={quien} onChange={(e) => setQuien(e.target.value)} /></Campo>
    </Modal>
  )
}

export function ModalFuente({ proyecto, ficha, fuente, alCerrar }: Base & { fuente?: Fuente }) {
  const [f, setF] = useState({ documento: fuente?.documento ?? '', tipo: fuente?.tipo ?? '', revision: fuente?.revision ?? '', fecha: fuente?.fecha ?? hoy(), archivo: fuente?.archivo ?? '' })
  const guardar = useCambios(proyecto, 'Fuente guardada')
  const pon = (k: keyof typeof f) => (e: { target: { value: string } }) => setF((x) => ({ ...x, [k]: e.target.value }))
  return (
    <Modal titulo={fuente ? `Fuente ${fuente.id}` : 'Nueva fuente'} alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending}
      alEnviar={() => guardar.mutate({ fuentes: [{ id: fuente?.id ?? siguienteId(ficha.fuentes, 'FTE'), ...f, fecha: f.fecha || null }] }, { onSuccess: alCerrar })}>
      <div className="campos">
        <Campo etiqueta="Documento" ancho="todo"><input required autoFocus value={f.documento} onChange={pon('documento')} placeholder="Presupuesto P-26-114" /></Campo>
        <Campo etiqueta="Tipo"><input list="tipos-fuente" value={f.tipo} onChange={pon('tipo')} /></Campo>
        <Campo etiqueta="Revisión"><input value={f.revision} onChange={pon('revision')} /></Campo>
        <Campo etiqueta="Fecha"><input type="date" value={f.fecha} onChange={pon('fecha')} /></Campo>
        <Campo etiqueta="Archivo"><input value={f.archivo} onChange={pon('archivo')} /></Campo>
      </div>
      <datalist id="tipos-fuente">{['Presupuesto', 'Visita', 'Ficha técnica', 'Plano', 'Listado', 'Certificado'].map((t) => <option key={t} value={t} />)}</datalist>
    </Modal>
  )
}

const AUTOMATICA = 'auto'

export function ModalNorma({ proyecto, ficha, norma, alCerrar }: Base & { norma?: Norma }) {
  const [n, setN] = useState({
    referencia: norma?.referencia ?? '', edicion: norma?.edicion ?? '', apartado: norma?.apartado ?? '', aplicabilidad: norma?.aplicabilidad ?? 'Por verificar',
    requisito: norma?.requisito ?? '', evidencia: norma?.evidencia ?? '', verificacion: norma?.verificacion ?? 'Pendiente', responsable: norma?.responsable ?? '',
    fecha_consulta: norma?.fecha_consulta ?? hoy(),
  })
  const vigiladas = useNormativa().data?.normas ?? []
  const [boe, setBoe] = useState(norma?.boe ?? AUTOMATICA)
  const guardar = useAccion(async () => {
    const id = norma?.id ?? siguienteId(ficha.normativa, 'NOR')
    // Si solo cambia el enlace con el BOE, la ficha no se toca y no abre otra revisión.
    if (!norma || Object.entries(n).some(([k, v]) => v !== (norma[k as keyof typeof n] ?? ''))) {
      await pedir<Ficha>(`/proyectos/${proyecto}/ficha/cambios`, { metodo: 'POST', cuerpo: { normativa: [{ id, ...n, fecha_consulta: n.fecha_consulta || null }] } })
    }
    if (boe !== (norma?.boe ?? AUTOMATICA)) await pedir(`/proyectos/${proyecto}/ficha/normativa/${id}/boe`, { metodo: 'PUT', cuerpo: { boe: boe === AUTOMATICA ? null : boe } })
  }, { proyecto, hecho: 'Norma guardada' })
  const pon = (k: keyof typeof n) => (e: { target: { value: string } }) => setN((x) => ({ ...x, [k]: e.target.value }))
  const conforme = n.verificacion === 'Conforme' && n.aplicabilidad === 'Aplica'
  return (
    <Modal titulo={norma ? `Norma ${norma.id}` : 'Añadir norma'} descripcion="La plataforma avisa de los cambios publicados en el BOE. Si afectan al proyecto, lo decide el técnico." ancho="amplio"
      alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending}
      alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      {norma?.aviso && (
        <div className="mensaje mensaje-aviso"><div>
          {norma.aviso} {norma.vigilada && <a href={`https://www.boe.es/buscar/act.php?id=${norma.vigilada}`} target="_blank" rel="noreferrer">Ver en el BOE</a>}
          {norma.cambios_boe.length > 0 && <ul>{norma.cambios_boe.map((t) => <li key={t}>{t}</li>)}</ul>}
          <p>Cuando lo hayas revisado, cambia la fecha de consulta.</p>
        </div></div>
      )}
      <div className="campos">
        <Campo etiqueta="Norma" ancho="todo"><input required autoFocus value={n.referencia} onChange={pon('referencia')} /></Campo>
        <Campo etiqueta="Edición"><input required={conforme} value={n.edicion} onChange={pon('edicion')} /></Campo>
        <Campo etiqueta="Apartado"><input value={n.apartado} onChange={pon('apartado')} /></Campo>
        <Campo etiqueta="¿Aplica?"><select value={n.aplicabilidad} onChange={pon('aplicabilidad')}>{['Por verificar', 'Aplica', 'No aplica'].map((x) => <option key={x}>{x}</option>)}</select></Campo>
        <Campo etiqueta="Requisito" ancho="todo"><textarea rows={2} value={n.requisito} onChange={pon('requisito')} /></Campo>
        <Campo etiqueta="Evidencia" ayuda="Dato, cálculo o plano que lo justifica, por ejemplo CAL-001."><input required={conforme} value={n.evidencia} onChange={pon('evidencia')} /></Campo>
        <Campo etiqueta="Verificación"><select value={n.verificacion} onChange={pon('verificacion')}>{['Pendiente', 'Conforme', 'No conforme', 'No aplica'].map((x) => <option key={x}>{x}</option>)}</select></Campo>
        <Campo etiqueta="Responsable"><input required={conforme} value={n.responsable} onChange={pon('responsable')} /></Campo>
        <Campo etiqueta="Fecha de consulta"><input type="date" value={n.fecha_consulta} onChange={pon('fecha_consulta')} /></Campo>
        <Campo etiqueta="Vigilar en el BOE" ancho="todo"><select value={boe} onChange={(e) => setBoe(e.target.value)}>
          <option value={AUTOMATICA}>Buscarla por el número de la norma</option><option value="">No vigilarla</option>
          {vigiladas.map((v) => <option key={v.id} value={v.id}>{v.titulo}</option>)}
        </select></Campo>
      </div>
    </Modal>
  )
}

export function ModalRevision({ proyecto, ficha, criticas, alCerrar }: Base & { criticas: number }) {
  const guardar = useAccion(() => pedir<Documento>(`/proyectos/${proyecto}/ficha/revision`, { metodo: 'POST' }), { proyecto, hecho: 'Excel guardado en Documentos' })
  return (
    <Modal titulo={`Guardar la revisión ${ficha.revision}`} enviar="Guardar revisión" alCerrar={alCerrar} error={guardar.error} ocupado={guardar.isPending}
      alEnviar={() => guardar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>Se crea el Excel de esta revisión en Documentos y ya no se podrá modificar. El próximo cambio abrirá la siguiente.</p>
      {criticas > 0 && <p className="tenue">Quedan {criticas} asuntos críticos: puedes guardarla igual, como borrador.</p>}
    </Modal>
  )
}

export function ModalAprobar({ proyecto, ficha, alCerrar }: Base) {
  const [nombre, setNombre] = useState(String(ficha.datos.find((d) => d.id === 'IDE-005')?.valor ?? ''))
  const [f, setF] = useState(hoy())
  const aprobar = useAccion(() => pedir<Documento>(`/proyectos/${proyecto}/ficha/aprobar`, { metodo: 'POST', cuerpo: { nombre, fecha: f } }), { proyecto, hecho: 'Ficha aprobada' })
  return (
    <Modal titulo="Aprobar la ficha" descripcion="Solo debe hacerlo el técnico responsable. Con la ficha aprobada, los documentos dejan de salir como borrador."
      enviar="Aprobar" alCerrar={alCerrar} error={aprobar.error} ocupado={aprobar.isPending} alEnviar={() => aprobar.mutate(undefined, { onSuccess: alCerrar })}>
      <div className="campos">
        <Campo etiqueta="Técnico"><input required autoFocus value={nombre} onChange={(e) => setNombre(e.target.value)} /></Campo>
        <Campo etiqueta="Fecha"><input type="date" required value={f} onChange={(e) => setF(e.target.value)} /></Campo>
      </div>
    </Modal>
  )
}
