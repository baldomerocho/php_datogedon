<?php
/** Bounded candidate selection; editorial choices take priority over taxonomy. */
function datogedon_reader_related_selection($post_id) {
    $base=array('post_type'=>'post','post_status'=>'publish','has_password'=>false,'posts_per_page'=>24,'no_found_rows'=>true,'ignore_sticky_posts'=>true,'orderby'=>array('date'=>'DESC','ID'=>'DESC'),'post__not_in'=>array($post_id));
    $language=function_exists('datogedon_post_language')?datogedon_post_language($post_id):'es';
    $visible=function($post)use($post_id,$language){return $post && $post->ID!=$post_id && $post->post_type==='post' && $post->post_status==='publish' && !$post->post_password && (!function_exists('datogedon_post_language') || datogedon_post_language($post->ID)===$language);};
    $selected=array();
    $manual=array_slice(wp_parse_id_list(get_post_meta($post_id,'_datogedon_related_ids',true)),0,3);
    foreach($manual as $id){$post=get_post($id);if($visible($post))$selected[$id]=$post;}
    if(count($selected)===3)return array_values($selected);
    $tags=wp_get_post_terms($post_id,'post_tag');
    if(is_wp_error($tags))$tags=array();
    $tags=array_values(array_filter($tags,fn($term)=>!in_array($term->slug,array('noticias','news','experiencias-con-ia','inteligencia-artificial','ia'),true)));
    $tag_ids=wp_list_pluck($tags,'term_id');$candidates=array();
    if($tag_ids)$candidates=get_posts(array_merge($base,array('tag__in'=>$tag_ids)));
    $category=function_exists('datogedon_primary_category')?datogedon_primary_category($post_id):null;
    // Broad IA categories are too weak a relationship on their own.
    if($category && !in_array($category->slug,array('inteligencia-artificial','ia','noticias','sin-categoria','uncategorized'),true))
        $candidates=array_merge($candidates,get_posts(array_merge($base,array('category__in'=>array($category->term_id)))));
    $scored=array();
    foreach($candidates as $post){
        if(!$visible($post) || isset($selected[$post->ID]))continue;
        $shared=array_intersect($tag_ids,wp_get_post_terms($post->ID,'post_tag',array('fields'=>'ids')));
        $score=count($shared)*10+($category && has_term($category->term_id,'category',$post)?1:0);
        $scored[$post->ID]=array('post'=>$post,'score'=>$score);
    }
    usort($scored,fn($a,$b)=>($b['score']<=>$a['score']) ?: strcmp($b['post']->post_date,$a['post']->post_date) ?: $b['post']->ID<=>$a['post']->ID);
    foreach($scored as $row){$selected[$row['post']->ID]=$row['post'];if(count($selected)===3)break;}
    return array_values($selected);
}

/** Present existing social links compactly; never change the stored article. */
add_filter('the_content',function($content){
    if(!is_singular('post') || !in_the_loop() || !is_main_query() || is_feed())return $content;
    return preg_replace_callback('~<h2\b([^>]*)>Resumen en video</h2>\s*((?:<p>\s*<a\b[^>]*>Ver el resumen en (?:YouTube|Instagram|TikTok)[^<]*</a>\s*</p>\s*){1,3})~u',function($match){
        $processor=new WP_HTML_Tag_Processor($match[2]);$links=array();
        $hosts=array('www.youtube.com'=>'YouTube','youtube.com'=>'YouTube','youtu.be'=>'YouTube','www.instagram.com'=>'Instagram','instagram.com'=>'Instagram','www.tiktok.com'=>'TikTok','tiktok.com'=>'TikTok');
        while($processor->next_tag('A')){
            $href=$processor->get_attribute('href');$host=strtolower((string)wp_parse_url($href,PHP_URL_HOST));
            if(wp_parse_url($href,PHP_URL_SCHEME)!=='https' || !isset($hosts[$host]))return $match[0];
            $links[]='<a href="'.esc_url($href).'">'.esc_html($hosts[$host]).'</a>';
        }
        return '<section class="video-summary"><h2'.$match[1].'>Resumen en video</h2><nav aria-label="Ver el resumen en video">'.implode('',$links).'</nav></section>';
    },$content);
},30);
