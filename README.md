# Plataforma MIC

Aplicación web para llevar un proyecto de ingeniería del despacho de principio a fin: ficha maestra, planos, modelo 3D, memoria, auditoría y documentos. Todo sale de los mismos datos: si cambia una medida en la ficha, cambian los planos, el 3D y la memoria.

## Arrancar

Solo hace falta [Docker Desktop](https://www.docker.com/products/docker-desktop/) abierto.

```bash
git clone https://github.com/marioguerra2002/mic-plataforma.git
cd mic-plataforma
cp .env.ejemplo .env        # abre .env y cambia la contraseña antes de seguir
docker compose up -d --build
```

La primera vez descarga y prepara todo, así que tarda. Después abre <http://localhost:8080>. Para probar sin datos reales, pulsa «Abrir proyecto de ejemplo» en la pantalla inicial.

| Para… | Orden |
|---|---|
| Parar, sin perder datos | `docker compose down` |
| Volver a arrancar | `docker compose up -d` |
| Actualizar a la última versión | `git pull && docker compose up -d --build` |
| Ver qué ha fallado | `docker compose logs --tail 100` |

`docker compose down -v` **borra todos los proyectos**. La contraseña de `.env` se fija en el primer arranque: cambiarla después impide entrar en la base de datos.

## Abrirla desde el móvil

Todavía no hay usuarios ni contraseña de acceso. Por eso la web solo se abre desde el propio ordenador, salvo que lo cambies. Hazlo solo en una wifi de confianza: cualquiera conectado a ella podrá ver y modificar los proyectos.

1. En `.env`, quita la almohadilla de `# MIC_DIRECCION=0.0.0.0`.
2. Ejecuta `docker compose up -d`.
3. Busca la dirección del Mac en Ajustes del Sistema > Wi-Fi > Detalles. Será parecida a `192.168.1.40`.
4. Con el móvil en la misma wifi, abre `http://192.168.1.40:8080` con esa dirección.

Si no carga, comprueba que el cortafuegos del Mac permite conexiones a Docker y que no es una wifi de invitados. Para volver a cerrarla, pon otra vez la almohadilla y repite el paso 2.

## Copias de seguridad

Los datos están en dos sitios: la base de datos y la carpeta de archivos. Hay que copiar los dos a la vez.

```bash
mkdir copia
docker compose exec -T bd pg_dump --clean --if-exists -U mic mic > copia/base-de-datos.sql
docker compose cp api:/datos/archivos copia/archivos
```

Para restaurar, con la plataforma arrancada (**sustituye lo que haya**):

```bash
docker compose exec -T bd psql -U mic mic < copia/base-de-datos.sql
docker compose cp copia/archivos/. api:/datos/archivos
docker compose exec -u root api chown -R mic /datos/archivos
```

## Qué hace y qué no

- **Ficha maestra:** cada dato guarda su valor, unidad, estado y fuente. Si dos fuentes se contradicen, queda anotado hasta que un técnico decide.
- **Planos:** se dibujan tubos, boquillas, válvulas y equipos sobre el recinto, con un DXF o DWG de fondo si se quiere. Se descargan en PDF a escala, DXF y DWG.
- **Modelo 3D:** se genera con los mismos datos. Se puede girar, medir y seleccionar elementos para cambiarlos. Se descarga en STEP y otros formatos.
- **Memoria y auditoría:** el Word sale de la plantilla y los datos; la auditoría compara los documentos con la ficha.

Límites actuales:

- **No comprueba el cálculo hidráulico.** Muestra los datos introducidos, sin decir si la red funciona.
- Los documentos salen como borrador hasta que la ficha está aprobada y sin asuntos críticos. La aprobación pide un nombre, pero sin usuarios no se comprueba quién es.
- Las reglas, los campos críticos y la plantilla son provisionales, pendientes de que los confirme el ingeniero.
- Los DWG se han comprobado con dos programas libres, no con AutoCAD. Si alguno diera problemas, el DXF contiene el mismo plano.
- En el 3D los tubos son macizos: sirve para ver recorridos y espacio, no para fabricar.

## Cómo está hecho

| Carpeta | Contenedor | Qué es |
|---|---|---|
| `frontend/` | `web` | React y TypeScript, servidos con nginx. Es lo único visible desde fuera de Docker |
| `backend/` | `api` | Python con FastAPI: datos, reglas, documentos, planos y 3D |
| `conversor/` | `conversor` | Servicio pequeño en .NET que convierte entre DWG y DXF |
| | `bd` | PostgreSQL 17 |

- **Carga por secciones:** cada pantalla se descarga al entrar en ella (`frontend/src/rutas.tsx`). El visor 3D, lo más pesado, solo al abrir el modelo.
- **Trazado:** el plano y el 3D editan la misma red (`frontend/src/red/almacen.ts`). El backend la guarda y genera los archivos en `backend/app/servicios/`.
- **Reglas:** `backend/app/motor/` contiene los programas de las skills de Claude, y `reglas_mic.json` los campos, estados y criterios. Son una copia: un cambio en las reglas hay que hacerlo también en las skills. `ficha.py` tiene aquí un pequeño añadido.
- **Base de datos:** los cambios de estructura van en `backend/migraciones/` y se aplican al arrancar.
- **IA:** no hay ninguna conectada. La ficha ya admite importar un JSON de datos, que es por donde entraría.

## Programar

Hacen falta Node 22 y Python 3.12. La base de datos y el conversor siguen en Docker:

```bash
docker compose -f docker-compose.yml -f docker-compose.desarrollo.yml up -d bd conversor

cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
export MIC_BASE_DATOS=postgresql+psycopg://mic:TU_CLAVE@localhost:5432/mic
export MIC_CONVERSOR_URL=http://localhost:8085 MIC_CARPETA_ARCHIVOS=./datos
alembic upgrade head && uvicorn app.principal:app --reload

cd frontend                 # en otra terminal
npm ci && npm run dev       # http://localhost:5173
```

Pruebas: `pytest` en `backend/` y `npm test` en `frontend/`.

## Licencias

Los componentes principales permiten uso comercial. La mayoría son MIT, BSD o Apache, incluido el conversor de DWG, [ACadSharp](https://github.com/DomCR/ACadSharp) (MIT). Tienen condiciones propias OpenCASCADE, el motor de sólidos 3D (LGPL 2.1 con excepción), psycopg (LGPL 3) y la tipografía IBM Plex (OFL). Conviene revisar la lista completa antes de vender el producto.

Se descartaron ODA File Converter, cuya versión gratuita no permite uso comercial, y LibreDWG, que es GPL y escribe un DWG antiguo.
