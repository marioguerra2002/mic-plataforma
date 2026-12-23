import { LoaderCircle, TriangleAlert, X } from 'lucide-react'
import { type ButtonHTMLAttributes, type FormEvent, type ReactNode, useEffect, useId, useRef, useState } from 'react'
import { quitarAviso, useAvisos } from './avisos'

interface PropsBoton extends ButtonHTMLAttributes<HTMLButtonElement> {
  tono?: 'principal' | 'normal' | 'suave' | 'peligro'
  ocupado?: boolean
  icono?: ReactNode
}

export function Boton({ tono = 'normal', ocupado, icono, children, className = '', disabled, type = 'button', ...resto }: PropsBoton) {
  return (
    <button type={type} className={`boton boton-${tono} ${className}`} disabled={disabled || ocupado} {...resto}>
      {ocupado ? <LoaderCircle className="girando" size={16} aria-hidden /> : icono}
      {children}
    </button>
  )
}

interface PropsModal {
  titulo: string
  descripcion?: ReactNode
  alCerrar: () => void
  /** Si se indica, el contenido es un formulario y el botón principal lo envía. */
  alEnviar?: () => void
  enviar?: string
  ocupado?: boolean
  error?: Error | null
  ancho?: 'normal' | 'amplio' | 'completo'
  peligro?: boolean
  bloqueado?: boolean
  children: ReactNode
}

export function Modal({ titulo, descripcion, alCerrar, alEnviar, enviar = 'Guardar', ocupado, error, ancho = 'normal', peligro, bloqueado, children }: PropsModal) {
  const ref = useRef<HTMLDialogElement>(null)
  const id = useId()
  const tocado = useRef(false)
  const empezoFuera = useRef(false)
  const [preguntar, setPreguntar] = useState(false)
  const marcar = () => { tocado.current = true }
  /** El fondo pertenece al propio dialog, así que se distingue por la posición. */
  const esFuera = (e: { target: EventTarget; clientX: number; clientY: number }) => {
    if (e.target !== ref.current) return false
    const c = ref.current.getBoundingClientRect()
    return e.clientX < c.left || e.clientX > c.right || e.clientY < c.top || e.clientY > c.bottom
  }
  useEffect(() => {
    const d = ref.current!
    d.showModal()
    return () => d.close()
  }, [])
  const enviarFormulario = (e: FormEvent) => {
    e.preventDefault()
    e.stopPropagation()
    alEnviar?.()
  }
  return (
    <dialog
      ref={ref}
      className={`modal modal-${ancho}`}
      aria-labelledby={id}
      onCancel={(e) => {
        e.preventDefault()
        if (!ocupado) alCerrar()
      }}
      // Solo con ratón, y si la pulsación empieza y acaba fuera: seleccionar texto y soltar fuera no cierra.
      onPointerDown={(e) => { empezoFuera.current = e.pointerType === 'mouse' && e.button === 0 && esFuera(e) }}
      onClick={(e) => {
        if (!empezoFuera.current || !esFuera(e) || ocupado) return
        if (alEnviar && tocado.current) setPreguntar(true)
        else alCerrar()
      }}
    >
      <form onSubmit={enviarFormulario} onChange={marcar} onDrop={marcar}>
        <header>
          <div>
            <h2 id={id}>{titulo}</h2>
            {descripcion && <p>{descripcion}</p>}
          </div>
          <button type="button" className="icono" aria-label="Cerrar" onClick={alCerrar} disabled={ocupado}>
            <X size={18} />
          </button>
        </header>
        <div className="modal-cuerpo" onClick={(e) => { if ((e.target as Element).closest('button')) marcar() }}>{children}</div>
        {error && <MensajeError error={error} />}
        {preguntar && !ocupado ? (
          <footer role="alert">
            <span className="modal-pregunta">Hay cambios sin guardar.</span>
            <Boton onClick={alCerrar}>Descartar</Boton>
            <Boton tono="principal" autoFocus onClick={() => setPreguntar(false)}>Seguir editando</Boton>
          </footer>
        ) : alEnviar && (
          <footer>
            <Boton onClick={alCerrar} disabled={ocupado}>Cancelar</Boton>
            <Boton type="submit" tono={peligro ? 'peligro' : 'principal'} ocupado={ocupado} disabled={bloqueado}>{enviar}</Boton>
          </footer>
        )}
      </form>
    </dialog>
  )
}

export function Campo({ etiqueta, ayuda, children, ancho }: { etiqueta: string; ayuda?: ReactNode; children: ReactNode; ancho?: 'todo' }) {
  return (
    <label className={`campo ${ancho === 'todo' ? 'campo-todo' : ''}`}>
      <span>{etiqueta}</span>
      {children}
      {ayuda && <small>{ayuda}</small>}
    </label>
  )
}

export function MensajeError({ error }: { error: Error }) {
  return (
    <div className="mensaje mensaje-error" role="alert">
      <TriangleAlert size={16} aria-hidden />
      <span>{error.message}</span>
    </div>
  )
}

const TONO_ESTADO: Record<string, string> = {
  VALIDADO: 'bien', MEDIDO: 'bien', DOCUMENTADO: 'bien', APROBADO: 'bien', EMITIDO: 'bien', 'SIN FALLOS': 'bien', CERRADA: 'bien', Conforme: 'bien', Vigente: 'bien',
  'HIPÓTESIS AUTORIZADA': 'azul', 'EN REVISIÓN': 'azul',
  'POR VALIDAR': 'aviso', 'CON AVISOS': 'aviso', 'Por verificar': 'aviso', Pendiente: 'aviso',
  PENDIENTE: 'mal', ABIERTA: 'mal', 'NO SUPERADA': 'mal', 'No conforme': 'mal', Derogada: 'mal', Anulada: 'mal', 'Vigencia agotada': 'mal',
}

export function Estado({ children }: { children: string }) {
  const texto = children.startsWith('BORRADOR') ? 'Borrador' : children.charAt(0) + children.slice(1).toLowerCase()
  return <span className={`estado estado-${children.startsWith('BORRADOR') ? 'aviso' : (TONO_ESTADO[children] ?? 'neutro')}`}>{texto}</span>
}

export function Cargando({ texto = 'Cargando…' }: { texto?: string }) {
  return (
    <div className="cargando" role="status">
      <LoaderCircle className="girando" size={20} aria-hidden /> {texto}
    </div>
  )
}

export function Vacio({ titulo, children }: { titulo: string; children?: ReactNode }) {
  return (
    <div className="vacio">
      <h3>{titulo}</h3>
      {children}
    </div>
  )
}

export function Avisos() {
  const lista = useAvisos((s) => s.lista)
  return (
    <div className="avisos" aria-live="polite">
      {lista.map((a) => (
        <div key={a.id} className={`aviso aviso-${a.tipo}`}>
          <span>{a.texto}</span>
          <button type="button" className="icono" aria-label="Cerrar aviso" onClick={() => quitarAviso(a.id)}><X size={14} /></button>
        </div>
      ))}
    </div>
  )
}

export function Pestanas<T extends string>({ opciones, activa, alCambiar }: { opciones: { id: T; texto: string; cuenta?: number }[]; activa: T; alCambiar: (t: T) => void }) {
  return (
    <div className="pestanas" role="tablist">
      {opciones.map((o) => (
        <button key={o.id} type="button" role="tab" aria-selected={o.id === activa} onClick={() => alCambiar(o.id)}>
          {o.texto}{o.cuenta ? <span className="cuenta">{o.cuenta}</span> : null}
        </button>
      ))}
    </div>
  )
}
