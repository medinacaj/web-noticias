# Memoria operativa

## Estado comprobado el 11 de diciembre de 2026

Repositorio oficial `medinacaj/web-noticias`. La versión de código se identifica por commit y la edición publicada, por la ejecución de Pages. La base al iniciar esta revisión fue `6db2d468d050b67f6672109158daefbd12a2a3cc`. Con el PR #308 integrado, la referencia de código pasa a `17973c039b10cdf7a27574a10ede652276036455` en `main`. Incluye Pulso Informativo, el ajuste de atribución de extractos, el menú lateral en piedra y terracota y los ajustes de lectura. [Código](https://github.com/medinacaj/web-noticias/tree/17973c039b10cdf7a27574a10ede652276036455) · [Registro de cambios](../CHANGELOG.md)

En el ciclo programado del 11 de diciembre, Pages publicó `6db2d46` a las 17:46 de Chile. El monitor posterior a la publicación y el monitor programado de las 19:22 aprobaron su evaluación pública. La consulta directa desde Cloud encontró un rechazo del proxy en la conexión HTTPS. [Publicación programada](https://github.com/medinacaj/web-noticias/actions/runs/48871911681) · [Monitor programado](https://github.com/medinacaj/web-noticias/actions/runs/48888356141)

En la cabecera `79b66fae4c44d0a8d724196d7f00476f9c1eec72` del PR #308 se aprobaron 538 pruebas del portal, 123 de eventos, la validación de 180 registros del fixture, la auditoría SEO y seis recorridos en Chromium. Integridad y QA visual de GitHub aprobaron la misma cabecera. GitHub confirma la integración en `17973c0` y el registro de Pages confirma la publicación de ese código a las 20:41 de Chile. [PR #308](https://github.com/medinacaj/web-noticias/pull/308) · [Integridad](https://github.com/medinacaj/web-noticias/actions/runs/48899225511) · [QA visual](https://github.com/medinacaj/web-noticias/actions/runs/48899225341) · [Publicación tras la integración](https://github.com/medinacaj/web-noticias/actions/runs/48899604900)

### Cadencia de publicación

Se midieron las 50 ejecuciones más recientes de cada workflow entre el 20 de noviembre y el 11 de diciembre en hora de Chile. La muestra se limita al evento `schedule`, la rama `main` y primeros intentos. Los intervalos se calcularon con `created_at`, por lo que miden la separación entre ejecuciones registradas.

| Workflow | Programación UTC | Resultado | Intervalo mínimo, mediano y máximo |
| --- | --- | --- | --- |
| Publicador | Minuto 7 de cada hora | 50 exitosas | 3 h 58 min, 8 h 44 min y 26 h 32 min |
| Monitor | Minuto 37 de cada hora | 31 exitosas y 19 fallidas | 4 h 54 min, 9 h 01 min y 26 h 08 min |

Los 49 intervalos de cada muestra superaron dos horas. El 11 de diciembre el publicador volvió a iniciarse después de 17 h 25 min. El primer job de esa ejecución empezó cinco segundos después de que Actions registró la corrida y Pages terminó en menos de tres minutos. Ambos flujos estaban activos y la rama predeterminada era `main`. La API permite observar los huecos entre corridas y deja pendiente la causa de los disparos ausentes. GitHub documenta que puede retrasar u omitir ejecuciones programadas bajo carga. [Corridas del publicador](https://github.com/medinacaj/web-noticias/actions/workflows/update-news.yml) · [Cadencia #84](https://github.com/medinacaj/web-noticias/issues/84) · [Programación en Actions](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule)

Para repetir la muestra, consulta por separado `actions/workflows/update-news.yml/runs` y `actions/workflows/monitor.yml/runs` con `branch=main&event=schedule&per_page=50`. Usa `run_attempt`, `created_at`, `run_started_at` y `conclusion` para distinguir reintentos, separación entre ejecuciones, espera en cola y fallos registrados. Contrasta esas observaciones con el monitor y la publicación. Si se requiere una garantía horaria, evalúa un disparador independiente de `schedule` con el responsable. Debe poder comprobar frescura, evitar recolecciones duplicadas, limitar permisos y revertirse. La recuperación del ritmo se comprueba con varios ciclos naturales.

### Pendientes actuales

| Prioridad | Estado y próxima comprobación |
| --- | --- |
| P1 | La cadencia de publicación sigue irregular. El aviso de edición desactualizada ya está publicado. [#84](https://github.com/medinacaj/web-noticias/issues/84) · [PR #288](https://github.com/medinacaj/web-noticias/pull/288) |
| P1 | GitHub devuelve `protected: false` para `main` y una lista vacía de reglas efectivas. La integración devuelve HTTP 403 al consultar la protección administrativa. Se verificó que `verify-pr` y `visual-qa` proceden de GitHub Actions, app `15368`, y coinciden con el ruleset preparado. La aplicación de la regla y su aceptación operativa corresponden al administrador. [#62](https://github.com/medinacaj/web-noticias/issues/62) · [Configuración y comprobación](main-protection.md) |
| P1 | Continuar la auditoría de fuentes, derechos y atribución. Antes de ampliar la cobertura de extractos, comprobar condiciones y procedencia por medio. [#256](https://github.com/medinacaj/web-noticias/issues/256) · [PR #303](https://github.com/medinacaj/web-noticias/pull/303) |
| P2 | El PR #308 integra preferencias y foco, incluido el cambio de escritorio a móvil del #309. La revisión en Chromium detectó que el recorrido de móvil a escritorio ya perdía el foco cuando estaba en Secciones. Queda ese recorrido y la comprobación en Safari de un iPhone físico. Los issues #193 y #195 están cerrados. [PR #308](https://github.com/medinacaj/web-noticias/pull/308) · [Safari #195](https://github.com/medinacaj/web-noticias/issues/195) |
| P2 | Agenda ya aplica cadencia por fuente y revalidación. Recuperar cobertura y resolver fallos de fuentes verificables. Cine y streaming ya tiene catálogo de estrenos individuales y noticias específicas. Contrastar la cobertura y el mantenimiento semanal antes de cerrar #170. [Agenda #174](https://github.com/medinacaj/web-noticias/issues/174) · [Agenda #177](https://github.com/medinacaj/web-noticias/issues/177) · [Cine #170](https://github.com/medinacaj/web-noticias/issues/170) |
| P2 | El retiro de `eventos-biobio` sigue sujeto a verificar sus respaldos y consumidores. La ampliación de fuentes, el envío del boletín, la salida para Gmail y la monetización tienen seguimientos propios. [#146](https://github.com/medinacaj/web-noticias/issues/146) · [#56](https://github.com/medinacaj/web-noticias/issues/56) · [#74](https://github.com/medinacaj/web-noticias/issues/74) · [#35](https://github.com/medinacaj/web-noticias/issues/35) · [#219](https://github.com/medinacaj/web-noticias/issues/219) · [#65](https://github.com/medinacaj/web-noticias/issues/65) |

La rama de respaldo del 26 de noviembre conserva su commit original `d11283e13942d1f782b06bbaf07ac4fe71812045`. El PR #263 fue fusionado posteriormente y #211 se cerró sin fusión. La publicación de este documento recupera los archivos del respaldo y toma el README y las reglas vigentes como base de la conciliación. [Respaldo original](https://github.com/medinacaj/web-noticias/tree/docs/respaldo-transferencia-2026-11-26) · [PR #263](https://github.com/medinacaj/web-noticias/pull/263) · [PR #211](https://github.com/medinacaj/web-noticias/pull/211)

## Corte histórico del 26 de noviembre de 2026

Corte de evidencia del 26 de noviembre de 2026 en America/Santiago. Repositorio oficial `github.com/medinacaj/web-noticias`. La referencia de código es el commit, sin versión SemVer acreditada. [Repositorio](https://github.com/medinacaj/web-noticias) · [Sitio de referencia](https://medinacaj.github.io/web-noticias/)

### Identidad y recuperación

| Evidencia | Resultado |
| --- | --- |
| Remoto y rama predeterminada | `origin` de lectura y escritura apunta a `https://github.com/medinacaj/web-noticias.git`. `git ls-remote --symref origin HEAD` y la vista de GitHub confirman `main` en `7dd1bbcf264bc293dadf4185c6d9a095f05e9f98`. |
| Checkout inicial | `/workspace/web-noticias`, un worktree en rama local `work` al mismo SHA que `main`. Sin cambios rastreados, archivos nuevos sin ignorar, stashes o commits exclusivos de `work`. El chequeo de objetos inalcanzables no devolvió hallazgos. Los ignorados observados fueron `public/` y cachés Python. |
| Archivos de la sesión anterior | No se encontraron en esta instancia los dos directorios históricos de `scratch/` ni `/workspace/web-noticias-business`. La sesión anterior reportó estado pendiente, desconexión, fallos del ejecutor y rechazo de escrituras. Sus temporales y su configuración anterior quedan sin verificar. |
| Recuperación documental | GitHub conserva `docs/readme-continuidad-20261121` en `ed8ff3f3afb551418a87423b0e8af4687049a152`, único commit sobre el `main` comprobado y cabecera del PR #263 abierto. El respaldo conserva ese commit como antecesor exacto de la rama `docs/respaldo-transferencia-2026-11-26` y amplía su README. La rama y el PR originales conservan su propia trazabilidad. |
| Trabajo editorial aparte | El PR #211 abierto conserva dos commits en `1dfafe07d909eb2d48c95974e0a977209243602a` para la semana del 2 al 8 de noviembre. Queda en su rama remota y fuera del respaldo documental. |
| Datos operativos | Refs observadas al corte: `news-data` en `eed9626403a67a3a350578ed6e27f6c29207b867` y `events-data` en `1de1649bed8d3d0450b4636ab12853656c38558b`. Pueden avanzar de forma automática. El respaldo conserva las refs de GitHub y no copia sus snapshots al área documental. |

[PR #263](https://github.com/medinacaj/web-noticias/pull/263) · [PR #211](https://github.com/medinacaj/web-noticias/pull/211) · [Rama de respaldo](https://github.com/medinacaj/web-noticias/tree/docs/respaldo-transferencia-2026-11-26)

El 2 de noviembre `fa6246fc4f793b8521f58ecf091beaf078a1fac8` era la base del PR #222, después del #220. La rama `feat/portada-resumen-seguimiento` sigue en GitHub y `refs/pull/222/head` confirmó la cabecera `a468dd2f271e684d82c6c0f93b447f94412d51a3`. Su árbol coincide con la integración `9a5b2f79fe6dfb8b5e346edc28157e30e4f7ac79`, ancestro de la base actual. GitHub confirma los PR #96, #220, #222 y #257 fusionados. La cabecera del #96 ya es ancestro de `main`. [PR #96](https://github.com/medinacaj/web-noticias/pull/96) · [PR #220](https://github.com/medinacaj/web-noticias/pull/220) · [PR #222](https://github.com/medinacaj/web-noticias/pull/222) · [PR #257](https://github.com/medinacaj/web-noticias/pull/257) · [Registro de cambios](../CHANGELOG.md)

### Validación de la base de código

Validaciones locales de esta sesión sobre `7dd1bbcf264bc293dadf4185c6d9a095f05e9f98`, con Python 3.12 y fixture separado del historial operativo:

| Comprobación | Resultado |
| --- | --- |
| `python -m unittest discover -s tests -q` | 518 pruebas, todas aprobadas. |
| `cd eventos && python -m unittest discover -s tests -t . -q` | 123 pruebas, todas aprobadas. |
| `python scripts/render_visual_fixture.py --output <directorio-temporal>` | Generó el sitio con 177 noticias de QA. |
| `python scripts/validate_history.py` | 180 registros válidos del fixture. |
| `python scripts/audit_editorial_quality.py --strict` | Aprobó. Registró 169 entradas sin resumen, 37 sin fotografía y cero enlaces inválidos o fuentes sin nombre. |
| `python scripts/audit_seo.py --site <directorio-temporal>` | Aprobó canónicas, sitemap, metas, datos estructurados, noindex y enlaces internos. |
| `PYTHONPATH=. python tests/reader_ui_browser.py` | 87 pruebas aprobadas. Suite ejecutada en una copia temporal completa de `main` con el sitio de prueba generado y Chromium de la máquina. |
| `scripts.visual_qa.check` | Aprobó en siete anchos, de 320 a 2560 px, con Chromium de la máquina y HTTP local. Generó 42 capturas. |

El HTML público de GitHub mostró los checks de integridad y QA visual exitosos en la cabecera del PR #257 (`a49946fc3971f30601b0512dea16e5976fd622be`). También mostró ambos checks exitosos en el PR #263 para `ed8ff3f`. Cada PR conserva su propia evidencia; la elegibilidad para fusionar, las revisiones bloqueantes, los conflictos y los checks del respaldo se deben confirmar en su propia cabecera. Safari en iPhone físico y axe quedan sin validación nueva. [Checks #257](https://github.com/medinacaj/web-noticias/pull/257/checks) · [Checks #263](https://github.com/medinacaj/web-noticias/pull/263/checks)

Evidencia histórica del 2 de noviembre. El traspaso registró 512 pruebas de noticias, 123 de eventos y 87 de navegador aprobadas, 180 registros válidos, auditorías editorial y SEO, QA visual en siete anchos y revisión de accesibilidad y desbordes. La revisión independiente registró un destello inicial de tema y tamaño, corregido en la cabecera final. GitHub volvió a mostrar éxito para los dos runs históricos de CI de `a468dd2` y para el publicador de `9a5b2f7`. La comprobación HTTP 200 de portada, Hoy, CSS y JS y el `Last-Modified` del 2 de noviembre a las 15:49:44 UTC pertenecen a aquella entrega. [Integridad](https://github.com/medinacaj/web-noticias/actions/runs/41474535153) · [QA visual](https://github.com/medinacaj/web-noticias/actions/runs/41474535158) · [Publicador histórico](https://github.com/medinacaj/web-noticias/actions/runs/41475057283)

### Publicación y configuración

El workflow `update-news.yml` programa `7 * * * *` y permite ejecución manual. GitHub puede demorar o saltar ejecuciones. En `main`, también se activa al cambiar las rutas de código que enumera el workflow. Primero genera con acceso de lectura y valida; después persiste solamente el historial validado en `news-data`; finalmente publica el artefacto en Pages con permisos propios. Eventos tiene cron separado `23 9 * * *` UTC y guarda en `events-data`. Los documentos de este respaldo quedan fuera de los filtros de push del publicador. [Workflow de noticias](../.github/workflows/update-news.yml) · [Workflow de eventos](../.github/workflows/actualizar-eventos.yml)

Al corte, GitHub mostró el publicador programado [45844902995](https://github.com/medinacaj/web-noticias/actions/runs/45844902995) exitoso para `7dd1bbc`, incluida la etapa Pages. La ejecución de [eventos 45880966946](https://github.com/medinacaj/web-noticias/actions/runs/45880966946) también figuró exitosa. El [monitor 45886400900](https://github.com/medinacaj/web-noticias/actions/runs/45886400900) posterior falló y mostró código de salida 1. El proxy bloqueó el acceso a `medinacaj.github.io` en esta sesión, por lo que la respuesta HTTP actual, la frescura de portada y la causa concreta del fallo del monitor requieren confirmación. La REST y GraphQL de `api.github.com` también quedaron bloqueadas por el proxy. La lectura de Git y de páginas públicas de `github.com` funcionó.

Variables vigentes por nombre:

- `SITE_URL` determina la canónica, con deducción desde `GITHUB_REPOSITORY` cuando corresponde. `GSC_VERIFICATION` añade verificación cuando se configura. `GNEWS_API_KEY` es opcional y habilita GNews en las horas elegibles, una de cada tres. El portal mantiene sus rutas RSS. [Generador](../fetch_noticias.py)
- El script de anuncios exige `ADSENSE_READY`, `ADSENSE_PUBLISHER_ID` válido, `ADSENSE_PRIVACY_URL` válida y control declarado de una raíz elegible con `ADSENSE_ROOT_CONTROLLED`. Metadatos, enlace de privacidad y `ads.txt` se rigen por sus propias condiciones. [Configuración de anuncios](ADSENSE.md) · [Código](../scripts/adsense.py)
- El alta externa del boletín exige `NEWSLETTER_READY`, `NEWSLETTER_PROVIDER`, `NEWSLETTER_SUBSCRIBE_URL`, `NEWSLETTER_PRIVACY_URL` y `NEWSLETTER_UNSUBSCRIBE_URL`. El operador debe validar doble opt-in y baja. [Configuración de boletín](NEWSLETTER.md) · [Código](../scripts/newsletter.py)
- `EVENTOS_BIOBIO_URL`, `EVENTOS_NACIONALES_URL` y `EVENTOS_MANUAL_URL` son overrides opcionales. Las rutas por defecto leen los snapshots propios y la agenda manual. [Código de Agenda](../scripts/agenda.py)

Activación real de anuncios/boletín, protecciones administrativas efectivas, cobertura editorial, permisos de fuentes y staging persistente quedan sin comprobar. Los resultados locales muestran la capacidad del entorno. La evidencia de GitHub corresponde a sus refs y ejecuciones observadas.

### Continuidad y prioridades

| Prioridad | Estado y próxima comprobación |
| --- | --- |
| P0 | Ningún hallazgo nuevo demostrado. Las validaciones acotadas dejan pendiente cualquier afirmación general sobre seguridad y datos de producción. |
| P1 | Completar la trazabilidad del respaldo en rama y PR. Registrar SHA remoto, validaciones, revisiones, conflictos y estado de integración en el informe posterior a la publicación. Usar el [issue de auditoría #256](https://github.com/medinacaj/web-noticias/issues/256), abierto, como referencia de continuidad. |
| P1 por contrastar | Validar Safari físico y diagnosticar el fallo observado del monitor en GitHub con información reciente. [Safari #195, abierto](https://github.com/medinacaj/web-noticias/issues/195) · [Monitor 45886400900](https://github.com/medinacaj/web-noticias/actions/runs/45886400900) |
| P2 | Abiertos al corte: [#193 UX](https://github.com/medinacaj/web-noticias/issues/193), [#170 estrenos](https://github.com/medinacaj/web-noticias/issues/170), [#174 Agenda](https://github.com/medinacaj/web-noticias/issues/174), [#177 cadencia](https://github.com/medinacaj/web-noticias/issues/177), [#146 retiro de origen](https://github.com/medinacaj/web-noticias/issues/146), [#84 ejecución programada](https://github.com/medinacaj/web-noticias/issues/84), [#74 fuentes](https://github.com/medinacaj/web-noticias/issues/74), [#65 comercial](https://github.com/medinacaj/web-noticias/issues/65) y [#219 salida de datos](https://github.com/medinacaj/web-noticias/issues/219). Contrastar su alcance con el código y PR existentes. Para el #96, partir de su integración comprobada. Recuperar temporales solo si vuelve a estar disponible su origen. |
| P3 | Servicios con valores actuales, explicaciones editoriales propias y mayor permanencia se mantienen fuera del respaldo. [Decisiones](DECISIONES.md) |

Los issues [#218](https://github.com/medinacaj/web-noticias/issues/218) y [#221](https://github.com/medinacaj/web-noticias/issues/221) siguen cerrados. Para un nuevo traspaso, seguir la [instrucción autónoma](CONTINUIDAD_NUEVA_SESION.md).
