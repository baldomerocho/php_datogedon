"""News Short made of real captures: timed captions, layout and the Remotion render.

The brief keeps the evidence scenes of the card format, so the same script can fall
back to cards when this renderer is unavailable."""
import hashlib,json,math,re,shutil,struct,subprocess,wave
from pathlib import Path

COMPOSITION='DatogedonNewsShortClips'
FRAME=936;PAD=30;PAUSE=.12;TAIL=1.7
# A caption page never ends on one of these: the phrase would be cut before its noun or verb.
LINKING={'el','la','los','las','un','una','unos','unas','de','del','a','al','en','y','o','e','u','que','con','por','para',
         'su','sus','se','lo','le','les','como','sin','sobre','entre','hasta','desde','es','son','ya','no','ni','si','muy',
         'tan','mi','tu','este','esta','ese','esa','cada','todo','toda','más','menos','ha','han','fue','puede','pueden'}

def bare(word):return re.sub(r'^\W+|\W+$','',word.lower())

def sidecar(asset):
    try:data=json.loads(Path(str(asset)+'.json').read_text())
    except (OSError,ValueError):return {}
    return data if isinstance(data,dict) else {}

def highlight_boxes(data):
    """Line boxes measured by the capture helper for the phrase this scene points at."""
    boxes=(sidecar(data['asset']).get('highlights') or {}).get(data.get('highlight'))
    if not isinstance(boxes,list) or not boxes:return None
    if any(not isinstance(b,dict) or any(type(b.get(k)) not in (int,float) or b[k]<0 for k in 'xywh') or b['w']<4 or b['h']<4 for b in boxes):return None
    return [{k:b[k] for k in 'xywh'} for b in boxes]

def clip_file(data):
    from video_evidence import EVIDENCE_ROOT
    path=Path(data['clip']).expanduser().resolve()
    if path.suffix!='.mp4' or not path.is_relative_to(EVIDENCE_ROOT.resolve()) or not path.is_file():
        raise ValueError('El clip debe ser la grabación propia guardada en el directorio de evidencia')
    if path.stat().st_size>40*1024*1024:raise ValueError('El clip pesa demasiado')
    if hashlib.sha256(path.read_bytes()).hexdigest()!=data.get('clip_sha256'):raise ValueError('El clip cambió después de la revisión')
    meta=sidecar(data['asset'])
    if meta.get('clip_sha256')!=data['clip_sha256'] or not meta.get('own_recording'):
        raise ValueError('El clip debe venir de --scroll-to sobre la misma captura; no se admite video de terceros')
    return path

def validate_clips(brief):
    """Extra rules of script_version 4. The common evidence checks already ran."""
    if brief.get('series_title')!='Noticias de tecnología':raise ValueError('El formato con capturas es solo para noticias')
    scenes=brief['scenes'];clips=0
    for scene in scenes:
        if scene.get('visual')!='evidence':raise ValueError('En script_version 4 cada escena muestra una captura real (evidence)')
        if len(scene['headline'])>30:raise ValueError('El título de escena va en una línea: 30 caracteres como máximo')
        data=scene['visual_data']
        if 'quote' in data and (not isinstance(data['quote'],str) or not 1<=len(data['quote'])<=60):raise ValueError('quote: 1–60 caracteres')
        if 'highlight' in data and 'focus' in data:raise ValueError('Usa highlight o focus, no los dos')
        if 'highlight' in data and highlight_boxes(data) is None:
            raise ValueError('highlight debe ser una frase capturada con --highlight en esa misma imagen')
        if 'focus' in data:
            f=data['focus']
            if not isinstance(f,list) or len(f)!=4 or any(type(v) not in (int,float) for v in f) or min(f)<0 or f[2]<.05 or f[3]<.05 or f[0]+f[2]>1.001 or f[1]+f[3]>1.001:
                raise ValueError('focus: [x,y,ancho,alto] en fracciones de 0 a 1')
        if 'clip' in data:clip_file(data);clips+=1
    uses={}
    for scene in scenes:uses[scene['visual_data']['sha256']]=uses.get(scene['visual_data']['sha256'],0)+1
    if len(uses)<2:raise ValueError('Usa al menos dos capturas distintas')
    if max(uses.values())>3:raise ValueError('Una misma captura sirve en tres escenas como máximo')
    if clips>2:raise ValueError('Dos escenas con clip como máximo')

def syllables(word):return max(1,len(re.findall(r'[aeiouáéíóúü]+',word.lower())))

def wav_seconds(path):
    with wave.open(str(path),'rb') as stream:return stream.getnframes()/stream.getframerate()

def speech_spans(path):
    """Voiced stretches of one synthesized chunk, from the silences ffmpeg detects."""
    log=subprocess.run(['ffmpeg','-hide_banner','-nostats','-i',str(path),'-af','silencedetect=n=-38dB:d=0.07','-f','null','-'],capture_output=True,text=True,timeout=60).stderr
    starts=[float(v) for v in re.findall(r'silence_start: ([\d.]+)',log)];ends=[float(v) for v in re.findall(r'silence_end: ([\d.]+)',log)]
    total=wav_seconds(path);spans=[];cursor=0.0
    for start,end in sorted(zip(starts,ends+[total]*(len(starts)-len(ends)))):
        if start>cursor+.05:spans.append((cursor,start))
        cursor=end
    if total>cursor+.05:spans.append((cursor,total))
    return spans

def spread(words,start,end):
    weights=[syllables(w) for w in words];total=sum(weights);cursor=start;result=[]
    for word,weight in zip(words,weights):
        length=(end-start)*weight/total;result.append({'text':word,'start':round(cursor,3),'end':round(cursor+length,3)});cursor+=length
    return result

def word_times(text,start,spans,total):
    """Spread words by syllables, anchored to the measured pauses when punctuation matches them."""
    words=text.split();groups=[[]]
    for word in words:
        groups[-1].append(word)
        if re.search(r'[.,;:?!]$',word) and word is not words[-1]:groups.append([])
    if not spans:return spread(words,start,start+total)
    first,last=spans[0][0],spans[-1][1]
    if len(groups)==1 or len(spans)<len(groups):return spread(words,start+first,start+last)
    gaps=[(spans[i][1],spans[i+1][0],i) for i in range(len(spans)-1)]
    weight=sum(syllables(w) for w in words);done=0;cuts=[]
    for group in groups[:-1]:
        done+=sum(syllables(w) for w in group);expected=first+(last-first)*done/weight
        free=[g for g in gaps if not cuts or g[2]>cuts[-1]]
        if not free:return spread(words,start+first,start+last)
        cuts.append(max(free,key=lambda g:(g[1]-g[0])-abs((g[0]+g[1])/2-expected)*.25)[2])
    bounds=[first]+[v for c in cuts for v in (spans[c][1],spans[c+1][0])]+[last]
    return [w for i,group in enumerate(groups) for w in spread(group,start+bounds[2*i],start+bounds[2*i+1])]

def caption_pages(words):
    """Group timed words into pages of sense: break at punctuation, never on a linking word, no lone word."""
    groups=[[]]
    for word in words:
        groups[-1].append(word)
        if re.search(r'[.,;:?!]$',word['text']):groups.append([])
    groups=[g for g in groups if g]
    merged=[]
    for group in groups:
        if merged and (len(merged[-1])<2 or len(group)<2 and len(merged[-1])<5):merged[-1]=merged[-1]+group
        else:merged.append(list(group))
    pages=[]
    for group in merged:
        current=[];made=[]
        for word in group:
            if current and (len(current)>=5 or len(' '.join(w['text'] for w in current))+1+len(word['text'])>22):
                carry=[]
                while len(current)>2 and bare(current[-1]['text']) in LINKING:carry.insert(0,current.pop())
                made.append(current);current=carry
            current.append(word)
        if current:made.append(current)
        if len(made)>1 and len(made[-1])==1:
            if len(' '.join(w['text'] for w in made[-2]+made[-1]))<=26:
                last=made.pop();made[-1]=made[-1]+last
            elif len(made[-2])>2:made[-1]=[made[-2].pop()]+made[-1]
        pages+=made
    return [{'start':p[0]['start'],'end':p[-1]['end'],'words':p} for p in pages]

def png_size(path):
    with open(path,'rb') as stream:head=stream.read(24)
    return struct.unpack('>II',head[16:24])

def doc_layout(width,height,boxes,focus=False):
    """Frame height and zoom for a capture. Text captured narrow fills the width so lines are not cut;
    a marked zone of an image or of a wide capture gets a closer view."""
    fit=(FRAME-2*PAD)/width
    if not boxes:
        end=min(fit,(640-2*PAD)/height);return {'height':max(300,round(height*end+2*PAD)),'k0':round(end*.94,4),'k1':round(end,4)}
    span=max(b['x']+b['w'] for b in boxes)-min(b['x'] for b in boxes)
    line=sorted(b['h'] for b in boxes)[len(boxes)//2]
    end=fit
    if focus:end=min(max(fit,.62*FRAME/span),fit*2.4)
    elif line*fit<34:end=max(fit,min(40/line,(FRAME-2*PAD)/span,fit*2.4))
    return {'height':min(640,max(300,round(height*end+2*PAD))),'k0':round(end*(.91 if end==fit else .7),4),'k1':round(end,4)}

def background(path):
    """Page colour behind the capture, so a dark source does not get a white frame."""
    from PIL import Image
    with Image.open(path) as image:return '#%02x%02x%02x'%image.convert('RGB').getpixel((2,2))

def timeline(brief,output):
    """Scene starts and caption pages from the measured speech chunks, same clock as the narration file."""
    cursor=0.0;pages=[];starts=[]
    for index,scene in enumerate(brief['scenes']):
        starts.append(round(cursor,3))
        for part,text in enumerate(scene['chunks']):
            wav=output/f'voice-{index:02}-{part:02}.wav';total=wav_seconds(wav)
            pages+=caption_pages(word_times(text,cursor,speech_spans(wav),total));cursor+=total+PAUSE
    return starts,pages,cursor

def build_props(brief,output,public,prefix,accent):
    starts,pages,spoken=timeline(brief,output)
    end=wav_seconds(output/'narration-mastered.wav');frames=math.ceil((end+TAIL)*30);scenes=[]
    for index,scene in enumerate(brief['scenes']):
        data=scene['visual_data'];stop=starts[index+1] if index+1<len(starts) else round(end,3)
        base={'start':starts[index],'end':stop,'title':scene['headline'],'center':True,'credit':data['credit']}
        if 'clip' in data:
            name=f'clip-{index}.mp4';shutil.copy(clip_file(data),public/name)
            rate=sidecar(data['asset']).get('clip_seconds',8)/max(1.0,stop-starts[index])
            scenes.append({**base,'kind':'clip','src':prefix+name,'aspect':FRAME/1000,'note':data['caption'],'playbackRate':round(min(1.3,max(.7,rate)),3)});continue
        source=Path(data['asset']);name=f'capture-{index}.png';shutil.copy(source,public/name);width,height=png_size(source)
        boxes=highlight_boxes(data) if 'highlight' in data else None
        if 'focus' in data:
            x,y,w,h=data['focus'];boxes=[{'x':x*width,'y':y*height,'w':w*width,'h':h*height}]
        label=data['caption'];item={**base,'kind':'doc','src':prefix+name,'imgW':width,'imgH':height,'pad':PAD,'bg':background(source),
              'label':label,'labelSize':64 if len(label)<=26 else 56 if len(label)<=44 else 50,**doc_layout(width,height,boxes,'focus' in data)}
        if boxes:item['targets']=boxes
        if data.get('quote'):item['quote']=data['quote']
        if index==0:item.update(zoomDelay=0,labelFrom=0)
        scenes.append(item)
    shutil.copy(brief['article_cover']['asset'],public/'cover.png')
    return {'dateLabel':brief['date_label'],'cover':prefix+'cover.png','speechEnd':round(end+.15,3),'duration':frames/30,'accent':accent,
            'audio':prefix+'narration.wav','outroAt':round(end,3),'articleHost':'datogedon.com','pages':pages,'scenes':scenes},frames

def produce(brief,output,remotion,accent):
    """Master the voice, render the composition without sound and mux the mastered narration."""
    from video_finish import master,VOICE_ENCODE_FILTER
    project=Path(remotion).expanduser().resolve();cli=project/'node_modules/.bin/remotion'
    if not cli.exists() or not (project/'src/shorts/NewsShortClips.tsx').is_file():raise RuntimeError('El proyecto de Remotion no tiene la composición de noticias con capturas')
    audio=master(output/'narration.wav',output/'narration-mastered.wav')
    folder=f"shorts/{brief['post_id']}";public=project/'public'/folder
    shutil.rmtree(public,ignore_errors=True);public.mkdir(parents=True)
    try:
        props,frames=build_props(brief,output,public,folder+'/',accent)
        shutil.copy(output/'narration-mastered.wav',public/'narration.wav')
        (output/'remotion-props.json').write_text(json.dumps(props,ensure_ascii=False,indent=1))
        node=shutil.which('node') or 'node';silent=output/'video-silent.mp4'
        run=subprocess.run([node,str(cli),'render','src/index.ts',COMPOSITION,str(silent),'--props='+str(output/'remotion-props.json'),'--codec=h264','--crf=21','--muted','--log=error'],cwd=project,capture_output=True,text=True,timeout=720)
        if run.returncode or not silent.is_file():raise RuntimeError('Remotion no pudo montar el video: '+(run.stderr or run.stdout)[-700:])
    finally:shutil.rmtree(public,ignore_errors=True)
    subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i','video-silent.mp4','-i','narration-mastered.wav','-map','0:v','-map','1:a','-c:v','copy',
                    '-af',VOICE_ENCODE_FILTER+',apad','-c:a','aac','-b:a','160k','-ar','48000','-shortest','-movflags','+faststart','video.mp4'],cwd=output,check=True,capture_output=True,timeout=120)
    silent.unlink()
    return {'audio':audio,'frames':frames,'duration':frames/30,'pages':props['pages'],
            'scenes':[{k:s.get(k) for k in ('kind','start','end','title')} for s in props['scenes']]}
