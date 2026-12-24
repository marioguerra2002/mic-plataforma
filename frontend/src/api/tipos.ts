export type Valor = string | number | null

export interface Campo {
  id: string
  grupo: string
  parametro: string
  unidad: string
  tipo: 'texto' | 'numero' | 'fecha'
  criticidad: 'critico' | 'obligatorio' | 'opcional'
  como_obtener: string
  repetible?: boolean
}

export interface Catalogo {
  version: string
  provisional: string
  empresa: string
  etapas: string[]
  estados: Record<string, string>
  estados_con_responsable: string[]
  campos: Campo[]
  conversiones: Record<string, string[]>
  secciones_memoria: Record<string, string>
  diametros: Record<string, number>
  tipos_nodo: Record<TipoNodo, string>
  tipos_equipo: Record<TipoEquipo, string>
  escalas: number[]
  tipos_documento: string[]
  tipos_auditables: string[]
  extensiones: string[]
  visita: { id: string; titulo: string; campos: string[] }[]
  capitulos: string[]
  /** Qué IA hace cada cosa. Nulo: desactivada. */
  ia: { planos: 'claude' | null; memoria: 'claude' | 'local' | null; confianza_minima: number }
}

export interface Proyecto {
  id: string
  codigo: string
  nombre: string
  etapa: number
  creado: string
  actualizado: string
  titular: Valor
  ficha_revision: string
  ficha_estado: string
  criticas: number
  avisos: number
  completos: number
  total: number
}

export interface Dato {
  id: string
  grupo: string
  parametro: string
  valor: Valor
  unidad: string | null
  criticidad: Campo['criticidad']
  estado: string
  fuente: string | null
  origen: string | null
  fecha: string | null
  validado_por: string | null
  fecha_validacion: string | null
  observaciones: string | null
}

export interface Incidencia {
  id?: string
  codigo: string
  puerta: string
  dato: string
  evidencia: string
  discrepancia: string
  consecuencia: string
  accion: string
  criticidad: 'critico' | 'leve'
}

export interface Fuente { id: string; documento: string | null; tipo: string | null; revision: string | null; fecha: string | null; archivo: string | null }
export interface Discrepancia {
  id: string; dato: string; valor_a: Valor; fuente_a: string | null; valor_b: Valor; fuente_b: string | null
  estado: string; resolucion: string | null; decidido_por: string | null
}
export interface Norma {
  id: string; referencia: string | null; edicion: string | null; apartado: string | null; aplicabilidad: string | null; requisito: string | null
  evidencia: string | null; verificacion: string | null; responsable: string | null; fecha_consulta: string | null
  /** Enlace elegido a mano. Nulo: se busca por el número. Vacío: no se vigila. */
  boe: string | null
  vigilada: string | null; comprobada: string | null; aviso: string | null; cambios_boe: string[]
}

export interface NormaVigilada {
  id: string; titulo: string; situacion: string | null; actualizada: string | null; consultada: string | null; error: string | null; url: string
  usos: { proyecto: string; codigo: string; norma: string; aviso: string | null }[]
  cambios: { detectado: string; textos: string[] }[]
}
export interface Normativa {
  dias: number; avisos: number; proxima: string | null; normas: NormaVigilada[]
  consultas: { momento: string; automatica: boolean; comprobadas: number; cambiadas: number; fallidas: number }[]
}
export interface Cambio { revision: string; fecha: string | null; dato: string | null; antes: string | null; despues: string | null; motivo: string | null; decidido_por: string | null }

export interface Ficha {
  revision: string
  cerrada: boolean
  estado: string
  aprobado_por: string | null
  fecha_aprobacion: string | null
  datos: Dato[]
  fuentes: Fuente[]
  discrepancias: Discrepancia[]
  normativa: Norma[]
  cambios: Cambio[]
  incidencias: Incidencia[]
}

export type AccionHoja = 'nuevo' | 'igual' | 'corrige' | 'contradice' | 'conserva' | 'pendiente'

/** Lo que haría, o ha hecho, la importación de la hoja de datos. */
export interface Importacion {
  datos: { codigo: string; nombre: string; valor: string | null; antes: string | null; accion: AccionHoja }[]
  equipos: { codigo: string; nombre: string; accion: AccionHoja }[]
  cambia: boolean
  abre_revision: boolean
  huella: string
  guardado: boolean
}

export interface Entrada {
  motivo?: string
  datos?: Record<string, unknown>[]
  fuentes?: Record<string, unknown>[]
  normativa?: Record<string, unknown>[]
}

export interface Documento {
  id: string
  tipo: string
  nombre: string
  revision: number | null
  carpeta: string
  generado: boolean
  tamano: number
  situacion: string | null
  /** La foto es la prueba de este dato o equipo. */
  dato: string | null
  creado: string
  desactualizado: boolean
  visible: boolean
}

export interface Hallazgo {
  id: number
  apartado: string
  tipo: string
  frase: string
  problema: string
  /** Nulo: hay que corregirlo a mano. */
  propuesta: string | null
  confianza: number | null
  /** Por qué hay que comprobarlo a mano. Vacío: no hace falta. */
  motivos: string[]
  estado: 'pendiente' | 'aceptado' | 'descartado' | 'cambiado'
}
export interface RevisionMemoria { creada: string; al_dia: boolean; confianza: number | null; poco_segura: boolean; modelo: string | null; /** Solo con el modelo local. */ partes: number | null; hallazgos: Hallazgo[] }
export interface TextosMemoria {
  textos: Record<string, string>; version: string; avisos: string[]; revision: RevisionMemoria | null
  /** La revisión con IA que está en marcha. */
  revisando: { hechas: number; total: number; desde: string } | null
  fallo_revision: string | null
  /** Lo que se calcula que tarda el modelo local y en cuántas partes leerá la memoria. */
  lectura_local: { segundos: number; partes: number } | null
}

export interface Auditoria {
  id: string
  documento_id: string | null
  revision: number
  ficha_revision: number
  veredicto: string
  puertas: Record<string, 'NO SUPERADA' | 'CON AVISOS' | 'INCOMPLETA' | 'SIN FALLOS'>
  incidencias: Incidencia[]
  comprobado: string[]
  no_comprobado: string[]
  creado: string
}

export type TipoNodo = 'union' | 'boquilla' | 'valvula' | 'suministro'
export type TipoEquipo = 'transformador' | 'bomba' | 'deposito' | 'obstaculo'
export interface Medidas { largo: number | null; ancho: number | null; alto: number | null }
export interface Nodo { id: string; etiqueta: string; tipo: TipoNodo; x: number; y: number; z: number; giro: number; inclinacion: number; descripcion: string | null; accesorio: string | null }
export interface Tramo { id: string; etiqueta: string; desde: string; hasta: string; dn: number; material: string | null }
export interface Equipo extends Medidas { id: string; etiqueta: string; tipo: TipoEquipo; referencia: string | null; x: number; y: number; z: number; giro: number; descripcion: string | null }
export interface Red { nodos: Nodo[]; tramos: Tramo[]; equipos: Equipo[] }
export interface PlanoBase { documento_id: string; dx: number; dy: number; escala: number; visible: boolean; ancho: number; alto: number }
export interface Escena extends Red {
  version: number
  recinto: Medidas
  transformadores: Record<string, Medidas>
  faltan: { dato: string; texto: string }[]
  /** Lo que el plano y la ficha cuentan distinto. */
  contraste: { dato: string; plano: number; ficha: string; texto: string }[]
  accesorios: Record<string, string[]>
  extremos_libres: string[]
  separaciones: { a: string; b: string; plano: number | null; medida: number | null; dato: string | null; difiere: boolean }[]
  base: PlanoBase | null
}
export interface GeometriaBase { polilineas: [number, number][][]; textos: { x: number; y: number; s: string; h: number; g: number }[]; ancho: number; alto: number }

export interface Partida {
  id: number | null
  clave: string | null
  capitulo: string
  descripcion: string
  unidad: string
  cantidad: number | null
  criterio: string | null
  elementos: string[]
  precio: number | null
  origen_precio: string | null
  observaciones: string | null
  excluida: boolean
  importe: number | null
  manual: boolean
  /** Tenía precio, pero ya no está en el plano. */
  sobrante: boolean
}
export interface Mediciones { partidas: Partida[]; capitulos: string[]; total: number; sin_precio: number; avisos: string[]; nota: string }

/** Lo segura que está la IA, de 0 a 100, y si alguien ya lo ha comprobado contra el plano. */
interface Fiable { confianza: number; comprobado?: boolean }
/** Lo que propone la IA al leer un plano. Null es «el plano no lo dice». */
export interface Propuesta extends Fiable {
  recinto: Medidas & Fiable
  equipos: (Medidas & Fiable & { tipo: TipoEquipo; nombre: string; x: number; y: number; z: number | null; giro: number })[]
  nodos: (Fiable & { clave: string; tipo: TipoNodo; x: number; y: number; z: number | null })[]
  tramos: (Fiable & { desde: string; hasta: string; dn: number | null; material: string | null })[]
  dudas: string[]
}
