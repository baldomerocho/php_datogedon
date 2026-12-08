<?php
if(wp_parse_url(home_url(),PHP_URL_HOST)!=='127.0.0.1')WP_CLI::error('Isolated CI only.');
$es=get_page_by_path('integracion-ia-1',OBJECT,'post');
$en=wp_insert_post(array('post_title'=>'English version','post_name'=>'reading-english','post_status'=>'publish','post_content'=>'<p>English translation fixture.</p>','post_date'=>'2020-01-01 12:00:00','post_category'=>wp_get_post_categories($es->ID)));
update_post_meta($en,'_datogedon_language','en');update_post_meta($en,'_datogedon_translation_id',$es->ID);update_post_meta($es->ID,'_datogedon_translation_id',$en);
update_post_meta($es->ID,'_datogedon_key_dates',"11 dic | Cierre del editor\n4 ene | Fin del alojamiento");
update_post_meta($es->ID,'_datogedon_update_note','Se verificó una fecha.');update_post_meta($es->ID,'_datogedon_update_at',time()-60);
wp_update_post(array('ID'=>$es->ID,'post_content'=>$es->post_content.'<h2>Resumen en video</h2><p><a href="https://www.youtube.com/shorts/example">Ver el resumen en YouTube · @datogedon</a></p><p><a href="https://www.instagram.com/datogedon/reel/example/">Ver el resumen en Instagram · @datogedon</a></p>'));
$form=wp_insert_post(array('post_title'=>'Isolated signup fixture','post_type'=>'mc4wp-form','post_status'=>'publish'));
update_option('mc4wp_default_form_id',$form);
file_put_contents(WPMU_PLUGIN_DIR.'/reading-signup-fixture.php', <<<'PHP'
<?php
add_shortcode('mc4wp_form',function(){return '<form class="mc4wp-form"><label>Dirección de correo electrónico</label><input type="email" name="EMAIL" required><input type="submit" value="Suscribir"></form>';});
PHP);
WP_CLI::success('Reading browser fixtures ready; no real signup service.');
