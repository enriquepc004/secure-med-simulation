# SecureMed — Privacy Lab

Interfaz educativa para explorar la protección de historiales médicos en un
escenario de intercambio entre hospitales y un proveedor de nube. La simulación
presenta siete etapas inspiradas en Yang, Li y Niu (2015).

> **Estado actual:** esta entrega contiene la interfaz y la navegación. Los
> algoritmos criptográficos, la anonimización, la integridad y la búsqueda aún
> no están implementados. Los registros son ejemplos ficticios o marcadores;
> no se usan datos médicos reales ni se muestran resultados de seguridad.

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
criptográficas completadas. Los controles que dependen de lógica pendiente
aparecen deshabilitados.

## Estructura

- `app.py`: punto de entrada, estado de navegación y menú lateral.
- `views/`: bienvenida, misiones y componentes visuales compartidos.
- `.streamlit/config.toml`: tema claro base de Streamlit.
- `assets/styles.py`: estilos compartidos de la interfaz.
- `src/`: reservado para la futura lógica independiente de la interfaz.
- `tests/`: pruebas de navegación de la aplicación.
- `data/synthetic/`, `experiments/`, `results/`: espacios reservados para
  futuras fases del proyecto.

## Pruebas

```powershell
python -m pytest
```