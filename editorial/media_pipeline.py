"""Resume media independently from an already verified article publication."""
from pathlib import Path
from runtime import read,notify

def problems(report):
    result=[]
    for job in report.get('video_jobs',[]):
        if job.get('status') not in ['ready_for_review','published','scheduled']:
            result.append(f"video {job['post_id']}: {job.get('status','unknown')}")
    for delivery in report.get('social_distribution',[]):
        if delivery.get('status') not in ['queued','published','scheduled']:
            result.append(f"distribution {delivery['post_id']}: {delivery.get('status','unknown')}")
    return result

def distribute(root,wp,posts,config,cycle,guide=False):
    if not cycle or not config.get('video',{}).get('enabled'):return {}
    from video import enqueue as render_video
    jobs=[]
    for summary in posts:
        try:
            post=wp.get(f"posts/{summary['id']}?context=edit")[0]
            if post.get('status')!='publish':raise ValueError('Existing article is not public')
            if config.get('editorial_policy',{}).get('version',0)>=2:
                brief=read(root/'private'/f"video-brief-{post['id']}.json",{})
                if brief.get('editorial_policy_version')!=2:raise RuntimeError('El nuevo corto no tiene revisión editorial v2')
                if cycle['mode']=='experience' and not guide and brief.get('series_title')!='Experiencias con IA':raise RuntimeError('El corto debe explicar su caso')
            if post.get('featured_media'):post['_video_cover_source']={'source_url':wp.get(f"media/{post['featured_media']}?context=edit")[0]['source_url']}
            jobs.append(render_video(root,post,config['video']))
        except Exception as error:jobs.append({'post_id':summary['id'],'status':'failed','error':type(error).__name__})
    report={'video_jobs':[{k:j[k] for k in ['post_id','status','error','error_message'] if k in j} for j in jobs]}
    if any(j.get('status')!='ready_for_review' for j in jobs):notify(root,'video_pending','El artículo se publicó, pero su video requiere revisión técnica.')
    if config['video'].get('distribution',{}).get('enabled'):
        from social import enqueue,wake
        distribution_root=Path(config['video']['state_dir']).expanduser().parent
        deliveries=[]
        for summary,job in zip(posts,jobs):
            if job.get('status')!='ready_for_review':continue
            try:
                delivery=enqueue(distribution_root,wp.get(f"posts/{summary['id']}?context=edit")[0],job,cycle['mode'])
                if not delivery.get('platforms'):raise RuntimeError('Distribution did not accept any platform')
                deliveries.append({'post_id':summary['id'],'status':'queued','platforms':list(delivery['platforms'])})
            except Exception as error:
                deliveries.append({'post_id':summary['id'],'status':'blocked','reason':type(error).__name__})
                notify(root,'social_enqueue_failed','El video está listo, pero no pudo entrar a distribución.')
        report['social_distribution']=deliveries
        if any(d['status']=='queued' for d in deliveries):report['social_worker_signaled']=wake(distribution_root)
    return report
