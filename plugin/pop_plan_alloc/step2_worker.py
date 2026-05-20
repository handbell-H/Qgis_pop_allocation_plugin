"""
2단계: 연도별 KOTI 인구를 기존호수/신규호수 비율로 개발/비개발지구 배분

입력:
  - 1단계 CSV : sgg_cd_h, sgg_nm, 기존호수_YYYY, 신규호수_YYYY
  - KOTI Excel : 시도, 시군구, KOTI인구_25/30/35/40

계산:
  개발_KOTI_t   = KOTI_t × (신규호수_t / (기존호수_t + 신규호수_t))
  비개발_KOTI_t = KOTI_t × (기존호수_t / (기존호수_t + 신규호수_t))
  단, 신규호수_t = 0 → 개발=0, 비개발=KOTI_t

출력 CSV (Wide):
  sgg_cd_h, sgg_nm, 개발_2025, 비개발_2025, 개발_2030, 비개발_2030, ...
"""

import csv

YEARS = [2025, 2030, 2035, 2040]


def run_step2(step1_csv_path, koti_excel_path, csv_path, log_fn):
    """
    Returns:
        {sgg_cd_h(int): {'sgg_nm': str,
                         'dev':    {yr: float},
                         'nondev': {yr: float}}}
    """
    log_fn('━' * 50)
    log_fn('[Step A] 1단계 CSV 로드')
    step1 = _load_step1_csv(step1_csv_path, log_fn)

    log_fn('━' * 50)
    log_fn('[Step B] KOTI 장래인구 Excel 로드')
    koti = _load_koti_excel(koti_excel_path, log_fn)

    log_fn('━' * 50)
    log_fn('[Step C] 개발/비개발 인구 배분')
    result = _calc(step1, koti, log_fn)

    log_fn('━' * 50)
    log_fn('[Step D] CSV 저장')
    _save_csv(result, csv_path, log_fn)

    return result


# ── A. 1단계 CSV 로드 ─────────────────────────────────────
def _load_step1_csv(path, log_fn):
    """Returns {sgg_cd_h(int): {'sgg_nm': str, 'existing': {yr: float}, 'new': {yr: float}}}"""
    result = {}
    with open(path, 'r', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f)
        for row in reader:
            sgg = int(row['sgg_cd_h'])
            result[sgg] = {
                'sgg_nm':   row['sgg_nm'],
                'existing': {yr: float(row[f'기존호수_{yr}']) for yr in YEARS},
                'new':      {yr: float(row[f'신규호수_{yr}']) for yr in YEARS},
            }
    log_fn(f'  {len(result)}개 시군구 로드')
    return result


# ── B. KOTI Excel 로드 ────────────────────────────────────
def _load_koti_excel(path, log_fn):
    """Returns {sgg_nm(str): {yr(int): float}}"""
    try:
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        koti = {}
        for row in ws.iter_rows(min_row=2, values_only=True):
            if not row[0]:
                continue
            sido, sgg_nm = row[0], row[1]
            full_nm = f'{sido} {sgg_nm}'
            koti[full_nm] = {
                2025: _to_float(row[2]),
                2030: _to_float(row[3]),
                2035: _to_float(row[4]),
                2040: _to_float(row[5]),
            }
        wb.close()
    except ImportError:
        import xlrd
        wb = xlrd.open_workbook(path)
        ws = wb.sheet_by_index(0)
        koti = {}
        for r in range(1, ws.nrows):
            sido   = ws.cell_value(r, 0)
            sgg_nm = ws.cell_value(r, 1)
            full_nm = f'{sido} {sgg_nm}'
            koti[full_nm] = {
                2025: _to_float(ws.cell_value(r, 2)),
                2030: _to_float(ws.cell_value(r, 3)),
                2035: _to_float(ws.cell_value(r, 4)),
                2040: _to_float(ws.cell_value(r, 5)),
            }

    log_fn(f'  {len(koti)}개 시군구 KOTI 인구 로드')
    return koti


# ── C. 개발/비개발 배분 ───────────────────────────────────
def _calc(step1, koti, log_fn):
    """
    Returns:
        {sgg_cd_h(int): {'sgg_nm': str, 'dev': {yr: float}, 'nondev': {yr: float}}}
    """
    result = {}
    unmatched = []

    for sgg, d in sorted(step1.items()):
        sgg_nm   = d['sgg_nm']
        koti_data = koti.get(sgg_nm)
        if koti_data is None:
            unmatched.append(sgg_nm)
            continue

        dev    = {}
        nondev = {}
        for yr in YEARS:
            existing = d['existing'][yr]
            new      = d['new'][yr]
            total    = existing + new
            koti_t   = koti_data[yr]

            if new == 0 or total == 0:
                dev[yr]    = 0.0
                nondev[yr] = round(koti_t, 2)
            else:
                dev[yr]    = round(koti_t * new      / total, 2)
                nondev[yr] = round(koti_t * existing / total, 2)

        result[sgg] = {
            'sgg_nm': sgg_nm,
            'dev':    dev,
            'nondev': nondev,
        }

        yr_log = {yr: f'{dev[yr]:,.0f}/{nondev[yr]:,.0f}' for yr in YEARS if d['new'][yr] > 0}
        if yr_log:
            log_fn(f'  {sgg_nm}: {yr_log}')

    if unmatched:
        log_fn(f'  [경고] KOTI 미매칭 시군구 (제외): {unmatched}')
    log_fn(f'  {len(result)}개 시군구 배분 완료')
    return result


# ── D. CSV 저장 ───────────────────────────────────────────
def _save_csv(result, csv_path, log_fn):
    fieldnames = ['sgg_cd_h', 'sgg_nm']
    for yr in YEARS:
        fieldnames += [f'개발_{yr}', f'비개발_{yr}']

    with open(csv_path, 'w', newline='', encoding='utf-8-sig') as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for sgg, d in sorted(result.items()):
            row = {'sgg_cd_h': sgg, 'sgg_nm': d['sgg_nm']}
            for yr in YEARS:
                row[f'개발_{yr}']   = d['dev'][yr]
                row[f'비개발_{yr}'] = d['nondev'][yr]
            writer.writerow(row)

    log_fn(f'  {len(result)}개 시군구 → {csv_path}')


# ── 유틸 ──────────────────────────────────────────────────
def _to_float(v):
    if v is None:
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    return float(str(v).replace(',', ''))
