"""H4: Aynı tarla, 2018–2026. Her yıl (a) o yılın gerçek NDVI'sı ve takvimiyle, (b) 2026 bitki eğrisi ve takvimi
sabit tutularak yalnızca hava değiştirilerek su ihtiyacı hesaplanır. Çıktı: analiz.json, sonuc.csv, cok_yil.png"""
import sys, json, datetime as dt, numpy as np
sys.path.insert(0, '.')
from asistan import model, hava, ortak

H = 'ornek/hava_batman_2018_2026.json'
D = lambda s: dt.date.fromisoformat(s)


def takvim(pts, y):
    """NDVI eğrisinden ekim, hasat ve son sulama tarihini tahmin eder."""
    d = [(D(a), n) for a, n, _ in pts]
    pk = max(d, key=lambda x: x[1])
    up = next(a for a, n in d if n > 0.25 and a <= pk[0])                  # yeşillenme başlangıcı
    down = next((a for a, n in d if a > pk[0] and n < 0.30), D(f"{y}-10-15"))  # hasat sonrası
    return up - dt.timedelta(25), down, down - dt.timedelta(26)


def calis(t, y, ndvi_pts, ekim, hasat, son):
    t0 = f"{y}-04-01"
    hv = hava.gunluk(0, 0, t0, f"{y}-10-31", dosya=H)
    gun = [(model.gun_no(a, t0), n) for a, n, _ in ndvi_pts]
    nd = np.interp(np.arange(len(hv)), [g for g, _ in gun], [n for _, n in gun])
    a = dict(t, ekim=str(ekim), hasat=str(hasat), son_sulama=str(son))
    o = model.su_dengesi(nd, hv, a, t0)
    s0, e1 = model.gun_no(str(ekim), t0), model.gun_no(str(hasat), t0)
    return dict(etc=float(o['etc'][s0:e1 + 1].sum()), brut=float(o['brut'].sum()), n=int((o['brut'] > 0).sum()),
                et0=float(sum(h['et0'] for h in hv[s0:e1 + 1])), yagis=float(sum(h['yagis'] for h in hv[s0:e1 + 1])),
                stres=o['stres_gun'])


if __name__ == "__main__":
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    t = ortak.ayar_oku('tarla.json')
    Y = json.load(open('cok_yil/ndvi_yillar.json'))
    hv = json.load(open(H))['daily']
    c26 = Y['2026']; e26, h26, s26 = takvim(c26, 2026)
    sonuc = {}
    for y in range(2018, 2027):
        pts = Y[str(y)]; ek, ha, so = takvim(pts, y)
        A = calis(t, y, pts, ek, ha, so)
        sh = [(str(D(a).replace(year=y)), n, m) for a, n, m in c26]
        B = calis(t, y, sh, e26.replace(year=y), h26.replace(year=y), s26.replace(year=y))
        gunluk = [m for d, m in zip(hv['time'], hv['temperature_2m_max']) if d.startswith(str(y))]
        if all(m is not None for m in gunluk):
            sicak = sum(1 for m in gunluk if m >= 40)
        else:  # 2018–2025 dosyasında yalnızca ET0 ve yağış var; sıcak gün sayıları ayrı dosyada
            sicak = json.load(open('ornek/sicak_gun_2018_2025.json'))[str(y)]
        sonuc[y] = dict(ekim=str(ek), hasat=str(ha), gercek=A, sabit=B, tepe=max(n for _, n, _ in pts), sicak=sicak)
        print(y, ek, ha, f"sabit takvim: ETc {B['etc']:.0f} brüt {B['brut']:.0f} | 40°C+ gün {sicak}")
    json.dump(sonuc, open('cok_yil/analiz.json', 'w'), indent=1)
    rows = ['yil,ekim_tahmini,hasat_tahmini,tepe_ndvi,sicak_gun,gercek_et0,gercek_yagis,gercek_etc,gercek_brut,sabit_et0,sabit_etc,sabit_brut,sabit_sulama_sayisi']
    for y, s in sonuc.items():
        g, b = s['gercek'], s['sabit']
        rows.append(f"{y},{s['ekim']},{s['hasat']},{s['tepe']:.2f},{s['sicak']},{g['et0']:.0f},{g['yagis']:.0f},{g['etc']:.0f},{g['brut']:.0f},{b['et0']:.0f},{b['etc']:.0f},{b['brut']:.0f},{b['n']}")
    open('cok_yil/sonuc.csv', 'w').write('\n'.join(rows) + '\n')
    yy = np.array(list(sonuc)); etc = np.array([sonuc[y]['sabit']['etc'] for y in yy])
    br = np.array([sonuc[y]['sabit']['brut'] for y in yy]); h = np.array([sonuc[y]['sicak'] for y in yy])
    print("2018–20 ort. ETc %.0f, brüt %.0f, sıcak gün %.0f | 2021–25 ort. ETc %.0f, brüt %.0f, sıcak gün %.0f"
          % (etc[:3].mean(), br[:3].mean(), h[:3].mean(), etc[3:8].mean(), br[3:8].mean(), h[3:8].mean()))
    fig, ax = plt.subplots(1, 2, figsize=(11, 4.2), dpi=150)
    ax[0].bar(yy, br, color='#2f7fc1', label='Asistanın önerdiği brüt sulama (salma)')
    ax[0].plot(yy, etc, 'o-', color='#d4572a', label='Mısırın su tüketimi (ETc)')
    ax[0].set_ylim(0, 1350); ax[0].set_ylabel('mm / sezon'); ax[0].set_title('Aynı tarla, aynı ekim takvimi: su ihtiyacı')
    ax[0].legend(loc='lower right', fontsize=8)
    ax[1].bar(yy, h, color='#d4572a'); ax[1].set_title('Nisan–Ekim arası 40 °C üstü gün sayısı'); ax[1].set_ylabel('gün')
    for a in ax: a.set_xticks(yy); a.spines[['top', 'right']].set_visible(False)
    plt.tight_layout(); plt.savefig('cok_yil/cok_yil.png')
