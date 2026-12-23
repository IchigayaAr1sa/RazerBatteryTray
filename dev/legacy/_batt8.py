import json, os
from datetime import datetime

p = os.path.join(os.environ['LOCALAPPDATA'], 'RazerBatteryTray', 'battery_history_190.json')
rows = json.load(open(p, encoding='utf-8'))
pts = [(datetime.strptime(x[0], '%Y-%m-%dT%H:%M:%S'), x[1]) for x in rows]

def window(day_from, day_to, need_change=True):
    """按值变化点统计：只保留电量真的变化了的点"""
    seq = [p for p in pts if day_from <= p[0].strftime('%Y-%m-%d') <= day_to]
    out = []
    last = None
    for t, v in seq:
        if need_change and last is not None and v > last:
            continue
        out.append((t, v))
        last = v
    return out

def report(name, frm, to, start, end):
    seq = [p for p in window(frm, to) if start <= p[0].strftime('%H:%M')]
    seq = [p for p in seq if p[0].strftime('%H:%M') <= end]
    if len(seq) < 2:
        print(f'{name}: 样本不足 ({len(seq)})')
        return
    t0, v0 = seq[0]
    t1, v1 = seq[-1]
    h = (t1 - t0).total_seconds() / 3600
    d = v0 - v1
    gaps = [(b[0] - a[0]).total_seconds() / 60 for a, b in zip(seq, seq[1:])]
    print(f'{name}: {t0:%m-%d %H:%M} {v0}% → {t1:%m-%d %H:%M} {v1}%  掉 {d}% / {h:.2f}h = {d/h if h else 0:.2f} %/h  每1%约 {h*60/d if d else 0:.0f} min')

report('10-26 晚 19:40–23:35', '2026-10-26', '2026-10-26', '19:40', '23:35')
report('10-27 晚 19:05–22:36', '2026-10-27', '2026-10-27', '19:05', '22:36')
report('10-27 晚 18:27–23:01', '2026-10-27', '2026-10-27', '18:27', '23:01')
report('10-25 晚 19:00–23:52', '2026-10-25', '2026-10-25', '19:00', '23:52')
