<?php
/** Reuse the existing Mailchimp form, audience and confirmation policy. */
$form_id=absint(get_option('mc4wp_default_form_id'));
if(!shortcode_exists('mc4wp_form') || !$form_id || get_post_status($form_id)!=='publish')return;
$uid=wp_unique_id('newsletter-');
$label_bound=false;
$markup=new WP_HTML_Tag_Processor(do_shortcode('[mc4wp_form id="'.$form_id.'"]'));
while($markup->next_tag()) {
    if($markup->get_tag()==='LABEL' && !$label_bound && (!$markup->get_attribute('for') || $markup->get_attribute('for')==='newsletter-email')){$markup->set_attribute('for',$uid.'email');$label_bound=true;}
    if($markup->get_tag()==='INPUT' && $markup->get_attribute('name')==='EMAIL') {
        $markup->set_attribute('id',$uid.'email');
        $markup->set_attribute('autocomplete','email');
    }
}
?>
<section class="newsletter" data-placement="<?php echo esc_attr($args['placement']??'article'); ?>" aria-labelledby="<?php echo esc_attr($uid.'heading'); ?>">
    <div class="newsletter-copy">
        <h2 id="<?php echo esc_attr($uid.'heading'); ?>">Datogedon en tu correo</h2>
        <p>Recibe el resumen de noticias de tecnología y nuevas guías los lunes y viernes.</p>
        <p class="newsletter-note">Puedes darte de baja cuando quieras. <?php if(get_privacy_policy_url()): ?><a href="<?php echo esc_url(get_privacy_policy_url()); ?>">Privacidad</a><?php endif; ?></p>
    </div>
    <div class="newsletter-form"><?php echo $markup->get_updated_html(); ?></div>
</section>
