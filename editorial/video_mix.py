"""Generated scenes of the news Short (script_version 5).

A scene shows a real capture only when the page gave exactly what was asked for. Every scene also
carries a designed visual (figure, comparison, steps, simulated chat or terminal…), which is what
appears when there is no capture to show: nothing is repeated and our own article is never the picture."""

# Simulated interfaces: always labelled on screen as an illustrative example.
EXAMPLES={'chat','terminal','notify','toggle'}
MAX_CAPTURES=3

def text(value,limit,least=1):
    return isinstance(value,str) and least<=len(value.strip())<=limit and '\n' not in value

def rows(value,least,most):
    return isinstance(value,list) and least<=len(value)<=most and all(isinstance(item,dict) for item in value)

def number(value):return type(value) in (int,float) and value==value and 0<=value<1e15

def side(value):
    return isinstance(value,dict) and text(value.get('title'),18) and isinstance(value.get('items'),list) and 1<=len(value['items'])<=3 and all(text(item,34) for item in value['items'])

CHECKS={
 'stat':lambda d:text(d.get('value'),12) and any(c.isdigit() for c in d['value']) and text(d.get('label'),44) and ('note' not in d or text(d['note'],48)),
 'compare':lambda d:side(d.get('left')) and side(d.get('right')),
 'steps':lambda d:isinstance(d.get('items'),list) and 2<=len(d['items'])<=4 and all(text(item,46) for item in d['items']),
 'bars':lambda d:rows(d.get('rows'),2,5) and all(text(r.get('label'),22) and number(r.get('value')) and text(r.get('display'),12) for r in d['rows']) and any(r['value']>0 for r in d['rows'])
        and ('title' not in d or text(d['title'],34)) and ('highlight' not in d or type(d['highlight']) is int and 0<=d['highlight']<len(d['rows'])),
 'list':lambda d:rows(d.get('rows'),2,5) and all(text(r.get('label'),30) and r.get('state') in ('yes','no','soon') and ('note' not in r or text(r['note'],34)) for r in d['rows']) and ('title' not in d or text(d['title'],34)),
 'quote':lambda d:text(d.get('text'),150,20) and text(d.get('author'),36) and ('role' not in d or text(d['role'],40)),
 'timeline':lambda d:rows(d.get('items'),2,4) and all(text(i.get('when'),16) and text(i.get('what'),40) for i in d['items']),
 'chat':lambda d:text(d.get('app'),18) and text(d.get('user'),90,8) and text(d.get('reply'),170,12),
 'terminal':lambda d:isinstance(d.get('lines'),list) and 2<=len(d['lines'])<=6 and all(isinstance(l,dict) and len(l)==1 and next(iter(l)) in ('cmd','out') and text(next(iter(l.values())),40) for l in d['lines'])
        and any('cmd' in l for l in d['lines']) and ('title' not in d or text(d['title'],24)),
 'notify':lambda d:text(d.get('app'),18) and rows(d.get('items'),1,3) and all(text(i.get('title'),30) and ('body' not in i or text(i['body'],64)) for i in d['items']),
 'toggle':lambda d:text(d.get('title'),30) and rows(d.get('rows'),1,4) and all(text(r.get('label'),26) and type(r.get('on')) is bool for r in d['rows']),
}

def strings(value):
    if isinstance(value,str):yield value
    elif isinstance(value,dict):
        for item in value.values():yield from strings(item)
    elif isinstance(value,list):
        for item in value:yield from strings(item)

def validate_mixed(brief):
    """Scene rules of script_version 5; the script, hook, caption and audience checks are the common ones."""
    from video_clips import highlight_boxes,clip_file
    from video_evidence import asset
    if brief.get('series_title')!='Noticias de tecnología':raise ValueError('El formato mixto es solo para noticias')
    kinds={};captures=set();clips=0
    for scene in brief['scenes']:
        if not isinstance(scene.get('headline'),str) or not 1<=len(scene['headline'])<=30:raise ValueError('El título de escena va en una línea: 30 caracteres como máximo')
        if not scene.get('chunks'):raise ValueError('Narration missing')
        design=scene.get('design')
        if not isinstance(design,dict) or design.get('kind') not in CHECKS:raise ValueError('Cada escena lleva un design con un kind admitido: '+', '.join(CHECKS))
        try:valid=CHECKS[design['kind']](design)
        except (KeyError,TypeError,AttributeError,StopIteration):valid=False
        if not valid:raise ValueError(f"design «{design['kind']}» incompleto o con textos fuera de medida en «{scene['headline']}»")
        kinds[design['kind']]=kinds.get(design['kind'],0)+1
        if design['kind'] not in EXAMPLES:
            if not text(design.get('source'),48):raise ValueError('Un design con datos reales lleva source: de dónde sale la cifra o la cita')
        data=scene.get('visual_data')
        if data is None:continue
        if not isinstance(data,dict) or not data.get('asset'):raise ValueError('La captura pedida aún no existe; el padre la toma antes de validar')
        asset(data,brief)
        if data.get('source_url')==brief.get('article_url'):raise ValueError('La nota de Datogedon no es una captura válida')
        if data.get('kind') not in ('screenshot','source_image') or not text(data.get('caption'),60):raise ValueError('Describe la captura en español (caption)')
        if 'quote' in data and not text(data['quote'],60):raise ValueError('quote: 1–60 caracteres')
        if 'highlight' in data and highlight_boxes(data) is None:raise ValueError('highlight debe ser una frase capturada en esa misma imagen')
        if 'focus' in data:
            f=data['focus']
            if 'highlight' in data or not isinstance(f,list) or len(f)!=4 or any(type(v) not in (int,float) for v in f) or min(f)<0 or f[2]<.05 or f[3]<.05 or f[0]+f[2]>1.001 or f[1]+f[3]>1.001:
                raise ValueError('focus: [x,y,ancho,alto] en fracciones de 0 a 1, sin highlight')
        if data['sha256'] in captures:raise ValueError('Una misma captura no se repite en dos escenas')
        captures.add(data['sha256'])
        if 'clip' in data:clip_file(data);clips+=1
    if any(count>2 for count in kinds.values()):raise ValueError('No repitas el mismo tipo de design más de dos veces')
    if len(kinds)<2:raise ValueError('Usa al menos dos tipos de design distintos')
    if len(captures)>MAX_CAPTURES or clips>1:raise ValueError('Tres capturas y un recorrido como máximo')

def scene_props(scene):
    """What the composition draws for a scene without a capture."""
    design={k:v for k,v in scene['design'].items() if k!='source'}
    item={'kind':'design','design':design,'example':design['kind'] in EXAMPLES}
    if scene['design'].get('source'):item['source']='Fuente: '+scene['design']['source']
    return item
