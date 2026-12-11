# SecureMed — Privacy Lab

Interfaz educativa para explorar la protección de historiales médicos en un
escenario de intercambio entre hospitales y un proveedor de nube. La simulación
presenta siete etapas inspiradas en Yang, Li y Niu (2015).

> **Estado actual:** la misión 1 genera historiales sintéticos, la misión 2
> los divide en tres tablas y la misión 3 recupera los historiales según el
> perfil de acceso. La misión 4 comprueba una copia recibida y la misión 5
> ejecuta desafíos de integridad sobre bloques del proveedor simulado.
> La misión 6 busca historiales y compara cuatro modalidades de relevancia.
> La misión 7 ejecuta la evaluación y exporta sus resultados.

## Requisitos

- Python 3.10 o posterior.
- Dependencias indicadas en `requirements.txt`.

## Instalación y ejecución (Windows PowerShell)

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

La aplicación se abrirá en el navegador local. También puede iniciarse sin
activar el entorno con:

```powershell
.\.venv\Scripts\python.exe -m streamlit run app.py
```

## Navegación

Usa el menú lateral para acceder libremente a la introducción y a cualquiera de
las siete etapas. El progreso cuenta pantallas visitadas, no operaciones
criptográficas completadas. Los controles que requieren un lote o una
partición se habilitan cuando están disponibles.

## Estructura

- `app.py`: punto de entrada, estado de navegación y menú lateral.
- `views/`: bienvenida, misiones y componentes visuales compartidos.
- `.streamlit/config.toml`: tema claro base de Streamlit.
- `assets/styles.py`: estilos compartidos de la interfaz.
- `src/`: lógica de las misiones y ejecución de la evaluación experimental.
- `tests/`: pruebas de navegación, lógica de negocio e integración con Streamlit.
- `results/`: directorio de salida sugerido para mediciones, figuras y archivos ZIP.
- `data/synthetic/` y `experiments/`: carpetas para conjuntos y configuraciones auxiliares.

### Terminal y descargas

```powershell
.\.venv\Scripts\python.exe -m src.run_experiments --preset rapida --output results/evaluacion_rapida
.\.venv\Scripts\python.exe -m src.run_experiments --preset completa --output results/evaluacion_completa
.\.venv\Scripts\python.exe -m src.run_experiments --preset completa --experiments cifrado anonimizacion --output results/cifrado_y_anonimizacion
.\.venv\Scripts\python.exe -m src.run_experiments --config results/evaluacion_rapida/configuracion_experimental.json --output results/repeticion
```

`--config` admite el JSON exportado o un objeto de parámetros que
sobrescribe la configuración inicial. Si el directorio de salida
ya contiene archivos, se crea una subcarpeta con la fecha de ejecución.
El programa exporta las mediciones válidas incluso si hay fallos y
señala estos con un código de salida distinto de cero.

En Streamlit, **Resumen general** ofrece el ZIP, dos CSV, el JSON de
configuración y el resumen Markdown. En cada pestaña puedes seleccionar
y descargar un PNG. El ZIP y la ejecución por terminal organizan las
figuras y tablas en carpetas por experimento. Las exportaciones contienen
parámetros y métricas escalares.

## Pruebas

```powershell
python -m pytest
```
