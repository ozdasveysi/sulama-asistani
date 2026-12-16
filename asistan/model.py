"""FAO-56 toprak su dengesi, NDVI'dan bitki katsayısı ve bölgeleme.

Her bölge için her gün:
    Dr(bugün) = Dr(dün) - etkili yağış - net sulama + Ks * Kc * ET0
Dr kök bölgesindeki su eksikliğidir (mm). Dr, RAW = p * TAW eşiğini geçince bitki susuz kalır.
"""
import datetime as dt

import numpy as np

# Toprak türüne göre hacimsel su içeriği: (tarla kapasitesi, solma noktası)  [FAO-56 Tablo 19]
TOPRAK = {"kil": (0.36, 0.21), "tin": (0.27, 0.12), "kum": (0.18, 0.08)}
# Sulama yöntemi verimi: verilen suyun ne kadarı kök bölgesine ulaşır
VERIM = {"salma": 0.60, "yagmurlama": 0.75, "damla": 0.90}
BOLGE_ADI = ["Zayıf bölge", "Orta bölge", "Güçlü bölge"]


def gun_no(tarih, t0):
    return (dt.date.fromisoformat(tarih) - dt.date.fromisoformat(t0)).days


def bolgele(goruntuler, maske, donem, n=3):
    """Seçilen dönemin ortalama NDVI'sına göre tarlayı n eşit parçaya böler.

    Döndürür: her piksel için bölge numarası (tarla dışı -1).
    """
    secilen = [g["ndvi"] for g in goruntuler if donem[0] <= g["tarih"] <= donem[1]]
    if not secilen:  # dönem yoksa en yeşil 3 görüntü
        secilen = sorted((g["ndvi"] for g in goruntuler), key=lambda a: -np.nanmean(a[maske]))[:3]
    ort = np.mean(secilen, axis=0)
    sinirlar = np.quantile(ort[maske], [k / n for k in range(1, n)])
    bolge = np.digitize(ort, sinirlar)
    bolge[~maske] = -1
    return bolge


def bolge_serisi(goruntuler, bolge, anahtar, t0, gun_sayisi):
    """Her bölgenin ortalama NDVI (veya NDMI) değeri: görüntü noktaları + günlük ara değer."""
    seriler, noktalar = [], []
    for z in range(bolge.max() + 1):
        n = [(gun_no(g["tarih"], t0), float(np.nanmean(g[anahtar][bolge == z]))) for g in goruntuler]
        n = [(d, v) for d, v in n if 0 <= d < gun_sayisi + 30]
        noktalar.append(n)
        seriler.append(np.interp(np.arange(gun_sayisi), [d for d, _ in n], [v for _, v in n]))
    return seriler, noktalar


def kc_ndvi(ndvi):
    """Bitki örtüsü oranı ve bitki katsayısı (toprak buharlaşması dahil)."""
    fc = np.clip((ndvi - 0.15) / 0.70, 0, 1)
    return fc, 0.15 + 1.00 * fc + 0.25 * (1 - fc)


def etkili_yagis(p):
    return 0.8 * (p - 5) if p > 5 else 0.0


def su_dengesi(ndvi, hava, ayar, t0, kayitli=None, kayit_son=-1):
    """Bir bölge için günlük su dengesi.

    kayitli {gün_no: brüt_mm}: gerçekten yapılmış sulamalar. kayit_son gününe kadar
    (dahil) yalnızca bunlar uygulanır. Sonraki günlerde asistan kendi kararını verir:
    Dr eşiği geçecekse eksiği tamamlar.
    Çiftçi senaryosu: kayit_son = gün sayısı. Saf asistan: kayitli=None, kayit_son=-1.
    """
    tk, sn = TOPRAK[ayar["toprak"]]
    verim = VERIM[ayar["yontem"]]
    p = ayar.get("p", 0.55)
    s0 = gun_no(ayar["ekim"], t0)
    s1 = gun_no(ayar["son_sulama"], t0)
    e1 = gun_no(ayar.get("hasat", ayar["son_sulama"]), t0)
    N = len(hava)
    kayitli = kayitli or {}
    fc, kc = kc_ndvi(ndvi)
    o = {k: np.zeros(N) for k in ("dr", "raw", "taw", "etc", "eta", "net", "brut")}
    o.update(stres_gun=0, derine=0.0)
    dr, zr = 0.0, 0.3
    for i, h in enumerate(hava):
        zr = max(zr, 0.3 + 0.7 * fc[i])          # kök derinliği (m), küçülmez
        taw = 1000 * (tk - sn) * zr               # toplam kullanılabilir su (mm)
        raw = p * taw                             # kolay alınabilir su (mm)
        etc = kc[i] * h["et0"]
        pe = etkili_yagis(h["yagis"])
        net = 0.0
        if s0 <= i <= s1:
            if i <= kayit_son:
                net = kayitli.get(i, 0.0) * verim
            else:
                pe2 = etkili_yagis(hava[i + 1]["yagis"]) if i + 1 < N else 0
                if dr + etc >= raw and pe + pe2 < 0.5 * dr:
                    net = dr                      # eksiği tamamla: tarla kapasitesine getir
        ks = 1.0 if dr <= raw else max(0.0, (taw - dr) / (taw - raw))
        if s0 <= i <= e1:
            dr = dr - pe - net + ks * etc
            if dr < 0:
                o["derine"] += -dr
                dr = 0.0
            if i <= s1 and dr > raw:
                o["stres_gun"] += 1
        o["dr"][i], o["raw"][i], o["taw"][i] = dr, raw, taw
        o["etc"][i], o["eta"][i] = etc, ks * etc if s0 <= i <= e1 else etc
        o["net"][i], o["brut"][i] = net, net / verim
    return o


def oneri(o, hava, i, alan_m2, debi, ufuk=7):
    """i. gün için öneri: önümüzdeki 'ufuk' gün içinde ilk sulama günü ve miktarı."""
    for k in range(ufuk + 1):
        j = i + k
        if j >= len(hava):
            break
        if o["brut"][j] > 0:
            mm = float(o["brut"][j])
            m3 = mm * alan_m2 / 1000
            return {"gun_sonra": k, "tarih": hava[j]["tarih"], "brut_mm": round(mm),
                    "m3": round(m3), "saat": round(m3 / debi, 1) if debi else None}
    return None
