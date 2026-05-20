"""
3단계: KOTI 인구를 격자에 배분

비개발지구: 정책관심구역(거점) 가중치 기반 지수 배분
개발지구:   시군구 내 개발격자에 균등 배분

연도 순서: 2025 → 2030 → 2035 → 2040
  - 개발격자는 사업지구(해당 연도 newHouseYY > 0)와 교차하는 격자
  - 개발격자는 다음 연도에 정책관심구역(거점)으로 추가
  - ratio는 매 연도 배분 결과(전체 격자 기준)로 갱신
"""

import csv
import os
from collections import defaultdict

from qgis.core import (
    QgsSpatialIndex, QgsFeatureRequest,
    QgsVectorFileWriter, QgsFields, QgsField, QgsFeature,
    QgsCoordinateReferenceSystem, QgsWkbTypes,
    QgsCoordinateTransform, QgsProject,
)
from PyQt5.QtCore import QVariant

YEARS = [2025, 2030, 2035, 2040]
ZONE_YEAR_FIELDS = {
    2025: 'newHouse25', 2030: 'newHouse30',
    2035: 'newHouse35', 2040: 'newHouse40',
}


def run_step3(grid_layer, poi_layer, zone_layer, step2_csv_path,
              output_shp_path, param_a, param_b, param_c, param_d, log_fn):
    """
    grid_layer      : 격자 레이어 (gid, sgg_cd_h, sd_sgg_nm, pop_r_21)
    poi_layer       : 정책관심구역 레이어 (GRID_1K_CD)
    zone_layer      : 사업지구 레이어 (newHouse25/30/35/40)
    step2_csv_path  : 2단계 CSV (sgg_cd_h, 개발_YYYY, 비개발_YYYY)
    output_shp_path : 출력 shapefile 경로
    param_a~d       : 지수 파라미터
    """
    log_fn('━' * 50)
    log_fn('[Step A] 입력 데이터 로드')
    step2     = _load_step2(step2_csv_path, log_fn)
    poi_set   = _load_poi(poi_layer, log_fn)          # 초기 거점 gid set
    sgg_grids = _build_sgg_grids(grid_layer, log_fn)  # {sgg: [grid_dict, ...]}

    log_fn('━' * 50)
    log_fn('[Step B] 연도별 개발격자 식별 (공간 중첩)')
    dev_map = _build_dev_map(grid_layer, zone_layer, log_fn)
    # dev_map: {yr: {sgg_cd_h: set(gid)}}

    log_fn('━' * 50)
    log_fn('[Step C] 시군구별 연도별 격자 배분')
    allocated = _allocate_all(
        sgg_grids, step2, dev_map, poi_set,
        param_a, param_b, param_c, param_d, log_fn,
    )
    # allocated: {gid: {yr: pop}}

    log_fn('━' * 50)
    log_fn('[Step D] Shapefile 저장')
    _save_shp(grid_layer, allocated, output_shp_path, log_fn)

    return allocated


# ── A-1. 2단계 CSV 로드 ───────────────────────────────────
def _load_step2(path, log_fn):
    """Returns {sgg_cd_h(int): {yr: {'dev': float, 'nondev': float}}}"""
    result = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sgg = int(row['sgg_cd_h'])
            result[sgg] = {
                yr: {
                    'dev':    float(row.get(f'개발_{yr}',    0) or 0),
                    'nondev': float(row.get(f'비개발_{yr}',  0) or 0),
                }
                for yr in YEARS
            }
    log_fn(f'  {len(result)}개 시군구 2단계 결과 로드')
    return result


# ── A-2. 정책관심구역 로드 ────────────────────────────────
def _load_poi(poi_layer, log_fn):
    """Returns set of gid strings (거점 격자)"""
    poi_set = set()
    for feat in poi_layer.getFeatures():
        gid = feat['GRID_1K_CD']
        if gid:
            poi_set.add(str(gid).strip())
    log_fn(f'  정책관심구역 격자 {len(poi_set)}개 로드')
    return poi_set


# ── A-3. 시군구별 격자 구조화 ─────────────────────────────
def _build_sgg_grids(grid_layer, log_fn):
    """
    Returns {sgg_cd_h(int): [{'gid': str, 'pop_r': float, 'ratio': float}, ...]}
    ratio는 초기값(pop_r / 시군구 평균)으로 설정
    """
    raw = defaultdict(list)
    for feat in grid_layer.getFeatures():
        sgg = int(feat['sgg_cd_h'])
        raw[sgg].append({
            'gid':   str(feat['gid']).strip(),
            'pop_r': float(feat['pop_r_21'] or 0),
        })

    sgg_grids = {}
    for sgg, grids in raw.items():
        pops = [g['pop_r'] for g in grids]
        avg  = sum(pops) / len(pops) if pops else 0
        for g in grids:
            g['ratio'] = round(g['pop_r'] / avg, 6) if avg > 0 else 1.0
        sgg_grids[sgg] = grids

    log_fn(f'  {len(sgg_grids)}개 시군구, 총 {sum(len(v) for v in sgg_grids.values()):,}개 격자 구조화')
    return sgg_grids


# ── B. 연도별 개발격자 식별 ───────────────────────────────
def _build_dev_map(grid_layer, zone_layer, log_fn):
    """
    Returns {yr: {sgg_cd_h(int): set(gid str)}}
    사업지구(newHouseYY > 0)와 교차하는 격자를 연도별·시군구별로 수집
    """
    # 격자 공간 인덱스
    spatial_idx = QgsSpatialIndex(grid_layer.getFeatures())

    # gid → (sgg_cd_h, geometry) 캐시
    gid_sgg  = {}
    gid_geom = {}
    for feat in grid_layer.getFeatures():
        gid = str(feat['gid']).strip()
        gid_sgg[gid]  = int(feat['sgg_cd_h'])
        gid_geom[gid] = feat.geometry()

    dev_map = {yr: defaultdict(set) for yr in YEARS}

    # CRS가 다를 경우 사업지구 → 격자 CRS로 변환
    grid_crs = grid_layer.crs()
    zone_crs = zone_layer.crs()
    transform = None
    if grid_crs != zone_crs:
        log_fn(f'  CRS 변환: {zone_crs.authid()} → {grid_crs.authid()}')
        transform = QgsCoordinateTransform(zone_crs, grid_crs, QgsProject.instance())

    for zone_feat in zone_layer.getFeatures():
        zone_geom = zone_feat.geometry()
        if transform:
            zone_geom.transform(transform)
        zone_name = zone_feat['zoneName'] or f'fid={zone_feat.id()}'

        for yr, field in ZONE_YEAR_FIELDS.items():
            val = int(zone_feat[field] or 0)
            if val == 0:
                continue

            candidates = spatial_idx.intersects(zone_geom.boundingBox())
            req = QgsFeatureRequest().setFilterFids(candidates)
            for grid_feat in grid_layer.getFeatures(req):
                gid = str(grid_feat['gid']).strip()
                if gid_geom[gid].intersects(zone_geom):
                    sgg = gid_sgg[gid]
                    dev_map[yr][sgg].add(gid)

    for yr in YEARS:
        total = sum(len(s) for s in dev_map[yr].values())
        log_fn(f'  {yr}: {len(dev_map[yr])}개 시군구, 개발격자 {total}개')

    return dev_map


# ── C. 전체 시군구 배분 ───────────────────────────────────
def _allocate_all(sgg_grids, step2, dev_map, poi_set,
                  a, b, c, d, log_fn):
    """
    Returns {gid(str): {yr(int): float}}
    """
    allocated = defaultdict(dict)

    n_sgg = len(sgg_grids)
    for i, (sgg, grids) in enumerate(sorted(sgg_grids.items())):
        if i % 5 == 0:
            log_fn(f'  시군구 배분 중... {i+1}/{n_sgg}')

        sgg_poi = set(poi_set)  # 시군구별 독립 복사 (연도마다 갱신)

        for yr in YEARS:
            koti = step2.get(sgg, {}).get(yr, {'dev': 0.0, 'nondev': 0.0})
            dev_koti    = koti['dev']
            nondev_koti = koti['nondev']

            dev_gids = dev_map[yr].get(sgg, set())

            yr_result = _allocate_year(
                grids, dev_gids, sgg_poi,
                dev_koti, nondev_koti,
                a, b, c, d,
            )

            for gid, pop in yr_result.items():
                allocated[gid][yr] = pop

            # 다음 연도를 위해 ratio 갱신 + 정책관심구역에 개발격자 추가
            _update_ratio(grids, yr_result)
            sgg_poi |= dev_gids

    log_fn(f'  완료: {len(allocated):,}개 격자')
    return allocated


def _allocate_year(grids, dev_gids, poi_set, dev_koti, nondev_koti, a, b, c, d):
    """단일 시군구·단일 연도 배분"""
    nondev_grids = [g for g in grids if g['gid'] not in dev_gids]
    dev_grids    = [g for g in grids if g['gid'] in dev_gids]

    result = {}

    # 비개발지구 배분
    if nondev_grids:
        if nondev_koti > 0:
            weights = {}
            for g in nondev_grids:
                r  = max(g['ratio'], 0.0)
                is_geojom = g['gid'] in poi_set
                if is_geojom:
                    w = r ** a if r >= 1 else r ** b
                else:
                    w = r ** c if r >= 1 else r ** d
                weights[g['gid']] = w

            total_w = sum(weights.values())
            if total_w == 0:
                eq = nondev_koti / len(nondev_grids)
                for g in nondev_grids:
                    result[g['gid']] = round(eq, 4)
            else:
                for g in nondev_grids:
                    result[g['gid']] = round(
                        weights[g['gid']] / total_w * nondev_koti, 4
                    )
        else:
            for g in nondev_grids:
                result[g['gid']] = 0.0

    # 개발지구 배분 (균등)
    if dev_grids:
        eq_dev = round(dev_koti / len(dev_grids), 4) if dev_koti > 0 else 0.0
        for g in dev_grids:
            result[g['gid']] = eq_dev

    return result


def _update_ratio(grids, yr_result):
    """배분 결과 기준으로 ratio 갱신 (전체 시군구 격자 기준 평균)"""
    pops = [yr_result.get(g['gid'], 0.0) for g in grids]
    avg  = sum(pops) / len(pops) if pops else 0
    for g in grids:
        pop = yr_result.get(g['gid'], 0.0)
        g['ratio'] = round(pop / avg, 6) if avg > 0 else 1.0


# ── D. Shapefile 저장 ─────────────────────────────────────
def _save_shp(grid_layer, allocated, output_shp_path, log_fn):
    out_fields = QgsFields()
    for field in grid_layer.fields():
        out_fields.append(field)
    for yr in YEARS:
        out_fields.append(QgsField(f'pop_{yr}', QVariant.Double))

    writer = QgsVectorFileWriter(
        output_shp_path,
        'UTF-8',
        out_fields,
        QgsWkbTypes.MultiPolygon,
        grid_layer.sourceCrs(),
        'ESRI Shapefile',
    )

    n = 0
    for feat in grid_layer.getFeatures():
        gid     = str(feat['gid']).strip()
        gid_alloc = allocated.get(gid, {})
        new_feat  = QgsFeature(out_fields)
        new_feat.setGeometry(feat.geometry())
        for field in grid_layer.fields():
            new_feat[field.name()] = feat[field.name()]
        for yr in YEARS:
            new_feat[f'pop_{yr}'] = round(gid_alloc.get(yr, 0.0), 1)
        writer.addFeature(new_feat)
        n += 1

    del writer
    log_fn(f'  {n:,}개 격자 → {output_shp_path}')
