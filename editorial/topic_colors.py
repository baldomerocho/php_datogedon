"""Colores de titular sobre las superficies oscuras de las tarjetas."""
import re

COLORS = {
    'rust': '#FF916B', 'php': '#C4B5FD', 'node': '#90D477',
    'typescript': '#78B9FF', 'claude': '#FFA476', 'openai': '#80DFBD',
    'google': '#8AB4F8', 'apple': '#D5DAE1', 'microsoft': '#FFBC75',
    'teal': '#61D7D0',
}
ALIASES = {'ts': 'typescript', 'nodejs': 'node', 'anthropic': 'claude', 'chatgpt': 'openai'}

def topic_color(brief):
    chosen = str(brief.get('topic_color', '')).lower()
    if chosen in COLORS:
        return COLORS[chosen]
    for field in (brief.get('cover_title'), brief['scenes'][0]['headline'], brief.get('topic_label')):
        for word in re.findall(r'\w+', (field or '').lower()):
            key = ALIASES.get(word, word)
            if key in COLORS:
                return COLORS[key]
    return COLORS['teal']
