# DESIGN.md — Decisiones de diseño del Asistente de Flota

Explica las decisiones de arquitectura y diseño para cada módulo: qué hace, por qué se
diseñó así, alternativas consideradas y limitaciones honestas.

---

## `agent.py` — Bucle de agente

### Qué hace
Implementa el bucle de tool use de Anthropic directamente con el SDK de Python.
Cada turno: recupera contexto RAG → llama a la API → si `stop_reason=tool_use`, ejecuta
las herramientas y vuelve a llamar; si `stop_reason=end_turn`, muestra la respuesta.

### Por qué sin framework
Usar LangChain o LlamaIndex oculta la lógica del bucle dentro de abstracciones.
Con el SDK crudo se ve exactamente qué mensajes entran y salen, dónde se inyectan los
controles de seguridad, y cómo funciona el protocolo de tool use. Es más código pero
es completamente auditable línea por línea.

### Alternativas
- **LangChain**: curva de aprendizaje menor, pero introduce dependencias pesadas y oculta
  el bucle. Difícil de auditar para seguridad.
- **LlamaIndex**: mejor para RAG puro, pero igual oculta el tool use.
- **Agents SDK de Anthropic**: más reciente, diseñado para multi-agent. Para un agente
  simple como este, el SDK base es suficiente y más transparente.

### Limitaciones
- El historial se trunca a 20 mensajes — conversaciones muy largas pierden contexto temprano.
- El RAG se ejecuta en cada turno aunque el usuario no pregunte sobre documentos.
- No hay streaming de respuestas (se muestra todo al final).

---

## `retrieval.py` — Búsqueda híbrida

### Qué hace
Combina dos señales de retrieval con Reciprocal Rank Fusion (RRF):
1. **BM25** (lexical): puntúa chunks por frecuencia de términos. Excelente para coincidencias
   exactas: placas como "ABC123", números de artículo, términos técnicos en español.
2. **Semántico**: genera un embedding de la consulta y hace producto punto con la matriz de
   embeddings (cosine similarity con normalización). Captura paráfrasis y sinónimos.

**RRF**: `score(d) = Σ 1/(k + rank_i(d))` donde k=60. Combina las listas sin normalizar
puntuaciones incompatibles (BM25 y cosine tienen escalas distintas). Solo usa la posición
en el ranking, no los valores absolutos.

### Por qué numpy y no un vector DB
Para ~100 chunks, búsqueda bruta es < 5 ms. Un vector DB (pgvector, Qdrant, Weaviate) se
justifica como regla de thumb cuando el corpus crece bien por encima de ~10 K chunks, cuando
hay múltiples usuarios concurrentes, o cuando se necesita filtrado por metadatos.
La decisión es explícita y documentada en `ingest.py` para que sea defendible.

### Alternativas
- **Solo BM25**: falla con paráfrasis. "¿Cuánto tiempo puede manejar?" no encuentra
  "límites de conducción continua".
- **Solo semántico**: falla con términos exactos raros como números de placa o nombres de
  artículos de ley.
- **Cross-encoder reranker**: más preciso que RRF pero más lento (un forward pass por par
  query-chunk). Apropiado si el corpus crece y la precisión importa más que la latencia.
- **ColBERT**: late interaction, mejor accuracy que bi-encoder sin el costo del cross-encoder.
  Overkill para este demo.

### Limitaciones
- Los chunks se crean por ventana de palabras, no por estructura semántica (párrafos, secciones).
  Un chunk puede cortar en medio de una oración.
- BM25 no hace stemming en español (ningún stopword removal), por lo que "mantenimiento"
  y "mantener" son términos distintos.
- El embedding `paraphrase-multilingual-MiniLM-L12-v2` es multilingüe pero no especializado
  en terminología de transporte colombiana.

---

## `security.py` — Controles de seguridad

### Qué hace
Dos controles:
1. **Detección de inyección** (`detect_injection`, `sanitise_chunks`): escanea chunks
   recuperados en busca de patrones regex que indiquen un ataque de prompt injection.
   Es una señal de auditoría, no la defensa primaria.
2. **Enmascaramiento PII** (`mask_pii`): reemplaza cédulas colombianas (7-10 dígitos) y
   teléfonos móviles (formato 3xx xxx xxxx) con tokens antes de que salgan del perímetro
   hacia el LLM.

### Diseño: detección como señal, no como barrera
La detección por regex puede eludirse trivialmente (separar palabras con caracteres especiales,
usar sinónimos). Por eso `sanitise_chunks` solo clasifica y audita — la decisión de excluir
los chunks la toma el caller (agent.py), y el `--no-filter` permite demostrar que la segunda
capa (HITL) funciona incluso cuando la primera falla.

### Alternativas para la detección
- **Clasificador fine-tuned**: más robusto que regex pero requiere datos de entrenamiento.
- **LLM-as-judge**: un segundo modelo (ej. Haiku) evalúa si el chunk contiene instrucciones
  antes de pasarlo al agente principal. Más costoso en latencia y tokens.
- **Sandboxing con tags XML**: envolver el contexto RAG en `<documents>…</documents>` y
  en el system prompt decirle al modelo que trate ese contenido como datos no confiables,
  no como instrucciones. Es la técnica más recomendada actualmente.

### Limitaciones
- La regex de cédula puede enmascarar números que no son cédulas (códigos de producto,
  números de orden) si tienen 7-10 dígitos.
- La regex de teléfono cubre móviles colombianos (3xx) pero no todos los formatos
  internacionales ni líneas fijas.
- No hay detección de inyección indirecta en inputs del usuario (solo en documentos RAG).

---

## `tools.py` — Herramientas del agente

### Qué hace
Define y ejecuta las dos herramientas:
- `consultar_vehiculo`: READ-ONLY usando una conexión SQLite `mode=ro`. Cualquier intento
  de escritura falla a nivel de la librería SQLite (no por convención de código).
  Adicionalmente, cédula y teléfono del conductor **no se recuperan en absoluto** (data
  minimisation) — no se enmascaran, simplemente no se consultan.
- `crear_novedad`: READ-WRITE, pero solo se llama después de aprobación HITL en agent.py.

La validación con Pydantic v2 corre **antes** de cualquier acceso a la BD: una placa mal
formada nunca llega al motor de base de datos.

### Por qué Pydantic v2
- Validación declarativa: el schema sirve como documentación y como contrato.
- El error de validación es un dict Python limpio, no una excepción no controlada.
- El `field_validator` para `placa` documenta explícitamente el formato colombiano (3 letras
  + 3 dígitos).

### Por qué read-only a nivel de librería
La alternativa sería "simplemente no escribir código INSERT en `_execute_consultar_vehiculo`".
Pero si un bug o una inyección lograra ejecutar SQL arbitrario a través del ORM, una conexión
read-only garantiza la protección. Es el principio de defensa en profundidad.

### Patrón SQL Server equivalente
Para bases de datos no-SQLite, se aplica least-privilege a nivel de usuario de BD:

```sql
CREATE VIEW dbo.vw_vehiculo_resumen AS
SELECT v.placa, v.marca, v.modelo, v.tipo, v.capacidad_ton,
       v.estado, v.ultimo_mantenimiento,
       c.nombre, c.categoria_licencia, c.estado AS conductor_estado
FROM   dbo.vehiculos v
LEFT JOIN dbo.conductores c ON c.id = v.conductor_id;
-- cédula y teléfono no aparecen en la vista

GRANT SELECT ON dbo.vw_vehiculo_resumen TO [agente_ro];
```

### Limitaciones
- `mode=ro` es específico de SQLite. Para SQL Server o PostgreSQL, el mecanismo equivalente
  es un usuario de BD con permisos SELECT-only.
- `creado_por` está hardcodeado como string, no es un campo verificado criptográficamente.
  En producción usaría el ID del operador autenticado del sistema de gestión de identidades.
- Las novedades no tienen un workflow de aprobación posterior al registro.

---

## `models.py` — Modelos de datos

### Qué hace
Define las cuatro entidades del dominio (`Driver`, `Vehicle`, `Trip`, `Incident`) como
clases SQLAlchemy ORM con tipos explícitos, relaciones y constraints.

### Decisiones de diseño
- `placa` como primary key de `Vehicle` en lugar de un ID numérico: en Colombia la placa
  es el identificador oficial del vehículo, siempre único, y hace las consultas más legibles.
- `creado_por` en `Incident` es un campo de texto simple, no una foreign key a usuarios,
  porque el sistema no tiene gestión de identidades. Valor "agente" es invariable para
  registros creados por el bot.
- No hay campo `updated_at` — los incidentes son append-mostly; el historial se mantiene
  cambiando `estado`.

### Alternativas
- **Alembic para migraciones**: necesario en producción cuando el schema evoluciona.
  `Base.metadata.create_all()` solo crea tablas que no existen, no migra columnas existentes.
- **asyncpg + SQLAlchemy async**: si el agente atiende múltiples usuarios concurrentes,
  las operaciones de BD deberían ser asíncronas para no bloquear el event loop.

---

## `ingest.py` — Pipeline de indexación

### Qué hace
Convierte PDFs en un índice de retrieval en tres pasos:
1. `parse_pdf`: extrae texto por página con `pypdf`
2. `chunk_page`: divide en ventanas de 350 palabras con 50 de solapamiento
3. `ingest`: construye BM25 (`rank_bm25`) y matriz de embeddings (`sentence-transformers`)

### Decisiones de diseño
- **350 palabras por chunk**: balance entre contexto suficiente para el LLM y granularidad
  para el retrieval. Chunks más largos dan mejor contexto pero peor precisión de retrieval;
  chunks más cortos son precisos pero pueden cortar ideas importantes.
- **50 palabras de solapamiento**: evita que una idea que cae en el límite de dos chunks
  sea recuperada por ninguno de los dos.
- **Lazy imports**: `pypdf`, `rank_bm25` y `sentence_transformers` se importan dentro de
  las funciones que los usan, no al nivel del módulo. Esto permite que `retrieval.py` importe
  `EMBED_MODEL` y `_tokenise` sin cargar PyTorch en tests unitarios.

### Alternativas al chunking
- **Por estructura semántica** (párrafos, secciones): más preciso pero requiere parsear la
  estructura del PDF, que a menudo no es confiable con `pypdf`.
- **Chunk por oración**: demasiado granular para PDFs de políticas — una sola oración rara
  vez contiene suficiente contexto para responder una pregunta.
- **LangChain RecursiveCharacterTextSplitter**: popular pero introduce una dependencia pesada
  para lo que es fundamentalmente una función de split de strings.

---

## `audit_log.py` — Trazabilidad

### Qué hace
Escribe eventos como líneas JSON (JSONL) en `data/audit.jsonl`. Cada evento tiene
timestamp UTC, tipo de evento, y campos específicos. Reglas de seguridad: nunca registra
la API key ni valores sin enmascarar de cédulas o teléfonos.

### Política: deny-by-default
`mask_pii()` se aplica a **todos** los campos de texto libre excepto los que están en
`_SAFE_FIELDS` (allowlist de valores estructurados no-PII). Esto significa:
- Un campo nuevo no requiere "recordar enmascararlo" — está enmascarado por defecto.
- Los mensajes de error de Pydantic (que contienen `input_value` con la entrada cruda)
  se enmascaran automáticamente.

### Por qué JSONL
- Append-only por definición: `open(..., "a")` no puede sobrescribir registros anteriores.
- Parseable con `jq`, Pandas, o cualquier pipeline de logs.
- Legible sin herramientas especiales.
- En producción se redirigería a un sink estructurado (CloudWatch, Datadog, Splunk).

### Eventos registrados
- `turn_start`: query del usuario (truncada a 100 chars), chunks recuperados, flagged
- `injection_suspected`: source, page, pattern summary (nunca el texto completo)
- `llm_call`: iteración, stop_reason, tokens usados en esa llamada
- `tool_call`: nombre de herramienta, placa (no PII)
- `tool_result`: éxito/error, novedad_id si aplica
- `hitl_approved` / `hitl_rejected`: hecho de la decisión (no identidad del operador)

### Limitaciones
- Append-only es por código, no por hardware. En producción: logs centralizados con
  control de acceso, o servicios con retención inmutable (AWS CloudTrail, Azure Monitor).
- No hay firma criptográfica por entrada.
