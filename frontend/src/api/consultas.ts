import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { avisar } from '../componentes/avisos'
import { pedir } from './cliente'
import type { Auditoria, Catalogo, Documento, Escena, Ficha, GeometriaBase, Mediciones, Proyecto, TextosMemoria, Normativa } from './tipos'

const base = (id: string) => `/proyectos/${id}`

export const useCatalogo = () => useQuery({ queryKey: ['catalogo'], queryFn: () => pedir<Catalogo>('/catalogo'), staleTime: Infinity })
export const useProyectos = () => useQuery({ queryKey: ['proyectos'], queryFn: () => pedir<Proyecto[]>('/proyectos') })
export const useProyecto = (id: string) => useQuery({ queryKey: ['proyecto', id], queryFn: () => pedir<Proyecto>(base(id)) })
export const useFicha = (id: string) => useQuery({ queryKey: ['proyecto', id, 'ficha'], queryFn: () => pedir<Ficha>(`${base(id)}/ficha`) })
export const useMemoria = (id: string) => useQuery({ queryKey: ['proyecto', id, 'memoria'], queryFn: () => pedir<TextosMemoria>(`${base(id)}/memoria`),
  refetchInterval: (q) => q.state.data?.revisando ? 3000 : false }) // mientras se revisa con IA, para ver cómo va
export const useAuditorias = (id: string) => useQuery({ queryKey: ['proyecto', id, 'auditorias'], queryFn: () => pedir<Auditoria[]>(`${base(id)}/auditorias`) })
export const useDocumentos = (id: string) => useQuery({ queryKey: ['proyecto', id, 'documentos'], queryFn: () => pedir<Documento[]>(`${base(id)}/documentos`) })
export const useEscena = (id: string) => useQuery({ queryKey: ['proyecto', id, 'red'], queryFn: () => pedir<Escena>(`${base(id)}/red`) })
export const useMediciones = (id: string) => useQuery({ queryKey: ['proyecto', id, 'mediciones'], queryFn: () => pedir<Mediciones>(`${base(id)}/mediciones`) })
export const useGeometriaBase = (id: string, documento: string | undefined) =>
  useQuery({
    queryKey: ['plano-base', id, documento],
    queryFn: () => pedir<GeometriaBase>(`${base(id)}/plano-base`),
    enabled: Boolean(documento),
    staleTime: Infinity,
  })

/**
 * Una acción que cambia datos. Al terminar se vuelven a pedir los datos del proyecto (o la lista completa, sin proyecto).
 * El error se queda en `error`: lo muestra el modal que la ha lanzado.
 */
/** Se refresca sola de vez en cuando: la consulta al BOE la hace el servidor por su cuenta. */
export const useNormativa = () => useQuery({ queryKey: ['normativa'], queryFn: () => pedir<Normativa>('/normativa'), refetchInterval: 10 * 60_000 })

export function useAccion<E, S = unknown>(accion: (e: E) => Promise<S>, opciones: { proyecto?: string; hecho?: string; fallo?: 'aviso'; normativa?: boolean } = {}) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: accion,
    onSuccess: async () => {
      if (opciones.hecho) avisar(opciones.hecho)
      await Promise.all([
        qc.invalidateQueries({ queryKey: ['proyectos'] }),
        opciones.normativa ? qc.invalidateQueries({ queryKey: ['proyecto'] }) : undefined,
        opciones.normativa || opciones.proyecto ? qc.invalidateQueries({ queryKey: ['normativa'] }) : undefined,
        opciones.proyecto ? qc.invalidateQueries({ queryKey: ['proyecto', opciones.proyecto] }) : undefined,
      ])
    },
    onError: (e) => {
      if (opciones.fallo === 'aviso') avisar(e.message, 'error')
    },
  })
}
