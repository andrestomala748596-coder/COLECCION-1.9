"""AJ-PLAY. Solo VOD de Anime, sin persistir respuestas ni URLs en claro."""
import base64, hashlib, ipaddress, json, os, re, socket, unicodedata
from pathlib import Path
from datetime import datetime, timezone
import time, subprocess
from urllib.parse import urlsplit, parse_qs, urlencode, quote
from urllib.request import build_opener, HTTPRedirectHandler, Request
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

def normal(s):
    return ''.join(c for c in unicodedata.normalize('NFKD', str(s).casefold())
                   if not unicodedata.combining(c))

def category_allowed(category_name):
    # Solo nombres de categorías VOD. Jamás se clasifica por el título.
    name = normal(category_name)
    words = set(re.findall('[a-z]+', name))
    excluded = {'animacion','animaciones','animation','animations','animados',
                'animada','animadas','animacao','serie','series','seriesanime','hentai','xxx'}
    if words & excluded:
        return False
    return bool(words & {'anime','animes','animemovies','animepeliculas','japanime','crunchyroll'}
                or re.search(r'(?<![a-z])crunchy[ _-]+roll(?![a-z])', name))

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None

def fetch(base, auth, action, **params):
    if action in ('account','get_vod_categories'):
        if params: raise ValueError('unexpected parameters')
    elif action == 'get_vod_streams':
        if set(params) != {'category_id'} or not re.fullmatch(r'[1-9][0-9]*',str(params['category_id'])):
            raise ValueError('category required')
    elif action == 'get_vod_info':
        if set(params) != {'vod_id'} or not re.fullmatch('[0-9]+',str(params['vod_id'])):
            raise ValueError('vod_id required')
    else:
        raise ValueError('unsupported action')
    query = urlencode(auth if action == 'account' else dict(**auth, action=action, **params))
    host = urlsplit(base).hostname
    addresses = socket.getaddrinfo(host, None)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('host')
    req = Request(base+'/player_api.php?'+query, headers={'User-Agent':'AJ-PLAY/1.0','Accept':'application/json'})
    with build_opener(NoRedirect).open(req,timeout=25) as r:
        body = r.read(32*1024*1024+1)
        if len(body)>32*1024*1024: raise ValueError('size')
        result = json.loads(body)
        if not isinstance(result,dict if action in ('account','get_vod_info') else list): raise ValueError('response')
        return result

def connection(link):
    u = urlsplit(link)
    if u.scheme not in ('http','https') or not u.hostname or u.username is not None or not u.path.endswith('/get.php'):
        raise ValueError('URL')
    base = u.scheme+'://'+u.netloc+u.path[:-8]
    params = parse_qs(u.query)
    auth = {k:params[k][0] for k in ('username','password')}
    return base,auth

def expiry(link,api):
    base,auth=connection(link)
    info=api(base,auth,'account').get('user_info') or {}
    if str(info.get('auth','1'))!='1' or not info:
        return 'SIN ACCESO',False
    raw=info.get('exp_date')
    active=str(info.get('status','Active')).lower()=='active'
    if raw in (None,'','null','0',0):
        return 'SIN FECHA',active
    timestamp=int(raw)
    if timestamp>10**11: timestamp//=1000
    return datetime.fromtimestamp(timestamp,timezone.utc).isoformat(),active and timestamp>time.time()

def movies(link, api):
    base,auth=connection(link)
    seen=set()
    cats = api(base,auth,'get_vod_categories')
    if not cats: raise ValueError('empty')
    ids = dict.fromkeys(str(c.get('category_id','')) for c in cats if category_allowed(c.get('category_name','')))
    for cid in ids:
        if not re.fullmatch(r'[1-9][0-9]*',cid): continue
        rows = api(base,auth,'get_vod_streams',category_id=cid)
        if rows and not any(str(row.get('category_id','')) == cid for row in rows):
            raise ValueError('provider ignored category')
        for v in rows:
            if str(v.get('category_id',''))!=cid or v.get('stream_type','movie') not in ('movie','vod'): continue
            sid = str(v.get('stream_id',''))
            ext = str(v.get('container_extension') or 'mp4').lstrip('.')
            title = str(v.get('name') or v.get('title') or '').strip()
            if not title or not sid.isdecimal() or not re.fullmatch('[a-zA-Z0-9]{1,10}',ext): continue
            if sid in seen: continue
            seen.add(sid)
            try:
                detail=api(base,auth,'get_vod_info',vod_id=sid)
                extra=detail.get('info') or {}
                movie=detail.get('movie_data') or {}
                if not isinstance(extra,dict) or not isinstance(movie,dict): raise ValueError('metadata')
                if str(movie.get('stream_id',sid))!=sid: raise ValueError('wrong movie')
                if not extra: print('Ficha sin info, se conserva el listado')
                v={**v,**{k:x for obj in (movie,extra) for k,x in obj.items() if x not in (None,'',[],{})}}
            except (OSError,ValueError,TypeError,AttributeError):
                print('Ficha incompleta, se conserva el listado')
            url = base+'/movie/'+'/'.join(quote(x,safe='') for x in (auth['username'],auth['password'],sid))+'.'+ext
            def field(*keys):
                for k in keys:
                    x=v.get(k)
                    if isinstance(x,list): x=next(iter(x),'')
                    if x: return str(x).strip()
                return ''
            yield dict(CATEGORIA='ANIME',TMDB_ID=field('tmdb_id','tmdb'),ID_VIDEO=sid,PLATAFORMA='XTREAM',
                       TITULO=title,FECHA=field('release_date','releasedate','releaseDate','year'),PORTADA=field('movie_image','cover_big','cover','stream_icon'),
                       BACKDROP=field('backdrop_path','backdrop'),GENERO=field('genre') or 'Anime',RATING=field('rating'),
                       DURACION=field('duration','duration_secs'),FRASE_PROMOCIONAL=field('tagline'),SINOPSIS=field('plot','description','overview'),
                       ACTORES=field('cast','actors'),DIRECTOR=field('director'),TRAILER=field('youtube_trailer','trailer'),
                       URLS=[url],METODO='XTREAM')

def catalog(links, api=fetch):
    if not isinstance(links,list) or len(links)>4: raise ValueError('limit')
    return merge(movies(link,api) for link in dict.fromkeys(links))

def merge(groups):
    merged={}
    for group in groups:
        for m in group:
            prev=merged.setdefault(m['TITULO'],m)
            if prev is not m:
                for k,x in m.items():
                    if not prev[k]: prev[k]=x
                if m['URLS'][0] not in prev['URLS']: prev['URLS'].extend(m['URLS'])
    return sorted(merged.values(),key=lambda m:(normal(m['TITULO']),m['TITULO']))

def seal(master,raw,aad):
    iv=os.urandom(12)
    return iv+AESGCM(master).encrypt(iv,raw,aad)

def publish(folder):
    # Solo se ejecuta en el checkout de Actions, sin rutas recibidas del proveedor.
    def git(*args):
        subprocess.run(['git',*args],check=True)
    git('add','-A','--',str(folder))
    if subprocess.run(['git','diff','--cached','--quiet']).returncode==0: return
    git('commit','-m','Guardar avance de Anime VOD')
    for _ in range(3):
        git('pull','--rebase','origin','main')
        if subprocess.run(['git','push','origin','HEAD:main']).returncode==0: return
    raise RuntimeError('push')

def process(path,master,force=False,api=fetch,save=lambda folder:None):
    root=path.parent
    cid=root.name
    if not re.fullmatch('[a-f0-9]{64}',cid): raise ValueError('folder')
    data=base64.b64decode(path.read_text().strip(),validate=True)
    rev=data[:12]
    out=root/'Anime.enc'
    if not force and out.exists() and out.read_bytes()[:12]==rev: return
    cfg=json.loads(AESGCM(master).decrypt(rev,data[12:],cid.encode()))
    key=bytes.fromhex(cfg['key'])
    if len(key)!=32 or hashlib.sha256(key).hexdigest()!=cid: raise ValueError('key')
    links=cfg['lists']
    if not isinstance(links,list) or len(links)>4: raise ValueError('limit')
    name=re.sub(r'[^a-zA-Z0-9_-]+','-',str(cfg.get('name','Cliente'))).strip('-_')[:60] or 'Cliente'
    folder=root/name
    folder.mkdir(exist_ok=True)
    for old in [*root.glob('*/URLs.txt'),*root.glob('*/Lista-??.json.enc')]:
        old.unlink()
    def checkpoint():
        save(root)
        if base64.b64decode(path.read_text())[:12]!=rev:
            raise RuntimeError('assignment changed')
    aad=cid.encode()+rev
    records=[]
    failed=False
    for i,link in enumerate(dict.fromkeys(links),1):
        try: date,active=expiry(link,api)
        except Exception:
            date,active='ERROR',False
            failed=True
        token=base64.b64encode(seal(master,link.encode(),aad+bytes([i]))).decode()
        records.append(f"{i:02d}\t{token}\t{date}\t{int(active)}")
    txt=folder/'URLs.txt'
    txt.write_text('LISTA\tURL_AES_GCM\tVENCE_UTC\tACTIVA\n'+''.join(x+'\n' for x in records),encoding='utf8')
    checkpoint()
    groups=[]
    for row in txt.read_text(encoding='utf8').splitlines()[1:]:
        idx,token,date,active=row.split('\t')
        if active!='1': continue
        blob=base64.b64decode(token)
        link=AESGCM(master).decrypt(blob[:12],blob[12:],aad+bytes([int(idx)])).decode()
        try:
            items=catalog([link],api)
        except Exception as err:
            print('Lista',idx,'sin completar',type(err).__name__)
            failed=True
            continue
        payload=json.dumps(items,ensure_ascii=False,separators=(',',':')).encode()
        (folder/f'Lista-{idx}.json.enc').write_bytes(seal(master,payload,aad+idx.encode()))
        print('Lista',idx,len(items),'películas')
        checkpoint()
        groups.append(items)
    items=merge(groups)
    if failed and not items: raise RuntimeError('no valid response')
    raw=json.dumps(items,ensure_ascii=False,separators=(',',':')).encode()
    out.write_bytes(rev+seal(key,raw,aad))
    checkpoint()
    print(cid[:10],len(items),'películas')
    if failed: raise RuntimeError('partial catalog')


def process_plain(path, master=None, api=fetch, save=lambda folder:None):
    links=list(dict.fromkeys(line.strip() for line in path.read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith(('http://','https://'))))
    if not links: return False
    if len(links)>4: raise ValueError('limit')
    groups=[]
    for i,link in enumerate(links,1):
        connection(link)
        items=catalog([link],api)
        groups.append(items)
        print('Lista',i,len(items),'películas')
    items=merge(groups)
    root=next((p for p in path.parents if (p/'solicitud.enc').is_file()),None)
    if root is None or master is None:
        raise RuntimeError('No existe configuración de cifrado compatible para este cliente')
    cid=root.name
    data=base64.b64decode((root/'solicitud.enc').read_text().strip(),validate=True)
    cfg=json.loads(AESGCM(master).decrypt(data[:12],data[12:],cid.encode()))
    key=bytes.fromhex(cfg['key'])
    if len(key)!=32 or hashlib.sha256(key).hexdigest()!=cid: raise ValueError('key')
    rev=os.urandom(12)
    raw=json.dumps(items,ensure_ascii=False,separators=(',',':')).encode()
    (root/'Anime.enc').write_bytes(rev+seal(key,raw,cid.encode()+rev))
    save(root/'Anime.enc')
    print('Anime.enc guardado:',len(items),'películas')
    return True

if __name__=='__main__':
    master=os.environ.get('ANIME_MASTER','').strip()
    valid_master=bool(re.fullmatch('[a-fA-F0-9]{64}',master))
    target=os.getenv('CLIENTE','').strip()
    failed=False
    found=False
    plain_roots=set()
    for txt in sorted(Path('clientes').rglob('URLs.txt')):
        if target and target not in txt.parts: continue
        try:
            if process_plain(txt,bytes.fromhex(master) if valid_master else None,save=publish):
                found=True
                plain_roots.update(txt.parents)
        except Exception as e:
            print('Error lista:',type(e).__name__, 'No se pudo completar el catálogo')
            failed=True
            plain_roots.update(txt.parents)
    for p in sorted(Path('clientes').glob('*/solicitud.enc')):
        if plain_roots or p.parent in plain_roots: continue
        if not valid_master:
            print('Solicitud antigua requiere ANIME_MASTER')
            failed=True
            continue
        if target and p.parent.name!=target: continue
        found=True
        try: process(p,bytes.fromhex(master),bool(target),save=publish)
        except Exception as e:
            print(p.parent.name[:10],type(e).__name__,'Revisar clave, listas y categorías VOD.')
            failed=True
    if failed or (target and not found): raise SystemExit(1)
