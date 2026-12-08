<footer id="colophon" class="site-footer"><div class="container">
<nav aria-label="Información del sitio" class="footer-links">
<?php foreach(array('acerca-de'=>'Acerca de','temas'=>'Temas','politica-editorial'=>'Política editorial','colabora'=>'Colabora','contacto'=>'Contacto') as $slug=>$label): ?><a href="<?php echo esc_url(home_url('/'.$slug.'/')); ?>"><?php echo esc_html($label); ?></a><?php endforeach; ?>
<?php if(get_privacy_policy_url()): ?><a href="<?php echo esc_url(get_privacy_policy_url()); ?>">Privacidad</a><?php endif; ?>
</nav><p>© <?php echo esc_html(wp_date('Y')); ?> DATOGEDON · Tecnología y desarrollo</p>
</div></footer></div><?php wp_footer(); ?></body></html>
