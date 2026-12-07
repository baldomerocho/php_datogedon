<?php
/** Reuse the existing Mailchimp form, audience and confirmation policy. */
$form_id=absint(get_option('mc4wp_default_form_id'));
if(!shortcode_exists('mc4wp_form') || !$form_id || get_post_status($form_id)!=='publish')return;
?>
<section class="newsletter container" aria-labelledby="newsletter-heading">
    <div class="newsletter-copy">
        <h2 id="newsletter-heading">Datogedon en tu correo</h2>
        <p>Recibe el resumen de noticias de tecnología y nuevas guías los lunes y viernes.</p>
        <p class="newsletter-note">Puedes darte de baja cuando quieras. <?php if(get_privacy_policy_url()): ?><a href="<?php echo esc_url(get_privacy_policy_url()); ?>">Privacidad</a><?php endif; ?></p>
    </div>
    <div class="newsletter-form"><?php echo do_shortcode('[mc4wp_form id="'.$form_id.'"]'); ?></div>
</section>
