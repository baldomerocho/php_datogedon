"""Mac-only editorial windows. One durable attempt per window; no missed-slot bursts."""
import argparse,fcntl,json,os,sys
from argparse import Namespace
from datetime import datetime,timedelta
from pathlib import Path
from runtime import TZ,now,read,write,execute,notify
HOURS={'experience':[13,14],'news':list(range(6,13))+[15,16,17]}
def due(current,mode,catch_up=True):
    current=current.astimezone(TZ)
    hours=HOURS[mode]
    eligible=[current.replace(hour=h,minute=0,second=0,microsecond=0) for h in hours if h<=current.hour]
    if not eligible:return None
    slot=max(eligible)
    if current-slot>timedelta(minutes=75 if mode=='news' else 120):return None
    return {'key':slot.strftime('%Y-%m-%d')+':'+mode+':'+slot.strftime('%H%M'),'mode':mode,'slot':slot.isoformat(),'day':slot.date().isoformat(),'author':135 if mode=='news' else None,'publication':'publish_after_checks_same_day','max_posts':1,'weekend':current.weekday()>=5,'news_policy':'extraordinary_only' if mode=='news' and current.weekday()>=5 else 'regular'}

def period(hour):return 'am' if hour<13 else 'pm'
def news_slots_used(work,day,ledger,half=None):
    # Una publicación incierta conserva su cupo hasta poder conciliarla.
    # half='am'|'pm' cuenta solo esa franja. Cada publicación pertenece a una sola:
    # la de su ciclo si se conoce (recibo o cycle_key), y si no, la de su hora.
    prefix=day+':news:'
    posts={}
    confirmed_cycles=set()
    for post in read(work/'queue.json',{}).get('posts',[]):
        date=post.get('remote_date') or post.get('date') or ''
        if post.get('status') in ('publish','published') and date[:10]==day:
            key=post.get('cycle_key') or ''
            hour=key[-4:-2] if key.startswith(prefix) and key[-4:].isdigit() else date[11:13]
            posts[str(post['post_id'])]=period(int(hour)) if hour.isdigit() else 'am'
            confirmed_cycles.add(post.get('cycle_key'))
    uncertain=0
    for key,record in ledger.items():
        if not key.startswith(prefix) or record['status']=='daily_limit':continue
        slot=period(int(key[-4:-2]))
        receipt=read(work/'private/cycle-success'/(key+'.json'),{})
        if receipt:
            for post_id in receipt['post_ids']:posts[str(post_id)]=slot
        elif key not in confirmed_cycles and half in (None,slot):
            uncertain+=1
    return sum(1 for slot in posts.values() if half in (None,slot))+uncertain

def run(root,mode,health=False):
    private=root/'private';private.mkdir(mode=0o700,parents=True,exist_ok=True)
    config=read(root/'editorial-config.json',{})
    current=now();cycle=due(current,mode,config.get('publication_schedule',{}).get('catch_up',True))
    if health:
        ledger=read(private/'cycles.json',{})
        issues=[{'key':key,'status':value['status']} for key,value in ledger.items() if key.startswith(current.astimezone(TZ).date().isoformat()) and (value['status'] in ['failed','partial'] or value['status']=='started' and current-datetime.fromisoformat(value['started_at'])>timedelta(minutes=60))]
        for candidate_mode in HOURS:
            for hour in HOURS[candidate_mode]:
                slot=current.astimezone(TZ).replace(hour=hour,minute=0,second=0,microsecond=0)
                key=slot.strftime('%Y-%m-%d')+':'+candidate_mode+':'+slot.strftime('%H%M')
                if current-slot>timedelta(minutes=50) and key not in ledger:issues.append({'key':key,'status':'missing'})
        report={'checked_at':current.isoformat(),'healthy':not issues,'issues':issues};write(root/'editorial-health.json',report)
        if issues:notify(root,'cycle_failed','Hay un ciclo editorial que requiere revisión; no se reintentó a ciegas.')
        return report
    lock=(private/'cycles.lock').open('w')
    try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    except BlockingIOError:return {'stage':'busy','mode':mode}
    with lock:
        ledger=read(private/'cycles.json',{})
        if not cycle:return {'stage':'not_due','mode':mode}
        previous=ledger.get(cycle['key'],{})
        if previous and (previous['status']!='partial' or previous.get('attempts',1)>=3):return {'stage':'already_attempted','key':cycle['key'],'status':previous['status']}
        work=root/'news' if mode=='news' else root
        if mode=='news':
            limit=config.get('news',{}).get('daily_limit',2)
            if type(limit) is not int or limit<0:raise ValueError('news.daily_limit debe ser un entero no negativo')
            receipt=read(work/'private/cycle-success'/(cycle['key']+'.json'),{})
            media_retry=previous.get('status')=='partial' and receipt.get('media_pending') and receipt.get('date')==cycle['day']
            half_limit=config.get('news',{}).get('period_limit')
            if half_limit is not None and (type(half_limit) is not int or half_limit<0):raise ValueError('news.period_limit debe ser un entero no negativo')
            half=period(int(cycle['key'][-4:-2]))
            blocked=None
            if not media_retry:
                if news_slots_used(work,cycle['day'],ledger)>=limit:blocked={'status':'daily_limit','limit':limit,'scope':'day'}
                elif half_limit is not None and news_slots_used(work,cycle['day'],ledger,half)>=half_limit:blocked={'status':'daily_limit','limit':half_limit,'scope':'period','period':half}
            if blocked:
                ledger[cycle['key']]=blocked
                write(private/'cycles.json',ledger)
                return {'key':cycle['key'],**blocked}
            work.mkdir(mode=0o700,exist_ok=True)
            # Share only technical helpers; news never collects private assistant sessions.
            for name in ['wp-mcp-transport.py']:
                dest=work/name
                if not dest.exists():dest.symlink_to(root/name)
            write(work/'editorial-config.json',{'publication_schedule':{'catch_up':True},'video':config.get('video',{}),'editorial_policy':config.get('editorial_policy',{})})
            if not (work/'queue.json').exists():write(work/'queue.json',{'posts':[],'evidence_review':{}})
            template=Path(__file__).with_name('news-task.txt').read_text()
            (work/'NEWS-TASK.txt').write_text(template);os.chmod(work/'NEWS-TASK.txt',0o600)
        # The transport uses its own file location; a news-root copy keeps request state separate.
        if mode=='news' and (work/'wp-mcp-transport.py').is_symlink():
            (work/'wp-mcp-transport.py').unlink();(work/'wp-mcp-transport.py').write_bytes((root/'wp-mcp-transport.py').read_bytes());os.chmod(work/'wp-mcp-transport.py',0o600)
        cycle['started_at']=current.isoformat();write(work/'private/cycle-context.json',cycle)
        if mode=='experience':
            (work/'DAILY-TASK.txt').write_text(Path(__file__).with_name('task.txt').read_text());os.chmod(work/'DAILY-TASK.txt',0o600)
        ledger[cycle['key']]={'status':'started','started_at':current.isoformat(),'runtime_release':Path(__file__).resolve().parent.name,'attempts':previous.get('attempts',0)+1};write(private/'cycles.json',ledger)
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False,adopt_today=False,credentials=Path.home()/'.local/share/datogedon-mcp/credentials.json')
        try:
            result=execute(work,args)
            ledger[cycle['key']].update(status='completed' if result==0 else 'failed',finished_at=now().isoformat(),result=result)
            if result:
                failure=read(work/'daily-status.json',{})
                if failure.get('status')=='partial':ledger[cycle['key']]['status']='partial'
                ledger[cycle['key']].update({k:failure[k] for k in ['failed_stage','reason','preflight_issues','worker_exit_code'] if k in failure})
        except Exception as error:
            ledger[cycle['key']].update(status='failed',finished_at=now().isoformat(),error=type(error).__name__)
        write(private/'cycles.json',ledger)
        return {'key':cycle['key'],**ledger[cycle['key']]}
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--state-dir',type=Path,required=True);p.add_argument('--mode',choices=HOURS,default='experience');p.add_argument('--health',action='store_true');a=p.parse_args()
    r=run(a.state_dir.resolve(),a.mode,a.health);print(json.dumps(r,ensure_ascii=False));sys.exit(1 if r.get('status') in ['failed','partial'] or r.get('healthy') is False else 0)
