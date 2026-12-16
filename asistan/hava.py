"""Open-Meteo hava verisi: günlük ET0 (FAO Penman-Monteith), yağış ve sıcaklık.

Geçmiş günler arşivden (ERA5), son günler ve önümüzdeki 7 gün tahmin servisinden alınır.
Anahtar ya da üyelik gerekmez.
"""
import datetime as dt
import json
import urllib.parse
import urllib.request

ARSIV = "https://archive-api.open-meteo.com/v1/archive"
TAHMIN = "https://api.open-meteo.com/v1/forecast"
ALANLAR = "et0_fao_evapotranspiration,precipitation_sum,temperature_2m_max"


def _getir(url, **params):
    params.update(daily=ALANLAR, timezone="Europe/Istanbul")
    with urllib.request.urlopen(url + "?" + urllib.parse.urlencode(params), timeout=60) as r:
        d = json.load(r)["daily"]
    return {t: (e, p, m) for t, e, p, m in zip(d["time"], d["et0_fao_evapotranspiration"],
                                                d["precipitation_sum"], d["temperature_2m_max"])
            if e is not None}


def gunluk(lat, lon, baslangic, bitis, bugun=None, dosya=None):
    """baslangic..bitis arasındaki her gün için {tarih: (et0, yagis, tmax)} döndürür.

    bugun'den sonraki günler 'tahmin' olarak işaretlenir. dosya verilirse internete
    çıkmadan, daha önce kaydedilmiş bir Open-Meteo cevabı kullanılır.
    """
    bugun = bugun or dt.date.today().isoformat()
    veri = {}
    if dosya:
        d = json.load(open(dosya, encoding="utf-8"))["daily"]
        veri = {t: (e, p, m) for t, e, p, m in zip(d["time"], d["et0_fao_evapotranspiration"],
                                                    d["precipitation_sum"], d["temperature_2m_max"])}
    else:
        arsiv_son = min(bitis, (dt.date.fromisoformat(bugun) - dt.timedelta(days=6)).isoformat())
        if baslangic <= arsiv_son:
            veri.update(_getir(ARSIV, latitude=lat, longitude=lon, start_date=baslangic, end_date=arsiv_son))
        if bitis > arsiv_son:
            veri.update(_getir(TAHMIN, latitude=lat, longitude=lon, past_days=7, forecast_days=8))
    # Her gün mutlaka listede olmalı (model günleri sırayla sayar). Eksik gün varsa
    # bir önceki günün değeri kullanılır, yağış 0 kabul edilir.
    gunler, eksik, onceki = [], [], None
    g = dt.date.fromisoformat(baslangic)
    son = dt.date.fromisoformat(bitis)
    while g <= son:
        t = g.isoformat()
        e, p, m = veri.get(t, (None, None, None))
        if e is None:
            eksik.append(t)
            e, m = (onceki["et0"], onceki["tmax"]) if onceki else (0.0, None)
            p = 0.0
        onceki = {"tarih": t, "et0": e, "yagis": p or 0.0, "tmax": m, "tahmin": t > bugun}
        gunler.append(onceki)
        g += dt.timedelta(days=1)
    if eksik:
        print(f"  Uyarı: {len(eksik)} günün hava verisi yok ({eksik[0]} … {eksik[-1]}), önceki günle dolduruldu.")
    return gunler
