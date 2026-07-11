import sys
import cv2
import numpy as np
import pandas as pd
import os
from PyQt5.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout,
                             QHBoxLayout, QPushButton, QFileDialog, QLabel,
                             QLineEdit, QComboBox, QSlider, QFrame, QMessageBox,
                             QDoubleSpinBox, QSpinBox, QSizePolicy, QScrollArea)
from PyQt5.QtCore import Qt
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg as FigureCanvas
import matplotlib.pyplot as plt
from scipy.stats import norm
import matplotlib


class AspectRatioWidget(QWidget):
    """Wraps the canvas; keeps its aspect ratio when the window is resized."""

    def __init__(self, canvas, aspect_w=14.0, aspect_h=7.0, parent=None):
        super().__init__(parent)
        self._canvas = canvas
        self._aspect_w = aspect_w
        self._aspect_h = aspect_h
        self._locked = False
        self._locked_px_w = 0
        self._locked_px_h = 0
        canvas.setParent(self)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    def set_aspect(self, w, h):
        self._aspect_w = float(w)
        self._aspect_h = float(h)
        self._relayout()

    def lock(self, px_w, px_h):
        self._locked = True
        self._locked_px_w = px_w
        self._locked_px_h = px_h
        self._relayout()

    def unlock(self):
        self._locked = False
        self._relayout()

    def _relayout(self):
        avail_w = max(self.width(), 1)
        avail_h = max(self.height(), 1)

        if self._locked:
            cw, ch = self._locked_px_w, self._locked_px_h
        else:
            ratio = self._aspect_w / max(self._aspect_h, 1e-6)
            if avail_w / avail_h > ratio:
                ch = avail_h
                cw = int(avail_h * ratio)
            else:
                cw = avail_w
                ch = int(avail_w / ratio)

        x = (avail_w - cw) // 2
        y = (avail_h - ch) // 2
        self._canvas.setGeometry(x, y, cw, ch)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._relayout()


class SEMAnalyzer(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("SEM Nano-Analyzer - Particle Size Analysis")
        self.setGeometry(100, 100, 1600, 950)

        self.img, self.gray = None, None
        self.last_out_img = None
        self.px_to_unit_base = 1.0
        self.auto_data = []
        self.manual_data = []
        self.filename = "No file selected"

        self.is_drawing = False
        self.start_point = None
        self.current_mouse_pos = None
        self.calibrating = False

        self.init_ui()

    def init_ui(self):
        self.main_widget = QWidget()
        self.setCentralWidget(self.main_widget)
        self.layout = QHBoxLayout(self.main_widget)

        self.control_widget = QWidget()
        self.control_panel = QVBoxLayout(self.control_widget)

        self.scroll_area = QScrollArea()
        self.scroll_area.setWidget(self.control_widget)
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFixedWidth(290)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self.layout.addWidget(self.scroll_area)

        self.lbl_filename = QLabel(f"📄 File: {self.filename}")
        self.lbl_filename.setStyleSheet("font-weight: bold; color: #2c3e50;")
        self.control_panel.addWidget(self.lbl_filename)

        self.btn_open = QPushButton("📸 Open Image")
        self.btn_open.setFixedHeight(40)
        self.btn_open.clicked.connect(self.load_image)
        self.control_panel.addWidget(self.btn_open)

        self.add_separator()

        # --- MEASUREMENT MODE ---
        self.control_panel.addWidget(QLabel("📐 Measurement Mode (Shape Analysis):"))
        self.combo_mode = QComboBox()
        self.combo_mode.addItems(["Spherical / Circular (Equivalent Diameter)", "Irregular / Agglomerated (Max. Length)"])
        self.combo_mode.setStyleSheet("font-weight: bold; background-color: #ecf0f1; padding: 5px;")
        self.combo_mode.currentIndexChanged.connect(self.run_analysis)
        self.control_panel.addWidget(self.combo_mode)
        self.add_separator()

        # --- SLIDERS ---
        self.lbl_clahe = QLabel("✨ Contrast (CLAHE): 8.0")
        self.control_panel.addWidget(self.lbl_clahe)
        self.slider_clahe = self.create_slider(1, 30, 8)

        self.lbl_thresh = QLabel("⚫⚪ B/W Balance (Threshold): 127")
        self.control_panel.addWidget(self.lbl_thresh)
        self.slider_thresh = self.create_slider(0, 255, 127)

        self.lbl_sep = QLabel("🌊 Separation: 0.50")
        self.control_panel.addWidget(self.lbl_sep)
        self.slider_sep = self.create_slider(1, 95, 50)

        self.lbl_expand = QLabel("🟢 Wrap Strength: 2")
        self.control_panel.addWidget(self.lbl_expand)
        self.slider_expand = self.create_slider(0, 15, 2)

        self.lbl_area = QLabel("🔍 Min. Area: 30")
        self.control_panel.addWidget(self.lbl_area)
        self.slider_area = self.create_slider(5, 1000, 30)

        self.lbl_circ = QLabel("⭕ Min. Circularity: 0.50")
        self.control_panel.addWidget(self.lbl_circ)
        self.slider_circ = self.create_slider(0, 100, 50)

        self.add_separator()

        # --- CALIBRATION ---
        self.control_panel.addWidget(QLabel("📏 Scale Settings (Calibration):"))
        self.btn_calib_mode = QPushButton("📏 Draw Calibration Line")
        self.btn_calib_mode.setCheckable(True)
        self.btn_calib_mode.toggled.connect(self.toggle_calib)
        self.control_panel.addWidget(self.btn_calib_mode)

        self.control_panel.addWidget(QLabel("Reference line length (px):"))
        self.txt_scale_px = QLineEdit("100")
        self.txt_scale_px.textChanged.connect(self.update_calibration)
        self.control_panel.addWidget(self.txt_scale_px)

        self.control_panel.addWidget(QLabel("Real value and unit:"))
        unit_layout = QHBoxLayout()
        self.txt_unit_val = QLineEdit("10")
        self.txt_unit_val.textChanged.connect(self.update_calibration)
        self.combo_unit = QComboBox()
        self.combo_unit.addItems(["µm", "nm", "mm", "px"])
        self.combo_unit.currentIndexChanged.connect(self.update_calibration)
        unit_layout.addWidget(self.txt_unit_val)
        unit_layout.addWidget(self.combo_unit)
        self.control_panel.addLayout(unit_layout)

        # --- Undo buttons for manual measurements ---
        manual_btn_layout = QHBoxLayout()
        self.btn_undo_manual = QPushButton("↩️ Undo Last Line")
        self.btn_undo_manual.clicked.connect(self.undo_manual)
        manual_btn_layout.addWidget(self.btn_undo_manual)

        self.btn_clear_manual = QPushButton("🗑️ Clear All")
        self.btn_clear_manual.clicked.connect(self.clear_manual)
        manual_btn_layout.addWidget(self.btn_clear_manual)
        self.control_panel.addLayout(manual_btn_layout)

        self.add_separator()

        # --- SAVE & RESULTS ---
        self.btn_save_csv = QPushButton("📊 SAVE CSV DATA")
        self.btn_save_csv.setFixedHeight(45)
        self.btn_save_csv.setStyleSheet("background-color: #27ae60; color: white; font-weight: bold;")
        self.btn_save_csv.clicked.connect(self.save_csv)
        self.control_panel.addWidget(self.btn_save_csv)

        self.lbl_stats = QLabel("📈 Analysis Results:\nNo data yet.")
        self.lbl_stats.setStyleSheet(
            "background-color: #f8f9fa; border: 2px solid #bdc3c7; padding: 10px;"
            " border-radius: 5px; font-family: 'Menlo', 'Monaco', 'Courier New'; color: #2c3e50;")
        self.control_panel.addWidget(self.lbl_stats)

        self.btn_save_img = QPushButton("🖼️ SAVE IMAGE")
        self.btn_save_img.setFixedHeight(45)
        self.btn_save_img.setStyleSheet("background-color: #2980b9; color: white; font-weight: bold;")
        self.btn_save_img.clicked.connect(self.save_processed_image)
        self.control_panel.addWidget(self.btn_save_img)

        self.btn_save_hist = QPushButton("📊 SAVE HISTOGRAM")
        self.btn_save_hist.setFixedHeight(45)
        self.btn_save_hist.setStyleSheet("background-color: #8e44ad; color: white; font-weight: bold;")
        self.btn_save_hist.clicked.connect(self.save_histogram)
        self.control_panel.addWidget(self.btn_save_hist)

        # --- FIGURE SIZE (publication output) ---
        self.add_separator()
        self.control_panel.addWidget(QLabel("📐 Figure Size (Publication Output):"))

        size_row = QHBoxLayout()
        for label_text, attr, default, lo, hi, step, dec in [
            ("Width\n(inch)", "spin_fig_width",  14.0, 1.0, 40.0, 0.5, 1),
            ("Height\n(inch)", "spin_fig_height",  7.0, 1.0, 40.0, 0.5, 1),
        ]:
            col = QVBoxLayout()
            col.addWidget(QLabel(label_text))
            sb = QDoubleSpinBox()
            sb.setRange(lo, hi)
            sb.setSingleStep(step)
            sb.setValue(default)
            sb.setDecimals(dec)
            sb.setFixedWidth(70)
            col.addWidget(sb)
            setattr(self, attr, sb)
            size_row.addLayout(col)

        dpi_col = QVBoxLayout()
        dpi_col.addWidget(QLabel("DPI:"))
        self.spin_fig_dpi = QSpinBox()
        self.spin_fig_dpi.setRange(50, 600)
        self.spin_fig_dpi.setSingleStep(50)
        self.spin_fig_dpi.setValue(150)
        self.spin_fig_dpi.setFixedWidth(70)
        dpi_col.addWidget(self.spin_fig_dpi)
        size_row.addLayout(dpi_col)
        self.control_panel.addLayout(size_row)

        self.btn_lock_size = QPushButton("🔒 Lock Size")
        self.btn_lock_size.setCheckable(True)
        self.btn_lock_size.setFixedHeight(35)
        self.btn_lock_size.clicked.connect(self.apply_figure_size)
        self.control_panel.addWidget(self.btn_lock_size)

        self.lbl_info = QLabel("Ready")
        self.lbl_info.setWordWrap(True)
        self.control_panel.addWidget(self.lbl_info)
        self.control_panel.addStretch()

        self.figure = plt.figure(figsize=(14, 7))
        self.canvas = FigureCanvas(self.figure)
        self.aspect_container = AspectRatioWidget(self.canvas, aspect_w=14, aspect_h=7)
        self.layout.addWidget(self.aspect_container, 5)

        self.canvas.mpl_connect('button_press_event', self.on_click)
        self.canvas.mpl_connect('motion_notify_event', self.on_move)
        self.canvas.mpl_connect('button_release_event', self.on_release)

    def apply_figure_size(self, checked):
        w_in = self.spin_fig_width.value()
        h_in = self.spin_fig_height.value()
        dpi  = self.spin_fig_dpi.value()

        self.figure.set_size_inches(w_in, h_in)
        self.figure.set_dpi(dpi)
        self.aspect_container.set_aspect(w_in, h_in)

        if checked:
            px_w = int(w_in * dpi)
            px_h = int(h_in * dpi)
            self.aspect_container.lock(px_w, px_h)
            self.btn_lock_size.setText("🔓 Unlock Size")
        else:
            self.aspect_container.unlock()
            self.btn_lock_size.setText("🔒 Lock Size")

        self.canvas.draw_idle()

    def add_separator(self):
        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setFrameShadow(QFrame.Sunken)
        self.control_panel.addWidget(line)

    def create_slider(self, min_v, max_v, init_v):
        s = QSlider(Qt.Horizontal)
        s.setRange(min_v, max_v)
        s.setValue(init_v)
        s.valueChanged.connect(self.run_analysis)
        self.control_panel.addWidget(s)
        return s

    def toggle_calib(self, checked):
        self.calibrating = checked
        if checked:
            self.btn_calib_mode.setText("📏 Drawing (measure the scale bar)...")
            self.btn_calib_mode.setStyleSheet("background-color: #e67e22; color: white;")
        else:
            self.btn_calib_mode.setText("📏 Draw Calibration Line")
            self.btn_calib_mode.setStyleSheet("")

    def load_image(self):
        path, _ = QFileDialog.getOpenFileName(self, "Select SEM Image", "", "Images (*.jpg *.png *.jpeg *.tif)")
        if path:
            self.filename = os.path.basename(path)
            self.lbl_filename.setText(f"📄 {self.filename}")
            self.img = cv2.imread(path)
            if self.img is None:
                return
            self.gray = cv2.cvtColor(self.img, cv2.COLOR_BGR2GRAY)
            self.manual_data = []
            self.update_calibration()

    def update_calibration(self):
        try:
            scale_px = float(self.txt_scale_px.text())
            real_val = float(self.txt_unit_val.text())
            if scale_px > 0 and real_val > 0:
                self.px_to_unit_base = real_val / scale_px
        except ValueError:
            self.px_to_unit_base = 1.0
        self.run_analysis()

    @staticmethod
    def _smart_bins(data, max_bins=30):
        """
        Produces a stable, clean bin count independent of particle count.
        - Few data points (<15)  -> small fixed count
        - Medium (15-100)        -> Sturges' formula
        - Many (>100)            -> log-scaled, capped at max_bins
        """
        n = len(data)
        if n < 5:
            return 5
        if n < 15:
            return n  # one bar per value
        sturges = int(np.ceil(np.log2(n) + 1))
        return min(sturges, max_bins)

    def run_analysis(self):
        if self.gray is None:
            return

        mode_idx = self.combo_mode.currentIndex()

        c_limit = self.slider_clahe.value()
        thresh_val = self.slider_thresh.value()
        s_val = self.slider_sep.value() / 100.0
        exp_val = self.slider_expand.value()
        m_area = self.slider_area.value()
        m_circ = self.slider_circ.value() / 100.0

        self.lbl_clahe.setText(f"✨ Contrast (CLAHE): {c_limit}")
        self.lbl_thresh.setText(f"⚫⚪ B/W Balance (Threshold): {thresh_val}")
        self.lbl_sep.setText(f"🌊 Separation: {s_val:.2f}")
        self.lbl_expand.setText(f"🟢 Wrap Strength: {exp_val}")
        self.lbl_area.setText(f"🔍 Min. Area: {m_area}")
        self.lbl_circ.setText(f"⭕ Min. Circularity: {m_circ:.2f}")

        # --- Image processing ---
        clahe = cv2.createCLAHE(clipLimit=float(c_limit), tileGridSize=(8, 8))
        cl1 = clahe.apply(self.gray)
        blur = cv2.GaussianBlur(cl1, (5, 5), 0)

        _, thresh = cv2.threshold(blur, thresh_val, 255, cv2.THRESH_BINARY)

        kernel3 = np.ones((3, 3), np.uint8)
        # morphological opening keeps touching particles separable for watershed
        thresh = cv2.morphologyEx(thresh, cv2.MORPH_OPEN, kernel3, iterations=1)

        dist_transform = cv2.distanceTransform(thresh, cv2.DIST_L2, 5)
        _, sure_fg = cv2.threshold(dist_transform, s_val * dist_transform.max(), 255, 0)
        sure_fg = np.uint8(sure_fg)
        unknown = cv2.subtract(thresh, sure_fg)
        _, markers = cv2.connectedComponents(sure_fg)
        markers = markers + 1
        markers[unknown == 255] = 0

        markers = cv2.watershed(self.img.copy(), markers)

        self.auto_data = []
        out_img = self.img.copy()
        valid_contours_info = []

        for m_id in range(2, np.max(markers) + 1):
            mask = np.uint8(markers == m_id)
            if exp_val > 0:
                mask = cv2.dilate(mask, kernel3, iterations=exp_val)
                mask = cv2.bitwise_and(mask, thresh)
            cnts, _ = cv2.findContours(mask, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            if cnts:
                cnt = cnts[0]
                area = cv2.contourArea(cnt)
                perimeter = cv2.arcLength(cnt, True)
                circularity = 0
                if perimeter > 0:
                    circularity = (4 * np.pi * area) / (perimeter * perimeter)

                if area > m_area and circularity > m_circ:
                    if mode_idx == 0:
                        primary_size = np.sqrt(4 * area / np.pi) * self.px_to_unit_base
                        secondary_size = primary_size
                    else:
                        rect = cv2.minAreaRect(cnt)
                        (w, h) = rect[1]
                        primary_size = max(w, h) * self.px_to_unit_base
                        secondary_size = min(w, h) * self.px_to_unit_base

                    self.auto_data.append((round(primary_size, 4), round(circularity, 4), round(secondary_size, 4)))
                    valid_contours_info.append((cnt, primary_size))

        # --- Coloring ---
        if valid_contours_info:
            all_diameters = [info[1] for info in valid_contours_info]
            min_diam = min(all_diameters)
            max_diam = max(all_diameters) if max(all_diameters) != min(all_diameters) else min(all_diameters) + 1

            cmap = matplotlib.colormaps.get_cmap('jet')

            for cnt, primary_size in valid_contours_info:
                norm_val = (primary_size - min_diam) / (max_diam - min_diam)
                color_rgba = cmap(norm_val)
                color_bgr = (int(color_rgba[2] * 255), int(color_rgba[1] * 255), int(color_rgba[0] * 255))
                cv2.drawContours(out_img, [cnt], -1, color_bgr, 2)

        unit = self.combo_unit.currentText()

        for x1, y1, x2, y2, val in self.manual_data:
            cv2.line(out_img, (int(x1), int(y1)), (int(x2), int(y2)), (0, 0, 255), 2)
            cv2.putText(out_img, f"{val:.2f} {unit}", (int((x1 + x2) / 2), int((y1 + y2) / 2) - 5),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 255), 2)

        if self.is_drawing and self.start_point and self.current_mouse_pos:
            x1, y1 = self.start_point
            x2, y2 = self.current_mouse_pos
            color = (255, 128, 0) if self.calibrating else (255, 255, 0)
            cv2.line(out_img, (int(x1), int(y1)), (int(x2), int(y2)), color, 2)
            temp_dist = np.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)
            if not self.calibrating:
                cv2.putText(out_img, f"{temp_dist * self.px_to_unit_base:.2f}", (int(x2), int(y2) - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 0), 2)

        self.last_out_img = out_img
        self.figure.clear()

        ax_img = self.figure.add_subplot(1, 2, 1)
        ax_img.imshow(cv2.cvtColor(out_img, cv2.COLOR_BGR2RGB))
        ax_img.axis('off')
        ax_img.set_title("Processed Image", fontsize=13, fontweight='bold')

        ax_hist = self.figure.add_subplot(1, 2, 2)

        auto_diameters = [data[0] for data in self.auto_data]
        all_vals = auto_diameters + [m[4] for m in self.manual_data]

        if len(all_vals) > 0:
            mu = np.mean(all_vals)
            std = np.std(all_vals)
            mini = np.min(all_vals)
            maxi = np.max(all_vals)

            # -- Left panel statistics text --
            stats_text_qlabel = (
                f"📈 ANALYSIS RESULTS ({unit})\n"
                f"----------------------\n"
                f"Count   : {len(all_vals)}\n"
                f"Mean    : {mu:.3f}\n"
                f"Std. Dev: {std:.3f}\n"
                f"Min     : {mini:.3f}\n"
                f"Max     : {maxi:.3f}"
            )
            self.lbl_stats.setText(stats_text_qlabel)

            # -- Histogram styling --
            ax_hist.set_axisbelow(True)
            ax_hist.grid(color='grey', linestyle='--', linewidth=0.5, alpha=0.4)
            ax_hist.spines['top'].set_visible(False)
            ax_hist.spines['right'].set_visible(False)
            ax_hist.spines['left'].set_linewidth(1.2)
            ax_hist.spines['bottom'].set_linewidth(1.2)
            ax_hist.spines['left'].set_color('black')
            ax_hist.spines['bottom'].set_color('black')

            # -- Smart, stable bin count --
            n_bins = self._smart_bins(all_vals, max_bins=30)

            counts, bins, patches = ax_hist.hist(
                all_vals,
                bins=n_bins,
                density=False,
                color='#3498db',
                alpha=0.82,
                edgecolor='white',
                linewidth=0.8,
                label='Data'
            )

            # -- Gaussian fit --
            if len(all_vals) > 2 and std > 0:
                xmin, xmax = ax_hist.get_xlim()
                x = np.linspace(xmin, xmax, 300)
                bin_width = bins[1] - bins[0]
                p = norm.pdf(x, mu, std) * len(all_vals) * bin_width
                ax_hist.plot(x, p, color='#e74c3c', linewidth=2.5, label='Gaussian Fit', zorder=5)
                ax_hist.fill_between(x, 0, p, color='#e74c3c', alpha=0.08)

            # -- Axis labels --
            x_label_text = f"Particle Size ({unit})" if mode_idx == 0 else f"Max. Length ({unit})"
            title_text   = "Particle Size Distribution"  if mode_idx == 0 else "Max. Length Distribution"

            ax_hist.set_xlabel(x_label_text, fontsize=12, fontweight='bold', color='black')
            ax_hist.set_ylabel("Count", fontsize=12, fontweight='bold', color='black')
            ax_hist.set_title(title_text, fontsize=14, fontweight='bold', color='black')
            ax_hist.tick_params(axis='both', which='major', labelsize=11, colors='black')

            # Integer ticks on the y axis
            ax_hist.yaxis.set_major_locator(plt.MaxNLocator(integer=True))

            legend = ax_hist.legend(frameon=True, fancybox=True, shadow=True, borderpad=1)
            legend.get_frame().set_facecolor('white')

            # -- Top-right statistics box --
            stats_text_hist_box = (
                f"Mean     : {mu:.3f} {unit}\n"
                f"Std. Dev : {std:.3f} {unit}\n"
                f"Min / Max: {mini:.3f} / {maxi:.3f}\n"
                f"N        : {len(all_vals)}\n"
                f"Bins     : {n_bins}"
            )
            box_style = dict(boxstyle='round,pad=0.6', facecolor='#fdfefe', alpha=0.92, edgecolor='#aab7b8')
            ax_hist.text(
                0.97, 0.97, stats_text_hist_box,
                transform=ax_hist.transAxes,
                verticalalignment='top', horizontalalignment='right',
                fontsize=9.5,
                bbox=box_style,
                color='#2c3e50',
                linespacing=1.6
            )

        else:
            self.lbl_stats.setText("📈 Analysis Results:\nWaiting for data...")
            ax_hist.text(0.5, 0.5, "Waiting for data...", ha='center', va='center', fontsize=14, color='grey')
            ax_hist.axis('off')

        self.figure.tight_layout(pad=2.0)
        self.canvas.draw()
        self.lbl_info.setText(f"Total measurements: {len(all_vals)}")

    def on_click(self, event):
        if event.inaxes is None or self.img is None:
            return
        if event.xdata is not None and event.xdata < self.img.shape[1]:
            self.is_drawing = True
            self.start_point = (event.xdata, event.ydata)

    def on_move(self, event):
        if not self.is_drawing or event.xdata is None:
            return
        self.current_mouse_pos = (event.xdata, event.ydata)
        self.run_analysis()

    def on_release(self, event):
        if not self.is_drawing or event.xdata is None:
            self.is_drawing = False
            return

        self.is_drawing = False
        x1, y1 = self.start_point
        x2, y2 = event.xdata, event.ydata
        pixel_dist = np.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2)

        if pixel_dist < 2:
            return

        if self.calibrating:
            self.txt_scale_px.setText(str(round(pixel_dist, 2)))
            cut_y = int(max(y1, y2)) - 5
            if self.img is not None and cut_y > 100:
                self.img = self.img[:cut_y, :]
                self.gray = cv2.cvtColor(self.img, cv2.COLOR_BGR2GRAY)
                self.lbl_info.setText("✅ Calibration done; bottom info bar cropped.")
            self.btn_calib_mode.setChecked(False)
        else:
            real_dist = pixel_dist * self.px_to_unit_base
            self.manual_data.append((x1, y1, x2, y2, round(real_dist, 4)))

        self.run_analysis()

    def undo_manual(self):
        if self.manual_data:
            self.manual_data.pop()
            self.lbl_info.setText("↩️ Last manual line removed.")
            self.run_analysis()
        else:
            self.lbl_info.setText("⚠️ No manual line to undo.")

    def clear_manual(self):
        self.manual_data = []
        self.lbl_info.setText("🗑️ All manual measurements cleared.")
        self.run_analysis()

    def save_processed_image(self):
        if self.last_out_img is None:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save Image", f"analysis_{self.filename}",
                                              "PNG (*.png);;JPG (*.jpg)")
        if path:
            cv2.imwrite(path, self.last_out_img)
            self.lbl_info.setText(f"✅ Saved: {os.path.basename(path)}")

    def save_csv(self):
        unit = self.combo_unit.currentText()
        mode_idx = self.combo_mode.currentIndex()
        prim_col = "Diameter" if mode_idx == 0 else "Max_Length"

        data_list = []
        for i, (prim, circ, sec) in enumerate(self.auto_data, 1):
            data_list.append({
                "ID": i,
                f"{prim_col}_{unit}": prim,
                f"Short_Side_{unit}": sec,
                "Circularity": circ,
                "Type": "Auto"
            })

        start_id = len(self.auto_data) + 1
        for i, m in enumerate(self.manual_data, start_id):
            data_list.append({
                "ID": i,
                f"{prim_col}_{unit}": m[4],
                f"Short_Side_{unit}": "N/A",
                "Circularity": "N/A",
                "Type": "Manual"
            })

        if not data_list:
            self.lbl_info.setText("⚠️ No data to save.")
            return

        path, _ = QFileDialog.getSaveFileName(self, "Save", f"analysis_{self.filename}.csv", "CSV (*.csv)")
        if path:
            df = pd.DataFrame(data_list)
            df.to_csv(path, index=False, encoding='utf-8-sig')
            self.lbl_info.setText(f"✅ CSV data saved: {os.path.basename(path)}")

    def save_histogram(self):
        if len(self.figure.axes) < 2 or (not self.auto_data and not self.manual_data):
            self.lbl_info.setText("⚠️ No histogram data to save!")
            return

        path, _ = QFileDialog.getSaveFileName(
            self,
            "Save Histogram",
            f"histogram_{self.filename.split('.')[0]}.png",
            "PNG Image (*.png);;JPEG Image (*.jpg)"
        )

        if path:
            try:
                ax_hist = self.figure.axes[1]
                extent = ax_hist.get_tightbbox(self.canvas.renderer).transformed(
                    self.figure.dpi_scale_trans.inverted()
                )
                save_dpi = self.spin_fig_dpi.value() if hasattr(self, 'spin_fig_dpi') else 300
                self.figure.savefig(path, bbox_inches=extent.expanded(1.1, 1.1), dpi=save_dpi)
                self.lbl_info.setText(f"✅ Histogram saved: {os.path.basename(path)}")
            except Exception as e:
                QMessageBox.critical(self, "Error", f"A problem occurred while saving the histogram:\n{str(e)}")


if __name__ == "__main__":
    app = QApplication(sys.argv)
    window = SEMAnalyzer()
    window.show()
    sys.exit(app.exec_())
