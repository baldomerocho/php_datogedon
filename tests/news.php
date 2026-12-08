<?php
/** Real WP classification, rolling UTC window, exclusions and schema identity. */
if(wp_parse_url(home_url(),PHP_URL_HOST)!=='127.0.0.1')WP_CLI::error('Isolated CI only.');
$ids=array();$now=time();$timezone=get_option('timezone_string');$public=get_option('blog_public');$blogname=get_option('blogname');
$old_query=$GLOBALS['wp_query'];$old_post=$GLOBALS['post']??null;
function news_assert($condition,$message){if(!$condition)throw new RuntimeException($message);}
try {
    update_option('timezone_string','America/Guatemala');update_option('blog_public',1);update_option('blogname','DATOGEDON & tecnología');
    $tag=get_term_by('slug','noticias','post_tag');
    if(!$tag){$t=wp_insert_term('Noticias','post_tag',array('slug'=>'noticias'));$tag=get_term($t['term_id']);}
    $cases=array('both'=>60,'meta'=>120,'tag'=>180,'boundary'=>2*DAY_IN_SECONDS,'expired'=>2*DAY_IN_SECONDS+1,'password'=>60,'noindex'=>60,'canonical'=>60,'draft'=>60,'private'=>60,'future'=>-3600,'experience'=>60);
    foreach($cases as $name=>$age){
        $gmt=gmdate('Y-m-d H:i:s',$now-$age);
        $status=in_array($name,array('draft','private','future'),true)?$name:'publish';
        $id=wp_insert_post(array('post_title'=>'News & "XML" <b>'.$name.'</b>','post_content'=>'Fixture.','post_status'=>$status,'post_date_gmt'=>$gmt,'post_date'=>get_date_from_gmt($gmt),'post_author'=>1,'post_password'=>$name==='password'?'secret':''));$ids[$name]=$id;
        if($name!=='tag' && $name!=='experience')update_post_meta($id,'_datogedon_kind','news');
        if(in_array($name,array('tag','both'),true))wp_set_post_terms($id,array($tag->term_id),'post_tag');
        if($name==='noindex')update_post_meta($id,'rank_math_robots',array('noindex'));
        if($name==='canonical')update_post_meta($id,'rank_math_canonical_url',home_url('/other/'));
    }
    $actual=wp_list_pluck(datogedon_news_sitemap_posts($now),'ID');
    foreach($ids as $name=>$id)news_assert(in_array($id,$actual,true)===in_array($name,array('both','meta','tag','boundary'),true),'Wrong inclusion: '.$name);
    news_assert(count($actual)===count(array_unique($actual)),'Duplicate news URL');
    // A modified old story cannot re-enter the news window.
    news_assert(!in_array($ids['expired'],$actual,true),'Modified old news was freshened');
    $xml=datogedon_news_sitemap_xml($now);$doc=simplexml_load_string($xml);
    news_assert($doc!==false,'Invalid XML escaping');$doc->registerXPathNamespace('news','http://www.google.com/schemas/sitemap-news/0.9');
    news_assert(str_contains($xml,'DATOGEDON &amp; tecnología'),'Publisher XML not escaped');
    news_assert(str_contains($xml,'<news:language>en</news:language>'),'Language must be ISO language, not locale');
    news_assert(str_contains($xml,gmdate('Y-m-d\TH:i:s\Z',$now-60)),'Wrong GMT publication time');
    news_assert(count($doc->xpath('//news:news'))===count($actual),'News namespace mismatch');
    news_assert(!in_array($ids['boundary'],wp_list_pluck(datogedon_news_sitemap_posts($now+1),'ID'),true),'48-hour boundary did not expire without a new publication');
    update_option('blog_public',0);news_assert(!datogedon_news_sitemap_posts($now),'Private site exposed news');update_option('blog_public',1);
    $juan=get_user_by('slug','juan');news_assert((bool)$juan,'Corporate author fixture missing');
    foreach(array('both'=>'NewsArticle','tag'=>'NewsArticle','experience'=>'BlogPosting') as $name=>$type){
        wp_update_post(array('ID'=>$ids[$name],'post_author'=>$name==='experience'?1:$juan->ID));
        $GLOBALS['wp_query']=new WP_Query(array('p'=>$ids[$name]));$GLOBALS['post']=get_post($ids[$name]);
        $data=apply_filters('rank_math/json_ld',array('article'=>array('@type'=>'BlogPosting','@id'=>get_permalink($ids[$name]).'#richSnippet','author'=>array('@type'=>'Person','name'=>'Juan Pax')),'person'=>array('@type'=>'Person','@id'=>get_author_posts_url($juan->ID),'image'=>array('url'=>'portrait.jpg'))));
        news_assert($data['article']['@type']===$type,'Wrong article schema type');
        news_assert($data['article']['author']['@type']===($name==='experience'?'Person':'Organization'),'Wrong author entity');
        news_assert($data['person']['@type']==='Organization' && !isset($data['person']['image']),'Corporate byline kept a Person/portrait');
        news_assert($data['article']['publisher']['@id']===home_url('/#organization'),'Wrong publisher identity');
        news_assert($data['article']['headline']===wp_specialchars_decode(wp_strip_all_tags(get_the_title($ids[$name])),ENT_QUOTES),'Schema headline differs from article');
    }
    WP_CLI::success('News schema, corporate author, UTC rolling sitemap, deduplication, escaping and exclusions verified.');
}finally{
    foreach($ids as $id)wp_delete_post($id,true);update_option('timezone_string',$timezone);update_option('blog_public',$public);update_option('blogname',$blogname);$GLOBALS['wp_query']=$old_query;$GLOBALS['post']=$old_post;
}
