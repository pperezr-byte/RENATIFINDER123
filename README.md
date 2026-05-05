# Biblioteca de citaciones basada en RENATI

Aplicacion web en **Python + Streamlit** para:

- guardar trabajos en una biblioteca local
- ver metadatos por separado
- generar citas en **APA 7**, **Vancouver** y **BibTeX**
- exportar la biblioteca a **CSV**
- sincronizar automaticamente con **Google Sheets**
- descubrir trabajos nuevos desde colecciones de **RENATI**
- dejar la estructura lista para conectar la metadata automatica de **RENATI**

## Ejecutar

1. Crear entorno virtual:

```powershell
python -m venv .venv
```

2. Activarlo:

```powershell
.venv\Scripts\Activate.ps1
```

3. Instalar dependencias:

```powershell
pip install -r requirements.txt
```

4. Instalar el navegador de Playwright:

```powershell
playwright install chromium
```

Si `playwright` no se reconoce, usa:

```powershell
python -m playwright install chromium
```

5. Lanzar la app:

```powershell
streamlit run app.py
```

## Que ya puedes hacer

- cargar trabajos manualmente
- importar desde RENATI cuando la captura automatica responda
- preparar una sesion de navegador real para superar verificaciones humanas
- importar desde RENATI con navegador reutilizando esa sesion
- guardar varios trabajos en tabla
- editar o eliminar registros
- reflejar la biblioteca en Google Sheets
- vigilar colecciones de RENATI para detectar trabajos nuevos
- buscar trabajos dentro de RENATI por palabra clave y cargarlos en bloque
- separar:
  - titulo
  - autores
  - asesores
  - fecha
  - keywords
  - resumen en espanol
  - abstract en ingles
  - citas APA, Vancouver y BibTeX

## Archivos importantes

- `app.py`: interfaz principal
- `renati_client.py`: cliente de captura para RENATI
- `citation_formatter.py`: generacion de citas
- `data_store.py`: almacenamiento local de la biblioteca
- `google_sheets_store.py`: configuracion local de Google Sheets
- `google_sheets_sync.py`: sincronizacion con Google Sheets
- `renati_watch_store.py`: configuracion de colecciones RENATI a vigilar
- `renati_discovery.py`: descubrimiento de nuevos trabajos en colecciones RENATI
- `playwright_renati.py`: captura con navegador real y sesion guardada
- `sync_library_to_sheets.py`: sincronizacion manual/programable por terminal
- `refresh_and_sync.py`: refresca registros de RENATI y luego sincroniza la hoja
- `library_data.json`: base local creada por la app
- `library_export.csv`: exportacion de la biblioteca
- `renati_storage_state.json`: sesion guardada del navegador
- `google_sheets_config.json`: configuracion guardada de Google Sheets

## Configurar Google Sheets

La forma mas estable para este proyecto es usar una **cuenta de servicio**. En Google Cloud:

1. Crea un proyecto.
2. Activa la **Google Sheets API**.
3. Crea una **Service Account**.
4. Descarga el archivo JSON.
5. Comparte tu Google Sheet con el correo de esa cuenta de servicio como **Editor**.

Google recomienda crear las credenciales desde el panel de Google Cloud y usar la API oficial de Sheets para Python:
- [Create access credentials](https://developers.google.com/workspace/guides/create-credentials)
- [Python quickstart](https://developers.google.com/workspace/sheets/api/quickstart/python)

Luego, en la barra lateral de la app:

- activa `Sincronizacion automatica`
- pega el `Spreadsheet ID`
- define el nombre de la hoja, por ejemplo `RENATI`
- coloca la ruta del JSON, por ejemplo `service_account.json`

Cada vez que guardes, edites o elimines un trabajo, la hoja se actualizara automaticamente.

## Detectar trabajos nuevos de RENATI

En la barra lateral de la app hay una seccion `Vigilancia RENATI`.

Ahí puedes:

- activar `Descubrir trabajos nuevos`
- pegar una o varias URLs de colecciones de RENATI, una por linea
- pegar una o varias busquedas de RENATI, una por linea
- definir cuantas paginas revisar por coleccion

Ejemplo de URL de coleccion:

`https://renati.sunedu.gob.pe/handle/renati/1704357`

Ejemplo de busqueda:

`mercados virtuales`

Cuando ejecutes `refresh_and_sync.py`, el flujo sera:

1. revisar esas colecciones y/o busquedas
2. detectar nuevos trabajos
3. entrar al item de RENATI o su metadata
4. agregarlos a `library_data.json`
5. refrescar los trabajos ya conocidos
6. sincronizar todo a Google Sheets

## Busqueda masiva dentro de RENATI

En la pestaña `Busqueda masiva` puedes:

1. escribir una busqueda como `mercados virtuales`
2. definir cuantas paginas revisar
3. ver una vista previa de URLs detectadas
4. importar toda la metadata del lote a la biblioteca

Despues de importar, la app muestra una vista previa tabular del ultimo lote usando el mismo orden del CSV y de Google Sheets.

## Sincronizacion manual o programada

Tambien puedes lanzar la sincronizacion por terminal:

```powershell
python sync_library_to_sheets.py
```

Y si quieres que ademas revise de nuevo RENATI y actualice la biblioteca antes de mandar la hoja:

```powershell
python refresh_and_sync.py
```

Eso te deja el proyecto listo para programarlo con el **Programador de tareas de Windows** si luego quieres una sincronizacion periodica.

## Programarlo con un .bat

Tambien puedes usar el archivo:

`run_refresh_and_sync.bat`

Ese `.bat`:

- activa el entorno virtual
- ejecuta `refresh_and_sync.py`

En el **Programador de tareas de Windows** puedes crear una tarea y en `Programa o script` seleccionar directamente:

`C:\Users\xris\Documents\Codex\2026-04-21-se-puede-crear-una-herramienta-de\run_refresh_and_sync.bat`

## Siguiente paso recomendado

La base ya incluye un flujo inicial con Playwright para abrir un navegador real, guardar sesion y reutilizarla en importaciones posteriores. El siguiente ajuste sera endurecer la extraccion de metadatos segun el HTML real que devuelva RENATI en tu entorno.
