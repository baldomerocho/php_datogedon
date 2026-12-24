"""Resume media independently from an already verified article publication."""
from pathlib import Path
import fcntl
from runtime import read,write,notify,now,TZ

def news_decision(root,post_id,brief,limit,config_state=None):
    """Reserve before rendering. Retries keep the original decision and day."""
    directory=root/'private'
    path=directory/'news-short-decisions.json'
    key=str(post_id)
    with (directory/'news-short-decisions.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        decisions=read(path,{})
        failed={str(k) for k,job in read(Path(config_state).expanduser()/'queue.json',{'jobs':{}})['jobs'].items() if job.get('status')=='failed'} if config_state else set()
        def taken(day):return sum(v.get('day')==day and v.get('status')=='selected' and k not in failed for k,v in decisions.items() if k!=key)
        if type(limit) is not int or limit<0:raise ValueError('Invalid daily news Short limit')
        known=decisions.get(key,{})
        if known.get('status')=='video_skipped':return known
        # A failed video gave its slot back: the retry keeps it only while the day still has room.
        if known.get('status')=='selected' and (key not in failed or taken(known.get('day'))<limit):return known
        if known.get('status')=='selected':
            decisions[key]={**known,'status':'video_skipped','reason':f'Cupo diario de {limit} Shorts de noticias cubierto tras un intento fallido'};write(path,decisions);return decisions[key]
        day=now().astimezone(TZ).date().isoformat()
        reason=brief.get('video_skipped')
        if reason is not None and (not isinstance(reason,str) or not reason.strip()):
            raise ValueError('video_skipped requiere un motivo')
        # A reserved slot whose video never got made does not use up the day.
        if not reason and taken(day)>=limit:
            reason=f'Cupo diario de {limit} Shorts de noticias cubierto'
        if not reason:
            from video import validate
            validate(brief,news=True)
        result={'post_id':post_id,'day':day,'status':'video_skipped' if reason else 'selected',
                'reason':reason or brief['audience_hook']}
        decisions[key]=result
        write(path,decisions)
        return result

def problems(report):
    result=[]
    for job in report.get('video_jobs',[]):
        if job.get('status') not in ['ready_for_review','published','scheduled','video_skipped']:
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
            if cycle['mode']=='news':
                brief_path=root/'private'/f"video-brief-{post['id']}.json"
                requested=read(brief_path,{})
                # Capture files are named after the post: only the brief of this very article may write them.
                if requested.get('script_version',1)>=4 and requested.get('post_id')==post['id'] and requested.get('article_url')==post['link']:
                    # The sandboxed writer cannot open a browser; captures are taken here, before any check.
                    from video_clips import materialize
                    materialize(brief_path,config['video'])
                brief=read(brief_path,{})
                if brief.get('post_id')!=post['id'] or brief.get('article_url')!=post['link']:
                    raise ValueError('El brief debe corresponder al artículo publicado')
                decision=news_decision(root,post['id'],brief,config['video'].get('daily_news_limit',3),config['video'].get('state_dir'))
                if decision['status']=='video_skipped':
                    jobs.append(decision);continue
            if config.get('editorial_policy',{}).get('version',0)>=2:
                brief=read(root/'private'/f"video-brief-{post['id']}.json",{})
                if brief.get('editorial_policy_version')!=2:raise RuntimeError('El nuevo corto no tiene revisión editorial v2')
                if cycle['mode']=='experience' and not guide and brief.get('series_title')!='Experiencias con IA':raise RuntimeError('El corto debe explicar su caso')
            if post.get('featured_media'):post['_video_cover_source']={'source_url':wp.get(f"media/{post['featured_media']}?context=edit")[0]['source_url']}
            jobs.append(render_video(root,post,config['video']))
        except Exception as error:jobs.append({'post_id':summary['id'],'status':'failed','error':type(error).__name__,'error_message':str(error)[:300]})
    report={'video_jobs':[{k:j[k] for k in ['post_id','status','error','error_message','reason'] if k in j} for j in jobs]}
    if any(j.get('status') not in ('ready_for_review','video_skipped') for j in jobs):notify(root,'video_pending','El artículo se publicó, pero su video requiere revisión técnica.')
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
