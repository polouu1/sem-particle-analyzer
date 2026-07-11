# -*- coding: utf-8 -*-
"""
SEM goruntusu parcacik boyut analizi (motor + komut satiri arayuzu)
-------------------------------------------------------------------
- Olcek cubugunu (scale bar) bilgi cubugundan otomatik tespit eder
- Hough daire donusumuyle parcaciklari bulur (parametreler, mesafe
  donusumunden kestirilen tipik yaricapa gore otomatik olceklenir)
- Makale kalitesinde (tek kolon ~89 mm, 600 dpi) histogram + Gauss fiti cizer
- Parcacik listesi, boyut dagilimi ve ozet istatistikleri Excel'e yazar

Komut satiri kullanimi:
    python sem_boyut_analizi.py <goruntu_yolu> [olcek_cubugu_nm]
    (varsayilan olcek cubugu uzunlugu: 200 nm)

Bu dosya ayni zamanda masaustu uygulamasi (sem_analiz_app.py) tarafindan
modul olarak kullanilir.
"""

import os
import sys

import cv2
import numpy as np
import pandas as pd
import openpyxl  # noqa: F401  (PyInstaller paketlemesi icin acik import)
from scipy import ndimage as ndi
from scipy.optimize import curve_fit

import matplotlib
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg

# ----------------------------------------------------------------------
# Makale kalitesi grafik ayarlari
# ----------------------------------------------------------------------
matplotlib.rcParams.update({
    "font.family": "Arial",
    "font.size": 9,
    "axes.linewidth": 0.8,
    "axes.labelsize": 10,
    "xtick.direction": "in",
    "ytick.direction": "in",
    "xtick.major.size": 4,
    "ytick.major.size": 4,
    "xtick.minor.size": 2,
    "ytick.minor.size": 2,
    "xtick.top": True,
    "ytick.right": True,
    "savefig.dpi": 600,
})


# ----------------------------------------------------------------------
# Goruntu isleme adimlari
# ----------------------------------------------------------------------
def bilgi_cubugu_sinirini_bul(gri):
    """Alt bolgedeki beyaz zeminli bilgi (info) panelinin (ust, alt) satirlarini bulur."""
    h = gri.shape[0]
    satir_ort = gri.mean(axis=1)
    # alt %30'luk bolgede parlak (beyaz panel) satir bandini ara
    parlak = np.where(satir_ort[int(h * 0.7):] > 170)[0]
    if len(parlak) == 0:
        return h, h
    alt = int(h * 0.7) + parlak[-1]
    ust = int(h * 0.7) + parlak[0]
    return ust, alt


def olcek_cubugu_piksel(gri, panel_ust, panel_alt):
    """Bilgi cubugundaki olcek cizgisinin piksel uzunlugunu bulur.

    Panel beyaz zemin uzerine siyah yazi/cizgilerden olusur; olcek cizgisi
    paneldeki en uzun kesintisiz yatay koyu piksel dizisidir.
    """
    panel = gri[panel_ust:panel_alt + 1, :]
    if panel.size == 0:
        raise RuntimeError("Bilgi cubugu (info bar) bulunamadi.")
    koyu = panel < 100
    en_uzun = 0
    for satir in koyu:
        farkli = np.diff(np.concatenate(([0], satir.view(np.int8), [0])))
        baslar = np.where(farkli == 1)[0]
        biter = np.where(farkli == -1)[0]
        if len(baslar):
            en_uzun = max(en_uzun, int((biter - baslar).max()))
    if en_uzun < 20:
        raise RuntimeError("Olcek cubugu tespit edilemedi.")
    return en_uzun


def yaricap_kestir(gri):
    """Mesafe donusumuyle tipik parcacik yaricapini (px) kestirir.

    Iki seviyeli Otsu: once parcacik/arka plan, sonra parcacik pikselleri
    icinde parlak ust katman ayrilir; ust katman kureleri tam gorunur
    oldugundan mesafe haritasinin tepe degeri gercek yaricapa yakindir.
    """
    duz = cv2.GaussianBlur(gri, (0, 0), sigmaX=4)
    t1, _ = cv2.threshold(duz, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    t2, _ = cv2.threshold(duz[duz > t1], 0, 255,
                          cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    parlak = (duz > t2).astype(np.uint8)
    parlak = ndi.binary_fill_holes(parlak).astype(np.uint8) * 255
    cekirdek = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    parlak = cv2.morphologyEx(parlak, cv2.MORPH_OPEN, cekirdek, iterations=2)
    mesafe = cv2.distanceTransform(parlak, cv2.DIST_L2, 5)
    if mesafe.max() < 3:
        raise RuntimeError("Parcacik yaricapi kestirilemedi.")
    return float(np.percentile(mesafe[mesafe > 0], 99.9))


def parcaciklari_bul(gri, r_tahmin):
    """Hough daire donusumuyle parcaciklari tespit eder.

    Kureler dairesel ve tekduze boyutlu oldugundan Hough donusumu, birbirine
    degen parcaciklarda watershed'den cok daha kararli sonuc verir.
    """
    duz = cv2.GaussianBlur(gri, (0, 0), sigmaX=3)
    daireler = cv2.HoughCircles(
        duz, cv2.HOUGH_GRADIENT, dp=1.5,
        minDist=int(1.5 * r_tahmin),
        param1=110, param2=32,
        minRadius=max(int(0.6 * r_tahmin), 3),
        maxRadius=int(2.0 * r_tahmin))
    if daireler is None:
        raise RuntimeError("Hic parcacik bulunamadi.")
    daireler = daireler[0]

    # goruntu kenarindan tasan (kismen gorunur) daireleri ele
    h, w = gri.shape
    x, y, r = daireler[:, 0], daireler[:, 1], daireler[:, 2]
    icerde = (x - r >= 0) & (x + r <= w - 1) & (y - r >= 0) & (y + r <= h - 1)
    daireler = daireler[icerde]

    # doluluk kontrolu: gercek bir parcacigin dairesi icinde arka plan
    # pikseli kalmaz; iki bitisik kureyi saran sahte buyuk dairede kureler
    # arasi karanlik bosluklar kalir
    t1, _ = cv2.threshold(duz, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
    parcacik_maske = duz > t1
    yy, xx = np.mgrid[0:h, 0:w]
    gecerli = []
    for cx, cy, cr in daireler:
        x0, x1 = int(cx - cr), int(cx + cr) + 1
        y0, y1 = int(cy - cr), int(cy + cr) + 1
        disk = ((xx[y0:y1, x0:x1] - cx) ** 2 +
                (yy[y0:y1, x0:x1] - cy) ** 2) <= (0.9 * cr) ** 2
        doluluk = parcacik_maske[y0:y1, x0:x1][disk].mean()
        gecerli.append(doluluk >= 0.75)
    daireler = daireler[np.array(gecerli)]
    if len(daireler) == 0:
        raise RuntimeError("Filtreler sonrasi hic parcacik kalmadi.")

    return pd.DataFrame(daireler, columns=["x_px", "y_px", "r_px"])


def gauss(x, A, mu, sigma):
    return A * np.exp(-((x - mu) ** 2) / (2 * sigma ** 2))


# ----------------------------------------------------------------------
# Ana analiz
# ----------------------------------------------------------------------
def analiz_yap(goruntu_yolu, olcek_nm=200.0):
    """Tum analizi calistirir, sonuc sozlugu dondurur."""
    # cv2.imread Windows'ta unicode (Turkce karakterli) yollari okuyamiyor
    veri = np.fromfile(goruntu_yolu, dtype=np.uint8)
    gri_tam = cv2.imdecode(veri, cv2.IMREAD_GRAYSCALE)
    if gri_tam is None:
        raise FileNotFoundError(goruntu_yolu)

    # olcek
    panel_ust, panel_alt = bilgi_cubugu_sinirini_bul(gri_tam)
    bar_px = olcek_cubugu_piksel(gri_tam, panel_ust, panel_alt)
    nm_per_px = olcek_nm / bar_px

    # panel ust kenarinin birkac piksel uzerinden kes (cerceve cizgisi kalmasin)
    gri = gri_tam[:max(panel_ust - 3, 0), :]

    # parcacik tespiti
    r_tahmin = yaricap_kestir(gri)
    df = parcaciklari_bul(gri, r_tahmin)
    df["cap_nm"] = 2 * df["r_px"] * nm_per_px
    caplar = df["cap_nm"].values
    N = len(caplar)

    # histogram (Freedman-Diaconis kurali) + Gauss fiti
    q75, q25 = np.percentile(caplar, [75, 25])
    bin_gen = 2 * (q75 - q25) / N ** (1 / 3)
    bin_gen = max(round(bin_gen), 1)
    kenarlar = np.arange(np.floor(caplar.min() / bin_gen) * bin_gen,
                         np.ceil(caplar.max() / bin_gen) * bin_gen + bin_gen,
                         bin_gen)
    sayilar, kenarlar = np.histogram(caplar, bins=kenarlar)
    merkezler = (kenarlar[:-1] + kenarlar[1:]) / 2

    p0 = [sayilar.max(), caplar.mean(), caplar.std(ddof=1)]
    popt, pcov = curve_fit(gauss, merkezler, sayilar, p0=p0)
    A, mu, sigma = popt
    sigma = abs(sigma)
    mu_hata = float(np.sqrt(np.diag(pcov))[1])

    return {
        "goruntu_yolu": goruntu_yolu,
        "gri": gri,
        "olcek_nm": olcek_nm,
        "bar_px": bar_px,
        "nm_per_px": nm_per_px,
        "r_tahmin": r_tahmin,
        "df": df,
        "caplar": caplar,
        "N": N,
        "bin_gen": bin_gen,
        "kenarlar": kenarlar,
        "merkezler": merkezler,
        "sayilar": sayilar,
        "A": float(A),
        "mu": float(mu),
        "sigma": float(sigma),
        "mu_hata": mu_hata,
        "fwhm": 2.355 * float(sigma),
    }


# ----------------------------------------------------------------------
# Cikti uretimi (grafik, kontrol goruntusu, Excel)
# ----------------------------------------------------------------------
def histogram_ciz(s, fig):
    """Verilen Figure uzerine histogram + Gauss fitini cizer."""
    fig.clear()
    ax = fig.add_subplot(111)
    ax.bar(s["merkezler"], s["sayilar"], width=s["bin_gen"] * 0.95,
           color="#9ecae1", edgecolor="black", linewidth=0.6,
           label="Deneysel")
    x_fit = np.linspace(s["kenarlar"][0], s["kenarlar"][-1], 400)
    ax.plot(x_fit, gauss(x_fit, s["A"], s["mu"], s["sigma"]),
            color="crimson", lw=1.5, label="Gauss fiti")
    ax.set_xlabel("Parçacık çapı (nm)")
    ax.set_ylabel("Parçacık sayısı")
    ax.minorticks_on()
    ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.text(0.03, 0.95,
            f"$\\mu$ = {s['mu']:.1f} nm\n$\\sigma$ = {s['sigma']:.1f} nm\n"
            f"N = {s['N']}",
            transform=ax.transAxes, va="top", fontsize=8)
    fig.tight_layout()


def kontrol_goruntusu(s):
    """Tespit edilen parcaciklarin kirmizi daireyle isaretlendigi BGR goruntu."""
    kontrol = cv2.cvtColor(s["gri"], cv2.COLOR_GRAY2BGR)
    for _, p in s["df"].iterrows():
        cv2.circle(kontrol, (int(p["x_px"]), int(p["y_px"])),
                   int(round(p["r_px"])), (0, 0, 255), 1)
    return kontrol


def dagilim_tablosu(s):
    kenarlar, sayilar = s["kenarlar"], s["sayilar"]
    return pd.DataFrame({
        "Boyut aralığı (nm)": [f"{kenarlar[i]:.0f} – {kenarlar[i+1]:.0f}"
                               for i in range(len(sayilar))],
        "Aralık merkezi (nm)": s["merkezler"],
        "Adet": sayilar,
        "Yüzde (%)": np.round(100 * sayilar / s["N"], 2),
    })


def ozet_tablosu(s):
    caplar = s["caplar"]
    return pd.DataFrame({
        "Parametre": ["Parçacık sayısı (N)", "Ortalama çap (nm)",
                      "Standart sapma (nm)", "Medyan çap (nm)",
                      "En küçük çap (nm)", "En büyük çap (nm)",
                      "Gauss fiti μ (nm)", "Gauss fiti σ (nm)",
                      "Gauss FWHM (nm)", "Ölçek (nm/piksel)",
                      "Ölçek çubuğu (px / nm)"],
        "Değer": [s["N"], round(caplar.mean(), 2), round(caplar.std(ddof=1), 2),
                  round(float(np.median(caplar)), 2), round(caplar.min(), 2),
                  round(caplar.max(), 2), round(s["mu"], 2),
                  round(s["sigma"], 2), round(s["fwhm"], 2),
                  round(s["nm_per_px"], 4),
                  f"{s['bar_px']} px / {s['olcek_nm']:.0f} nm"],
    })


def ciktilari_kaydet(s, klasor):
    """Histogram (png/pdf/tiff), kontrol goruntusu ve Excel dosyasini yazar."""
    os.makedirs(klasor, exist_ok=True)
    yollar = []

    fig = Figure(figsize=(3.5, 2.8))
    FigureCanvasAgg(fig)
    histogram_ciz(s, fig)
    for uzanti in ("png", "pdf", "tiff"):
        yol = os.path.join(klasor, f"histogram.{uzanti}")
        fig.savefig(yol)
        yollar.append(yol)

    kontrol = kontrol_goruntusu(s)
    yol = os.path.join(klasor, "tespit_kontrol.png")
    ok, png_veri = cv2.imencode(".png", kontrol)
    png_veri.tofile(yol)
    yollar.append(yol)

    parcacik_df = s["df"][["cap_nm", "r_px", "x_px", "y_px"]].round(2)
    parcacik_df.insert(0, "Parcacik No", np.arange(1, s["N"] + 1))
    parcacik_df.columns = ["Parçacık No", "Çap (nm)", "Yarıçap (px)",
                           "Merkez X (px)", "Merkez Y (px)"]

    excel_yolu = os.path.join(klasor, "parcacik_boyut_analizi.xlsx")
    with pd.ExcelWriter(excel_yolu, engine="openpyxl") as yazici:
        ozet_tablosu(s).to_excel(yazici, sheet_name="Özet", index=False)
        dagilim_tablosu(s).to_excel(yazici, sheet_name="Boyut Dağılımı",
                                    index=False)
        parcacik_df.to_excel(yazici, sheet_name="Parçacık Listesi",
                             index=False)
    yollar.append(excel_yolu)
    return yollar


# ----------------------------------------------------------------------
# Komut satiri arayuzu
# ----------------------------------------------------------------------
def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)
    goruntu_yolu = sys.argv[1]
    olcek_nm = float(sys.argv[2]) if len(sys.argv) > 2 else 200.0
    cikti_klasoru = os.path.dirname(os.path.abspath(__file__))

    s = analiz_yap(goruntu_yolu, olcek_nm)
    print(f"Olcek cubugu = {s['bar_px']} px => {s['nm_per_px']:.3f} nm/px")
    print(f"Kestirilen parcacik yaricapi: {s['r_tahmin']:.1f} px")
    print(f"Tespit edilen parcacik: {s['N']}")
    print(f"Ortalama cap: {s['caplar'].mean():.1f} nm, "
          f"std: {s['caplar'].std(ddof=1):.1f} nm")
    print(f"Gauss fit: mu = {s['mu']:.1f} +- {s['mu_hata']:.1f} nm, "
          f"sigma = {s['sigma']:.1f} nm, FWHM = {s['fwhm']:.1f} nm")

    yollar = ciktilari_kaydet(s, cikti_klasoru)
    print("\nCiktilar:")
    for yol in yollar:
        print(" ", yol)


if __name__ == "__main__":
    main()
