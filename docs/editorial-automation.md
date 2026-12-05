# Automatización editorial

El código del ejecutor vive en `editorial/`; la cola, las fichas, los manifiestos,
las credenciales y los logs permanecen en una carpeta privada externa al repositorio.
La fuente activa es Claude local. Una fuente retirada puede conservar su archivo
histórico en `archived_sources`, sin conexión de red ni fingir actividad reciente.

## Ciclos experimentales en la Mac

Desde v1.6 el planificador es `editorial/cycles.py`. Noticias: cada hora de06:00 a12:00 y de15:00 a17:00 (extremos incluidos);
experiencias:13:00 y14:00, America/Guatemala. Cada ventana produce
como máximo una entrada, tras verificar borrador, miniatura, enlaces y estado
remoto. Publica al terminar el mismo ciclo/día; no reserva nuevos días futuros.
Se conservan fechas y contenido de todas las entradas anteriores.

La Mac debe estar despierta y conectada. RunAtLoad recupera solo la ventana reciente
(75 min noticias, 120 min experiencias), nunca una ráfaga de ventanas perdidas.
La generación no corre en el servidor; WP-Cron sigue publicando la cola anterior.
Al acabar experiencias históricas viables, `catch_up=false` conserva las ventanas13:00 y14:00.

`private/cycles.json` registra un intento durable por ventana antes de escribir.
Un bloqueo global evita solapamientos entre líneas. Un ciclo fallido/incierto no
se repite automáticamente: revisar borradores e IDs antes de recuperación manual.
El estado de éxito es por ciclo, no por día. El redactor tiene plazo de 45 minutos.
Salud cada hora07–18 con aviso local; no envía mensajes ni emails.

Noticias usa estado separado en `news/`, búsqueda web en vivo y autor 135 Juan Pax;
no recolecta sesiones privadas. Se exige contrastar fuentes originales e
independientes, enlazarlas y guardar su revisión privada. Dos dominios distintos
no equivalen a independencia: el redactor debe comprobarla. Temas inciertos,
acusaciones y política controvertida quedan para revisión humana. Puede terminar
sin noticia; una herramienta averiada nunca se registra como falta de noticias.
Las experiencias conservan la anonimización y evidencia del trabajo humano/IA.

## Enlaces internos

`datogedon/find-related-posts` busca candidatos publicados, sin contraseña,
indexables y con canonical propio. Devuelve título, URL, extracto y coincidencias.
El mismo redactor lee el contenido completo antes de enlazar: coincidencias de
palabras no bastan. Entre cero y tres enlaces descriptivos por entrada; no hay
mínimo. No se modifican artículos anteriores para añadir enlaces inversos.

`editorial/internal_links.py --post-id ID` comprueba destinos publicados, anclas,
autorreferencias y duplicados sin reescribir HTML. El guardado MCP valida de nuevo
indexabilidad al publicar. Relevancia semántica sigue siendo revisión editorial.

## Publicación y autoría

`datogedon/save-post` permite `draft`, `future` y publicar un borrador preparado.
Noticias debe usar `kind=news`, `author=135` y `source_urls` citadas en el cuerpo.
El servidor exige permisos, dos dominios fuente, miniatura WebP 1200x630 con alt
<=180KB, extracto y categoría. No convierte un alta directa en publicación ni
sobrescribe publicados: un reintento devuelve su ID inmutable. No se cambian roles,
contraseñas ni slugs de autores. La biografía de Juan Pax identifica la firma
editorial asistida por IA; no afirma una revisión humana que no haya ocurrido.

El código se instala después de CI verde con:

```sh
python3 editorial/install-mac.py --state-dir /ruta/privada --sha SHA_VERIFICADO
python3 editorial/cycles.py --state-dir /ruta/privada --mode news
python3 editorial/cycles.py --state-dir /ruta/privada --health
```

Instalación guarda copia privada de configuración, plists y release anterior.
Estado, colas, fuentes y credenciales permanecen fuera de Git. El transporte MCP
solo usa la credencial local existente. Las imágenes usan herramientas disponibles
sin contratar APIs; un diagrama original es alternativa al generador. No presentar
ilustraciones generadas como fotografías documentales.

## Publicación en el servidor

`ops/datogedon-wp-cron.service` ejecuta el WP-Cron nativo como el usuario de la
aplicación. Su timer se comprueba cada cinco minutos, es persistente tras reiniciar
y tiene un límite de cuatro minutos por ejecución. No reinicia WordPress ni otras
aplicaciones. En reposo, la comprobación medida usó aproximadamente 0,5 s de CPU.
No recorre empresas ni añade un worker propio por tarea.

En la instalación inicial se guardó una copia privada de `wp-config.php` y se fijó
`DISABLE_WP_CRON=true` solo en esta aplicación, tras comprobar el ejecutor nativo.
Así se sustituye el disparo dependiente de visitas. Los templates del timer viajan
en el paquete por SHA: CI valida las unidades y el instalador compara su procedencia,
comprueba que apunten al sitio correcto y conserva las anteriores para recuperación.

```sh
systemctl status datogedon-wp-cron.timer
systemctl show datogedon-wp-cron.service -p Result -p ExecMainStatus
journalctl -u datogedon-wp-cron.service
```

Se probó una tarea temporal `datogedon_cron_probe` y se verificó su ejecución por el
servicio. Después se eliminaron el hook, la opción y el MU-plugin de prueba.
Para retirar el timer: habilitar primero el disparo por visitas eliminando la
constante `DISABLE_WP_CRON`, y después deshabilitar el timer. No restaurar toda la
base de datos para revertir esta configuración.

## Validación

`python3 tests/editorial.py` y `tests/editorial-abilities.php` usan datos sintéticos. Cubre privacidad,
frescura, archivo retirado, horarios, transición de cadencia, estado atómico,
calidad, límite diario, idempotencia y salida cero con programación incorrecta.
Las pruebas de orquestación simulan el redactor; la ejecución desatendida real del
24 de noviembre se verificó por sus borradores, imágenes y estados futuros remotos.


### Recuperación de verificadores y ciclos pendientes

El proceso Codex utiliza un perfil de permisos efímero `datogedon-editorial` que
extiende `:workspace` y habilita red para sus comandos. Se transmite por `-c` solo
a ese proceso; no modifica la configuración global ni elimina las protecciones
de escritura. `--search` habilita búsqueda, pero no concede por sí mismo red a
Python/los verificadores. Se comprobó DNS/HTTPS y un borrador real dentro del
sandbox con el mismo perfil (CLI 0.172.0).

El conteo compara todos los IDs anteriores, incluidos borradores pendientes de
otras ventanas. También reconoce un borrador ya existente que pasa a publicado
cuando pertenece a la ventana actual mediante `cycle_key`. Así una recuperación
no cuenta trabajo ajeno como una segunda publicación ni crea otra copia.

Un ciclo fallido requiere conciliación explícita: verificar WordPress, conservar
ID/editorial_id/miniatura, contrastar fuentes, validar el borrador y publicar el
mismo ID. Registrar el intento anterior y la recuperación en el libro de ciclos;
actualizar fechas remotas de la cola después de publicar y crear la constancia
`cycle-success` únicamente tras comprobar el resultado. No borrar intentos ni
relanzar publicaciones inciertas sin consultar su estado real.


### TikTok: México y música complementaria

Los nuevos briefs priorizan México; Colombia, Argentina y España sirven de
contraste. Español latino informal, sin perder rigor ni forzar regionalismos.
El gancho, intro de un segundo y outro aprobados se mantienen. La intro sustituye
un segundo de imagen del cuerpo: la narración y los subtítulos continúan, sin
silencio añadido. El maestro conserva la voz normalizada y, solo en noticias,
un identificador sonoro original de 480 ms. No incluye música de fondo; los sonidos
nativos de TikTok se añaden después cuando corresponde.

El redactor prepara `private/video-distribution-ID.json` junto al brief, con
candidatos musicales y evidencia fechada por país/período. En noticias consulta
las tendencias públicas mediante la búsqueda existente; sin evidencia registra
`needs_review`, sin bloquear publicación ni render. No se confunde popularidad
acumulada con crecimiento. No hay integración autenticada con Discovery API;
la selección y escucha final siguen siendo una revisión en TikTok.

Ganancia musical inicial entre -18 y -13 dB según densidad y escucha móvil;
no representa diferencia LUFS contra la voz. No se aplican cambios retroactivos
al video Rust aprobado ni a su borrador en TikTok. Las comparaciones registran
sonido/versión, nivel y resultados disponibles, sin inferir causalidad de una pieza.


### Publicación de videos y relación con artículos

Autorización editorial: noticias se publican al verificar el artículo público;
experiencias se programan a la fecha del artículo o después. Verificar el permalink
público y su estado, no solo la fecha planificada. Si el artículo aún es futuro,
la liberación del video queda pendiente de esa comprobación; programar dos sistemas
por reloj no asegura que WordPress esté disponible. La carga se hace en el Chrome
Datogedon autorizado, separada del redactor, y se verifica en Studio. Un intento
incierto requiere conciliación antes de otro envío.

La URL de TikTok confirmada se vincula en una sección del artículo original,
conservando título, slug y fecha de publicación. No se crea otro post ni una URL
vacía para el video programado. Por ahora la referencia es un enlace ligero:
no añade reproductores ni scripts de terceros al cargar la página. Una futura
biblioteca de videos podrá reutilizar estas relaciones sin duplicar artículos.


### Noticias y paleta de video

La habilidad editorial añade la etiqueta `Noticias` (`noticias`) a `kind=news`,
conservando las otras etiquetas y categorías. También se clasifica el archivo
previo de noticias, sin cambiar URLs ni fechas.

Renderer v6: fondos, paneles, texto e intro/outro neutros. El acento se limita a
la cifra o comparación central; la etiqueta de tema y el progreso son grises.
Se conserva el logo y el mastering. Los maestros ya aprobados no se reeditan.

Noticias usa una entrada rápida de logo/texto, cabecera y barrido horizontal,
con un identificador de dos notas sintetizado localmente. Se mezcla debajo de
la voz, con RMS máximo de un cuarto del de la narración durante ese intervalo,
antes de la normalización final a -16 LUFS. Experiencias conserva la entrada
tranquila, sin identificador sonoro. Ambas duran un segundo sobre voz existente.
Las revisiones se renderizan en otra carpeta; una actualización del renderer
no sobrescribe trabajos ya publicados, programados o en proceso de distribución.

### Distribución automática después del render

`video.distribution.enabled` activa una cola durable en
`videos/distribution/outbox.json`. Tras verificar artículo y MP4, el runtime
registra un trabajo por artículo y despierta `com.datogedon.social-publisher`.
El publicador vuelve a comprobar artículo público, enlace HTTP y hash del maestro;
el artículo no depende de que las plataformas estén disponibles.

Cada plataforma conserva su estado, intentos, URL y prueba de interfaz. No se
requiere aprobación humana por pieza. Un proceso interrumpido se concilia con el
mismo borrador/URL; no se vuelve a cargar automáticamente. Un fallo de identidad
o inicio de sesión queda bloqueado con causa y aviso local. Hay como máximo tres
intentos de conciliación, con plazo persistido de 20 minutos. Las ventanas de
recuperación son a las 06:12, 09:12, 11:12, 13:12, 15:12 y 18:12; no hay sondeo
continuo. El cierre de un trabajo consulta también las nuevas entradas recibidas.

`com.datogedon.social-browser-relay` mantiene una conexión MCP local de Chrome,
con socket Unix privado y permiso 0600. Solo expone herramientas de publicación
y páginas de TikTok, YouTube e Instagram; el operador confirma además la cuenta
concreta en la interfaz. Los archivos y credenciales de sesiones no se exportan.
El perfil se abre mediante el lanzador que valida el correo y Profile 7. Chrome
puede pedir autorización inicial de control o renovar un login: eso no equivale
a una aprobación editorial. El Mac debe estar activo para ejecutar estos procesos.

Las referencias de videos confirmados se añaden al artículo original al cerrar
el trabajo. Un fallo al enlazar no revierte una publicación social; queda pendiente
para conciliación. Los registros históricos de distribución se conservan. Para
pausar nuevas entregas, desactivar `video.distribution.enabled`; no borrar la cola
ni volver a subir publicaciones inciertas.

### Cortos orientados a comprensión y guías extendidas

Los nuevos briefs usan `script_version=2`: una frase inicial de hasta 22 palabras,
con protagonista y beneficio o consecuencia concreta. La primera visual muestra
un flujo, comparación o cifra con respaldo. `flow` permite representar estados,
condición y comprobación sin presentar un esquema como una prueba real.
El cierre conserva la comprobación práctica; la pregunta al público es opcional.

El renderer v7 mantiene narración continua, identidad en grises y el formato
vertical. El outro añade «Sigue a @datogedon». Cuando una guía relacionada está
publicada y su canal y visibilidad fueron verificados, muestra «Guía completa en
YouTube»; los subtítulos se colocan debajo para evitar superponerlos al texto.
El catálogo privado `videos/extended-catalog.json` contiene solo referencias
públicas verificadas. El runtime entrega ese catálogo al redactor. El padre
resuelve `extended_post_id`, añade el enlace al caption y descarta referencias
sin publicación o identidad confirmadas. El publicador configura además el video
relacionado nativo en YouTube cuando corresponde.

`extended_video.py` genera guías seleccionadas en 1920×1080, con capítulos,
diagramas originales animados y narración existente sin pausas de marca. Verifica
duración, cantidad de fotogramas y mastering. El guion y la evidencia quedan en el
estado privado; las referencias de la guía completa y del Short pueden coexistir
en el mismo artículo sin sustituir las publicaciones anteriores.

La entrega AAC del renderer v8 usa voz centrada en estéreo con paneo de potencia
constante: conserva la energía integrada y evita los picos observados con el
codificador mono. Se mantienen -16 LUFS como objetivo y la comprobación del AAC
final a un máximo de -1 dBTP. La regresión se verificó con los dos audios reales
que habían fallado, sin generar nuevamente las voces. El registro de uso TTS se
escribe antes de codificar para conservarlo si falla una comprobación posterior.
Las guías con `youtube-publication.json` confirmado no se renderizan de nuevo en
la misma carpeta; las revisiones tienen su propia salida.


### Reservas didácticas de la tarde

Los ciclos existentes de 13, 15 y 18 pueden seleccionar una guía reservada en el
estado privado `private/afternoon-plan.json`, cuando `afternoon_guides.enabled`
está activo en la configuración. Cada elemento contiene `cycle_key`, `slot` con
zona horaria, `editorial_id`, título, alcance, materiales y fuentes candidatas.
Solo se selecciona la coincidencia exacta; no hay ráfagas para horarios vencidos.
Fuera de las reservas se conserva el flujo anterior de experiencias. Mantener
`publication_schedule.catch_up=true` mientras se necesiten las tres ventanas.

El runtime entrega `private/guide-context.json` y usa `guide-task.txt`, con búsqueda
web habilitada y sin recolectar ni leer sesiones privadas. Las guías usan voz
educativa, sin inventar vivencias o intervención humana. La API actual recibe
`kind=experience` por compatibilidad; la cola identifica `content_type=guide`,
el autor de noticias queda excluido y el video muestra «Guías de desarrollo».
No se añade una nueva taxonomía automáticamente ni se cambian rutas del sitio.

Una reserva es un encargo, no un post ya escrito ni programado en WordPress.
La fuente de publicación es la cola conciliada con WordPress. Un borrador conserva
su identidad; una identidad ya publicada/programada detiene el ciclo para evitar
duplicados. Los fallos mantienen el horario y requieren revisión, sin reintento
ciego. Las referencias candidatas se comprueban durante la redacción.

Cada guía requiere pasos, criterio de comprobación, fuentes y al menos una imagen
interior con alt, además de la portada. Objetivo 1–2 recursos que enseñen, legibles
en móvil. Diagramas propios y capturas públicas atribuidas; créditos no sustituyen
licencias. Se pueden subir figuras con upload-thumbnail y claves independientes.
Los precios se consultan en fuentes oficiales el mismo día, con moneda, unidad,
fecha y supuestos. Videos externos solo si aportan una demostración pertinente;
los videos propios largos no son obligatorios ni se prometen si no existen.
`check-post.py --kind guide` acepta 400–1200 palabras y verifica imagen interior;
la revisión editorial comprueba utilidad, derechos, pasos, fuentes y precios.
El padre vuelve a verificar la publicación y su correspondencia con la reserva.
La generación y distribución del corto continúan en el flujo autorizado existente.

## Fines de semana y resumen semanal
Sábado/domingo se buscan novedades en las mismas ventanas, pero solo se publican
acontecimientos extraordinarios verificados. news-review.json requiere
weekend_exception con tipo, urgencia, fuente primaria e independiente; el verificador
de borradores y el coordinador revisan esta evidencia. Sin excepción procede
no_story, sin rellenar cuota. Las acusaciones o noticias inciertas siguen retenidas.
Resumen horizontal: compilar viernes18:30 y programar enYouTube sábado09:00; no
crear otro post. Ejecutor separado en el motor ts_datogedon_video, con respaldo
sábado08:00/09:00 y exclusión mutua con el publicador diario.
