# SecureMed — Privacy Lab

Interfaz educativa para explorar la protección de historiales médicos en un
escenario de intercambio entre hospitales y un proveedor de nube. La simulación
presenta siete etapas inspiradas en Yang, Li y Niu (2015).

> **Estado actual:** la misión 1 genera historiales sintéticos, la misión 2
> los divide en tres tablas y la misión 3 recupera los historiales según el
> perfil de acceso. Las tres misiones permiten descargar sus resultados.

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
- `src/`: generación de datos, cifrado, anonimización, partición y reconstrucción.
- `tests/`: pruebas de navegación, lógica de negocio e integración con Streamlit.
- `data/synthetic/`, `experiments/`, `results/`: espacios reservados para
  futuras fases del proyecto.

## Misión 1 · Historiales sintéticos

En **Historiales médicos**, indica el número de registros (1–10.000) y la
semilla (0–4.294.967.295). Pulsa **Generar historiales de ejemplo** para ver
hasta diez filas y **Descargar CSV** para obtener el lote completo.

- `src/dataset.py` define los tipos en `MedicalRecord` y la clasificación en
  `ATTRIBUTE_GROUPS`. La edad es un entero y los demás campos son texto.
  Los códigos postales se escriben en el CSV con sus ceros iniciales.
- Cada lote se reproduce con el mismo tamaño, semilla y versión de Faker.
  Los identificadores técnicos incorporan la semilla y la posición para
  conservar el mismo identificador al reproducir un registro.
- Los lotes usan ciudades y códigos postales inventados, contactos ficticios
  y un catálogo de perfiles clínicos de demostración. `reference_records()`
  devuelve por separado los cuatro registros de la tabla 3 de la memoria con
  campos sintéticos adicionales para completar el esquema.
- Las misiones pueden leer el lote activo en
  `st.session_state["medical_dataset"]["records"]` y guardar sus resultados
  bajo `st.session_state["medical_dataset"]["derived_results"]`. Generar otro
  lote sustituye ese estado y vacía sus resultados derivados.

## Misión 2 · Partición vertical

Genera un lote en **Historiales médicos**, abre **Partición vertical**, ajusta
`k` (de 1 al tamaño del lote) y `t` (de 0 a 1) y pulsa **Ejecutar partición**.
La pantalla muestra los QID originales, una muestra de Tp, Ta y Te, las
métricas de privacidad y los tiempos medidos. Los CSV contienen el lote
completo. El tamaño mostrado es el del CSV descargable, en bytes.

### Jerarquías y métricas

| QID | Niveles, de menor a mayor generalización |
|---|---|
| Edad | Valor exacto → intervalo de 10 años → intervalo de 20 años → `*` |
| Sexo | Valor exacto → `*` |
| Ciudad y código postal | Ciudad y código completos → ciudad y prefijo postal de cuatro dígitos → ciudad y código suprimido → región y código suprimido → ambos suprimidos |

Las ciudades ficticias se agrupan en Interior simulado y Costa simulada.
Sevilla y Jerez, del caso de referencia, se agrupan en Andalucía. El prefijo
postal conserva la ciudad. Cuando se agrupa la ciudad por región, el
código postal se suprime para evitar conservar más detalle geográfico.

El algoritmo combina los niveles de esta tabla y ordena los candidatos por
GCP. Selecciona el primero que satisface ambos umbrales, con un orden
determinista en caso de empate. Las clases se forman con los cuatro QID
generalizados. Cada clase debe tener al menos `k` registros y su distancia
de variación total debe ser como máximo `t`.

`D(C, T) = ½ × Σ_d |p_C(d) − p_T(d)|`, donde las distribuciones son las
frecuencias relativas de cada diagnóstico en la clase y en el lote.
Se usa `diagnosis` directamente. El artículo obtiene las categorías mediante
agrupamiento semántico de los textos clínicos y aplica TD_Approx. Aquí se
explora un conjunto finito de generalizaciones globales.

`GCP = Σ_i Σ_q NCP(i, q) / (n × 4)`, donde `NCP` es la penalización de un
QID en una fila. Los cuatro QID tienen el mismo peso. Un valor exacto
cuesta 0 y una supresión cuesta 1. Para una edad generalizada se divide el
ancho del intervalo, recortado al rango observado de edades, por el
ancho de ese rango. Si todas las edades son iguales, la penalización del
intervalo es 0. Para una categoría agrupada se usa `(m − 1) / max(D − 1, 1)`.
`m` es el número de valores originales distintos que representa la etiqueta
y `D` es el número de valores distintos del atributo en el lote. La media
por filas pondera cada clase por su tamaño. Se conserva la normalización
de 0 a 1 descrita en la memoria, con penalizaciones definidas para estas
jerarquías y dominios observados. El mínimo se limita a los candidatos
explorados. Para el caso de referencia, con `k=2` y `t=0`, se obtienen dos
clases de dos registros y se suprime el sexo, que es un QID adicional en
la simulación.

### Cifrado, estado y medición

- **Tp** contiene MI en claro, **Ta** contiene los QID generalizados y **Te**
  contiene EID y QID originales cifrados. Las tres tablas internas conservan
  `record_id` para enlazar filas aunque se reordenen. Las vistas y CSV lo
  omiten. Ese enlace permite correlacionar tablas y, en los lotes sintéticos,
  revela la semilla y la posición. Omitirlo reduce la exposición directa.
  El orden compartido o información auxiliar todavía pueden permitir
  vincular filas, y el MI en claro debe limitarse a datos ficticios.
- Cada ejecución genera una clave AES-128 nueva. Un contador de 96 bits por
  clave asigna un nonce distinto a cada celda. La celda se almacena como
  Base64 de `nonce || texto cifrado || etiqueta GCM`. El AAD vincula
  `record_id` y el nombre de columna. JSON conserva el tipo del valor
  original al descifrarlo. AES-GCM actualiza el AES-128/OFB que el artículo
  usó en sus experimentos, en línea con la memoria.
- En `medical_dataset["derived_results"]["partition"]`, el estado
  `cloud` guarda las tablas y la clave AES envuelta mediante RSA-OAEP con
  SHA-256. `recipient_key` contiene la clave privada RSA de 2048 bits
  del destinatario simulado. La clave AES en claro se usa temporalmente
  en memoria. Las descargas contienen solo columnas de la tabla. Generar
  otro lote elimina el estado anterior. Volver a ejecutar la partición
  vacía los resultados derivados antes de calcular y solo publica un
  resultado completo.
- `perf_counter` mide las fases de claves y envoltura, cifrado, anonimización,
  preparación de las tablas y serialización CSV. El tiempo total incluye
  la validación y la partición. El ensayo comparativo cifra los 12
  atributos informativos del mismo lote, celda por celda, con una clave
  nueva y las mismas primitivas que para los 8 atributos de Te. Su tiempo
  se mide por separado, sin incluir claves ni serialización. El ahorro es
  `100 × (1 − selectivo / completo)` y puede variar entre ejecuciones.

## Misión 3 · Reconstrucción

Después de publicar las particiones en la misión 2, abre **Reconstrucción**.
Selecciona un perfil y pulsa **Reconstruir vista**. Puedes cambiar la
modalidad para comprobar qué peticiones rechaza cada perfil.

| Perfil | Modalidad y origen de los datos |
|---|---|
| Investigador clínico | Tp. Proyección directa de MI desde la tabla en claro. |
| Investigador epidemiológico | Ts. Unión de Tp y Ta con QID generalizados y MI. Se vuelven a comprobar los umbrales de privacidad. |
| Médico autorizado | T. Descifrado de Te y unión con Tp. Se restauran los tipos y el orden del esquema original. |
| Destinatario no autorizado | Solicitud denegada. |

Con el perfil de médico, **Incorrecta (independiente)** genera otra clave
privada RSA y muestra el rechazo al intentar abrir la clave AES. Con la
clave correcta, AES-GCM verifica cada celda usando el identificador de
registro y la columna como AAD. Los perfiles son una demostración de
autorizaciones dentro de una única sesión de Streamlit.

- La unión se realiza por `record_id`. Antes de unir se comprueban el esquema,
  los identificadores, el conjunto de filas del lote y la pertenencia de
  cada fila a la misma ejecución. Los metadatos de procedencia se conservan
  en memoria al reordenar una tabla. Los CSV de la misión 2 los omiten junto
  con el identificador de enlace y no son entradas de la reconstrucción.
  Los CSV de Tp y Ts contienen solamente las columnas permitidas. La vista
  completa del médico contiene el esquema original.
- El lote original se consulta después de recuperar los datos, para
  verificar recuento, valores y tipos por identificador. En Ts, los MI se
  comparan con el lote y los QID con los valores que produjo la anonimización.
  Cualquier fallo impide publicar el resultado. La procedencia en memoria
  y esta verificación sirven a la demostración. La comprobación de
  integridad de las tablas en claro queda para las siguientes misiones.
- Los tiempos separan validación, combinación y descifrado. El ensayo de
  12 atributos prepara el texto cifrado a partir de los datos recuperados
  antes de medir. Los dos descifrados usan AES-GCM celda a celda. La
  comparación con el lote original y el ensayo de 12 atributos se miden
  por separado del total de reconstrucción.
- Los tiempos de la última ejecución correcta de cada modalidad se guardan
  en `derived_results["reconstruction_timings"]`. Cambiar de perfil,
  modalidad o clave retira la vista activa. Generar otro lote o volver a
  publicar las particiones elimina las vistas y tiempos de la ejecución
  anterior.

## Pruebas

```powershell
python -m pytest
```
