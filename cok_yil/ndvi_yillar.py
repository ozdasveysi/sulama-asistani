"""2018–2026: tarlanın her bulutsuz Sentinel-2 görüntüsündeki ortalama NDVI ve NDMI değeri. Çıktı: ndvi_yillar.json"""
import sys,json,numpy as np; sys.path.insert(0,'.')
from asistan import ortak, uydu
t=ortak.ayar_oku('tarla.json')
out={}
for y in range(2018,2027):
    iz,g=uydu.indeksler(t,f"{y}-03-15",f"{y}-10-31","onbellek")
    m=iz.maske
    out[y]=[(x['tarih'],float(np.nanmean(x['ndvi'][m])),float(np.nanmean(x['ndmi'][m]))) for x in g]
    print(y,len(out[y]),flush=True)
    json.dump(out,open('cok_yil/ndvi_yillar.json','w'))
