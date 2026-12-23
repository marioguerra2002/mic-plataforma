import { useEffect } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { pedir } from '../api/cliente'
import { useAccion, useEscena } from '../api/consultas'
import type { Escena } from '../api/tipos'
import { cargar, guardada, useRed } from './almacen'

/** Carga la red del proyecto en el editor y devuelve lo que viene del servidor (recinto, medidas, fondo) y cómo guardar. */
export function useEditorRed(id: string) {
  const escena = useEscena(id)
  const qc = useQueryClient()
  const lista = useRed((s) => s.proyecto === id)
  useEffect(() => {
    if (escena.data) cargar(id, escena.data)
  }, [id, escena.data])

  const guardar = useAccion(async () => {
    const { red, version } = useRed.getState()
    const r = await pedir<Escena>(`/proyectos/${id}/red`, {
      metodo: 'PUT',
      cuerpo: {
        version,
        nodos: red.nodos.map(({ id, etiqueta, tipo, x, y, z, giro, inclinacion, descripcion, accesorio }) => ({ id, etiqueta, tipo, x, y, z, giro, inclinacion, descripcion, accesorio })),
        tramos: red.tramos.map(({ id, etiqueta, desde, hasta, dn, material }) => ({ id, etiqueta, desde, hasta, dn, material })),
        // Las medidas de los transformadores no se envían: pertenecen a la ficha.
        equipos: red.equipos.map(({ id, etiqueta, tipo, referencia, x, y, z, giro, largo, ancho, alto, descripcion }) => ({
          id, etiqueta, tipo, referencia, x, y, z, giro, descripcion, ...(tipo === 'transformador' ? {} : { largo, ancho, alto }),
        })),
      },
    })
    guardada(r.version, red)
    qc.setQueryData(['proyecto', id, 'red'], r)
    return r
  }, { proyecto: id, fallo: 'aviso' })

  return { escena, lista, guardar }
}
