"""
4단계: 폐업 시뮬레이션
  - 3단계 격자 인구(pop_2025~2040)를 기반으로 POI별 배후인구 산출
  - 배후인구 < 최소임계값 → 관리대상(폐업위험) = 1

처리 흐름:
  A. 격자 인구 로드 → 중심점 + 공간 인덱스 구축
  B. POI 레이어 로드
  C. 각 POI → 서비스반경 버퍼 → 격자 중심점 포함 여부 → 배후인구 합산
  D. 배후인구 < 임계값 → mgmt 플래그 설정
  E. GeoPackage 저장 (원본 POI 속성 + 배후인구 + mgmt 플래그)
"""

from qgis.core import (
    QgsSpatialIndex, QgsFeature, QgsFields, QgsField,
    QgsVectorFileWriter, QgsWkbTypes,
    QgsCoordinateTransform, QgsProject,
    QgsGeometry, QgsPointXY,
)
from PyQt5.QtCore import QVariant

YEARS = [2025, 2030, 2035, 2040]


def run_step4(grid_layer, poi_layer, output_gpkg_path,
              radius_m, min_pop, log_fn):
    """
    grid_layer       : 3단계 출력 SHP (pop_2025~2040 컬럼 필요)
    poi_layer        : POI SHP
    output_gpkg_path : 출력 GeoPackage 경로
    radius_m         : 서비스 반경 (미터)
    min_pop          : 최소 배후인구 임계값 (명)
    """
    log_fn('━' * 50)
    log_fn('[Step A] 격자 인구 로드 및 공간 인덱스 구축')
    grid_data, spatial_idx, fid_to_gid = _load_grid(grid_layer, log_fn)

    log_fn('━' * 50)
    log_fn('[Step B] POI 레이어 로드')
    poi_total = poi_layer.featureCount()
    log_fn(f'  POI 수: {poi_total:,}')

    grid_crs = grid_layer.crs()
    poi_crs  = poi_layer.crs()
    transform = None
    if grid_crs != poi_crs:
        log_fn(f'  CRS 변환: {poi_crs.authid()} → {grid_crs.authid()}')
        transform = QgsCoordinateTransform(poi_crs, grid_crs, QgsProject.instance())

    log_fn('━' * 50)
    log_fn(f'[Step C/D] POI별 배후인구 산출 (반경={radius_m}m, 임계값={min_pop:,}명)')
    results = _calc_all(
        poi_layer, grid_data, spatial_idx, fid_to_gid,
        radius_m, min_pop, transform, poi_total, log_fn,
    )

    log_fn('━' * 50)
    log_fn('[Step E] GeoPackage 저장')
    _save_gpkg(poi_layer, results, output_gpkg_path, log_fn)

    return results


# ── A. 격자 로드 ──────────────────────────────────────────────────────────────
def _load_grid(grid_layer, log_fn):
    """
    Returns:
        grid_data   : {gid: {'pop': {yr: float}, 'cx': float, 'cy': float}}
        spatial_idx : QgsSpatialIndex (격자 중심점 기반)
        fid_to_gid  : {feature_id(int): gid(str)}
    """
    grid_data  = {}
    fid_to_gid = {}
    pt_feats   = []

    for feat in grid_layer.getFeatures():
        gid = str(feat['gid']).strip()
        cx  = feat.geometry().centroid().asPoint()
        pop = {yr: float(feat[f'pop_{yr}'] or 0) for yr in YEARS}

        grid_data[gid] = {'pop': pop, 'cx': cx.x(), 'cy': cx.y()}

        sf = QgsFeature()
        sf.setId(feat.id())
        sf.setGeometry(QgsGeometry.fromPointXY(QgsPointXY(cx.x(), cx.y())))
        pt_feats.append(sf)
        fid_to_gid[feat.id()] = gid

    spatial_idx = QgsSpatialIndex()
    for sf in pt_feats:
        spatial_idx.insertFeature(sf)

    log_fn(f'  격자 {len(grid_data):,}개 로드, 공간 인덱스 구축 완료')
    return grid_data, spatial_idx, fid_to_gid


# ── C/D. POI별 배후인구 산출 ──────────────────────────────────────────────────
def _calc_all(poi_layer, grid_data, spatial_idx, fid_to_gid,
              radius_m, min_pop, transform, poi_total, log_fn):
    """
    Returns:
        {poi_fid(int): {'pop': {yr: float}, 'mgmt': {yr: int}}}
    """
    results  = {}
    mgmt_cnt = {yr: 0 for yr in YEARS}
    log_step = max(1, poi_total // 5)

    for i, poi_feat in enumerate(poi_layer.getFeatures()):
        geom = poi_feat.geometry()
        if transform:
            geom.transform(transform)

        buf = geom.buffer(radius_m, 16)
        eng = buf.constGet()

        # 버퍼 BBox 내 후보 격자 → 중심점이 버퍼 안에 있는지 확인
        pop_sum = {yr: 0.0 for yr in YEARS}
        for fid in spatial_idx.intersects(buf.boundingBox()):
            gid = fid_to_gid[fid]
            d   = grid_data[gid]
            pt  = QgsGeometry.fromPointXY(QgsPointXY(d['cx'], d['cy']))
            if eng.contains(pt.constGet()):
                for yr in YEARS:
                    pop_sum[yr] += d['pop'][yr]

        mgmt = {}
        for yr in YEARS:
            flag = 1 if pop_sum[yr] < min_pop else 0
            mgmt[yr] = flag
            if flag:
                mgmt_cnt[yr] += 1

        results[poi_feat.id()] = {'pop': pop_sum, 'mgmt': mgmt}

        if (i + 1) % log_step == 0 or i == poi_total - 1:
            log_fn(f'  처리 중... {i+1}/{poi_total}')

    log_fn('  [연도별 관리대상 수]')
    for yr in YEARS:
        log_fn(f'    {yr}: {mgmt_cnt[yr]:,}개 / {poi_total:,}개')

    return results


# ── E. GeoPackage 저장 ────────────────────────────────────────────────────────
def _save_gpkg(poi_layer, results, output_path, log_fn):
    out_fields = QgsFields()
    for field in poi_layer.fields():
        out_fields.append(field)
    for yr in YEARS:
        out_fields.append(QgsField(f'pop_{yr}',  QVariant.Double))
    for yr in YEARS:
        out_fields.append(QgsField(f'mgmt_{yr}', QVariant.Int))

    writer = QgsVectorFileWriter(
        output_path,
        'UTF-8',
        out_fields,
        QgsWkbTypes.Point,
        poi_layer.sourceCrs(),
        'GPKG',
    )

    n = 0
    for feat in poi_layer.getFeatures():
        fid = feat.id()
        r   = results.get(fid, {
            'pop':  {yr: 0.0 for yr in YEARS},
            'mgmt': {yr: 0   for yr in YEARS},
        })
        new_feat = QgsFeature(out_fields)
        new_feat.setGeometry(feat.geometry())
        for field in poi_layer.fields():
            new_feat[field.name()] = feat[field.name()]
        for yr in YEARS:
            new_feat[f'pop_{yr}']  = round(r['pop'][yr], 1)
            new_feat[f'mgmt_{yr}'] = r['mgmt'][yr]
        writer.addFeature(new_feat)
        n += 1

    del writer
    log_fn(f'  {n:,}개 POI → {output_path}')
