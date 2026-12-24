import type { RouteObject } from 'react-router'
import { Marco } from './componentes/Marco'
import { ErrorRuta, NoEncontrada } from './componentes/ErrorRuta'
import { Cargando } from './componentes/ui'

/**
 * Carga por secciones: cada `lazy` es un archivo aparte que el navegador descarga al entrar en esa pantalla.
 * El motor 3D solo está en la sección 3D, y el editor de planos solo en la de planos.
 */
export const rutas: RouteObject[] = [
  {
    element: <Marco />,
    errorElement: <ErrorRuta />,
    hydrateFallbackElement: <Cargando />,
    children: [
      { index: true, lazy: () => import('./paginas/Proyectos') },
      { path: 'normativa', lazy: () => import('./paginas/Normativa') },
      {
        path: 'proyectos/:id',
        lazy: () => import('./paginas/proyecto/MarcoProyecto'),
        children: [
          {
            errorElement: <ErrorRuta />,
            children: [
              { index: true, lazy: () => import('./paginas/proyecto/Resumen') },
              { path: 'ficha', lazy: () => import('./paginas/proyecto/Ficha') },
              { path: 'normativa', lazy: () => import('./paginas/proyecto/Normas') },
              { path: 'visita', lazy: () => import('./paginas/proyecto/Visita') },
              { path: 'planos', lazy: () => import('./paginas/proyecto/Planos') },
              { path: '3d', lazy: () => import('./paginas/proyecto/Modelo3D') },
              { path: 'mediciones', lazy: () => import('./paginas/proyecto/Mediciones') },
              { path: 'lectura', lazy: () => import('./paginas/proyecto/Lectura') },
              { path: 'memoria', lazy: () => import('./paginas/proyecto/Memoria') },
              { path: 'auditoria', lazy: () => import('./paginas/proyecto/Auditoria') },
              { path: 'documentos', lazy: () => import('./paginas/proyecto/Documentos') },
            ],
          },
        ],
      },
      { path: '*', element: <NoEncontrada /> },
    ],
  },
]
