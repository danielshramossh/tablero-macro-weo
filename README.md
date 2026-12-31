# Tablero macroeconómico: Guatemala frente a otros países (WEO del FMI)

![Actualizar datos WEO](https://github.com/danielshramossh/tablero-macro-weo/actions/workflows/actualizar_datos.yml/badge.svg)

Tablero interactivo en Power BI que compara el desempeño macroeconómico de Guatemala con el de cualquier país del *World Economic Outlook* (WEO) del FMI y con el resto de Centroamérica. Los datos se descargan automáticamente de la API pública del FMI, se guardan en este repositorio y alimentan el modelo de Power BI.

Es un proyecto personal. Parte de un tablero en Excel que se mostró en el curso de Política Económica (Universidad Mariano Gálvez), reconstruido en Power BI y ampliado con comparación regional, indicadores adicionales, proyecciones diferenciadas y actualización automática.

- **Edición de datos:** WEO octubre 2026 (la fecha de la última verificación está en [`data/ultima_revision.txt`](data/ultima_revision.txt))
- **Informe publicado:** <!-- AJUSTAR: enlace al informe, si se puede compartir -->

## Vista previa

<!-- AJUSTAR: cambia los nombres por los de tus capturas en docs/ -->
![Guatemala vs país](docs/pagina_1.png)
![Centroamérica](docs/pagina_2.png)

## ¿Qué permite responder?

- ¿Crece Guatemala más o menos que otro país? ¿Y desde cuándo?
- ¿Cómo se compara su inflación con la meta del Banco de Guatemala (4 % ± 1 punto porcentual)?
- ¿Qué tan endeudado está el gobierno, medido como porcentaje del PIB?
- ¿Dónde se ubica Guatemala entre los siete países de Centroamérica?
- ¿Qué tan grande es su economía y su PIB per cápita frente a otro país?

## Contenido del tablero

| Página | Qué muestra |
|---|---|
| 1. Guatemala vs país | Crecimiento, deuda, inflación (con la meta del Banguat) y tarjetas del año de referencia para Guatemala y el país elegido |
| 1.1. Indicadores clave | Matriz de diez indicadores por año, brechas frente al país elegido, resumen en texto y tamaño relativo de Guatemala |
| 2. Centroamérica | Siete países: evolución, ranking del año de referencia, participación en el PIB regional y mapa. Se filtra por indicador, años y país |
| 2.1. Guatemala vs promedio regional | Guatemala frente al promedio centroamericano, con la brecha del año de referencia y la brecha media del periodo |

## Arquitectura

```mermaid
flowchart LR
  A[API DataMapper del FMI] --> B[Script de Python]
  B --> C[GitHub Actions: ejecución semanal]
  C --> D[CSV en este repositorio]
  D --> E[Modelo de Power BI]
  E --> F[Power BI Service]
```

1. `scripts/descargar_weo.py` consulta la API pública del FMI y genera tres tablas en `data/`.
2. Un flujo de GitHub Actions lo ejecuta cada lunes y guarda los cambios solo si hay datos nuevos.
3. Power BI lee los CSV directamente desde este repositorio (`raw.githubusercontent.com`).
4. Cada edición del WEO se conserva en `data/snapshots/` para poder comparar proyecciones en el tiempo.

## Datos

**Fuente:** Fondo Monetario Internacional, *World Economic Outlook*, a través de la API pública del DataMapper. Elaboración propia. Consulta los términos de uso del FMI antes de reutilizar los datos.

| Código | Indicador | Unidad |
|---|---|---|
| `NGDP_RPCH` | Crecimiento del PIB real | Variación anual (%) |
| `PCPIPCH` | Inflación, promedio anual | Variación anual (%) |
| `GGXWDG_NGDP` | Deuda bruta del gobierno general | % del PIB |
| `GGXCNL_NGDP` | Préstamo neto (+) / endeudamiento neto (−) del gobierno | % del PIB |
| `LUR` | Tasa de desempleo | % de la fuerza laboral |
| `BCA_NGDPD` | Cuenta corriente | % del PIB |
| `BCA` | Cuenta corriente | Miles de millones de USD |
| `NGDPD` | PIB a precios corrientes | Miles de millones de USD |
| `NGDPDPC` | PIB per cápita a precios corrientes | USD |
| `LP` | Población | Millones de personas |

### Tablas generadas

- `hechos.csv`: `ISO`, `Indicador`, `Anio`, `Valor` (formato largo, una fila por país, indicador y año).
- `dim_pais.csv`: `ISO`, `Pais` (solo países con datos).
- `dim_indicador.csv`: `Indicador`, `Nombre`, `Unidad`, `Fuente`, `AnioProyeccion`, `UltimaModificacion`.
- `ultima_revision.txt`: fecha de la última ejecución del flujo automático.
- `snapshots/hechos_AAAA-MM.csv`: copia de `hechos.csv` por edición del WEO.

## Modelo de Power BI

Esquema en estrella:

- `hechos` (hechos) con relaciones muchos a uno hacia `dim_pais` (por `ISO`), `dim_indicador` (por `Indicador`) y `Dim_Año` (por `Año`).
- `Dim_Año` se genera con DAX a partir del rango de años de `hechos` e incluye la columna `Es Proyección`.
- `ultima_revision` es una tabla suelta con la fecha de verificación, usada en el pie de página.

Patrones de DAX usados:

- **Guatemala siempre visible:** medidas con `REMOVEFILTERS ( dim_pais )` y filtro fijo en `ISO = "GTM"`.
- **Observado y proyección:** dos medidas por serie, que comparten el último año observado para que la línea no se corte.
- **Año de referencia dinámico:** se toma de `AnioProyeccion`, así que se actualiza solo con cada edición.
- **Títulos y textos dinámicos:** el título y el resumen en lenguaje natural cambian según el país o el indicador elegido.

## Decisiones metodológicas

- **Proyecciones:** se dibujan desde el año siguiente al año de referencia (2027 en esta edición), siguiendo cómo las muestra el DataMapper. El año de referencia (2026) se toma del campo `projection-year` del catálogo de la API.
- **Promedio centroamericano:** promedio **simple** de siete países (Belice, Costa Rica, El Salvador, Guatemala, Honduras, Nicaragua y Panamá). Cada país pesa igual, de modo que las economías pequeñas influyen tanto como las grandes.
- **Participación en el PIB:** calculada con PIB a precios corrientes en USD.
- **PIB per cápita y tamaño relativo:** también en USD corrientes, no en paridad de poder adquisitivo, por lo que la brecha de nivel de vida puede estar sobrestimada.
- **Meta de inflación:** la franja de 4 % ± 1 punto porcentual del Banco de Guatemala.
- **Datos faltantes:** se muestran como "n.d.". No se imputan ni se interpolan.

## Validación

- Los valores de 2026 coinciden con los que muestra el sitio del DataMapper del FMI (por ejemplo, crecimiento de Guatemala de 4.0 %).
- Los años históricos coinciden con el tablero de referencia del curso. Las proyecciones de 2025 a 2027 del tablero del curso difieren de las de la API; la explicación más probable es que corresponden a otra edición del WEO.
- Comprobaciones internas: la cuenta corriente en dólares dividida entre el PIB reproduce la cuenta corriente como porcentaje del PIB, y las participaciones del PIB regional suman 100 %.

## Actualización automática

El flujo [`actualizar_datos.yml`](.github/workflows/actualizar_datos.yml) se ejecuta los lunes a las 12:00 UTC (6:00 a. m. en Guatemala) y también se puede lanzar a mano. El FMI publica el WEO en abril y en octubre; cuando aparece una edición nueva, el script la descarga y crea su copia en `data/snapshots/`.

## Cómo reproducirlo

```bash
git clone https://github.com/danielshramossh/tablero-macro-weo.git
cd tablero-macro-weo
pip install -r requirements.txt
python scripts/descargar_weo.py
```

El modelo de Power BI (`powerbi/` <!-- AJUSTAR: ruta del .pbix -->) lee los CSV desde `https://raw.githubusercontent.com/danielshramossh/tablero-macro-weo/main/data/`. Para trabajar con archivos locales, cambia el origen de las consultas en Power Query.

## Estructura del repositorio

```text
tablero-macro-weo/
├── .github/workflows/actualizar_datos.yml
├── data/
│   ├── hechos.csv
│   ├── dim_pais.csv
│   ├── dim_indicador.csv
│   ├── ultima_revision.txt
│   └── snapshots/
├── docs/
├── powerbi/
├── scripts/
│   └── descargar_weo.py
├── requirements.txt
├── .gitattributes
└── README.md
```

## Limitaciones

- **Desempleo de Guatemala:** el WEO no publica esta serie, por lo que aparece como "n.d.". Está previsto complementarla con una fuente nacional, claramente etiquetada.
- **Promedio regional simple,** sin ponderar por tamaño de economía.
- **Comparación entre ediciones:** el repositorio guarda la edición de octubre de 2026 como primera copia. La vista de cómo cambian las proyecciones entre ediciones estará disponible cuando se publique la siguiente.
- **Dependencia de la API:** es pública, pero el FMI puede modificarla o bloquear solicitudes automáticas. En ese caso, el flujo falla y los CSV conservan la última edición descargada.
- **Cifras proyectadas:** los valores desde 2027 (y las estimaciones recientes) son proyecciones del FMI y se revisan en cada edición.

## Próximos pasos

- [ ] Incorporar la serie de desempleo de Guatemala de una fuente nacional, etiquetada aparte.
- [ ] Vista de revisiones: cómo cambian las proyecciones entre ediciones del WEO.
- [ ] Versión del PIB per cápita en paridad de poder adquisitivo.
- [ ] Promedio regional ponderado por PIB.
- [ ] Portada y tema visual unificado.

## Autor

Daniel ([@danielshramossh](https://github.com/danielshramossh)). Estudiante de Economía, Universidad Mariano Gálvez (Guatemala).
