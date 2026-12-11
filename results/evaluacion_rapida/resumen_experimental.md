# Resultados experimentales de SecureMed

Medición iniciada el 2026-12-09T19:40:32.404360+00:00 en Windows-11-10.0.26300-SP0, con Python 3.13.0.
Lotes de 100, 1000 historiales sintéticos, semilla 42, 3 repeticiones de rendimiento y 15 desafíos por condición.

| Experimento | Mediciones individuales | Fallos registrados |
|---|---:|---:|
| Partición y cifrado | 6 | 0 |
| Anonimización | 21 | 0 |
| Reconstrucción | 18 | 0 |
| Integridad local | 36 | 0 |
| Integridad remota | 93 | 0 |
| Búsqueda híbrida | 60 | 0 |

## Indicadores del lote mayor

| Experimento | Condición | Indicador | Valor |
|---|---|---|---:|
| Partición y cifrado | AES-128-GCM | Mediana de ahorro | 31.34 % |
| Anonimización | k=2, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=5, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=10, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=25, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=5, t=1 · barrido de t | GCP | 0.2500 |
| Anonimización | k=5, t=0.2 · barrido de t | GCP | 0.2500 |
| Anonimización | k=5, t=0.05 · barrido de t | GCP | 0.7500 |
| Reconstrucción | Tp | Mediana de acceso | 1.721 ms |
| Reconstrucción | Ts | Mediana de acceso | 6.682 ms |
| Reconstrucción | T | Mediana de acceso | 174.324 ms |
| Reconstrucción | T | Mediana de ahorro | 24.38 % |
| Integridad local | SHA-256 con XOR | Mediana de cambios detectados | 10 |
| Integridad local | HMAC-SHA-256 | Mediana de cambios detectados | 10 |
| Integridad remota | 1 comprobados, 5 ausentes | Detección observada | 13.33% |
| Integridad remota | 5 comprobados, 5 ausentes | Detección observada | 26.67% |
| Integridad remota | 20 comprobados, 5 ausentes | Detección observada | 93.33% |
| Integridad remota | 1 comprobados, 21 ausentes | Detección observada | 26.67% |
| Integridad remota | 5 comprobados, 21 ausentes | Detección observada | 73.33% |
| Integridad remota | 20 comprobados, 21 ausentes | Detección observada | 93.33% |
| Búsqueda híbrida | TF-IDF | P@5 | 100.00% |
| Búsqueda híbrida | TF-IDF | P@10 | 100.00% |
| Búsqueda híbrida | HS-T | P@5 | 100.00% |
| Búsqueda híbrida | HS-T | P@10 | 100.00% |
| Búsqueda híbrida | BM25 | P@5 | 100.00% |
| Búsqueda híbrida | BM25 | P@10 | 100.00% |
| Búsqueda híbrida | HS-B | P@5 | 100.00% |
| Búsqueda híbrida | HS-B | P@10 | 100.00% |

## Interpretación

- Las figuras temporales muestran medianas y desviaciones estándar muestrales. La frecuencia experimental de pérdidas utiliza medias de resultados binarios y error estándar.
- La anonimización usa generalizaciones globales y diagnósticos categóricos para aproximar t-closeness.
- SHA-256 con XOR requiere referencias fiables. HMAC aporta autenticación con una clave compartida.
- La integridad remota usa RSA de 512 bits con finalidad didáctica. La probabilidad mide selección de bloques ausentes en el modelo simulado.
- La búsqueda usa relevancia objetiva sobre datos sintéticos. Los tokens deterministas y los tamaños de listas revelan patrones de consulta.

Los CSV de cada experimento contienen las mediciones y sus agregados. La configuración JSON incluye las versiones, el procesador y la memoria cuando están disponibles.
