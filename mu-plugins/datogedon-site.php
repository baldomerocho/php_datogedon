<?php
/**
 * Plugin Name: Datogedon Site
 * Description: Identidad, navegación y estructura editorial independientes del tema.
 * Version: 1.4.0
 * License: GPL-2.0-or-later
 */
defined('ABSPATH') || exit;

function datogedon_category_url($term) {
    if (is_numeric($term)) $term = get_term((int) $term, 'category');
    if (!$term || is_wp_error($term)) return home_url('/');
    $slugs = array();
    foreach (array_reverse(get_ancestors($term->term_id, 'category', 'taxonomy')) as $id) {
        $parent = get_term($id, 'category');
        if ($parent && !is_wp_error($parent)) $slugs[] = $parent->slug;
    }
    $slugs[] = $term->slug;
    return home_url('/category/' . implode('/', $slugs) . '/');
}
add_filter('category_link', function ($url, $id) { return datogedon_category_url($id); }, 100, 2);

add_action('template_redirect', function () {
    if (is_admin() || is_feed() || is_preview()) return;
    $path = rawurldecode(parse_url(isset($_SERVER['REQUEST_URI']) ? $_SERVER['REQUEST_URI'] : '/', PHP_URL_PATH));
    if (is_category()) {
        $url = datogedon_category_url(get_queried_object());
        if (is_paged()) $url .= user_trailingslashit('page/' . (int)get_query_var('paged'), 'paged');
        if (untrailingslashit($path) !== untrailingslashit(parse_url($url, PHP_URL_PATH))) {
            wp_safe_redirect($url, 301, 'Datogedon'); exit;
        }
    }
    if (is_404()) {
        $redirects = get_option('datogedon_category_redirects', array());
        $key = '/' . trim($path, '/') . '/';
        if (isset($redirects[$key])) { wp_safe_redirect(home_url($redirects[$key]), 301, 'Datogedon'); exit; }
        if (preg_match('~^(.*?/)((?:page/[1-9][0-9]*|feed(?:/(?:rss2|rss|atom|rdf))?)/)$~', $key, $match) && isset($redirects[$match[1]])) {
            wp_safe_redirect(home_url($redirects[$match[1]] . $match[2]), 301, 'Datogedon'); exit;
        }
    }
});
add_filter('rank_math/frontend/canonical', function ($url) {
    return is_category() && !is_paged() ? datogedon_category_url(get_queried_object()) : $url;
});

// This plugin echoes sitemap directives after core has filtered robots.txt.
// Keep the XML generator; let our single robots filter own its declaration.
add_action('init', function () {
    remove_action('do_robots', array('GoogleSitemapGeneratorLoader', 'call_do_robots'), 100);
}, 100);
add_filter('robots_txt', function ($text, $public) {
    if (!$public) return $text;
    $text = preg_replace('/^\s*Sitemap:[^\r\n]*(?:\r?\n|$)/mi', '', $text);
    return rtrim($text) . "\n\nSitemap: " . home_url('/sitemap.xml') . "\nSitemap: " . home_url('/news-sitemap.xml') . "\n";
}, 100, 2);

function datogedon_primary_category($post_id) {
    $primary = (int) get_post_meta($post_id, 'rank_math_primary_category', true);
    if ($primary && has_term($primary, 'category', $post_id)) return get_term($primary, 'category');
    $categories = get_the_category($post_id);
    if (!$categories) return null;
    // WordPress's existing permalink is authoritative; match its category path.
    $path = parse_url(get_permalink($post_id), PHP_URL_PATH);
    foreach ($categories as $category) {
        if (strpos($path, '/' . $category->slug . '/') !== false) return $category;
    }
    return $categories[0];
}

add_filter('rank_math/json_ld', function ($data) {
    foreach ($data as &$node) {
        if (!is_array($node)) continue;
        $types = isset($node['@type']) ? (array) $node['@type'] : array();
        if (in_array('WebSite', $types, true)) $node['name'] = get_bloginfo('name');
        if (is_author() && in_array('CollectionPage', $types, true)) {
            $node['@type'] = 'ProfilePage';
            $node['mainEntity'] = array('@id'=>datogedon_author_entity(get_queried_object_id())['@id']);
        }
        if (isset($node['@id']) && $node['@id'] === home_url('/#person')) {
            $owner = get_user_by('id', (int) get_option('datogedon_owner_user_id', 0));
            if ($owner) {
                $node['@type'] = 'Person';
                $node['name'] = $owner->display_name;
                $node['url'] = get_author_posts_url($owner->ID);
            }
        }
        if (is_single() && in_array('Person', $types, true) && isset($node['@id']) && strpos($node['@id'], '#author') !== false) {
            $node['url'] = get_author_posts_url((int) get_post_field('post_author', get_queried_object_id()));
        }
        if (is_page() && (in_array('Article', $types, true) || in_array('BlogPosting', $types, true))) {
            unset($node['@type']);
        }
        if (is_page() && in_array('WebPage', $types, true)) {
            $node['@type'] = is_page('acerca-de') ? 'AboutPage' : (is_page(array('temas','experiencias-con-ia')) ? 'CollectionPage' : (is_page('contacto') ? 'ContactPage' : 'WebPage'));
        }
    }
    unset($node);
    if (is_author()) {
        $author = get_queried_object();
        $data['datogedon_author'] = datogedon_author_entity($author->ID);
    }
    if (is_single() || is_page() || is_category()) {
        $items = array(array('@type'=>'ListItem','position'=>1,'name'=>'Inicio','item'=>home_url('/')));
        if (is_single()) {
            $category = datogedon_primary_category(get_queried_object_id());
            if ($category) $items[] = array('@type'=>'ListItem','position'=>count($items)+1,'name'=>$category->name,'item'=>datogedon_category_url($category));
        }
        $label = is_category() ? single_cat_title('',false) : get_the_title(get_queried_object_id());
        $url = is_category() ? datogedon_category_url(get_queried_object()) : get_permalink(get_queried_object_id());
        $items[] = array('@type'=>'ListItem','position'=>count($items)+1,'name'=>$label,'item'=>$url);
        $id = $url . '#breadcrumb';
        foreach ($data as $key => &$node) {
            if (!is_array($node)) continue;
            $types = isset($node['@type']) ? (array)$node['@type'] : array();
            if (in_array('BreadcrumbList',$types,true)) unset($data[$key]);
            if (array_intersect(array('WebPage','AboutPage','CollectionPage','ContactPage'), $types)) $node['breadcrumb'] = array('@id'=>$id);
        }
        unset($node);
        $data['datogedon_breadcrumb'] = array('@type'=>'BreadcrumbList','@id'=>$id,'itemListElement'=>$items);
    }
    // Static pages are not articles; keep their page and identity nodes.
    foreach ($data as $key => $node) {
        if (is_array($node) && !isset($node['@type']) && isset($node['headline'])) unset($data[$key]);
    }
    return datogedon_news_schema($data);
// Rank Math connects entities at priority 99; apply editorial identities last.
}, 1000);

function datogedon_home_social_image($url) {
    return (is_front_page() || is_home()) ? get_template_directory_uri().'/assets/social.png' : $url;
}
add_filter('rank_math/opengraph/facebook/image','datogedon_home_social_image');
add_filter('rank_math/opengraph/twitter/image','datogedon_home_social_image');

function datogedon_post_language($id) {
    return get_post_meta($id,'_datogedon_language',true)==='en'?'en':'es';
}
function datogedon_privacy_content() {
    return '<p>Datogedon es un sitio de tecnología bajo la responsabilidad editorial de Baldomero Cho. Para consultas sobre tus datos, utiliza <a href="/contacto/">Contacto</a>.</p><h2>Boletín</h2><p>Si te suscribes, facilitamos tu dirección de correo a Mailchimp para confirmar el alta y enviarte el boletín de Datogedon. La suscripción requiere confirmación por correo. Puedes darte de baja mediante el enlace incluido en cada envío y solicitar la eliminación de tus datos desde Contacto.</p><p>Mailchimp trata los datos del boletín en su infraestructura, que puede estar fuera de tu país. Consulta su <a href="https://www.intuit.com/privacy/statement/">política de privacidad</a>.</p><h2>Comentarios</h2><p>WordPress guarda el comentario, el nombre, el correo y datos técnicos como la dirección IP y el navegador para gestionar la conversación y la moderación. El nombre y el comentario pueden hacerse públicos; el correo no se muestra. Si marcas la opción de recordar tus datos, el navegador los conserva en cookies para tu siguiente comentario. Puedes solicitar la retirada de tus comentarios desde Contacto.</p><h2>Estadísticas y preferencias</h2><p>Usamos Matomo para conocer las páginas visitadas y las interacciones con la navegación, los artículos y los formularios. Los eventos de suscripción registran acciones y resultados, sin incluir el correo ni el texto introducido. El sitio también conserva preferencias de interfaz, como el tema claro u oscuro. Puedes gestionar las cookies y el almacenamiento desde tu navegador.</p><h2>Recursos y enlaces externos</h2><p>El diseño solicita tipografías a Google Fonts; esa conexión transmite datos técnicos como la dirección IP. Los artículos enlazan a fuentes y plataformas de video externas, cuyos servicios aplican sus propias políticas cuando los visitas.</p><h2>Conservación y solicitudes</h2><p>Los comentarios y los registros necesarios para administrar el sitio se conservan mientras sean útiles para esa finalidad. El correo del boletín se utiliza mientras mantengas la suscripción; al darte de baja, Mailchimp puede conservar un registro de exclusión para evitar nuevos envíos. Puedes solicitar acceso, corrección o eliminación desde Contacto.</p>';
}
function datogedon_update_note($id) {
    $note=trim((string)get_post_meta($id,'_datogedon_update_note',true));
    $utc=(int)get_post_meta($id,'_datogedon_update_at',true);
    if(!$note || !$utc || $utc>time())return '';
    return '<aside class="article-update"><p><strong>Actualizado <time datetime="'.esc_attr(gmdate('c',$utc)).'">'.esc_html(wp_date('j M Y · H:i T',$utc)).'</time></strong></p><p>'.esc_html($note).'</p></aside>';
}
add_action('add_meta_boxes_post',function(){
    add_meta_box('datogedon-reading','Lectura y contexto editorial',function($post){
        wp_nonce_field('datogedon_reading','datogedon_reading_nonce');
        echo '<p><label>Idioma <select name="datogedon_language"><option value="es"'.selected(datogedon_post_language($post->ID),'es',false).'>Español</option><option value="en"'.selected(datogedon_post_language($post->ID),'en',false).'>English</option></select></label></p>';
        echo '<p><label>Lecturas relacionadas (hasta 3 IDs, separados por comas)<input class="widefat" name="datogedon_related_ids" value="'.esc_attr(implode(',',wp_parse_id_list(get_post_meta($post->ID,'_datogedon_related_ids',true)))).'"></label></p>';
        echo '<p><label>Nota de actualización sustancial<textarea class="widefat" name="datogedon_update_note" maxlength="600">'.esc_textarea(get_post_meta($post->ID,'_datogedon_update_note',true)).'</textarea></label></p>';
        $at=(int)get_post_meta($post->ID,'_datogedon_update_at',true);
        echo '<p><label>Fecha de esa actualización (zona del sitio)<input type="datetime-local" name="datogedon_update_at" value="'.esc_attr($at?wp_date('Y-m-d\TH:i',$at):'').'"></label></p>';
        echo '<p><label>Fechas clave (una línea por hito: fecha | descripción)<textarea class="widefat" name="datogedon_key_dates" rows="4" maxlength="1500">'.esc_textarea(get_post_meta($post->ID,'_datogedon_key_dates',true)).'</textarea></label></p><p class="description">Opcional. Usa fechas comprobadas. Los cambios de redacción no requieren una nota de actualización.</p>';
    },'post','normal');
});
add_action('save_post_post',function($id){
    if((defined('DOING_AUTOSAVE') && DOING_AUTOSAVE) || wp_is_post_revision($id) || !current_user_can('edit_post',$id))return;
    if(!isset($_POST['datogedon_reading_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['datogedon_reading_nonce'])),'datogedon_reading'))return;
    if(isset($_POST['datogedon_language']) && in_array($_POST['datogedon_language'],array('es','en'),true))update_post_meta($id,'_datogedon_language',$_POST['datogedon_language']);
    if(isset($_POST['datogedon_related_ids']))update_post_meta($id,'_datogedon_related_ids',array_slice(array_values(array_diff(wp_parse_id_list(wp_unslash($_POST['datogedon_related_ids'])),array($id))),0,3));
    foreach(array('update_note'=>600,'key_dates'=>1500) as $field=>$limit)if(isset($_POST['datogedon_'.$field]))update_post_meta($id,'_datogedon_'.$field,mb_substr(sanitize_textarea_field(wp_unslash($_POST['datogedon_'.$field])),0,$limit));
    if(isset($_POST['datogedon_update_at'])){
        $raw=sanitize_text_field(wp_unslash($_POST['datogedon_update_at']));
        $date=DateTimeImmutable::createFromFormat('!Y-m-d\TH:i',$raw,wp_timezone());
        if($raw==='')delete_post_meta($id,'_datogedon_update_at');
        elseif($date && $date->format('Y-m-d\TH:i')===$raw && $date->getTimestamp()<=time())update_post_meta($id,'_datogedon_update_at',$date->getTimestamp());
    }
});
function datogedon_key_dates($id) {
    $rows=array();
    foreach(explode("\n",(string)get_post_meta($id,'_datogedon_key_dates',true)) as $line){
        $parts=array_map('trim',explode('|',$line,2));
        if(count($parts)===2 && $parts[0]!=='' && $parts[1]!=='')$rows[]='<li><strong>'.esc_html($parts[0]).'</strong><span>'.esc_html($parts[1]).'</span></li>';
        if(count($rows)===6)break;
    }
    return $rows?'<aside class="key-dates" aria-label="Fechas clave"><h2>Fechas clave</h2><ol>'.implode('',$rows).'</ol></aside>':'';
}
function datogedon_spanish_query($args) {
    $language=array('relation'=>'OR',array('key'=>'_datogedon_language','compare'=>'NOT EXISTS'),array('key'=>'_datogedon_language','value'=>'en','compare'=>'!='));
    $args['meta_query']=empty($args['meta_query'])?$language:array('relation'=>'AND',$args['meta_query'],$language);
    return $args;
}
function datogedon_translation($id) {
    $other=get_post(absint(get_post_meta($id,'_datogedon_translation_id',true)));
    return $other && $other->ID!=(int)$id && $other->post_type==='post' && $other->post_status==='publish' && !$other->post_password && (int)get_post_meta($other->ID,'_datogedon_translation_id',true)===(int)$id && datogedon_post_language($other->ID)!==datogedon_post_language($id)?$other:null;
}
add_filter('language_attributes',function($attributes){
    if(is_singular('post') && datogedon_post_language(get_queried_object_id())==='en')$attributes=preg_replace('/\blang="[^"]*"/','lang="en"',$attributes);
    return $attributes;
});
add_action('wp_head',function(){
    if(!is_singular('post') || !($other=datogedon_translation(get_queried_object_id())))return;
    foreach(array(get_post(),$other) as $post)echo '<link rel="alternate" hreflang="'.esc_attr(datogedon_post_language($post->ID)).'" href="'.esc_url(get_permalink($post)).'">'."\n";
},3);
add_filter('rank_math/opengraph/facebook/locale',function($locale){return is_singular('post') && datogedon_post_language(get_queried_object_id())==='en'?'en_US':$locale;});
add_action('pre_get_posts', function ($query) {
    if (!is_admin() && $query->is_main_query() && !$query->is_feed() && ($query->is_home() || $query->is_archive() || $query->is_search())) {
        if(!$query->is_search())$query->set('posts_per_page',12);
        $args=datogedon_spanish_query(array('meta_query'=>$query->get('meta_query')));
        $query->set('meta_query',$args['meta_query']);
    }
});

add_shortcode('datogedon_topics', function () {
    $terms = get_terms(array('taxonomy' => 'category', 'hide_empty' => true, 'orderby' => 'count', 'order' => 'DESC'));
    if (is_wp_error($terms)) return '';
    $groups=array('IA'=>array('inteligencia-artificial','ia'),'Desarrollo web'=>array('web','frameworks','php','laravel','javascript','go','cms'),'Desarrollo móvil'=>array('desarrollo-movil','flutter','android','ios','tiendas-de-aplicaciones','play-store','appstore','appgallery','swift-ui','ui-kit','fvm'),'WordPress'=>array('wordpress','woocommerce','wp-cli','plugins'),'Infraestructura y datos'=>array('servidores','cloud-hosting','docker','nginx','bases-de-datos','mysql','mariadb','pocketbase'),'Herramientas y sistemas'=>array('herramientas','entornos-de-desarrollo','localhost','sistemas-operativos','macos','macos-silicon','linux','windows','edicion-de-video','final-cut','sony-vegas'));
    $buckets=array();$assigned=array();
    foreach($groups as $label=>$slugs)foreach($terms as $term)if(in_array($term->slug,$slugs,true) && (int)$term->count>0){$buckets[$label][]=$term;$assigned[$term->term_id]=true;}
    foreach($terms as $term)if(!isset($assigned[$term->term_id]) && (int)$term->count>0 && !in_array($term->slug,array('sin-categoria','uncategorized'),true))$buckets['Otros temas'][]=$term;
    $html='<div class="topic-groups">';
    foreach($buckets as $label=>$topics){
        $html.='<section class="topic-group"><h2>'.esc_html($label).'</h2><ul class="topic-directory">';
        foreach($topics as $term)$html.='<li><a href="'.esc_url(datogedon_category_url($term)).'">'.esc_html($term->name).'</a><span>'.esc_html(sprintf(_n('%d artículo','%d artículos',(int)$term->count,'datogedon-reader'),(int)$term->count)).'</span></li>';
        $html.='</ul></section>';
    }
    return $html.'</div>';
});
add_shortcode('datogedon_experiences', function () {
    $query = new WP_Query(datogedon_spanish_query(array('post_type' => 'post', 'post_status' => 'publish', 'category_name' => 'inteligencia-artificial', 'author__not_in' => array(135), 'posts_per_page' => 12)));
    ob_start();
    while ($query->have_posts()) { $query->the_post();
        echo '<article class="post-card"><h2><a href="' . esc_url(get_permalink()) . '">' . esc_html(get_the_title()) . '</a></h2><p>' . esc_html(wp_trim_words(get_the_excerpt(), 32)) . '</p></article>';
    }
    wp_reset_postdata();
    $term = get_category_by_slug('inteligencia-artificial');
    if ($term) echo '<p><a href="' . esc_url(datogedon_category_url($term)) . '">Ver todas las experiencias y artículos sobre IA →</a></p>';
    return ob_get_clean();
});

if (defined('WP_CLI') && WP_CLI) {
    WP_CLI::add_command('datogedon configure', function ($args, $assoc) {
        $owner_id = isset($assoc['owner']) ? (int) $assoc['owner'] : 0;
        $owner = get_user_by('id', $owner_id);
        if (!$owner) WP_CLI::error('Indica un autor existente mediante --owner=ID.');
        if(function_exists('datogedon_reader_toc_migrate')) {
            $migration=datogedon_reader_toc_migrate();
            if(is_wp_error($migration))WP_CLI::error($migration->get_error_message());
        }
        update_option('datogedon_owner_user_id', $owner_id);
        // Native free-mode option: no account or API key is required.
        update_option('rank_math_registration_skip', true);
        $titles = get_option('rank-math-options-titles', array());
        $titles['knowledgegraph_name'] = $owner->display_name;
        $titles['website_name'] = get_bloginfo('name');
        $titles['knowledgegraph_type'] = 'person';
        $titles['disable_author_archives'] = 'off';
        $titles['author_custom_robots'] = 'on';
        $titles['author_robots'] = array('index');
        $titles['homepage_title'] = 'DATOGEDON | Tecnología y desarrollo con IA';
        $titles['homepage_description'] = 'Noticias de tecnología, experiencias programando con inteligencia artificial y guías para crear aplicaciones. Fuentes, decisiones y resultados.';
        $titles['open_graph_image'] = get_template_directory_uri().'/assets/social.png';
        update_option('rank-math-options-titles', $titles);
        $general = get_option('rank-math-options-general', array());
        $general['breadcrumbs'] = 'on';
        $general['strip_category_base'] = 'off';
        update_option('rank-math-options-general', $general);
        $redirects = array();
        foreach (get_categories(array('hide_empty' => false)) as $term) {
            $target = parse_url(datogedon_category_url($term), PHP_URL_PATH);
            $redirects[str_replace('/category/', '/', $target)] = $target;
        }
        update_option('datogedon_category_redirects', $redirects);
        $pages = array(
            'experiencias-con-ia' => array('Experiencias con IA', '<p>Problemas reales de desarrollo, decisiones técnicas y lo que aprendemos al trabajar con asistentes de inteligencia artificial.</p>[datogedon_experiences]'),
            'temas' => array('Temas', '<p>Noticias, experiencias y guías por área de tecnología.</p>[datogedon_topics]'),
            'politica-editorial' => array('Política editorial', '<p>Publicamos experiencias reales de desarrollo y actualidad tecnológica. Los relatos personales distinguen las condiciones y decisiones humanas de las propuestas y acciones de la IA.</p><h2>Noticias y fuentes</h2><p>Juan Pax es la redacción de Datogedon, una unidad editorial asistida por IA. Sus noticias sintetizan fuentes originales y análisis independientes, citados mediante enlaces. La publicación puede ser automatizada y no implica revisión humana individual de cada noticia. Los asuntos inciertos se reservan para revisión editorial.</p><h2>Evidencia y privacidad</h2><p>Los resultados se describen según lo que se pudo verificar. No publicamos credenciales, conversaciones originales ni datos privados de clientes. Identificamos herramientas y modelos cuando existe un registro suficiente.</p><h2>Autoría e imágenes</h2><p>El responsable del sitio establece los criterios editoriales. Identificamos al autor o la firma editorial y reconocemos la asistencia de IA. Las ilustraciones generadas se presentan como tales, sin hacerlas pasar por fotografías de hechos. Usamos imágenes propias o recursos con licencia comprobada y los créditos adecuados.</p><h2>Correcciones y colaboraciones</h2><p>Las propuestas se revisan antes de publicarse. Puedes solicitar una corrección o proponer una experiencia desde <a href="/contacto/">Contacto</a>.</p>'),
            'colabora' => array('Colabora con Datogedon', '<p>Comparte una experiencia real creando o manteniendo software con ayuda de IA.</p><h2>Qué contar</h2><p>Describe el problema, las condiciones que definiste, las decisiones del asistente, tus intervenciones y el resultado comprobado. Preferimos relatos breves y concretos.</p><h2>Cómo proponer un artículo</h2><p>Envía el tema y un resumen desde <a href="/contacto/">Contacto</a>. Revisaremos contigo el borrador antes de programarlo. No necesitas compartir código privado ni conversaciones completas.</p><p>Consulta nuestra <a href="/politica-editorial/">política editorial</a>.</p>')
        );
        $about = get_page_by_path('acerca-de');
        if ($about) wp_update_post(array('ID'=>$about->ID,'post_content'=>'<p>Datogedon es el blog de ' . esc_html($owner->display_name) . ' sobre desarrollo de software y trabajo con inteligencia artificial.</p><p>Comparto experiencias creando y manteniendo aplicaciones: el problema, las condiciones que definí, las decisiones del asistente y el resultado que pudimos comprobar.</p><p>El archivo también conserva tutoriales y apuntes sobre desarrollo móvil, web, bases de datos e infraestructura.</p><p><a href="/experiencias-con-ia/">Explora las experiencias con IA</a> o consulta nuestra <a href="/politica-editorial/">política editorial</a>.</p>'));
        $ids = array();
        foreach ($pages as $slug => $page) {
            $existing = get_page_by_path($slug);
            $post = array('post_type' => 'page', 'post_name' => $slug, 'post_title' => $page[0], 'post_content' => $page[1], 'post_status' => 'publish', 'post_author' => $owner_id);
            if ($existing) $post['ID'] = $existing->ID;
            $id = wp_insert_post($post, true);
            if (is_wp_error($id)) WP_CLI::error($id->get_error_message());
            $ids[$slug] = $id;
        }
        // Preserve an existing policy; provision ours only when none is assigned.
        if(!get_privacy_policy_url()){
            $privacy=get_page_by_path('privacidad');
            if(!$privacy)$privacy=wp_insert_post(array('post_type'=>'page','post_name'=>'privacidad','post_title'=>'Privacidad','post_status'=>'publish','post_author'=>$owner_id,'post_content'=>datogedon_privacy_content()),true);
            if(is_wp_error($privacy))WP_CLI::error($privacy->get_error_message());
            $privacy_id=is_object($privacy)?$privacy->ID:$privacy;
            if(get_post_status($privacy_id)==='publish')update_option('wp_page_for_privacy_policy',$privacy_id);
        }
        $menu = wp_get_nav_menu_object('Datogedon editorial');
        $menu_id = $menu ? $menu->term_id : wp_create_nav_menu('Datogedon editorial');
        foreach ((array) wp_get_nav_menu_items($menu_id) as $item) wp_delete_post($item->ID, true);
        $news_term=get_term_by('slug','noticias','post_tag');
        if(!$news_term){$created=wp_insert_term('Noticias','post_tag',array('slug'=>'noticias'));if(is_wp_error($created))WP_CLI::error($created->get_error_message());$news_term=get_term($created['term_id'],'post_tag');}
        $news_url=get_term_link($news_term);if(is_wp_error($news_url))WP_CLI::error($news_url->get_error_message());
        $items = array('Inicio' => home_url('/'), 'Noticias' => $news_url, 'Experiencias con IA' => get_permalink($ids['experiencias-con-ia']), 'Temas' => get_permalink($ids['temas']), 'Acerca de' => home_url('/acerca-de/'), 'Colabora' => get_permalink($ids['colabora']));
        foreach ($items as $label => $url) wp_update_nav_menu_item($menu_id, 0, array('menu-item-title' => $label, 'menu-item-url' => $url, 'menu-item-status' => 'publish', 'menu-item-type' => 'custom'));
        $locations = get_theme_mod('nav_menu_locations', array()); $locations['primary'] = $menu_id; set_theme_mod('nav_menu_locations', $locations);
        flush_rewrite_rules(false);
        WP_CLI::success('Estructura editorial configurada sin cambiar categorías ni permalinks de artículos.');
    });
}

/** Editorial discussion settings survive theme changes. */
function datogedon_discussion_question($post_id) {
    if(has_term('noticias','post_tag',$post_id) || get_post_meta($post_id,'_datogedon_kind',true)==='news')
        return '¿Qué opinas de esta noticia? Puedes aportar contexto o plantear una pregunta.';
    $custom=trim((string)get_post_meta($post_id,'_datogedon_discussion_question',true));
    if($custom!=='')return $custom;
    $slugs=wp_get_post_terms($post_id,'category',array('fields'=>'slugs'));
    if(is_wp_error($slugs))$slugs=array();
    if(array_intersect($slugs,array('experiencias-con-ia','inteligencia-artificial','ia')))
        return '¿Qué decisión le dejarías a la IA y cuál revisarías tú? Comparte tu experiencia, aunque hayas llegado a otra conclusión.';
    if(array_intersect($slugs,array('edicion-de-video','tutoriales','software')))
        return '¿Qué probaste y qué resultado obtuviste? Comparte tu experiencia y la versión que utilizaste.';
    return '¿Qué te ha funcionado a ti y qué harías diferente? Comparte tu experiencia o plantea una pregunta.';
}
function datogedon_featured_comment($post_id) {
    $id=absint(get_post_meta($post_id,'_datogedon_featured_comment',true));
    $comment=$id?get_comment($id):null;
    return $comment && (int)$comment->comment_post_ID===(int)$post_id && (string)$comment->comment_approved==='1' && in_array($comment->comment_type,array('','comment'),true)?$comment:null;
}
add_action('add_meta_boxes_post',function(){
    add_meta_box('datogedon-discussion','Conversación del artículo',function($post){
        wp_nonce_field('datogedon_discussion','datogedon_discussion_nonce');
        echo '<p><label for="datogedon-question">Pregunta para los lectores</label></p><textarea class="widefat" rows="3" id="datogedon-question" name="datogedon_question" maxlength="500">'.esc_textarea(get_post_meta($post->ID,'_datogedon_discussion_question',true)).'</textarea><p class="description">Si está vacía se usa una invitación según el tema. No cambia el contenido del artículo.</p>';
        $selected=absint(get_post_meta($post->ID,'_datogedon_featured_comment',true));
        $choices=get_comments(array('post_id'=>$post->ID,'status'=>'approve','type'=>'comment','number'=>100,'orderby'=>'comment_date_gmt','order'=>'DESC'));
        $current=datogedon_featured_comment($post->ID);
        if($current && !in_array($selected,array_map(function($c){return (int)$c->comment_ID;},$choices),true))array_unshift($choices,$current);
        echo '<p><label for="datogedon-featured">Comentario destacado</label></p><select class="widefat" id="datogedon-featured" name="datogedon_featured"><option value="0">Sin destacado</option>';
        foreach($choices as $choice)echo '<option value="'.(int)$choice->comment_ID.'"'.selected($selected,(int)$choice->comment_ID,false).'>'.esc_html(get_comment_author($choice).' — '.wp_trim_words(wp_strip_all_tags($choice->comment_content),12,'…')).'</option>';
        echo '</select><p class="description">Selecciona entre los 100 comentarios aprobados más recientes de esta entrada. Elige aportaciones útiles, incluidas correcciones o desacuerdos.</p>';
    },'post','normal');
});
add_action('save_post_post',function($id){
    if(defined('DOING_AUTOSAVE') && DOING_AUTOSAVE || wp_is_post_revision($id) || !current_user_can('edit_post',$id))return;
    if(!isset($_POST['datogedon_discussion_nonce']) || !wp_verify_nonce(sanitize_text_field(wp_unslash($_POST['datogedon_discussion_nonce'])),'datogedon_discussion'))return;
    if(isset($_POST['datogedon_question']))update_post_meta($id,'_datogedon_discussion_question',mb_substr(sanitize_textarea_field(wp_unslash($_POST['datogedon_question'])),0,500));
    if(isset($_POST['datogedon_featured'])){
        $candidate=absint($_POST['datogedon_featured']);$comment=$candidate?get_comment($candidate):null;
        if(!$candidate || $comment && (int)$comment->comment_post_ID===$id && (string)$comment->comment_approved==='1')update_post_meta($id,'_datogedon_featured_comment',$candidate);
    }
});
// A short-lived receipt records accepted submissions (including moderation), not their text.
add_action('comment_post',function($id,$approved){
    if(!in_array((string)$approved,array('0','1'),true) || headers_sent())return;
    $comment=get_comment($id);
    if(!$comment || !in_array($comment->comment_type,array('','comment'),true))return;
    setcookie('datogedon_comment_received','1',array('expires'=>time()+120,'path'=>'/','secure'=>is_ssl(),'httponly'=>false,'samesite'=>'Lax'));
},10,2);

/** Shared classification for schema, visible dates and the news sitemap. */
function datogedon_is_news($post_id) {
    return get_post_type($post_id)==='post' && (get_post_meta($post_id,'_datogedon_kind',true)==='news' || has_term('noticias','post_tag',$post_id));
}
function datogedon_is_editorial_author($author_id) {
    $user=get_user_by('slug','juan');
    return $user && (int)$user->ID===(int)$author_id;
}
function datogedon_publisher_entity() {
    $entity=array('@type'=>'Organization','@id'=>home_url('/#organization'),'name'=>get_bloginfo('name'),'url'=>home_url('/'));
    $logo=get_site_icon_url(512);
    if($logo)$entity['logo']=array('@type'=>'ImageObject','url'=>$logo);
    $owner=(int)get_option('datogedon_owner_user_id');
    if($owner && ($user=get_userdata($owner)))$entity['founder']=array('@type'=>'Person','@id'=>home_url('/#person'),'name'=>$user->display_name,'url'=>get_author_posts_url($owner));
    return $entity;
}
function datogedon_author_entity($author_id) {
    $url=get_author_posts_url($author_id);
    if(datogedon_is_editorial_author($author_id))return array(
        '@type'=>'Organization','@id'=>$url,'name'=>'Juan Pax','url'=>$url,
        'description'=>'Redacción de Datogedon dedicada a investigar y explicar actualidad tecnológica con asistencia de inteligencia artificial, bajo la responsabilidad editorial del sitio.',
        'parentOrganization'=>array('@id'=>home_url('/#organization'))
    );
    return array('@type'=>'Person','@id'=>$url.'#person','name'=>get_the_author_meta('display_name',$author_id),'url'=>$url,'description'=>get_the_author_meta('description',$author_id));
}
function datogedon_news_schema($data) {
    $article_types=array('Article','BlogPosting','NewsArticle');
    $editorial=get_user_by('slug','juan');
    $editorial_url=$editorial?get_author_posts_url($editorial->ID):'';
    foreach($data as $key=>&$node) {
        if(!is_array($node))continue;
        $types=(array)($node['@type']??array());
        $id=$node['@id']??'';
        // A corporate byline must never retain a competing Person node or portrait.
        if($editorial_url && in_array($id,array($editorial_url,$editorial_url.'#person',$editorial_url.'#author'),true) && array_intersect($types,array('Person','Organization'))) {
            $node=datogedon_author_entity($editorial->ID);
        }
        if(in_array('WebSite',$types,true))$node['publisher']=array('@id'=>home_url('/#organization'));
        if(is_singular('post') && in_array('WebPage',$types,true))$node['inLanguage']=datogedon_post_language(get_queried_object_id());
        if(is_singular('post') && array_intersect($types,$article_types)) {
            $post_id=get_queried_object_id();
            $node['@type']=datogedon_is_news($post_id)?'NewsArticle':'BlogPosting';
            $node['headline']=wp_specialchars_decode(wp_strip_all_tags(get_the_title($post_id)),ENT_QUOTES);
            $node['inLanguage']=datogedon_post_language($post_id);
            $node['datePublished']=get_post_time('c',false,$post_id);
            $node['dateModified']=get_post_modified_time('c',false,$post_id);
            $node['publisher']=array('@id'=>home_url('/#organization'));
            $node['author']=datogedon_author_entity((int)get_post_field('post_author',$post_id));
            $node['isAccessibleForFree']=true;
        }
        if(is_author() && array_intersect($types,array('ProfilePage','CollectionPage'))) {
            $node['@type']='ProfilePage';
            $node['mainEntity']=array('@id'=>datogedon_author_entity(get_queried_object_id())['@id']);
        }
    }
    unset($node);
    $data['datogedon_publisher']=datogedon_publisher_entity();
    return $data;
}

/** Always live: URLs age out at 48 h even when no new post is published. */
function datogedon_news_sitemap_posts($now=null) {
    if(!(int)get_option('blog_public'))return array();
    $now=$now??time();
    $common=array('post_type'=>'post','post_status'=>'publish','has_password'=>false,'posts_per_page'=>1000,'no_found_rows'=>true,'orderby'=>array('date'=>'DESC','ID'=>'DESC'),
        'date_query'=>array(array('column'=>'post_date_gmt','after'=>gmdate('Y-m-d H:i:s',$now-2*DAY_IN_SECONDS),'before'=>gmdate('Y-m-d H:i:s',$now),'inclusive'=>true)));
    $tagged=get_posts(array_merge($common,array('tax_query'=>array(array('taxonomy'=>'post_tag','field'=>'slug','terms'=>'noticias')))));
    $marked=get_posts(array_merge($common,array('meta_key'=>'_datogedon_kind','meta_value'=>'news')));
    $posts=array();
    foreach(array_merge($tagged,$marked) as $post) {
        $robots=(array)get_post_meta($post->ID,'rank_math_robots',true);
        $canonical=trim((string)get_post_meta($post->ID,'rank_math_canonical_url',true));
        if(in_array('noindex',$robots,true) || ($canonical!=='' && untrailingslashit($canonical)!==untrailingslashit(get_permalink($post))))continue;
        $posts[$post->ID]=$post;
    }
    usort($posts,fn($a,$b)=>strcmp($b->post_date_gmt,$a->post_date_gmt) ?: $b->ID<=>$a->ID);
    return array_slice($posts,0,1000);
}
function datogedon_news_xml_text($text) {
    $text=html_entity_decode(wp_strip_all_tags($text),ENT_QUOTES|ENT_HTML5,'UTF-8');
    $text=preg_replace('/[^\x09\x0A\x0D\x20-\x{D7FF}\x{E000}-\x{FFFD}\x{10000}-\x{10FFFF}]/u','',$text);
    return htmlspecialchars($text,ENT_XML1|ENT_QUOTES,'UTF-8');
}
function datogedon_news_sitemap_xml($now=null) {
    $name=datogedon_news_xml_text(get_bloginfo('name'));
    $language=datogedon_news_xml_text(strtolower(preg_split('/[_-]/',get_locale())[0]));
    $xml='<?xml version="1.0" encoding="UTF-8"?>'."\n".'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:news="http://www.google.com/schemas/sitemap-news/0.9">'."\n";
    foreach(datogedon_news_sitemap_posts($now) as $post) {
        $xml.='<url><loc>'.datogedon_news_xml_text(get_permalink($post)).'</loc><news:news><news:publication><news:name>'.$name.'</news:name><news:language>'.$language.'</news:language></news:publication><news:publication_date>'.gmdate('Y-m-d\TH:i:s\Z',strtotime($post->post_date_gmt.' UTC')).'</news:publication_date><news:title>'.datogedon_news_xml_text($post->post_title).'</news:title></news:news></url>'."\n";
    }
    return $xml.'</urlset>';
}
add_action('template_redirect',function(){
    // XML Sitemap Generator rewrites *-sitemap.xml itself. Match only our exact
    // public path before its priority-1 renderer, independent of rewrite order.
    $path=wp_parse_url($_SERVER['REQUEST_URI']??'',PHP_URL_PATH);
    if($path!==wp_parse_url(home_url('/news-sitemap.xml'),PHP_URL_PATH))return;
    status_header(200);nocache_headers();
    header('Content-Type: application/xml; charset=UTF-8');
    do_action('litespeed_control_set_nocache','Rolling 48-hour news sitemap');
    echo datogedon_news_sitemap_xml();exit;
},0);
// Extend the active XML Sitemap Generator index; leave all existing maps intact.
add_filter('sm_sitemap_index',function($items){
    $posts=datogedon_news_sitemap_posts();
    $modified=$posts?$posts[0]->post_modified_gmt:current_time('mysql',true);
    $items[]=array('title'=>'news-sitemap','modified'=>$modified.' UTC');
    return $items;
});
