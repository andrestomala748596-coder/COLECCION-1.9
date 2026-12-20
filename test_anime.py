import json, os, base64, hashlib, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from anime import anime, catalog, process, AESGCM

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
        for text in ['ANIME','Películas • Animé','Animes 4K','Anime Latino']: self.assertTrue(anime(text))
        for text in ['Series Anime','Animación','Anime y animacion','Animation','Animados','Cinema','Animeland']: self.assertFalse(anime(text))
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
