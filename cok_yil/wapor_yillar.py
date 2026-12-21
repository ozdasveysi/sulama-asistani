"""2018–2026: her yıl modeli o yılın gerçek NDVI'sı ve havasıyla çalıştırıp FAO WaPOR v3 ile karşılaştırır."""
import sys, json, datetime as dt, numpy as np
sys.path.insert(0, '.')
from asistan import model, hava, ortak
from gecmis_sezon import wapor_dogrula
sys.path.insert(0, 'cok_yil')
from analiz import takvim

t = ortak.ayar_oku('tarla.json')
Y = json.load(open('cok_yil/ndvi_yillar.json'))
H = 'ornek/hava_batman_2018_2026.json'
sonuc = {}
for y in range(2018, 2027):
    pts = Y[str(y)]
    ekim, hasat, son = takvim(pts, y)
    t0 = f"{y}-04-01"
    hv = hava.gunluk(0, 0, t0, f"{y}-10-31", dosya=H)
    gun = [(model.gun_no(a, t0), n) for a, n, _ in pts]
    nd = np.interp(np.arange(len(hv)), [g for g, _ in gun], [n for _, n in gun])
    a = dict(t, ekim=str(ekim), hasat=str(hasat), son_sulama=str(son))
    o = model.su_dengesi(nd, hv, a, t0)
    w = wapor_dogrula(a, {"t0": t0}, o["eta"])
    sonuc[y] = w
    print(y, ekim, hasat, f"WaPOR {w['wapor_mm']:.0f} model {w['model_mm']:.0f} "
          f"({100*(w['model_mm']/w['wapor_mm']-1):+.0f}%) r={w['r']:.2f} rmse={w['rmse']:.2f} n={len(w['satirlar'])}", flush=True)
json.dump(sonuc, open('cok_yil/wapor_yillar.json', 'w'), indent=1)
