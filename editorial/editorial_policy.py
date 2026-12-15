"""Versioned editorial completeness checks; never claim to prove semantic quality."""
import hashlib,json,re
from datetime import datetime
from html import unescape
from pathlib import Path
from urllib.parse import urlsplit

VERSION=2
LANES={'ai','frameworks','tools','mobile','security_policy'}
CASE_FIELDS=('problem','change','mechanism','result','takeaway')
def text(value):
    return value.get('raw',value.get('rendered','')) if isinstance(value,dict) else str(value or '')
def normalized(value):return ' '.join(unescape(re.sub('<[^>]+>',' ',text(value))).casefold().split())
def title_problems(title,search_prefix):
    visible=unescape(re.sub('<[^>]+>','',text(title))).strip()
    prefix=normalized(search_prefix).strip('¿? ')
    problems=[]
    if not visible or len(visible)>65:problems.append('título vacío o superior a 65 caracteres')
    if not prefix or not re.match(re.escape(prefix)+r'(?!\w)',normalized(visible).lstrip('¿ ')):
        problems.append('el título debe empezar por el producto o la consulta')
    if re.search(r'(?i)(?:[$€£]\s*\d|\d[\d.,]*\s*(?:millones|millardos|billones|dólares|euros|USD|EUR)\b)',visible) or (
        re.search(r'\d',visible) and re.search(r'(?i)\b(ingresos|beneficios|facturación|ganancias|ventas|cotización|EBITDA)\b',visible)):
        problems.append('título con cifras financieras')
    return problems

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
def desk_problems(review,no_story=False,since=None,weekend=False):
    if not isinstance(review,dict):return ['falta revisión de la mesa de noticias']
    if since:
        try:
            if datetime.fromisoformat(review['reviewed_at'])<datetime.fromisoformat(since):return ['revisión de noticias anterior al ciclo']
        except (KeyError,TypeError,ValueError):return ['fecha de revisión de noticias ausente o inválida']
    if no_story:
        lanes=review.get('coverage_lanes_reviewed',[])
        if not isinstance(lanes,list) or any(not isinstance(l,str) for l in lanes) or len(set(lanes)&LANES)<4:return ['no_story requiere revisar al menos cuatro áreas distintas']
    elif review.get('coverage_lane') not in LANES:return ['noticia sin área editorial reconocida']
    if not no_story:
        if review.get('topic_kind') not in ('tool','release','change','incident','outage'):
            return ['tema fuera de la cobertura práctica']
        market=review.get('affected_market')
        if market not in ('España','Latinoamérica','Global') or not isinstance(review.get('reader_impact'),str) or not review['reader_impact'].strip():
            return ['falta consecuencia concreta para lectores de España o Latinoamérica']
        # Un incidente en otro país vale si el producto afectado también se usa en la región.
        if market=='Global' and review.get('topic_kind') in ('incident','outage') and review.get('affected_product_scope')!='international':
            return ['incidente local de otro país sin producto usado en España o Latinoamérica']
        source=urlsplit(review.get('impact_source') or '')
        if source.scheme!='https' or not source.hostname:return ['falta fuente del impacto']
    if weekend and not no_story:
        exception=review.get('weekend_exception',{})
        if exception.get('event_kind') not in ['major_security_incident','widespread_outage','major_release','urgent_regulatory_change']:
            return ['fin de semana: falta un acontecimiento extraordinario verificado']
        if not isinstance(exception.get('why_now'),str) or len(exception['why_now'].strip())<40:
            return ['fin de semana: falta justificar la urgencia e impacto real']
        urls=[exception.get('primary_source',''),exception.get('independent_source','')]
        if any(urlsplit(u).scheme!='https' or not urlsplit(u).hostname for u in urls) or len({urlsplit(u).hostname for u in urls})<2:
            return ['fin de semana: se requieren fuentes primaria e independiente identificadas']
    return []
