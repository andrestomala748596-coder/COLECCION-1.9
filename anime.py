"""AJ-PLAY. Solo VOD de Anime, sin persistir respuestas ni URLs en claro."""
import base64, hashlib, ipaddress, json, os, re, socket, unicodedata
from pathlib import Path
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
    if action == 'get_vod_categories':
        if params: raise ValueError('unexpected parameters')
    elif action == 'get_vod_streams':
        if set(params) != {'category_id'} or not re.fullmatch(r'[1-9][0-9]*',str(params['category_id'])):
            raise ValueError('category required')
    else:
        raise ValueError('unsupported action')
    query = urlencode(dict(**auth, action=action, **params))
    host = urlsplit(base).hostname
    addresses = socket.getaddrinfo(host, None)
    if not addresses or any(not ipaddress.ip_address(a[4][0]).is_global for a in addresses):
        raise ValueError('host')
    req = Request(base+'/player_api.php?'+query, headers={'User-Agent':'AJ-PLAY/1.0','Accept':'application/json'})
    with build_opener(NoRedirect).open(req,timeout=25) as r:
        body = r.read(32*1024*1024+1)
        if len(body)>32*1024*1024: raise ValueError('size')
        result = json.loads(body)
        if not isinstance(result,list): raise ValueError('response')
        return result

def movies(link, api):
    u = urlsplit(link)
    if u.scheme not in ('http','https') or not u.hostname or u.username is not None or not u.path.endswith('/get.php'):
        raise ValueError('URL')
    base = u.scheme+'://'+u.netloc+u.path[:-8]
    params = parse_qs(u.query)
    auth = {k:params[k][0] for k in ('username','password')}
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
            url = base+'/movie/'+'/'.join(quote(x,safe='') for x in (auth['username'],auth['password'],sid))+'.'+ext
            def field(*keys):
                for k in keys:
                    x=v.get(k)
                    if isinstance(x,list): x=next(iter(x),'')
                    if x: return str(x).strip()
                return ''
            yield dict(CATEGORIA='ANIME',TMDB_ID=field('tmdb_id','tmdb'),ID_VIDEO=sid,PLATAFORMA='XTREAM',
                       TITULO=title,FECHA=field('release_date','releasedate','year'),PORTADA=field('stream_icon','cover'),
                       BACKDROP=field('backdrop_path','backdrop'),GENERO=field('genre') or 'Anime',RATING=field('rating'),
                       DURACION=field('duration'),FRASE_PROMOCIONAL=field('tagline'),SINOPSIS=field('plot','description'),
                       ACTORES=field('cast','actors'),DIRECTOR=field('director'),TRAILER=field('youtube_trailer'),
                       URLS=[url],METODO='XTREAM')

def catalog(links, api=fetch):
    if not isinstance(links,list) or len(links)>4: raise ValueError('limit')
    merged={}
    for link in dict.fromkeys(links):
        for m in movies(link,api):
            prev=merged.setdefault(m['TITULO'],m)
            if prev is not m:
                for k,x in m.items():
                    if not prev[k]: prev[k]=x
                if m['URLS'][0] not in prev['URLS']: prev['URLS'].extend(m['URLS'])
    return sorted(merged.values(),key=lambda m:(normal(m['TITULO']),m['TITULO']))

def process(path,master,force=False):
    cid=path.parent.name
    if not re.fullmatch('[a-f0-9]{64}',cid): raise ValueError('folder')
    data=base64.b64decode(path.read_text().strip(),validate=True)
    rev=data[:12]
    out=path.with_name('Anime.enc')
    if not force and out.exists() and out.read_bytes()[:12]==rev: return
    cfg=json.loads(AESGCM(master).decrypt(rev,data[12:],cid.encode()))
    key=bytes.fromhex(cfg['key'])
    if len(key)!=32 or hashlib.sha256(key).hexdigest()!=cid: raise ValueError('key')
    items=catalog(cfg['lists'])
    if cfg['lists'] and not items: raise ValueError('no anime')
    iv=os.urandom(12)
    raw=json.dumps(items,ensure_ascii=False,separators=(',',':')).encode()
    encrypted=AESGCM(key).encrypt(iv,raw,cid.encode()+rev)
    tmp=out.with_suffix('.tmp')
    tmp.write_bytes(rev+iv+encrypted)
    tmp.replace(out)
    print(cid[:10],len(items),'películas')

if __name__=='__main__':
    master=os.environ.get('ANIME_MASTER','').strip()
    if not re.fullmatch('[a-fA-F0-9]{64}',master): raise SystemExit('Configura ANIME_MASTER')
    target=os.getenv('CLIENTE','').strip()
    failed=False
    found=False
    for p in sorted(Path('clientes').glob('*/solicitud.enc')):
        if target and p.parent.name!=target: continue
        found=True
        try: process(p,bytes.fromhex(master),bool(target))
        except Exception as e:
            print(p.parent.name[:10],type(e).__name__,'Revisar clave, listas y categorías VOD.')
            failed=True
    if failed or (target and not found): raise SystemExit(1)
