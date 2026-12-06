#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""校验 workflow: YAML 解析 + 每个 run 块 bash -n"""
import sys, os, yaml, subprocess, tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = ".github/workflows/build-sukisu-lto24.yml"
raw = open(P, "rb").read()
assert raw.count(b"\r\n") == raw.count(b"\n"), "CRLF mismatch"
d = yaml.safe_load(raw.decode("utf-8"))
steps = d["jobs"]["build"]["steps"]
print(f"steps={len(steps)}  permissions={d['jobs']['build'].get('permissions')}")

bad = 0
n = 0
for i, s in enumerate(steps):
    r = s.get("run")
    if not r:
        continue
    n += 1
    # GitHub 表达式 ${{ ... }} 替换成安全的 shell 变量占位, 避免 bash -n 报语法错
    r2 = r.replace("${{", "${__GH_").replace("}}", "_GH__}")
    with tempfile.NamedTemporaryFile("w", suffix=".sh", delete=False,
                                     newline="\n", encoding="utf-8") as f:
        f.write(r2)
        fn = f.name
    rc = subprocess.run(["bash", "-n", fn], capture_output=True, text=True,
                        encoding="utf-8", errors="replace")
    if rc.returncode != 0:
        bad += 1
        print(f"!! step#{i} [{s.get('name')}]: {rc.stderr.strip()[:400]}")
    os.unlink(fn)
print(f"bash -n: {n} 个 run 块, 失败 {bad}")
sys.exit(1 if bad else 0)
