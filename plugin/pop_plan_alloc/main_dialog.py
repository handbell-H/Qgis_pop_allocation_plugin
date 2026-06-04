from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QTabWidget, QWidget,
    QLabel, QPushButton, QPlainTextEdit,
    QFormLayout, QGroupBox, QDoubleSpinBox, QSpinBox,
)
from PyQt5.QtCore import Qt
from qgis.gui import QgsFileWidget


class MainDialog(QDialog):
    def __init__(self, iface, parent=None):
        super().__init__(parent)
        self.iface = iface
        self.session = {}
        self._build_ui()

    def _build_ui(self):
        self.setWindowTitle('시군구단위 장래인구 격자배분 (계획인구 반영)')
        self.setMinimumWidth(560)
        self.setWindowFlags(self.windowFlags() | Qt.WindowMaximizeButtonHint)

        root = QVBoxLayout(self)
        tabs = QTabWidget()
        root.addWidget(tabs)

        tabs.addTab(self._tab1(), '1단계  신규건축물량 계산')
        tabs.addTab(self._tab2(), '2단계  개발/비개발 인구 배분')
        tabs.addTab(self._tab3(), '3단계  격자 배분')
        tabs.addTab(self._tab4(), '4단계  폐업 시뮬레이션')

    # ── Tab 1 ──────────────────────────────────────────────
    def _tab1(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        grp_in = QGroupBox('입력')
        form = QFormLayout(grp_in)
        form.setLabelAlignment(Qt.AlignRight)

        self.fw_grid1 = QgsFileWidget()
        self.fw_grid1.setFilter('Shapefile (*.shp)')
        self.fw_grid1.setToolTip('격자_인구.shp — gid, sgg_cd_h, sd_sgg_nm, pop_r_21 컬럼 필요')
        form.addRow('격자 레이어 (SHP)', self.fw_grid1)

        self.fw_zone1 = QgsFileWidget()
        self.fw_zone1.setFilter('GeoPackage (*.gpkg)')
        self.fw_zone1.setToolTip('사업지구_건축호수.gpkg — zoneName, newHouse25/30/35/40 컬럼 필요')
        form.addRow('사업지구 레이어 (GPKG)', self.fw_zone1)

        self.fw_excel1 = QgsFileWidget()
        self.fw_excel1.setFilter('Excel 파일 (*.xlsx *.xls)')
        self.fw_excel1.setToolTip('인구총조사_주택호수_22년.xlsx — 시도, 시군구, 주택호수 컬럼')
        form.addRow('주택호수 Excel', self.fw_excel1)

        layout.addWidget(grp_in)

        grp_out = QGroupBox('출력')
        form_out = QFormLayout(grp_out)
        form_out.setLabelAlignment(Qt.AlignRight)

        self.fw_csv1 = QgsFileWidget()
        self.fw_csv1.setStorageMode(QgsFileWidget.SaveFile)
        self.fw_csv1.setFilter('CSV 파일 (*.csv)')
        form_out.addRow('저장 경로 (CSV)', self.fw_csv1)

        layout.addWidget(grp_out)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_run1 = QPushButton('실행')
        self.btn_run1.setFixedWidth(100)
        self.btn_run1.clicked.connect(self._run_step1)
        btn_row.addWidget(self.btn_run1)
        layout.addLayout(btn_row)

        self.log1 = QPlainTextEdit()
        self.log1.setReadOnly(True)
        self.log1.setFixedHeight(200)
        self.log1.setPlaceholderText('실행 로그가 여기 출력됩니다.')
        layout.addWidget(self.log1)
        layout.addStretch()

        return w

    # ── Tab 2 ──────────────────────────────────────────────
    def _tab2(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        grp_in = QGroupBox('입력')
        form = QFormLayout(grp_in)
        form.setLabelAlignment(Qt.AlignRight)

        self.fw_step1_csv = QgsFileWidget()
        self.fw_step1_csv.setFilter('CSV 파일 (*.csv)')
        self.fw_step1_csv.setToolTip('1단계 출력 CSV — sgg_cd_h, sgg_nm, 기존호수_YYYY, 신규호수_YYYY 컬럼')
        form.addRow('1단계 결과 CSV', self.fw_step1_csv)

        self.fw_koti = QgsFileWidget()
        self.fw_koti.setFilter('Excel 파일 (*.xlsx *.xls)')
        self.fw_koti.setToolTip('KOTI_장래인구_25_40.xlsx — 시도, 시군구, KOTI인구_25/30/35/40 컬럼')
        form.addRow('KOTI 장래인구 Excel', self.fw_koti)

        layout.addWidget(grp_in)

        grp_out = QGroupBox('출력')
        form_out = QFormLayout(grp_out)
        form_out.setLabelAlignment(Qt.AlignRight)

        self.fw_csv2 = QgsFileWidget()
        self.fw_csv2.setStorageMode(QgsFileWidget.SaveFile)
        self.fw_csv2.setFilter('CSV 파일 (*.csv)')
        form_out.addRow('저장 경로 (CSV)', self.fw_csv2)

        layout.addWidget(grp_out)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_run2 = QPushButton('실행')
        self.btn_run2.setFixedWidth(100)
        self.btn_run2.clicked.connect(self._run_step2)
        btn_row.addWidget(self.btn_run2)
        layout.addLayout(btn_row)

        self.log2 = QPlainTextEdit()
        self.log2.setReadOnly(True)
        self.log2.setFixedHeight(200)
        self.log2.setPlaceholderText('실행 로그가 여기 출력됩니다.')
        layout.addWidget(self.log2)
        layout.addStretch()

        return w

    # ── Tab 3 ──────────────────────────────────────────────
    def _tab3(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        grp_in = QGroupBox('입력')
        form = QFormLayout(grp_in)
        form.setLabelAlignment(Qt.AlignRight)

        self.fw_grid3 = QgsFileWidget()
        self.fw_grid3.setFilter('Shapefile (*.shp)')
        self.fw_grid3.setToolTip('격자_인구.shp — gid, sgg_cd_h, pop_r_21 컬럼 필요')
        form.addRow('격자 레이어 (SHP)', self.fw_grid3)

        self.fw_poi3 = QgsFileWidget()
        self.fw_poi3.setFilter('Shapefile (*.shp)')
        self.fw_poi3.setToolTip('격자_정책관심구역.shp — GRID_1K_CD 컬럼 필요')
        form.addRow('정책관심구역 레이어 (SHP)', self.fw_poi3)

        self.fw_zone3 = QgsFileWidget()
        self.fw_zone3.setFilter('GeoPackage (*.gpkg)')
        self.fw_zone3.setToolTip('사업지구_건축호수.gpkg — newHouse25/30/35/40 컬럼 필요')
        form.addRow('사업지구 레이어 (GPKG)', self.fw_zone3)

        self.fw_step2_csv = QgsFileWidget()
        self.fw_step2_csv.setFilter('CSV 파일 (*.csv)')
        self.fw_step2_csv.setToolTip('2단계 출력 CSV')
        form.addRow('2단계 결과 CSV', self.fw_step2_csv)

        layout.addWidget(grp_in)

        # 지수 파라미터
        grp_param = QGroupBox('배분 지수 파라미터')
        fp = QFormLayout(grp_param)
        fp.setLabelAlignment(Qt.AlignRight)

        self.sp_a = self._spinbox(1.1)
        self.sp_b = self._spinbox(0.9)
        self.sp_c = self._spinbox(0.9)
        self.sp_d = self._spinbox(1.1)
        fp.addRow('a  (거점·ratio≥1, 집중 강화)', self.sp_a)
        fp.addRow('b  (거점·ratio<1, 감소 완화)', self.sp_b)
        fp.addRow('c  (비거점·ratio≥1, 집중 억제)', self.sp_c)
        fp.addRow('d  (비거점·ratio<1, 감소 강화)', self.sp_d)

        layout.addWidget(grp_param)

        grp_out = QGroupBox('출력')
        form_out = QFormLayout(grp_out)
        form_out.setLabelAlignment(Qt.AlignRight)

        self.fw_shp3 = QgsFileWidget()
        self.fw_shp3.setStorageMode(QgsFileWidget.SaveFile)
        self.fw_shp3.setFilter('Shapefile (*.shp)')
        form_out.addRow('저장 경로 (SHP)', self.fw_shp3)

        layout.addWidget(grp_out)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_run3 = QPushButton('실행')
        self.btn_run3.setFixedWidth(100)
        self.btn_run3.clicked.connect(self._run_step3)
        btn_row.addWidget(self.btn_run3)
        layout.addLayout(btn_row)

        self.log3 = QPlainTextEdit()
        self.log3.setReadOnly(True)
        self.log3.setFixedHeight(200)
        self.log3.setPlaceholderText('실행 로그가 여기 출력됩니다.')
        layout.addWidget(self.log3)
        layout.addStretch()

        return w

    # ── Tab 4 ──────────────────────────────────────────────
    def _tab4(self):
        w = QWidget()
        layout = QVBoxLayout(w)
        layout.setSpacing(10)

        grp_in = QGroupBox('입력')
        form = QFormLayout(grp_in)
        form.setLabelAlignment(Qt.AlignRight)

        self.fw_grid4 = QgsFileWidget()
        self.fw_grid4.setFilter('Shapefile (*.shp)')
        self.fw_grid4.setToolTip('3단계 출력 SHP — pop_2025/2030/2035/2040 컬럼 필요')
        form.addRow('격자 레이어 (SHP)', self.fw_grid4)

        self.fw_poi4 = QgsFileWidget()
        self.fw_poi4.setFilter('Shapefile (*.shp)')
        self.fw_poi4.setToolTip('폐업 분석 대상 시설 POI SHP')
        form.addRow('POI 레이어 (SHP)', self.fw_poi4)

        layout.addWidget(grp_in)

        grp_param = QGroupBox('파라미터')
        fp = QFormLayout(grp_param)
        fp.setLabelAlignment(Qt.AlignRight)

        self.sp_radius = QSpinBox()
        self.sp_radius.setRange(1, 100000)
        self.sp_radius.setSingleStep(100)
        self.sp_radius.setValue(500)
        self.sp_radius.setSuffix('  m')
        self.sp_radius.setFixedWidth(100)
        fp.addRow('서비스 반경', self.sp_radius)

        self.sp_minpop = QSpinBox()
        self.sp_minpop.setRange(1, 9999999)
        self.sp_minpop.setSingleStep(100)
        self.sp_minpop.setValue(2000)
        self.sp_minpop.setSuffix('  명')
        self.sp_minpop.setFixedWidth(100)
        fp.addRow('최소 배후인구 (임계값)', self.sp_minpop)

        layout.addWidget(grp_param)

        grp_out = QGroupBox('출력')
        form_out = QFormLayout(grp_out)
        form_out.setLabelAlignment(Qt.AlignRight)

        self.fw_gpkg4 = QgsFileWidget()
        self.fw_gpkg4.setStorageMode(QgsFileWidget.SaveFile)
        self.fw_gpkg4.setFilter('GeoPackage (*.gpkg)')
        form_out.addRow('저장 경로 (GPKG)', self.fw_gpkg4)

        layout.addWidget(grp_out)

        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_run4 = QPushButton('실행')
        self.btn_run4.setFixedWidth(100)
        self.btn_run4.clicked.connect(self._run_step4)
        btn_row.addWidget(self.btn_run4)
        layout.addLayout(btn_row)

        self.log4 = QPlainTextEdit()
        self.log4.setReadOnly(True)
        self.log4.setFixedHeight(200)
        self.log4.setPlaceholderText('실행 로그가 여기 출력됩니다.')
        layout.addWidget(self.log4)
        layout.addStretch()

        return w

    def _spinbox(self, default):
        sb = QDoubleSpinBox()
        sb.setRange(0.01, 10.0)
        sb.setSingleStep(0.05)
        sb.setDecimals(2)
        sb.setValue(default)
        sb.setFixedWidth(80)
        return sb

    # ── GPKG 로드 헬퍼 ────────────────────────────────────
    def _load_gpkg(self, path):
        """GPKG 파일의 첫 번째 레이어를 QgsVectorLayer로 반환"""
        from qgis.core import QgsVectorLayer
        try:
            from osgeo import ogr
            ds = ogr.Open(path)
            if ds and ds.GetLayerCount() > 0:
                layer_name = ds.GetLayer(0).GetName()
                ds = None
                return QgsVectorLayer(f'{path}|layername={layer_name}', 'zone', 'ogr')
        except ImportError:
            pass
        return QgsVectorLayer(path, 'zone', 'ogr')

    # ── Step 1 실행 ────────────────────────────────────────
    def _run_step1(self):
        from .step1_worker import run_step1
        from qgis.core import QgsVectorLayer

        grid_path  = self.fw_grid1.filePath()
        zone_path  = self.fw_zone1.filePath()
        excel_path = self.fw_excel1.filePath()
        csv_path   = self.fw_csv1.filePath()

        self.log1.clear()

        errors = []
        if not grid_path:
            errors.append('격자 레이어(SHP)를 선택하세요.')
        if not zone_path:
            errors.append('사업지구 레이어(GPKG)를 선택하세요.')
        if not excel_path:
            errors.append('주택호수 Excel 파일을 선택하세요.')
        if not csv_path:
            errors.append('출력 CSV 경로를 지정하세요.')
        if errors:
            for e in errors:
                self._log1(f'[오류] {e}')
            return

        grid_layer = QgsVectorLayer(grid_path, 'grid', 'ogr')
        if not grid_layer.isValid():
            self._log1(f'[오류] 격자 레이어 로드 실패: {grid_path}')
            return

        zone_layer = self._load_gpkg(zone_path)
        if not zone_layer.isValid():
            self._log1(f'[오류] 사업지구 레이어 로드 실패: {zone_path}')
            return

        self.btn_run1.setEnabled(False)
        try:
            result = run_step1(
                grid_layer=grid_layer,
                zone_layer=zone_layer,
                excel_path=excel_path,
                csv_path=csv_path,
                log_fn=self._log1,
            )
            self.session['step1'] = result
            self._log1('─' * 50)
            self._log1(f'완료: {csv_path}')
        except Exception as e:
            self._log1(f'[오류] {e}')
            import traceback
            self._log1(traceback.format_exc())
        finally:
            self.btn_run1.setEnabled(True)

    # ── Step 2 실행 ────────────────────────────────────────
    def _run_step2(self):
        from .step2_worker import run_step2

        step1_csv  = self.fw_step1_csv.filePath()
        koti_path  = self.fw_koti.filePath()
        csv_path   = self.fw_csv2.filePath()

        self.log2.clear()

        errors = []
        if not step1_csv:
            errors.append('1단계 결과 CSV를 선택하세요.')
        if not koti_path:
            errors.append('KOTI 장래인구 Excel을 선택하세요.')
        if not csv_path:
            errors.append('출력 CSV 경로를 지정하세요.')
        if errors:
            for e in errors:
                self._log2(f'[오류] {e}')
            return

        self.btn_run2.setEnabled(False)
        try:
            result = run_step2(
                step1_csv_path=step1_csv,
                koti_excel_path=koti_path,
                csv_path=csv_path,
                log_fn=self._log2,
            )
            self.session['step2'] = result
            self._log2('─' * 50)
            self._log2(f'완료: {csv_path}')
        except Exception as e:
            self._log2(f'[오류] {e}')
            import traceback
            self._log2(traceback.format_exc())
        finally:
            self.btn_run2.setEnabled(True)

    # ── Step 3 실행 ────────────────────────────────────────
    def _run_step3(self):
        from .step3_worker import run_step3
        from qgis.core import QgsVectorLayer

        grid_path  = self.fw_grid3.filePath()
        poi_path   = self.fw_poi3.filePath()
        zone_path  = self.fw_zone3.filePath()
        step2_csv  = self.fw_step2_csv.filePath()
        shp_path   = self.fw_shp3.filePath()

        self.log3.clear()

        errors = []
        if not grid_path:
            errors.append('격자 레이어(SHP)를 선택하세요.')
        if not poi_path:
            errors.append('정책관심구역 레이어(SHP)를 선택하세요.')
        if not zone_path:
            errors.append('사업지구 레이어(GPKG)를 선택하세요.')
        if not step2_csv:
            errors.append('2단계 결과 CSV를 선택하세요.')
        if not shp_path:
            errors.append('출력 SHP 경로를 지정하세요.')
        if errors:
            for e in errors:
                self._log3(f'[오류] {e}')
            return

        grid_layer = QgsVectorLayer(grid_path, 'grid', 'ogr')
        if not grid_layer.isValid():
            self._log3(f'[오류] 격자 레이어 로드 실패: {grid_path}')
            return

        poi_layer = QgsVectorLayer(poi_path, 'poi', 'ogr')
        if not poi_layer.isValid():
            self._log3(f'[오류] 정책관심구역 레이어 로드 실패: {poi_path}')
            return

        zone_layer = self._load_gpkg(zone_path)
        if not zone_layer.isValid():
            self._log3(f'[오류] 사업지구 레이어 로드 실패: {zone_path}')
            return

        self.btn_run3.setEnabled(False)
        try:
            result = run_step3(
                grid_layer=grid_layer,
                poi_layer=poi_layer,
                zone_layer=zone_layer,
                step2_csv_path=step2_csv,
                output_shp_path=shp_path,
                param_a=self.sp_a.value(),
                param_b=self.sp_b.value(),
                param_c=self.sp_c.value(),
                param_d=self.sp_d.value(),
                log_fn=self._log3,
            )
            self.session['step3'] = result
            self._log3('─' * 50)
            self._log3(f'완료: {shp_path}')
        except Exception as e:
            self._log3(f'[오류] {e}')
            import traceback
            self._log3(traceback.format_exc())
        finally:
            self.btn_run3.setEnabled(True)

    # ── Step 4 실행 ────────────────────────────────────────
    def _run_step4(self):
        from .step4_worker import run_step4
        from qgis.core import QgsVectorLayer

        grid_path = self.fw_grid4.filePath()
        poi_path  = self.fw_poi4.filePath()
        gpkg_path = self.fw_gpkg4.filePath()

        self.log4.clear()

        errors = []
        if not grid_path:
            errors.append('격자 레이어(SHP)를 선택하세요.')
        if not poi_path:
            errors.append('POI 레이어(SHP)를 선택하세요.')
        if not gpkg_path:
            errors.append('출력 GPKG 경로를 지정하세요.')
        if errors:
            for e in errors:
                self._log4(f'[오류] {e}')
            return

        grid_layer = QgsVectorLayer(grid_path, 'grid', 'ogr')
        if not grid_layer.isValid():
            self._log4(f'[오류] 격자 레이어 로드 실패: {grid_path}')
            return

        poi_layer = QgsVectorLayer(poi_path, 'poi', 'ogr')
        if not poi_layer.isValid():
            self._log4(f'[오류] POI 레이어 로드 실패: {poi_path}')
            return

        self.btn_run4.setEnabled(False)
        try:
            result = run_step4(
                grid_layer=grid_layer,
                poi_layer=poi_layer,
                output_gpkg_path=gpkg_path,
                radius_m=self.sp_radius.value(),
                min_pop=self.sp_minpop.value(),
                log_fn=self._log4,
            )
            self.session['step4'] = result
            self._log4('─' * 50)
            self._log4(f'완료: {gpkg_path}')
        except Exception as e:
            self._log4(f'[오류] {e}')
            import traceback
            self._log4(traceback.format_exc())
        finally:
            self.btn_run4.setEnabled(True)

    def _log1(self, msg):
        self.log1.appendPlainText(msg)
        self.log1.ensureCursorVisible()

    def _log2(self, msg):
        self.log2.appendPlainText(msg)
        self.log2.ensureCursorVisible()

    def _log3(self, msg):
        self.log3.appendPlainText(msg)
        self.log3.ensureCursorVisible()

    def _log4(self, msg):
        self.log4.appendPlainText(msg)
        self.log4.ensureCursorVisible()
