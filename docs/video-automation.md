# Videos informativos locales

La producción corre en esta Mac, separada de la publicación en TikTok. Genera
borradores verticales 1080×1920, H.264/AAC, 30 fps, voz Gemini en español latino, gráficos
originales y subtítulos medidos por la duración de cada fragmento de narración.
No hay música, avatar ni clonación de voz. La información procede del artículo
público, con fecha real y créditos. Cada cifra lleva su alcance en pantalla.

Requiere FFmpeg con libass, una fuente Arial instalada en macOS y el entorno
Python aislado descrito por `editorial/video-requirements.txt` (solo Pillow).
La voz se genera con Gemini 3.8 Flash TTS, preset Algieba y estilo cálido de
narración tecnológica. El montaje y los subtítulos siguen en la Mac. Se retiraron
Piper y el modelo local rechazado por el usuario.

Las claves se leen únicamente de un dotenv privado con permisos 600, fuera de Git.
`PUBLIC_APIKEY` tiene prioridad; `APIKEY` es respaldo autorizado solo si la primera
responde HTTP 429. Un RetryInfo corto permite un reintento acotado de la primera;
si sigue agotada, se usa la segunda durante ese render. Errores de autenticación,
permisos, modelo, servidor o conexión NO cambian a la clave de pago. Un timeout
incierto no se repite automáticamente. El nombre de la variable no garantiza por
sí solo el estado de facturación del proyecto de Google.

Los audios se cachean por texto/modelo/voz/estilo. Reintentar un montaje aprovecha
las locuciones existentes. `tts-usage.json` registra el slot usado y contadores,
nunca las claves ni cuerpos de error del proveedor. Solo se envía el guion basado
en el artículo ya público. Los headers autenticados no se redirigen a otro host.

Configuración privada `video`: enabled, python, tts, output_dir, state_dir,
account. Noticias hereda solo esta configuración técnica desde el estado principal.
Tras publicar, el redactor prepara `private/video-brief-ID.json` y el padre
registra un trabajo por artículo. Los resultados quedan `ready_for_review`, nunca
publicados. Si falta el guion o falla el montaje, el artículo sigue publicado y
el trabajo queda pendiente/fallido; no se repite la publicación del artículo.
No hay sondeo constante ni un servicio nuevo por video.

```sh
/path/to/video-venv/bin/python editorial/video.py \
  --brief /private/video-brief-ID.json \
  --output /local/video-ID \
  --tts-config /private/gemini-voice-config.json
```

Salida: video.mp4, cover.jpg, subtitles.srt, caption.txt y manifest.json (fuentes,
modelo/voz, duración, hash y estado). Los WAV y guiones quedan locales. No guardar
conversaciones, credenciales, modelos ni renderizados en el repositorio público.

La cuenta solicitada es @datogedon. Metricool MCP es una opción por conectar;
no se ha autorizado una sesión ni publicado contenido en TikTok. Su documentación
indica MCP en Free y publicación TikTok, sujetos al límite del plan. Un usuario
público de TikTok no sustituye OAuth. Verificar cuenta, límites, metadatos y
requisitos de publicación al conectar; no crear un bot privado que eluda la
revisión de TikTok Direct Post. No habilitar publicación automática desde este
renderizador: solo produce material local para revisión.

## Plantilla de marca y voz para móviles

Secuencia: gancho → intro de **30 fotogramas / 1 segundo** con logo y título de
la serie → contenido → logo y «Comparte» durante los últimos 3 segundos de la
narración. La intro incorpora un segundo de silencio, sin cortar frases ni añadir
música. El outro sustituye la imagen final y no añade silencio al final del video.
Los subtítulos posteriores al gancho se desplazan junto con el audio de la intro.

`video.branding` configura enabled, logo_path, intro_seconds=1, outro_seconds=3 y
series_titles (news/experience). El PNG del usuario se conserva sin redibujar ni
recolorear y se coloca sobre una tarjeta blanca. Vive fuera de Git, en una ruta
accesible para macOS; no depender de Descargas protegidas. Si falta el logo, el
trabajo queda fallido en vez de fingir una versión terminada. El hash del logo
forma parte de la identidad del render para detectar cambios de marca.

Masterización de voz: filtro de graves a 70 Hz, compresión ligera 1.8:1, medición
y normalización EBU R128 en dos pasadas a -16 LUFS con techo de -1.5 dBTP. Se mide
de nuevo el AAC final; se rechaza si se desvía más de 1 LU o supera -1 dBTP.
Son objetivos de este preset, no una garantía de volumen idéntico en todo teléfono.
`audio-mastering.json` conserva los valores medidos; `manifest.json` guarda las
fases y su número de fotogramas. La voz no se vuelve a generar si sigue en caché.


Las entradas se componen con Pillow y se envían como fotogramas RGB a FFmpeg;
no requieren Remotion, navegador ni servicios de generación adicionales. Títulos
y paneles entran con desplazamiento corto y opacidad; comparaciones, bloques y
etiquetas se escalonan. Cifras y conclusiones reciben un pulso suave de escala,
sin alterar sus valores ni animar contadores que puedan confundirse con mediciones.
El contexto y la fuente permanecen en pantalla. Cada escena se estabiliza antes
de 1,05 segundos y luego permanece quieta para leer. Los bumpers conservan sus
30 fotogramas de intro y la duración de outro, con entradas más rápidas.
`manifest.json.motion` identifica el preset y la revisión del render invalida
los videos anteriores de la cola. La salida se valida por fotogramas del stream,
no solamente por la duración del contenedor.

Criterio editorial del gancho: protagonista reconocible + acción en los primeros
1–2 segundos; después, dato curioso y matiz. El titular presenta la cifra desde
la entrada, con el alcance visible. Introducir la jerga después del gancho.
La duración total del gancho puede ser mayor: no acelerar la voz para comprimir
una explicación completa en dos segundos ni usar rumores como curiosidad.

## Entradas de listas con sonido — 5dic2026
El generador diario usa entradas por elemento, separadas por8frames (30fps),
para listas de contexto y paneles de comparación/flujo. Solo se animan elementos
que existen. Un toque original de105ms acompaña el mismo frame; no añade duración
ni música. El código calcula las marcas visuales y de audio desde la misma función.
Mezcla antes de compresión/master−16LUFS y verifica el AAC. Ident/outro no disparan
toques de listas. color destacado teal#0E7C7B, con base gris/plateada.
En el motorRemotion compartido, ListItem.tsx provee la misma dirección visual,
con su propio assetsonoro; el render debe conservar Audio o exportarlo como stem.

## Subtítulos comunes — 5dic2026
La referencia esLaravelRust: frases de hasta6palabras y resaltado de palabra
activa. Color#79DED3 soloen subtítulos, sobre tarjeta#0c0d0f/234alpha, ArialBold43,
área segura izquierda84/derecha150/top1448. El teal gráfico#0E7C7B no cambia.
RemotionusaAnimatedCaptions; el generadordiario pintael mismotratamientoporframe
con video_captions.py. Usa tiempos medidos de cada fragmentoTTS y distribuye palabras
dentrodelgrupo; no afirma alineaciónASRindividual. Los SRT exportados conservan
las mismas frases y palabras. Los archivos y publicaciones existentes se preservan.

Colores por tecnología (5dic2026): mantener base gris; Rust rojo/anaranjado, PHP lila,
Node verde, TypeScript azul, Claude naranja, Gemini secuencia Google y Facebook azul.
Son acentos editoriales adaptados, no una reproducción de manuales oficiales. Los
subtítulos usan variantes claras y solo resaltan la palabra activa; fuera de los
nombres de marca conservan el teal claro. No teñir la escena completa.

Logos transparentes (5dic2026): las tarjetas de marca ya no dibujan el panel
blanco. Configurar video.branding.logo_path con la variante PNG clara transparente
para los fondos oscuros de este motor. Los SVG vectorizados y las variantes
clara/oscura están en Movies/{Datogedon,delEmperador}/brand/vector; los originales
se conservan. Remotion usa BrandLogo inline y selecciona color según el fondo
local. La variante adaptive.svg hereda currentColor cuando se inserta inline; un
img externo debe usar logo-light.svg o logo-dark.svg.

Recuperación de publicaciones parciales (5dic2026): sin mínimo técnico de20s;
la duración debe ser positiva, finita y<=150s, manteniendo validaciones narrativas,
audio, encuadre y secuencia. No añadir silencio ni relleno para cruzar un umbral.
El monitor lee el ledger atómico sin tomar cycles.lock y corre al minuto05.
Un fallo de video/encolado produce status partial y salida no exitosa; conserva
la constancia del artículo con media_pending. El reintento reanuda solo medios,
sin otra investigación ni artículo. Máximo3intentos de un ciclo parcial.
