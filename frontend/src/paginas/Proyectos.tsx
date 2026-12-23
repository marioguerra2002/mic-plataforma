import { FolderPlus, Upload } from 'lucide-react'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { pedir } from '../api/cliente'
import { useAccion, useCatalogo, useProyectos } from '../api/consultas'
import type { Proyecto } from '../api/tipos'
import { fecha } from '../componentes/formato'
import { EnlacePlantilla } from '../componentes/ImportarDatos'
import { Boton, Campo, Cargando, Estado, MensajeError, Modal, Vacio } from '../componentes/ui'
import { ZonaArchivo } from '../componentes/ZonaArchivo'

export function Component() {
  const proyectos = useProyectos()
  const catalogo = useCatalogo()
  const [modal, setModal] = useState<'nuevo' | 'importar' | null>(null)
  const [busqueda, setBusqueda] = useState('')
  const navegar = useNavigate()
  const abrir = (p: Proyecto) => navegar(`/proyectos/${p.id}`)
  const ejemplo = useAccion(() => pedir<Proyecto>('/proyectos/ejemplo', { metodo: 'POST' }), { fallo: 'aviso' })
  const texto = busqueda.trim().toLowerCase()
  const lista = proyectos.data?.filter((p) => `${p.codigo} ${p.nombre} ${p.titular ?? ''}`.toLowerCase().includes(texto))

  return (
    <main className="pagina">
      <div className="titular">
        <h1>Proyectos</h1>
        <div className="acciones">
          <Boton icono={<Upload size={16} />} onClick={() => setModal('importar')}>Importar Excel</Boton>
          <Boton tono="principal" icono={<FolderPlus size={16} />} onClick={() => setModal('nuevo')}>Nuevo proyecto</Boton>
        </div>
      </div>
      {proyectos.isPending && <Cargando />}
      {proyectos.error && <MensajeError error={proyectos.error} />}
      {proyectos.data?.length === 0 && (
        <Vacio titulo="Todavía no hay proyectos">
          <p>Crea el primero con su código MIC, o abre el proyecto ficticio para ver cómo funciona todo.</p>
          <Boton ocupado={ejemplo.isPending} onClick={() => ejemplo.mutate(undefined, { onSuccess: abrir })}>Abrir proyecto de ejemplo</Boton>
        </Vacio>
      )}
      {lista && proyectos.data!.length > 0 && (
        <section className="panel">
          <div className="panel-cabecera">
            <input type="search" aria-label="Buscar proyectos" placeholder="Buscar por código, nombre o titular" value={busqueda}
              onChange={(e) => setBusqueda(e.target.value)} style={{ maxWidth: 340 }} />
          </div>
          <table className="proyectos apilable">
            <thead><tr><th>Código</th><th>Proyecto</th><th>Etapa</th><th>Datos</th><th>Ficha</th><th>Último cambio</th></tr></thead>
            <tbody>
              {lista.map((p) => (
                <tr key={p.id} className="fila-boton" onClick={() => abrir(p)}>
                  <td className="codigo">{p.codigo}</td>
                  <td className="linea-entera">
                    <Link to={`/proyectos/${p.id}`} onClick={(e) => e.stopPropagation()}>{p.nombre}</Link>
                    <div className="tenue">{p.titular ?? 'Titular pendiente'}</div>
                  </td>
                  <td>{catalogo.data?.etapas[p.etapa - 1]}</td>
                  <td>
                    <span className="sin-corte">{p.completos} de {p.total}</span>
                    <div className="barra" aria-hidden><i style={{ width: `${(100 * p.completos) / p.total}%` }} /></div>
                  </td>
                  <td className="sin-corte"><span className="tenue">{p.ficha_revision}</span> <Estado>{p.ficha_estado}</Estado></td>
                  <td className="tenue sin-corte">{fecha(p.actualizado)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {lista.length === 0 && <Vacio titulo="Ningún proyecto coincide con la búsqueda" />}
        </section>
      )}
      {modal === 'nuevo' && <Nuevo alCerrar={() => setModal(null)} alCrear={abrir} />}
      {modal === 'importar' && <Importar alCerrar={() => setModal(null)} alCrear={abrir} />}
    </main>
  )
}

interface PropsAlta { alCerrar: () => void; alCrear: (p: Proyecto) => void }

function Nuevo({ alCerrar, alCrear }: PropsAlta) {
  const [codigo, setCodigo] = useState(`MIC-${String(new Date().getFullYear()).slice(2)}-`)
  const [nombre, setNombre] = useState('')
  const crear = useAccion(() => pedir<Proyecto>('/proyectos', { metodo: 'POST', cuerpo: { codigo, nombre } }), { hecho: 'Proyecto creado' })
  return (
    <Modal titulo="Nuevo proyecto" enviar="Crear proyecto" alCerrar={alCerrar} error={crear.error} ocupado={crear.isPending}
      alEnviar={() => crear.mutate(undefined, { onSuccess: alCrear })}>
      <Campo etiqueta="Código" ayuda="Lo asigna el despacho. No se puede cambiar después.">
        <input required autoFocus value={codigo} onChange={(e) => setCodigo(e.target.value.toUpperCase())} pattern="MIC-\d{2}-\d{3}" title="MIC-26-001" />
      </Campo>
      <Campo etiqueta="Nombre" ayuda="Para reconocerlo en la lista, por ejemplo el cliente y el lugar.">
        <input required maxLength={300} value={nombre} onChange={(e) => setNombre(e.target.value)} />
      </Campo>
    </Modal>
  )
}

function Importar({ alCerrar, alCrear }: PropsAlta) {
  const [archivo, setArchivo] = useState<File | null>(null)
  const importar = useAccion(() => {
    const f = new FormData()
    f.append('archivo', archivo!)
    return pedir<Proyecto>('/proyectos/importar', { metodo: 'POST', cuerpo: f })
  }, { hecho: 'Proyecto creado' })
  return (
    <Modal titulo="Crear un proyecto desde Excel" descripcion="Con la plantilla rellena. También vale una ficha maestra hecha con la skill de Claude o descargada de aquí."
      enviar="Importar" bloqueado={!archivo} alCerrar={alCerrar} error={importar.error} ocupado={importar.isPending}
      alEnviar={() => importar.mutate(undefined, { onSuccess: alCrear })}>
      <EnlacePlantilla />
      <ZonaArchivo archivo={archivo} alElegir={setArchivo} acepta=".xlsx" />
    </Modal>
  )
}
