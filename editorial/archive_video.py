"""Archivo local de cortos Datogedon. pack POST_ID --out DIR; verify PAQUETE;
restore PAQUETE --to DIR; render DIR short --out DIR."""
import argparse
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import wave

SCRIPT = Path(__file__).resolve()
PROJECT = SCRIPT.parents[1]
ENGINE = Path.home() / 'Projects/js/ts_datogedon_video'
MOVIES = Path.home() / 'Movies'
MEDIA = MOVIES / 'Datogedon'
AUDIT = Path.home() / 'claude-activity-audit'
STATE = AUDIT / 'videos'
PYTHON = Path.home() / '.local/share/datogedon-video/venv/bin/python'
RELEASES = Path.home() / '.local/share/datogedon-editorial/releases'
def require(condition, message):
    if not condition:
        raise ValueError(str(message))


def relative(name):
    path = Path(name)
    require(path.parts and not path.is_absolute() and all(not p.startswith('.') for p in path.parts), name)
    return path


def output(path):
    path = Path(path).expanduser().resolve()
    require(not any(path.is_relative_to(p.resolve()) for p in (MOVIES, AUDIT)), 'Destino protegido')
    require(not path.exists(), f'El destino ya existe: {path}')
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


def read(path):
    return json.loads(path.read_text())


def write(path, obj):
    path.write_text(json.dumps(obj, indent=2, ensure_ascii=False) + '\n')


def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()


def ffmpeg(*args):
    run('ffmpeg', '-nostdin', '-v', 'error', '-n', *args)


def copy(src, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(src, dest)


def info(path):
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return dict(bytes=path.stat().st_size, sha256=digest.hexdigest())


def files(root):
    for path in sorted(root.rglob('*')):
        require(not path.is_symlink(), f'Enlace inesperado: {path}')
        if path.is_file():
            yield path


def inventory(root):
    return [dict(ruta=str(p.relative_to(root)), **info(p)) for p in files(root)
            if p != root / 'files.json']


def repo(name, directory):
    if name == 'php_datogedon' and SCRIPT.parent.parent == RELEASES:
        require(re.fullmatch(r'[0-9a-f]{40}', SCRIPT.parent.name), 'Release inválido')
        return dict(repo=name, commit=SCRIPT.parent.name, rama=None, sucio=False)
    def git(*args):
        return run('git', '-C', directory, *args)
    return dict(repo=name, commit=git('rev-parse', 'HEAD'), rama=git('branch', '--show-current'),
                sucio=bool(git('status', '--porcelain')))


def encode(src, dest, wav, root):
    with wave.open(str(src)) as stream:
        rate, channels = stream.getframerate(), stream.getnchannels()
    dest.parent.mkdir(parents=True, exist_ok=True)
    if not dest.exists():
        ffmpeg('-i', src, '-c:a', 'libopus', '-b:a', '96k', dest)
    return dict(opus=str(dest.relative_to(root)), wav=str(wav), original=str(src),
                sha256_wav=info(src)['sha256'], sample_rate=rate, canales=channels)


def optional(path):
    return read(path) if path.is_file() else {}


def candidates(key, preferred):
    require(preferred.resolve().is_relative_to(MEDIA.resolve()), 'Salida fuera de Datogedon')
    folders = {preferred, *MEDIA.glob(key + '-*'), *MEDIA.glob('revisions/*/' + key + '-*')}
    for manifest in (MEDIA / 'review').rglob('manifest.json'):
        if str(optional(manifest).get('post_id')) == key:
            folders.add(manifest.parent)
    if preferred.is_relative_to(MEDIA / 'review'):
        folders.update(MEDIA.glob('review/*/' + preferred.name))
    review_globs = {'2254': ('remotion-laravel-rust-*',),
                    '2261': ('rust-tendencia-20261205','logos-transparentes-20261205/rust')}
    for pattern in review_globs.get(key, ()):
        folders.update((MEDIA/'review').glob(pattern))
    return sorted(p for p in folders if p.is_dir())


def probe(video):
    stream = json.loads(run('ffprobe', '-v', 'error', '-select_streams', 'v:0',
                            '-show_streams', '-of', 'json', video))['streams'][0]
    return dict(**info(video), frames=int(stream['nb_frames']), fps=stream['r_frame_rate'],
                duracion=float(stream['duration']), resolucion=[stream['width'], stream['height']])


def pack(key, out):
    require(re.fullmatch('[0-9]+', key), 'Se requiere post_id')
    job = read(STATE / 'distribution/outbox.json')['jobs'][key]
    preferred = Path(job['output'])
    folders = candidates(key, preferred)
    source = next((p for p in sorted(folders, key=lambda p: p != preferred)
                   if (p/'video.mp4').is_file() and info(p/'video.mp4')['sha256'] == job['video_sha256']), None)
    require(source, f'Sin coincidencia con outbox: {key}')
    dest = output(Path(out) / key)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        root = Path(tmp)/key
        root.mkdir()
        fmt, codes, versions = pack_files(root, key, source, folders, job)
        write(root/'regenerar.json', dict(schema=1, marca='Datogedon', pieza=key, formatos={'short':fmt},
              codigo=codes, herramientas=versions, notas=['Opus 96k con pérdida. Equivalencia audiovisual, no binaria.',
              'Los commits de codigo describen el entorno de archivo.']))
        write(root/'files.json', inventory(root))
        verify(root)
        root.rename(dest)
    return dict(paquete=str(dest))


def brief_path(key):
    return STATE/f'render-brief-{key}.json'


def probable_release(source, generation):
    # Fecha de creación del release en APFS, no mtime de los scripts copiados con copy2.
    timestamp = (source/'video.mp4').stat().st_mtime
    candidates = [(getattr(p.stat(), 'st_birthtime', float('inf')), p) for p in RELEASES.glob('*')
                  if re.fullmatch('[a-f0-9]{40}',p.name)]
    installed = [item for item in candidates if item[0] <= timestamp]
    if installed:
        path = max(installed)[1]
        module = path/'video_motion.py'
        if module.is_file() and generation in module.read_text():
            return path.name
    return None


def pack_files(root, key, source, folders, job):
    audio, entries, missing = [], [], []
    def resource(role, src, target, expected=None):
        target = relative(target)
        allowed = (MEDIA, STATE/'evidence', ENGINE, Path('/System/Library/Fonts/Supplemental'))
        require(src == brief_path(key) or any(src.resolve().is_relative_to(p.resolve()) for p in allowed),
                'Recurso fuera de los directorios editoriales')
        require(src.suffix.lower() in ('.png','.jpg','.jpeg','.webp','.svg','.json','.wav','.ttf','.txt')
                and not src.is_symlink(), 'Tipo de recurso inesperado')
        if not src.is_file():
            missing.append(str(src))
            return
        metadata = info(src)
        if expected and expected != metadata['sha256']:
            missing.append('Hash distinto: ' + str(src))
            return
        stored = Path('inputs') / (metadata['sha256'] + src.suffix.lower())
        if src.suffix.lower() == '.wav':
            stored = stored.with_suffix('.opus')
            audio.append(encode(src, root/stored, target, root))
        elif not (root/stored).exists():
            copy(src, root/stored)
        entries.append(dict(rol=role, ruta=str(stored), original=str(src), destino=str(target), **info(root/stored)))

    manifest = read(source/'manifest.json')
    for folder in folders:
        prefix = Path('short') if folder == source else Path('revisiones') / folder.relative_to(MEDIA)
        for src in files(folder):
            rel = src.relative_to(folder)
            if any(p.startswith('.') for p in rel.parts):
                continue
            name = prefix/rel
            if src.suffix.lower() == '.wav':
                audio.append(encode(src, root/name.with_suffix('.opus'), name, root))
            elif src.suffix.lower() != '.mp4':
                copy(src, root/name)
        m = optional(folder/'manifest.json')
        assets = list(m.get('visual_assets', []))
        cover = (m.get('cover') or {})
        if isinstance(cover, dict) and isinstance(cover.get('asset'), dict):
            assets.append(cover['asset'])
        brand = m.get('branding') or {}
        if isinstance(brand, dict) and brand.get('logo_path'):
            assets.append(dict(asset=brand['logo_path'], sha256=brand.get('logo_sha256')))
        for asset in assets:
            src = Path(asset['asset'])
            resource('imagen fuente', src, Path('fuentes')/prefix/src.name, asset.get('sha256'))
    motion = manifest.get('motion') or {}
    generation = motion.get('name') if isinstance(motion, dict) else motion
    video = probe(source/'video.mp4')
    reason = ('El motor actual usa entradas v2 y subtítulos animados; la publicación conserva el perfil v1.'
              if generation == 'editorial-entrances-v1' else 'Perfil de animación desconocido.')
    composition = None
    versions = dict(ffmpeg=run('ffmpeg','-version').splitlines()[0], python=sys.version.split()[0])
    codes = [repo('php_datogedon', PROJECT)]
    brief = brief_path(key)
    if brief.exists():
        resource('brief', brief, 'receta/brief.json')
    if generation == 'editorial-entrances-v2':
        reason = None
        composition = 'video_motion.encode'
        require(brief.exists() and read(brief)['post_id'] == manifest['post_id'], 'Falta brief correspondiente')
        require(sum(s['frame_count'] for s in manifest['timeline']) == video['frames'], 'Cronología distinta')
        require(all((source/relative(s['file'])).is_file() for s in manifest['timeline']), 'Falta tarjeta')
        require((source/'captions-display.json').is_file() and (source/'narration-mastered.wav').is_file(), 'Falta máster o subtítulos')
        font = Path('/System/Library/Fonts/Supplemental/Arial Bold.ttf')
        resource('tipografía', font, 'fonts'/Path(font.name))
        versions['pillow'] = run(PYTHON,'-c','import PIL; print(PIL.__version__)')
    elif not generation:
        generation = optional(source/'verification.json').get('engine') or manifest.get('engine') or 'desconocida'
        codes.append(repo('ts_datogedon_video', ENGINE))
        versions.update(node=run('node','-v'), remotion=read(ENGINE/'node_modules/remotion/package.json')['version'])
        props = optional(source/'remotion-props.json')
        public = []
        if props.get('audioSrc') and props.get('topic') in ('copilot','whatsapp','tsmc'):
            composition = 'DatogedonNewsShort'
            public = [relative(props['audioSrc']), Path('news')/relative(props['slug'])/'illustration-v2.png']
        elif key == '2345' and props:
            composition = 'DatogedonCryptoNews'
            public = [Path('news/crypto-20261208/narration.wav')]
        elif key == '2254':
            timeline = read(ENGINE/'src/timeline.json')
            segments = read(source/'segments.json')
            if all(timeline[k] == segments[k] for k in ('duration','segments')) and (
                    read(source/'captions-aligned.json') == read(ENGINE/'src/captions.json')):
                composition = 'LaravelRust'
                public = [Path('audio/narration.wav'),Path('evidence/laravel-announcement.png')]
        elif key == '2261':
            review = MEDIA/'review/logos-transparentes-20261205/rust'
            if info(review/'video-con-logo-transparente.mp4')['sha256'] == video['sha256']:
                composition = 'DatogedonRustTrend'
                resource('props',review/'remotion-props.json','short/remotion-props.json')
                public = [Path('trends/rust-20261205')/f for f in ('anthropic-heading.png','narration.wav')]
        elif key == '2298':
            review = MEDIA/'review/rust-fever-20261206'
            if info(review/'video.mp4')['sha256'] == video['sha256']:
                composition = 'DatogedonRustFever'
                resource('props',review/'remotion-props.json','short/remotion-props.json')
                public = [p.relative_to(ENGINE/'public') for p in (ENGINE/'public/reports/rust-fever-20261206').iterdir() if p.is_file()]
        reason = 'Sin props o cronología verificables para la revisión publicada.'
        if composition:
            for name in ('Arial.ttf','Arial Bold.ttf'):
                resource('tipografía', Path('/System/Library/Fonts/Supplemental')/name, Path('fonts')/name)
            for name in ('brand.json','components/logo-vectors.json','timeline.json','captions.json'):
                resource('configuración del motor',ENGINE/'src'/name,Path('engine/src')/name)
            # Algunas publicaciones sustituyeron el audio después de Remotion.
            ffmpeg('-i',source/'video.mp4','-map','0:a:0','-c:a','libopus','-b:a','96k',root/'short/mezcla-publicada.opus')
            count = len(missing)
            for rel in [*public, Path('audio/list-place-v1.wav')]:
                resource('recurso Remotion', ENGINE/'public'/rel, Path('public')/rel)
            reason = None if len(missing) == count else 'Faltan recursos de la composición'
    urls = {}
    for receipt in (optional(source/'automatic-distribution.json'),job):
        for platform, record in receipt.get('platforms',{}).items():
            if record.get('url'):
                urls[platform] = record['url']
    log = STATE/f'render-{key}.log'
    releases = sorted(set(re.findall(r'/releases/([0-9a-f]{40})/',log.read_text(errors='replace')))) if log.exists() else []
    statuses = {name: data.get('status') for name, data in job['platforms'].items()}
    fmt = dict(estados_outbox=statuses, mp4=video, renderer=generation, composicion=composition, regenerable=reason is None,
               motivo=reason, comando=[str(PYTHON),str(SCRIPT),'render','.','short','--out','../rerender'] if not reason else None,
               seleccionado=str(source), evidencia={'outbox':job['video_sha256']}, urls=urls,
               revisiones=[str(p.relative_to(MEDIA)) for p in folders if p != source],
               release_identificado=releases[0] if len(releases)==1 else None,
               release_probable=probable_release(source,generation) if motion else None,
               mezcla_final='short/mezcla-publicada.wav' if composition and not motion else None,
               entradas=entries, audio=audio, recursos_ausentes=missing)
    return fmt, codes, versions


def verify(root):
    require(read(root/'files.json') == inventory(root), 'Inventario distinto del contenido')
    for directory in root.rglob('*'):
        require(not directory.name.startswith('.'), 'Nombre oculto')
    for path in files(root):
        relative(path.relative_to(root))
        require(path.suffix.lower() not in ('.wav','.mp4'), 'Archivo prohibido')
    meta = read(root/'regenerar.json')
    require(meta['schema']==1 and meta['marca']=='Datogedon' and re.fullmatch('[0-9]+',meta['pieza']), 'Cabecera inválida')
    fmt = meta['formatos']['short']
    mp4 = fmt['mp4']
    require(mp4['sha256']==fmt['evidencia']['outbox'] and mp4['bytes']>0 and
            abs(mp4['duracion']*float(Fraction(mp4['fps']))-mp4['frames'])<1, 'Identidad o duración incoherente')
    manifest = read(root/'short/manifest.json')
    require(str(manifest['post_id'])==meta['pieza'] and
            (manifest.get('sha256') or manifest.get('video_sha256'))==mp4['sha256'], 'Manifiesto distinto')
    require(set(meta['formatos']) == {'short'} and re.fullmatch('[a-f0-9]{64}',mp4['sha256']),
            'Formato o SHA inválido')
    require(all(re.fullmatch('[0-9a-f]{40}',r['commit']) and isinstance(r['sucio'],bool)
                for r in meta['codigo']) and meta['codigo'][0]['repo']=='php_datogedon', 'Procedencia incompleta')
    destinations = {}
    for entry in fmt['entradas']:
        dest = relative(entry['destino'])
        require(dest.parts[0] in ('short','receta','fuentes','fonts','public','engine'), 'Destino inválido')
        require(dest not in destinations or destinations[dest]==entry['ruta'], 'Destinos contradictorios')
        destinations[dest] = entry['ruta']
        rel = relative(entry['ruta'])
        relative(entry['destino'])
        require(rel.parts[0]=='inputs' and all(entry[k]==v for k,v in info(root/rel).items()), 'Recurso inválido')
    for row in fmt['audio']:
        require(re.fullmatch('[0-9a-f]{64}',row['sha256_wav']), 'SHA WAV inválido')
        opus = relative(row['opus'])
        require(opus.suffix=='.opus' and (root/opus).is_file() and relative(row['wav']).suffix.lower()=='.wav'
                and row['canales']>0 and row['sample_rate']>0, 'Audio inválido')
    if fmt['regenerable']:
        if fmt['composicion'] == 'video_motion.encode':
            timeline = manifest['timeline']
            require(sum(s['frame_count'] for s in timeline)==mp4['frames'] and
                    all((root/'short'/relative(s['file'])).is_file() for s in timeline), 'Cronología incompleta')
            brief = read(root/destinations[Path('receta/brief.json')])
            require(len(brief['scenes'])==sum(s['file'].startswith('scene-') for s in timeline)
                    and str(brief['post_id'])==meta['pieza'], 'Brief incompatible')
            require(any(a['wav']=='short/narration-mastered.wav' for a in fmt['audio']) and
                    read(root/'short/captions-display.json')['captions'], 'Falta mezcla o subtítulos')
        else:
            require(fmt['renderer'].startswith('Remotion') and
                    (root/relative(fmt['mezcla_final']).with_suffix('.opus')).is_file(), 'Mezcla Remotion ausente')
            require(fmt['composicion']=='LaravelRust' or (root/'short/remotion-props.json').is_file() or
                    Path('short/remotion-props.json') in destinations, 'Faltan props')
    require(bool(fmt['comando'])==fmt['regenerable'] and bool(fmt['motivo'])!=fmt['regenerable'], 'Receta incoherente')
    return meta


def restore(root,to):
    fmt = verify(root)['formatos']['short']
    dest = output(to)
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)/'restaurado'
        copy(root/'regenerar.json',stage/'regenerar.json')
        for prefix in ('short','revisiones'):
            for src in files(root/prefix):
                if src.suffix != '.opus':
                    copy(src,stage/src.relative_to(root))
        for e in fmt['entradas']:
            if not e['ruta'].endswith('.opus'):
                copy(root/e['ruta'],stage/e['destino'])
        for a in fmt['audio']:
            wav = stage/a['wav']
            wav.parent.mkdir(parents=True,exist_ok=True)
            ffmpeg('-i',root/a['opus'],'-ar',str(a['sample_rate']),'-ac',str(a['canales']),wav)
        if fmt.get('mezcla_final'):
            mix = relative(fmt['mezcla_final'])
            ffmpeg('-i',root/mix.with_suffix('.opus'),stage/mix)
        stage.rename(dest)
    return dict(cwd=str(dest),comando=fmt['comando'])


def render(root,kind,out):
    fmt = read(root/'regenerar.json')['formatos'][kind]
    require(fmt['regenerable'],fmt['motivo'])
    dest = output(Path(out)/kind/'video.mp4')
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        stage = Path(tmp)
        if fmt['composicion']=='video_motion.encode':
            from video_motion import encode
            manifest = read(root/kind/'manifest.json')
            scenes = manifest['timeline']
            for name in {s['file'] for s in scenes} | {'narration-mastered.wav'}:
                copy(root/kind/relative(name),stage/relative(name))
            brief = read(root/'receta/brief.json')
            visuals = {f'scene-{i:02}.png':s['visual'] for i,s in enumerate(brief['scenes'])}
            data = {f'scene-{i:02}.png':s['visual_data'] for i,s in enumerate(brief['scenes'])}
            encode(stage,scenes,visuals,data,read(root/kind/'captions-display.json')['captions'])
        else:
            require(fmt['composicion'] in ('DatogedonNewsShort','DatogedonCryptoNews','DatogedonRustFever',
                                           'LaravelRust','DatogedonRustTrend'), 'Composición desconocida')
            engine = stage/'engine'
            shutil.copytree(ENGINE/'src',engine/'src')
            shutil.copytree(root/'engine/src',engine/'src',dirs_exist_ok=True)
            for name in ('package.json','tsconfig.json','remotion.config.ts'):
                copy(ENGINE/name,engine/name)
            modules = engine/'node_modules'
            modules.mkdir()
            for dep in (ENGINE/'node_modules').iterdir():
                if not dep.name.startswith('.'):
                    (modules/dep.name).symlink_to(dep, target_is_directory=dep.is_dir())
            props = root/kind/'remotion-props.json'
            options = [f'--props={props}'] if props.exists() else []
            browsers = sorted((ENGINE/'node_modules/.remotion').rglob('chrome-headless-shell'))
            browser = next((p for p in reversed(browsers) if p.is_file() and os.access(p, os.X_OK)), None)
            if browser:
                options.append(f'--browser-executable={browser}')
            run(ENGINE/'node_modules/.bin/remotion','render','src/index.ts',fmt['composicion'],stage/'visual.mp4',
                *options,f'--public-dir={root/"public"}','--muted','--crf=18','--concurrency=2',cwd=engine)
            ffmpeg('-i',stage/'visual.mp4','-i',root/relative(fmt['mezcla_final']),'-map','0:v:0','-map','1:a:0',
                   '-c:v','copy','-c:a','aac','-b:a','192k','-movflags','+faststart',stage/'video.mp4')
        actual = probe(stage/'video.mp4')
        require(all(actual[k]==fmt['mp4'][k] for k in ('frames','fps','resolucion')), 'Geometría del render distinta')
        os.link(stage/'video.mp4',dest)
    return dict(video=str(dest),**actual)


def main():
    subs = argparse.ArgumentParser()
    commands = subs.add_subparsers(dest='action', required=True)
    for name in ('pack', 'restore', 'verify', 'render'):
        parser = commands.add_parser(name)
        parser.add_argument('source')
        if name == 'render':
            parser.add_argument('kind', choices=('short',))
        if name != 'verify':
            parser.add_argument('--to' if name == 'restore' else '--out', required=True)
    args = subs.parse_args()
    root = Path(args.source).resolve()
    if args.action == 'pack':
        return pack(args.source, args.out)
    if args.action == 'verify':
        return dict(verificado=verify(root)['pieza'])
    if args.action == 'restore':
        return restore(root, args.to)
    return render(root, args.kind, args.out)


if __name__ == '__main__':
    try:
        print(json.dumps(main(), ensure_ascii=False))
    except (OSError, ValueError, KeyError, TypeError, RuntimeError, subprocess.CalledProcessError, wave.Error) as exc:
        print(json.dumps({'error': str(exc)}, ensure_ascii=False))
        sys.exit(1)
