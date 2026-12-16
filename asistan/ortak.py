"""İki betiğin (calistir.py ve gecmis_sezon.py) ortak adımları."""
import csv
import datetime as dt
import json
import os

import numpy as np
from PIL import Image, ImageDraw

from . import hava, model, uydu

RENK = [(224, 164, 58), (124, 179, 66), (30, 107, 58)]


def ayar_oku(yol):
    with open(yol, encoding="utf-8") as f:
        return json.load(f)


def merkez(tarla):
    return (sum(p[1] for p in tarla["sinir"]) / len(tarla["sinir"]),
            sum(p[0] for p in tarla["sinir"]) / len(tarla["sinir"]))


def hazirla(tarla, bitis, bugun=None, hava_dosyasi=None, onbellek="onbellek"):
    """Uydu + hava verisini çeker, bölgeleri ve bölge NDVI serilerini hazırlar."""
    t0 = tarla["ekim"]
    uydu_bas = min((dt.date.fromisoformat(t0) - dt.timedelta(days=30)).isoformat(), tarla["bolge_donemi"][0])
    uydu_son = min(bitis, bugun or bitis)
    print("Uydu görüntüleri okunuyor…")
    izgara, goruntuler = uydu.indeksler(tarla, uydu_bas, uydu_son, onbellek)
    print("Hava verisi alınıyor…")
    lat, lon = merkez(tarla)
    gunler = hava.gunluk(lat, lon, t0, bitis, bugun, hava_dosyasi)
    bolge = model.bolgele(goruntuler, izgara.maske, tarla["bolge_donemi"], tarla.get("bolge_sayisi", 3))
    ndvi, ndvi_n = model.bolge_serisi(goruntuler, bolge, "ndvi", t0, len(gunler))
    _, ndmi_n = model.bolge_serisi(goruntuler, bolge, "ndmi", t0, len(gunler))
    alan = [float((bolge == z).sum() * 100) for z in range(bolge.max() + 1)]  # m²
    return dict(izgara=izgara, goruntuler=goruntuler, hava=gunler, bolge=bolge, ndvi=ndvi,
                ndvi_n=ndvi_n, ndmi_n=ndmi_n, alan=alan, t0=t0)


def sulama_oku(yol, tarla, alan_m2, t0):
    """Sulama kayıtları CSV'si: tarih,saat  (saat yerine mm de yazılabilir; '40-60' gibi aralık olabilir).

    Döndürür: (en_az, en_cok) iki senaryo, her biri {gün_no: brüt_mm}.
    """
    if not yol or not os.path.exists(yol):
        return None
    az, cok = {}, {}
    with open(yol, encoding="utf-8") as f:
        for satir in csv.DictReader(f):
            if not satir.get("tarih"):
                continue
            i = model.gun_no(satir["tarih"].strip(), t0)
            for alan_adi, carpan in (("mm", 1.0), ("saat", tarla["debi_m3_saat"] / alan_m2 * 1000)):
                deger = (satir.get(alan_adi) or "").strip()
                if deger:
                    a, _, b = deger.replace(",", ".").partition("-")
                    az[i] = az.get(i, 0) + float(a) * carpan
                    cok[i] = cok.get(i, 0) + float(b or a) * carpan
                    break
    return az, cok


def harita_ciz(veri, yol, katman="bolge", olcek=8):
    """Bölge (veya NDVI) haritasını PNG olarak kaydeder, tarla sınırını çizer."""
    iz, bolge = veri["izgara"], veri["bolge"]
    H, W = bolge.shape
    rgb = np.zeros((H, W, 3), "uint8")
    if katman == "bolge":
        son = veri["goruntuler"][-1]["ndvi"]
        gri = (np.clip(son, 0, 1) * 90 + 40).astype("uint8")
        rgb[:] = gri[..., None]
        for z, c in enumerate(RENK[: bolge.max() + 1]):
            rgb[bolge == z] = c
    else:
        v = np.clip((veri["goruntuler"][-1]["ndvi"] - 0.1) / 0.8, 0, 1)
        rgb[..., 0] = 200 - 170 * v
        rgb[..., 1] = 140 + 60 * v - 20 * v * v
        rgb[..., 2] = 80 - 50 * v
    im = Image.fromarray(rgb).resize((W * olcek, H * olcek), Image.NEAREST)
    from pyproj import Transformer
    t = Transformer.from_crs(4326, iz.epsg, always_xy=True)
    pts = []
    for lon, lat in veri["tarla"]["sinir"]:
        x, y = t.transform(lon, lat)
        pts.append(((x - iz.x0) / 10 * olcek, (iz.y1 - y) / 10 * olcek))
    ImageDraw.Draw(im).line(pts + [pts[0]], fill=(255, 255, 255), width=3)
    im.save(yol)
