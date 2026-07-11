# -*- coding: utf-8 -*-
"""
SEM Parcacik Boyut Analizi - masaustu uygulamasi
------------------------------------------------
Goruntu sec -> Analiz Et -> histogram, tespit kontrolu ve ozet sekmeleri;
"Sonuclari Kaydet" ile makale kalitesinde grafikler + Excel dosyasi yazilir.
"""

import base64
import os
import sys
import threading
import traceback

import matplotlib
matplotlib.use("TkAgg")

import tkinter as tk
from tkinter import ttk, filedialog, messagebox

import cv2
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure

import sem_boyut_analizi as motor


class Uygulama(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("SEM Parçacık Boyut Analizi")
        self.geometry("1000x740")
        self.minsize(760, 560)
        self.sonuc = None
        self.goruntu_yolu = None
        self._kontrol_foto = None  # PhotoImage referansi (GC'ye karsi)
        self._arayuz_kur()

    # ------------------------------------------------------------------
    def _arayuz_kur(self):
        ust = ttk.Frame(self, padding=8)
        ust.pack(fill="x")

        ttk.Button(ust, text="Görüntü Seç…",
                   command=self.goruntu_sec).pack(side="left")
        self.yol_degisken = tk.StringVar(value="(görüntü seçilmedi)")
        ttk.Label(ust, textvariable=self.yol_degisken,
                  width=52, anchor="w").pack(side="left", padx=8)

        ttk.Label(ust, text="Ölçek çubuğu (nm):").pack(side="left")
        self.olcek_degisken = tk.StringVar(value="200")
        ttk.Entry(ust, textvariable=self.olcek_degisken,
                  width=7, justify="center").pack(side="left", padx=4)

        self.analiz_dugme = ttk.Button(ust, text="Analiz Et",
                                       command=self.analiz_baslat,
                                       state="disabled")
        self.analiz_dugme.pack(side="left", padx=8)
        self.kaydet_dugme = ttk.Button(ust, text="Sonuçları Kaydet…",
                                       command=self.kaydet, state="disabled")
        self.kaydet_dugme.pack(side="left")

        # durum cubugu
        alt = ttk.Frame(self)
        alt.pack(fill="x", side="bottom")
        self.durum = tk.StringVar(value="Hazır — bir SEM görüntüsü seçin.")
        ttk.Label(alt, textvariable=self.durum,
                  padding=(8, 4)).pack(side="left")
        self.ilerleme = ttk.Progressbar(alt, mode="indeterminate", length=160)

        # sekmeler
        self.defter = ttk.Notebook(self)
        self.defter.pack(fill="both", expand=True, padx=8, pady=(0, 8))

        hist_cerceve = ttk.Frame(self.defter)
        self.defter.add(hist_cerceve, text="  Histogram  ")
        self.fig = Figure(figsize=(6.4, 4.8), dpi=100)
        self.tuval = FigureCanvasTkAgg(self.fig, master=hist_cerceve)
        self.tuval.get_tk_widget().pack(fill="both", expand=True)

        kontrol_cerceve = ttk.Frame(self.defter)
        self.defter.add(kontrol_cerceve, text="  Tespit Kontrolü  ")
        self.kontrol_etiket = ttk.Label(kontrol_cerceve, anchor="center")
        self.kontrol_etiket.pack(fill="both", expand=True)

        ozet_cerceve = ttk.Frame(self.defter)
        self.defter.add(ozet_cerceve, text="  Özet  ")
        kaydirici = ttk.Scrollbar(ozet_cerceve)
        kaydirici.pack(side="right", fill="y")
        self.ozet_metin = tk.Text(ozet_cerceve, font=("Consolas", 10),
                                  state="disabled",
                                  yscrollcommand=kaydirici.set)
        self.ozet_metin.pack(fill="both", expand=True)
        kaydirici.config(command=self.ozet_metin.yview)

    # ------------------------------------------------------------------
    def goruntu_sec(self):
        yol = filedialog.askopenfilename(
            title="SEM görüntüsü seç",
            filetypes=[("Görüntü dosyaları", "*.jpg *.jpeg *.png *.tif *.tiff *.bmp"),
                       ("Tüm dosyalar", "*.*")])
        if not yol:
            return
        self.goruntu_yolu = yol
        self.yol_degisken.set(os.path.basename(yol))
        self.analiz_dugme["state"] = "normal"
        self.durum.set("Görüntü seçildi — 'Analiz Et' ile başlayın.")

    def analiz_baslat(self):
        try:
            olcek_nm = float(self.olcek_degisken.get().replace(",", "."))
            if olcek_nm <= 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Hatalı değer",
                                 "Ölçek çubuğu uzunluğu pozitif bir sayı "
                                 "olmalı (ör. 200).")
            return
        self.analiz_dugme["state"] = "disabled"
        self.kaydet_dugme["state"] = "disabled"
        self.durum.set("Analiz ediliyor…")
        self.ilerleme.pack(side="right", padx=8)
        self.ilerleme.start(12)
        threading.Thread(target=self._calis,
                         args=(self.goruntu_yolu, olcek_nm),
                         daemon=True).start()

    def _calis(self, yol, olcek_nm):
        try:
            s = motor.analiz_yap(yol, olcek_nm)
        except Exception:
            self.after(0, self._hata, traceback.format_exc())
            return
        self.after(0, self._bitti, s)

    def _hata(self, ayrinti):
        self.ilerleme.stop()
        self.ilerleme.pack_forget()
        self.analiz_dugme["state"] = "normal"
        self.durum.set("Analiz başarısız oldu.")
        messagebox.showerror("Analiz hatası", ayrinti)

    def _bitti(self, s):
        self.sonuc = s
        self.ilerleme.stop()
        self.ilerleme.pack_forget()
        self.analiz_dugme["state"] = "normal"
        self.kaydet_dugme["state"] = "normal"
        self.durum.set(
            f"N = {s['N']} parçacık   |   ortalama = {s['caplar'].mean():.1f} nm"
            f"   |   Gauss: μ = {s['mu']:.1f} nm, σ = {s['sigma']:.1f} nm"
            f"   |   ölçek = {s['nm_per_px']:.3f} nm/px")

        motor.histogram_ciz(s, self.fig)
        self.tuval.draw()
        self._kontrol_goster(s)
        self._ozet_goster(s)

    # ------------------------------------------------------------------
    def _kontrol_goster(self, s):
        kontrol = motor.kontrol_goruntusu(s)
        # pencereye sigacak sekilde kucult
        hedef_w = max(self.kontrol_etiket.winfo_width(), 900)
        h, w = kontrol.shape[:2]
        olcek = min(hedef_w / w, 1.0)
        if olcek < 1.0:
            kontrol = cv2.resize(kontrol, (int(w * olcek), int(h * olcek)),
                                 interpolation=cv2.INTER_AREA)
        ok, buf = cv2.imencode(".png", kontrol)
        self._kontrol_foto = tk.PhotoImage(
            data=base64.b64encode(buf.tobytes()).decode("ascii"))
        self.kontrol_etiket.configure(image=self._kontrol_foto)

    def _ozet_goster(self, s):
        satirlar = ["ÖZET", "=" * 46]
        for _, r in motor.ozet_tablosu(s).iterrows():
            satirlar.append(f"{r['Parametre']:<26} {r['Değer']}")
        satirlar += ["", "BOYUT DAĞILIMI", "=" * 46,
                     f"{'Aralık (nm)':<16}{'Adet':>8}{'Yüzde (%)':>12}"]
        for _, r in motor.dagilim_tablosu(s).iterrows():
            satirlar.append(f"{r['Boyut aralığı (nm)']:<16}"
                            f"{r['Adet']:>8}{r['Yüzde (%)']:>12.2f}")
        self.ozet_metin.configure(state="normal")
        self.ozet_metin.delete("1.0", "end")
        self.ozet_metin.insert("1.0", "\n".join(satirlar))
        self.ozet_metin.configure(state="disabled")

    # ------------------------------------------------------------------
    def kaydet(self):
        if self.sonuc is None:
            return
        klasor = filedialog.askdirectory(
            title="Sonuçların kaydedileceği klasörü seçin",
            initialdir=os.path.dirname(self.goruntu_yolu))
        if not klasor:
            return
        try:
            yollar = motor.ciktilari_kaydet(self.sonuc, klasor)
        except Exception:
            messagebox.showerror("Kayıt hatası", traceback.format_exc())
            return
        self.durum.set(f"Sonuçlar kaydedildi: {klasor}")
        messagebox.showinfo(
            "Kaydedildi",
            "Oluşturulan dosyalar:\n\n" +
            "\n".join(os.path.basename(y) for y in yollar) +
            f"\n\nKlasör: {klasor}")


def _selftest(goruntu_yolu):
    """GUI acmadan tum hatti calistirir; sonucu metin dosyasina yazar."""
    cikti = os.path.join(os.path.dirname(os.path.abspath(goruntu_yolu)),
                         "selftest_sonuc.txt")
    try:
        s = motor.analiz_yap(goruntu_yolu, 200.0)
        mesaj = (f"OK  N={s['N']}  ort={s['caplar'].mean():.1f} nm  "
                 f"mu={s['mu']:.1f} nm  sigma={s['sigma']:.1f} nm")
    except Exception:
        mesaj = "HATA\n" + traceback.format_exc()
    with open(cikti, "w", encoding="utf-8") as f:
        f.write(mesaj)


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "--selftest":
        _selftest(sys.argv[2])
        sys.exit(0)
    try:  # yuksek DPI ekranlarda net gorunum
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    Uygulama().mainloop()
