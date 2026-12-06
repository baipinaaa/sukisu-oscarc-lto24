# ReSukiSU LTO24 内核构建方案 (oscarc / RMX3478)

> 与 [sukisu-oscarc](../sukisu-oscarc/)（clang14 + GNU ld + workaround patch）并行的
> **治本方案**：clang22 + ThinLTO + CFI + LLD，完全复现官方编译环境。

## 为什么需要 LTO 方案

从官方 boot.img 的 ikconfig 提取的**官方 config 铁证**：

```
CONFIG_LTO_CLANG=y   CONFIG_THINLTO=y   CONFIG_CFI_CLANG=y
CONFIG_CFI_CLANG_SHADOW=y   # CONFIG_CFI_PERMISSIVE is not set (enforcing!)
CONFIG_LD_IS_LLD=y   CONFIG_CLANG_VERSION=220002
CONFIG_LOCALVERSION="-qgki"   CONFIG_LOCALVERSION_AUTO=y
```

配合官方 boot.img 版本串（20261012 nightly，内核 revision `4dac00dfc379`）：

```
Linux version 5.4.302-qgki-g4dac00dfc379 (root@3c794f190b77)
(Android (15071444, +pgo, +bolt, +lto, +mlgo, based on r596125)
 clang version 22.0.2 (...), LLD 22.0.2 (...))
```

> ★ **2026-11-12 更新**：`20261110` nightly 起官方内核 revision 改为
> `22bfaae83596ffb4984c3b6faa43c26f15e03059`，版本串相应变为
> `5.4.302-qgki-g22bfaae83596`。依据：官方 `build-manifest.xml` 中
> `<project name="LineageOS/android_kernel_realme_sm6375" ...
> revision="22bfaae83596ffb4984c3b6faa43c26f15e03059">`
> （`20261027` / `20261103` 仍是 `4dac00dfc379`）。后缀位数来自
> `scripts/setlocalversion` 的 `git describe --abbrev=12`。

**官方 = clang22 + LTO(THIN) + CFI + LLD**。之前 sukisu-oscarc 用 GNU ld 编译，
`LD_IS_LLD=n` → Kconfig 依赖不满足 → `LTO_CLANG=y` 被**自动降级为 LTO_NONE**，
这就是 module_layout CRC 不匹配 / 缺 `__cfi_slowpath` / PREL32 布局错位的
**共同根源**。本方案用 `make LLVM=1` 让 LTO/CFI 生效，与官方 ABI 完全对齐，
**不需要旧方案 (sukisu-oscarc) 的 60_/70_/80_ 三个 workaround patch**。

> ★ 编号提醒：本仓库 `patches/60_add_rekernel.patch` 是 **Re:Kernel**，与旧方案
> 的「60_ 跳 CRC」workaround **无关**（后者在本方案不需要）。

## 与 sukisu-oscarc 的差异

| 项目 | sukisu-oscarc (旧) | sukisu-oscarc-lto24 (本方案) |
|---|---|---|
| 编译器 | clang-r510928 (clang 14) | clang-r596125 (clang 22.0.2, 官方同源) |
| clang 分支 | main | main-kernel (clang-r596125 只在此分支) |
| 链接器 | GNU ld | ld.lld (LLVM=1) |
| LTO | 无 (LTO_NONE) | ThinLTO |
| CFI | 无 | CFI_CLANG + CFI_CLANG_SHADOW (官方 enforcing) |
| PREL32 | 用 80_ patch 关闭 | LTO 自动关闭 |
| CRC 校验 | 60_ patch 跳过 | 自动匹配 (结构布局与官方一致) |
| __cfi_slowpath | 70_ patch 假实现 | 内核自带真实现 |
| workaround patch | 60_/70_/80_ 三个 | **零个** (60_ 编号已复用给 Re:Kernel) |
| 编译时间 | 40-90 分钟 | 60-120 分钟 (LTO 链接慢) |

## 编译流程 (GitHub Actions, 32 步)
```
检出仓库 → 内核源码(缓存) → 依赖 → clang22(缓存) → 集成 ReSukiSU
→ 55_ selinux_hide access / 57_ selinux_hide context / 58_ setprocattr 换行短路
→ SUSFS 5.4 patch
→ 65_ Lineage Hide procfs / 60_ Re:Kernel patch
→ trace include / tcpc / oplus_project 源码兼容
→ 配置 (LLVM=1 + holi-qgki_defconfig + KSU/SUSFS/REKERNEL 开关)
→ 编译 (LLVM=1 + ccache) → 解析官方 API 最新可用 nightly
→ 获取原版 boot.img → 打包 → 上传
```

### boot.img 来源：不再写死日期 (2026-10-15 修正)

mirrorbits **只保留最近几个 nightly 的 `/full/<device>/<date>/` 目录**，写死日期的
直链会被清理。`build 104858632193`（23.2 时期）就是因为 `20260921` 已被清掉而 404 失败。

现在 workflow 步骤 6 先用 `_tools/resolve_los_build.py` 查官方 API：

```
GET https://download.lineageos.org/api/v2/devices/oscarc/builds
```

从中筛出 `version == <los_version 输入>` 的 build，按日期倒序取**最新**一个，
直接拿到该 build 的 `boot.img` 文件名 / `sha256` / `size` 与 OTA `zip` 直链：

| 输入 | 作用 | 默认 |
|---|---|---|
| `los_version` | 挑哪个版本的 nightly（`24.0` 不会串到其他大版本） | `24.0` |
| `los_date` | **兜底日期**：仅官方 API 不可用时用它拼直链 | `20261110` |

解析结果（`SOURCE` / `LOS_VERSION` / `LOS_DATE` / `BOOT_URL` /
`BOOT_URL_MIRROR` / `BOOT_SHA256` / `BOOT_SIZE` / `ZIP_URL` / `ZIP_SHA256`）
通过 `$GITHUB_OUTPUT` 传给后续步骤，其中：

- boot.img 缓存 key = `boot-oscarc-<LOS_VERSION>-<LOS_DATE>`，artifact 名同用 `<LOS_DATE>`；
- 直链先试 `mirrorbits` 再试 `mirror.freedif.org`，两者都失败才下载 OTA zip
  并用 payload-dumper 从 `payload.bin` 提取 boot；
- 下载完成后用官方 API 的 `sha256` / `size` 做内容校验（API fallback 时无 sha，跳过）。

> 本项目对应 oscarc 官方唯一的 `lineage-24.0`（首个 nightly = `20261012`）。
> **当前（2026-11-12）最新 nightly = `20261110`，内核 revision
> `22bfaae83596`**；其 `boot.img` sha256 =
> `8fdfcab2a0bfa7da043a11292c917ef1890417a4057671355b89738c29fd4958`，size `167772160`。
> 历史：`20261012`（内核 `4dac00dfc379`）的 `boot.img` sha256 =
> `0ebd0caa5871ee0ca676fd726db0060d42fa580986172423bd4f2f688df525b9`，同 size。
> 注意 `20261012` 已被 mirrorbits 清理，API 现只返回 `20261110` / `20261103` / `20261027`。
> 设备为 **oscarc (Realme Q5)**，勿与旧项目 oscar / lineage-23.2 混用。

**关键编译命令**：

```bash
# 配置 (LLVM=1 让 LD=ld.lld, LTO/CFI 生效)
make LLVM=1 ARCH=arm64 KCFLAGS='-I. -Idrivers/usb/typec/tcpc' vendor/holi-qgki_defconfig
./scripts/config -e KSU -e KALLSYMS -e KALLSYMS_ALL -e KSU_SUSFS \
  -e REKERNEL \
  -e KSU_SUSFS_SUS_PATH -e KSU_SUSFS_SUS_MOUNT -e KSU_SUSFS_SUS_KSTAT \
  -e KSU_SUSFS_SPOOF_UNAME -e KSU_SUSFS_ENABLE_LOG \
  -e KSU_SUSFS_HIDE_KSU_SUSFS_SYMBOLS \
  -e KSU_SUSFS_SPOOF_CMDLINE_OR_BOOTCONFIG -e KSU_SUSFS_OPEN_REDIRECT \
  -e KSU_SUSFS_SUS_MAP -d KSU_TRACEPOINT_HOOK \
  -d CONFIG_LOCALVERSION_AUTO --set-str CONFIG_LOCALVERSION "-qgki-g22bfaae83596"
make LLVM=1 ARCH=arm64 olddefconfig

# 编译
make LLVM=1 ARCH=arm64 CC="ccache clang" \
  KCFLAGS='-I. -Idrivers/usb/typec/tcpc -DKSU_COMPAT_HAS_SELINUX_STATE' -j$(nproc)
```

配置验证 (workflow 第 15 步自动检查):

```bash
grep -E "CONFIG_LTO|CONFIG_CFI|CONFIG_THINLTO|CONFIG_LD_IS_LLD" .config
# 期望:
#   CONFIG_LTO=y  CONFIG_THINLTO=y  CONFIG_LTO_CLANG=y
#   CONFIG_CFI_CLANG=y  CONFIG_CFI_CLANG_SHADOW=y
#   CONFIG_LD_IS_LLD=y
#   CONFIG_HAVE_ARCH_PREL32_RELOCATIONS 不存在 (LTO 自动关闭)
```

## 风险排查 (本轮核心工作)

### 1. 官方 config 实证 (已从 boot.img ikconfig 提取, 183KB)

| 配置项 | 官方值 | 含义 |
|---|---|---|
| CONFIG_LTO_CLANG | y | 开 LTO |
| CONFIG_THINLTO | y | ThinLTO (非全量 LTO) |
| CONFIG_CFI_CLANG | y | **开 CFI** |
| CONFIG_CFI_CLANG_SHADOW | y | CFI shadow call stack |
| CONFIG_CFI_PERMISSIVE | **n** | **CFI enforcing (panic 模式)** |
| CONFIG_LD_IS_LLD | y | LLD 链接 |
| CONFIG_CLANG_VERSION | 220002 | clang 22 |
| CONFIG_SHADOW_CALL_STACK | y | SCS |
| CONFIG_HAVE_ARCH_PREL32_RELOCATIONS | 无 | 无 PREL32 |
| CONFIG_MODVERSIONS | y | CRC 校验 |
| CONFIG_KPROBES | y | **kprobe 可用 (SUSFS 依赖)** |
| CONFIG_LOCALVERSION | "-qgki" + AUTO | 最终 -qgki-g22bfaae83596 |

### 2. ReSukiSU 与 CFI 兼容性 (已验证源码)

- **`.cfi_jt` 符号解析**：`kernel/infra/symbol_resolver.c:18` 定义
  `cfi_suffix[] = ".cfi_jt"`，156-158 行**先尝试 `.cfi_jt` 变体**再回退原名。
  这是 KernelSU PR #3461/#3475 的同款实现——CFI 内核 kallsyms 暴露
  `符号.<hash>.cfi_jt` 跳板地址，KSU 必须解析跳板而非裸函数。
- **`__nocfi` 宏**：`kernel/compat/kernel_compat.h:315` 定义，
  `ksu_handle_selinux_setprocattr` / `ksu_syscall_dispatcher` /
  `ksu_hook_execve` 等被间接调用的函数全部标记 → CFI 校验通过。
- **syscall table patch**：ReSukiSU 直接 patch `sys_call_table[nr]`
  (hook/arm64/syscall_hook.c:206-207 解析 sys_call_table)。
  **CFI enforcing 下 sys_call_table 存的是 `.cfi_jt` 跳板地址**——
  必须把跳板地址解析出来替换，否则 CFI check 失败 panic。
  ReSukiSU 的 `.cfi_jt` 支持正是为此设计。

### 3. SUSFS 与 CFI 兼容性 (已验证)

- SUSFS 用 **kprobe** (`register_kprobe`/`unregister_kprobe`，
  见 `KernelSU/10_enable_susfs_for_ksu.patch:638-658`)。
- CFI 只校验**间接调用**，kprobe 是**指令级断点/跳转替换**——不经过 CFI 检查。
- 官方 config `CONFIG_KPROBES=y` + `CONFIG_KPROBES_QGKI=y` → kprobe 子系统
  在官方内核中启用，SUSFS 可正常注册。

### 4. clang22 编译 5.4 内核 (官方实证 + 社区实证)

- **官方实证**：官方 boot.img 就是 clang 22.0.2 (r596125) 编的（版本串铁证）。
- **社区实证**：Xiaomi Mi Mix 4 (kernel 5.4.302) 用 Clang LTO + CFI +
  Shadow Call Stack 成功编译 KernelSU-Next + SUSFS v1.5.5。
- **风险点**：`Makefile:860 KBUILD_CFLAGS += -Werror` —— clang22 新警告
  (如 `-Wdefault-const-init-var-unsafe`) 会直接编译失败。
  **官方源码已通过 clang22 编译**（官方即 clang22），风险只在我们加的 patch：
  - 50_ SUSFS patch（大量新代码）→ 若触发新警告需补 `-Wno-*`
  - trace include / tcpc / oplus_project 都是极小改动
  - **兜底**：workflow 编译步骤前若失败，可加
    `KBUILD_CFLAGS += -Wno-default-const-init-var-unsafe` 等

### 5. LTO 链接风险

- 5.4 的 LTO 机制在 **Makefile 内部** (793-1057 行) + `scripts/module-lto.lds`，
  非 upstream 5.12+ 的 Makefile.lto 方式——脚本 `scripts/lto-ld` 不存在
  (官方 5.4 不用)。link-vmlinux.sh 已处理 ThinLTO (`--thinlto-cache-dir`)。
- `ld.lld` 22 对 5.4 的 `--discard-all`/`--orphan-handling` 等 flag 兼容。
- **风险**：5.4 老代码个别地方可能不兼容 clang22 语义 (如 `__attribute__` 变化)，
  但官方同版本 clang22 已编译成功 → 风险集中在我们的 patch。

### 6. CFI enforcing (官方) + KSU 的组合风险 (最高风险点)

- 官方 `# CONFIG_CFI_PERMISSIVE is not set` = **CFI 校验失败直接 panic**。
- KSU 的 syscall table patch 替换函数指针——**若替换成裸函数地址而非
  `.cfi_jt` 跳板，调用时 CFI 校验失败 → kernel panic (无法开机)**。
- ReSukiSU 已内置 `.cfi_jt` 解析 → 理论兼容。
- **兜底开关** (workflow 输入 `enable_cfi`)：若 panic，可关闭 CFI
  (`./scripts/config -d CFI_CLANG -d CFI_CLANG_SHADOW`) 仅保留 LTO。
  关闭 CFI 后模块 `__cfi_slowpath` 引用由 70_ patch 兜底 (可选)。

### 7. 版本号 / vermagic

- 保持 `CONFIG_LOCALVERSION="-qgki-g22bfaae83596"` (写死官方串) +
  `-d CONFIG_LOCALVERSION_AUTO` → vermagic 与官方一致
  (`5.4.302-qgki-g22bfaae83596 SMP preempt mod_unload modversions aarch64`)。
  ⚠ 官方一换内核 revision 就必须同步改这里，否则 vendor 模块全被 `check_vermagic` 拒。
- LTO/CFI 编译后 struct module 布局与官方一致 → module_layout CRC 自动匹配，
  不需要 60_ patch 跳 CRC。

### 8. Module.symvers CRC 校验 (workflow 编译步骤尾部)

**背景**：run 32489911904 的 Image 中 vendor 模块被拒 (`disagrees about
version of symbol module_layout`)。workflow 因此在编译步骤尾部加了
**Module.symvers CRC 校验**：40 个符号对照官方值，`module_layout`
不匹配立即失败；artifact 一并上传 `kernel/Module.symvers` 供失败分析。

**40 个符号清单来源**：vendor `swr_dlkm.ko` 的 `__versions` 段
（64B/条），再用官方 boot.img 的 `__kcrctab` 反查补全。

#### 8.1 内核 revision 变更导致的 CRC 变化 (2026-09-24 更新)

| nightly | 官方内核 revision | 树日期 | module_layout |
|---|---|---|---|
| 20260817（23.2 时期，手机当时在跑的） | `c8c87694a044` | 2026-01-27 | `0x392bc26a` |
| 23.2 后期 (20260907/0914/0921) | `84e7d691ee3a` | 2026-08-22 | `0x32aa09e1` |
| **24.0 首个 (20261012)** | `4dac00dfc379` | 2026-08-22 | `0x32aa09e1` |
| **24.0 (20261110 起)** | `22bfaae83596` | 2026-11-07 | **待复核** |

> `4dac00dfc379` = `lineage-24.0` 分支 HEAD（commit message
> "arm64: configs: Regenerate Q/GKI holi defconfigs"）；`84e7d691ee3a` 为
> `lineage-23.2` HEAD，同一条 defconfig 重生成 commit。
> 两 revision 相差 **1090 个 commit**。
>
> ★ **24.0 适用性验证（2026-10-15 本机实测）**：官方 24.0 boot.img
> (`boot-oscarc-20261012.img`) 里 40 个 `__kcrctab` 值与官方 23.2 boot.img
> **40/40 完全一致**（两个 Image 大小亦同为 43493888 B）→ 下表与 workflow 里
> 的 40 符号期望表可直接用于 24.0，`module_layout` 仍为 `0x32aa09e1`。

**40 个符号中 17 个未变、23 个已变**。变动的 23 个：

```
__devm_regmap_init       0x5b50214e -> 0xf813045f
__regmap_init            0xd2ca9c4f -> 0xc2cfe3d6
_dev_err                 0xd72f0f38 -> 0xf58b10d2
bus_register             0xccd0b4a3 -> 0x16fd06ab
bus_unregister           0x3ecd980d -> 0x6025f0e2
dev_get_regmap           0xde1c7ffb -> 0x2ef6d2f9
dev_set_name             0xf7079be9 -> 0x40ab455d
device_for_each_child    0x552d9990 -> 0x0543f71d
device_register          0x43ca8ed5 -> 0x4c8a95b7
device_unregister        0x070f701b -> 0x98be9da8
driver_register          0xa1e3d6b3 -> 0xd83b86f9
driver_unregister        0x66e29c37 -> 0xacfc56f9
get_device               0x3e9a0de0 -> 0x9f76c44c
kmalloc_caches           0x91ea9a65 -> 0x41bdb885
kmem_cache_alloc_trace   0x4a2650f5 -> 0x3d9902e6
module_layout            0x392bc26a -> 0x32aa09e1
of_alias_get_id          0xd4e71368 -> 0x43aadc47
of_get_next_available_child 0x64e65b58 -> 0xe6ba705e
of_modalias_node         0x7f16941c -> 0xf993cc8e
of_property_read_u64     0x34abb066 -> 0x37dfa3a3
pm_generic_resume        0x9d3e14da -> 0xdc98fa9e
pm_generic_suspend       0x6179774c -> 0xad5ff920
put_device               0x46bc19b5 -> 0x23e50e24
```

未变的 17 个（基本类型/小结构，不受 defconfig 影响）：
`__cfi_slowpath` `__kmalloc` `__list_add_valid` `__list_del_entry_valid`
`__mutex_init` `__stack_chk_fail` `__stack_chk_guard` `idr_alloc`
`idr_find` `idr_remove` `kfree` `krealloc` `mutex_lock` `mutex_unlock`
`printk` `strcmp` `strlcpy`

**根因**：defconfig 重生成 commit（23.2 的 `84e7d691ee3a`，24.0 同 message 的
`4dac00dfc379`）改了
`holi-qgki_defconfig`，配置差异传导到 `struct module / device / bus_type /
device_driver / kmem_cache / device_node` 的 genksyms 展开 → CRC 变。

> 8-17 时期的静态排查已排除源码树差异，当时留下的谜团
> "实测 0x32aa09e1 ≠ 官方 0x392bc26a" 现在解释清楚了：我们当时用的是
> HEAD 树（= 新 defconfig），而官方 8-17 nightly 用的是旧 defconfig。
> **当时实测的 0x32aa09e1 与现在官方 9-21 的值完全吻合**，反向印证了
> 本次反查的正确性。

#### 8.2 新 CRC 的反查方法 (20261012 官方 boot.img)

```
1. 从 boot.img 取出 kernel Image (43,493,888 B)
2. vaddr 映射: vaddr = 0xffffffc010080000 + file_off
3. 关键恒等式: 对同一符号, 6*Y - P = const
     P = __ksymtab   项文件偏移 (24B/项: value, name, namespace)
     Y = __kcrctab   项文件偏移 (4B/项)
   (因 __ksymtab/_gpl 与 __kcrctab/_gpl 紧邻无 padding, 两表 const 相同)
4. 用 17 个"旧值命中"的锚点 (在 Image 内直接搜到旧 CRC, 且反推出
   __ksymtab 引用位置) 定出 const = 0xb74cb30 —— 17/17 一致
5. 由 const 反解 23 个 MISS 符号的 Y, 读出新 CRC (每个符号唯一候选)
6. 交叉验证:
   - 40/40 项的 __ksymtab value 字段均为合法 vaddr (0/40 非法)
   - 17 未变 / 23 已变 与 "直接搜到/搜不到" 的 HIT/MISS 分布完全吻合
   - module_layout=0x32aa09e1 == 8-17 时期 HEAD 树实测值
```

反查脚本与本轮产物留在 `../_crc921/`（`final_crc.py` / `verify.py` /
`verify_value.py` / `kernel_921.raw`）。

**残留风险**：新值是反查所得（非官方直接给出）。若某个值有误，workflow
的 CRC 校验会在 `module_layout` 不匹配时**立即失败**（不会产出坏内核），
届时用 artifact 里的 `kernel/Module.symvers` 与官方值对照即可修正。

## 验证点 (编译后)

0. **Module.symvers 校验**：workflow 自动对比 40 个关键符号 CRC
   （20261012 对应期望 `module_layout=0x32aa09e1`，不匹配构建直接失败）
1. `.config` 确认 `CONFIG_LTO_CLANG=y` + `CONFIG_CFI_CLANG=y` +
   `CONFIG_THINLTO=y` + `CONFIG_LD_IS_LLD=y` (workflow 自动检查)
2. `strings Image | grep "Linux version"` 应显示 clang 22 + LLD 22
3. 刷机后 `dmesg` 无 `disagrees about version of symbol module_layout`、
   无 `Unknown symbol` 错误
4. `lsmod` 应出现 btpower/adsp/q6/wcd938x 等音频蓝牙模块
5. `cat /proc/kallsyms | grep swr_driver_register` 应能解析到地址

## genksyms 双树诊断 (workflow 步骤 6.5, 仅失败时运行)

**背景（8-17 时期，23.2 旧项目）**：官方 Image (c8c87694a044 树) 的
`module_layout=0x392bc26a`，而我们用 lineage-23.2 HEAD 树实测
`0x32aa09e1`。静态排查已排除 config（官方=LTO 子集）、树（284 文件
include 图仅 4 个无关 DIFF）、编译器（当时官方 boot.img 实证是 clang
21.0.0 r563880c，llvm-project commit 5e96669f 同源）。

本步骤做**决定性对照实验**：官方 commit 纯树 + 我们的 `.config` +
我们的 clang22，重跑 `kernel/module.o`、`printk.o`、`slab_common.o`、
`drivers/base/core.o` 的 genksyms（`KBUILD_SYMTYPES=1` → `.symtypes`）：

```
[9a] HEAD 树: KBUILD_SYMTYPES=1 重编上述 4 个文件 → 4 个 .symtypes
[9b] 官方 commit 纯树 (GitHub archive tarball 下载) + 我们的 .config +
     我们的 clang22 → 同样 4 个 .symtypes + Module.symvers
[9c] diff 每对 .symtypes → 差异 token 直接可见
[9d] 判定:
     · 官方纯树 = 官方值   → 差异在 HEAD 树/config → diff 定位修复
     · 官方纯树 = 我们的值 → 官方 Image 含本地修改 (非纯树)
       → 后续走 CRC 强制覆盖方案 (改 genksyms 输出固定 CRC)
```

**2026-09-24 变更**：官方内核已改用 `4dac00dfc379`（= `lineage-24.0`
HEAD），我们 checkout 的就是官方树，"树不一致" 这一根因已消除；且官方
9-21 的 `module_layout` 现在是 `0x32aa09e1`（已由 20261012 官方 boot.img
反查确认）。因此该步骤由 `if: always()` 改为 **`if: failure()`** ——
不再每次白下载 200-300MB tarball + 双份编译，仅在前面步骤失败时运行，
保留定位能力。

**2026-11-12 变更**：官方 `20261110` nightly 的内核换成 `22bfaae83596`
（含 27 个 commit / 37 个文件）。需要重新关注的两点：

1. `arch/arm64/configs/vendor/holi_QGKI.config` 删了 6 项：
   `CONFIG_HOTPLUG_SIZE_BITS=29`、`CONFIG_MEMORY_HOTPLUG_DEFAULT_ONLINE=y`、
   `CONFIG_MEMORY_HOTPLUG_MOVABLE_NODE=y`、`CONFIG_MEMORY_HOTREMOVE=y`、
   `CONFIG_QCOM_MEM_OFFLINE=y`、`CONFIG_OVERRIDE_MEMORY_LIMIT=y`
   （对应 commit `8a0545202ae0` 移除 qc mem-offline driver、`1322227a87cf`
   删除 dts mem-offline node 以彻底禁用 PASR）。
2. `include/linux/posix-timers.h`、`kernel/{signal.c,exit.c}`、
   `kernel/time/posix-cpu-timers.c` 被改（UAF 修复）。

⇒ config 变了意味着 genksyms 展开可能变。workflow 里的 40 个
`EXPECTED` CRC 值**来源于 20261012 boot.img，待 20261110 复核**：
CI 首跑若 `module_layout` 不匹配，按 8.2 的反查算法对 20261110 的
`boot.img` 重算即可。

#### 8.3 补丁与 22bfaae83596 的兼容性（2026-11-12 实测）

无工作区 dry-run 方法：`git read-tree HEAD` 载入 index，再
`git apply --cached <patch>`（不动工作区文件）。结果：

| 补丁 | 结果 | 备注 |
|---|---|---|
| `50_add_susfs_in_kernel-5.4` | **OK** | `mm/memory.c` Hunk #2 offset +9（上游 16K vma padding 改过该文件，hunk 不重叠） |
| `60_add_rekernel` | **OK** | `kernel/signal.c` 上游改了 `lock_task_sighand()`（约 1375 行），与我们 56/1287 行两个 hunk 相距够远 |
| `65_add_lineage_hide_procfs` | **OK** | **必须在 50_ 之后打**：其 hunk 1 上下文 `#endif // #if defined(CONFIG_KSU_SUSFS_SUS_MAP) ...` 由 50_ 引入 |
| `70_add_cfi_slowpath` | **OK** | `kernel/module.c` 本次上游未改 |
| `55_` / `57_` / `58_` | **OK（按 BakaSU main 548d1dda）** | 只改 BakaSU 树 `kernel/feature/selinux_hide.c`；按 main 的 1837 行棘点重做后 offset 均为 0。适配 rc3 的旧版存于 `patches/bakasu-rc3/` |

合计 `33 files changed, 3666 insertions(+)`。

#### 8.4 BakaSU 升级：rc3 → main（2026-11-14）

- 上游仓库已从 `ReSukiSU/ReSukiSU` 改名为 **`Baka-SU/BakaSU`**（旧 URL 会 301
  重定向，`git clone` 仍能用；workflow 已改为直接写新名）。
- **已从 `v4.2.0-rc3`（`fa8311f6`）升级到 `main`（`548d1dda06`，2026-11-09）**。
  最新 release 仍停在 rc3，但 main 持续修 bug，且带来了实质的隐藏能力增强。
- rc3 → main 的 `kernel/` 差异（共 550 文件 +57271/-37209，其中 manager/app 占大头）：

| 变化 | rc3 | main | 意义 |
|---|---|---|---|
| **AVC dump hook** | 无 | `security_dump_masked_av_fn` / `context_struct_compute_av_fn` / `legacy_*` 三组函数指针 hook | **实质增强**：被拒的 AVC 不再在 dmesg 留 masked-av 痕迹 |
| **preinit**（全新 52 文件 +7365） | 无 | `__init` 阶段把 nolibc 静态 ELF 塞进匿名 shmem，让 PID 1 执行；`modules.rc` 可放 **`/metadata/vold/ksu`** | 提前于 init 二阶段挂载，且该路径不在 `/data/adb/` 下，绕开 duck 的 `is_suspicious_loader_path()` |
| **UAPI 版本** | `v4` | `v6` | 新增 `KSU_IOCTL_LOOKUP_SYMBOLS`(`_IOW('K',22)`)、`KSU_GET_INFO_FLAG_PREINIT`、`EVENT_SERVICES=4`、`force_feature` 启动参数。**kernel 与 manager APK 必须配套** |
| **SELinux API 兼容探测** | 无 | `kernel/tools/kernel_compat.mk` +49 行：`KSU_COMPAT_HAS_EXTENDED_PERMS` / `_STRICTER_MLS_CONTEXT_TO_SID` / `_CONTEXT_ADD_HASH` / `_NR_COMPAT32_SYSCALLS` | 5.4 的 `services.c` 若有 `context_add_hash` 会走与 rc3 不同的代码路径 |
| **compat(32位) syscall hook** | 无 | `kernel/hook/arm64/syscall_hook.c` +278：新增 `compat_sys_call_table` hook | 64 位机制未变，仍走 `ksu_patch_text` 改 `sys_call_table`，故 `60_` rekernel 仍有效 |
| **module_load_filter → module_blacklist** | 336 行 | 删掉，重写为 143 行 | 模块加载过滤逻辑重做 |
| **新 feature** | — | `KSU_FEATURE_SHELL_SU_ADB_ONLY = 6` | 只允许 adb shell 拿 su |
| **sulog** | — | `kernel/sulog/event.c` +3 -41 | 精简 |

- **`50_` 无需改动**（已逐项验证）：`ksu_handle_faccessat/stat` 在 `CONFIG_KSU_SUSFS`
  下仍是 `struct filename **` 约定；`KSU_COMPAT_USE_STATIC_KEY` 在 5.4 仍定义
  （`compat/kernel_compat.h:379`，条件 `>= 4.3`）→ 与 50_ 的
  `extern struct static_key_true ksu_su_compat_enabled` 类型一致；
  `__ksu_is_allow_uid_for_current` 在 `kernel/policy/allowlist.c:311` 仍在；
  4 个 Kconfig 选项名全部未变。
- **`55_` / `57_` / `58_` 已按 main 重做**（棘点行号：`my_write_access` `:307` /
  `sscanf` `:336`；`my_write_context` `:241` / `:246`；setprocattr `str[size-1]`
  `:487-488`；换行短路条件 `:452`）。**rc3 与 main 的错点不通用**：适配 rc3
  的旧版存于 `patches/bakasu-rc3/`，回退时三个文件必须成对替换。
- ⚠ `resukisu_ref` **不要填 `latest`**（内容会漂移，补丁棘点可能再次失配）。

#### 8.5 Manager APK 自行构建（`build-bakasu-manager.yml`）

BakaSU 官方 main 分支**没有发布 APK**：最新 release 仍停在 `v4.2.0-rc3`
（UAPI v4，2026-09-22），而内核侧已升到 main（UAPI v6）。官方 `Build Manager`
工作流带 `workflow_dispatch`，但在上游仓库里跑出来的产物用的是**一次性随机
keystore**（`build-manager.yml:32-47`），每次签名不同，装一次卸一次。

因此本仓库自带 `.github/workflows/build-bakasu-manager.yml`：

| 项 | 说明 |
|---|---|
| 源码 | `bakasu_ref` 输入，默认 `548d1dda`；用 `git clone --filter=blob:none` 保留完整提交历史 |
| 版本名 | `version_name` 输入，默认 `v4.3.0`，作为 git tag 打在 HEAD → `getGitDescribe()` |
| versionCode | `30000 + git rev-list --count HEAD + 700`（rc3 = 35171，新构建更高，可覆盖安装） |
| 签名 | `manager-signing/bakasu-manager.jks`（PKCS12 / 别名 `bakasu` / RSA 4096），密码明文写在 workflow env 里 |
| 包名 | 默认 `com.resukisu.resukisu`；`package_suffix` 填 `.dev` 可与旧版共存 |
| 产物 | `BakaSU_v4.3.0_35xxx-{arm64-v8a,armeabi-v7a,x86_64,riscv64,universal}-release.apk` |

⚠ 与官方 `v4.2.0-rc3` 签名不同，**第一次从官方版切过来要卸载一次**；之后同签
名可无缝覆盖升级。签名指纹：`71:F8:A8:1D:...:CC:20`（完整值见
`manager-signing/README.md`）。

⚠ **UAPI 4 → 6 其实不强制换 manager**：`uapi/supercall.h` 的差异全是纯新增
（`EVENT_SERVICES=4`、`KSU_GET_INFO_FLAG_PREINIT=1<<5`、
`KSU_IOCTL_LOOKUP_SYMBOLS=_IOW('K',22)`、`KSU_FEATURE_FLAG_*`），唯一语义变化是
`ksu_get_feature_cmd.supported` 由 bool 改 bit flags（布局不变，bit0 兼容）；
manager 侧也没有 UAPI 版本门禁（`Natives.managerUAPIVersion` 只作为
`KSU_UAPI_VER` 环境变量喂给脚本）。所以旧 rc3 manager + main 内核可以正常运行，
只是看不到 `shell_su_adb_only` 这个新开关。

诊断产物（head_*.symtypes / off_*.symtypes / diff_*.txt）随 artifact 上传，
供本地精确分析。

## 9. Re:Kernel (binder/signal 卡顿治理, patch 60_)

上游 [JackA1ltman/Re-Kernel](https://github.com/JackA1ltman/Re-Kernel)，
已移植为 `patches/60_add_rekernel.patch`。它不是 root 方案，而是给
「墓碑(tombstone)用户」补上系统级的后台冻结/被杀上报：

| 文件 | 改动 |
|---|---|
| `drivers/android/binder.c` | 事务 / 回复 / oneway 溢出埋点 (`rekernel_binder_transaction`、`binder_trans_handler`、`binder_reply_handler`、`binder_overflow_handler`) |
| `kernel/signal.c` | `do_send_sig_info()` 中 SIGKILL/SIGTERM/SIGABRT/SIGQUIT 上报 `rekernel_report(SIGNAL, ...)` |
| `drivers/rekernel/{Kconfig,Makefile,rekernel.c,rekernel.h}` | 新驱动，`CONFIG_REKERNEL` (default y)，`CONFIG_REKERNEL_NETWORK` (default n) |
| `drivers/Kconfig` / `drivers/Makefile` | **不在 patch 里**，由 workflow 步骤 4.55 用幂等 `sed`/`printf` 挂载（见下） |

**集成要点**：
- 与 55_/50_ **无文件重叠**（50_ 只动 `fs/`、`drivers/input/input.c`、`kernel/{kallsyms,reboot,sys}.c`、`mm/`、`security/selinux/avc.c`）→ patch 顺序无约束。
- `binder.c` / `signal.c` 用 `#include <../rekernel/rekernel.h>`、
  `<../drivers/rekernel/rekernel.h>` 这类**内核根相对路径**，
  依赖 `KCFLAGS='-I.'`（配置与编译步骤均已带，与高通相对 include 共用）。
- 纯 C 埋点 + 新字符设备驱动，不涉及间接调用跳转 → 与 **CFI enforcing 无冲突**；
  不改变 struct 布局 → 不影响 module_layout CRC。
- **挂载为何不走 patch**（CI 首跑教训）：步骤 10 集成 ReSukiSU 时已改过
  `drivers/Kconfig`（在末尾 `endmenu` 前插 `source "drivers/kernelsu/Kconfig"`）和
  `drivers/Makefile`（末尾追加 `obj-$(CONFIG_KSU) += kernelsu/`），patch 里这两个
  文件的 context 必然错位 → `Hunk #1 FAILED at 230` / `FAILED at 186`，随后
  `patch --dry-run` 报「未应用干净」直接 fail。改为 patch 只管 6 个纯净文件
  （`drivers/rekernel/*` 4 个 + `binder.c` + `signal.c`），两个挂载用
  `grep -q ... || sed/printf` 幂等完成（与步骤 10 同手法，可重复运行）。
- workflow 步骤 4.55 应用后会校验 `rekernel_binder_transaction`、
  `rekernel_report(SIGNAL`、`source "drivers/rekernel/Kconfig"`、
  `obj-$(CONFIG_REKERNEL)` 四个标记，缺一即构建失败。

## 10. Lineage Hide procfs 路径清洗 (patch 65_)

上游 [null07089/Lineage_Hide](https://github.com/null07089/Lineage_Hide) 的
`scripts/patch-kernel.sh`（bash + 内嵌 python 的语义补丁，非本仓库格式），
已改写为可直接 `patch -p1` 的 `patches/65_add_lineage_hide_procfs.patch`。

**解决什么问题**：SUSFS 的 `sus_path` 只在 namei/getdents 这类「按路径访问」
的 syscall 上拦截；而 `/proc/<pid>/maps`、`/proc/<pid>/fd/*` 的内容是内核用
`d_path()` 自己拼出来的字符串，不经过那些入口 —— 宿主机路径里的 ROM 名
（`lineage` 等）会直接暴露给检测 App。50_ patch 对 `do_proc_readlink()` 只有
一个钩子，且那是 `CONFIG_KSU_SUSFS_OPEN_REDIRECT` 的「重定向后显示原路径」，
不做关键词清洗；`seq_file_path()` 则完全没被 50_ 碰过。

| 文件 | 改动 |
|---|---|
| `include/linux/lineage_hide.h`（新增） | `lineage_hide_active()` = `current_uid().val >= 10000`；`lineage_hide_scrub_rom_names()` 对 `lineage/crdroid/aospa/pixelexperience/omnirom/protonaosp` 做 `strncasecmp` 匹配，命中就把**最后一个字符换成 `x`**（等长，不改变字符串长度/偏移） |
| `fs/proc/base.c` | `do_proc_readlink()` 里 `d_path()` 成功之后插 `lineage_hide_scrub_rom_names(pathname)` → 影响 `/proc/<pid>/fd/*`、`map_files/*` |
| `fs/seq_file.c` | 整个替换 `seq_file_path()` 实现（`seq_get_buf` / `d_path` / `mangle_path` / `seq_commit`）→ 影响 `/proc/<pid>/maps`、`smaps`、`numa_maps` |

**集成要点**：
- **顺序依赖**：`fs/proc/base.c` 首个 hunk 的上下文含有 50_ 写入的
  `#endif // #if defined(CONFIG_KSU_SUSFS_SUS_MAP) || defined(CONFIG_KSU_SUSFS_OPEN_REDIRECT)`，
  所以 workflow 里本 patch 必须在 **4.5 (50_) 之后**（现排在 4.52）。
  已在本机实测：官方原版两个文件 → 先打 50_ 的 base.c 段 → 再打 65_，干净应用。
- **只用已有符号**：`seq_get_buf` / `seq_commit`（`include/linux/seq_file.h`
  static inline）、`mangle_path`（`fs/seq_file.c` 内定义并 EXPORT）、
  `d_path`（经 `include/linux/fs.h:8 -> linux/dcache.h`）。
- **只改显示字符串**：文件访问、inode、mount 一律不变；不新增 struct → 不影响
  `module_layout` CRC（既不触发 60_ 那类跳 CRC 需求，也不与 CFI 冲突）。
- 与 60_ Re:Kernel **无文件重叠**，两者先后顺序无约束。
- workflow 步骤 4.52 会校验 `LINEAGE_HIDE_APP_UID_MIN`、两个调用点，以及
  `seq_get_buf` / `seq_commit` / `mangle_path` / `dcache.h` 四项 API 可见性，缺一即失败。
- 可选性：不打这个 patch，内核与模块其余功能不受影响，只少这层进程内 procfs 路径伪装。

## 11. selinux_hide context 守卫 (patch 57_)

上游 [null07089/Lineage_Hide](https://github.com/null07089/Lineage_Hide) 的
`scripts/selinux_hide_patch.sh` 给 KernelSU 的 `kernel/feature/selinux_hide.c`
加 **3 处**特权域守卫。本仓库的 `55_` 已覆盖其中 `my_write_access()` 那一处
（且比上游更宽：`fsck_untrusted` / `adbroot` / `:su:` 任一命中就 `goto out`），
`57_` 补齐另外两处 `-EINVAL` 守卫：

| 函数 | 出口 | 新增行为 |
|---|---|---|
| `my_write_context()` | `/sys/fs/selinux/context` | `strnstr(buf, "adbroot", size)` 命中则 `return -EINVAL` |
| `ksu_handle_selinux_setprocattr()` | `/proc/self/attr/current` 换域 | `strnstr(str, "adbroot", size)` 命中则 `return -EINVAL` |

**为何用 `strnstr()` 而非上游的 `strstr()`**：两处 `buf` / `str` 都直接来自
`write()` 的用户缓冲区，**不保证 NUL 结尾**，`strstr()` 可能越界读；
`strnstr()` 已在 `lib/string.c:993` 提供并 `EXPORT_SYMBOL`，按 `size` 限长。

**为何统一 `-EINVAL`**：`selinux_hide` 的应答来自开机时备份的「干净」策略
（`kernel/selinux/rules.c:154 backup_sepolicy`，在给 `ksu` 域授权之前快照），
但那份策略的 sidtab 是新分配、`latest_granting` 硬编码为 1，**并不是完整镜像**。
`adbroot` / `su` / `fsck_untrusted` 是原版策略自带的域，在备份策略里同样存在 ——
放行校验就会让检测工具拿到「域存在」，与 `ro.build.type=user` 的伪装形成矛盾。
统一回 `-EINVAL` 把差异压成「域不存在」。

**集成要点**：
- **顺序依赖**：本 patch 的行号基准是打完 `55_` 之后的文件，必须紧跟步骤 4.4
  （workflow 里排在 **4.42**）。
- 纯字符串判断 + 返回错误码，不改策略、不改 struct → 与 CFI、`module_layout` CRC 均无关。
- 上游脚本**不能直接跑**：它的 `my_write_access()` 锚点是
  `ksu_avc_has_perm_compat(...)`，而 ReSukiSU 4.2.0-rc3 实际是
  `avc_has_perm(...)`，实测报
  `error: cannot find the insertion point inside my_write_access(); the file was edited or reformatted - patch it manually`。
- workflow 步骤 4.42 会校验 `grep -c 'strnstr(.*adbroot'` 恰为 **2**，缺一即失败。

## 12. setprocattr 换行短路 (patch 58_)

`ksu_handle_selinux_setprocattr()` 沿用了 AOSP 的转换条件：

```c
if (size && str[0] && str[0] != '\n') {
    /* ... 走备份策略解析 ... */
}
```

这里有一个可观测的行为差异。`selinux_hide` 开启后，普通非法载荷（如
`u:r:__selinux_hide_probe_invalid__:s0`）会进入本函数、在备份策略里解析失败，
**只产生 1 次 AVC lookup**；而等长但首字节为换行的载荷（`\n:r:__...:s0`）
被 `str[0] != '\n'` 短路，直接落到 stock `selinux_setprocattr()`，那里对
`name == "current"` 先做 `PROCESS__SETCURRENT` 的 `avc_has_perm()`，再因
`sid == 0` 返回 `-EINVAL` —— **共 2 次 AVC lookup，且多花 313~365 ns**。

两条路径对调用者都返回 `-EINVAL`，却留下可被观测的时序/计数差。
duck-detector 的 `App Zygote attr/current timing` 就是拿这对载荷做 A/B 对比，
其源码 `capability/selinuxpolicy/data/src/main/cpp/selinuxpolicy/avc_lookup_probe.h`
里的注释把这件事写得很白：

```c
// selinux_setprocattr checks SETCURRENT, then converts a value that does not start with a
// newline. A names a type no policy defines and fails conversion with EINVAL; B skips conversion
// and fails with EINVAL on the empty SID. Equal lengths keep the copied bytes identical.
constexpr char kPayloadA[] = "u:r:__selinux_hide_probe_invalid__:s0";
constexpr char kPayloadB[] = "\n:r:__selinux_hide_probe_invalid__:s0";
```

`58_` 把条件改为 `if (size && str[0])`，让换行载荷也走本函数的备份策略解析：
`string_to_context_struct()` 里 `p = scontextp; while (*p && *p != ':') p++;`
遇到首字符换行直接 `goto out` → `-EINVAL`。于是两类载荷 AVC 计数都是 1、
耗时一致，差异消失。

**为何语义安全**：
- stock `selinux_setprocattr()` 对 `\n` 开头载荷的结局本就是 `-EINVAL`
  （AOSP 注释 `/* Obtain a SID for the context, if one was specified. */`
  说明换行开头 = “未指定上下文” → `sid` 保持 0 → `current` 分支 `goto abort_change`）。
- 本函数开头已有 `if (strcmp(name, "current")) goto call_orig;`，
  故 `exec` / `fscreate` / `keycreate` / `sockcreate` 四类 attr 的
  “空载荷 = 清除标签”语义完全不受影响（含 stock 的 fscreate 审计逻辑）。
- `current` 分支在 `sid == 0` 时本就返回 `-EINVAL`，不存在依赖空载荷成功的合法用法。

**集成要点**：
- 错位不成立：只改一个条件表达式，不新增/删除 struct → 与 CFI、`module_layout` CRC 无关。
- **顺序依赖**：尾点在 `57_` 写入的“换行剥离”块之后，必须排在 4.42 之后
  （workflow 里排在 **4.44**）。
- workflow 步骤 4.44 校验旧条件 `grep -c "if (size && str\[0\] && str\[0\] != "` 为
  **0**，且新条件 `if (size && str\[0\]) {` 存在，缺一即失败。
- 也可不改内核先验证：`ksud feature set selinux_hide 0` 可运行时关掉整个特性
  （代价是 `/sys/fs/selinux/{access,context,status}` 三处伪装同时失效）。

## 13. 自签 manager 授权 + 密钥管理 (2026-11-14)

**现象**：自编译的 manager APK 装上后，首页两张卡：
- 「您使用的管理器并非 BakaSU 官方管理器，您可能无法获得权限」
- 「不支持 / 内核上未检测到 KernelSU 驱动程序，内核错误？」

**根因**（不是内核问题，dmesg 铁证）：
```
KernelSU: Found new base.apk at path: /data/app/.../base.apk, is_manager: 0
KernelSU: Manager search finished
```
内核 `throne_tracker` 扫到 APK 但签名不在允许列表 → `is_manager: 0`
→ `KernelRepository.kt:25` 的 `Natives.isManager` 为 false
→ `ksuVersion` / `kernelUAPIVersion` 都是 null → 落到 `HomePage.kt:673` 的 `else` 兜底卡。

### 13.1 内核比对的是什么

`kernel/manager/apk_sign.c:34` 的允许列表：
```c
static apk_sign_key_t apk_sign_keys[] = {
    { EXPECTED_SIZE_BAKASU, EXPECTED_HASH_BAKASU },   /* Baka-SU/BakaSU */
    ...
};
```
`:148 if (ksu_sha256(cert, certificate_size, digest))` → 对 **APK v2 签名块里的第一张证书 DER**
算 sha256，再 `:166 if (certificate_size == sign_key.size && strcmp(sign_key.sha256, hash_str) == 0)`。

所以两个宏就是「**证书 DER 的字节数** + **证书 DER 的 sha256**」，与 APK 内容、签名参数无关。

#### 13.1.1 陷阱：RSA 4096 证书会被静默拒绝（2026-11-14 实测）

`apk_sign.c:137` 有一行上游硬编码的上限：

```c
#define CERT_MAX_LENGTH 1024
    if (certificate_size > CERT_MAX_LENGTH) {
        pr_info("cert length overlimit
");
        return false;
    }
```

它在**算 sha256 之前**就返回，所以指纹改得再对也没用。RSA 4096 的证书 DER 是
**1373 字节 (0x55d)** > 1024 → 必然被拒。刷了带正确指纹的内核后 dmesg 仍然是：

```
[155.806299] KernelSU: cert length overlimit
[155.806302] KernelSU: Found new base.apk at path: .../com.resukisu.resukisu-.../base.apk, is_manager: 0
```

与正常 app 的区别：正常 app 那条前面会有 `KernelSU: sha256: <64hex>`，
被 overlimit 拒掉的**没有** sha256 行 —— 这是最快的判别法。

因此 `build-sukisu-lto24.yml` 在注入指纹之后还会把上限放宽：

```bash
sed -i "s|^#define CERT_MAX_LENGTH .*|#define CERT_MAX_LENGTH 2048|"   kernel/manager/apk_sign.c
```

`char cert[2048]` 放在 kworker 的 16 KB 内核栈上仍然安全；主流证书
（RSA 2048/3072、ECDSA P-256/P-384）本来就 ≤ 1024，不受影响。

**换密钥时必须同时检查证书 DER 大小**：

```bash
keytool -exportcert -keystore bakasu-manager-v2.jks -alias bakasu | wc -c   # 必须 <= 2048
```

想完全避开这个改动，就生成 RSA 2048 的密钥（DER ≈ 850~900 字节）。

### 13.2 根治（两份 workflow 已内置）

1. `build-sukisu-lto24.yml`：clone BakaSU 之后用 sed 把自签证书指纹写进
   `kernel/manager/manager_sign.h` 的 `EXPECTED_SIZE_BAKASU` / `EXPECTED_HASH_BAKASU`，
   然后 `grep -qi` 断言注入成功否则构建失败。值在顶层 env：
   ```
   MANAGER_SIGN_SIZE: '0x55d'
   MANAGER_SIGN_HASH: '48480a1fc5145334059cfc0f6c767dd5b6fdf05d4ffe2a5af03e80478c909a7d'
   ```
   这是**公开的证书指纹，不是密钥**，放进仓库没有风险。
2. `build-bakasu-manager.yml`：clone 之后 sed 掉 `KsuCli.kt:175` 里硬编码的官方 hash
   （`"size: 0x377, hash: d3469712..."` → 自签值），消除「非官方管理器」警告卡。

### 13.3 密钥管理（2026-11-14 轮换）

初版把 `.jks` 和明文密码直接放仓库里（commit `8e2d4ac`）。**已视为泄露并弃用**，
原因：`45e33ba` 之后内核信任这个签名，泄露的签名等于「伪造 manager = 内核级 root 后门」
（内核只比对 size + hash，不看来历；manager 有权改 allowlist 授权 root、装 system 模块）。

现行做法：

| 项 | 位置 |
|---|---|
| keystore 本体 | GitHub Secrets `MANAGER_KEYSTORE_BASE64`（`base64 -w0 bakasu-manager-v2.jks`） |
| keystore 密码 | GitHub Secrets `MANAGER_KEYSTORE_PASSWORD` |
| 证书指纹 | 两个 workflow 的 `env`（公开值） |
| 仓库内 | 只有本说明，**没有 .jks** |

新增/更换密钥的完整步骤：
```bash
# 1. 生成 (RSA 4096, PKCS12, 有效期 10000 天)
keytool -genkeypair -v -keystore bakasu-manager-v2.jks -alias bakasu \
  -keyalg RSA -keysize 4096 -validity 10000 -storetype PKCS12 \
  -storepass '<新密码>' -keypass '<新密码>' \
  -dname "CN=BakaSU Manager (oscarc), OU=SelfBuild, O=oscarc-lto24, C=CN"

# 2. 取证书指纹 (不需要 APK, 不需要设备)
keytool -exportcert -alias bakasu -keystore bakasu-manager-v2.jks \
  -storepass '<新密码>' -file cert.der
stat -c%s cert.der        # -> MANAGER_SIGN_SIZE, 十进制转十六进制
sha256sum cert.der        # -> MANAGER_SIGN_HASH

# 3. 填进 GitHub Secrets 与两份 workflow 的 env, 重新构建内核与 manager
```

**设备侧复核**（拿到 APK 后）：
```
adb shell su -c '/data/adb/ksud debug get-sign /data/app/~~xxx==/com.resukisu.resukisu-xxx==/base.apk'
# size: 0x55d, hash: 48480a1fc5145334059cfc0f6c767dd5b6fdf05d4ffe2a5af03e80478c909a7d
```

### 13.4 过渡方案（不刷内核，30 秒见效，重启保持）
```
adb shell su -c '/data/adb/ksud kernel dynamic-manager set-apk <自己的 base.apk 路径>'
```
`userspace/ksud/src/android/dynamic_manager.rs:70` 的 `set()` 写
`/data/adb/ksu/.dynamic_manager`，`init_event.rs:51` 的 `booted_load()` 开机自动重放。

### 13.5 注意

- 改 `manager_sign.h` 后，官方 BakaSU/KernelSU/KOWX712 的 manager 就不再被认了
  （`CONFIG_KSU_MULTI_MANAGER_SUPPORT` 开启时其余槽位仍在，但被替换的是无条件的 BAKASU 槽位）。
- **轮换密钥 = 必须重刷内核**：`EXPECTED_HASH_BAKASU` 是编译期常量。同时旧 manager 要卸载重装
  （签名变了无法覆盖安装）；`/data/adb/ksu/` 下的配置、模块不受影响。

## 14. NFQUEUE conntrack glue + 产物分发改 7z + 正式版 Release（2026-12-06, run 9）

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

## 备选: 关闭 CFI 的降级方案

若 CFI enforcing 下 KSU 引发 panic (无法开机)：
1. workflow 输入 `enable_cfi: false` 重跑 (仅 LTO, 无 CFI)
2. 或临时在 config 步骤加 `./scripts/config -e CFI_PERMISSIVE`
   (CFI 校验失败只告警不 panic, 最保守)

## 文件结构

```
sukisu-oscarc-lto24/
├── .github/workflows/build-sukisu-lto24.yml   # 32 步 workflow
├── patches/
│   ├── 50_add_susfs_in_kernel-5.4.patch       # SUSFS 5.4 移植 (含 sucompat ABI 适配)
│   ├── 55_add_selinux_hide_access_filter.patch # BakaSU main selinux_hide access 探测过滤
│   ├── 57_add_selinux_hide_context_guards.patch # selinux_hide context/setprocattr 的 adbroot 守卫 (必须紧跟 55_)
│   ├── 58_add_selinux_hide_setprocattr_guard.patch # 关闭 setprocattr 换行短路 (必须排在 57_ 之后)
│   ├── bakasu-rc3/                            # 适配 v4.2.0-rc3(fa8311f6) 的 55/57/58 备份
│   │   ├── 55_add_selinux_hide_access_filter.patch
│   │   ├── 57_add_selinux_hide_context_guards.patch
│   │   └── 58_add_selinux_hide_setprocattr_guard.patch
│   ├── 60_add_rekernel.patch                  # Re:Kernel (binder/signal; drivers/ 挂载见 workflow 4.55)
│   ├── 65_add_lineage_hide_procfs.patch       # Lineage Hide procfs 路径清洗 (必须排在 50_ 之后)
│   └── 70_add_cfi_slowpath.patch              # 仅 enable_cfi=false 时应用 (CFI 关闭兜底)
├── manager-signing/                          # BakaSU Manager 自用签名密钥
│   ├── bakasu-manager.jks                     # PKCS12, 别名 bakasu, RSA 4096
│   └── README.md                              # 参数/指纹/为何密码明文
├── _tools/check_hunk_headers.py               # patch hunk 头校验小工具
└── README.md
```
