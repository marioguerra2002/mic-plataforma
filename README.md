# Plataforma MIC

Aplicación web para llevar un proyecto de ingeniería del despacho de principio a fin: visita, ficha maestra, planos, modelo 3D, mediciones, memoria, auditoría y documentos. Todo sale de los mismos datos: si cambia una medida en la ficha, cambian los planos, el 3D y la memoria.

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

Actualizar conserva los proyectos: los cambios de la base de datos se aplican solos al arrancar. Aun así, conviene hacer antes una copia de seguridad.

`docker compose down -v` **borra todos los proyectos**. La contraseña de `.env` se fija en el primer arranque: cambiarla después impide entrar en la base de datos.

## Abrirla desde el móvil

Todavía no hay usuarios ni contraseña de acceso. Por eso la web solo se abre desde el propio ordenador, salvo que lo cambies. Hazlo solo en una wifi de confianza: cualquiera conectado a ella podrá ver y modificar los proyectos.

1. En `.env`, quita la almohadilla de `# MIC_DIRECCION=0.0.0.0`.
2. Ejecuta `docker compose up -d`.
3. Busca la dirección del Mac en Ajustes del Sistema > Wi-Fi > Detalles. Será parecida a `192.168.1.40`.
4. Con el móvil en la misma wifi, abre `http://192.168.1.40:8080` con esa dirección.

Si no carga, comprueba que el cortafuegos del Mac permite conexiones a Docker y que no es una wifi de invitados. Si la abres con un nombre propio en lugar de la dirección, ponlo en `MIC_HOSTS`. Para volver a cerrarla, pon otra vez la almohadilla y repite el paso 2.

### En una visita

El móvil envía las medidas y las fotos al ordenador donde está la plataforma, así que los dos tienen que verse. Lo más sencillo es llevar el portátil y conectarlo a la wifi que comparte el móvil, y seguir los pasos de arriba con la dirección que tenga entonces.

Si la conexión se corta con la página ya abierta, puedes seguir apuntando: queda guardado en el móvil y se envía al recuperarla. Lo que no se puede es abrir la página sin conexión. Para eso habría que publicarla en internet. Como alternativa, «Imprimir hoja» saca la lista en papel.

## Copias de seguridad

Los datos están en dos sitios: la base de datos y la carpeta de archivos. Hay que copiar los dos a la vez.

```bash
COPIA=copia-$(date +%Y-%m-%d-%H%M)
mkdir "$COPIA"
docker compose exec -T bd pg_dump --clean --if-exists -U mic mic > "$COPIA/base-de-datos.sql"
docker compose cp api:/datos/archivos "$COPIA/archivos"
```

Cada copia va en una carpeta nueva, con su fecha. No reutilices una anterior: se mezclarían los archivos.

Para restaurar, con la plataforma arrancada (**sustituye lo que haya**):

```bash
COPIA=copia-2026-12-24-1030     # la carpeta que quieras recuperar
docker compose exec -T bd psql -U mic mic < "$COPIA/base-de-datos.sql"
docker compose cp "$COPIA/archivos/." api:/datos/archivos
docker compose exec -u root api chown -R mic /datos/archivos
```

Los archivos que se subieran después de la copia siguen en el disco, pero la web ya no los muestra.

## Qué hace y qué no

- **Ficha maestra:** cada dato guarda su valor, unidad, estado y fuente. Si dos fuentes se contradicen, queda anotado hasta que un técnico decide.
- **Visita:** la lista de lo que hay que medir, pensada para el móvil, con fotos como prueba de cada dato. Permite situar equipos y obstáculos, medir separaciones y apuntar datos que no estaban previstos.
- **Importar desde Excel:** se descarga una plantilla, se rellena con los datos del encargo, las medidas, los equipos y las separaciones, y se sube. Sirve para crear un proyecto o para completar uno que ya existe. En ese caso enseña antes qué cambia, y un valor que contradiga la ficha se registra como contradicción, sin sustituir el que había.
- **Planos:** se dibujan tubos, boquillas, válvulas y equipos sobre el recinto, con un DXF o DWG de fondo si se quiere. Se descargan en PDF a escala, DXF y DWG.
- **Modelo 3D:** se genera con los mismos datos. Se puede girar, medir y seleccionar elementos para cambiarlos. Se descarga en STEP y otros formatos.
- **Mediciones:** las cantidades de tubería, accesorios, boquillas y equipos salen del plano. Los precios los pone el técnico, con su origen. Se descargan en Excel.
- **Normativa:** cada proyecto tiene la suya en el menú «Normativa». El botón «Normativa BOE», siempre arriba, lleva a la vigilancia: consulta en el BOE las normas de la lista y avisa en los proyectos que las usan cuando cambian o dejan de estar vigentes. No modifica la matriz normativa.
- **Memoria y auditoría:** el Word sale de la plantilla y los datos; la auditoría compara con la ficha los documentos y el número de boquillas y transformadores del plano.
- **Revisión de la memoria con IA (desactivada):** señala contradicciones, explicaciones incompletas, frases confusas y texto que no encaja, para aceptar o descartar cada propuesta.

Límites actuales:

- **No comprueba el cálculo hidráulico.** Muestra los datos introducidos, sin decir si la red funciona.
- Los documentos salen como borrador hasta que la ficha está aprobada y sin asuntos críticos. La aprobación pide un nombre, pero sin usuarios no se comprueba quién es.
- Los accesorios (codos, tes y reducciones) se deducen de la geometría del trazado. Son una propuesta que confirma el técnico, y se pueden cambiar en cada punto.
- La lista de la visita sale del manual, no de una hoja de visita real. Está en `backend/app/servicios/visita.py`.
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
- **IA:** desactivada mientras no se configure. Ver «Lectura de planos con IA», «Revisión de la memoria con IA» y «Confianza de la IA».

## Vigilancia de la normativa

Cada 7 días, el servidor consulta las normas vigiladas en la [API de datos abiertos del BOE](https://www.boe.es/datosabiertos/api/api.php), que es pública y no necesita clave. Si el ordenador estaba apagado cuando tocaba, la consulta se hace al arrancar la plataforma. El plazo se cambia con `MIC_NORMATIVA_DIAS`, en `.env`; con 0 solo se consulta a mano.

El aviso aparece cuando una norma se modifica después de la fecha de consulta anotada en el proyecto. El técnico la revisa, decide si le afecta y anota la nueva fecha. Una norma que ya no está vigente avisa siempre, salvo que esté marcada como «No aplica».

La lista de partida (RIPCI, seguridad contra incendios en establecimientos industriales, alta tensión y Código Técnico) es provisional y se cambia en la propia web. No cubre las normas UNE y NFPA ni el Boletín Oficial de Canarias, y no busca normas nuevas que no estén en la lista.

## Lectura de planos con IA

El recorrido está preparado: se elige un plano (DXF, DWG, PDF o imagen), la API de Claude propone recinto, equipos, puntos y tubos, un técnico lo revisa y lo aprobado pasa a la ficha, al plano y al 3D. Las alturas y diámetros que el plano no indica quedan en blanco y hay que completarlos.

**Está desactivada y sin probar con planos reales**, porque necesita una clave de pago por uso de la [API de Claude](https://platform.claude.com). Las pruebas usan respuestas simuladas: comprueban el recorrido, no lo bien que lee. Para activarla, pon la clave en `MIC_CLAVE_IA`, en `.env`, y ejecuta `docker compose up -d`.

Cada plano que se lee se envía a Anthropic, y el modelo elegido (`claude-opus-5-6`) exige que lo conserven 30 días. Conviene que el despacho lo autorice antes. El código está en `backend/app/servicios/lectura.py`.

## Revisión de la memoria con IA

El botón «Revisar con IA» de la pantalla Memoria envía los textos y los datos de la ficha a la IA configurada y guarda lo que señala. No cambia nada: cada propuesta se acepta o se descarta. Si una corrección toca una cantidad, una norma o un dato de la ficha, la plataforma no deja aplicarla y hay que hacerla a mano. Lo que quede sin resolver sale en la auditoría como aviso.

La revisión sigue en marcha aunque se salga de la pantalla. Si se reinicia la plataforma, hay que volver a pedirla.

**Está desactivada hasta que se configure.** Hay dos formas de activarla, en `.env`:

- **Modelo local con [Ollama](https://ollama.com):** el texto no sale del ordenador. Hay que:
  1. Instalar Ollama 0.34.1 o posterior fuera de Docker y tenerlo abierto. El modelo ocupa unos 16 GB de memoria mientras trabaja: se probó en un Mac de 24 GB.
  2. Descargar el modelo con `ollama pull gemma4:26b`.
  3. Poner `MIC_IA_LOCAL_MODELO=gemma4:26b` en `.env` y ejecutar `docker compose up -d`. Si hay modelo local, se usa ese aunque también haya clave.

- **API de Claude:** con `MIC_CLAVE_IA`, la misma clave que la lectura de planos. Los textos enviados también se conservan 30 días. El titular, el emplazamiento y el técnico de la ficha no se envían, pero sí los nombres que alguien haya escrito a mano en el texto. El código está en `backend/app/servicios/revision.py`.

### Qué se puede esperar del modelo local

`gemma4:26b` se probó en un Mac con memorias ficticias, primero suelto y después dentro de la web. En total encontró 161 de 186 errores (87 %), y 13 de sus 179 avisos eran falsos. **Falta probarlo con un proyecto real.** Donde más falla es en ver que una decisión no está justificada y en los avisos de «No encaja con el proyecto»: esos dos tipos siempre piden revisión manual.

- Tarda unos 4 segundos por frase. Con más de 25 frases, la memoria se lee por partes: no se comparan las frases de una parte con las de otra. En la prueba, con 41 frases, tardó unos 2 minutos y medio y se le escapó la contradicción repartida entre dos partes.
- Con otro modelo funciona, pero no se sabe cuánto acierta, así que hay que comprobar a mano todos los avisos.
- Las instrucciones, los ajustes y el acierto medido están en `backend/app/servicios/revision_local.py`. Si se cambian las instrucciones o el modelo, hay que repetir la prueba.

## Confianza de la IA

Cada cosa que propone la IA lleva una confianza de 0 a 100. Con la API de Claude la da la propia IA. Con el modelo local se calcula con lo que acertó en las pruebas en cada tipo de aviso, y baja si el modelo dudaba al elegir el tipo: la que declara él no sirve, porque casi siempre es 100. Por debajo de `MIC_CONFIANZA_MINIMA` (80 si no se cambia), la web avisa y no deja usarlo hasta que alguien marca que lo ha comprobado. Se comprueban siempre, diga lo que diga la IA:

- **En un plano:** las medidas del recinto y los transformadores, bombas y depósitos.
- **En la memoria:** las frases que citan un dato crítico de la ficha.

Claude también indica lo seguro que está de no haberse dejado nada. Con el modelo local, la web recuerda siempre que en las pruebas se dejó 1 o 2 errores de cada 10. La confianza mide si el aviso es real, no si la corrección es buena, y puede fallar: sirve para ordenar la revisión, no para saltársela.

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
