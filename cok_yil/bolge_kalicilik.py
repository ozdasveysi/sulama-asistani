"""Test A: Tarlanın zayıf/güçlü kısımları her yıl aynı yerde mi? (2018–2026, Haziran–Temmuz ortalama NDVI)"""
import sys, glob, json, numpy as np
sys.path.insert(0, '.')
from asistan import ortak, uydu
t = ortak.ayar_oku('tarla.json')
iz = uydu.Izgara(t["sinir"], 32637)
anahtar = "_".join(f"{v:.0f}" for v in iz.bounds)
m = iz.maske
harita = {}
for y in range(2018, 2027):
    ds = []
    for f in sorted(glob.glob(f"onbellek/S2*_{y}06*_{anahtar}.npz") + glob.glob(f"onbellek/S2*_{y}07*_{anahtar}.npz")):
        z = np.load(f)
        if z["ndvi"].size and np.nanmean(z["ndvi"][m]) > 0.6:   # bulutsuz ve bitki kapalı
            ds.append(z["ndvi"])
    harita[y] = np.nanmean(ds, axis=0)
    print(y, "görüntü:", len(ds))
yil = list(harita)
X = np.array([harita[y][m] for y in yil])                       # yıl × piksel
Z = (X - X.mean(1, keepdims=True)) / X.std(1, keepdims=True)    # her yıl kendi içinde standartlaştır
R = np.corrcoef(Z)
ust = R[np.triu_indices(len(yil), 1)]
print("yıllar arası piksel korelasyonu: ort %.2f, en düşük %.2f, en yüksek %.2f" % (ust.mean(), ust.min(), ust.max()))
# 2026 bölgeleri (Haz 20–Tem 20 tercilleri, uygulamadaki gibi) her yıl nasıl görünüyor?
q = np.quantile(X[-1], [1/3, 2/3]); b26 = np.digitize(X[-1], q)
tablo = {}
for i, y in enumerate(yil):
    tablo[y] = [float(X[i][b26 == k].mean()) for k in range(3)]
    qy = np.quantile(X[i], [1/3, 2/3]); by = np.digitize(X[i], qy)
    ayni = float((by == b26).mean())
    tablo[y].append(ayni)
    print(y, "zayıf %.3f orta %.3f güçlü %.3f | 2026 ile aynı bölgede kalan piksel %%%.0f" % (*tablo[y][:3], 100 * ayni))
# her pikselin kaç yıl "zayıf üçte bir"de olduğu
zayif_say = sum((X[i] <= np.quantile(X[i], 1/3)).astype(int) for i in range(len(yil)))
print("9 yılın en az 7'sinde zayıf olan piksel oranı: %.0f%%; hiç zayıf olmayan: %.0f%%" % (100*(zayif_say>=7).mean(), 100*(zayif_say==0).mean()))
print("şans eseri beklenen (bağımsız olsaydı) en az 7/9: %.1f%%" % (100*sum(__import__('math').comb(9,k)*(1/3)**k*(2/3)**(9-k) for k in range(7,10))))
json.dump({"yillar": yil, "korelasyon": R.tolist(), "tablo": tablo, "zayif_say": zayif_say.tolist()}, open("cok_yil/bolge_kalicilik.json", "w"))
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
img = np.full(m.shape, np.nan); img[m] = zayif_say
fig, ax = plt.subplots(1, 2, figsize=(10, 4), dpi=200)
c = ax[0].imshow(img, cmap='YlOrBr', vmin=0, vmax=9); ax[0].axis('off')
plt.colorbar(c, ax=ax[0], fraction=.04, label='kaç yıl "zayıf" bölgede')
ax[0].set_title('Her piksel 9 yılın kaçında zayıf üçte birde?', fontsize=10, loc='left')
c2 = ax[1].imshow(R, cmap='RdBu_r', vmin=-1, vmax=1)
ax[1].set_xticks(range(len(yil)), yil, rotation=90, fontsize=8); ax[1].set_yticks(range(len(yil)), yil, fontsize=8)
plt.colorbar(c2, ax=ax[1], fraction=.04, label='r'); ax[1].set_title('Yıllar arası NDVI haritası benzerliği', fontsize=10, loc='left')
plt.tight_layout(); plt.savefig('cok_yil/bolge_kalicilik.png')
