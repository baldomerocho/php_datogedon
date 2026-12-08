<?php
global $wp_query;
$sections=datogedon_reader_home_sections($wp_query->posts,datogedon_reader_home_news(),datogedon_reader_home_experiences());
$news_term=get_term_by('slug','noticias','post_tag');
$news_url=$news_term?get_term_link($news_term):false;
if(is_wp_error($news_url))$news_url=false;
?>
<header class="home-hero edition-intro">
<h1>Tecnología y desarrollo con IA</h1>
<div class="edition-search"><?php get_search_form(); ?></div>
</header>
<?php if($sections['cover']): ?>
<section class="edition-section edition-top" aria-labelledby="home-news-title">
<div class="edition-section-head"><h2 id="home-news-title"><?php echo $sections['news']?'Noticias':'En portada'; ?></h2><?php if($sections['news'] && $news_url): ?><a class="edition-section-link" href="<?php echo esc_url($news_url); ?>">Todas las noticias <span aria-hidden="true">→</span></a><?php endif; ?></div>
<div class="edition-top-grid<?php echo count($sections['cover'])===1?' edition-top-grid--solo':''; ?>">
<?php get_template_part('template-parts/home-story',null,array('post'=>$sections['cover'][0],'variant'=>'lead','show_kind'=>!$sections['news'])); ?>
<?php if(count($sections['cover'])>1): ?><div class="edition-headlines"><p class="edition-rail-label">También en portada</p><?php foreach(array_slice($sections['cover'],1) as $story):get_template_part('template-parts/home-story',null,array('post'=>$story,'variant'=>'rail','show_kind'=>!$sections['news']));endforeach; ?></div><?php endif; ?>
</div>
</section>
<?php endif; ?>
<?php if($sections['experiences']): ?>
<section class="edition-section edition-experiences" aria-labelledby="home-experiences-title">
<div class="edition-section-head"><h2 id="home-experiences-title">Experiencias con IA</h2><a class="edition-section-link" href="<?php echo esc_url(home_url('/experiencias-con-ia/')); ?>">Todas las experiencias <span aria-hidden="true">→</span></a></div>
<div class="edition-story-grid"><?php foreach($sections['experiences'] as $story):get_template_part('template-parts/home-story',null,array('post'=>$story,'variant'=>'grid'));endforeach; ?></div>
</section>
<?php endif; ?>
<?php
get_template_part('template-parts/newsletter',null,array('placement'=>'home'));
$topics=datogedon_reader_home_topics();
if($topics): ?>
<section class="edition-topics" aria-labelledby="home-topics-title"><div><h2 id="home-topics-title">Temas</h2><a class="edition-section-link" href="<?php echo esc_url(home_url('/temas/')); ?>">Todos los temas <span aria-hidden="true">→</span></a></div><ul><?php foreach($topics as $topic): ?><li><a href="<?php echo esc_url(get_category_link($topic)); ?>"><?php echo esc_html($topic->name); ?><span aria-hidden="true">→</span></a></li><?php endforeach; ?></ul></section>
<?php endif; ?>
<?php if($sections['more']): ?>
<section class="edition-section" aria-labelledby="home-more-title"><div class="edition-section-head"><h2 id="home-more-title">Más para leer</h2></div><div class="edition-more-grid"><?php foreach($sections['more'] as $story):get_template_part('template-parts/home-story',null,array('post'=>$story,'variant'=>'list'));endforeach; ?></div></section>
<?php endif; ?>
<?php if(!$sections['cover']): ?><p>Aún no hay artículos disponibles.</p><?php endif; ?>
<div class="edition-pagination"><?php the_posts_pagination(array('mid_size'=>1,'prev_text'=>'← Anteriores','next_text'=>'Más artículos →','screen_reader_text'=>'Paginación de artículos')); ?></div>
<aside class="edition-about"><h2>Cómo trabajamos</h2><div><a href="<?php echo esc_url(home_url('/politica-editorial/')); ?>">Política editorial <span aria-hidden="true">→</span></a><a href="<?php echo esc_url(home_url('/acerca-de/')); ?>">Acerca de Datogedon <span aria-hidden="true">→</span></a><a href="<?php echo esc_url(home_url('/colabora/')); ?>">Colabora <span aria-hidden="true">→</span></a></div></aside>
