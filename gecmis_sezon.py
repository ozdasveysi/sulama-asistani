"""Geçen sezonun geriye dönük analizi: asistan ne önerirdi, çiftçi ne verdi?

Kullanım:
    python gecmis_sezon.py --ciftci ciftci_2026.csv
    python gecmis_sezon.py --ciftci ciftci_2026.csv --wapor     # WaPOR doğrulaması da yap

ciftci_2026.csv örneği (saat yerine mm de yazılabilir; hatırlanmıyorsa aralık: 40-60):
    tarih,saat
    2026-07-03,56
    2026-07-12,40-60

Çıktılar 'sonuclar/' klasörüne yazılır: ozet.md, sezon.png, gunluk.csv
"""
import argparse
import csv
import datetime as dt
import os

import numpy as np

from asistan import model, ortak


def wapor_dogrula(tarla, veri, eta_alan):
    """FAO WaPOR v3 (300 m, 10 günlük) gerçek buharlaşma-terleme ile model karşılaştırması."""
    import rasterio
    from rasterio.windows import from_bounds
    from matplotlib.path import Path
    url = ("https://storage.googleapis.com/fao-gismgr-wapor-3-data/DATA/WAPOR-3/MAPSET/L1-AETI-D/"
           "WAPOR-3.L1-AETI-D.{y}-{m:02d}-D{k}.tif")
    poly = Path(tarla["sinir"])
    lons, lats = [p[0] for p in tarla["sinir"]], [p[1] for p in tarla["sinir"]]
    t0 = dt.date.fromisoformat(veri["t0"])
    satirlar = []
    g = dt.date.fromisoformat(tarla["ekim"]).replace(day=1)
    son = dt.date.fromisoformat(tarla["hasat"])
    while g <= son:
        for k in (1, 2, 3):
            bas = g.replace(day=1 + 10 * (k - 1))
            bit = g.replace(day=11 + 10 * (k - 1)) if k < 3 else (g.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
            i0, i1 = (bas - t0).days, (bit - t0).days
            if i0 < 0 or i1 > len(eta_alan):
                continue
            try:
                with rasterio.open(url.format(y=g.year, m=g.month, k=k)) as s:
                    w = from_bounds(min(lons) - .002, min(lats) - .002, max(lons) + .002, max(lats) + .002, s.transform)
                    w = w.round_offsets().round_lengths()
                    a = s.read(1, window=w).astype(float)
                    ys, xs = np.mgrid[0:a.shape[0], 0:a.shape[1]]
                    X, Y = rasterio.transform.xy(s.window_transform(w), ys.ravel(), xs.ravel())
                    ic = poly.contains_points(np.c_[X, Y]).reshape(a.shape) & (a != s.nodata)
                    if not ic.any():
                        ic = a != s.nodata
                    satirlar.append((bas.isoformat(), float(a[ic].mean() * s.scales[0]), float(eta_alan[i0:i1].mean()), i1 - i0))
            except Exception as hata:
                print(f"  WaPOR {bas} okunamadı: {hata.__class__.__name__}")
        g = (g.replace(day=28) + dt.timedelta(days=4)).replace(day=1)
    if len(satirlar) < 3:
        return None
    w = np.array([s[1] for s in satirlar]); m = np.array([s[2] for s in satirlar]); n = np.array([s[3] for s in satirlar])
    return {"satirlar": satirlar, "wapor_mm": float((w * n).sum()), "model_mm": float((m * n).sum()),
            "r": float(np.corrcoef(w, m)[0, 1]), "rmse": float(np.sqrt(((w - m) ** 2).mean()))}


def ndmi_testi(veri, sonuc_z, s0, s1):
    """Bitki örtüsü kapalıyken NDMI 0,04'ten fazla düştüyse, model önceki 5 günde susuzluk göstermiş mi?"""
    olay = isabet = 0
    oran = []
    for z, o in enumerate(sonuc_z):
        stres = o["dr"] > o["raw"]
        oran.append(float(stres[s0:s1 + 1].mean()))
        nm, nv = veri["ndmi_n"][z], veri["ndvi_n"][z]
        for (d0, m0), (d1, m1), (_, v0), (_, v1) in zip(nm, nm[1:], nv, nv[1:]):
            if s0 <= d1 <= s1 and v0 >= .5 and v1 >= .5 and m1 - m0 <= -.04:
                olay += 1
                isabet += bool(stres[max(s0, d0 - 5):d1 + 1].any())
    return olay, isabet, oran


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tarla", default="tarla.json")
    ap.add_argument("--ciftci", help="çiftçinin geçen sezon sulama kayıtları (CSV)")
    ap.add_argument("--hava-dosyasi")
    ap.add_argument("--wapor", action="store_true")
    ap.add_argument("--cikti", default="sonuclar")
    ap.add_argument("--kwh-m3", type=float, default=0.5, help="1 m³ su için pompa enerjisi (kWh)")
    a = ap.parse_args()

    tarla = ortak.ayar_oku(a.tarla)
    veri = ortak.hazirla(tarla, tarla["hasat"], None, a.hava_dosyasi)
    veri["tarla"] = tarla
    hava, t0, N = veri["hava"], veri["t0"], len(veri["hava"])
    s0, s1 = model.gun_no(tarla["ekim"], t0), model.gun_no(tarla["son_sulama"], t0)
    alan = veri["alan"]; A = sum(alan); pay = [x / A for x in alan]
    verim = model.VERIM[tarla["yontem"]]

    asistan = [model.su_dengesi(veri["ndvi"][z], hava, tarla, t0) for z in range(len(alan))]
    sen = {"Asistan": asistan}
    kayit = ortak.sulama_oku(a.ciftci, tarla, A, t0)
    if kayit:
        az, cok = kayit
        sen["Çiftçi (en az)"] = [model.su_dengesi(veri["ndvi"][z], hava, tarla, t0, az, N) for z in range(len(alan))]
        if cok != az:
            sen["Çiftçi (en çok)"] = [model.su_dengesi(veri["ndvi"][z], hava, tarla, t0, cok, N) for z in range(len(alan))]

    def ozet(oz):
        brut = sum(p * o["brut"][s0:s1 + 1].sum() for p, o in zip(pay, oz))
        gunler = {i for o in oz for i in np.nonzero(o["brut"][s0:s1 + 1])[0]}
        return {"brut_mm": brut, "m3": brut * A / 1000, "sulama": len(gunler),
                "stres_gun": sum(p * o["stres_gun"] for p, o in zip(pay, oz)),
                "derine_mm": sum(p * o["derine"] for p, o in zip(pay, oz)),
                "kayip_mm": sum(p * o["derine"] for p, o in zip(pay, oz)) + brut * (1 - verim)}

    oz = {k: ozet(v) for k, v in sen.items()}
    os.makedirs(a.cikti, exist_ok=True)
    md = [f"# {tarla['ad']}: geçmiş sezon analizi", "",
          f"Sezon {tarla['ekim']} – {tarla['hasat']}, alan {A / 1000:.1f} dönüm, toprak {tarla['toprak']}, "
          f"yöntem {tarla['yontem']} (verim %{verim * 100:.0f}). Bulutsuz uydu tarihi: {len(veri['goruntuler'])}.", "",
          "| Senaryo | Brüt su (mm) | Su (m³) | Sulama sayısı | Susuz gün | Boşa giden (mm) |",
          "| --- | --- | --- | --- | --- | --- |"]
    for k, v in oz.items():
        md.append(f"| {k} | {v['brut_mm']:.0f} | {v['m3']:,.0f} | {v['sulama']} | {v['stres_gun']:.1f} | {v['kayip_mm']:.0f} |")
    if kayit:
        f = [v for k, v in oz.items() if k.startswith("Çiftçi")]
        tas = [100 * (1 - oz["Asistan"]["brut_mm"] / x["brut_mm"]) for x in f]
        m3 = [x["m3"] - oz["Asistan"]["m3"] for x in f]
        aralik = f"%{min(tas):.0f}" if len(tas) == 1 else f"%{min(tas):.0f} ile %{max(tas):.0f} arası"
        md += ["", f"**Sonuç:** Asistan, çiftçiden {aralik} daha az su önerirdi "
               f"({min(m3):,.0f}–{max(m3):,.0f} m³, yaklaşık {min(m3) * a.kwh_m3:,.0f}–{max(m3) * a.kwh_m3:,.0f} kWh pompa enerjisi)."]
    etc = sum(p * o["etc"][s0:model.gun_no(tarla["hasat"], t0)].sum() for p, o in zip(pay, asistan))
    md += ["", f"Modelin ekim–hasat bitki su tüketimi (ETc): **{etc:.0f} mm**. Bölge literatürüyle karşılaştırın."]

    olay, isabet, oran = ndmi_testi(veri, sen.get("Çiftçi (en az)", asistan), s0, s1)
    md += ["", f"**NDMI testi:** kapalı örtüde {olay} nem düşüşü; bunların {isabet} tanesinden önce model susuzluk gösterdi. "
           f"Modelin susuz dediği gün oranı bölgelere göre: {', '.join(f'%{100 * x:.0f}' for x in oran)}."
           + ("" if kayit else " (Çiftçi kaydı verilmediği için asistan senaryosuyla yapıldı; anlamlı değil.)")]

    eta = sum(p * o["eta"] for p, o in zip(pay, sen.get("Çiftçi (en az)", asistan)))
    if a.wapor:
        print("WaPOR verisi okunuyor…")
        w = wapor_dogrula(tarla, veri, eta)
        if w:
            md += ["", f"**WaPOR doğrulaması:** WaPOR {w['wapor_mm']:.0f} mm, model {w['model_mm']:.0f} mm "
                   f"({100 * (w['model_mm'] / w['wapor_mm'] - 1):+.0f}%), 10 günlük korelasyon r = {w['r']:.2f}, "
                   f"hata {w['rmse']:.1f} mm/gün.", "", "| 10 gün | WaPOR (mm/gün) | Model (mm/gün) |", "| --- | --- | --- |"]
            md += [f"| {t} | {x:.1f} | {y:.1f} |" for t, x, y, _ in w["satirlar"]]

    open(os.path.join(a.cikti, "ozet.md"), "w", encoding="utf-8").write("\n".join(md) + "\n")
    with open(os.path.join(a.cikti, "gunluk.csv"), "w", newline="", encoding="utf-8") as f:
        yaz = csv.writer(f)
        yaz.writerow(["tarih", "et0", "yagis"] + [f"{k} {model.BOLGE_ADI[z]} {b}" for k in sen for z in range(len(alan)) for b in ("eksik_mm", "esik_mm", "sulama_mm")])
        for i, h in enumerate(hava):
            yaz.writerow([h["tarih"], h["et0"], h["yagis"]] + [round(float(sen[k][z][b][i]), 1) for k in sen for z in range(len(alan)) for b in ("dr", "raw", "brut")])
    grafik(sen, veri, s0, os.path.join(a.cikti, "sezon.png"))
    ortak.harita_ciz(veri, os.path.join(a.cikti, "bolgeler.png"), "bolge")
    print("\n".join(md))
    print(f"\nDosyalar: {a.cikti}/ozet.md, sezon.png, gunluk.csv, bolgeler.png")


def grafik(sen, veri, s0, yol):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import matplotlib.dates as md
    hava = veri["hava"]
    gun = [dt.date.fromisoformat(h["tarih"]) for h in hava]
    n = len(veri["alan"])
    fig, eks = plt.subplots(n, 1, figsize=(10, 2.6 * n), sharex=True)
    eks = np.atleast_1d(eks)
    for z, ax in enumerate(eks):
        a = sen["Asistan"][z]
        ax.plot(gun, a["raw"], "--", color="#d9861c", label="eşik (RAW)")
        ax.plot(gun, a["dr"], color="#1b74d1", lw=2, label="asistan: su eksikliği")
        ax.bar(gun, a["brut"], color="#1b74d1", alpha=.5, width=1.2, label="asistan sulaması (mm)")
        if "Çiftçi (en az)" in sen:
            c = sen["Çiftçi (en az)"][z]
            ax.plot(gun, c["dr"], color="#7a847d", lw=1.4, label="çiftçi: su eksikliği")
            ax.bar([g + dt.timedelta(hours=14) for g in gun], c["brut"], color="#7a847d", alpha=.5, width=1.2, label="çiftçi sulaması (mm)")
        ax.set_ylim(max(a["raw"].max(), 160) * 1.1, 0)
        ax.set_xlim(gun[max(0, s0 - 3)], gun[-1])
        ax.set_ylabel("mm")
        ax.set_title(model.BOLGE_ADI[z] if n == 3 else f"Bölge {z + 1}", loc="left", fontsize=11)
        ax.grid(alpha=.3)
    eks[0].legend(ncol=3, fontsize=8, loc="lower left")
    eks[-1].xaxis.set_major_formatter(md.DateFormatter("%d.%m"))
    fig.tight_layout()
    fig.savefig(yol, dpi=130)


if __name__ == "__main__":
    main()
