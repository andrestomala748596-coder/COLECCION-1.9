import json, os, base64, hashlib, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from anime import category_allowed, fetch, catalog, process, AESGCM

def url(i):
    return f'https://p{i}.example:8080/get.php?username=u&password=p%2B{i}&type=m3u_plus'

def fake(base,auth,action,**params):
    if action=='get_vod_categories':
        return [{'category_id':i,'category_name':s} for i,s in enumerate(['Animación','LAT | Anime HD','Series Anime'])]
    assert action=='get_vod_streams' and params=={'category_id':'1'}
    return [dict(category_id=i,stream_type='movie',stream_id=n,name=t,container_extension='mkv')
            for n,(i,t) in enumerate([(1,'Zeta'),(1,'Ángel'),(0,'Otra')])]

class Test(unittest.TestCase):
    def test_filter(self):
        for text in ['ANIME','Películas • Animé','Animes 4K','Anime Latino','Crunchyroll','VOD | CRUNCHY ROLL HD']: self.assertTrue(category_allowed(text))
        for text in ['Series Anime','Animación','Anime y animacion','Animation','Animados','Crunchyroll Series','Cinema','Animeland']: self.assertFalse(category_allowed(text))
    def test_only_requested_categories(self):
        calls=[]
        def api(base, auth, action, **params):
            calls.append((action,params))
            if action=='get_vod_categories':
                return [dict(category_id=i,category_name=n) for i,n in [
                    (0,'Anime'),(9,'Drama'),(10,'Animación'),(11,'Crunchyroll'),
                    (12,'LAT • Anime'),(13,'Series'),(14,'Anime y Animación'),(11,'Crunchyroll')]]
            cid=params['category_id']
            return [dict(category_id=cid,stream_id=1,name='Nube '+cid),
                    dict(category_id=9,stream_id=3,name='Anime Crunchyroll')]
        self.assertEqual([x['TITULO'] for x in catalog([url(1)],api)],['Nube 11','Nube 12'])
        self.assertEqual(calls,[('get_vod_categories',{}),('get_vod_streams',{'category_id':'11'}),
                               ('get_vod_streams',{'category_id':'12'})])
        for action,params in [('get_vod_streams',{}),('get_vod_streams',{'category_id':'0'}),
                              ('get_series',{}),('get_live_streams',{})]:
            self.assertRaises(ValueError,fetch,'https://invalid.example',{},action,**params)
    def test_no_category_no_streams(self):
        def api(base,auth,action,**params):
            self.assertEqual(action,'get_vod_categories')
            return [dict(category_id=7,category_name='Animación')]
        self.assertEqual(catalog([url(1)],api),[])
    def test_merge(self):
        items=catalog([url(i) for i in range(4)],fake)
        self.assertEqual([m['TITULO'] for m in items],['Ángel','Zeta'])
        self.assertEqual(len(items[0]['URLS']),4)
        self.assertEqual(items[0]['URLS'][0],'https://p0.example:8080/movie/u/p%2B0/1.mkv')
        self.assertRaises(ValueError,catalog,[url(i) for i in range(5)],fake)
    def test_clients(self):
        master=os.urandom(32)
        with tempfile.TemporaryDirectory() as d, patch('anime.catalog',side_effect=lambda links:catalog(links,fake)):
            for i in (1,2):
                key=os.urandom(32)
                cid=hashlib.sha256(key).hexdigest()
                p=Path(d)/cid/'solicitud.enc'
                p.parent.mkdir()
                rev=os.urandom(12)
                cfg=json.dumps(dict(lists=[url(i)],key=key.hex())).encode()
                p.write_bytes(base64.b64encode(rev+AESGCM(master).encrypt(rev,cfg,cid.encode())))
                process(p,master)
                out=p.with_name('Anime.enc').read_bytes()
                self.assertNotIn(b'example',out)
                aad=cid.encode()+rev
                body=AESGCM(key).decrypt(out[12:24],out[24:],aad)
                self.assertIn(f'p{i}.example',body.decode())
                self.assertNotIn(f'p{3-i}.example',body.decode())
                if i==2: self.assertRaises(Exception,AESGCM(prev).decrypt,out[12:24],out[24:],aad)
                prev=key
