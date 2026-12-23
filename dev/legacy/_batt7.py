import json, os, statistics
from datetime import datetime, timedelta

p = os.path.join(os.environ['LOCALAPPDATA'], 'RazerBatteryTray', 'battery_history_190.json')
rows = json.load(open(p, encoding='utf-8'))
pts = [(datetime.strptime(x[0], '%Y-%m-%dT%H:%M:%S'), x[1]) for x in rows]

def fmt(d):
    return d.strftime('%m-%d %H:%M')

# 按天（本地日期）分组
byday = {}
for t, v in pts:
    byday.setdefault(t.date(), []).append((t, v))

print('日期        点  首次→末次            首%→末%   活跃段(h) 段内%/h  整段%/h')
for day in sorted(byday)[-8:]:
    seq = byday[day]
    first, last = seq[0], seq[-1]
    # 活跃段：相邻点 <= 40 min
    segs = []
    cur = [first]
    for prev, curp in zip(seq, seq[1:]):
        if (curp[0] - prev[0]).total_seconds() <= 2400:
            cur.append(curp)
        else:
            segs.append(cur)
            cur = [curp]
    segs.append(cur)
    hours = sum((s[-1][0] - s[0][0]).total_seconds() for s in segs if len(s) > 1) / 3600
    drop = sum(s[0][1] - s[-1][1] for s in segs if len(s) > 1)
    span_h = (last[0] - first[0]).total_seconds() / 3600
    drop_all = first[1] - last[1]
    rate_seg = drop / hours if hours else 0
    rate_all = drop_all / span_h if span_h else 0
    print(f'{day}  {len(seq):3d}  {fmt(first[0])}→{fmt(last[0])}  {first[1]:3d}→{last[1]:3d}  {hours:6.2f}  {rate_seg:7.2f}  {rate_all:7.2f}')

print()
for day in sorted(byday)[-4:]:
    print(f'--- {day} 分段（相邻 <=40 min 为一段）---')
    seq = byday[day]
    segs = []
    cur = [seq[0]]
    for prev, curp in zip(seq, seq[1:]):
        if (curp[0] - prev[0]).total_seconds() <= 2400:
            cur.append(curp)
        else:
            segs.append(cur)
            cur = [curp]
    segs.append(cur)
    for s in segs:
        if len(s) < 3:
            continue
        h = (s[-1][0] - s[0][0]).total_seconds() / 3600
        d = s[0][1] - s[-1][1]
        gaps = [(b[0] - a[0]).total_seconds() / 60 for a, b in zip(s, s[1:])]
        print(f'  {fmt(s[0][0])}–{fmt(s[-1][0])}  {h*60:5.0f} min  {s[0][1]}→{s[-1][1]}%  掉 {d}%  {d/h if h else 0:4.2f} %/h  中位间隔 {statistics.median(gaps):4.1f} min  最大间隔 {max(gaps):5.1f}')
