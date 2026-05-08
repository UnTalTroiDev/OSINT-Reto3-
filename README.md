# OSINT — Reto SECOP II: Pez Gordo

Identificación del contratista persona natural (Cédula de Ciudadanía) registrado en el dataset **SECOP II – Contratos Electrónicos** que cumple simultáneamente las tres condiciones del reto.

## Reto

Encontrar al contratista que:

1. Tiene contratos firmados con **10 o más entidades públicas distintas**.
2. Posee el **mayor monto total acumulado** entre quienes cumplen la condición anterior.
3. Su **dirección domiciliaria** aparece publicada en el dataset.

## Uso

```bash
python3 pez_gordo.py <ruta_al_csv>
```

Ejemplo:

```bash
python3 pez_gordo.py SECOP_II_-_Contratos_Electrónicos_20260506.csv
```

### Requisitos

- Python 3.9 o superior
- `pandas`

```bash
pip install pandas
```

## Qué hace el script

El script recibe la ruta del CSV de SECOP II por línea de comandos y, **sin hardcodear ningún valor**, lo procesa de la siguiente forma:

1. **Lectura en streaming.** El CSV pesa ~1,6 GB y supera 1 millón de registros con 84 columnas, así que se lee por *chunks* de 250.000 filas con `pandas.read_csv(chunksize=...)` para mantener la memoria controlada.

2. **Filtro de personas naturales.** Sobre cada chunk filtra los registros donde `TipoDocProveedor == "Cédula de Ciudadanía"`, descartando NIT, pasaporte, etc.

3. **Validación del documento.** Acepta la cédula sólo si es puramente numérica de 5 a 10 dígitos (regex `\d{5,10}`). Esto descarta placeholders como `"No Definido"` que de otra forma agruparían contratos basura bajo una falsa "cédula".

4. **Validación de la dirección publicada.** Sólo se considera publicada una dirección si tiene al menos 5 caracteres y no coincide con placeholders como `"No Definido"`, `"No Aplica"`, `"N/A"`, etc.

5. **Limpieza monetaria.** El campo `Valor del Contrato` viene como texto en formato `"$76,494,699,764"`. Se eliminan los símbolos `$`, comas y espacios, y se convierte a `float64`.

6. **Agregación por cédula.** Por cada cédula válida acumula:
   - Suma de `Valor del Contrato` (monto total acumulado).
   - Conteo de contratos.
   - Conjunto de entidades públicas distintas (`Nombre Entidad`).
   - Frecuencia de nombres del proveedor adjudicado (para tomar el más representativo).
   - Frecuencia de direcciones domiciliarias publicadas.
   - Conjunto de supervisores únicos: `(Nombre supervisor, Tipo de documento supervisor, Número de documento supervisor)`.

7. **Aplicación de las tres condiciones del reto.** De todas las cédulas únicas, conserva sólo las que tienen **≥ 10 entidades distintas** Y al menos una **dirección domiciliaria válida publicada**.

8. **Selección del Pez Gordo.** Ordena los candidatos por monto total acumulado en orden descendente y selecciona el primero — el que más dinero ha movido cumpliendo las tres condiciones simultáneamente.

9. **Salida.** Imprime el perfil completo del ganador:
   - Nombre completo (forma más frecuente del nombre encontrado en el dataset).
   - Cédula de Ciudadanía.
   - Dirección domiciliaria publicada (la más recurrente).
   - Número de entidades.
   - Número de contratos.
   - Monto total acumulado en COP.
   - Lista de supervisores únicos (con tipo y número de documento).
   - Lista de entidades contratantes únicas.

   Adicionalmente imprime el **Top 5 de candidatos por monto** como auditoría, para que el jurado pueda verificar el orden de magnitud y descartar dudas.

## Estructura del repositorio

```
.
├── README.md          # este archivo
└── pez_gordo.py       # script entregable
```

## Notas técnicas

- El script no tiene side effects: no escribe archivos, no descarga nada, no se conecta a Internet.
- Tolerante a campos vacíos, mayúsculas/minúsculas, acentos en placeholders y formato monetario con separadores.
- Tiempo de ejecución típico: ~1-2 minutos sobre el dataset completo (1.003.902 registros) en una máquina estándar.
