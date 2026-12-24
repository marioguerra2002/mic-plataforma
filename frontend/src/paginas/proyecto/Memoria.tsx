import { FilePlus2, Save, SpellCheck, Tag } from 'lucide-react'
import { Fragment, useEffect, useRef, useState } from 'react'
import { Link, useBlocker, useParams } from 'react-router'
import { pedir, urlDocumento } from '../../api/cliente'
import { useAccion, useCatalogo, useDocumentos, useFicha, useMemoria } from '../../api/consultas'
import type { Documento, Ficha, TextosMemoria } from '../../api/tipos'
import { conUnidad, fechaHora } from '../../componentes/formato'
import { Boton, Cargando, Estado, MensajeError, Modal } from '../../componentes/ui'
import { EnMarcha, ModalRevisar, PanelRevision, useFinRevision } from './RevisionIA'

export function Component() {
  const id = useParams().id!
  const memoria = useMemoria(id)
  const ficha = useFicha(id)
  const error = memoria.error ?? ficha.error
  if (error) return <main className="pagina"><MensajeError error={error} /></main>
  if (!memoria.data || !ficha.data) return <Cargando />
  return <Editor id={id} guardados={memoria.data} ficha={ficha.data} />
}

function Editor({ id, guardados, ficha }: { id: string; guardados: TextosMemoria; ficha: Ficha }) {
  const secciones = useCatalogo().data!.secciones_memoria
  const claves = Object.keys(secciones)
  const [textos, setTextos] = useState(guardados.textos)
  /** Lo último guardado que se ha visto aquí. Si otra ventana guarda algo distinto, el servidor lo detecta por la versión. */
  const [base, setBase] = useState(guardados)
  const sucio = claves.some((k) => (textos[k] ?? '') !== (base.textos[k] ?? ''))
  const adoptar = (t: TextosMemoria) => { setBase(t); setTextos(t.textos) }
  // Solo cuando llega algo nuevo del servidor: justo después de guardar, `guardados` todavía es lo anterior.
  const [visto, setVisto] = useState(guardados)
  if (guardados !== visto) {
    setVisto(guardados)
    if (!sucio) adoptar(guardados)
  }
  const [activa, setActiva] = useState(claves[0])
  const [insertar, setInsertar] = useState(false)
  const [revisar, setRevisar] = useState(false)
  const area = useRef<HTMLTextAreaElement>(null)
  const documentos = useDocumentos(id).data?.filter((d) => d.tipo === 'Memoria') ?? []
  const enviar = async () => {
    const t = await pedir<TextosMemoria>(`/proyectos/${id}/memoria`, { metodo: 'PUT', cuerpo: { textos, version: base.version } })
    setBase(t)
  }
  const guardar = useAccion(enviar, { proyecto: id, fallo: 'aviso' })
  const generar = useAccion(async () => {
    await enviar()
    return pedir<Documento>(`/proyectos/${id}/memoria/generar`, { metodo: 'POST' })
  }, { proyecto: id, hecho: 'Memoria generada', fallo: 'aviso' })
  const bloqueo = useBlocker(sucio)
  useEffect(() => {
    if (!sucio) return
    const avisa = (e: BeforeUnloadEvent) => e.preventDefault()
    addEventListener('beforeunload', avisa)
    return () => removeEventListener('beforeunload', avisa)
  }, [sucio])
  const texto = textos[activa] ?? ''
  useFinRevision(guardados)
  const vacias = claves.filter((k) => !textos[k]?.trim())
  const poner = (t: string) => setTextos((x) => ({ ...x, [activa]: t }))

  const insertarDato = (dato: string) => {
    const { selectionStart: a, selectionEnd: b } = area.current!
    poner(`${texto.slice(0, a)}{{${dato}}}${texto.slice(b)}`)
    setInsertar(false)
  }

  const irA = (apartado: string, frase: string) => {
    setActiva(apartado)
    requestAnimationFrame(() => {
      const a = area.current
      const i = (textos[apartado] ?? '').indexOf(frase)
      if (!a) return
      a.focus()
      if (i >= 0) a.setSelectionRange(i, i + frase.length)
      a.scrollIntoView({ block: 'center' })
    })
  }

  return (
    <main className="pagina">
      <div className="titular">
        <div>
          <h1>Memoria</h1>
          <p>Escribe solo la redacción. Las cifras y las normas se insertan desde la ficha, y las tablas las añade el programa.</p>
        </div>
        <div className="acciones">
          <Boton icono={<Save size={16} />} disabled={!sucio} ocupado={guardar.isPending} onClick={() => guardar.mutate(undefined)}>{sucio ? 'Guardar' : 'Guardado'}</Boton>
          <Boton icono={<SpellCheck size={16} />} ocupado={!!guardados.revisando} onClick={() => setRevisar(true)}>Revisar con IA</Boton>
          <Boton tono="principal" icono={<FilePlus2 size={16} />} ocupado={generar.isPending} onClick={() => generar.mutate(undefined)}>Generar Word</Boton>
        </div>
      </div>
      <div className="memoria">
        <ul className="secciones" style={{ padding: 0 }}>
          {claves.map((k) => (
            <li key={k}><button type="button" aria-current={k === activa} onClick={() => setActiva(k)}>
              {secciones[k]}{vacias.includes(k) && <span className="estado estado-neutro">Vacío</span>}
            </button></li>
          ))}
        </ul>
        <div className="pila">
          {guardados.revisando && <EnMarcha {...guardados.revisando} segundos={guardados.lectura_local?.segundos} />}
          {guardados.fallo_revision && <div className="mensaje mensaje-aviso"><div><strong>La última revisión con IA no ha terminado.</strong><div>{guardados.fallo_revision}</div></div></div>}
          {!sucio && guardados.avisos.length > 0 && (
            <div className="mensaje mensaje-aviso"><div>
              Hay que corregir esto antes de generar el Word:
              <ul>{guardados.avisos.map((a) => <li key={a}>{a.replace(/^(\w+):/, (_, k) => `${secciones[k] ?? k}:`)}</li>)}</ul>
            </div></div>
          )}
          <section className="panel">
            <div className="panel-cabecera">
              <h2>{secciones[activa]}</h2>
              <Boton icono={<Tag size={15} />} onClick={() => setInsertar(true)}>Insertar dato</Boton>
            </div>
            <div className="panel-cuerpo">
              <textarea ref={area} key={activa} rows={9} value={texto} onChange={(e) => poner(e.target.value)} aria-label={secciones[activa]} />
              <small className="tenue">Cada línea es un párrafo. Empieza con un guion para hacer una lista.</small>
            </div>
          </section>
          {texto.trim() && (
            <section className="panel">
              <div className="panel-cabecera"><h2>Así se leerá</h2></div>
              <div className="hoja"><Vista texto={texto} ficha={ficha} /></div>
            </section>
          )}
          {guardados.revision && <PanelRevision id={id} revision={guardados.revision} sucio={sucio} alIr={irA} alAplicar={adoptar} />}
          {documentos.length > 0 && (
            <section className="panel">
              <div className="panel-cabecera"><h2>Memorias generadas</h2><Link to="../auditoria">Auditar</Link></div>
              <table className="apilable"><tbody>
                {documentos.map((d) => (
                  <tr key={d.id}>
                    <td><a href={urlDocumento(id, d.id)}>{d.nombre}</a></td>
                    <td>{d.situacion && <Estado>{d.situacion}</Estado>} {d.desactualizado && <Estado>Desactualizado</Estado>}</td>
                    <td className="tenue sin-corte">{fechaHora(d.creado)}</td>
                  </tr>
                ))}
              </tbody></table>
            </section>
          )}
        </div>
      </div>
      {insertar && <ModalInsertar ficha={ficha} alElegir={insertarDato} alCerrar={() => setInsertar(false)} />}
      {revisar && <ModalRevisar id={id} lectura={guardados.lectura_local} guardar={enviar} alCerrar={() => setRevisar(false)} />}
      {bloqueo.state === 'blocked' && (
        <Modal titulo="Hay cambios sin guardar" enviar="Salir sin guardar" peligro alCerrar={() => bloqueo.reset()} alEnviar={() => bloqueo.proceed()}>
          <p>Si sales ahora, se pierde lo que has escrito en la memoria desde la última vez que guardaste.</p>
        </Modal>
      )}
    </main>
  )
}

function Vista({ texto, ficha }: { texto: string; ficha: Ficha }) {
  return texto.split(/(\{\{[^{}]+\}\})/).map((t, k) => {
    const id = /^\{\{\s*([^{}]+?)\s*\}\}$/.exec(t)?.[1]
    if (!id) return <Fragment key={k}>{t.replace(/^- /gm, '• ')}</Fragment>
    const norma = ficha.normativa.find((n) => n.id === id)
    const dato = ficha.datos.find((d) => d.id === id)
    if (norma) return <mark key={k} title={id}>{norma.referencia}</mark>
    if (!dato || dato.valor === null) return <mark key={k} className="falta">[{dato ? 'PENDIENTE' : 'NO EXISTE'}: {id}]</mark>
    return <mark key={k} className={dato.estado === 'POR VALIDAR' ? 'falta' : ''} title={`${id} · ${dato.estado}`}>{conUnidad(dato)}</mark>
  })
}

function ModalInsertar({ ficha, alElegir, alCerrar }: { ficha: Ficha; alElegir: (id: string) => void; alCerrar: () => void }) {
  const [b, setB] = useState('')
  const lista = [
    ...ficha.datos.map((d) => ({ id: d.id, nombre: d.parametro, valor: conUnidad(d) })),
    ...ficha.normativa.map((n) => ({ id: n.id, nombre: n.referencia ?? '', valor: 'Norma' })),
  ].filter((x) => `${x.id} ${x.nombre} ${x.valor}`.toLowerCase().includes(b.trim().toLowerCase()))
  return (
    <Modal titulo="Insertar un dato de la ficha" ancho="amplio" alCerrar={alCerrar}>
      <input type="search" autoFocus aria-label="Buscar dato" placeholder="Buscar por nombre, ID o valor" value={b} onChange={(e) => setB(e.target.value)} />
      <table><tbody>
        {lista.map((x) => (
          <tr key={x.id} className="fila-boton" onClick={() => alElegir(x.id)}>
            <td className="codigo">{x.id}</td><td><button type="button" className="enlace">{x.nombre}</button></td>
            <td className="tenue">{x.valor === 'Norma' || ficha.datos.find((d) => d.id === x.id)?.valor !== null ? x.valor : 'Pendiente'}</td>
          </tr>
        ))}
      </tbody></table>
    </Modal>
  )
}
