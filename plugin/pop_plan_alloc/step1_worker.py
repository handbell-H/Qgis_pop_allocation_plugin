"""
1단계: 신규 건축물량 계산 → 시군구별 연도별 기존/신규 주택호수 CSV 출력

처리 흐름:
  A. 격자 × 사업지구 공간 중첩
     → 사업지구별 겹치는 시군구 목록(distinct) → n
     → newHouseYY / n 을 각 시군구에 합산
  B. 주택호수 Excel 로드
     → 시군구코드별 기준(2022) 주택호수
  C. 연도별 기존/신규 계산
     기존호수_t = base + Σ(t 이전 연도 신규호수)  ← 해당 연도 이전까지 누적
     신규호수_t = 해당 연도 신규건축호수
  D. CSV 저장
"""

import csv
from collections import defaultdict

from qgis.core import QgsSpatialIndex, QgsFeatureRequest, QgsCoordinateTransform, QgsProject

YEARS = [2025, 2030, 2035, 2040]
ZONE_FIELDS = {2025: 'newHouse25', 2030: 'newHouse30', 2035: 'newHouse35', 2040: 'newHouse40'}


def run_step1(grid_layer, zone_layer, excel_path, csv_path, log_fn):
    """
    Returns:
        dict  {sgg_cd_h(int): {'sgg_nm': str, 'house_base': int,
                               'new': {yr: float}, 'house': {yr: float}}}
    """
    log_fn('━' * 50)
    log_fn('[Step A] 공간 중첩 — 사업지구별 겹치는 시군구 계산')
    new_house = _intersect(grid_layer, zone_layer, log_fn)

    log_fn('━' * 50)
    log_fn('[Step B] 주택호수 Excel 로드')
    base_map = _load_excel(excel_path, log_fn)   # {sd_sgg_nm: 주택호수}

    log_fn('━' * 50)
    log_fn('[Step C] 시군구 목록 구성 및 누적 계산')
    result = _build_result(grid_layer, new_house, base_map, log_fn)

    log_fn('━' * 50)
    log_fn('[Step D] CSV 저장')
    _save_csv(result, csv_path, log_fn)

    return result


# ── A. 공간 중첩 ──────────────────────────────────────────
def _intersect(grid_layer, zone_layer, log_fn):
    """
    Returns:
        {sgg_cd_h(int): {yr(int): float}}  — 시군구별 연도별 신규 건축호수 합계
    """
    # 격자 공간 인덱스 구축
    log_fn('  격자 공간 인덱스 구축 중...')
    spatial_idx = QgsSpatialIndex(grid_layer.getFeatures())
    grid_count  = grid_layer.featureCount()
    log_fn(f'  격자 수: {grid_count:,}')

    # gid → (sgg_cd_h, geometry) 캐시
    gid_sgg = {}
    gid_geom = {}
    for feat in grid_layer.getFeatures():
        gid = feat['gid']
        gid_sgg[gid]  = int(feat['sgg_cd_h'])
        gid_geom[gid] = feat.geometry()

    new_house = defaultdict(lambda: {yr: 0.0 for yr in YEARS})

    zone_count = zone_layer.featureCount()
    log_fn(f'  사업지구 수: {zone_count}')

    # CRS가 다를 경우 사업지구 → 격자 CRS로 변환
    grid_crs = grid_layer.crs()
    zone_crs = zone_layer.crs()
    transform = None
    if grid_crs != zone_crs:
        log_fn(f'  CRS 변환: {zone_crs.authid()} → {grid_crs.authid()}')
        transform = QgsCoordinateTransform(zone_crs, grid_crs, QgsProject.instance())

    for i, zone_feat in enumerate(zone_layer.getFeatures()):
        zone_geom = zone_feat.geometry()
        if transform:
            zone_geom.transform(transform)
        zone_name = zone_feat['zoneName'] or f'fid={zone_feat.id()}'

        # 연도별 신규 건축호수 (NULL → 0)
        new_vals = {yr: int(zone_feat[fld] or 0) for yr, fld in ZONE_FIELDS.items()}
        if all(v == 0 for v in new_vals.values()):
            log_fn(f'  [{i+1}/{zone_count}] {zone_name} — 신규건축 없음, 건너뜀')
            continue

        # 공간 인덱스로 후보 격자 조회 후 실제 교차 확인
        candidate_ids = spatial_idx.intersects(zone_geom.boundingBox())
        sgg_set = set()
        request = QgsFeatureRequest().setFilterFids(candidate_ids)
        for grid_feat in grid_layer.getFeatures(request):
            gid = grid_feat['gid']
            if gid_geom[gid].intersects(zone_geom):
                sgg_set.add(gid_sgg[gid])

        if not sgg_set:
            log_fn(f'  [{i+1}/{zone_count}] {zone_name} — 교차 격자 없음, 건너뜀')
            continue

        n = len(sgg_set)
        yr_summary = {yr: v for yr, v in new_vals.items() if v > 0}
        log_fn(f'  [{i+1}/{zone_count}] {zone_name} — {n}개 시군구, {yr_summary}')

        for sgg in sgg_set:
            for yr, val in new_vals.items():
                if val > 0:
                    new_house[sgg][yr] += val / n

    return new_house


# ── B. Excel 로드 ─────────────────────────────────────────
def _load_excel(excel_path, log_fn):
    """Returns {sd_sgg_nm(str): 주택호수(int)}"""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(excel_path, read_only=True, data_only=True)
        ws = wb.active
        base_map = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row[0]:
                continue
            sido, sgg_nm, count = row[0], row[1], row[2]
            full_nm = f'{sido} {sgg_nm}'
            base_map[full_nm] = int(count) if count else 0
        wb.close()
        log_fn(f'  {len(base_map)}개 시군구 주택호수 로드 완료')
        return base_map
    except ImportError:
        # openpyxl 없을 경우 xlrd 시도
        import xlrd
        wb = xlrd.open_workbook(excel_path)
        ws = wb.sheet_by_index(0)
        base_map = {}
        for r in range(1, ws.nrows):
            sido   = ws.cell_value(r, 0)
            sgg_nm = ws.cell_value(r, 1)
            count  = ws.cell_value(r, 2)
            full_nm = f'{sido} {sgg_nm}'
            base_map[full_nm] = int(count) if count else 0
        log_fn(f'  {len(base_map)}개 시군구 주택호수 로드 완료 (xlrd)')
        return base_map


# ── C. 연도별 기존/신규 계산 ──────────────────────────────
def _build_result(grid_layer, new_house, base_map, log_fn):
    """
    격자 레이어에서 시군구 목록(sgg_cd_h, sd_sgg_nm) 추출 후
    연도별 기존호수 / 신규호수 계산.

    기존호수_t = base + Σ(t 이전 연도 신규호수)
    신규호수_t = 해당 연도 신규건축호수

    Returns:
        {sgg_cd_h(int): {'sgg_nm': str,
                         'existing': {yr: float},   # 기존호수_t
                         'new':      {yr: float}}}  # 신규호수_t
    """
    sgg_info = {}
    for feat in grid_layer.getFeatures():
        sgg = int(feat['sgg_cd_h'])
        if sgg not in sgg_info:
            sgg_info[sgg] = feat['sd_sgg_nm']

    result = {}
    unmatched = []

    for sgg, sgg_nm in sorted(sgg_info.items()):
        house_base = base_map.get(sgg_nm)
        if house_base is None:
            unmatched.append(sgg_nm)
            house_base = 0

        new_vals = new_house.get(sgg, {yr: 0.0 for yr in YEARS})

        # 기존호수_t = base + 이전 연도까지 누적 (해당 연도 신규 포함 안 함)
        cumulative = 0.0
        existing_by_yr = {}
        for yr in YEARS:
            existing_by_yr[yr] = house_base + cumulative   # 이 연도 신규 더하기 전
            cumulative += new_vals.get(yr, 0.0)            # 이 연도 신규 누적

        result[sgg] = {
            'sgg_nm':   sgg_nm,
            'existing': {yr: round(existing_by_yr[yr], 2) for yr in YEARS},
            'new':      {yr: round(new_vals.get(yr, 0.0), 2) for yr in YEARS},
        }

    if unmatched:
        log_fn(f'  [경고] Excel 미매칭 시군구 (주택호수=0 처리): {unmatched}')

    log_fn(f'  {len(result)}개 시군구 계산 완료')
    return result


# ── D. CSV 저장 ───────────────────────────────────────────
def _save_csv(result, csv_path, log_fn):
    fieldnames = [
        'sgg_cd_h', 'sgg_nm',
        '기존호수_2025', '신규호수_2025',
        '기존호수_2030', '신규호수_2030',
        '기존호수_2035', '신규호수_2035',
        '기존호수_2040', '신규호수_2040',
    ]
    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for sgg, d in sorted(result.items()):
            writer.writerow({
                'sgg_cd_h':    sgg,
                'sgg_nm':      d['sgg_nm'],
                '기존호수_2025': d['existing'][2025],
                '신규호수_2025': d['new'][2025],
                '기존호수_2030': d['existing'][2030],
                '신규호수_2030': d['new'][2030],
                '기존호수_2035': d['existing'][2035],
                '신규호수_2035': d['new'][2035],
                '기존호수_2040': d['existing'][2040],
                '신규호수_2040': d['new'][2040],
            })
    log_fn(f'  {len(result)}개 시군구 → {csv_path}')
