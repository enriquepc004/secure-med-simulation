# Resultados experimentales de SecureMed

Medición iniciada el 2026-12-09T19:42:45.367978+00:00 en Windows-11-10.0.26300-SP0, con Python 3.13.0.
Lotes de 100, 1000, 5000, 10000 historiales sintéticos, semilla 42, 5 repeticiones de rendimiento y 100 desafíos por condición.

| Experimento | Mediciones individuales | Fallos registrados |
|---|---:|---:|
| Partición y cifrado | 20 | 0 |
| Anonimización | 55 | 0 |
| Reconstrucción | 60 | 0 |
| Integridad local | 120 | 0 |
| Integridad remota | 1605 | 0 |
| Búsqueda híbrida | 100 | 0 |

## Indicadores del lote mayor

| Experimento | Condición | Indicador | Valor |
|---|---|---|---:|
| Partición y cifrado | AES-128-GCM | Mediana de ahorro | 36.77 % |
| Anonimización | k=2, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=5, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=10, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=25, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=50, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=100, t=0.2 · barrido de k | GCP | 0.2500 |
| Anonimización | k=5, t=1 · barrido de t | GCP | 0.0301 |
| Anonimización | k=5, t=0.5 · barrido de t | GCP | 0.0301 |
| Anonimización | k=5, t=0.2 · barrido de t | GCP | 0.2500 |
| Anonimización | k=5, t=0.1 · barrido de t | GCP | 0.2500 |
| Anonimización | k=5, t=0.05 · barrido de t | GCP | 0.2500 |
| Reconstrucción | Tp | Mediana de acceso | 17.682 ms |
| Reconstrucción | Ts | Mediana de acceso | 29.444 ms |
| Reconstrucción | T | Mediana de acceso | 440.704 ms |
| Reconstrucción | T | Mediana de ahorro | 32.75 % |
| Integridad local | SHA-256 con XOR | Mediana de cambios detectados | 100 |
| Integridad local | HMAC-SHA-256 | Mediana de cambios detectados | 100 |
| Integridad remota | 1 comprobados, 10 ausentes | Detección observada | 0.00% |
| Integridad remota | 5 comprobados, 10 ausentes | Detección observada | 7.00% |
| Integridad remota | 20 comprobados, 10 ausentes | Detección observada | 20.00% |
| Integridad remota | 50 comprobados, 10 ausentes | Detección observada | 36.00% |
| Integridad remota | 1 comprobados, 52 ausentes | Detección observada | 5.00% |
| Integridad remota | 5 comprobados, 52 ausentes | Detección observada | 22.00% |
| Integridad remota | 20 comprobados, 52 ausentes | Detección observada | 67.00% |
| Integridad remota | 50 comprobados, 52 ausentes | Detección observada | 94.00% |
| Integridad remota | 1 comprobados, 105 ausentes | Detección observada | 12.00% |
| Integridad remota | 5 comprobados, 105 ausentes | Detección observada | 46.00% |
| Integridad remota | 20 comprobados, 105 ausentes | Detección observada | 88.00% |
| Integridad remota | 50 comprobados, 105 ausentes | Detección observada | 100.00% |
| Integridad remota | 1 comprobados, 210 ausentes | Detección observada | 26.00% |
| Integridad remota | 5 comprobados, 210 ausentes | Detección observada | 62.00% |
| Integridad remota | 20 comprobados, 210 ausentes | Detección observada | 99.00% |
| Integridad remota | 50 comprobados, 210 ausentes | Detección observada | 100.00% |
| Búsqueda híbrida | TF-IDF | P@5 | 93.33% |
| Búsqueda híbrida | TF-IDF | P@10 | 96.67% |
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
