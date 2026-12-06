<?php
/** Main-query composition and template state; only synthetic local fixtures. */
if(wp_parse_url(home_url(),PHP_URL_HOST)!=='127.0.0.1')WP_CLI::error('Isolated CI only.');
$ids=array();
try {
    for($i=0;$i<12;$i++)$ids[]=wp_insert_post(array('post_title'=>'Synthetic home '.$i,'post_status'=>'publish','post_content'=>'A concise synthetic excerpt.'));
    $posts=array_map('get_post',$ids);
    $news_tag=term_exists('noticias','post_tag');if(!$news_tag)$news_tag=wp_insert_term('Noticias','post_tag',array('slug'=>'noticias'));
    wp_set_post_terms($ids[0],array((int)$news_tag['term_id']),'post_tag');
    update_post_meta($ids[1],'_datogedon_kind','news');
    for($i=2;$i<=6;$i++)update_post_meta($ids[$i],'_datogedon_editorial_id','synthetic-'.$i);
    $groups=datogedon_reader_home_sections($posts);
    if(!$groups['news'] || array_map(fn($post)=>$post->ID,$groups['cover'])!==array_slice($ids,0,2))throw new RuntimeException('News was not promoted by tag and kind');
    if(count($groups['experiences'])!==3)throw new RuntimeException('Experience selection missing');
    $shown=array_merge($groups['cover'],$groups['experiences'],$groups['more']);
    $seen=array_map(fn($post)=>(int)$post->ID,$shown);sort($seen);$expected=$ids;sort($expected);
    if($seen!==$expected || count(array_unique($seen))!==12)throw new RuntimeException('Homepage lost or repeated a main-query post');
    foreach($ids as $id){wp_set_post_terms($id,array(),'post_tag');delete_post_meta($id,'_datogedon_kind');delete_post_meta($id,'_datogedon_editorial_id');}
    $fallback=datogedon_reader_home_sections($posts);
    if($fallback['news'] || count($fallback['cover'])!==4 || count($fallback['more'])!==8)throw new RuntimeException('No-news fallback failed');
    foreach($ids as $id)update_post_meta($id,'_datogedon_kind','news');
    $all_news=datogedon_reader_home_sections($posts);
    if(count($all_news['cover'])!==4 || count($all_news['more'])!==8 || $all_news['experiences'])throw new RuntimeException('News-only page lost overflow');
    if(datogedon_reader_home_sections(array())['cover'])throw new RuntimeException('Empty page failed');
    $original=$GLOBALS['post']??null;
    ob_start();get_template_part('template-parts/home-story',null,array('post'=>$posts[0],'variant'=>'lead'));$html=ob_get_clean();
    if(($GLOBALS['post']??null)!==$original)throw new RuntimeException('Card changed the global post');
    if(!str_contains($html,'data-post-id="'.$ids[0].'"') || !str_contains($html,'<h3'))throw new RuntimeException('Card semantics missing');
    // Regression: news volume must not push older experiences off the homepage.
    $hidden=array();
    foreach(array('private','future','publish') as $status){
        $entry=array('post_title'=>'Excluded experience '.$status,'post_status'=>$status,'post_content'=>'Private fixture.');
        if($status==='future')$entry['post_date']=wp_date('Y-m-d H:i:s',time()+86400);
        if($status==='publish')$entry['post_password']='fixture-password';
        $id=wp_insert_post($entry);$ids[]=$id;$hidden[]=$id;update_post_meta($id,'_datogedon_kind','experience');
    }
    $flood=array();
    for($i=0;$i<16;$i++){
        $id=wp_insert_post(array('post_title'=>'Fresh synthetic news '.$i,'post_status'=>'publish','post_content'=>'A fresh news fixture.'));
        $ids[]=$id;$flood[]=$id;
        if($i%2)update_post_meta($id,'_datogedon_kind','news');
        else wp_set_post_terms($id,array((int)$news_tag['term_id']),'post_tag');
        // Editorial IDs on news must never turn them into experiences.
        update_post_meta($id,'_datogedon_editorial_id','news-fixture-'.$i);
    }
    $query=new WP_Query(array('post_type'=>'post','post_status'=>'publish','posts_per_page'=>12,'orderby'=>array('date'=>'DESC','ID'=>'DESC')));
    $main_ids=wp_list_pluck($query->posts,'ID');$original_query=$query->query_vars;$original_global=$GLOBALS['post']??null;
    $selected_news=datogedon_reader_home_news();$selected_experiences=datogedon_reader_home_experiences();
    $fresh=datogedon_reader_home_sections($query->posts,$selected_news,$selected_experiences);
    if(count($fresh['experiences'])!==3)throw new RuntimeException('Older experiences disappeared after news flood');
    if(array_intersect(wp_list_pluck($fresh['experiences'],'ID'),array_merge($main_ids,$hidden)))throw new RuntimeException('Wrong, private or news experience selection');
    foreach($fresh['experiences'] as $post)if(datogedon_reader_home_kind($post)!=='experience')throw new RuntimeException('News was classified as experience');
    $featured=wp_list_pluck($fresh['cover'],'ID');$expected=array_slice(array_reverse($flood),0,4);
    if($featured!==$expected)throw new RuntimeException('Taxonomy/metadata news ordering or deduplication failed');
    $all=wp_list_pluck(array_merge($fresh['cover'],$fresh['experiences'],$fresh['more']),'ID');
    if(count($all)!==count(array_unique($all)) || array_diff($main_ids,$all))throw new RuntimeException('Independent sections lost/repeated main feed posts');
    if($original_query!==$query->query_vars || $main_ids!==wp_list_pluck($query->posts,'ID') || ($GLOBALS['post']??null)!==$original_global)throw new RuntimeException('Section queries changed archive/global state');
    WP_CLI::success('Home classification, independent sections under news flood, public-only selection, unique feed and unchanged archive/global state verified.');
}finally{foreach($ids as $id)wp_delete_post($id,true);}
