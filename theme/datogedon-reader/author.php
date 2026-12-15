<?php get_header(); $author=get_queried_object(); $corporate=function_exists('datogedon_is_editorial_author') && datogedon_is_editorial_author($author->ID); $entity=function_exists('datogedon_author_entity')?datogedon_author_entity($author->ID):null; ?>
<main id="primary" class="site-main container"><header class="author-profile">
<?php if(!$corporate)echo get_avatar($author->ID,80,'',esc_attr($author->display_name)); ?>
<div><p class="eyebrow"><?php echo $corporate?'Redacción de Datogedon':'Autor'; ?></p><h1><?php echo esc_html($author->display_name); ?></h1><?php if($corporate): ?>
<p>Juan Pax es el seudónimo que usa la redacción de Datogedon para sus noticias de tecnología. La responsabilidad por lo publicado corresponde a Datogedon.</p>
<p>El proceso editorial usa inteligencia artificial para localizar la fuente más cercana al origen de cada hecho, en su idioma, contrastar las afirmaciones con fuentes independientes y redactar el artículo en español. Las fuentes al pie permiten comprobar qué anunció el fabricante y qué se ha podido verificar. Cuando una persona de la redacción comprueba una prueba o un dato, el artículo indica qué revisó y con qué resultado.</p>
<p>Para pedir una corrección, escríbenos desde <a href="<?php echo esc_url(home_url('/contacto/')); ?>">Contacto</a> con la frase que conviene revisar y, si la tienes, una fuente que permita comprobarla.</p>
<?php else: ?>
<p><?php echo esc_html($entity?$entity['description']:get_the_author_meta('description',$author->ID)); ?></p>
<?php endif; ?><a href="<?php echo esc_url(home_url('/politica-editorial/')); ?>">Cómo publicamos</a></div></header>
<h2>Artículos</h2><?php while(have_posts()):the_post();set_query_var('datogedon_featured',false);get_template_part('template-parts/card');endwhile; ?>
<nav class="pagination" aria-label="Paginación de artículos del autor"><?php the_posts_pagination(array('prev_text'=>'← Anteriores','next_text'=>'Siguientes →')); ?></nav></main><?php get_footer(); ?>
