"""Verify one editorial draft/future post without exposing its body or credentials."""
import argparse,json,sys
from pathlib import Path
from runtime import WordPress,quality
p=argparse.ArgumentParser(description=__doc__);p.add_argument('--post-id',required=True,type=int);p.add_argument('--expect',choices=['draft','future','publish'],required=True)
p.add_argument('--kind',choices=['experience','news','guide'],default='experience')
p.add_argument('--state-dir',type=Path)
a=p.parse_args()
try:
 wp=WordPress(Path.home()/'.local/share/datogedon-mcp/credentials.json');post,_=wp.get(f'posts/{a.post_id}?context=edit')
 media={}
 if post.get('featured_media'):media[post['featured_media']]=wp.get(f"media/{post['featured_media']}?context=edit")[0]
 check=quality(post,media,a.kind)
 if a.state_dir:
  from runtime import read
  from editorial_policy import title_problems
  title_review=read(a.state_dir/'private'/f'title-review-{a.post_id}.json',{})
  check['problems']+=title_problems(post.get('title'),title_review.get('search_prefix'))
  if read(a.state_dir/'editorial-config.json',{}).get('editorial_policy',{}).get('version',0)>=2 and a.kind=='experience':
   from editorial_policy import review_problems
   check['problems']+=review_problems(post,a.state_dir)
 if a.state_dir and a.kind=='news':
  from editorial_policy import desk_problems
  cycle=read(a.state_dir/'private/cycle-context.json',{})
  check['problems']+=desk_problems(read(a.state_dir/'private/news-review.json'),since=cycle.get('started_at'),weekend=cycle.get('weekend',False))
 if a.kind=='news' and post.get('author')!=135:check['problems'].append('autor de noticias incorrecto')
 if post['status']!=a.expect:check['problems'].append('estado distinto del esperado')
 from editorial_policy import article_hash
 print(json.dumps({'post_id':a.post_id,'status':post['status'],'date':post['date'],'featured_media':post['featured_media'],'article_sha256':article_hash(post),**check},ensure_ascii=False))
 sys.exit(bool(check['problems']))
except Exception:
 print('No se pudo verificar la entrada; no considerar completada su programación.',file=sys.stderr);sys.exit(1)
