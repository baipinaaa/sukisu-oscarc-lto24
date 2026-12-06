#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""在 README.md 的「## 备选: 关闭 CFI 的降级方案」之前插入第 14 节。文件为 CRLF。"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

P = "README.md"
raw = open(P, "rb").read()
assert raw.count(b"\r\n") == raw.count(b"\n"), "README 不是纯 CRLF"

ANCHOR = "## 备选: 关闭 CFI 的降级方案".encode("utf-8")
assert raw.count(ANCHOR) == 1, f"anchor count={raw.count(ANCHOR)}"

SECTION = """## 14. NFQUEUE conntrack glue + 产物分发改 7z + 正式版 Release（2026-12-06, run 9）

### 14.1 开启 CONFIG_NETFILTER_NETLINK_GLUE_CT

AD_Killer_By_NFQUEUE 等基于 NFQUEUE 的用户态去广告模块，需要内核在把包交给
用户态时附带 `NFQA_CT` 属性（conntrack 元数据），才能做 TCP DNS 阻断与
TLS/HTTP 分类。

不开此项时该模块会自己降级（见其 `src/engine.cpp:369` 的 `EOPNOTSUPP` 分支）：
改用独立的 CTNETLINK socket 打 mark，功能仍可用，但每包多一次 syscall，
且 WebUI 日志里会写「内核未启用 NFQUEUE/CT glue，使用独立 CTNETLINK 掩码标记」。

workflow 的「配置内核」步骤现在有：

    ./scripts/config -e NETFILTER_NETLINK_GLUE_CT

依赖 `NETFILTER_NETLINK_QUEUE=y && NF_CT_NETLINK=y`（本内核两项均已开，
见 `net/netfilter/Kconfig:400`）。run 9 实测 `.config` 里为
`CONFIG_NETFILTER_NETLINK_GLUE_CT=y`，验证 grep 也已加上该项。

### 14.2 不再上传 artifact，改发正式版 Release

- `actions/upload-artifact` 已移除（连同失败时的 `diag/*`；失败排查改为读 Actions 日志）。
- 新增三步：「安装 7z」→「7z 最大压缩产物」→「发布正式版 Release」。
- 压缩参数 `7z a -t7z -m0=lzma2 -mx=9 -mfb=273 -md=128m -ms=on -mmt=on`。
  boot.img 前 ~45MB 是 kernel+ramdisk、后 ~115MB 是零填充，lzma2 对零填充几乎零成本。
  实测 **160.0MB → 16.0MB（10.0%）**；旧 zip 方案是 44MB，约 2.75× 差距。
- tag 规则 `kernel-<LOS_DATE>-r<run_number>`，`gh release create ... --latest`。
  重跑同一个 run 时 `run_number` 不变，故先执行
  `gh release delete --yes --cleanup-tag`（失败忽略），再创建，避免 tag 冲突。
- 资产：`<asset>.7z` + `<asset>.7z.sha256`，包内含 `new_boot.img` 与 `SHA256SUMS.txt`。
- job 级 `permissions: contents: write`（发 release 必需）。

### 14.3 run 9 实测结果（tag `kernel-20261201-r9`）

| 项 | 值 |
| --- | --- |
| 上游内核 commit | `22bfaae83596ffb4984c3b6faa43c26f15e03059` |
| 官方 nightly | 2026-12-01（内核 commit 与 20261110 相同，vimagic/CRC 无需重算） |
| vermagic | `5.4.302-qgki-g22bfaae83596` |
| 7z 大小 | 16728722 B（15.95 MiB） |
| 7z sha256 | `d7c65b9d6c405ac0cfa1fdf17db59ec2a22bde4d3a9873642932dd3c142f022d` |
| 构建用时 | 1085 s |

注意：`los_date` 只是兜底值，官方 API 可用时 workflow 会自动取**最新** nightly
（本次自动解析到 20261201，而非默认的 20261110）。已确认 20261201 与 20261110
的内核 revision 相同，所以 Module.symvers CRC 期望值不需要更新。

### 14.4 刷入

    ../../_ci/dl/a.7z                       # 或从 Release 下载
    7z x oscarc-sukisu-lto24-20261201-new_boot.7z
    adb reboot bootloader
    fastboot flash boot new_boot.img

""".replace("\n", "\r\n").encode("utf-8")

raw = raw.replace(ANCHOR, SECTION + ANCHOR, 1)
assert raw.count(b"\r\n") == raw.count(b"\n"), "插入后 CRLF 不一致"
open(P, "wb").write(raw)
print(f"OK  README.md 已插入第 14 节, 现 {len(raw)} B")
