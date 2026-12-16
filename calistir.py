"""Günlük çalıştırma: bugünün sulama önerisini hesaplar, docs/oneri.json'a yazar, gerekirse Telegram'dan bildirir.

Kullanım:
    python calistir.py                       # bugün için
    python calistir.py --tarih 2026-07-01    # geçmiş bir günü "bugünmüş gibi" çalıştır (sunum için)
"""
import argparse
import datetime as dt
import json
import os
import urllib.parse
import urllib.request

import numpy as np

from asistan import model, ortak


def telegram(mesaj):
    token, sohbet = os.environ.get("TELEGRAM_TOKEN"), os.environ.get("TELEGRAM_CHAT")
    if not (token and sohbet):
        print("Telegram ayarlı değil, bildirim gönderilmedi.")
        return
    veri = urllib.parse.urlencode({"chat_id": sohbet, "text": mesaj}).encode()
    urllib.request.urlopen(f"https://api.telegram.org/bot{token}/sendMessage", veri, timeout=30)
    print("Telegram bildirimi gönderildi.")


def tr_tarih(t):
    aylar = "Ocak Şubat Mart Nisan Mayıs Haziran Temmuz Ağustos Eylül Ekim Kasım Aralık".split()
    d = dt.date.fromisoformat(t)
    return f"{d.day} {aylar[d.month - 1]}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tarla", default="tarla.json")
    ap.add_argument("--tarih", help="varsayılan: bugün (tarla.json'da demo_tarih varsa o gün)")
    ap.add_argument("--sulamalar", default="sulamalar.csv", help="bu sezon yapılan sulamaların kaydı")
    ap.add_argument("--hava-dosyasi", help="internet yerine kayıtlı Open-Meteo cevabı (deneme için)")
    ap.add_argument("--cikti", default="docs")
    ap.add_argument("--bildirim", action="store_true", help="sulama yakınsa Telegram'a gönder")
    a = ap.parse_args()

    tarla = ortak.ayar_oku(a.tarla)
    demo = not a.tarih and tarla.get("demo_tarih")
    bugun = a.tarih or tarla.get("demo_tarih") or dt.date.today().isoformat()
    if demo:
        print(f"Sunum modu: {bugun} bugünmüş gibi hesaplanıyor, bildirim gönderilmeyecek.")
        a.bildirim = False
    t0 = tarla["ekim"]
    bitis = min(tarla["hasat"], (dt.date.fromisoformat(bugun) + dt.timedelta(days=7)).isoformat())
    durum = "sezon"
    if bugun < t0:
        durum = "ekim_oncesi"
    elif bugun > tarla["son_sulama"]:
        durum = "sezon_bitti"
        bitis = tarla["hasat"]
    if durum == "ekim_oncesi":
        sonuc = {"tarla": tarla["ad"], "tarih": bugun, "durum": durum,
                 "mesaj": f"Ekim tarihi {tr_tarih(t0)}. Öneriler ekimden sonra başlayacak."}
        os.makedirs(a.cikti, exist_ok=True)
        json.dump(sonuc, open(os.path.join(a.cikti, "oneri.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        print(sonuc["mesaj"])
        return

    veri = ortak.hazirla(tarla, bitis, bugun, a.hava_dosyasi)
    veri["tarla"] = tarla
    hava = veri["hava"]
    i = min(model.gun_no(bugun, t0), len(hava) - 1)
    toplam_alan = sum(veri["alan"])
    kayit = ortak.sulama_oku(a.sulamalar, tarla, toplam_alan, t0)
    # Kayıt varsa geçmiş için gerçek sulamalar kullanılır; yoksa önerilere uyulduğu varsayılır.
    kayitli, kayit_son = (kayit[0], i - 1) if kayit and kayit[0] else (None, -1)

    bolgeler, satirlar = [], []
    for z, alan in enumerate(veri["alan"]):
        o = model.su_dengesi(veri["ndvi"][z], hava, tarla, t0, kayitli, kayit_son)
        on = model.oneri(o, hava, i, alan, tarla["debi_m3_saat"]) if durum == "sezon" else None
        bas = max(0, i - 30)
        bolgeler.append({
            "ad": model.BOLGE_ADI[z] if len(veri["alan"]) == 3 else f"Bölge {z + 1}",
            "renk": "#%02x%02x%02x" % ortak.RENK[z % 3],
            "donum": round(alan / 1000, 1),
            "ndvi": round(float(veri["ndvi"][z][i]), 2),
            # sabah durumu: dünün sonundaki eksik
            "eksik_mm": round(float(o["dr"][max(0, i - 1)])), "esik_mm": round(float(o["raw"][i])),
            "doluluk": round(100 * (1 - o["dr"][max(0, i - 1)] / o["taw"][i])),
            "oneri": on,
            "grafik": {"bas": hava[bas]["tarih"], "eksik": [round(float(v)) for v in o["dr"][bas:]],
                       "esik": [round(float(v)) for v in o["raw"][bas:]]},
        })
        if on:
            ne_zaman = "Bugün" if on["gun_sonra"] == 0 else "Yarın" if on["gun_sonra"] == 1 else \
                f"{on['gun_sonra']} gün sonra ({tr_tarih(on['tarih'])})"
            satirlar.append((on["gun_sonra"], f"{bolgeler[-1]['ad']}: {ne_zaman} {on['brut_mm']} mm ≈ {on['saat']} saat"))

    son_goruntu = veri["goruntuler"][-1]["tarih"]
    sonuc = {
        "tarla": tarla["ad"], "tarih": bugun, "durum": durum, "son_uydu": son_goruntu, "demo": bool(demo),
        "alan_donum": round(toplam_alan / 1000, 1),
        "hava": [{k: h[k] for k in ("tarih", "et0", "yagis", "tmax", "tahmin")} for h in hava[i:i + 8]],
        "bolgeler": bolgeler,
        "mesaj": ("Bu hafta sulama gerekmiyor." if not satirlar else None) if durum == "sezon"
        else "Sulama sezonu bitti.",
        "olusturma": dt.datetime.now().isoformat(timespec="minutes"),
    }
    os.makedirs(a.cikti, exist_ok=True)
    with open(os.path.join(a.cikti, "oneri.json"), "w", encoding="utf-8") as f:
        json.dump(sonuc, f, ensure_ascii=False, indent=1)
    ortak.harita_ciz(veri, os.path.join(a.cikti, "harita.png"), "bolge")
    ortak.harita_ciz(veri, os.path.join(a.cikti, "ndvi.png"), "ndvi")

    print(f"\n{tarla['ad']} · {tr_tarih(bugun)}  (son uydu görüntüsü: {tr_tarih(son_goruntu)})")
    for b in bolgeler:
        print(f"  {b['ad']:12} {b['donum']:5} dönüm  toprak suyu %{b['doluluk']:3}  "
              + (f"→ {'bugün' if b['oneri']['gun_sonra'] == 0 else str(b['oneri']['gun_sonra']) + ' gün sonra'} {b['oneri']['brut_mm']} mm" if b["oneri"] else "→ 7 gün içinde gerek yok"))
    acil = [s for g, s in sorted(satirlar) if g <= 1]
    if a.bildirim and acil:
        telegram(f"Sulama asistanı · {tarla['ad']} · {tr_tarih(bugun)}\n" + "\n".join(acil))


if __name__ == "__main__":
    main()
