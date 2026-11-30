"""Select a single explicitly reserved practical guide, without moving missed slots."""
import json
from datetime import datetime

def select(root,cycle,config):
    if cycle.get('mode')!='experience' or not config.get('afternoon_guides',{}).get('enabled'):return None
    path=root/'private/afternoon-plan.json'
    if not path.exists():return None
    items=json.loads(path.read_text()).get('items',[])
    matches=[item for item in items if item.get('cycle_key')==cycle.get('key')]
    if len(matches)>1:raise ValueError('Más de una guía reservada para el ciclo')
    if not matches:return None
    item=matches[0]
    if not item.get('editorial_id') or not item.get('title') or not item.get('materials') or not item.get('source_candidates'):raise ValueError('Reserva didáctica incompleta')
    # Never trust a future slot, a worker-written completed flag or a past-day fallback.
    if datetime.fromisoformat(item['slot'])!=datetime.fromisoformat(cycle['slot']):raise ValueError('Reserva y horario no coinciden')
    queue=json.loads((root/'queue.json').read_text())
    previous=[p for p in queue.get('posts',[]) if p.get('editorial_id')==item['editorial_id']]
    if any(p.get('status') in ['published','scheduled','publish','future'] for p in previous):raise ValueError('La guía ya existe; conciliar sin duplicar')
    return item
