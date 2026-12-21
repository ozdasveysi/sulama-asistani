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

import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
W = np.array([r[1] for y in sonuc for r in sonuc[y]['satirlar']]); M = np.array([r[2] for y in sonuc for r in sonuc[y]['satirlar']])
print("Toplam: %d dönem, r = %.2f, hata %.2f mm/gün" % (len(W), np.corrcoef(W, M)[0, 1], np.sqrt(((W - M) ** 2).mean())))
ys = list(sonuc); wt = [sonuc[y]['wapor_mm'] for y in ys]; mt = [sonuc[y]['model_mm'] for y in ys]
fig, ax = plt.subplots(1, 2, figsize=(10.5, 4), dpi=200, gridspec_kw={'width_ratios': [1, 1.3]})
for c, y in zip(plt.cm.viridis(np.linspace(0, .9, len(ys))), ys):
    a = np.array([[r[1], r[2]] for r in sonuc[y]['satirlar']]); ax[0].scatter(a[:, 0], a[:, 1], s=12, color=c, label=y)
ax[0].plot([0, 10], [0, 10], 'k--', lw=1); ax[0].set_xlim(0, 10); ax[0].set_ylim(0, 10)
ax[0].set_xlabel('WaPOR (mm/gün)'); ax[0].set_ylabel('Model (mm/gün)')
ax[0].set_title(f'{len(W)} adet 10 günlük dönem, r = {np.corrcoef(W, M)[0, 1]:.2f}', fontsize=10, loc='left')
ax[0].legend(fontsize=7, ncol=2, frameon=False, loc='upper left')
x = np.arange(len(ys)); ax[1].bar(x - .2, wt, .4, color='#2e8b57', label='WaPOR'); ax[1].bar(x + .2, mt, .4, color='#1f6fc5', label='Model')
for i, (w, m) in enumerate(zip(wt, mt)): ax[1].text(i, max(w, m) + 15, f'{100 * (m / w - 1):+.0f}%', ha='center', fontsize=8)
ax[1].set_xticks(x, ys); ax[1].set_ylim(0, 1050); ax[1].set_ylabel('mm / sezon'); ax[1].legend(fontsize=8, frameon=False, loc='lower right')
ax[1].set_title('Sezon toplamı: WaPOR ve model', fontsize=10, loc='left')
for a in ax: a.spines[['top', 'right']].set_visible(False)
plt.tight_layout(); plt.savefig('cok_yil/wapor_yillar.png')
