import sys,json,datetime as dt,numpy as np; sys.path.insert(0,'.')
from asistan import model, hava, ortak
t=ortak.ayar_oku('tarla.json')
Y=json.load(open('cok_yil/ndvi_yillar.json'))
H='ornek/hava_batman_2018_2026.json'
D=lambda s:dt.date.fromisoformat(s)
def takvim(pts,y):
    d=[(D(a),n) for a,n,_ in pts]
    pk=max(d,key=lambda x:x[1])
    up=next(a for a,n in d if n>0.25 and a<=pk[0])
    down=next((a for a,n in d if a>pk[0] and n<0.30),D(f"{y}-10-15"))
    return up-dt.timedelta(25), down, down-dt.timedelta(26)
def calis(y,ndvi_pts,ekim,hasat,son):
    t0=f"{y}-04-01"; hv=hava.gunluk(0,0,t0,f"{y}-10-31",dosya=H)
    gun=[(model.gun_no(a,t0),n) for a,n,_ in ndvi_pts]
    nd=np.interp(np.arange(len(hv)),[g for g,_ in gun],[n for _,n in gun])
    a=dict(t,ekim=str(ekim),hasat=str(hasat),son_sulama=str(son))
    o=model.su_dengesi(nd,hv,a,t0)
    s0,e1=model.gun_no(str(ekim),t0),model.gun_no(str(hasat),t0)
    r=dict(etc=o['etc'][s0:e1+1].sum(),brut=o['brut'].sum(),n=int((o['brut']>0).sum()),
           et0=sum(h['et0'] for h in hv[s0:e1+1]),yagis=sum(h['yagis'] for h in hv[s0:e1+1]),
           sicak=sum(1 for h in hv if h['tmax'] and h['tmax']>=40),stres=o['stres_gun'])
    return r
if __name__ == "__main__":
    # 2026 curve shifted to each year, fixed calendar
    c26=Y['2026']; e26,h26,s26=takvim(c26,2026)
    sonuc={}
    for y in range(2018,2027):
        pts=Y[str(y)]; ek,ha,so=takvim(pts,y)
        A=calis(y,pts,ek,ha,so)
        sh=[(str(D(a).replace(year=y)),n,m) for a,n,m in c26]
        B=calis(y,sh,e26.replace(year=y),h26.replace(year=y),s26.replace(year=y))
        sonuc[y]=dict(ekim=str(ek),hasat=str(ha),gercek=A,sabit=B,tepe=max(n for _,n,_ in pts))
        print(y,ek,ha,f"tepe {sonuc[y]['tepe']:.2f} | gerçek: ET0 {A['et0']:.0f} yağış {A['yagis']:.0f} ETc {A['etc']:.0f} brüt {A['brut']:.0f} ({A['n']}x) | sabit: ET0 {B['et0']:.0f} ETc {B['etc']:.0f} brüt {B['brut']:.0f} ({B['n']}x) sıcak {B['sicak']}")
    json.dump(sonuc,open('cok_yil/analiz.json','w'))
