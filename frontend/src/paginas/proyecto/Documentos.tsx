import { Download, Eye, FolderArchive, Trash2, Upload } from 'lucide-react'
import { useState } from 'react'
import { useParams } from 'react-router'
import { pedir, urlDocumento } from '../../api/cliente'
import { useAccion, useCatalogo, useDocumentos } from '../../api/consultas'
import type { Documento } from '../../api/tipos'
import { fechaHora, tamano } from '../../componentes/formato'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../../componentes/ui'
import { ZonaArchivo } from '../../componentes/ZonaArchivo'

const carpeta = (c: string) => `${c.slice(0, 2)} ${c.slice(3).replaceAll('_', ' ')}`

export function Component() {
  const id = useParams().id!
  const documentos = useDocumentos(id)
  const [subir, setSubir] = useState(false)
  const [ver, setVer] = useState<Documento | null>(null)
  const [borrar, setBorrar] = useState<Documento | null>(null)
  const carpetas = [...new Set(documentos.data?.map((d) => d.carpeta))].sort()
  return (
    <main className="pagina">
      <div className="titular">
        <div><h1>Documentos</h1><p>Ordenados en las carpetas del manual. Las revisiones generadas aquí no se modifican ni se borran.</p></div>
        <div className="acciones">
          {carpetas.length > 0 && <a className="boton" href={`/api/proyectos/${id}/expediente.zip`}><FolderArchive size={16} /> Descargar expediente</a>}
          <Boton tono="principal" icono={<Upload size={16} />} onClick={() => setSubir(true)}>Subir archivo</Boton>
        </div>
      </div>
      {documentos.isPending && <Cargando />}
      {documentos.error && <MensajeError error={documentos.error} />}
      {documentos.data?.length === 0 && <Vacio titulo="El expediente está vacío"><p>Sube el presupuesto, las fotos de la visita, las fichas técnicas o el plano del cliente.</p></Vacio>}
      <div className="pila">
        {carpetas.map((c) => (
          <section key={c} className="panel">
            <div className="panel-cabecera"><h2>{carpeta(c)}</h2></div>
            <table className="apilable"><tbody>
              {documentos.data!.filter((d) => d.carpeta === c).map((d) => (
                <tr key={d.id}>
                  <td className="linea-entera" style={{ width: '42%' }}><a href={urlDocumento(id, d.id)}>{d.nombre}</a></td>
                  <td>{d.generado ? <>{d.situacion && <Estado>{d.situacion.split(':')[0]}</Estado>} {d.desactualizado && <Estado>Desactualizado</Estado>}</> : <span className="tenue">{d.tipo}{d.dato && `, prueba de ${d.dato}`}</span>}</td>
                  <td className="tenue sin-corte">{tamano(d.tamano)}</td>
                  <td className="tenue sin-corte">{fechaHora(d.creado)}</td>
                  <td className="derecha sin-corte">
                    {d.visible && <button type="button" className="icono" aria-label={`Ver ${d.nombre}`} title="Ver" onClick={() => setVer(d)}><Eye size={16} /></button>}
                    <a className="icono" href={urlDocumento(id, d.id)} aria-label={`Descargar ${d.nombre}`} title="Descargar"><Download size={16} /></a>
                    {!d.generado && <button type="button" className="icono" aria-label={`Eliminar ${d.nombre}`} title="Eliminar" onClick={() => setBorrar(d)}><Trash2 size={16} /></button>}
                  </td>
                </tr>
              ))}
            </tbody></table>
          </section>
        ))}
      </div>
      {subir && <ModalSubir proyecto={id} alCerrar={() => setSubir(false)} />}
      {ver && (
        <Modal titulo={ver.nombre} ancho="completo" alCerrar={() => setVer(null)}>
          {ver.nombre.toLowerCase().endsWith('.pdf') ? <iframe title={ver.nombre} src={urlDocumento(id, ver.id, true)} /> : <img className="foto" src={urlDocumento(id, ver.id, true)} alt={ver.nombre} />}
        </Modal>
      )}
      {borrar && <Borrar proyecto={id} d={borrar} alCerrar={() => setBorrar(null)} />}
    </main>
  )
}

function ModalSubir({ proyecto, alCerrar }: { proyecto: string; alCerrar: () => void }) {
  const catalogo = useCatalogo().data!
  const [archivo, setArchivo] = useState<File | null>(null)
  const [tipo, setTipo] = useState('')
  const subir = useAccion(() => {
    const f = new FormData()
    f.append('tipo', tipo)
    f.append('archivo', archivo!)
    return pedir<Documento>(`/proyectos/${proyecto}/documentos`, { metodo: 'POST', cuerpo: f })
  }, { proyecto, hecho: 'Archivo subido' })
  return (
    <Modal titulo="Subir archivo" enviar="Subir" bloqueado={!archivo} alCerrar={alCerrar} error={subir.error} ocupado={subir.isPending}
      alEnviar={() => subir.mutate(undefined, { onSuccess: alCerrar })}>
      <ZonaArchivo archivo={archivo} alElegir={setArchivo} acepta={catalogo.extensiones.join(',')} />
      <Campo etiqueta="Qué es" ayuda="Decide en qué carpeta del expediente se guarda.">
        <select required value={tipo} onChange={(e) => setTipo(e.target.value)}>
          <option value="" disabled>Elegir</option>
          {catalogo.tipos_documento.map((t) => <option key={t}>{t}</option>)}
        </select>
      </Campo>
    </Modal>
  )
}

function Borrar({ proyecto, d, alCerrar }: { proyecto: string; d: Documento; alCerrar: () => void }) {
  const borrar = useAccion(() => pedir(`/proyectos/${proyecto}/documentos/${d.id}`, { metodo: 'DELETE' }), { proyecto, hecho: 'Archivo eliminado' })
  return (
    <Modal titulo="Eliminar archivo" enviar="Eliminar" peligro alCerrar={alCerrar} error={borrar.error} ocupado={borrar.isPending} alEnviar={() => borrar.mutate(undefined, { onSuccess: alCerrar })}>
      <p>Se elimina {d.nombre} del expediente. No se puede deshacer.</p>
    </Modal>
  )
}
