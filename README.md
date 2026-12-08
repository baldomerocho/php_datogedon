# Datogedon

Código propio del blog [datogedon.com](https://datogedon.com): tema WordPress,
estructura editorial, SEO y capacidades de publicación MCP.

## Contenido

- `theme/datogedon-reader`: tema de lectura, navegación, perfiles y relacionados.
- `mu-plugins/datogedon-site.php`: identidad, schema, categorías y estructura editorial.
- `plugins/datogedon-editorial-mcp`: borradores, programación y medios por MCP.
- `tests`: comprobaciones de estructura HTTP y comportamiento en navegador.
- `scripts`: inventario de rutas, comparación y despliegue con recuperación.

No contiene WordPress core, credenciales, datos de usuarios, base de datos,
conversaciones de asistentes ni el archivo de publicaciones. El sitio y su contenido
se administran separadamente. La licencia del código no concede derechos sobre las
publicaciones, fotografías o marcas del sitio.

## Instalación y configuración

Requiere WordPress 6.9+, PHP 8.3+, Rank Math y el generador XML de sitemaps
existente. Copiar el tema a `wp-content/themes`, el MU-plugin a `wp-content/mu-plugins`
y la integración editorial a `wp-content/plugins`. No sustituir `wp-config.php`.

Activar el tema y ejecutar explícitamente `wp datogedon configure --owner=ID` con
un autor humano existente. Este comando configura las páginas y el menú editoriales;
sus textos se mantienen en el código. No cambia categorías ni la estructura de
permalinks de los artículos. Las rutas históricas de categorías sin `/category/`
redirigen a la versión canónica.

La configuración editorial no se ejecuta en cada petición. Los perfiles humanos
conservan sus logins; el nombre público y la biografía se configuran en WordPress.
El sitemap público se conserva en `/sitemap.xml`; Rank Math emite el JSON-LD y
el MU-plugin normaliza la identidad y las migas estructuradas.

## Comprobación

```sh
find theme mu-plugins plugins tests scripts -name '*.php' -print0 | xargs -0 -n1 php -l
python3 scripts/check-public-source.py
wp eval-file scripts/route-inventory.php > /ruta/privada/routes.json
python3 tests/seo.py https://tu-sitio.example /ruta/privada/routes.json
npm ci
npx playwright install chromium
SITE_URL=https://tu-sitio.example npm run test:browser
```

Los tests HTTP no certifican indexación ni resultados enriquecidos de Google.
Las métricas de laboratorio no sustituyen datos de campo Core Web Vitals.

## CI/CD

GitHub Actions valida PHP, instala WordPress con datos sintéticos en una base
efímera, compara rutas, comprueba SEO y prueba escritorio/móvil. El paquete generado
por el runner hospedado es inmutable por SHA de commit y tiene SHA-256.

Solo los pushes a `main` o ejecuciones manuales autorizadas de `main` llegan al
runner dedicado de despliegue. PRs y forks se ejecutan en runners hospedados y
no reciben acceso al host. El runner de producción descarga el paquete, valida
su digest y aplica únicamente el tema y extensiones de esta aplicación.

Los runners existentes están registrados en otros repositorios. Su ámbito de
GitHub no permite compartirlos con este repositorio personal; no se trasladó
ningún proyecto ni se modificaron runners ajenos.

Cada versión del tema queda en una carpeta nueva. Se conserva el tema anterior,
se registra una copia privada de las opciones afectadas y se comprueban las rutas
publicadas y la salud pública. Un fallo restaura código y configuración. El servidor
no compila imágenes ni reconstruye WordPress, y no reinicia otras aplicaciones.

El instalador privilegiado requiere `/etc/datogedon-deploy.json`, fuera de Git,
con `site_root`, `public_url`, `private_root`, `site_user`, `owner_id`, `owner_name`
y `owner_description`. El usuario del runner solo puede invocar el comando de
despliegue restringido. Los diarios y las copias de opciones nunca son artefactos públicos.

`workflow_dispatch` permite `exercise_rollback`: despliega el paquete y provoca
un fallo de comprobación para verificar la restauración. `[skip deploy]` en un
commit mantiene CI sin desplegar; no omite las validaciones.

## Autores

El registro público permanece desactivado. Las propuestas llegan por Contacto,
se preparan como borradores y se revisan antes de programarlas. Un colaborador
no tiene permiso de publicación; un editor gestiona la revisión y los medios.

## Licencia

GPL-2.0-or-later para el código propio. El tema parte del tema personalizado
Datogedon Reader existente; se mantienen sus créditos. WordPress y los plugins
de terceros conservan sus respectivas licencias y no se incluyen aquí.

## Analítica

La integración amplía el Matomo existente con navegación, búsquedas, progreso de
lectura y colaboración. Consulta [el catálogo de eventos y su validación](docs/analytics.md).
La API de informes se consulta con `scripts/matomo-audit.py`, usando un archivo
privado local; ningún token forma parte del sitio ni del repositorio.

## Publicación diaria

El ejecutor local, la conciliación de cola y los avisos están en `editorial/`.
El servidor ejecuta WP-Cron mediante un timer propio. Consulta
[operación y recuperación editorial](docs/editorial-automation.md). La evidencia
privada y las conversaciones quedan fuera de este repositorio.

El índice nativo de artículos, la compatibilidad de anclas y la recuperación de
TOC+ se documentan en [tabla de contenido](docs/table-of-contents.md).


## Portada editorial

La primera página conserva los 12 resultados de la consulta principal y añade
selecciones independientes: cuatro noticias (etiqueta `noticias` o
`_datogedon_kind=news`) y tres experiencias, aunque hayan quedado fuera de esa
primera página. Las consultas son acotadas, solo incluyen entradas públicas sin
contraseña y no alteran el archivo paginado ni el post global. Los IDs repetidos
se eliminan dentro del home. Una experiencia destacada puede seguir apareciendo
en su posición original del archivo: las páginas del archivo no se desplazan.

El menú incluye Noticias en su archivo de etiqueta existente. La cabecera y los
textos auxiliares se reducen a orientación útil. Los temas destacados siguen un
orden editorial y utilizan únicamente categorías existentes con contenido; el
directorio completo permanece enlazado. No se renombra ninguna URL.

`home.css` solo se carga en la primera página del blog. Las nuevas tarjetas
conservan `Navigation/article_open` en Matomo con etiquetas `post:ID`; no se
registran titulares ni búsquedas como etiquetas de eventos. Los archivos,
artículos, comentarios y URLs conservan sus plantillas y estructura.

CI comprueba composición completa sin duplicados, estados vacíos, conservación
del post global, móvil/escritorio, temas claro/oscuro, navegación sin JavaScript
y continuidad entre páginas mediante `tests/home.php` y `tests/home-ui.cjs`.

### Noticias e identidad editorial

`Datogedon Site` adapta el JSON-LD de Rank Math después de conectar sus entidades.
Una entrada con `_datogedon_kind=news` o etiqueta `noticias` se describe como
`NewsArticle`; las demás entradas conservan `BlogPosting`. Juan Pax (cuenta con
slug `juan`) es una organización editorial perteneciente a Datogedon. El editor
es Datogedon y las firmas personales conservan su tipo `Person`. No cambia
contenido, fechas, autores asignados ni permalinks de las entradas.

`/news-sitemap.xml` incluye hasta 1.000 noticias públicas de las últimas 48 horas
según su fecha original en UTC. Excluye contraseñas, `noindex` y canonical hacia
otra URL; responde sin caché para que las URLs caduquen sin esperar otra publicación.
El índice del plugin XML Sitemap Generator y `robots.txt` anuncian este mapa.
Rank Math sigue siendo el proveedor de schema y su sitemap no se activa.
Las pruebas `tests/news.php` y `tests/news-ui.cjs` verifican la ventana temporal,
exclusiones, identidad corporativa y convivencia real con ambos plugins.

### Lectura, traducciones y contexto editorial

`Datogedon Site` conserva la selección de relacionados (`_datogedon_related_ids`, hasta tres IDs), el idioma (`_datogedon_language`, `es`/`en`), las relaciones recíprocas de traducción (`_datogedon_translation_id`) y el contexto opcional de fechas (`_datogedon_key_dates`, líneas `fecha | hecho`). Las actualizaciones sustanciales usan `_datogedon_update_note` y `_datogedon_update_at` (epoch UTC); corregir una errata no genera una actualización editorial automática. El editor incluye estos campos salvo el enlace de traducciones, que se configura mediante metadatos recíprocos tras comprobar ambos artículos.

Los listados en español omiten versiones marcadas `en`; las URLs directas, los feeds y los sitemaps permanecen disponibles. Las traducciones públicas enlazadas declaran alternates recíprocos y conservan canonical propio. El fallback de relacionados prioriza etiquetas específicas, excluye las etiquetas genéricas de noticias/IA y no utiliza la categoría general de IA como única relación.

El bloque de suscripción reutiliza el formulario MC4WP y su confirmación. Matomo registra `Newsletter` / `view`, `start`, `submit`, `request_received` y `error`, con ubicación fija `home`/`article`, sin correos ni texto introducido. `request_received` no significa suscripción confirmada. La configuración crea una política de privacidad solo si no hay una asignada; su página y opción forman parte del journal de rollback.
