"""Sentinel-2 uydu verisi: tarla için NDVI ve NDMI haritaları.

Görüntüler AWS'deki açık Sentinel-2 L2A arşivinden (bulut uyumlu GeoTIFF) okunur.
Tüm sahneyi indirmek yerine yalnızca tarlanın olduğu küçük pencere okunur.
Okunan her tarih ornek/../onbellek klasörüne kaydedilir, ikinci çalıştırmada tekrar indirilmez.
"""
import json
import os
import re
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import rasterio
from rasterio.features import geometry_mask
from rasterio.windows import from_bounds
from rasterio.enums import Resampling
from pyproj import Transformer

STAC = "https://earth-search.aws.element84.com/v1/search"
S3 = "https://sentinel-cogs.s3.us-west-2.amazonaws.com/"
BULUTLU_SCL = [0, 1, 3, 8, 9, 10, 11]  # veri yok, hatalı, gölge, bulut, sirrus, kar

os.environ.setdefault("GDAL_DISABLE_READDIR_ON_OPEN", "EMPTY_DIR")
os.environ.setdefault("GDAL_HTTP_MAX_RETRY", "3")


def _sahneler_stac(sinir, baslangic, bitis):
    """Earth Search STAC servisinden tarlayı kapsayan sahneleri bulur."""
    govde = {
        "collections": ["sentinel-2-l2a"],
        "intersects": {"type": "Polygon", "coordinates": [sinir + [sinir[0]]]},
        "datetime": f"{baslangic}T00:00:00Z/{bitis}T23:59:59Z",
        "query": {"eo:cloud_cover": {"lt": 60}},
        "limit": 200,
    }
    istek = urllib.request.Request(STAC, json.dumps(govde).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(istek, timeout=60) as r:
        veri = json.load(r)
    sonuc = []
    for f in veri["features"]:
        a = f["assets"]
        sonuc.append({
            "ad": f["id"], "tarih": f["properties"]["datetime"][:10],
            "bant": {b: a[k]["href"] for b, k in
                     [("B04", "red"), ("B08", "nir"), ("B11", "swir16"), ("SCL", "scl")]},
        })
    return sonuc


def _sahneler_s3(mgrs, baslangic, bitis):
    """STAC'a ulaşılamazsa: MGRS karesi biliniyorsa arşiv klasörünü doğrudan listeler."""
    zon, bant, kare = mgrs[:2], mgrs[2], mgrs[3:]
    sonuc = []
    y0, a0 = int(baslangic[:4]), int(baslangic[5:7])
    y1, a1 = int(bitis[:4]), int(bitis[5:7])
    y, a = y0, a0
    while (y, a) <= (y1, a1):
        on = f"sentinel-s2-l2a-cogs/{int(zon)}/{bant}/{kare}/{y}/{a}/"
        xml = urllib.request.urlopen(f"{S3}?list-type=2&prefix={on}&delimiter=/", timeout=60).read().decode()
        for yol in re.findall(r"<Prefix>([^<]*L2A/)</Prefix>", xml):
            ad = yol.rstrip("/").split("/")[-1]
            t = ad.split("_")[2]
            tarih = f"{t[:4]}-{t[4:6]}-{t[6:8]}"
            if baslangic <= tarih <= bitis:
                sonuc.append({"ad": ad, "tarih": tarih,
                              "bant": {b: f"{S3}{yol}{b}.tif" for b in ("B04", "B08", "B11", "SCL")}})
        a += 1
        if a == 13:
            y, a = y + 1, 1
    return sonuc


def sahneleri_bul(tarla, baslangic, bitis):
    try:
        return _sahneler_stac(tarla["sinir"], baslangic, bitis)
    except Exception as hata:
        if not tarla.get("mgrs"):
            raise
        print(f"  STAC'a ulaşılamadı ({hata.__class__.__name__}), arşiv doğrudan listeleniyor…")
        return _sahneler_s3(tarla["mgrs"], baslangic, bitis)


class Izgara:
    """Tarlanın etrafındaki 10 m'lik piksel ızgarası (UTM koordinatlarında)."""

    def __init__(self, sinir, epsg):
        self.epsg = epsg
        t = Transformer.from_crs(4326, epsg, always_xy=True)
        xy = [t.transform(lon, lat) for lon, lat in sinir]
        xs, ys = [p[0] for p in xy], [p[1] for p in xy]
        pay = 60  # tarlanın çevresinde 60 m boşluk
        self.x0 = np.floor((min(xs) - pay) / 10) * 10
        self.y1 = np.ceil((max(ys) + pay) / 10) * 10
        self.W = int(np.ceil((max(xs) + pay - self.x0) / 10))
        self.H = int(np.ceil((self.y1 - (min(ys) - pay)) / 10))
        self.bounds = (self.x0, self.y1 - self.H * 10, self.x0 + self.W * 10, self.y1)
        self.transform = rasterio.transform.from_origin(self.x0, self.y1, 10, 10)
        self.maske = ~geometry_mask([{"type": "Polygon", "coordinates": [xy + [xy[0]]]}],
                                    (self.H, self.W), self.transform)

    def piksel_lonlat(self):
        """Haritadaki köşe noktalarını çizmek için ızgaranın enlem/boylam köşeleri."""
        t = Transformer.from_crs(self.epsg, 4326, always_xy=True)
        return t.transform(self.bounds[0], self.bounds[3]), t.transform(self.bounds[2], self.bounds[1])


def _oku(href, izgara):
    with rasterio.open(href) as s:
        w = from_bounds(*izgara.bounds, s.transform)
        return s.read(1, window=w, out_shape=(izgara.H, izgara.W), boundless=True, fill_value=0,
                      resampling=Resampling.nearest).astype("float32")


def _epsg(sahne):
    with rasterio.open(sahne["bant"]["B04"]) as s:
        return s.crs.to_epsg()


def indeksler(tarla, baslangic, bitis, onbellek="onbellek"):
    """Tarla için bulutsuz tarihlerin NDVI ve NDMI haritalarını döndürür.

    Sonuç: (izgara, [{"tarih": "2026-08-19", "ndvi": dizi, "ndmi": dizi}, ...])
    """
    os.makedirs(onbellek, exist_ok=True)
    sahneler = sahneleri_bul(tarla, baslangic, bitis)
    if not sahneler:
        raise RuntimeError("Bu tarih aralığında Sentinel-2 görüntüsü bulunamadı.")
    epsg = None
    for sahne in sahneler:  # eski arşivde bazı sahnelerin bantları eksik
        try:
            epsg = _epsg(sahne)
            break
        except Exception:
            continue
    if epsg is None:
        raise RuntimeError("Sahnelerin hiçbiri okunamadı.")
    izgara = Izgara(tarla["sinir"], epsg)
    anahtar = "_".join(f"{v:.0f}" for v in izgara.bounds)

    def isle(sahne):
        dosya = os.path.join(onbellek, f"{sahne['ad']}_{anahtar}.npz")
        if os.path.exists(dosya):
            z = np.load(dosya)
            return sahne["tarih"], (z["ndvi"], z["ndmi"]) if z["ndvi"].size else None
        try:
            scl = _oku(sahne["bant"]["SCL"], izgara)
            if np.isin(scl[izgara.maske], BULUTLU_SCL).mean() > 0.05:
                sonuc = None  # tarla üzerinde bulut var
            else:
                r, n, s = (_oku(sahne["bant"][b], izgara) for b in ("B04", "B08", "B11"))
                ndvi = (n - r) / (n + r + 1e-6)
                ndmi = (n - s) / (n + s + 1e-6)
                sonuc = (ndvi.astype("float32"), ndmi.astype("float32"))
        except Exception as hata:
            print(f"  {sahne['ad']} okunamadı: {hata}")
            return sahne["tarih"], None
        np.savez_compressed(dosya, ndvi=sonuc[0] if sonuc else np.array([]),
                            ndmi=sonuc[1] if sonuc else np.array([]))
        return sahne["tarih"], sonuc

    with ThreadPoolExecutor(8) as havuz:
        sonuclar = list(havuz.map(isle, sahneler))

    gun = {}
    for tarih, s in sonuclar:
        if s is None:
            continue
        if tarih in gun:  # aynı gün iki sahne: ortalama
            gun[tarih] = ((gun[tarih][0] + s[0]) / 2, (gun[tarih][1] + s[1]) / 2)
        else:
            gun[tarih] = s
    liste = [{"tarih": t, "ndvi": v[0], "ndmi": v[1]} for t, v in sorted(gun.items())]
    print(f"  {len(sahneler)} sahne bulundu, tarla üzerinde bulutsuz {len(liste)} tarih kullanıldı.")
    return izgara, liste
