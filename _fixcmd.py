# -*- coding: utf-8 -*-
p = r"D:\razerPower\tools_release.cmd"
s = open(p, "rb").read().decode("gbk")
lines = s.split("\r\n")
out = []
for ln in lines:
    if ln.startswith('call "') and "cmd\" <nul" in ln:
        ln = 'call "安装.cmd" <nul'
    out.append(ln)
s2 = "\r\n".join(out)
open(p, "wb").write(s2.encode("gbk"))
print([l for l in out if "cmd\" <nul" in l])
