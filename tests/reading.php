<?php
/** Selection, translations and escaped editorial context in an isolated database. */
if(wp_parse_url(home_url(),PHP_URL_HOST)!=='127.0.0.1')WP_CLI::error('Isolated CI only.');
$ids=array();
$make=function($title,$extra=array())use(&$ids){$id=wp_insert_post(array_merge(array('post_title'=>$title,'post_status'=>'publish','post_content'=>'Public reading fixture.'),$extra));$ids[]=$id;return $id;};
try{
    $root=$make('Reading source');$related=$make('Specific evidence');$broad=$make('Unrelated news');$manual=$make('Editorial guide');$draft=$make('Private candidate',array('post_status'=>'draft'));$protected=$make('Protected candidate',array('post_password'=>'fixture'));
    $tag=wp_insert_term('Reading source topic','post_tag',array('slug'=>'reading-specific'));
    $generic=term_exists('noticias','post_tag')?:wp_insert_term('Noticias','post_tag',array('slug'=>'noticias'));
    foreach(array($root,$related) as $id)wp_set_post_terms($id,array((int)$tag['term_id'],(int)$generic['term_id']),'post_tag');
    wp_set_post_terms($broad,array((int)$generic['term_id']),'post_tag');
    update_post_meta($root,'_datogedon_related_ids',array($draft,$protected,$manual));
    $selected=wp_list_pluck(datogedon_reader_related_selection($root),'ID');
    if($selected!==array($manual,$related))throw new RuntimeException('Manual order, specific tags or public-only related selection failed');
    $english=$make('English translation');update_post_meta($english,'_datogedon_language','en');update_post_meta($root,'_datogedon_translation_id',$english);update_post_meta($english,'_datogedon_translation_id',$root);
    if(datogedon_translation($root)->ID!==$english || datogedon_post_language($english)!=='en')throw new RuntimeException('Reciprocal language relationship failed');
    $visible=get_posts(datogedon_spanish_query(array('post__in'=>array($root,$english),'post_type'=>'post','posts_per_page'=>10)));
    if(wp_list_pluck($visible,'ID')!==array($root))throw new RuntimeException('English translation leaked into Spanish selection');
    wp_update_post(array('ID'=>$english,'post_status'=>'draft'));
    if(datogedon_translation($root))throw new RuntimeException('Private translation was exposed');
    update_post_meta($root,'_datogedon_key_dates',"11 dic | Editor cierra\n4 ene | <script>alert(1)</script>");
    $html=datogedon_key_dates($root);if(str_contains($html,'<script>') || substr_count($html,'<li>')!==2)throw new RuntimeException('Timeline escaping failed');
    update_post_meta($root,'_datogedon_update_note','<b>Changed</b>');update_post_meta($root,'_datogedon_update_at',time()+1000);
    if(datogedon_update_note($root)!=='')throw new RuntimeException('Future update note shown');
    update_post_meta($root,'_datogedon_update_at',time()-1000);if(str_contains(datogedon_update_note($root),'<b>'))throw new RuntimeException('Update note not escaped');
    WP_CLI::success('Relevant/public selection, translations, language filtering and editorial context verified.');
}finally{foreach($ids as $id)wp_delete_post($id,true);if(isset($tag['term_id']))wp_delete_term($tag['term_id'],'post_tag');}
