import json, os, base64, hashlib, tempfile, unittest
from pathlib import Path

from anime import category_allowed, fetch, catalog, process, AESGCM

def url(i):
    return f'https://p{i}.example:8080/get.php?username=u&password=p%2B{i}&type=m3u_plus'

def fake(base,auth,action,**params):
    if action=='account': return {'user_info':{'auth':1,'exp_date':'2208988800','status':'Active'}}
    if action=='get_vod_info': return {'info':{'plot':'Ficha '+params['vod_id'],'movie_image':'cover','backdrop_path':['wall']}}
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
            if action=='get_vod_info': return fake(base,auth,action,**params)
            cid=params['category_id']
            return [dict(category_id=cid,stream_id=cid,name='Nube '+cid),
                    dict(category_id=9,stream_id=3,name='Anime Crunchyroll')]
        self.assertEqual([x['TITULO'] for x in catalog([url(1)],api)],['Nube 11','Nube 12'])
        self.assertEqual(calls,[('get_vod_categories',{}),('get_vod_streams',{'category_id':'11'}),
                               ('get_vod_info',{'vod_id':'11'}),('get_vod_streams',{'category_id':'12'}),('get_vod_info',{'vod_id':'12'})])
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
        with tempfile.TemporaryDirectory() as d:
            for i in (1,2):
                key=os.urandom(32)
                cid=hashlib.sha256(key).hexdigest()
                p=Path(d)/cid/'solicitud.enc'
                p.parent.mkdir()
                rev=os.urandom(12)
                cfg=json.dumps(dict(lists=[url(i)],key=key.hex())).encode()
                p.write_bytes(base64.b64encode(rev+AESGCM(master).encrypt(rev,cfg,cid.encode())))
                process(p,master,api=fake)
                out=p.with_name('Anime.enc').read_bytes()
                self.assertNotIn(b'example',out)
                aad=cid.encode()+rev
                body=AESGCM(key).decrypt(out[12:24],out[24:],aad)
                self.assertIn(f'p{i}.example',body.decode())
                self.assertNotIn(f'p{3-i}.example',body.decode())
                if i==2: self.assertRaises(Exception,AESGCM(prev).decrypt,out[12:24],out[24:],aad)
                prev=key
    def test_sequence(self):
        master,key,rev=os.urandom(32),os.urandom(32),os.urandom(12)
        cid=hashlib.sha256(key).hexdigest()
        cfg=json.dumps(dict(name='David',lists=[url(i) for i in (1,2,3)],key=key.hex())).encode()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/cid
            root.mkdir()
            p=root/'solicitud.enc'
            p.write_bytes(base64.b64encode(rev+AESGCM(master).encrypt(rev,cfg,cid.encode())))
            folder=root/'David'
            log=[]
            def api(base,auth,action,**args):
                i=int(auth['password'][-1])
                log.append((i,action))
                if i==3:
                    self.assertEqual(action,'account')
                    return {'user_info':{'exp_date':'100','auth':1}}
                if action=='get_vod_categories':
                    self.assertTrue((folder/'URLs.txt').exists())
                    if i==2: self.assertTrue((folder/'Lista-01.json.enc').is_file())
                return fake(base,auth,action,**args)
            process(p,master,api=api)
            self.assertEqual(log,[(i,'account') for i in (1,2,3)]+[(i,a) for i in (1,2) for a in
                ('get_vod_categories','get_vod_streams','get_vod_info','get_vod_info')])
            self.assertIn('2040-01-01',(folder/'URLs.txt').read_text())
            self.assertFalse((folder/'Lista-03.json.enc').exists())
            for file in folder.iterdir(): self.assertNotIn(b'example',file.read_bytes())
            data=(root/'Anime.enc').read_bytes()
            m=json.loads(AESGCM(key).decrypt(data[12:24],data[24:],cid.encode()+rev))[0]
            self.assertEqual((m['SINOPSIS'],m['PORTADA'],m['BACKDROP'],len(m['URLS'])),('Ficha 1','cover','wall',2))
