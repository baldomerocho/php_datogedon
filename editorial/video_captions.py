"""Shared caption direction: six-word phrases, active-word highlight, fixed safe area."""
from functools import lru_cache
from pathlib import Path
import re
STYLE={'name':'animated-word-v1','highlight':'#79DED3','background':'#0c0d0f','text':'#f5f6f7','font_size':43,'left':84,'right':150,'top':1448,'max_words':6}


# Editorial adaptations for legibility, not official brand specifications.
TECHNOLOGY_COLORS={'rust':'#FFAA8C','php':'#C9B3FF','node':'#A5DD83','nodejs':'#A5DD83','node.js':'#A5DD83','typescript':'#8EC7FF','claude':'#FFB99E','gemini':'#8EC7FF','facebook':'#8EB8FF'}
GOOGLE_COLORS=('#8EC7FF','#FFA5A1','#FFE184','#A5DDAC')
def technology_key(word):
    return re.sub(r'^\W+|\W+$','',word.lower())
def caption_color(word):
    return TECHNOLOGY_COLORS.get(technology_key(word),STYLE['highlight'])

def cues(chunks):
    result=[]
    for chunk in chunks:
        words=chunk['text'].split();count=len(words)
        if not count:continue
        duration=chunk['end']-chunk['start']
        for start in range(0,count,STYLE['max_words']):
            end=min(count,start+STYLE['max_words'])
            result.append({'text':' '.join(words[start:end]),'start':chunk['start']+duration*start/count,'end':chunk['start']+duration*end/count})
    return result

def active_word(cue,time):
    if not cue['start']<=time<cue['end']:return None
    return min(len(cue['text'].split())-1,int((time-cue['start'])/(cue['end']-cue['start'])*len(cue['text'].split())))

@lru_cache(maxsize=1)
def font():
    from PIL import ImageFont
    paths=['/System/Library/Fonts/Supplemental/Arial Bold.ttf','/usr/share/fonts/truetype/msttcorefonts/Arial_Bold.ttf','/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf']
    path=next((p for p in paths if Path(p).is_file()),None)
    if not path:raise ValueError('Caption font is unavailable')
    return ImageFont.truetype(path,STYLE['font_size'])

@lru_cache(maxsize=512)
def tile(text,index):
    from PIL import Image,ImageDraw
    f=font();words=text.split();lines=[[]]
    for i,word in enumerate(words):
        trial=' '.join(w for _,w in lines[-1])+(' ' if lines[-1] else '')+word
        if lines[-1] and f.getlength(trial)>790:lines.append([])
        lines[-1].append((i,word))
    line_widths=[f.getlength(' '.join(w for _,w in line)) for line in lines]
    width=min(846,round(max(line_widths))+56);height=round(len(lines)*43*1.25)+36
    image=Image.new('RGBA',(width,height));draw=ImageDraw.Draw(image)
    draw.rounded_rectangle((0,0,width-1,height-1),radius=16,fill=(12,13,15,234),outline='#434448',width=1)
    for row,line in enumerate(lines):
        x=(width-line_widths[row])/2
        for i,word in line:
            ascent,descent=f.getmetrics();baseline=18+ascent+(43*1.25-ascent-descent)/2+row*43*1.25
            if i==index and technology_key(word)=='gemini':
                offset=0
                for j,letter in enumerate(word):
                    draw.text((x+offset,baseline),letter,font=f,fill=GOOGLE_COLORS[j%len(GOOGLE_COLORS)],anchor='ls')
                    offset=f.getlength(word[:j+1])
            else:draw.text((x,baseline),word,font=f,fill=caption_color(word) if i==index else STYLE['text'],anchor='ls',stroke_width=0)
            x+=f.getlength(word+' ')
    return image

def draw(image,phrases,time):
    cue=next((c for c in phrases if c['start']<=time<c['end']),None)
    if cue is None:return image
    panel=tile(cue['text'],active_word(cue,time));left=STYLE['left']+(846-panel.width)//2;top=STYLE['top']+max(0,(114-panel.height)//2)
    result=image.copy();result.paste(panel,(left,top),panel);return result
