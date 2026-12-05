"""Versioned editorial completeness checks; never claim to prove semantic quality."""
import hashlib,json,re
from datetime import datetime
from html import unescape
from pathlib import Path

VERSION=2
LANES={'ai','frameworks','leadership','markets','mobile','security_policy'}
CASE_FIELDS=('problem','change','mechanism','result','takeaway')
def text(value):
    return value.get('raw',value.get('rendered','')) if isinstance(value,dict) else str(value or '')
def normalized(value):return ' '.join(unescape(re.sub('<[^>]+>',' ',text(value))).casefold().split())
def article_hash(post):
    content={k:text(post.get(k,'')) for k in ['title','content','excerpt']}
    return hashlib.sha256(json.dumps(content,sort_keys=True,ensure_ascii=False).encode()).hexdigest()
def case_problems(case,body):
    problems=[];body=normalized(body)
    for key in CASE_FIELDS:
        value=case.get(key) if isinstance(case,dict) else None
        if not isinstance(value,str) or len(value.strip())<24 or normalized(value) not in body:
            problems.append('caso sin '+key+' concreto presente en el texto')
    return problems
def review_problems(post,root):
    path=Path(root)/'private/editorial-reviews'/(str(int(post['id']))+'.json')
    try:review=json.loads(path.read_text())
    except (FileNotFoundError,json.JSONDecodeError):return ['falta revisión de caso concreto']
    problems=[]
    if review.get('version')!=VERSION or review.get('post_id')!=post['id'] or review.get('article_sha256')!=article_hash(post):
        problems.append('revisión no corresponde a esta versión del artículo')
    problems+=case_problems(review.get('case'),post.get('content',''))
    for key in ['human_decision','ai_decision','verification_limit']:
        value=review.get(key)
        if not isinstance(value,str) or len(value.strip())<24:problems.append('revisión incompleta: '+key)
    refs=review.get('evidence_refs')
    if not isinstance(refs,list) or not refs or any(not isinstance(r,str) or not r.strip() for r in refs):problems.append('evidencia privada del caso no referenciada')
    # Historical reviews remain readable; new reviews describe the actual case.
    steps=review.get('case_sequence',review.get('reader_steps'))
    if not isinstance(steps,list) or not 2<=len(steps)<=5 or any(not isinstance(s,str) or len(s.strip())<12 for s in steps):problems.append('falta secuencia documentada del caso')
    elif any(normalized(s) not in normalized(post.get('content','')) for s in steps):problems.append('la secuencia del caso no aparece en el artículo')
    if review.get('artifact_kind') not in ['diagram','code','comparison','steps']:problems.append('falta apoyo didáctico concreto')
    excerpt=review.get('artifact_excerpt')
    if not isinstance(excerpt,str) or len(excerpt.strip())<24 or normalized(excerpt) not in normalized(post.get('content','')):problems.append('apoyo didáctico no localizado en el artículo')
    return problems
def desk_problems(review,no_story=False,since=None):
    if not isinstance(review,dict):return ['falta revisión de la mesa de noticias']
    if since:
        try:
            if datetime.fromisoformat(review['reviewed_at'])<datetime.fromisoformat(since):return ['revisión de noticias anterior al ciclo']
        except (KeyError,TypeError,ValueError):return ['fecha de revisión de noticias ausente o inválida']
    if no_story:
        lanes=review.get('coverage_lanes_reviewed',[])
        if not isinstance(lanes,list) or any(not isinstance(l,str) for l in lanes) or len(set(lanes)&LANES)<4:return ['no_story requiere revisar al menos cuatro áreas distintas']
    elif review.get('coverage_lane') not in LANES:return ['noticia sin área editorial reconocida']
    return []
