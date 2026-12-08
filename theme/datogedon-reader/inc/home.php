<?php
/** Classification shared by the home and its bounded section queries. */
function datogedon_reader_home_kind($post) {
    if (has_term('noticias','post_tag',$post) || get_post_meta($post->ID,'_datogedon_kind',true)==='news') return 'news';
    if (get_post_meta($post->ID,'_datogedon_kind',true)==='experience' || get_post_meta($post->ID,'_datogedon_editorial_id',true)) return 'experience';
    return 'article';
}
function datogedon_reader_home_query($args) {
    $args=array_merge(array('post_type'=>'post','post_status'=>'publish','has_password'=>false,'ignore_sticky_posts'=>true,'no_found_rows'=>true,'orderby'=>array('date'=>'DESC','ID'=>'DESC'),'posts_per_page'=>4),$args);
    return get_posts(function_exists('datogedon_spanish_query')?datogedon_spanish_query($args):$args);
}
function datogedon_reader_home_news() {
    // Taxonomy OR metadata cannot be expressed as one standard WP_Query relation.
    // Merge two bounded selections, keeping each article once and ordering ties by ID.
    $posts=datogedon_reader_home_query(array('meta_key'=>'_datogedon_kind','meta_value'=>'news'));
    $posts=array_merge($posts,datogedon_reader_home_query(array('tag'=>'noticias')));
    $unique=array();foreach($posts as $post)$unique[$post->ID]=$post;
    $posts=array_values($unique);
    usort($posts,fn($a,$b)=>strcmp($b->post_date,$a->post_date) ?: $b->ID<=>$a->ID);
    return array_slice($posts,0,4);
}
function datogedon_reader_home_experiences() {
    $args=array('posts_per_page'=>3,'meta_query'=>array('relation'=>'AND',
        array('relation'=>'OR',array('key'=>'_datogedon_kind','value'=>'experience'),array('key'=>'_datogedon_editorial_id','value'=>'','compare'=>'!=')),
        array('relation'=>'OR',array('key'=>'_datogedon_kind','compare'=>'NOT EXISTS'),array('key'=>'_datogedon_kind','value'=>'news','compare'=>'!='))));
    $term=get_term_by('slug','noticias','post_tag');
    if($term)$args['tax_query']=array(array('taxonomy'=>'post_tag','field'=>'term_id','terms'=>array($term->term_id),'operator'=>'NOT IN'));
    return datogedon_reader_home_query($args);
}
function datogedon_reader_home_sections($posts,$featured_news=null,$featured_experiences=null) {
    $news=array();$experiences=array();
    foreach($posts as $post) {
        $kind=datogedon_reader_home_kind($post);
        if($kind==='news')$news[]=$post;
        elseif($kind==='experience')$experiences[]=$post;
    }
    if($featured_news!==null)$news=$featured_news;
    if($featured_experiences!==null)$experiences=$featured_experiences;
    $cover=$news?array_slice($news,0,4):array_slice($posts,0,4);
    $shown=array_map(fn($post)=>(int)$post->ID,$cover);
    $experiences=array_slice(array_values(array_filter($experiences,fn($post)=>!in_array((int)$post->ID,$shown,true))),0,3);
    $shown=array_merge($shown,array_map(fn($post)=>(int)$post->ID,$experiences));
    return array('cover'=>$cover,'news'=>(bool)$news,'experiences'=>$experiences,'more'=>array_values(array_filter($posts,fn($post)=>!in_array((int)$post->ID,$shown,true))));
}
function datogedon_reader_home_topics() {
    // Editorial priority, independent of historic post counts. Only existing, populated terms.
    $slugs=array('inteligencia-artificial','desarrollo-movil','frameworks','servidores','wordpress','entornos-de-desarrollo','herramientas','web','flutter');
    $terms=get_terms(array('taxonomy'=>'category','hide_empty'=>true,'slug'=>$slugs));
    if(is_wp_error($terms))return array();
    $by_slug=array();foreach($terms as $term)$by_slug[$term->slug]=$term;
    $selected=array();foreach($slugs as $slug)if(isset($by_slug[$slug]))$selected[]=$by_slug[$slug];
    return array_slice($selected,0,6);
}
