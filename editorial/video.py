"""Render an editorial vertical-video brief locally. Never uploads or posts to TikTok."""
import argparse,fcntl,hashlib,json,math,os,re,signal,subprocess,sys,wave
from pathlib import Path

def validate_duration(seconds):
    if not math.isfinite(seconds) or not 0<seconds<=150:
        raise ValueError('Video duration must be positive, finite and at most 150 seconds')
    return seconds

def validate_caption(brief):
    prose=re.split(r'https?://|(?<!\w)#\w|\b(?:Fuentes?|Art[ií]culo|Nota completa)\s*:',brief.get('caption',''),maxsplit=1,flags=re.I)[0].strip()
    # The question closes the text; after it only the voice notice or a credits label that leads into the link ("Outlet ·") may follow.
    question=re.search(r'¿([^¿?]+)\?(?=\s*$|(?:\s+Voz sintética\.?)?(?:\s*\n[^\n¿?]{0,80}[·:|—–-])?\s*$)',prose)
    if not question or len(question[1].split())<3 or re.fullmatch(r'(?:y tú[, ]*)?(?:qué (?:opinas|piensas|te parece)(?: de (?:esto|eso|la noticia|este tema))?|(?:tú )?lo usarías)',question[1].strip(),re.I):
        raise ValueError('El caption debe terminar con una pregunta específica antes de fuentes, URL y hashtags')
    spoken=' '.join(c for scene in brief['scenes'] for c in scene['chunks'])
    if question[1].casefold() in spoken.casefold():
        raise ValueError('La pregunta del caption debe quedar fuera de la narración')

def design_strings(design):
    from video_mix import strings
    return list(strings(design)) if design else []

def validate(brief,news=False):
    if brief.get('editorial_policy_version',0)>=2 and brief.get('series_title')=='Experiencias con IA':
        from editorial_policy import case_problems
        narration=' '.join(c for s in brief.get('scenes',[]) for c in s.get('chunks',[]))
        problems=case_problems(brief.get('editorial',{}).get('case'),narration)
        if problems:raise ValueError('; '.join(problems))
    if not isinstance(brief.get('post_id'),int) or brief['post_id']<1:raise ValueError('post_id required')
    if brief.get('account')!='@datogedon':raise ValueError('Unexpected target account')
    if not 3<=len(brief.get('scenes',[]))<=8:raise ValueError('Use 3–8 scenes')
    if not brief.get('sources'):raise ValueError('Cited sources required')
    mixed=brief.get('script_version',1)>=5
    if brief.get('script_version',1)>=2:
        hook=brief['scenes'][0]
        if len(hook.get('chunks',[]))!=1 or len(re.findall(r'\w+',hook['chunks'][0]))>22:raise ValueError('The opening must be one useful sentence of at most 22 words')
        if not mixed and hook.get('visual') not in ['comparison','flow','metric','evidence']:raise ValueError('The opening must show the change, mechanism or sourced result')
    if brief.get('script_version',1)>=3:
        angle=brief.get('editorial',{})
        if any(not isinstance(angle.get(k),str) or not angle[k].strip() for k in ['angle','promise','payoff','source_url']):raise ValueError('Document the hook promise, payoff and source')
        if angle['source_url'] not in brief['sources']:raise ValueError('Hook source must be cited')
        if not mixed and not any(s.get('visual')=='evidence' for s in brief['scenes']):raise ValueError('A concrete sourced visual or clearly labeled example is required')
    for key in ['topic_label','date_label','source_label']:
        if not isinstance(brief.get(key),str) or not 1<=len(brief[key])<=70:raise ValueError('Editorial labels required')
    if mixed:
        from video_mix import validate_mixed
        validate_mixed(brief)
    for scene in brief['scenes']:
        for chunk in scene['chunks']:
            if not isinstance(chunk,str) or not chunk.strip() or len(chunk)>155:raise ValueError('Short caption chunks required')
        if mixed:continue
        if scene.get('visual') not in ['parallel','comparison','metric','context','question','flow','evidence']:raise ValueError('Unsupported visual')
        if not scene.get('headline') or len(scene['headline'])>100:raise ValueError('Short headline required')
        if not scene.get('chunks'):raise ValueError('Narration missing')
        data=scene.get('visual_data',{})
        required={'parallel':['label','note'],'comparison':['rows'],'metric':['value','detail','scope','note'],'context':['title','labels'],'question':['line1','line2','comparison','note'],'flow':['from','to','condition','check'],'evidence':['asset','sha256','source_url','credit','kind','caption']}[scene['visual']]
        if any(key not in data for key in required):raise ValueError('Visual data missing; never reuse unrelated numbers')
        if scene['visual']=='comparison' and len(data['rows'])!=2:raise ValueError('Comparison requires two rows')
        if scene['visual']=='context' and not 1<=len(data['labels'])<=3:raise ValueError('Use at most three contextual labels')
        if scene['visual']=='evidence':
            from video_evidence import asset
            asset(data,brief)
            if data['kind'] not in ['screenshot','source_image','example'] or not isinstance(data['caption'],str) or not 1<=len(data['caption'])<=60:raise ValueError('Describe the sourced image or labeled example')
        if scene['visual']=='flow' and (any(not isinstance(data[k],list) or not 1<=len(data[k])<=2 or any(not isinstance(s,str) or len(s)>26 for s in data[k]) for k in ['from','to']) or len(data['condition'])>40 or len(data['check'])>44):raise ValueError('Flow labels overflow safe areas')
    if 4<=brief.get('script_version',1)<5:
        from video_clips import validate_clips
        validate_clips(brief)
    words=sum(len(re.findall(r'\w+',c)) for scene in brief['scenes'] for c in scene['chunks'])
    if not 40<=words<=300:raise ValueError('Use a focused 40–300 word script')
    if brief.get('script_version',1)>=3 and words>150:raise ValueError('Shorts should explain one idea, not compress the full article')
    if brief.get('script_version',1)>=3 and words<60:raise ValueError('El guion es demasiado corto para contar la noticia: presenta al protagonista, explica por qué importa y cierra con el estado actual')
    public_text=' '.join([*(c for scene in brief['scenes'] for c in scene['chunks']),*(scene['headline'] for scene in brief['scenes']),*(str((scene.get('visual_data') or {}).get(k,'')) for scene in brief['scenes'] for k in ['credit','caption']),*(t for scene in brief['scenes'] for t in design_strings(scene.get('design'))),brief.get('cover_title','')])
    if re.search(r'/Users/|/home/|(?:ghp_|sk-proj-|github_pat_)[A-Za-z0-9_-]{20,}',public_text):raise ValueError('Possible private data in video')
    if news or brief.get('series_title')=='Noticias de tecnología' or brief.get('experiment',{}).get('format')=='news':
        hook=brief.get('audience_hook','')
        if not isinstance(hook,str) or not re.fullmatch(r'Esto le interesa a [^_\W][^_\n]* porque ahora [^_\W][^_\n]*',hook.strip()) or '___' in hook:
            raise ValueError('Falta un audience_hook concreto')
    validate_caption(brief)
    return brief

def timestamp(seconds,ass=False):
    units=round(seconds*(100 if ass else 1000));scale=100 if ass else 1000
    whole,fraction=divmod(units,scale);hours,remainder=divmod(whole,3600);minutes,secs=divmod(remainder,60)
    return f'{hours}:{minutes:02}:{secs:02}.{fraction:02}' if ass else f'{hours:02}:{minutes:02}:{secs:02},{fraction:03}'

def fit_headline(text,measure):
    for size in range(78,53,-2):
        lines=[]
        for word in text.split():
            if lines and measure(lines[-1]+' '+word,size)<=790:lines[-1]+=' '+word
            else:lines.append(word)
        if len(lines)<=3 and all(measure(line,size)<=790 for line in lines):return size,lines
    raise ValueError('Headline cannot fit the video safe area')

def card(scene,index,total,brief,path):
    from PIL import Image,ImageDraw,ImageFont
    im=Image.new('RGB',(1080,1920),'#111111');d=ImageDraw.Draw(im)
    d.polygon([(730,0),(1080,0),(1080,1920),(940,1920)],fill='#191919')
    regular='/System/Library/Fonts/Supplemental/Arial.ttf';bold='/System/Library/Fonts/Supplemental/Arial Bold.ttf'
    font=lambda size,b=False:ImageFont.truetype(bold if b else regular,size)
    from topic_colors import topic_color
    white='#fafafa';orange=topic_color(brief);muted='#bdbdbd';panel='#242424';stroke='#505050'
    def centered(text,y,size=40,color=white,b=False):
        f=font(size,b);w=d.textlength(text,font=f)
        while w>740 and size>22:size-=2;f=font(size,b);w=d.textlength(text,font=f)
        if w>740:raise ValueError('Graphic label overflows safe area')
        d.text(((960-w)/2,y),text,font=f,fill=color)
    d.text((90,145),brief['topic_label'],font=font(26,True),fill=muted)
    d.text((90,190),brief['date_label'],font=font(24),fill=muted)
    if brief.get('series_title')=='Noticias de tecnología':
        d.text((90,96),'DATOGEDON',font=font(24,True),fill=muted)
    title=(brief.get('cover_title') or scene['headline']) if index==0 else scene['headline']
    size,lines=fit_headline(title,lambda text,size:d.textlength(text,font=font(size,True)))
    for n,line in enumerate(lines):
        d.text((86,260+n*94),line,font=font(size,True),fill=orange)
    d.rounded_rectangle((90,620,880,1070),radius=30,fill=panel,outline=stroke,width=2)
    visual=scene['visual'];data=scene['visual_data']
    if visual=='parallel':
        d.text((130,665),data['label'],font=font(28,True),fill=white)
        for row in range(2):
            y=755+row*102
            for col in range(4):
                x=135+col*178;d.rounded_rectangle((x,y,x+145,y+65),radius=12,fill=orange if row==0 else '#dddddd')
        d.text((130,990),data['note'],font=font(24),fill=muted)
    elif visual=='comparison':
        for n,(label,main,detail,color) in enumerate([(row['label'],row['main'],row['detail'],white) for i,row in enumerate(data['rows'])]):
            y=650+n*195;d.text((130,y),label,font=font(25,True),fill=color);d.text((130,y+38),main,font=font(63,True),fill=color);d.text((130,y+112),detail,font=font(26),fill=muted)
    elif visual=='metric':
        centered(data['value'],680,124,orange,True);centered(data['detail'],842,34);centered(data['scope'],929,27,muted,True)
        centered(data['note'],1002,25,muted)
    elif visual=='context':
        centered(data['title'],673,48,white,True)
        for n,label in enumerate(data['labels']):
            y=765+n*87;d.rounded_rectangle((135,y,835,y+65),radius=12,fill='#303030');centered(label,y+13,31)
    elif visual=='evidence':
        from PIL import ImageOps
        from video_evidence import asset
        with Image.open(asset(data,brief)) as source:
            tile=ImageOps.contain(source.convert('RGB'),(750,315))
            im.paste(tile,(110+(750-tile.width)//2,655+(315-tile.height)//2))
        centered(('Ejemplo: ' if data['kind']=='example' else '')+data['caption'],982,25)
        centered(data['credit'],1030,22,muted)
    elif visual=='flow':
        centered(data['condition'],675,31,white,True)
        for x,key in [(130,'from'),(525,'to')]:
            d.rounded_rectangle((x,770,x+310,940),radius=18,fill='#303030',outline='#707070',width=2)
            for n,label in enumerate(data[key]):
                size=30
                while d.textlength(label,font=font(size,True))>280 and size>20:size-=1
                d.text((x+(310-d.textlength(label,font=font(size,True)))/2,805+n*54),label,font=font(size,True),fill=white)
        d.line((453,855,507,855),fill=white,width=5);d.polygon([(507,855),(491,844),(491,866)],fill=white)
        centered(data['check'],1000,27,muted)
    else:
        centered(data['line1'],690,43,white,True);centered(data['line2'],770,43,white,True);centered(data['comparison'],893,52,orange,True);centered(data['note'],994,27,muted)
    if visual!='evidence':d.text((90,1120),brief['source_label'],font=font(24),fill=muted)
    d.line((90,1175,880,1175),fill=stroke,width=3)
    width=790/total
    for n in range(total):d.rectangle((90+n*width,1173,90+(n+1)*width-9,1179),fill=white if n<=index else stroke)
    im.save(path)

def render(brief,output,tts_config,branding=None,remotion=None):
    from gemini_tts import GeminiSpeech
    from video_finish import branding_spec,brand_card,intro_timeline,outro_timeline,news_ident,list_placement_audio,master,verify_mastering,verify_frames
    from extended_catalog import outro_target
    branding=branding_spec(branding)
    branding.setdefault('mode','news' if brief.get('series_title')=='Noticias de tecnología' else 'experience')
    validate(brief,news=branding['mode']=='news');output.mkdir(parents=True,exist_ok=True)
    if brief.get('article_cover_source'):
        from video_evidence import cache_cover,EVIDENCE_ROOT
        brief['article_cover']=cache_cover(brief['article_cover_source'],EVIDENCE_ROOT.parent,brief['post_id'])
    if brief.get('script_version',1)>=3 and not brief.get('article_cover'):raise ValueError('Published article cover required for the vertical cover')
    # Check every graphic before requesting any paid/free-quota speech chunks.
    mixed=brief.get('script_version',1)>=5
    if mixed and not remotion:raise RuntimeError('El corto con escenas generadas necesita el montador de Remotion')
    for i,scene in enumerate(brief['scenes']):
        if not mixed:card(scene,i,len(brief['scenes']),brief,output/f'scene-{i:02}.png')
    voice=GeminiSpeech(tts_config);chunks=[];cursor=0;sample_rate=None;audio_parts=[];scenes=[]
    if branding['enabled']:
        if branding['mode']!='news':brand_card(branding,brief,output/'intro.png')
        brand_card(branding,brief,output/'outro.png',True)
    for scene_index,scene in enumerate(brief['scenes']):
        image=output/f'scene-{scene_index:02}.png'
        start=cursor
        for chunk_index,text in enumerate(scene['chunks']):
            wav=output/f'voice-{scene_index:02}-{chunk_index:02}.wav'
            voice.synthesize(text,wav)
            with wave.open(str(wav),'rb') as stream:
                if stream.getsampwidth()!=2 or stream.getnchannels()!=1:raise ValueError('Expected mono PCM16 speech')
                if sample_rate is not None and stream.getframerate()!=sample_rate:raise ValueError('Inconsistent voice sample rate')
                sample_rate=stream.getframerate();samples=stream.readframes(stream.getnframes());duration=stream.getnframes()/sample_rate
            pause=.12;audio_parts.append(samples+b'\0\0'*round(pause*sample_rate))
            chunks.append({'start':cursor,'end':cursor+duration,'text':text});cursor+=duration+pause
        scenes.append({'file':image.name,'duration':cursor-start,'kind':'hook' if scene_index==0 else 'body'})
    validate_duration(cursor)
    with wave.open(str(output/'narration.wav'),'wb') as out:
        out.setnchannels(1);out.setsampwidth(2);out.setframerate(sample_rate);out.writeframes(b''.join(audio_parts))
    (output/'tts-usage.json').write_text(json.dumps(voice.report(),ensure_ascii=False,indent=2))
    from topic_colors import topic_color
    clips=None;fallback=None
    if brief.get('script_version',1)>=4 and remotion:
        # Real captures on screen. Any failure keeps the article's video: the same scenes render as cards.
        try:
            from video_clips import produce
            clips=produce(brief,output,remotion,topic_color(brief))
        except Exception as error:
            if mixed:raise
            fallback={'error':type(error).__name__,'message':str(error)[-700:]};print('Clips renderer failed, using cards: '+fallback['message'],file=sys.stderr)
    if clips:
        audio_report=clips['audio'];audio_report['news_ident']=ident={'enabled':False};audio_report['list_placements']=placements={'enabled':False,'events':[]}
        display_captions=[{'text':' '.join(w['text'] for w in page['words']),'start':page['start'],'end':page['end']} for page in clips['pages']]
        CAPTION_STYLE={'name':'clips-word-v1','max_words':6,'source':'measured TTS chunks and detected pauses'}
        (output/'captions-display.json').write_text(json.dumps({'source':CAPTION_STYLE['source'],'style':CAPTION_STYLE,'captions':display_captions},ensure_ascii=False,indent=2))
        (output/'subtitles.srt').write_text('\n\n'.join(f"{i+1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}" for i,c in enumerate(display_captions))+'\n')
        scenes=clips['scenes'];expected_frames=clips['frames'];duration=clips['duration']
        motion={'name':'remotion-clips-v1','composition':'DatogedonNewsShortClips','fps':30,'music':False,'list_placements':placements,'fitted_to_upload_limit':clips['fitted_to_upload_limit']}
        from extended_catalog import outro_target
        target=outro_target(brief);branding={**branding,'outro':'article_card'}
    else:
        scenes=intro_timeline(scenes,branding)
        production,ident=news_ident(output/'narration.wav',output/'narration-production.wav',scenes[0]['duration'],branding['enabled'] and branding['mode']=='news')
        scenes=outro_timeline(scenes,branding)
        from video_motion import placement_cues
        visuals={f'scene-{i:02}.png':scene['visual'] for i,scene in enumerate(brief['scenes'])}
        visual_data={f'scene-{i:02}.png':scene['visual_data'] for i,scene in enumerate(brief['scenes'])}
        cues=placement_cues(scenes,visuals,visual_data)
        production,placements=list_placement_audio(production,output/'narration-list-placements.wav',cues)
        audio_report=master(production,output/'narration-mastered.wav');audio_report['news_ident']=ident;audio_report['list_placements']=placements
        from video_captions import cues as caption_cues,STYLE as CAPTION_STYLE
        display_captions=caption_cues(chunks)
        (output/'captions-display.json').write_text(json.dumps({'source':'measured TTS chunks; evenly spaced words','style':CAPTION_STYLE,'captions':display_captions},ensure_ascii=False,indent=2))
        srt='\n\n'.join(f"{i+1}\n{timestamp(c['start'])} --> {timestamp(c['end'])}\n{c['text']}" for i,c in enumerate(display_captions))+'\n'
        (output/'subtitles.srt').write_text(srt)
        header='[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\nWrapStyle: 0\n\n[V4+ Styles]\nFormat: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding\nStyle: Default,Arial,48,&H00FFFFFF,&H00FFFFFF,&HCC111111,&HCC111111,0,0,0,0,100,100,0,0,3,13,0,2,100,180,460,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n'
        events=[]
        target=outro_target(brief)
        if branding['enabled']:
            header=header.replace('\n\n[Events]','\nStyle: Outro,Arial,44,&H00FFFFFF,&H00FFFFFF,&HCC111111,&HCC111111,0,0,0,0,100,100,0,0,3,13,0,2,100,180,350,1\n\n[Events]')
        outro_start=next((s['start'] for s in scenes if s['kind']=='outro'),cursor)
        for c in chunks:
            text=c['text'].replace('\\','').replace('{','').replace('}','').replace('\n',' ')
            intervals=[(c['start'],c['end'],'Default')]
            if branding['enabled'] and c['end']>outro_start:intervals=[(c['start'],min(c['end'],outro_start),'Default'),(max(c['start'],outro_start),c['end'],'Outro')]
            for start,end,style in intervals:
                if end>start:events.append(f"Dialogue: 0,{timestamp(start,True)},{timestamp(end,True)},{style},,0,0,0,,{text}")
        (output/'captions.ass').write_text(header+'\n'.join(events)+'\n')
        from video_motion import encode
        motion=encode(output,scenes,visuals,visual_data,captions=display_captions);motion['list_placements']=placements
        expected_frames=sum(s['frame_count'] for s in scenes);duration=cursor
    if brief.get('article_cover'):
        from video_evidence import vertical_cover
        vertical_cover(brief,output/'cover.jpg')
    else:subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-ss','1','-i','video.mp4','-frames:v','1','cover.jpg'],cwd=output,check=True,timeout=30)
    encoded_video=verify_frames(output/'video.mp4',expected_frames)
    audio_report=verify_mastering(audio_report,output/'video.mp4');(output/'audio-mastering.json').write_text(json.dumps(audio_report,indent=2))
    (output/'caption.txt').write_text(brief['caption']+'\n')
    digest=hashlib.sha256((output/'video.mp4').read_bytes()).hexdigest()
    manifest={'post_id':brief['post_id'],'account':brief['account'],'duration_seconds':round(duration,2),'dimensions':[1080,1920],'fps':30,'voice_provider':'gemini','voice_model':voice.model,'voice_name':voice.voice,'synthetic_voice':True,'sources':brief['sources'],'article_url':brief['article_url'],'status':'ready_for_review','published':False,'sha256':digest,'caption_chunks':len(chunks),'music':None,'palette':{'name':'datogedon-topic-v1','surfaces':'grayscale','accent':topic_color(brief),'accent_usage':'headlines_and_key_data'},'motion':motion,'branding':branding,'timeline':scenes,'encoded_video':encoded_video,'audio_mastering':{'integrated_lufs':audio_report['encoded_aac']['input_i'],'true_peak_dbtp':audio_report['encoded_aac']['input_tp'],'two_pass':True}}
    manifest['branding'].update(narration_continues=not clips,news_ident=ident)
    manifest['extended_video']=target
    manifest['captions_style']=CAPTION_STYLE
    manifest['renderer']={'name':'remotion-clips' if clips else 'cards','script_version':brief.get('script_version',1),'fallback':fallback}
    manifest['editorial']=brief.get('editorial');manifest['experiment']=brief.get('experiment')
    manifest['visual_assets']=[s['visual_data'] for s in brief['scenes'] if s.get('visual_data') and (mixed or s.get('visual')=='evidence')]
    if mixed:manifest['generated_scenes']=[{'headline':s['headline'],'kind':s['design']['kind'],'capture_dropped':s.get('capture_dropped',{}).get('reason')} for s in brief['scenes'] if not s.get('visual_data')]
    manifest['cover']={'kind':'vertical_article_cover' if brief.get('article_cover') else 'video_frame','asset':brief.get('article_cover')}
    (output/'tts-usage.json').write_text(json.dumps(voice.report(),ensure_ascii=False,indent=2))
    (output/'manifest.json').write_text(json.dumps(manifest,ensure_ascii=False,indent=2));print(json.dumps(manifest,ensure_ascii=False));return manifest

def store_job(path,key,job):
    from runtime import read,write
    with path.with_name('queue-state.lock').open('a+') as lock:
        fcntl.flock(lock,fcntl.LOCK_EX)
        latest=read(path,{'jobs':{}});latest['jobs'][key]=job;write(path,latest)

def enqueue(root,post,config):
    from runtime import read,write,now
    if post['status']!='publish':raise ValueError('Video drafts require a published article')
    state=Path(config['state_dir']).expanduser();state.mkdir(parents=True,exist_ok=True)
    queue_path=state/'queue.json';queue=read(queue_path,{'jobs':{}});key=str(post['id'])
    previous=queue['jobs'].get(key,{})
    if key in read(state/'distribution/outbox.json',{'jobs':{}})['jobs']:
        return previous
    if previous.get('published') or any(p.get('status') in ['published','scheduled','publishing','shared_pending_permalink','under_review'] for p in previous.get('platforms',{}).values()):
        return previous
    brief_path=root/'private'/f"video-brief-{post['id']}.json"
    output=Path(config['output_dir']).expanduser()/f"{post['id']}-{re.sub('[^a-zA-Z0-9_-]','-',post.get('slug','article'))}"
    if not brief_path.exists():
        queue['jobs'][key]={'post_id':post['id'],'status':'needs_brief','article_url':post['link'],'updated_at':now().isoformat()};store_job(queue_path,key,queue['jobs'][key]);return queue['jobs'][key]
    try:
        mode=read(root/'private/cycle-context.json',{}).get('mode')
        brief=validate(read(brief_path),news=mode=='news');digest=hashlib.sha256(brief_path.read_bytes()).hexdigest()
        if brief['post_id']!=post['id'] or brief.get('article_url')!=post['link']:raise ValueError('Brief belongs to a different article')
    except (ValueError,TypeError,KeyError) as error:
        queue['jobs'][key]={'post_id':post['id'],'status':'failed','error':'InvalidBrief','error_message':str(error)[:300],'updated_at':now().isoformat(),'published':False};store_job(queue_path,key,queue['jobs'][key]);return queue['jobs'][key]
    from video_finish import branding_spec
    from extended_catalog import related_guide
    brief['extended_video']=related_guide(state,brief)
    if post.get('_video_cover_source'):brief['article_cover_source']=post['_video_cover_source']
    if brief['extended_video'] and brief['extended_video']['url'] not in brief['caption']:
        brief['caption']+='\n\nGuía completa: '+brief['extended_video']['url']
    try:
        branding=branding_spec(config.get('branding'))
        if branding['enabled']:
            mode=mode or 'news'
            branding['mode']=mode
            branding['intro_title']=branding.get('series_titles',{}).get(mode,branding.get('intro_title','Noticias de tecnología'))
            if mode=='experience' and brief.get('series_title')=='Guías de desarrollo':branding['intro_title']='Guías de desarrollo'
    except (ValueError,OSError):
        queue['jobs'][key]={'post_id':post['id'],'status':'failed','error':'MissingBrandAsset','published':False};store_job(queue_path,key,queue['jobs'][key]);return queue['jobs'][key]
    remotion=config.get('remotion_dir') if brief.get('script_version',1)>=4 else None
    spec={'brief':digest,'tts':config['tts'],'branding':branding,'extended_video':brief['extended_video'],'article_cover_source':brief.get('article_cover_source'),'renderer_version':11}
    if remotion:spec['clips']={'project':remotion,'version':1}
    spec_digest=hashlib.sha256(json.dumps(spec,sort_keys=True).encode()).hexdigest()
    previous=queue['jobs'].get(key,{})
    if previous.get('status')=='ready_for_review' and previous.get('render_spec_sha256')==spec_digest and (output/'video.mp4').is_file() and hashlib.sha256((output/'video.mp4').read_bytes()).hexdigest()==previous.get('video_sha256'):return previous
    job={'post_id':post['id'],'article_url':post['link'],'status':'rendering','brief_sha256':digest,'render_spec_sha256':spec_digest,'updated_at':now().isoformat(),'output':str(output),'published':False}
    store_job(queue_path,key,job)
    tts_config_path=state/'voice-config.json';write(tts_config_path,config['tts'])
    branding_config_path=state/'branding-config.json';write(branding_config_path,branding)
    render_brief=state/f'render-brief-{key}.json';write(render_brief,brief)
    process=None
    try:
        with (state/f"render-{key}.log").open('a') as log:
            os.chmod(log.name,0o600)
            process=subprocess.Popen([str(Path(config['python']).expanduser()),str(Path(__file__).resolve()),'--brief',str(render_brief),'--output',str(output),'--tts-config',str(tts_config_path),'--branding-config',str(branding_config_path),*(['--remotion-dir',str(Path(remotion).expanduser())] if remotion else [])],stdout=log,stderr=log,start_new_session=True)
            process.wait(timeout=1080 if remotion else 360)
        if process.returncode:raise RuntimeError('Local renderer failed')
        manifest=read(output/'manifest.json')
        if not manifest or manifest['post_id']!=post['id'] or manifest.get('published') is not False:raise RuntimeError('Render not verified')
        job.update(status='ready_for_review',duration_seconds=manifest['duration_seconds'],video_sha256=manifest['sha256'],finished_at=now().isoformat(),experiment=manifest.get('experiment'),renderer=manifest.get('renderer'))
    except Exception as error:
        if process and process.poll() is None:
            os.killpg(process.pid,signal.SIGTERM)
            try:process.wait(timeout=10)
            except subprocess.TimeoutExpired:os.killpg(process.pid,signal.SIGKILL);process.wait()
        job.update(status='failed',error=type(error).__name__,error_message=str(error),finished_at=now().isoformat())
    store_job(queue_path,key,job);return job

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--brief',type=Path,required=True);p.add_argument('--output',type=Path,required=True);p.add_argument('--tts-config',type=Path,required=True);p.add_argument('--branding-config',type=Path);p.add_argument('--remotion-dir',type=Path);a=p.parse_args()
    render(json.loads(a.brief.read_text()),a.output.resolve(),json.loads(a.tts_config.read_text()),json.loads(a.branding_config.read_text()) if a.branding_config else None,a.remotion_dir)
