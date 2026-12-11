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

## Misión 4 · Integridad local

En **Integridad local**, selecciona Tp, Ts o T y pulsa **Generar
referencias**. El propietario simulado prepara las referencias sobre la
vista legítima. El destinatario compara los resúmenes con los que obtiene
de su copia recibida. Puedes comprobar uno o varios cambios y restaurar
la copia explícitamente para repetir la demostración.

### Representación y mecanismos

- **SHA-256 con XOR** reproduce `rh = H(tid ⊕ A₁ ⊕ … ⊕ Aₙ)` de la
  sección 3.3.3 del artículo. Esa sección define H de forma genérica.
  La simulación usa SHA-256, codifica cada valor, incluido `record_id`,
  como un escalar JSON en UTF-8 y rellena con bytes cero a la derecha hasta
  la longitud máxima dentro del registro. Se calcula el XOR byte a byte
  y se aplica SHA-256 al resultado.
- **HMAC-SHA-256** es la mejora propuesta en la memoria. Autentica un JSON
  UTF-8 que contiene una etiqueta de versión, el identificador de la
  partición, la modalidad y la lista ordenada de campos. Cada campo
  incluye su nombre, tipo y valor, incluido `record_id`. La comparación
  de etiquetas usa una función de tiempo constante. El propietario y el
  destinatario comparten una clave aleatoria de 32 bytes, independiente de
  AES y de la semilla. La clave y las referencias se guardan del lado de
  los participantes simulados, fuera del objeto que representa al
  proveedor.

El hash necesita referencias fiables. XOR es conmutativo y pierde la
asociación entre cada valor y su campo. HMAC conserva esa asociación y
permite comprobar autenticidad frente a quien carece de la clave. Los
participantes que comparten la clave pueden generar etiquetas y una copia
idéntica de la misma publicación vuelve a verificar. La demostración no
implementa un protocolo de distribución de claves ni de frescura.

### Estado y mediciones

- Se reutiliza la reconstrucción autorizada y se comprueba que la vista
  coincide con el lote legítimo antes de crear sus referencias. Cada
  referencia se vincula a la ejecución de partición y a Tp, Ts o T. El
  identificador de registro enlaza la verificación aunque cambie el orden
  de las filas y solo se muestra como campo en T.
- `derived_results["local_integrity"]` conserva la copia legítima, la copia
  recibida, las referencias y los informes. Cambiar de modalidad, regenerar
  el lote o repetir la partición elimina la demostración anterior. Editar o
  restaurar la copia invalida los informes de esa copia, y las referencias
  quedan disponibles para verificarla otra vez.
- `perf_counter` mide la generación de resúmenes y la verificación del lote.
  La generación excluye la reconstrucción y la creación de la clave. La
  verificación incluye comprobar esquema, identificadores y referencias.
  El tamaño indicado cuenta los 32 bytes de cada resumen binario.

## Misión 5 · Integridad remota

Después de publicar las particiones, abre **Integridad remota** y
elige Tp, Ta o Te. La simulación reutiliza el CSV en memoria de la tabla
para esa ejecución. Divide el archivo byte a byte en bloques consecutivos,
con índices del 1 al total y con el último bloque de la longitud restante.
Para obtener el exponente `mᵢ`, antepone el byte `01` y convierte el bloque
a un entero en orden big endian. Esto preserva la longitud y los ceros
iniciales sin cambiar los bytes del archivo.

| Fase | Operación |
|---|---|
| Setup | Genera dos primos seguros distintos de 256 bits y su módulo RSA de 512 bits, independiente de RSA-OAEP. Eleva al cuadrado un elemento invertible y comprueba que el resultado tiene orden `((p−1)/2)((q−1)/2)`. |
| TagGen | Calcula `Dᵢ = g^mᵢ mod N` antes de simular daños. El propietario puede reducir el exponente módulo el orden de `g` para obtener la misma etiqueta con menos trabajo. |
| Challenge | El propietario elige una semilla nueva de 128 bits y un exponente privado `s`. Envía `c`, la semilla y `gˢ mod N`. Se descarta el caso en que `gˢ = 1`. |
| GenProof | El proveedor obtiene los índices `vᵢ` y calcula `R = (gˢ)^(Σ vᵢ mᵥᵢ) mod N` con los bloques almacenados. Si falta uno, devuelve una respuesta sin prueba. |
| CheckProof | El propietario vuelve a obtener los índices y calcula `P = ∏ Dᵥᵢ^vᵢ mod N` y `R′ = Pˢ mod N`. Acepta si la respuesta coincide. |

El muestreo adapta la función pseudoaleatoria del artículo a HMAC-SHA-256
con la semilla del desafío como clave pública de selección. Un
Fisher–Yates parcial y el rechazo de valores que sesgarían el módulo
producen índices distintos y sin sesgo de reducción. Ambos participantes
reproducen la misma selección a partir de la semilla y del total de
bloques. `p` y `q` se descartan tras generar las etiquetas. `s` se conserva
en el propietario durante la comprobación. La interfaz solo muestra los
índices, la respuesta y el valor esperado.

### Probabilidad de detección

Con `n` bloques, `d` eliminados y `c` comprobados, la probabilidad exacta
de seleccionar algún bloque eliminado es
`1 − C(n−d,c) / C(n,c)`. Se evalúa con el logaritmo del producto de
probabilidades de no selección. Si `d=0` o `c=0`, vale 0. Si
`c>n−d`, vale 1. Esta fórmula exacta complementa la cota inferior del
artículo `1 − ((n−d)/n)^c`. En el caso no trivial la interfaz muestra
también la cota superior corregida
`1 − ((n−c+1−d)/(n−c+1))^c`. A la expresión superior impresa en el PDF
le falta el complemento `1 −` para acotar la probabilidad de detección.

**Aplicar cambios** prepara una copia con los primeros `d` bloques
eliminados y la cantidad indicada de bloques siguientes alterados. Una
comprobación puede pasar si omite los bloques eliminados. La serie
ejecuta desafíos reales e independientes para el tamaño elegido, su
mitad y su doble ajustados al rango válido. La gráfica compara las
pérdidas detectadas con la probabilidad exacta. Los rechazos por
alteraciones se contabilizan aparte de esa frecuencia.

### Alcance y medición

El módulo de 512 bits es didáctico. La identidad algebraica verifica
la igualdad esperada bajo el modelo de la demostración. Las etiquetas
públicas son deterministas, la exponenciación solo distingue exponentes
módulo el orden del grupo y la suma ponderada comprime varios bloques
en un único exponente. Estas propiedades limitan lo que puede inferirse
frente a un proveedor malicioso. La aceptación de una muestra indica
que la prueba coincidió para ese desafío. La restauración usa una copia
legítima reservada a la simulación. El verificador usa las etiquetas.

Los tiempos de Setup y TagGen se separan de los de Challenge, GenProof
y CheckProof. La comunicación cuenta el tamaño de los mensajes JSON
compactos del desafío y la respuesta, con valores grandes en hexadecimal.
El tamaño de las etiquetas se calcula a 64 bytes binarios por etiqueta.
La comparación con el archivo completo es de volumen. El experimento del
artículo usó un archivo de 17,1 GB y varió el tamaño de bloque. La
simulación mide cómputo y serialización en memoria sobre CSV sintéticos.
Los resultados se conservan en
`derived_results["remote_integrity"]`. Cambiar la tabla, el tamaño de
bloque, el lote o la partición elimina la configuración previa.
Preparar de nuevo genera parámetros, etiquetas y almacenamiento nuevos.

## Misión 6 · Búsqueda híbrida

Publica la partición y abre **Búsqueda híbrida**. El **Propietario ·
Evaluación** prepara los índices y puede ejecutar las tres consultas de
referencia. Escoge **Médico autorizado** para ejecutar HS-T o HS-B,
comparar el puesto de cada historial y solicitar la recuperación de uno
de los resultados visibles. El investigador clínico consulta MI. El
epidemiológico consulta MI y puede ver los QID publicados en Ta. El
destinatario no autorizado carece de acceso a los índices.

### Normalización e índices

La indexación y las consultas aplican `casefold`, descomposición NFKD
y eliminación de las marcas combinantes. La puntuación separa palabras.
Los correos y los compuestos alfanuméricos como identificadores y
teléfonos se conservan como un solo término. Los códigos postales
mantienen sus ceros iniciales. La frecuencia de cada término se conserva
en los documentos. Las consultas deduplican sus términos después de
normalizarlos y las listas protegidas incluyen cada historial una sola vez
por término.

El índice de **Tp** guarda un diccionario invertido de términos de los
cuatro campos MI, con frecuencias por `record_id` y longitudes de
documento. El propietario conserva un índice separado con los 12
atributos originales para TF-IDF y BM25 de referencia. El proveedor
simulado recibe las listas protegidas de EID y QID, accesibles por token
HMAC-SHA-256. Cada lista de `record_id` se cifra con AES-128-GCM y usa
como AAD el identificador de los índices y el token. Las dos claves son
aleatorias e independientes de las de partición e integridad local. Los
nonces de las listas usan un contador por clave. El destinatario médico
calcula tokens y abre las listas solicitadas. Una consulta híbrida usa
Tp y las listas cifradas. La recuperación de un historial se hace aparte
y autentica y descifra las ocho celdas de Te del registro seleccionado.

La simulación separa el índice de referencia del estado del proveedor y
los resultados se relacionan por `record_id` interno. El CSV de búsqueda
contiene únicamente la proyección y el número de resultados visibles
para el perfil. El acceso del médico a las listas protegidas y su
solicitud de reconstrucción se validan en la lógica de negocio.

### Relevancia, combinación y evaluación

Sea `N` el número de documentos, `df` los que contienen el término, `f`
su frecuencia en el documento, `L` la longitud del documento y `L̄`
la longitud media. Las puntuaciones suman las contribuciones de los
términos distintos de la consulta.

- **TF-IDF** suma `f × (1 + ln((N+1)/(df+1)))` con IDF suavizado y
  frecuencia sin normalización por longitud.
- **BM25** suma `ln(1 + (N−df+0,5)/(df+0,5)) × f × (k1+1) /
  (f + k1 × (1−b+bL/L̄))`. Con `k1=1,5`, la contribución se satura
  al aumentar la frecuencia. `b=0,75` controla la normalización por
  longitud. El `k` de anonimización se configura en otra etapa.
- **HS-T y HS-B** usan TF-IDF y BM25 sobre Tp, respectivamente. Para cada
  resultado de Tp se multiplica su puntuación por `max(1,k)`, donde
  `k` es el número de listas protegidas distintas en las que aparece.
  Los empates se resuelven por `record_id` ascendente. Las coincidencias
  exclusivamente protegidas se contabilizan en su fase y quedan fuera
  de la lista final, según el algoritmo del artículo.

En cada lote se seleccionan consultas sobre diagnóstico, diagnóstico
y localidad, y diagnóstico con localidad y sexo. La relevancia se etiqueta
por igualdad con esos criterios en el lote legítimo durante la evaluación.
El artículo usa valoración humana. P@5 y P@10 dividen por 5 y 10 incluso
cuando hay menos resultados. Las cuatro modalidades usan las mismas
consultas. `perf_counter` mide por separado la construcción, búsqueda,
consulta protegida y combinación. Los tamaños corresponden a los
índices serializados en JSON compacto, con tokens hexadecimales y
listas cifradas en Base64.

### Estado y límites

Los índices y las mediciones se guardan en
`derived_results["hybrid_search"]`. Se invalidan al regenerar el lote,
particionar de nuevo, cambiar la versión de normalización o volver a
preparar el material criptográfico. Al cambiar de perfil se retiran la
consulta, el resultado y la recuperación anterior.

El índice HMAC con listas autenticadas es una aproximación didáctica
al esquema que cita la sección 3.3.4 del artículo. La igualdad de tokens
revela consultas repetidas y vincula una consulta con la misma entrada.
El proveedor puede observar qué listas se consultan juntas y sus
longitudes cifradas, que dan información sobre frecuencias. El
contenido de las listas queda cifrado. La normalización y el ranking
de Tp se ejecutan localmente sobre el índice médico disponible para el
destinatario. En un servicio remoto, enviar también los términos en
claro expondría su contenido. Los participantes y permisos de esta
misión se simulan dentro de Streamlit.

## Misión 7 · Resultados experimentales

Abre **Resultados**, selecciona una configuración y marca qué experimentos
quieres ejecutar. Pulsa **Ejecutar evaluación** para generar un lote
independiente de las demostraciones. Puedes consultar en otro bloque los
tiempos individuales de las misiones del lote activo.

| Configuración | Tamaños del lote | Repeticiones de rendimiento | Desafíos remotos por condición |
|---|---|---:|---:|
| Rápida | 100 y 1.000 | 3 | 15 |
| Completa | 100, 1.000, 5.000 y 10.000 | 5 | 100 |

Ambas usan semilla 42, `k=5` y `t=0,20` de referencia. La configuración
completa explora `k` en 2, 5, 10, 25, 50 y 100, y `t` en 1,00, 0,50,
0,20, 0,10 y 0,05. La integridad remota prueba el 1, 5, 10 y 20 % de
eliminación y cinco fases del protocolo con desafíos de 1, 5, 20 y 50
bloques como configuración inicial. Los tamaños que superan el número
de bloques se ajustan al total y se deduplican. Los porcentajes se
redondean al número de bloques más cercano y se registra el porcentaje
efectivo.

### Metodología

- Los experimentos de cifrado, reconstrucción e integridad local usan
  todos los tamaños. Los barridos de `k` y `t`, la integridad remota y la
  búsqueda usan el lote mayor. Los barridos varían uno de los umbrales
  y mantienen fijo el otro.
- Cada condición tiene una ejecución de calentamiento. Las filas de
  rendimiento corresponden a ejecuciones posteriores. Los fallos del
  calentamiento se identifican con repetición 0. Se registran media,
  mediana, desviación estándar muestral, mínimo y máximo. Para una sola
  muestra la dispersión se muestra como cero. Las figuras usan la mediana
  de los tiempos y la media para frecuencias. Las barras de error de
  frecuencias remotas indican error estándar.
- La generación sintética mantiene los datos de entrada fijos para cada
  tamaño. El cifrado y la construcción de índices se ejecutan nuevamente
  con claves aleatorias. Se reutiliza una partición como entrada de
  las reconstrucciones, la integridad local y la preparación remota.
  Los desafíos siguen generándose con aleatoriedad criptográfica.
- El cifrado alterna el orden completo y selectivo y mide la misma
  operación celda a celda. La preparación de claves se sitúa antes del
  intervalo medido. El volumen de entrada corresponde a la codificación
  JSON de los valores y el de salida al Base64 de las celdas cifradas.
  En reconstrucción se preparan los textos del descifrado de referencia
  antes de medir esa fase. La comprobación de igualdad se mide por separado.
- La integridad local cambia el diagnóstico de aproximadamente el 1 %
  de los historiales, con un mínimo de uno. Ambos mecanismos verifican
  las mismas filas. Se alterna el orden de mecanismos y de comprobaciones
  intactas o modificadas. El resultado mide detección en ese escenario.
  La autenticación de HMAC requiere la clave compartida.
- En integridad remota se repiten la preparación y la generación de
  etiquetas antes de la serie. La serie usa la última preparación válida
  y un desafío nuevo para cada repetición. Las estadísticas conservan
  tiempos globales y tiempos separados por desenlace: aceptado, bloque
  ausente o prueba incorrecta. La probabilidad exacta corresponde a la
  selección de bloques ausentes. Los bytes son tamaños de mensajes
  serializados en memoria. El RSA de 512 bits es didáctico.
- En búsqueda, cada repetición reconstruye los índices y usa las mismas
  consultas y criterios de relevancia en las cuatro modalidades. Se alterna
  cuál se mide primero dentro de cada par. Las figuras comparativas
  resumen las tres consultas, y los CSV conservan las métricas por consulta
  y la media de cada repetición. Los costes conjuntos de Tp y del índice
  protegido se obtienen sumando los costes medidos de ambos índices.

La sección 4 del artículo evalúa un conjunto clínico y recoge juicios
humanos de relevancia. Aquí se usan datos sintéticos, criterios objetivos
de relevancia y tiempos de cómputo local. La generalización global, el
índice de tokens HMAC y las listas AES-GCM son las adaptaciones
documentadas en las misiones anteriores. Los tiempos dependen del
equipo, las bibliotecas y el tamaño de las muestras.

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
