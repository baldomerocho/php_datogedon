"""Synthetic editorial state tests; never read actual assistant records or credentials."""
import contextlib,io,json,sys,tempfile,unittest
from pathlib import Path
from datetime import datetime
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'editorial'))
from collector import clean,collect
from runtime import merge_sources,next_slots,quality,write,read,execute,notify,TZ

class Editorial(unittest.TestCase):
    def test_redacts_quoted_credentials_and_auth(self):
        for source in ['"token": "synthetic secret with spaces"',"'APIKEY': 'syntheticsecret'",'Authorization: Bearer syntheticsecret','Authorization: Basic c3ludGhldGlj', '-----BEGIN PRIVATE KEY-----\nsyntheticsecret\n-----END PRIVATE KEY-----']:
            result=clean(source);self.assertNotIn('syntheticsecret',result);self.assertNotIn('c3ludGhldGlj',result);self.assertNotIn('synthetic secret',result)
    def test_redacts_private_locations(self):
        self.assertNotIn('192.168.',clean('https://private.invalid/x /Users/example/project a@example.invalid 192.168.1.2'))
    def test_collector_omits_tools_and_internal_reasoning(self):
        with tempfile.TemporaryDirectory() as directory:
            home=Path(directory);folder=home/'.claude/projects/project';folder.mkdir(parents=True)
            rows=[{'type':'user','sessionId':'synthetic-session','timestamp':'2026-11-24T10:00:00Z','message':{'content':'Revisar el formato de fechas'}}, {'type':'assistant','timestamp':'2026-11-24T10:01:00Z','message':{'model':'synthetic-model','content':[{'type':'text','text':'Ajusté el formato; falta verificar.'},{'type':'thinking','thinking':'reasoning-not-for-export'},{'type':'tool_use','name':'Read','input':{'value':'tool-payload-not-for-export'}}]}}]
            (folder/'session.jsonl').write_text('\n'.join(json.dumps(x) for x in rows))
            result=collect(home);body=json.dumps(result)
            self.assertNotIn('reasoning-not-for-export',body);self.assertNotIn('tool-payload-not-for-export',body)
            self.assertEqual(result['sessions'][0]['model_evidence'][0]['model_id'],'synthetic-model')
    def session(self,last,text):return {'key':'same','last_event':last,'assistant_text':[text],'user_text_candidates':['specification']}
    def test_newer_local_evidence_wins_over_verbose_archive(self):
        local=self.session('2026-11-24T10:00:00Z','new');old=self.session('2026-10-01T10:00:00Z','old '*200)
        item=merge_sources([local],[('retired-server',[old])])[0]
        self.assertEqual(item['assistant_text'],['new']);self.assertFalse(item['archived_only']);self.assertFalse(item['source_freshness']['retired-server'])
    def test_archived_source_is_not_fresh(self):
        self.assertTrue(merge_sources([],[('retired-server',[self.session('2026-10-01','old')])])[0]['archived_only'])
    def test_calendar_preserves_slots_and_daily_limit(self):
        current=datetime(2026,11,24,13,tzinfo=TZ)
        posts=[{'status':s,'date':d} for s,d in [('publish','2026-11-24T09:00:00'),('future','2026-11-24T16:00:00'),('future','2026-11-25T08:00:00'),('future','2026-11-25T16:00:00')]]
        original=json.dumps(posts);self.assertEqual(next_slots(posts,current),['2026-11-26 08:00:00','2026-11-26 16:00:00']);self.assertEqual(json.dumps(posts),original)
    def test_calendar_margin_and_normal_cadence(self):
        self.assertEqual(next_slots([],datetime(2026,11,24,15,45,tzinfo=TZ),False,1),['2026-11-25 08:00:00'])
        self.assertEqual(next_slots([],datetime(2026,11,24,15,45,tzinfo=TZ),True,1),['2026-11-25 08:00:00'])
    def test_incomplete_or_sensitive_story_fails_quality(self):
        post={'content':{'raw':'<p>/Users/example/private</p>'},'featured_media':0,'categories':[],'excerpt':{}}
        result=quality(post,{})
        self.assertTrue(result['problems']);self.assertIn('posible dato privado',result['problems'])
    def test_complete_story_passes(self):
        post={'content':{'raw':'<p>'+('experiencia '*450)+'</p>'},'featured_media':1,'categories':[1],'excerpt':{'raw':'Resumen'}}
        media={1:{'mime_type':'image/webp','alt_text':'Diagrama de decisiones','media_details':{'width':1200,'height':630,'filesize':22000}}}
        self.assertEqual(quality(post,media)['problems'],[])
    def test_atomic_private_state(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'state.json';write(path,{'status':'verified'});self.assertEqual(read(path),{'status':'verified'});self.assertEqual(path.stat().st_mode&0o777,0o600)
    def test_before_13_does_not_collect_or_run_agent(self):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{})
            with patch('runtime.now',return_value=datetime(2026,11,24,7,tzinfo=TZ)),patch('runtime.collect') as collector:
                self.assertEqual(execute(root,args),0);collector.assert_not_called()
            self.assertEqual(read(root/'private/last-wakeup.json')['stage'],'not_due')

    def test_completed_day_does_not_recollect_or_spawn_writer(self):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{});write(root/'private/last-success.json',{'date':'2026-11-24','post_ids':[1,2]})
            with patch('runtime.now',return_value=datetime(2026,11,24,14,tzinfo=TZ)),patch('runtime.collect') as collector,patch('runtime.subprocess.Popen') as writer,contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(execute(root,args),0);collector.assert_not_called();writer.assert_not_called()
            self.assertEqual(read(root/'private/last-wakeup.json')['stage'],'already_completed')

    def run_writer_case(self,wrong_slot):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False,credentials=Path('unused'))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{'archived_sources':[]});write(root/'queue.json',{'posts':[]});(root/'DAILY-TASK.txt').write_text('Use {{CHECK_POST}}. Preserve privacy.')
            item={'key':'synthetic','first_event':'2026-11-24','last_event':'2026-11-24','project_key':'synthetic','source_digest':'synthetic','assistant_text':[],'user_text_candidates':[]}
            snapshots=[{'posts':[],'issues':[],'next_slots':['2026-11-25 08:00:00']},{'posts':[{'id':22,'status':'future','date':'2026-11-26T08:00:00' if wrong_slot else '2026-11-25T08:00:00'}],'issues':[]}]
            class FakeWP:
                def __init__(self,*a):pass
                def get(self,*a):return [],1
            class Writer:
                returncode=0
                def communicate(self,prompt,timeout):
                    self.prompt=prompt
            with patch('runtime.now',return_value=datetime(2026,11,24,14,tzinfo=TZ)),patch('runtime.collect',return_value={'sessions':[item]}),patch('runtime.WordPress',FakeWP),patch('runtime.reconcile',side_effect=snapshots),patch('runtime.shutil.which',return_value='/synthetic/codex'),patch('runtime.subprocess.Popen',return_value=Writer()) as process,patch('runtime.notify') as alert,contextlib.redirect_stdout(io.StringIO()):
                result=execute(root,args)
                self.assertIn('permissions.datogedon-editorial.extends=":workspace"',process.call_args.args[0])
                self.assertEqual(result,1 if wrong_slot else 0)
                if wrong_slot:
                    alert.assert_called_once();self.assertIsNone(read(root/'private/last-success.json'));self.assertEqual(read(root/'daily-status.json')['stage'],'failed')
                else:
                    alert.assert_not_called();self.assertEqual(read(root/'private/last-success.json')['post_ids'],[22]);self.assertEqual(read(root/'daily-status.json')['stage'],'verified')
    def test_writer_success_requires_verified_remote_slot(self):self.run_writer_case(False)
    def test_exit_zero_with_wrong_slot_is_not_success(self):self.run_writer_case(True)

    def test_alerts_are_once_per_type_per_day(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            with patch('runtime.now',return_value=datetime(2026,11,24,14,tzinfo=TZ)),patch('runtime.subprocess.run',return_value=SimpleNamespace(returncode=0)) as popup:
                notify(root,'health_failed','Synthetic health alert');notify(root,'run_failed','Synthetic run alert');notify(root,'health_failed','Synthetic health alert')
                self.assertEqual(popup.call_count,2)
    def test_normal_mode_grandfathers_existing_two_post_days(self):
        posts=[{'status':'future','date':'2026-11-25T08:00:00'},{'status':'future','date':'2026-11-25T16:00:00'}]
        self.assertEqual(next_slots(posts,datetime(2026,11,24,14,tzinfo=TZ),False,1),['2026-11-26 08:00:00'])


class AfternoonGuides(unittest.TestCase):
    def test_collection_only_never_uses_reserved_guide_or_starts_writer(self):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=True)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{'afternoon_guides':{'enabled':True}})
            write(root/'private/cycle-context.json',{'mode':'experience','key':'2026-11-30:experience:1300'})
            item={'key':'synthetic','first_event':'2026-11-30','last_event':'2026-11-30','project_key':'synthetic','source_digest':'synthetic'}
            with patch('runtime.now',return_value=datetime(2026,11,30,13,tzinfo=TZ)),patch('afternoon.select') as select,patch('runtime.collect',return_value={'sessions':[item]}),patch('runtime.subprocess.Popen') as writer:
                self.assertEqual(execute(root,args),0);select.assert_not_called();writer.assert_not_called()

    def test_reserved_guide_uses_web_without_private_collection_and_verifies_result(self):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False,credentials=Path('unused'))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);cycle={'mode':'experience','key':'2026-11-30:experience:1300','slot':'2026-11-30T13:00:00-06:00'}
            item={'cycle_key':cycle['key'],'slot':cycle['slot'],'editorial_id':'guide-result','title':'Verify the result','materials':['diagram'],'source_candidates':['https://docs.example.invalid/']}
            write(root/'private/cycle-context.json',cycle);write(root/'private/afternoon-plan.json',{'items':[item]})
            write(root/'editorial-config.json',{'afternoon_guides':{'enabled':True}});write(root/'queue.json',{'posts':[]})
            post={'id':22,'status':'publish','date':'2026-11-30T13:05:00','featured_media':1,'categories':[1],'excerpt':{'raw':'Resumen'},'content':{'raw':'<p>'+('guía '*750)+'</p><img src="https://example.invalid/diagram.webp" alt="Flujo">'}}
            media={'mime_type':'image/webp','alt_text':'Portada','media_details':{'width':1200,'height':630,'filesize':22000}}
            snapshots=[{'posts':[],'issues':[]},{'posts':[{'id':22,'status':'publish','date':post['date']}],'issues':[]}]
            class FakeWP:
                def __init__(self,*a):pass
                def get(self,path):return (post if path.startswith('posts/') else media if path.startswith('media/') else []),1
            class Writer:
                returncode=0
                def communicate(self,prompt,timeout):
                    assert 'guide-context.json' in prompt
                    write(root/'queue.json',{'posts':[{'post_id':22,'editorial_id':item['editorial_id'],'cycle_key':cycle['key'],'content_type':'guide','status':'published'}]})
            with patch('runtime.now',return_value=datetime(2026,11,30,13,tzinfo=TZ)),patch('runtime.collect') as collector,patch('runtime.WordPress',FakeWP),patch('runtime.reconcile',side_effect=snapshots),patch('runtime.shutil.which',return_value='/synthetic/codex'),patch('runtime.subprocess.Popen',return_value=Writer()) as writer,patch('internal_links.catalog',return_value=[]),patch('internal_links.audit',return_value={'problems':[]}),contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(execute(root,args),0)
                collector.assert_not_called();self.assertIn('--search',writer.call_args.args[0])
                self.assertEqual(read(root/'private/cycle-success'/f"{cycle['key']}.json")['post_ids'],[22])

    def test_exact_slot_only_and_no_duplicate_publication(self):
        from afternoon import select
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);cycle={'mode':'experience','key':'2026-11-30:experience:1300','slot':'2026-11-30T13:00:00-06:00'}
            item={'cycle_key':cycle['key'],'slot':cycle['slot'],'editorial_id':'guide-result','title':'Check the result','materials':['diagram'],'source_candidates':['https://docs.example.invalid/']}
            write(root/'private/afternoon-plan.json',{'items':[item]});write(root/'queue.json',{'posts':[]})
            config={'afternoon_guides':{'enabled':True}}
            self.assertEqual(select(root,cycle,config),item)
            self.assertIsNone(select(root,dict(cycle,key='2026-11-30:experience:1500'),config))
            self.assertIsNone(select(root,dict(cycle,mode='news'),config))
            self.assertIsNone(select(root,cycle,{}))
            write(root/'queue.json',{'posts':[{'editorial_id':item['editorial_id'],'status':'draft'}]})
            self.assertEqual(select(root,cycle,config),item)
            write(root/'queue.json',{'posts':[{'editorial_id':item['editorial_id'],'status':'published'}]})
            with self.assertRaises(ValueError):select(root,cycle,config)
            write(root/'queue.json',{'posts':[]});write(root/'private/afternoon-plan.json',{'items':[item,item]})
            with self.assertRaises(ValueError):select(root,cycle,config)
            write(root/'private/afternoon-plan.json',{'items':[dict(item,slot='2026-12-01T13:00:00-06:00')]})
            with self.assertRaises(ValueError):select(root,cycle,config)

    def test_guide_requires_interior_image_separate_from_cover(self):
        post={'content':{'raw':'<p>'+('guía '*750)+'</p>'},'featured_media':1,'categories':[1],'excerpt':{'raw':'Resumen'}}
        media={1:{'mime_type':'image/webp','alt_text':'Portada','media_details':{'width':1200,'height':630,'filesize':22000}}}
        self.assertIn('guía sin imagen didáctica interior',quality(post,media,'guide')['problems'])
        post['content']['raw']+='<figure><img src="https://example.invalid/diagram.webp" alt="Estados de una tarea"></figure>'
        self.assertEqual(quality(post,media,'guide')['problems'],[])
        self.assertEqual(quality(post,media,'experience')['problems'],[])
        post['content']['raw']='<p>'+('caso '*1300)+'</p>'
        self.assertIn('extensión fuera de rango editorial',quality(post,media,'experience')['problems'])

class AnimatedCaptionTiming(unittest.TestCase):
    def test_six_word_phrases_preserve_all_words_and_chunk_boundaries(self):
        from video_captions import cues,active_word
        text='Uno dos tres cuatro cinco seis siete ocho nueve diez'
        result=cues([{'start':2,'end':7,'text':text}])
        self.assertEqual(' '.join(c['text'] for c in result),text)
        self.assertEqual([len(c['text'].split()) for c in result],[6,4])
        self.assertEqual((result[0]['start'],result[-1]['end']),(2,7))
        self.assertEqual(result[0]['end'],result[1]['start'])
        self.assertEqual(active_word(result[0],2),0)
        self.assertEqual(active_word(result[0],4.9),5)
        self.assertIsNone(active_word(result[0],5))
    def test_active_word_has_high_contrast_even_over_light_footage(self):
        from video_captions import STYLE,TECHNOLOGY_COLORS,GOOGLE_COLORS,caption_color
        self.assertEqual(caption_color("¡Rust!"),TECHNOLOGY_COLORS["rust"])
        self.assertEqual(caption_color("normal"),STYLE["highlight"])
        def rgb(value):return [int(value[i:i+2],16) for i in (1,3,5)]
        def luminance(values):
            def linear(v):
                v=v/255;return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
            return sum(w*linear(v) for w,v in zip([.2126,.7152,.0722],values))
        surface=[v*(234/255)+255*(21/255) for v in rgb(STYLE['background'])]
        for color in [STYLE['highlight'],*TECHNOLOGY_COLORS.values(),*GOOGLE_COLORS]:
            with self.subTest(color=color):
                contrast=(luminance(rgb(color))+.05)/(luminance(surface)+.05)
                self.assertGreaterEqual(contrast,7)

class ListPlacementAudio(unittest.TestCase):
    def test_only_actual_list_items_create_frame_aligned_cues(self):
        from video_motion import placement_cues
        scenes=[{'file':'intro.png','kind':'intro','start':0,'video_duration':1},{'file':'list.png','kind':'body','start':1,'video_duration':2},{'file':'outro.png','kind':'outro','start':3,'video_duration':1}]
        cues=placement_cues(scenes,{'intro.png':'context','list.png':'context','outro.png':'context'},{'list.png':{'labels':['A','B']}})
        self.assertEqual(len(cues),2);self.assertEqual([c['start'] for c in cues],[1.2,1+14/30]);self.assertTrue(all(abs(c['start']*30-round(c['start']*30))<1e-8 for c in cues))
    def test_taps_preserve_duration_and_do_not_change_samples_outside_cue(self):
        import wave
        from array import array
        from video_finish import list_placement_audio
        with tempfile.TemporaryDirectory() as d:
            source=Path(d)/'voice.wav';target=Path(d)/'mix.wav';samples=array('h',[1000]*24000)
            with wave.open(str(source),'wb') as w:w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(samples.tobytes())
            _,report=list_placement_audio(source,target,[{'start':.2,'item':0}])
            with wave.open(str(target)) as w:self.assertEqual(w.getnframes(),24000);mixed=array('h');mixed.frombytes(w.readframes(w.getnframes()))
            changed=[i for i,(a,b) in enumerate(zip(samples,mixed)) if a!=b]
            self.assertTrue(changed);self.assertGreaterEqual(min(changed),4800);self.assertLess(max(changed),4800+round(.105*24000));self.assertFalse(report['adds_duration'])

class Cycles(unittest.TestCase):
    def test_news_quota_before_worker(self):
        from cycles import run
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            day='2026-12-15'
            write(root/'news/queue.json',{'posts':[{'post_id':1,'status':'published','date':day},{'post_id':2,'status':'draft','date':day}]})
            write(root/'private/cycles.json',{day+':news:0600':{'status':'failed'}})
            with patch('cycles.now',return_value=datetime(2026,12,15,9,tzinfo=TZ)),patch('cycles.execute') as worker:
                self.assertEqual(run(root,'news')['status'],'daily_limit')
                worker.assert_not_called()
            write(root/'editorial-config.json',{'news':{'daily_limit':0}})
            with patch('cycles.now',return_value=datetime(2026,12,16,9,tzinfo=TZ)):
                self.assertEqual(run(root,'news')['status'],'daily_limit')

    def test_news_period_limit(self):
        from cycles import run
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);day='2026-12-15'
            write(root/'editorial-config.json',{'news':{'daily_limit':6,'period_limit':3}})
            write(root/'news/queue.json',{'posts':[{'post_id':i,'status':'published','date':f'{day} 0{6+i}:10:00'} for i in range(3)]})
            with patch('cycles.now',return_value=datetime(2026,12,15,11,tzinfo=TZ)),patch('cycles.execute') as worker:
                result=run(root,'news')
                self.assertEqual((result['status'],result['scope'],result['period'],result['limit']),('daily_limit','period','am',3))
                worker.assert_not_called()
            # La tarde tiene su propio cupo: el límite de la mañana no la bloquea.
            (root/'wp-mcp-transport.py').write_text('')
            with patch('cycles.now',return_value=datetime(2026,12,15,15,tzinfo=TZ)),patch('cycles.execute',side_effect=RuntimeError('worker')) as worker:
                try:run(root,'news')
                except RuntimeError:pass
                worker.assert_called_once()
            # Un post del ciclo de las 12:00 publicado a las 13:05 cuenta solo en la mañana.
            from cycles import news_slots_used
            write(root/'news/queue.json',{'posts':[{'post_id':9,'status':'published','date':f'{day} 13:05:00','cycle_key':day+':news:1200'}]})
            write(root/'news/private/cycle-success'/(day+':news:1200.json'),{'post_ids':[9]})
            ledger={day+':news:1200':{'status':'completed'}}
            self.assertEqual([news_slots_used(root/'news',day,ledger,h) for h in ('am','pm',None)],[1,0,1])

    def test_search_title(self):
        from editorial_policy import title_problems
        self.assertFalse(title_problems('¿Tengo que dejar CocoaPods al actualizar a React Native 0.89?','Tengo que dejar CocoaPods'))
        self.assertFalse(title_problems('ADB '+'x'*61,'ADB'))
        for title in ('ADB '+'x'*62,'Hoy cambia ADB','ADB factura 3 millones'):
            self.assertTrue(title_problems(title,'ADB'))

    def test_news_topic_filter(self):
        from editorial_policy import desk_problems
        review={'coverage_lane':'tools','topic_kind':'release','affected_market':'Latinoamérica','impact_source':'https://example.invalid/availability','reader_impact':'Puedes instalar la versión en macOS.'}
        self.assertFalse(desk_problems(review))
        for kind in ('quarterly_results','forecast','sec','financial_merger'):
            self.assertTrue(desk_problems(dict(review,topic_kind=kind)))
        self.assertTrue(desk_problems(dict(review,topic_kind='outage',affected_market='Australia')))
        self.assertEqual(desk_problems(dict(review,affected_market='Global')),[])
        self.assertTrue(desk_problems(dict(review,topic_kind='outage',affected_market='Global',affected_product_scope='local')))
        self.assertEqual(desk_problems(dict(review,topic_kind='outage',affected_market='Global',affected_product_scope='international')),[])

    def test_independent_windows_and_no_missed_burst(self):
        from cycles import due
        current=datetime(2026,11,25,11,20,tzinfo=TZ)
        self.assertTrue(due(current,'news')['key'].endswith('news:1100'))
        self.assertIsNone(due(current,'experience'))
        self.assertTrue(due(datetime(2026,11,25,8,tzinfo=TZ),'news')['key'].endswith('0800'))
        self.assertIsNone(due(datetime(2026,11,25,5,59,tzinfo=TZ),'news'))
    def test_two_experience_windows_also_in_normal_mode(self):
        from cycles import due
        for hour in [13,14]:self.assertTrue(due(datetime(2026,11,25,hour,tzinfo=TZ),'experience')['key'].endswith(str(hour)+'00'))
        self.assertIsNone(due(datetime(2026,11,25,18,tzinfo=TZ),'experience',False))
    def test_hourly_news_boundaries_and_afternoon_gap(self):
        from cycles import due
        for hour in [6,7,8,9,10,11,12,15,16,17]:
            self.assertEqual(due(datetime(2026,12,4,hour,tzinfo=TZ),'news')['slot'][11:16],f'{hour:02}:00')
        self.assertIsNone(due(datetime(2026,12,4,14,tzinfo=TZ),'news'))
        self.assertIsNone(due(datetime(2026,12,4,19,tzinfo=TZ),'news'))
        self.assertTrue(due(datetime(2026,12,4,14,tzinfo=TZ),'experience',False))
    def test_weekend_search_has_exceptional_only_context(self):
        from cycles import due
        self.assertEqual(due(datetime(2026,12,5,9,tzinfo=TZ),'news')['news_policy'],'extraordinary_only')
        self.assertEqual(due(datetime(2026,12,4,9,tzinfo=TZ),'news')['news_policy'],'regular')
    def test_weekend_minor_news_is_rejected_before_publication(self):
        from editorial_policy import desk_problems
        review={'coverage_lane':'ai','topic_kind':'outage','affected_market':'España','impact_source':'https://status.example.invalid/es','reader_impact':'Se interrumpe el acceso a la herramienta.'}
        self.assertTrue(desk_problems(review,weekend=True))
        review['weekend_exception']={'event_kind':'widespread_outage','why_now':'Una caída confirmada afecta a millones de usuarios en varios países.','primary_source':'https://status.example.invalid/event','independent_source':'https://report.example.invalid/outage'}
        self.assertEqual(desk_problems(review,weekend=True),[])
        review['weekend_exception']['independent_source']='https://status.example.invalid/copied'
        self.assertTrue(desk_problems(review,weekend=True))
        self.assertEqual(desk_problems({'coverage_lanes_reviewed':['ai','frameworks','tools','mobile']},weekend=True,no_story=True),[])
    def test_install_and_publisher_windows_share_schedule(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('installer',Path(__file__).resolve().parents[1]/'editorial/install-mac.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        definitions=dict(m.social_plists(Path('/synthetic'),'/python',Path('/synthetic'),'/node'))
        intervals=definitions['com.datogedon.social-publisher']['StartCalendarInterval']
        self.assertEqual([x['Hour'] for x in intervals],list(range(6,18)))
        self.assertTrue(all(x['Minute']==12 for x in intervals))
    def test_reload_waits_for_launchd_removal_before_bootstrap(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('installer',Path(__file__).resolve().parents[1]/'editorial/install-mac.py');m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
        from types import SimpleNamespace
        sequence=[SimpleNamespace(returncode=0),SimpleNamespace(returncode=0),SimpleNamespace(returncode=1),SimpleNamespace(returncode=0)]
        with patch.object(m.subprocess,'run',side_effect=sequence) as run,patch.object(m.time,'sleep') as sleep:
            m.reload_agent(Path('/synthetic/agent.plist'),'synthetic.agent')
            self.assertEqual(run.call_args_list[-1].args[0][1],'bootstrap');sleep.assert_called_once()
    def test_success_is_per_cycle_not_per_day(self):
        from runtime import success_path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            write(root/'private/cycle-context.json',{'key':'2026-11-25:news:0600'})
            a=success_path(root)
            write(root/'private/cycle-context.json',{'key':'2026-11-25:news:0900'})
            self.assertNotEqual(a,success_path(root))
    def test_attempt_is_durable_and_no_blind_retry(self):
        from cycles import run
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{})
            write(root/'private/cycles.json',{'2026-11-25:experience:1300':{'status':'failed'}})
            with patch('cycles.now',return_value=datetime(2026,11,25,13,tzinfo=TZ)),patch('cycles.execute') as worker:
                self.assertEqual(run(root,'experience')['stage'],'already_attempted');worker.assert_not_called()
    def test_internal_audit_rejects_self_duplicates_and_unpublished(self):
        from internal_links import audit
        catalog=[{'id':1,'status':'publish','link':'https://datogedon.com/one/'},{'id':2,'status':'future','link':'https://datogedon.com/two/'}]
        result=audit({'id':1,'content':{'raw':'<p><a href="/one/">Context</a><a href="/one/">More</a><a href="/two/">Future</a></p>'}},catalog)
        self.assertEqual(len(result['problems']),4)
    def test_no_internal_links_is_valid(self):
        from internal_links import audit
        self.assertEqual(audit({'id':1,'content':{'raw':'<p>Nothing relevant to link.</p>'}},[])['problems'],[])


class NewsRuntime(unittest.TestCase):
    def run_case(self,author):
        from argparse import Namespace
        from runtime import success_path
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{'publication_schedule':{'catch_up':True}});write(root/'queue.json',{'posts':[]})
            write(root/'private/cycle-context.json',{'key':'2026-11-25:news:0600','mode':'news'})
            (root/'NEWS-TASK.txt').write_text('Research news; {{CHECK_POST}}')
            post={'id':22,'status':'publish','author':author,'date':'2026-11-25T06:20:00','featured_media':1,'categories':[1],'excerpt':{'raw':'Summary'},'content':{'raw':'<p>'+('fact '*100)+'</p>'}}
            media={'mime_type':'image/webp','alt_text':'Diagram','media_details':{'width':1200,'height':630,'filesize':20000}}
            class FakeWP:
                def __init__(self,*a):pass
                def get(self,path):
                    if path=='posts/22?context=edit':return post,1
                    if path.startswith('media/'):return media,1
                    return [],1
            class Writer:
                returncode=0
                def communicate(self,*a,**kw):pass
            snapshots=[{'posts':[],'issues':[],'next_slots':[]},{'posts':[post],'issues':[]}]
            args=Namespace(force=False,health=False,verify_only=False,collect_only=False,credentials=Path('unused'))
            with patch('runtime.now',return_value=datetime(2026,11,25,6,20,tzinfo=TZ)),patch('runtime.collect') as collector,patch('runtime.WordPress',FakeWP),patch('runtime.reconcile',side_effect=snapshots),patch('runtime.shutil.which',return_value='/synthetic/codex'),patch('runtime.subprocess.Popen',return_value=Writer()) as worker,patch('runtime.notify'),contextlib.redirect_stdout(io.StringIO()):
                result=execute(root,args)
                collector.assert_not_called();self.assertIn('--search',worker.call_args.args[0])
                self.assertEqual(result,0 if author==135 else 1)
                self.assertEqual(success_path(root).exists(),author==135)
    def test_previous_failed_draft_does_not_count_as_a_new_article(self):
        from runtime import cycle_changes
        before=[{'id':1,'status':'publish'},{'id':2,'status':'draft'}]
        after=before+[{'id':3,'status':'draft'}]
        queue={'posts':[{'post_id':2,'cycle_key':'old'},{'post_id':3,'cycle_key':'current'}]}
        self.assertEqual([p['id'] for p in cycle_changes(before,after,queue,{'key':'current'})],[3])
        after[-1]['status']='publish'
        self.assertEqual([p['id'] for p in cycle_changes(before,after,queue,{'key':'current'})],[3])
    def test_only_a_published_draft_owned_by_this_cycle_is_resumed(self):
        from runtime import cycle_changes
        before=[{'id':2,'status':'draft'},{'id':3,'status':'draft'}]
        queue={'posts':[{'post_id':2,'cycle_key':'old'},{'post_id':3,'cycle_key':'current'}]}
        self.assertEqual(cycle_changes(before,before,queue,{'key':'current'}),[])
        after=[{'id':2,'status':'draft'},{'id':3,'status':'publish'}]
        self.assertEqual([p['id'] for p in cycle_changes(before,after,queue,{'key':'current'})],[3])
    def test_writer_has_network_without_unrestricted_filesystem_access(self):
        from runtime import writer_command
        command=writer_command('/synthetic/codex',Path('/synthetic/news'),True)
        self.assertIn('permissions.datogedon-editorial.network.enabled=true',command)
        self.assertIn('permissions.datogedon-editorial.extends=":workspace"',command)
        self.assertNotIn('danger-full-access',command)
        self.assertIn('--search',command)

    def test_news_publishes_same_day_without_private_collection(self):self.run_case(135)
    def test_wrong_author_cannot_be_marked_success(self):self.run_case(1)


class PublicationDateReconciliation(unittest.TestCase):
    def test_preflight_failure_records_details_without_starting_writer(self):
        from argparse import Namespace
        args=Namespace(force=False,health=False,verify_only=False,collect_only=False,credentials=Path('unused'))
        issues=[{'post_id':1,'issue':'fecha remota distinta; no se modificó'}]
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{});write(root/'private/cycle-context.json',{'key':'2026-11-26:news:0900','mode':'news'})
            with patch('runtime.WordPress'),patch('runtime.reconcile',return_value={'issues':issues}),patch('runtime.notify'),patch('runtime.subprocess.Popen') as writer,contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(execute(root,args),1);writer.assert_not_called()
            report=read(root/'daily-status.json');self.assertEqual(report['failed_stage'],'preflight');self.assertEqual(report['preflight_issues'],issues);self.assertTrue(report['runtime_release'])

    def test_equivalent_formats_do_not_block_but_real_changes_do(self):
        from runtime import reconcile
        class WP:
            def get(self,*args):return {'id':1,'status':'publish','date':'2026-11-25T13:36:32','date_gmt':'2026-11-25T19:36:32','featured_media':1},1
            def posts(self,*args):return []
        for date,blocked in [('2026-11-25T13:36:32',False),('2026-11-25 13:36:32',False),('2026-11-25T19:36:32Z',False),('2026-11-25T13:36:33',True),('invalid',True)]:
            with self.subTest(date=date),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);write(root/'queue.json',{'posts':[{'post_id':1,'date':date}]});write(root/'editorial-config.json',{'publication_schedule':{'catch_up':True}})
                result=reconcile(root,WP());self.assertEqual(bool(result['issues']),blocked)
                self.assertEqual(read(root/'queue.json')['posts'][0]['date'],date)


class EarlyMetrics(unittest.TestCase):
    def test_only_matching_public_receipts_create_deduplicated_observations(self):
        from social_metrics import ingest,targets
        from datetime import timezone,timedelta
        current=datetime.now(timezone.utc);published=current-timedelta(hours=3)
        jobs={'1':{'platforms':{'tiktok':{'status':'published','url':'https://www.tiktok.com/@datogedon/video/1','published_at':published.isoformat()}}}}
        self.assertEqual(len(targets(jobs,current)),1)
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);work=root/'work';proof=root/'Movies/Datogedon/review/frame.txt';proof.parent.mkdir(parents=True);proof.write_text('Synthetic creator UI')
            row={'post_id':1,'platform':'tiktok','url':jobs['1']['platforms']['tiktok']['url'],'captured_at':current.isoformat(),'snapshot_path':str(proof),'views':100}
            write(work/'observations.json',[row,{**row,'url':'https://www.tiktok.com/@other/video/1'},{**row,'views':True}])
            with patch('social_metrics.Path.home',return_value=root):
                self.assertEqual(ingest(root,work,jobs),1);self.assertEqual(ingest(root,work,jobs),0)
            record=next(iter(read(root/'videos/distribution/metrics.json')['observations'].values()))
            self.assertEqual(record['age_hours'],3);self.assertIsNone(record['completion_percent'])


class VideoDrafts(unittest.TestCase):
    def test_long_headline_shrinks_without_exceeding_three_lines(self):
        from video import fit_headline
        measure=lambda text,size:len(text)*size*.62
        size,lines=fit_headline('GitHub Desktop corrige la comparación de ramas',measure)
        self.assertLess(size,78);self.assertLessEqual(len(lines),3)
        self.assertTrue(all(measure(line,size)<=790 for line in lines))
        with self.assertRaises(ValueError):fit_headline('X'*100,measure)
    def brief(self):
        return {'post_id':1,'caption':'¿Qué dato del contador revisarías primero?', 'account':'@datogedon','article_url':'https://datogedon.com/synthetic/','sources':['https://example.invalid/source'],'topic_label':'Synthetic technology','date_label':'Synthetic date','source_label':'Synthetic source','scenes':[{'headline':'A concise synthetic headline','visual':'context','visual_data':{'title':'Context','labels':['One','Two']},'chunks':['A synthetic description explaining a verified change, its scope and its current status without adding unsupported claims to the narration today.']} for _ in range(3)]}
    def test_topic_palette_and_contrast(self):
        from topic_colors import COLORS,topic_color
        b=self.brief()
        for name,color in COLORS.items():
            b['cover_title']=name.upper()
            self.assertEqual(topic_color(b),color)
            rgb=[int(color[i:i+2],16)/255 for i in (1,3,5)]
            luminance=sum(w*((c+.055)/1.055)**2.4 for w,c in zip((.2126,.7152,.0722),rgb))
            self.assertGreaterEqual((luminance+.05)/(((36/255+.055)/1.055)**2.4+.05),4.5)
        b['cover_title']='Kling';self.assertEqual(topic_color(b),COLORS['teal'])
        b['topic_color']='php';self.assertEqual(topic_color(b),COLORS['php'])

    def test_news_hook_and_caption(self):
        from video import validate
        b=self.brief()
        with self.assertRaisesRegex(ValueError,'audience_hook'):validate(b,news=True)
        b['audience_hook']='Esto le interesa a montadores porque ahora pueden detectar saltos de tiempo.'
        validate(b,news=True)
        for caption in ['¿Qué opinas?', '¿Lo usarías?', 'https://example.org ¿Qué contador revisarías primero?', '¿Qué opinas de esto?']:
            b['caption']=caption
            with self.assertRaisesRegex(ValueError,'caption'):validate(b,news=True)
        b['caption']='¿Qué contador revisarías primero? Fuentes: https://example.org #Kling'
        validate(b,news=True)
        b['scenes'][1]['chunks'].append('¿Qué contador revisarías primero?')
        with self.assertRaisesRegex(ValueError,'narración'):validate(b,news=True)

    def test_news_slots_handle_retries_skips_and_local_midnight(self):
        from media_pipeline import news_decision,problems
        b=self.brief()
        b['audience_hook']='Esto le interesa a montadores porque ahora pueden detectar saltos de tiempo.'
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'private').mkdir()
            with patch('media_pipeline.now',return_value=datetime.fromisoformat('2026-12-15T05:59:00+00:00')):
                skipped=news_decision(root,1,{'video_skipped':'Sin evidencia visual'},1)
                self.assertEqual(problems({'video_jobs':[skipped]}),[])
                first=news_decision(root,2,b,1)
                self.assertEqual(first['status'],'selected')
                self.assertEqual(first,news_decision(root,2,b,1))
                self.assertEqual(news_decision(root,3,b,1)['status'],'video_skipped')
            with patch('media_pipeline.now',return_value=datetime.fromisoformat('2026-12-15T06:00:00+00:00')):
                self.assertEqual(news_decision(root,4,b,1)['status'],'selected')

    def test_real_video_brief_validates_without_external_runtime(self):
        from video import validate
        self.assertEqual(validate(self.brief())['post_id'],1)
    def test_sourced_visual_is_bound_to_reviewed_file_and_citation(self):
        import hashlib,struct,zlib
        from video import validate
        import video_evidence
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',320,180,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+b'\x80\x80\x80'*320)*180))+chunk(b'IEND',b'')
        with tempfile.TemporaryDirectory() as directory,patch.object(video_evidence,'EVIDENCE_ROOT',Path(directory)/'public'):
            root=Path(directory)/'public';root.mkdir();image=root/'source.png';image.write_bytes(png)
            b=self.brief();b['script_version']=3;b['editorial']={'angle':'surprise','promise':'Verified change','payoff':'Explain the change','source_url':b['sources'][0]}
            data={'asset':str(image),'sha256':hashlib.sha256(png).hexdigest(),'source_url':b['sources'][0],'credit':'Synthetic source','kind':'screenshot','caption':'Published example'}
            b['scenes'][0].update(visual='evidence',visual_data=data)
            self.assertIs(validate(b),b)
            short=json.loads(json.dumps(b))
            for scene in short['scenes']:scene['chunks']=['Kling opened longer videos to subscribers today and early clips already reach the new maximum length.']
            with self.assertRaisesRegex(ValueError,'demasiado corto'):validate(short)
            for change in [{'sha256':'wrong'},{'source_url':'https://other.invalid/'},{'kind':'generated_proof'}]:
                with self.subTest(change=change),self.assertRaises(ValueError):
                    b['scenes'][0]['visual_data']={**data,**change};validate(b)
            outside=Path(directory)/'private.png';outside.write_bytes(png)
            b['scenes'][0]['visual_data']={**data,'asset':str(outside)}
            with self.assertRaisesRegex(ValueError,'public evidence'):validate(b)
    def test_clips_brief_shows_only_sourced_captures(self):
        import hashlib,struct,zlib
        from video import validate
        import video_evidence
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        def png(shade):return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',320,180,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes([shade])*960)*180))+chunk(b'IEND',b'')
        with tempfile.TemporaryDirectory() as directory,patch.object(video_evidence,'EVIDENCE_ROOT',Path(directory)):
            root=Path(directory);b=self.brief();b.update(script_version=4,series_title='Noticias de tecnología',audience_hook='Esto le interesa a montadores porque ahora pueden detectar saltos de tiempo.')
            b['editorial']={'angle':'surprise','promise':'Verified change','payoff':'Explain the change','source_url':b['sources'][0]}
            def capture(name,shade,**meta):
                raw=png(shade);(root/name).write_bytes(raw);write(root/(name+'.json'),{**meta,'sha256':hashlib.sha256(raw).hexdigest()})
                return {'asset':str(root/name),'sha256':hashlib.sha256(raw).hexdigest(),'source_url':b['sources'][0],'credit':'Synthetic source','kind':'screenshot','caption':'Lo que dice la captura'}
            first=capture('a.png',80,highlights={'exact phrase':[{'x':10,'y':20,'w':200,'h':30}]});second=capture('b.png',160)
            for index,scene in enumerate(b['scenes']):scene.update(headline='Título corto',visual='evidence',visual_data=dict(second if index else first))
            b['scenes'][0]['visual_data']['highlight']='exact phrase';b['scenes'][1]['visual_data']['focus']=[.5,.5,.4,.3]
            self.assertIs(validate(b),b)
            def broken(change):
                copy=json.loads(json.dumps(b));change(copy)
                with self.assertRaises(ValueError):validate(copy)
            broken(lambda c:c['scenes'][0]['visual_data'].update(highlight='phrase never captured'))
            broken(lambda c:c['scenes'][1]['visual_data'].update(focus=[.8,.5,.4,.3]))
            broken(lambda c:c['scenes'][0].update(headline='Un título que no cabe en una sola línea del video'))
            broken(lambda c:c['scenes'][1].update(visual='metric',visual_data={'value':'1','detail':'d','scope':'s','note':'n'}))
            broken(lambda c:c.update(series_title='Experiencias con IA'))
            # A recording is accepted only when the capture helper made it for that same capture.
            clip=root/'b.mp4';clip.write_bytes(b'synthetic clip');digest=hashlib.sha256(b'synthetic clip').hexdigest()
            broken(lambda c:c['scenes'][1]['visual_data'].update(clip=str(clip),clip_sha256=digest))
            write(root/'b.png.json',{'clip_sha256':digest,'own_recording':True,'sha256':second['sha256']})
            b['scenes'][1]['visual_data'].pop('focus');b['scenes'][1]['visual_data'].update(clip=str(clip),clip_sha256=digest)
            self.assertIs(validate(b),b)
            # Metadata left by an earlier capture of the same name must not describe this image.
            write(root/'a.png.json',{'sha256':'older file','highlights':{'exact phrase':[{'x':10,'y':20,'w':200,'h':30}]}})
            with self.assertRaisesRegex(ValueError,'highlight'):validate(b)
    def mixed_brief(self):
        b=self.brief();b.update(script_version=5,series_title='Noticias de tecnología',audience_hook='Esto le interesa a montadores porque ahora pueden detectar saltos de tiempo.')
        b['editorial']={'angle':'surprise','promise':'Verified change','payoff':'Explain the change','source_url':b['sources'][0]}
        designs=[{'kind':'stat','value':'50 %','label':'menos consumo por mensaje','source':'Synthetic source'},
                 {'kind':'chat','app':'Kimi','user':'¿Qué pasa en el segundo 40?','reply':'Una persona entra por la izquierda.'},
                 {'kind':'list','rows':[{'label':'Plan gratuito','state':'yes'},{'label':'Plan de pago','state':'no','note':'sin fecha'}],'source':'Synthetic source'}]
        for scene,design in zip(b['scenes'],designs):
            scene.pop('visual');scene.pop('visual_data');scene.update(headline='Título corto',design=design)
        return b
    def test_mixed_brief_draws_what_it_cannot_capture(self):
        import hashlib,struct,zlib
        from video import validate
        from video_clips import materialize
        from video_mix import scene_props,CHECKS
        import video_evidence
        def chunk(kind,data):return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data)&0xffffffff)
        raw=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',320,180,8,2,0,0,0))+chunk(b'IDAT',zlib.compress((b'\0'+bytes([90])*960)*180))+chunk(b'IEND',b'')
        with tempfile.TemporaryDirectory() as directory,patch.object(video_evidence,'EVIDENCE_ROOT',Path(directory)):
            root=Path(directory);b=self.mixed_brief();source=b['sources'][0]
            # No capture at all is a complete video: every scene has something of its own to show.
            self.assertIs(validate(b,news=True),b)
            self.assertEqual(scene_props(b['scenes'][1]),{'kind':'design','design':b['scenes'][1]['design'],'example':True})
            self.assertEqual(scene_props(b['scenes'][0])['source'],'Fuente: Synthetic source');self.assertNotIn('source',scene_props(b['scenes'][0])['design'])
            def broken(change,message=None):
                copy=json.loads(json.dumps(b));change(copy)
                with self.assertRaisesRegex(ValueError,message or ''):validate(copy,news=True)
            broken(lambda c:c['scenes'][0].pop('design'),'design')
            broken(lambda c:c['scenes'][0]['design'].pop('source'),'source')
            broken(lambda c:c['scenes'][0]['design'].update(value='la mitad'),'stat')
            broken(lambda c:c['scenes'][1]['design'].update(reply='x'*171),'chat')
            broken(lambda c:c['scenes'][2]['design']['rows'][0].update(state='maybe'),'list')
            broken(lambda c:[s.update(design=dict(c['scenes'][0]['design'])) for s in c['scenes']],'dos')
            broken(lambda c:c['scenes'][0].update(headline='Un título que no cabe en una sola línea del video'))
            broken(lambda c:c['scenes'][0].update(visual_data={'source_url':source,'credit':'Fuente','caption':'Pendiente','highlight':'not captured yet'}),'captura')
            for kind,sample in {'compare':{'left':{'title':'Antes','items':['Solo de pago']},'right':{'title':'Ahora','items':['Gratis']}},'steps':{'items':['Uno','Dos']},
                                'bars':{'rows':[{'label':'A','value':1,'display':'1 $'},{'label':'B','value':3.5,'display':'3,5 $'}]},'quote':{'text':'Una cita fiel de la fuente citada.','author':'Fuente'},
                                'timeline':{'items':[{'when':'4 dic','what':'Sale'},{'when':'15 ene','what':'Termina'}]},'terminal':{'lines':[{'cmd':'tool export'},{'out':'✓ listo'}]},
                                'notify':{'app':'GitHub','items':[{'title':'Alerta nueva'}]},'toggle':{'title':'Funciones de IA','rows':[{'label':'Relleno generativo','on':False}]}}.items():
                self.assertTrue(CHECKS[kind]({'kind':kind,**sample}),kind)
            self.assertFalse(CHECKS['terminal']({'kind':'terminal','lines':[{'out':'solo salida'},{'out':'sin comando'}]}))
            # The parent keeps a capture only when the page gave exactly what was asked for.
            def take(arguments,target,config,seconds=120):
                if 'missing phrase' in arguments:return None,'Not found in the source as written: missing phrase'
                target.write_bytes(raw);digest=hashlib.sha256(raw).hexdigest()
                write(Path(str(target)+'.json'),{'sha256':digest,'highlights':{'an exact phrase':[{'x':10,'y':20,'w':200,'h':30}]}})
                return {'asset':str(target),'sha256':digest,'kind':'screenshot'},None
            def ask(phrase,url=source):return {'source_url':url,'credit':'Synthetic source','caption':'Lo que dice','highlight':phrase}
            b['scenes'][0]['visual_data']=ask('an exact phrase');b['scenes'][1]['visual_data']=ask('missing phrase');b['scenes'][2]['visual_data']=ask('an exact phrase')
            path=root/'brief.json';write(path,b);made=materialize(path,{},take)
            self.assertEqual(made['scenes'][0]['visual_data']['kind'],'screenshot')
            self.assertNotIn('visual_data',made['scenes'][1]);self.assertIn('Not found',made['scenes'][1]['capture_dropped']['reason'])
            # The same capture is not shown twice, and our own note is never the picture.
            self.assertNotIn('visual_data',made['scenes'][2]);self.assertIn('otra escena',made['scenes'][2]['capture_dropped']['reason'])
            self.assertIs(validate(made,news=True),made);self.assertEqual(read(path),made)
            own=self.mixed_brief();own['scenes'][0]['visual_data']=ask('an exact phrase',own['article_url']);write(path,own)
            self.assertNotIn('visual_data',materialize(path,{},take)['scenes'][0])
    def test_caption_question_may_be_followed_by_credits(self):
        from video import validate_caption
        b=self.brief()
        for caption in ['Claude descuenta la mitad. Voz sintética. ¿Qué ocurre con la cuota que ya habías gastado?\nAnthropic y Centro de ayuda de Claude · https://datogedon.com/x/\n#Claude',
                        'GLM-5.4 abre sus pesos. ¿Qué ingresos cuentan para la revisión del proveedor?\nVoz sintética. Fuente: Z.ai. https://datogedon.com/x/',
                        '¿Qué dato del contador revisarías primero? Voz sintética.\nhttps://datogedon.com/x/']:
            b['caption']=caption;validate_caption(b)
        for caption in ['Sin pregunta. https://datogedon.com/x/','¿Qué contador cambió hoy?\nSíguenos para más noticias.','¿Qué opinas?\nhttps://datogedon.com/x/','¿Qué dato revisarías primero? Después sigue contando otra cosa larga que ya no es una pregunta y ocupa bastante más de una línea de créditos.']:
            b['caption']=caption
            with self.assertRaises(ValueError):validate_caption(b)
    def test_failed_video_does_not_use_the_daily_slot(self):
        from media_pipeline import news_decision
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);(root/'private').mkdir();state=root/'videos';state.mkdir();b=self.mixed_brief()
            self.assertEqual(news_decision(root,1,b,1,str(state))['status'],'selected')
            self.assertEqual(news_decision(root,2,b,1,str(state))['status'],'video_skipped')
            write(state/'queue.json',{'jobs':{'1':{'status':'failed'}}})
            self.assertEqual(news_decision(root,3,b,1,str(state))['status'],'selected')
            # The failed video is retried only while the day still has room for it.
            self.assertEqual(news_decision(root,1,b,1,str(state))['status'],'video_skipped')
            self.assertEqual(news_decision(root,1,b,1,str(state))['status'],'video_skipped')
            # A record written in an unknown shape is decided again instead of blocking the article's video.
            decisions=read(root/'private/news-short-decisions.json');decisions['4']={'post_id':4,'day':decisions['3']['day'],'status':'skipped'};write(root/'private/news-short-decisions.json',decisions)
            self.assertEqual(news_decision(root,4,{'video_skipped':'Cupo cubierto'},1,str(state))['status'],'video_skipped')
    def test_parent_takes_the_captures_a_news_brief_asks_for(self):
        import hashlib
        from video_clips import materialize
        import video_evidence
        with tempfile.TemporaryDirectory() as directory,patch.object(video_evidence,'EVIDENCE_ROOT',Path(directory)/'evidence'):
            root=Path(directory);source='https://example.org/announcement';calls=[]
            def data(**extra):return {'source_url':source,'credit':'Example · 16 dic 2026','caption':'Lo que dice',**extra}
            brief={'script_version':4,'post_id':7,'article_url':'https://datogedon.com/x/','sources':[source],'scenes':[
                {'visual':'evidence','visual_data':data(highlight='an exact phrase of the page')},
                {'visual':'evidence','visual_data':data(highlight='an exact phrase of the page')},
                {'visual':'evidence','visual_data':data(highlight='a phrase that is not there')},
                {'visual':'evidence','visual_data':data(scroll_to='another exact phrase')},
                {'visual':'evidence','visual_data':data(image_url='https://example.org/panel.png',focus=[.5,.5,.4,.3])},
                {'visual':'evidence','visual_data':{**data(highlight='never requested'),'source_url':'https://uncited.invalid/'}},
                {'visual':'evidence','visual_data':data(asset='/already/there.png',sha256='kept')}]}
            def take(arguments,target,config,seconds=120):
                calls.append(arguments)
                if 'a phrase that is not there' in arguments:return None,'Not found in the source as written: a phrase that is not there'
                meta={'asset':str(target),'sha256':hashlib.sha256(str(arguments).encode()).hexdigest(),'kind':'source_image' if '--image-url' in arguments else 'screenshot'}
                if '--scroll-to' in arguments:meta.update(clip=str(target).replace('.png','.mp4'),clip_sha256='clip')
                return meta,None
            path=root/'brief.json';write(path,brief);result=materialize(path,{},take);scenes=[s['visual_data'] for s in result['scenes']]
            self.assertEqual(read(path),result)
            self.assertEqual(scenes[0]['asset'],scenes[1]['asset']);self.assertEqual(scenes[0]['highlight'],'an exact phrase of the page')
            # A missing phrase shows the page itself and keeps what was asked for the record.
            self.assertNotIn('highlight',scenes[2]);self.assertEqual(scenes[2]['requested_highlight'],'a phrase that is not there');self.assertIn('Not found',scenes[2]['capture_note'])
            self.assertTrue(scenes[2]['asset'].endswith('-page.png'))
            self.assertEqual(scenes[3]['clip_sha256'],'clip');self.assertEqual(scenes[4]['kind'],'source_image');self.assertEqual(scenes[4]['focus'],[.5,.5,.4,.3])
            # An uncited page is never opened: the scene keeps a neighbour's capture.
            self.assertEqual(scenes[5]['source_url'],source);self.assertEqual(scenes[5]['requested_source_url'],'https://uncited.invalid/');self.assertEqual(scenes[6]['sha256'],'kept')
            self.assertEqual(sum('--highlight' in c for c in calls),2);self.assertTrue(all(c[:2]==['--url',source] for c in calls))
            before=len(calls);materialize(path,{},take);self.assertEqual(len(calls),before+0)
            # A page that never opens borrows the nearest capture together with its own source and caption.
            blocked='https://blocked.example/review'
            brief={'script_version':4,'post_id':8,'article_url':'https://datogedon.com/y/','sources':[source,blocked],'scenes':[
                {'visual':'evidence','visual_data':{'source_url':blocked,'credit':'Blocked','caption':'Lo que dice el medio','highlight':'a quote nobody can capture'}},
                {'visual':'evidence','visual_data':data(highlight='an exact phrase of the page')}]}
            def walled(arguments,target,config,seconds=120):
                return (None,'Source requires interactive access; choose another source') if blocked in arguments else take(arguments,target,config,seconds)
            write(path,brief);first=materialize(path,{},walled)['scenes'][0]['visual_data']
            self.assertEqual((first['source_url'],first['caption'],first['highlight']),(source,'Lo que dice','an exact phrase of the page'))
            self.assertEqual(first['requested_source_url'],blocked);self.assertIn('interactive',first['capture_note'])
            # When no cited page opens at all, the published note is what stays on screen.
            brief['sources']=[blocked];brief['cover_title']='El titular de la nota'
            for scene in brief['scenes']:scene['visual_data']={'source_url':blocked,'credit':'Blocked','caption':'Lo que dice el medio','highlight':'a quote nobody can capture'}
            write(path,brief);both=[s['visual_data'] for s in materialize(path,{},walled)['scenes']]
            self.assertEqual([(d['source_url'],d['credit'],d['caption']) for d in both],[('https://datogedon.com/y/','Datogedon','El titular de la nota')]*2)
            self.assertTrue(all('highlight' not in d and d['asset'].endswith('8-article.png') for d in both))
    def test_caption_pages_keep_phrases_together(self):
        from video_clips import caption_pages,LINKING,bare
        text='Todo lo que se crea con esas funciones queda marcado como hecho con IA. Illustrator e InDesign lo recibirán en enero.'
        words=[{'text':w,'start':i,'end':i+1} for i,w in enumerate(text.split())]
        pages=caption_pages(words);shown=[' '.join(w['text'] for w in p['words']) for p in pages]
        self.assertEqual(' '.join(shown),text)
        self.assertEqual(shown[:4],['Todo lo que se crea','con esas funciones','queda marcado','como hecho con IA.'])
        for page,line in zip(pages,shown):
            self.assertLessEqual(len(line),26);self.assertGreater(len(page['words']),1)
            self.assertNotIn(bare(page['words'][-1]['text']),LINKING)
            self.assertEqual((page['start'],page['end']),(page['words'][0]['start'],page['words'][-1]['end']))
        # A lone last word joins the page before it, also when the phrase has only two pages.
        for phrase,expected in [('apaga toda la IA generativa de Photoshop.',['apaga toda la IA','generativa de Photoshop.']),('usarlas por las normas siempre.',['usarlas por las normas','siempre.']),('Adobe lo confirmó ayer.',['Adobe lo confirmó ayer.'])]:
            got=[' '.join(w['text'] for w in p['words']) for p in caption_pages([{'text':w,'start':i,'end':i+1} for i,w in enumerate(phrase.split())])]
            self.assertEqual(' '.join(got),phrase)
            if expected[-1]!='siempre.':self.assertEqual(got,expected)
    def test_word_times_follow_measured_pauses(self):
        from video_clips import word_times
        words=word_times('Viene marcada, y al quitarla queda gris.',10,[(.1,1.0),(1.4,3.0)],3.2)
        self.assertEqual([w['text'] for w in words][:2],['Viene','marcada,'])
        self.assertAlmostEqual(words[0]['start'],10.1);self.assertAlmostEqual(words[1]['end'],11.0)
        self.assertAlmostEqual(words[2]['start'],11.4);self.assertAlmostEqual(words[-1]['end'],13.0)
        even=word_times('Sin pausas medidas aquí',0,[],2.0)
        self.assertAlmostEqual(even[-1]['end'],2.0)
    def test_capture_layout_keeps_text_legible(self):
        from video_clips import doc_layout,FRAME,PAD
        line={'x':0,'y':900,'w':1100,'h':60}
        text=doc_layout(1200,1377,[line]);self.assertAlmostEqual(text['k1'],(FRAME-2*PAD)/1200,3);self.assertEqual(text['height'],640);self.assertLess(text['k0'],text['k1'])
        wide=doc_layout(900,500,[{'x':100,'y':200,'w':300,'h':24}]);self.assertGreater(wide['k1'],(FRAME-2*PAD)/900)
        zone=doc_layout(2560,1120,[{'x':1331,'y':627,'w':1024,'h':325}],True);self.assertGreater(zone['k1'],(FRAME-2*PAD)/2560)
        plain=doc_layout(2000,3000,None);self.assertLessEqual(plain['height'],640);self.assertLessEqual(3000*plain['k1'],640)
    def test_clips_render_passes_the_project_only_for_v4(self):
        from video import enqueue
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);b=self.brief();b['article_url']='https://datogedon.com/synthetic/';write(root/'private/video-brief-1.json',b)
            config={'state_dir':str(root/'state'),'output_dir':str(root/'output'),'python':sys.executable,'tts':{},'remotion_dir':str(root/'remotion')}
            post={'id':1,'status':'publish','slug':'synthetic','link':'https://datogedon.com/synthetic/'}
            with patch('video.subprocess.Popen') as renderer:
                renderer.return_value.returncode=1;renderer.return_value.poll.return_value=1
                enqueue(root,post,config)
            self.assertNotIn('--remotion-dir',renderer.call_args.args[0])
    def test_v3_requires_real_visual_and_documented_hook(self):
        from video import validate
        b=self.brief();b['script_version']=3
        b['scenes'][0].update(visual='flow',visual_data={'from':['Before'],'to':['After'],'condition':'Documented rule','check':'Published result'})
        with self.assertRaisesRegex(ValueError,'promise'):validate(b)
        b['editorial']={'angle':'curiosity','promise':'A promise','payoff':'An answer','source_url':b['sources'][0]}
        with self.assertRaisesRegex(ValueError,'concrete sourced visual'):validate(b)
    def test_explanation_can_exceed_old_budget_but_remains_bounded(self):
        from video import validate
        b=self.brief()
        for scene in b['scenes']:scene['chunks']=[' '.join(['detail']*20)+'.']*4
        self.assertIs(validate(b),b)  # 240 words, still short subtitle chunks.
        for scene in b['scenes']:scene['chunks'].append(' '.join(['detail']*21)+'.')
        with self.assertRaises(ValueError):validate(b)
    def test_missing_visual_data_never_reuses_other_news_figures(self):
        from video import validate
        b=self.brief();b['scenes'][0]['visual_data']={}
        with self.assertRaises(ValueError):validate(b)
    def test_private_paths_are_not_exported_to_video(self):
        from video import validate
        b=self.brief();b['scenes'][0]['chunks'].append('/Users/example/private')
        with self.assertRaises(ValueError):validate(b)
    def test_subtitles_round_over_minute_boundary(self):
        from video import timestamp
        self.assertEqual(timestamp(59.9999),'00:01:00,000')
        self.assertEqual(timestamp(59.9999,True),'0:01:00.00')
    def test_missing_brief_is_durable_and_does_not_publish(self):
        from video import enqueue
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);config={'state_dir':str(root/'state'),'output_dir':str(root/'output')}
            post={'id':1,'status':'publish','slug':'synthetic','link':'https://datogedon.com/synthetic/'}
            with patch('video.subprocess.Popen') as renderer:
                job=enqueue(root,post,config);renderer.assert_not_called()
            self.assertEqual(job['status'],'needs_brief');self.assertEqual(read(root/'state/queue.json')['jobs']['1']['status'],'needs_brief')
    def test_unpublished_article_is_not_rendered(self):
        from video import enqueue
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):enqueue(Path(d),{'id':1,'status':'draft'}, {})
    def test_mismatched_brief_is_recorded_failed(self):
        from video import enqueue
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);b=self.brief();b['post_id']=2;write(root/'private/video-brief-1.json',b)
            config={'state_dir':str(root/'state'),'output_dir':str(root/'output')}
            post={'id':1,'status':'publish','slug':'synthetic','link':'https://datogedon.com/synthetic/'}
            with patch('video.subprocess.Popen') as renderer:
                job=enqueue(root,post,config);renderer.assert_not_called()
            self.assertEqual(job['status'],'failed');self.assertFalse(job['published'])


class GeminiAudio(unittest.TestCase):
    def response(self):
        import base64,wave
        audio=io.BytesIO()
        with wave.open(audio,'wb') as stream:
            stream.setnchannels(1);stream.setsampwidth(2);stream.setframerate(24000);stream.writeframes(b'\0\0'*2400)
        return {'steps':[{'type':'model_output','content':[{'type':'audio','data':base64.b64encode(audio.getvalue()).decode()}]}],'usage':{'total_tokens':12}}
    def setup_client(self,directory):
        from gemini_tts import GeminiSpeech
        root=Path(directory);env=root/'voice.env';env.write_text('PUBLIC_APIKEY=primary-example\nAPIKEY=paid-example\n');env.chmod(0o600)
        return GeminiSpeech({'env_file':str(env),'cache_dir':str(root/'cache')}),root
    def test_primary_is_first_and_cache_avoids_repeat_charges(self):
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.request',return_value=self.response()) as api:
                client.synthesize('Synthetic speech.',root/'one.wav');client.synthesize('Synthetic speech.',root/'two.wav')
                api.assert_called_once();self.assertEqual(api.call_args.args[1],'primary-example')
            self.assertEqual((root/'one.wav').read_bytes(),(root/'two.wav').read_bytes());self.assertEqual(client.report()['cache_hits'],1)
    def test_paid_only_after_primary_quota_and_sticky_for_this_render(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.request',side_effect=[SpeechError(429,'QUOTA_EXHAUSTED'),self.response(),self.response()]) as api:
                client.synthesize('First sentence.',root/'one.wav');client.synthesize('Second sentence.',root/'two.wav')
                self.assertEqual([c.args[1] for c in api.call_args_list],['primary-example','paid-example','paid-example'])
            self.assertTrue(client.report()['paid_fallback_used'])
    def test_brief_quota_delay_retries_primary_before_paying(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.time.sleep') as sleep,patch('gemini_tts.request',side_effect=[SpeechError(429,'QUOTA_EXHAUSTED',2),self.response()]) as api:
                client.synthesize('Synthetic speech.',root/'one.wav');sleep.assert_called_once_with(2)
                self.assertEqual([c.args[1] for c in api.call_args_list],['primary-example','primary-example'])
            self.assertFalse(client.report()['paid_fallback_used'])
    def test_nonquota_errors_do_not_use_paid_key(self):
        from gemini_tts import SpeechError
        for status in [400,401,403,404,500,503,0]:
            with tempfile.TemporaryDirectory() as directory:
                client,root=self.setup_client(directory)
                with patch('gemini_tts.time.sleep'),patch('gemini_tts.request',side_effect=SpeechError(status)) as api:
                    with self.assertRaises(SpeechError):client.synthesize('Synthetic speech.',root/'one.wav')
                    # A server error means nothing was generated: the free key asks again, the paid key never does.
                    self.assertEqual([c.args[1] for c in api.call_args_list],['primary-example']*(3 if status>=500 else 1))
    def test_server_error_is_retried_on_the_free_key(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.time.sleep') as sleep,patch('gemini_tts.request',side_effect=[SpeechError(503),self.response()]) as api:
                client.synthesize('Synthetic speech.',root/'one.wav');sleep.assert_called_once_with(4)
                self.assertEqual(api.call_count,2);self.assertFalse(client.report()['paid_fallback_used'])
    def test_paid_failure_does_not_retry_billable_generation(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.request',side_effect=[SpeechError(429),SpeechError(503)]) as api:
                with self.assertRaises(SpeechError):client.synthesize('Synthetic speech.',root/'one.wav')
                self.assertEqual(api.call_count,2)
    def test_invalid_audio_is_not_cached_or_retried_with_paid(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.request',return_value={'steps':[]}) as api:
                with self.assertRaises(SpeechError):client.synthesize('Synthetic speech.',root/'one.wav')
                api.assert_called_once()
            self.assertFalse((root/'one.wav').exists())
    def test_error_and_usage_report_do_not_export_credentials(self):
        from gemini_tts import SpeechError
        with tempfile.TemporaryDirectory() as directory:
            client,root=self.setup_client(directory)
            with patch('gemini_tts.request',return_value=self.response()):client.synthesize('Synthetic speech.',root/'one.wav')
            report=json.dumps(client.report())+str(SpeechError(429))
            self.assertNotIn('primary-example',report);self.assertNotIn('paid-example',report)
    def test_env_must_be_private(self):
        from gemini_tts import credentials,SpeechError
        with tempfile.TemporaryDirectory() as directory:
            env=Path(directory)/'voice.env';env.write_text('PUBLIC_APIKEY=example');env.chmod(0o644)
            with self.assertRaises(SpeechError):credentials(env)


class SocialDistribution(unittest.TestCase):
    def fixture(self,root):
        import hashlib
        from social import enqueue
        write(root/'editorial-config.json',{'video':{'distribution':{'enabled':True}}})
        output=root/'output';output.mkdir();(output/'video.mp4').write_bytes(b'verified-synthetic-master')
        post={'id':1,'status':'publish','link':'https://datogedon.com/synthetic/','title':{'raw':'Synthetic headline'}}
        video={'post_id':1,'status':'ready_for_review','article_url':post['link'],'output':str(output),
               'video_sha256':hashlib.sha256((output/'video.mp4').read_bytes()).hexdigest()}
        return post,video,enqueue(root,post,video,'news')
    def test_outbox_is_durable_idempotent_and_rejects_a_different_master(self):
        import hashlib
        from social import enqueue,location
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);post,video,job=self.fixture(root);before=(location(root)/'outbox.json').read_bytes()
            self.assertEqual(enqueue(root,post,video,'news'),job)
            self.assertEqual((location(root)/'outbox.json').read_bytes(),before)
            (Path(video['output'])/'video.mp4').write_bytes(b'changed');video['video_sha256']=hashlib.sha256(b'changed').hexdigest()
            with self.assertRaises(ValueError):enqueue(root,post,video,'news')
    def test_existing_public_platform_is_not_uploaded_again(self):
        from social import enqueue,location,eligible
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);post,video,_=self.fixture(root);(location(root)/'outbox.json').unlink()
            video['platforms']={'youtube':{'status':'published','url':'https://www.youtube.com/shorts/abcdefghijk'}}
            job=enqueue(root,post,video,'news');self.assertFalse(eligible(job['platforms']['youtube']));self.assertTrue(eligible(job['platforms']['tiktok']))
    def test_new_tiktok_receipt_requires_verified_native_favorite(self):
        from social import record,location
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);_,_,job=self.fixture(root)
            self.assertTrue(job['tiktok_music_policy']['required'])
            proofpath=root/'Movies/Datogedon/review/proof.txt';proofpath.parent.mkdir(parents=True);proofpath.write_text('Synthetic sound selection and volume evidence')
            proof={key:True for key in ['owner_verified','public_verified','ai_label_verified','caption_verified','playback_verified']}
            proof.update(account='@datogedon',snapshot_path=str(proofpath))
            url='https://www.tiktok.com/@datogedon/video/123'
            with patch('social.Path.home',return_value=root):
                with self.assertRaisesRegex(ValueError,'music evidence'):record(root,1,'tiktok','published',url,proof)
                self.assertEqual(read(location(root)/'outbox.json')['jobs']['1']['platforms']['tiktok']['status'],'pending')
                proof['music']={'source':'tiktok_favorites','favorite_title':'Closed Slip','native_title':'Synthetic title',
                    'native_sound_id':'synthetic-id','version':'Synthetic artist/version','gain_db':-12,
                    'selection_reason':'General ambient background','volume_evidence':str(proofpath),
                    'full_duration_verified':True,'voice_preserved':True,'mix_checked':False}
                with self.assertRaisesRegex(ValueError,'settings_verified'):record(root,1,'tiktok','published',url,proof)
                proof['music']['settings_verified']=True
                record(root,1,'tiktok','published',url,proof)
            entry=read(location(root)/'outbox.json')['jobs']['1']['platforms']['tiktok']
            self.assertEqual(entry['proof']['music']['gain_db'],-12)
            self.assertEqual(entry['status'],'published')
    def test_tiktok_music_rejects_unknown_tracks_and_unverified_gains(self):
        from tiktok_music import verify
        music={'source':'tiktok_favorites','favorite_title':'Shard Pact','native_title':'Synthetic title',
            'native_sound_id':'synthetic-id','version':'Synthetic version','gain_db':-14,
            'selection_reason':'Quiet electro','volume_evidence':'Synthetic native control',
            'full_duration_verified':True,'voice_preserved':True,'mix_checked':True}
        verify(music)
        verify({**music,'mix_checked':False,'settings_verified':True})
        for change in [{'favorite_title':'unknown'}, {'gain_db':14}, {'gain_db':float('nan')},
                       {'gain_db':True}, {'native_sound_id':''}, {'full_duration_verified':False},
                       {'mix_checked':False,'settings_verified':False}]:
            with self.subTest(change=change),self.assertRaises(ValueError):verify({**music,**change})
    def test_platform_receipt_cannot_claim_success_without_identity_and_public_proof(self):
        from social import record,location
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.fixture(root)
            with self.assertRaises(ValueError):record(root,1,'youtube','published','https://www.youtube.com/shorts/abcdefghijk',{})
            self.assertEqual(read(location(root)/'outbox.json')['jobs']['1']['platforms']['youtube']['status'],'pending')
            with self.assertRaises(ValueError):record(root,1,'tiktok','draft','https://www.tiktok.com/@other/video/123')
    def test_confirmed_receipt_is_independent_and_its_url_cannot_change(self):
        from social import record,location,CHANNEL
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.fixture(root);proofpath=root/'Movies/Datogedon/review/proof.txt';proofpath.parent.mkdir(parents=True);proofpath.write_text('Synthetic Studio publication confirmation')
            proof={key:True for key in ['owner_verified','public_verified','ai_label_verified','caption_verified','playback_verified']}
            proof.update(channel_id=CHANNEL,snapshot_path=str(proofpath))
            with patch('social.Path.home',return_value=root):record(root,1,'youtube','published','https://www.youtube.com/shorts/abcdefghijk',proof)
            job=read(location(root)/'outbox.json')['jobs']['1'];self.assertEqual(job['platforms']['youtube']['status'],'published');self.assertEqual(job['platforms']['instagram']['status'],'pending')
            with self.assertRaises(ValueError):record(root,1,'youtube','draft','https://www.youtube.com/shorts/otherid1234')
    def test_active_or_uncertain_attempt_waits_for_its_persisted_deadline(self):
        from social import eligible
        current=datetime(2026,11,26,12,tzinfo=TZ)
        with patch('social.now',return_value=current):
            self.assertFalse(eligible({'status':'in_progress','attempts':1,'next_attempt_at':'2026-11-26T12:20:00-06:00'}))
            self.assertTrue(eligible({'status':'uncertain','attempts':1,'next_attempt_at':'2026-11-26T11:20:00-06:00'}))
            self.assertFalse(eligible({'status':'uncertain','attempts':3}))
    def test_unavailable_article_blocks_social_without_launching_browser_or_affecting_article(self):
        from social import run,location
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);self.fixture(root)
            with patch('social.WordPress'),patch('social.verify_article',side_effect=ValueError('Article unavailable')),patch('social.subprocess.Popen') as worker,patch('social.notify'):
                report=run(root);worker.assert_not_called()
            self.assertEqual(report['status'],'pending');self.assertEqual(len(report['pending']),3)
            self.assertTrue(all(e['status']=='blocked' for e in read(location(root)/'outbox.json')['jobs']['1']['platforms'].values()))
    def test_social_installer_uses_event_wakeup_and_bounded_calendar_recovery(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('installer',Path(__file__).resolve().parents[1]/'editorial/install-mac.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        definitions=module.social_plists(Path('/synthetic'),'/python',Path('/runtime'),'/node')
        worker=next(d for name,d in definitions if name.endswith('publisher'))
        self.assertNotIn('StartInterval',worker);self.assertNotIn('KeepAlive',worker)
        self.assertEqual([item['Hour'] for item in worker['StartCalendarInterval']],list(range(6,18)))
    def test_render_completion_and_social_receipts_preserve_each_others_jobs(self):
        from social import location,sync_receipts
        from video import store_job
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);_,video,_=self.fixture(root)
            path=root/'videos/queue.json';write(path,{'jobs':{'1':video,'2':{'status':'rendering'}}})
            outbox=read(location(root)/'outbox.json');outbox['jobs']['1']['platforms']['tiktok'].update(status='published',url='https://www.tiktok.com/@datogedon/video/123',blog_reference='linked');write(location(root)/'outbox.json',outbox)
            sync_receipts(root);self.assertTrue(read(path)['jobs']['1']['published']);self.assertEqual(read(path)['jobs']['2']['status'],'rendering')
            store_job(path,'2',{'status':'ready_for_review'})
            self.assertEqual(read(path)['jobs']['1']['platforms']['tiktok']['url'],'https://www.tiktok.com/@datogedon/video/123')

class VideoFinishing(unittest.TestCase):
    def test_logo_consumes_body_visual_time_without_delaying_narration(self):
        from video_finish import intro_timeline,outro_timeline
        original=[{'file':'hook.png','duration':4.2,'kind':'hook'},
                  {'file':'body.png','duration':.4,'kind':'body'},
                  {'file':'next.png','duration':8,'kind':'body'}]
        for mode in ['news','experience']:
            config={'enabled':True,'mode':mode,'intro_seconds':1,'outro_seconds':3}
            result=outro_timeline(intro_timeline(original,config),config)
            self.assertEqual(sum(s['frame_count'] for s in result),378)
            if mode=='news':
                self.assertFalse(any(s['kind']=='intro' for s in result));continue
            intro=next(s for s in result if s['kind']=='intro')
            self.assertEqual((intro['start_frame'],intro['frame_count']),(126,30))
            self.assertEqual(intro['brand_style'],mode)
            self.assertEqual(original[1]['duration'],.4)
            self.assertAlmostEqual(sum(s['duration'] for s in result),12.6)
    def test_news_sound_is_below_voice_and_does_not_change_timing_or_other_samples(self):
        import wave,math
        from array import array
        from video_finish import news_ident
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);source=root/'voice.wav';target=root/'mix.wav';rate=24000
            samples=array('h',(round(8000*math.sin(2*math.pi*220*i/rate)) for i in range(rate*3)))
            with wave.open(str(source),'wb') as out:
                out.setnchannels(1);out.setsampwidth(2);out.setframerate(rate);out.writeframes(samples.tobytes())
            _,report=news_ident(source,target,1,True)
            with wave.open(str(target),'rb') as stream:
                self.assertEqual(stream.getnframes(),len(samples));mixed=array('h');mixed.frombytes(stream.readframes(stream.getnframes()))
            self.assertEqual(mixed[:rate],samples[:rate]);self.assertEqual(mixed[round(1.48*rate):],samples[round(1.48*rate):])
            difference=[a-b for a,b in zip(mixed[rate:round(1.48*rate)],samples[rate:round(1.48*rate)])]
            rms=lambda values:math.sqrt(sum(x*x for x in values)/len(values))
            self.assertGreater(rms(difference),0);self.assertLessEqual(rms(difference)/rms(samples[rate:round(1.48*rate)]),.251)
            self.assertFalse(report['adds_duration'])
            source_result,disabled=news_ident(source,root/'experience.wav',1,False)
            self.assertEqual(source_result,source);self.assertFalse(disabled['enabled']);self.assertFalse((root/'experience.wav').exists())
    def test_renderer_updates_preserve_distributed_video_and_queue(self):
        from video import enqueue
        for platform in ['tiktok','youtube','instagram']:
            with self.subTest(platform=platform),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);path=root/'state/queue.json'
                previous={'post_id':1,'status':'ready_for_review','video_sha256':'published-master',
                          'platforms':{platform:{'status':'published','url':'https://example.invalid/confirmed'}}}
                write(path,{'jobs':{'1':previous}});before=path.read_bytes()
                with patch('video.subprocess.Popen') as renderer:
                    self.assertEqual(enqueue(root,{'id':1,'status':'publish'},{'state_dir':str(path.parent)}),previous)
                    renderer.assert_not_called();self.assertEqual(path.read_bytes(),before)
    def phases(self):return [{'file':'hook.png','duration':4.2,'kind':'hook'},{'file':'intro.png','duration':1,'kind':'intro'},{'file':'body.png','duration':12,'kind':'body'},{'file':'final.png','duration':5.3,'kind':'body'}]
    def test_intro_is_30_frames_outro_overlaps_final_audio(self):
        from video_finish import outro_timeline
        phases=outro_timeline(self.phases(),{'enabled':True,'outro_seconds':3})
        self.assertEqual([p['frame_count'] for p in phases if p['kind']=='intro'],[30])
        self.assertEqual(phases[-1]['kind'],'outro');self.assertEqual(phases[-1]['frame_count'],90)
        self.assertEqual(sum(p['frame_count'] for p in phases),round(sum(p['duration'] for p in self.phases())*30))
    def test_outro_can_start_before_a_short_final_scene_without_cutting_audio(self):
        from video_finish import outro_timeline
        scenes=self.phases();scenes[-1]['duration']=.8
        phases=outro_timeline(scenes,{'enabled':True,'outro_seconds':3})
        self.assertEqual(phases[-1]['frame_count'],90);self.assertEqual(phases[0]['duration'],4.2)
        self.assertAlmostEqual(sum(p['duration'] for p in phases),sum(p['duration'] for p in scenes))
    def test_logo_hash_changes_when_source_changes(self):
        from video_finish import branding_spec
        with tempfile.TemporaryDirectory() as directory:
            logo=Path(directory)/'logo.png';logo.write_bytes(b'synthetic-logo')
            before=branding_spec({'enabled':True,'logo_path':str(logo)})
            logo.write_bytes(b'updated-logo');after=branding_spec({'enabled':True,'logo_path':str(logo)})
            self.assertNotEqual(before['logo_sha256'],after['logo_sha256'])
    def test_missing_logo_and_wrong_intro_duration_fail_closed(self):
        from video_finish import branding_spec
        with self.assertRaises(ValueError):branding_spec({'enabled':True,'logo_path':'/synthetic/missing.png'})
        with tempfile.TemporaryDirectory() as directory:
            logo=Path(directory)/'logo.png';logo.write_bytes(b'fixture')
            with self.assertRaises(ValueError):branding_spec({'enabled':True,'logo_path':str(logo),'intro_seconds':2})
    def test_nonfinite_audio_measurement_is_rejected(self):
        from video_finish import parse_measurements
        with self.assertRaises(RuntimeError):parse_measurements('no measurements')
        data={'input_i':'-inf','input_tp':'-2','input_lra':'3','input_thresh':'-25','target_offset':'0'}
        with self.assertRaises(RuntimeError):parse_measurements(json.dumps(data))
    def test_truncated_encoded_video_is_rejected(self):
        from types import SimpleNamespace
        from video_finish import verify_frames
        stream={'nb_frames':'1101','width':1080,'height':1920,'r_frame_rate':'30/1','duration':'36.7'}
        with patch('video_finish.subprocess.run',return_value=SimpleNamespace(stdout=json.dumps({'streams':[stream]}))):
            with self.assertRaises(RuntimeError):verify_frames('synthetic.mp4',1191)
        stream.update(nb_frames='1191',duration='39.7')
        with patch('video_finish.subprocess.run',return_value=SimpleNamespace(stdout=json.dumps({'streams':[stream]}))):self.assertEqual(verify_frames('synthetic.mp4',1191)['frames'],1191)
    def test_encoded_peak_and_loudness_are_checked(self):
        from video_finish import verify_mastering
        with patch('video_finish.measure',return_value={'input_i':-16.1,'input_tp':-1.4}):self.assertIn('encoded_aac',verify_mastering({},'synthetic.mp4'))
        for values in [{'input_i':-12,'input_tp':-1.4},{'input_i':-16,'input_tp':-.1}]:
            with patch('video_finish.measure',return_value=values):
                with self.assertRaises(RuntimeError):verify_mastering({},'synthetic.mp4')

class VideoMotion(unittest.TestCase):
    def test_entrances_wait_for_their_stagger_and_settle(self):
        from video_motion import progress
        self.assertEqual(progress(-1,.2,.4),0)
        self.assertEqual(progress(.2,.2,.4),0)
        self.assertAlmostEqual(progress(.6,.2,.4),1)
        self.assertEqual(progress(10,.2,.4),1)
        values=[progress(t/30,.2,.4) for t in range(31)]
        self.assertEqual(values,sorted(values))
        with self.assertRaises(ValueError):progress(1,0,0)


class ShortHookAndExtendedGuides(unittest.TestCase):
    def test_new_scripts_open_with_one_useful_sentence_and_visual_mechanism(self):
        from video import validate
        brief=VideoDrafts().brief();brief['script_version']=2
        brief['scenes'][0].update(visual='flow',visual_data={'from':['Sesión abierta'],'to':['Correo confirmado'],'condition':'Validar código','check':'La sesión continúa'})
        validate(brief)
        brief['scenes'][0]['chunks']=['palabra '*23]
        with self.assertRaises(ValueError):validate(brief)
        brief['scenes'][0]['chunks']=['Una frase breve.'];brief['scenes'][0]['visual']='context'
        with self.assertRaises(ValueError):validate(brief)
    def test_draft_or_unowned_guides_never_get_an_outro_link(self):
        from extended_catalog import public_guides,related_guide,outro_target,CHANNEL
        with tempfile.TemporaryDirectory() as directory:
            state=Path(directory);guide={'post_id':1,'title':'A complete guide','url':'https://www.youtube.com/watch?v=abcdefghijk','channel_id':CHANNEL,'status':'draft','owner_verified':True,'public_verified':True}
            write(state/'extended-catalog.json',{'videos':{'one':guide}});self.assertEqual(public_guides(state),[]);self.assertIsNone(outro_target({'extended_video':guide}))
            guide['status']='published';write(state/'extended-catalog.json',{'videos':{'one':guide}})
            target=related_guide(state,{'post_id':1});self.assertEqual(outro_target({'extended_video':target})['url'],guide['url'])
            self.assertIsNone(related_guide(state,{'post_id':2}));self.assertEqual(related_guide(state,{'post_id':2,'extended_post_id':1})['url'],guide['url'])
            guide['owner_verified']=False;write(state/'extended-catalog.json',{'videos':{'one':guide}});self.assertEqual(public_guides(state),[])
            (state/'extended-catalog.json').write_text('{broken');self.assertEqual(public_guides(state),[])
    def test_explanatory_routing_matrix_includes_override_and_paused_rules(self):
        from extended_video import expected_route
        self.assertEqual(expected_route('on',False),'VPN');self.assertEqual(expected_route('off',True),'Sin VPN')
        self.assertEqual(expected_route('default',False),'Sin VPN');self.assertEqual(expected_route('default',True),'VPN')
        self.assertEqual(expected_route('on',True,True),'Sin VPN')
        with self.assertRaises(ValueError):expected_route('unknown',True)

class VideoReference(unittest.TestCase):
    def reference(self,content,url='https://www.tiktok.com/@datogedon/video/12345'):
        import runpy
        return runpy.run_path(str(Path(__file__).resolve().parents[1]/'editorial/link-video.py'))['reference'](content,url)
    def test_reference_preserves_sources_and_is_idempotent(self):
        body='<p>Original</p><h2>Fuentes</h2><ul><li>Source</li></ul>'
        result=self.reference(body)
        self.assertTrue(result.endswith('<h2>Fuentes</h2><ul><li>Source</li></ul>'))
        self.assertEqual(self.reference(result),result)
        self.assertIn('<p>Original</p>',result)
    def test_reference_rejects_other_accounts_and_ambiguous_markers(self):
        for url in ['https://www.tiktok.com/@other/video/123','https://www.tiktok.com/@datogedon/video/123?x=1','https://example.invalid/video/123']:
            with self.assertRaises(ValueError):self.reference('Original',url)
        with self.assertRaises(ValueError):self.reference('<!-- datogedon-video:start -->')
    def test_cross_platform_references_preserve_each_other_and_sources(self):
        body='<p>Original</p><h2>Fuentes</h2><p>Source</p>'
        urls=['https://www.tiktok.com/@datogedon/video/12345','https://www.youtube.com/shorts/iug5hEtAbL0','https://www.instagram.com/datogedon/reel/DgLbn82IKew/']
        for url in urls:body=self.reference(body,url)
        for url in urls:
            self.assertEqual(body.count(url),1)
            self.assertEqual(self.reference(body,url),body)
        self.assertTrue(body.endswith('<h2>Fuentes</h2><p>Source</p>'))
    def test_reference_rejects_conflicting_video_and_host_spoofing(self):
        body=self.reference('Original','https://www.youtube.com/shorts/iug5hEtAbL0')
        for url in ['https://www.youtube.com/shorts/aaaaaaaaaaa','https://www.youtube.com.evil.test/shorts/iug5hEtAbL0','https://www.youtube.com/shorts/iug5hEtAbL0?x=1','https://www.instagram.com/other/reel/abc/']:
            with self.assertRaises(ValueError):self.reference(body,url)
        with self.assertRaises(ValueError):self.reference('<!-- datogedon-video:end --><!-- datogedon-video:start -->')
    def test_extended_guide_preserves_the_existing_short_and_other_platforms(self):
        short='https://www.youtube.com/shorts/iug5hEtAbL0';guide='https://www.youtube.com/watch?v=abcdefghijk'
        body=self.reference('<p>Original</p><h2>Fuentes</h2><p>Source</p>',short)
        body=self.reference(body,guide);self.assertIn(short,body);self.assertIn(guide,body);self.assertIn('Ver la guía completa en YouTube',body)
        self.assertEqual(self.reference(body,guide),body);self.assertTrue(body.endswith('<h2>Fuentes</h2><p>Source</p>'))

class ConcreteEditorialPolicy(unittest.TestCase):
    def sample(self):
        from editorial_policy import article_hash
        case={
            'problem':'Un registro sin usuario impedía abrir el listado del panel.',
            'change':'La vista comprueba el usuario antes de construir el enlace.',
            'mechanism':'Al faltar la relación conserva la fila y muestra texto.',
            'result':'La prueba local pasó con la fila huérfana y con la completa.',
            'takeaway':'El listado conservó la fila aunque el usuario ya no existía.'}
        post={'id':9,'title':{'raw':'Un registro no debe derribar todo el panel'},'excerpt':{'raw':'Un caso concreto'},'content':{'raw':'<p>'+ ' '.join(case.values())+'</p>'}}
        review={'version':2,'post_id':9,'article_sha256':article_hash(post),'case':case,'human_decision':'La persona fijó el alcance de la reparación y sus condiciones.','ai_decision':'El asistente eligió condicionar el enlace antes de crearlo.','verification_limit':'La observación proviene de una prueba local, no de producción.','evidence_refs':['synthetic-session:event-1'],'case_sequence':[case['change'],case['takeaway']],'artifact_kind':'steps','artifact_excerpt':case['mechanism']}
        return post,review
    def test_review_binds_actual_article_and_rejects_changed_copy(self):
        from editorial_policy import review_problems
        post,review=self.sample()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write(root/'private/editorial-reviews/9.json',review)
            self.assertEqual(review_problems(post,root),[])
            post['content']['raw']+='<p>Otro resultado.</p>'
            self.assertIn('revisión no corresponde a esta versión del artículo',review_problems(post,root))
    def test_claims_and_steps_cannot_live_only_in_private_review(self):
        from editorial_policy import review_problems
        post,review=self.sample();review['case']['result']='Se arregló el incidente según una afirmación que el texto no explica.'
        review['case_sequence']=['Este paso solo aparece en el manifiesto privado.','Este segundo tampoco se entrega al lector.']
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write(root/'private/editorial-reviews/9.json',review);issues=review_problems(post,root)
            self.assertTrue(any('result' in p for p in issues));self.assertIn('la secuencia del caso no aparece en el artículo',issues)
    def test_narrative_case_needs_no_reader_tasks_and_legacy_reviews_still_load(self):
        from editorial_policy import review_problems
        post,review=self.sample()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);write(root/'private/editorial-reviews/9.json',review)
            self.assertEqual(review_problems(post,root),[])
            review['reader_steps']=review.pop('case_sequence')
            write(root/'private/editorial-reviews/9.json',review)
            self.assertEqual(review_problems(post,root),[])
    def test_no_story_requires_broad_fresh_review(self):
        from editorial_policy import desk_problems
        since='2026-12-04T06:00:00-06:00'
        self.assertTrue(desk_problems({'reviewed_at':since,'coverage_lanes_reviewed':['frameworks']},True,since))
        self.assertEqual(desk_problems({'reviewed_at':since,'coverage_lanes_reviewed':['ai','mobile','tools','frameworks']},True,since),[])
        self.assertTrue(desk_problems({'reviewed_at':'2026-12-03T06:00:00-06:00','coverage_lane':'ai'},False,since))
    def test_short_case_requires_spoken_payoff_and_mechanism(self):
        from editorial_policy import case_problems
        post,review=self.sample();self.assertEqual(case_problems(review['case'],post['content']),[])
        narration=post['content']['raw'].replace(review['case']['mechanism'],'')
        self.assertTrue(any('mechanism' in p for p in case_problems(review['case'],narration)))
        from video import validate
        with self.assertRaisesRegex(ValueError,'mecanismo|mechanism|problem'):
            validate({'editorial_policy_version':2,'series_title':'Experiencias con IA','scenes':[],'editorial':{}})

class PublishingRecovery(unittest.TestCase):
    def test_short_complete_video_is_accepted_without_padding(self):
        from video import validate_duration
        for seconds in [0.1,19.7,20,150]:self.assertEqual(validate_duration(seconds),seconds)
        for seconds in [0,-1,150.01,float('nan'),float('inf')]:
            with self.subTest(seconds=seconds),self.assertRaises(ValueError):validate_duration(seconds)

    def test_health_can_read_while_a_real_publication_holds_its_lock(self):
        import cycles
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{});(root/'wp-mcp-transport.py').write_text('# synthetic transport')
            current=datetime(2026,12,5,6,tzinfo=TZ);observed=[]
            def execute_locked(*args):
                report=cycles.run(root,'news',health=True);observed.append(report)
                self.assertNotEqual(report.get('stage'),'busy');self.assertTrue(report['healthy']);return 0
            with patch('cycles.now',return_value=current),patch('cycles.execute',side_effect=execute_locked),patch('cycles.notify'):
                self.assertEqual(cycles.run(root,'news')['status'],'completed')
            self.assertEqual(len(observed),1)
            self.assertEqual(read(root/'private/cycles.json')['2026-12-05:news:0600']['status'],'completed')

    def test_health_flags_partial_publications(self):
        import cycles
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);write(root/'editorial-config.json',{});write(root/'private/cycles.json',{'2026-12-05:news:0600':{'status':'partial'}})
            with patch('cycles.now',return_value=datetime(2026,12,5,6,20,tzinfo=TZ)),patch('cycles.notify'):
                result=cycles.run(root,'news',True)
            self.assertFalse(result['healthy']);self.assertEqual(result['issues'][0]['status'],'partial')

    def test_media_failure_resumes_without_a_second_article_or_writer(self):
        from argparse import Namespace
        from runtime import success_path
        from media_pipeline import problems
        for failure in ['render','distribution']:
            with self.subTest(failure=failure),tempfile.TemporaryDirectory() as directory:
                root=Path(directory);config={'video':{'enabled':True,'state_dir':str(root/'videos'),'distribution':{'enabled':True}}};write(root/'editorial-config.json',config)
                write(root/'private/cycle-context.json',{'key':'2026-12-05:news:0600','mode':'news'})
                write(success_path(root),{'date':'2026-12-05','post_ids':[22],'media_pending':True})
                post={'id':22,'status':'publish','link':'https://example.invalid/story','featured_media':0}
                brief=VideoDrafts().brief()
                brief.update(post_id=22,article_url=post['link'],audience_hook='Esto le interesa a editores porque ahora pueden comparar los contadores.')
                write(root/'private/video-brief-22.json',brief)
                class WP:
                    def __init__(self,*args):pass
                    def get(self,path):return post,1
                args=Namespace(force=False,health=False,verify_only=False,collect_only=False,credentials=Path('unused'))
                ready={'post_id':22,'status':'ready_for_review'}
                with patch('runtime.now',return_value=datetime(2026,12,5,6,20,tzinfo=TZ)),patch('runtime.WordPress',WP),patch('runtime.collect') as collector,patch('runtime.subprocess.Popen') as writer,patch('media_pipeline.notify'),patch('runtime.notify'),patch('social.wake',return_value=True),contextlib.redirect_stdout(io.StringIO()):
                    render_result={'post_id':22,'status':'failed'} if failure=='render' else ready
                    with patch('video.enqueue',return_value=render_result),patch('social.enqueue',side_effect=RuntimeError('synthetic')):
                        self.assertEqual(execute(root,args),1)
                    self.assertEqual(read(root/'daily-status.json')['status'],'partial');self.assertTrue(read(success_path(root))['media_pending'])
                    with patch('video.enqueue',return_value=ready) as render,patch('social.enqueue',return_value={'platforms':{'youtube':{},'tiktok':{},'instagram':{}}}) as distribute:
                        self.assertEqual(execute(root,args),0);self.assertEqual(render.call_count,1);self.assertEqual(distribute.call_count,1)
                    self.assertEqual(read(root/'daily-status.json')['status'],'ok');self.assertFalse(read(success_path(root))['media_pending'])
                    collector.assert_not_called();writer.assert_not_called()

    def test_health_schedule_does_not_share_the_publication_minute(self):
        import importlib.util
        spec=importlib.util.spec_from_file_location('installer',Path(__file__).resolve().parents[1]/'editorial/install-mac.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        news=module.plist('news',Path('/synthetic'),'/python',Path('/cycles'),[7,8],mode='news')
        health=module.plist('health',Path('/synthetic'),'/python',Path('/cycles'),[7,8],health=True)
        self.assertEqual([x['Minute'] for x in news['StartCalendarInterval']],[0,0]);self.assertEqual([x['Minute'] for x in health['StartCalendarInterval']],[5,5])

class NoStoryContract(unittest.TestCase):
    def test_current_keyed_and_legacy_flat_reviews_are_verified(self):
        from runtime import verify_no_story
        key='2026-12-05:news:0900';review={'cycle_key':key,'status':'no_story','reason':'No extraordinary event after reviewing sources.','reviewed_at':'2026-12-05T09:37:00-06:00'}
        for queue,status in [({'evidence_review':{key:review}},{'editorial':review}),({'evidence_review':review},review)]:
            self.assertEqual(verify_no_story(queue,status,{'key':key},'2026-12-05T15:35:00+00:00'),review)
    def test_stale_wrong_cycle_and_blocked_reviews_are_not_success(self):
        from runtime import verify_no_story
        key='2026-12-05:news:0900';review={'cycle_key':key,'status':'no_story','reason':'Sources reviewed','reviewed_at':'2026-12-05T09:37:00-06:00'}
        with self.assertRaises(RuntimeError):verify_no_story({'evidence_review':{key:review}},{'status':'blocked','editorial':review},{'key':key},'2026-12-05T15:35:00+00:00')
        for bad in [dict(review,reviewed_at='2026-12-05T08:00:00-06:00'),dict(review,cycle_key='other'),dict(review,status='blocked'),{'reason':'Missing evidence'}]:
            with self.subTest(bad=bad),self.assertRaises(RuntimeError):verify_no_story({'evidence_review':{key:bad}},{'editorial':review},{'key':key},'2026-12-05T15:35:00+00:00')

if __name__=='__main__':unittest.main()
