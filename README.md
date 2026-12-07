# ace5PRO Kernel Autobuild

从任意 Android `boot.img` 出发，自动提取内核配置与版本，匹配公开内核源码，重新编译全开内核，重打包并预修补 APatch，或内置 SukiSU-Nova（KernelSU 驱动）+ SUSFS + KPM 作为默认 root 方案。

这个仓库不是“只靠 boot.img 就能编译”的魔法工具。`boot.img` 提供的是**怎么编**（完整 `.config`、内核 release、clang 版本、boot header），不提供**源码在哪**。所以每个设备/ROM 需要一份 `profiles/<name>.json` 来说明源码仓库和可用的 commit。

## 工作流做什么

```text
boot.img
  ├─ 解析 boot header（v3/v4）
  ├─ 取出裸 kernel
  ├─ 提取 IKCONFIG → stock.config
  ├─ 解析 Linux version / localversion / g<sha> / clang banner
  ↓
profiles/<device>.json
  ├─ 源码仓库
  ├─ 固定 commit（推荐）
  ├─ 或 boot 内嵌 g<sha>（公开仓库可查到时）
  └─ 或自动扫描分支历史匹配 Makefile 版本
  ↓
检出源码 → 校验 Makefile 版本 → 应用功能补丁
  ↓
stock.config + 功能片段 → olddefconfig
  ↓
make Image → magiskboot repack → 预修补（APatch 或 SukiSU 内置驱动）
  ↓
GitHub Release
```

仓库有两个工作流，走同一条 boot.img 驱动流程，只在最后「root 方案」不同：

| 工作流 | 文件 | root 方案 |
|---|---|---|
| Build boot-driven kernel (APatch) | `.github/workflows/build.yml` | KernelPatch 预修补 + APatch 管理器 |
| Build boot-driven kernel (SukiSU Nova + SUSFS full) | `.github/workflows/build-sukisu-full.yml` | 内置 KernelSU 驱动（SukiSU-Nova）+ SUSFS v2.4.0 + KPM |

## 源码布局：内核树 + vendor 叠加

公开的 OnePlusOSS 内核树把 `vendor/oplus` 和各 vendor 驱动做成了相对符号链接（例如
`kernel/oplus_cpu -> ../../../vendor/oplus/kernel/cpu`），但仓库里并不包含
`vendor/` 目录。工作流会额外拉取配套仓库
`OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750`（同一个
15.0.0 分支），并按 Android 的原始目录布局叠加：

```text
ws/
├── kernel_platform/
│   ├── kernel/                        内核源码（profile 的 pinned_ref）
│   └── qcom/opensource/devicetree/    qcom 设备树
├── vendor/
│   ├── oplus/                         OPLUS 内核驱动（cpu/charger/ipc/...）
│   └── qcom/opensource/display-drivers/
└── modules/                           临时的 vendor 仓库 sparse checkout
```

这样 `drivers/android/oplus_binder`、`kernel/oplus_cpu` 等符号链接才能解析，
`init/Kconfig` 里的 `source "kernel/oplus_cpu/Kconfig"` 也才能正常工作。

## OnePlusOSS 官方源码项目（SM8750 / Ace 5 Pro）

Ace 5 Pro（hummer，PKR110，SM8750）在 `OnePlusOSS` 组织里相关的公开项目共 4 个：

| 项目 | 角色 | 本仓库用途 |
|---|---|---|
| `android_kernel_oneplus_sm8750` | msm-kernel（vendor 完整内核） | ✅ `profile.source`，编译主内核 |
| `android_kernel_modules_and_devicetree_oneplus_sm8750` | vendor 模块 + 设备树 | ✅ `profile.modules`，overlay vendor 驱动 |
| `kernel_manifest` | 内核 manifest（官方源码组合清单） | 参照官方组合 / 升 16 用 |
| `android_kernel_common_oneplus_sm8750` | GKI common 内核层 | ColorOS 16 时用（15 简化构建非必需） |

### 各自的依据与价值

**`android_kernel_oneplus_sm8750`（msm-kernel）**

- 内核源码本体。`oneplus/sm8750_v_15.0.0_oneplus_ace5_pro` 分支公开同步了 4 个 ColorOS 15 版本：408（`6bae970`）、701（`0a71368d`）、800（`e1c722df`）、861（`45fb33e6`）。
- 它自带 GKI common 内容（`android/abi_gki_aarch64_oplus` 等 ABI 定义都在此仓库内），所以「只编 Image」的简化构建不需要再单独拉 common。

**`android_kernel_modules_and_devicetree_oneplus_sm8750`（vendor 模块 + 设备树）**

- 主仓库把 `vendor/oplus` 和各 vendor 驱动做成符号链接，真正的驱动源码在这个配套仓库。构建时按 Android 原始目录布局 overlay 回来（见上文「源码布局」）。

**`kernel_manifest`（内核 manifest）**

- `oneplus/sm8750` 分支下的 `oneplus_ace5_pro.xml`（15）/ `oneplus_ace5_pro_b.xml`（16）是官方 repo 清单，权威定义了完整源码组合：
  - `android_kernel_common_oneplus_sm8750` → `kernel_platform/common`
  - `android_kernel_oneplus_sm8750` → `kernel_platform/msm-kernel`
  - `android_kernel_modules_and_devicetree_oneplus_sm8750` → 根目录
  - 以及一批 codelinaro 构建工具/prebuilts（bazel、clang、dtc 等）
- 价值：印证了本仓库「msm-kernel + modules 两仓库」的用法是正确且完整的；将来升 ColorOS 16 时照着 `oneplus_ace5_pro_b.xml` 切换三个仓库的 ref 即可。

**`android_kernel_common_oneplus_sm8750`（GKI common 层）**

- 官方组合里的 common 层。早期 ColorOS 15 同步（如 408 `6bae970`）的 msm-kernel 自包含、可单独编；但较新的 861 同步（`45fb33e6`）的 `fs/verity/verify.c` 已用上 common 层的多缓冲区哈希（`crypto_shash_finup_mb` / `mb_max_msgs`），单独编 msm-kernel 会编译失败——从 861 起 common 层已变成必需。
- 它有 `oneplus/sm8750_v_15.0.0_oneplus_ace5_pro`（15）与 `oneplus/sm8750_b_16.0.0_oneplus_ace5_pro`（16）分支。

### ColorOS 16 就绪

4 个项目**全部**提供 ColorOS 16（`b_16.0.0`）的 Ace 5 Pro 分支，最新同步到 `PKR110_16.0.10.500(CN01)`（2026-09-16）。后续升级只差把 profile 的 source/modules ref 切到 16 分支，再采集对应 boot.img。

## 使用方法

### 方式一：给 boot.img 直链（最简单）

把 `boot.img` 传到任意可直链的位置，然后手动触发：

```text
Actions → Build boot-driven kernel (APatch) → Run workflow
boot_url: https://.../colorOS403boot.img
profile:  hummer-coloros15
variant:  full
```

SukiSU + SUSFS + KPM 全开变体（默认 root 管理器为 SukiSU-Nova）：

```text
Actions → Build boot-driven kernel (SukiSU Nova + SUSFS full) → Run workflow
boot_url:   https://.../colorOS403boot.img
profile:    hummer-coloros15
variant:    sukisu-susfs-full
sukisu_ref: builtin-new   # 内置驱动分支（带 CONFIG_KSU_SUSFS / INLINE_HOOK）
```

`workflow_dispatch` 不支持直接上传文件，所以“上传”实际上是：

1. 新建/复用一个 GitHub Release，把 `boot.img` 作为资产上传，然后填资产的 `browser_download_url`；或
2. 传到自己的对象存储 / 网盘直链；或
3. 把 `boot.img` 提交进仓库（96 MiB，接近 GitHub 单文件上限，不推荐）。

### 方式二：本地有文件

```bash
gh release create boot-source --repo <owner>/<repo>
gh release upload boot-source ./colorOS403boot.img --repo <owner>/<repo>
```

然后把 Release 资产 URL 填进 `boot_url`。

### 方式三：多版本矩阵化构建（403/408/505/861）

`.github/workflows/build-sukisu-matrix.yml` 一次触发并行产出多个 ColorOS 版本内核，每个版本调用 reusable 的 `build-sukisu-full.yml`，自动映射 boot 资产与源码 commit：

| 版本 | boot 资产 | source_ref | 内核 | 匹配度 |
|---|---|---|---|---|
| 403 | `colorOS403boot.img` | `6bae970`（408） | 6.6.30 | 逼近（403 无公开 commit） |
| 408 | `colorOS408boot.img` | `6bae970` | 6.6.30 | 精确 |
| 505 | `colorOS505boot.img` | `6bae970`（408） | 6.6.30 | 逼近，需真机验证 |
| 861 | `colorOS861boot.img` | `45fb33e6` | 6.6.66 | 精确 |

boot 资产由 `.github/workflows/collect-boot.yml` 从一加官方 CDN 采集：861 为 EDL 整包（`unzip` 抽 `IMAGES/boot.img`），505/408 为 OTA 全量包（`payload-dumper-go` 抽 boot 分区），403 为既有资产；全部落在 `boot-source` Release。

## Profile

`profiles/hummer-coloros15.json`：

```json
{
  "device": "hummer",
  "rom": "ColorOS 15",
  "source": {
    "repo": "OnePlusOSS/android_kernel_oneplus_sm8750",
    "branch": "oneplus/sm8750_v_15.0.0_oneplus_ace5_pro",
    "pinned_ref": "6bae970075977590e85bc23e5f6e2eebf924700b",
    "auto_match": true,
    "use_boot_commit": true,
    "branch_filter": ["ace5_pro"]
  }
}
```

源码解析顺序：

1. 工作流输入 `source_ref`（手动指定，优先级最高）
2. boot 里的 `g<sha>`，如果在 `source.repo` 中查得到
3. `source.pinned_ref`（推荐，稳定可复现）
4. `source.auto_match`：扫描 `branch_filter` 匹配的分支，找 Makefile 版本与 boot 一致的最近 commit

对 OnePlus 这类厂商树，boot 里的 `g<sha>` 往往是高通内部 commit，公开仓库查不到；此时会落到 `pinned_ref`。

## 功能与“尽力而为”

功能补丁来自上游项目，目标是 android15-6.6 上游树时最稳。换到 ColorOS 的 6.6.30 / 6.6.66 树时，补丁不一定 100% 适配，因此工作流采用**尽力而为**：

- 每个补丁先 `--dry-run`，失败就回滚该补丁并把对应功能标记为 `false`
- 配置片段只为成功应用的补丁启用
- `build-info.txt` 会记录每个功能的实际状态

这意味着 PoC 构建可能不是“全开”，但能先保证编出一个可开机的内核，再逐个修补丁。

## SUSFS 与 KPM（SukiSU 变体）

SukiSU 变体额外叠加了：

- **SUSFS v2.4.0**：来自 `simonpunk/susfs4ksu` 的 `gki-android15-6.6` 分支（commit `30b9dc77`）。上游补丁基于 android15-6.6（6.6.143），与本仓库的 ColorOS 树有差异，`scripts/adapt_susfs_patch.py` 会按内核版本在应用前做适配：
  - **6.6.30（403/408/505，msm-kernel）**：去掉不存在的 `<trace/hooks/fs.h>`、`<linux/dma-buf.h>`、`<linux/zswap.h>` 三个 include 上下文；重写 `show_smaps_rollup()` 的 "Case 4" hunk（无花括号形式）；删除 `show_map_vma()` 里不存在的 `__fold_filemap_fixup_entry()`（16K folding 是 6.6.143+ 才有的 helper，6.6.30 用 `__VM_NO_COMPAT` 跳过 + `VMA_PAD_START` 填充）。
  - **6.6.66（861，GKI common 叠加）**：common 层已含上述 vendor hooks / 16K 助手，只需去掉 `<linux/dma-buf.h>` 一处 include 上下文。
  - 保留 `handle_selinux_setprocattr` 的 EINVAL 兜底，避免 isolated_app/WebView 的 setcon 被 SUSFS 拦截导致白屏。
- **KPM**：`CONFIG_KPM=y`（SukiSU 内核补丁模块机制，会强制 `KALLSYMS_ALL`）。

SUSFS 在「全开」变体里不再走「尽力而为」回退——补丁适配失败会直接失败，而不是静默降级为无 SUSFS。

## 关于模块 ABI

stock ColorOS 配置：

```text
CONFIG_MODVERSIONS=y
CONFIG_TRIM_UNUSED_KSYMS=y
CONFIG_UNUSED_KSYMS_WHITELIST="abi_symbollist.raw"
```

`abi_symbollist.raw` 是厂商私有构建输入，公开源码里没有。本仓库的处理：

- 关闭 `CONFIG_TRIM_UNUSED_KSYMS`，保留所有导出符号，避免 vendor_dlkm 模块缺符号
- 保留 `CONFIG_MODVERSIONS=y`，模块 CRC 仍按源码校验
- 强制 `CONFIG_LOCALVERSION` 与 stock release 完全一致，并关闭 `LOCALVERSION_AUTO`，避免 vermagic 不匹配

构建时会跑 `scripts/verify_abi_config.py` 做双守卫：

1. ABI 硬守卫：页大小 / 页表级别 / 物理·虚拟地址位宽必须与 stock 一致（改了必崩）。
2. config 白名单对照：除白名单（KSU/SUSFS/KPM/NoMount/NTsync/nftables/usb-serial/SYSVIPC/NTFS/BBR/BBG 等功能组 + 关闭 debug 的级联）外，任何相对 stock.config 的差异都判失败，捕获非预期漂移。

仍然存在风险：如果公开源码与厂商内部 commit 有结构体/符号差异，个别 vendor 模块可能 CRC 不匹配。只能通过真机验证。

## 已知限制

- 只支持未压缩 kernel 的 boot.img（ARM64 GKI 常见布局）；压缩 kernel 需要先 `magiskboot decompress`
- 只处理 `boot.img`，不处理 `vendor_boot.img` / `init_boot.img`
- 只编译 `Image`，不编译 vendor 模块；刷入后 vendor_dlkm 仍是原厂
- 不做 SuperKey 预置，APatch 走管理器签名验证模式
- APatch 变体不启用 SUSFS；SUSFS 与 KPM 只在 SukiSU 变体（`build-sukisu-full.yml`）中启用
- 861（`45fb33e6`，内核 6.6.66）单独编 msm-kernel 会因缺 common 层的 fs-verity 多缓冲区哈希 API 失败，需先叠加 `android_kernel_common_oneplus_sm8750`（`oneplus/sm8750_v_15.0.0_oneplus_ace5_pro`）；403/408/505 为 6.6.30

## 参考与上游

| 用途 | 上游 | 说明 |
|---|---|---|
| 内核源码（msm-kernel） | `OnePlusOSS/android_kernel_oneplus_sm8750` | 主内核树，ColorOS 15 公开同步 |
| vendor 模块 + 设备树 | `OnePlusOSS/android_kernel_modules_and_devicetree_oneplus_sm8750` | 配套 overlay 仓库 |
| 官方源码清单 | `OnePlusOSS/kernel_manifest` | `oneplus_ace5_pro.xml`（15）/ `_b`（16） |
| GKI common 层 | `OnePlusOSS/android_kernel_common_oneplus_sm8750` | 升 ColorOS 16 用 |
| root 管理器 + 驱动 | `SukiSU-Nova/SukiSU-Nova` | KernelSU 驱动 + 管理器 APK，默认 root 方案 |
| SUSFS | `gitlab.com/simonpunk/susfs4ksu`（`gki-android15-6.6`） | v2.4.0，commit `30b9dc77` |
| APatch（另一变体） | `bmax121/APatch` + `bmax121/KernelPatch` | KernelPatch 预修补 boot.img |
| 重打包工具 | `topjohnwu/Magisk` | `magiskboot` repack |
| SYSVIPC KABI 修复 | `ravindu644/Droidspaces-OSS` | 6.6.7/8 KABI 修复补丁 |
| cgroup / NTsync / CVE 补丁 | `Goldzxcbug/Droidspaces_Kernel_patch` | commit `dc0f76b`，仅用 `cgroup_limits/` + `NTsync/` + `CVE-UserNS/` 三目录 |
| NoMount | `maxsteeel/nomount` | commit `dcd77d0` |
| Baseband-guard | `vc-teahouse/Baseband-guard` | commit `48d9fde`，可选 LSM（默认关） |

## 关于 `Goldzxcbug/Droidspaces_Kernel_patch` 的采用范围

该仓库（commit `dc0f76b`）我们**只采用其中三个目录**：

- `cgroup_limits/fix_cgroup_limits_kabi_6.6.89.patch` —— cgroup limits KABI 补丁
- `NTsync/ntsync_base.patch` + `NTsync/ntsync_compat_android15-6.6.patch` —— NTsync 驱动
- `CVE-UserNS/cve-2026-43499-rtmutex-6.6.patch` —— rtmutex `waiter_task` 用户命名空间提权修复（`enable_cve_fix`，默认开）

**不采用 `OKI/6.6/Kernel_6.6.patch`**（13 文件、80+ 行的“大杂烩”），原因：

1. **违反「原厂基线、只补缺」原则**——其中多处是放宽/绕过内核既有保护，而非补缺：
   - `fs/overlayfs/*`：把官方明确拒绝 case-insensitive 文件系统的检查改成强制 `userxattr/index=false/xino=off` 绕过，并删掉 `DCACHE_OP_HASH/COMPARE` 的 weird-dentry 检查。
   - `kernel/module/main.c`：`info->sig_ok = true`，绕过模块签名校验。
   - `kernel/module/version.c`：`check_version()` 版本不一致时由 `return 0` 改 `return 1`，绕过 vermagic 校验。
   - `kernel/pid.c`：`find_task_by_vpid()` 找不到时 fallback 返回 `current`，改变内核 API 语义、掩盖调用方 bug。
2. **与已集成功能重复/冲突**：
   - `include/linux/sched.h` 的 SYSVIPC 用 `ANDROID_KABI_USE(1)` + `_ANDROID_KABI_REPLACE(2)(3)`，与已采用的 Droidspaces-OSS slot 6/7/8 补丁作用在同一段，会冲突。
   - `struct net_ext`（`net_namespace.h/.c` + nf_tables 三文件）是另一条 nftables KABI 路线，与已有的 nftables 方案二选一。
3. **粒度 / 可维护性**：6+ 个互不相关的功能点捆在一个补丁里，无法按需开关、单独回滚或定位。

将来若确实需要其中某一项（如 cgroup `CGRP_ROOT_NOPREFIX` 前缀链接、`struct net_ext`），应从该补丁单独拆出、逐项评估后再纳入，而不是整包打。

## 目录

```text
.github/workflows/build.yml            APatch 主工作流
.github/workflows/build-sukisu-full.yml SukiSU Nova + SUSFS + KPM 全开工作流（reusable）
.github/workflows/build-sukisu-matrix.yml 多版本矩阵化构建（403/408/505/861）
.github/workflows/collect-boot.yml     官方 boot.img 采集（OTA/EDL → boot-source Release）
profiles/                              设备/ROM 档案
config/                                内核配置片段
scripts/inspect_boot.py                boot header + IKCONFIG 解析
scripts/resolve_source.py              源码仓库/commit 解析
scripts/prepare_config.py              stock config + fragment 合并
scripts/adapt_susfs_patch.py           SUSFS 补丁按版本适配（6.6.30 / 6.6.66）
scripts/verify_abi_config.py           config 双守卫（ABI 硬约束 + 白名单漂移对照）
scripts/apply_*.py                     功能补丁
scripts/integrate_nomount.py           NoMount 内核源码接入
scripts/integrate_baseband_guard.py    Baseband-guard LSM 接入（可选，默认关）
scripts/try_patch.sh                   补丁应用/回滚
modules/                               辅助模块 zip
```

## 致谢

感谢以下开源项目及其作者，本仓库的构建流程与功能补丁都建立在其工作之上：

- **SukiSU-Nova** —— KernelSU 驱动与 root 管理器（默认 root 方案）
- **SUSFS**（simonpunk）—— 内核级隐藏方案
- **Droidspaces**（Goldzxcbug / ravindu644）—— 容器与 SYSVIPC KABI / NTsync / CVE 补丁
- **NoMount**（maxsteeel）、**Baseband-guard**（vc-teahouse）
- **APatch / KernelPatch**（bmax121）、**Magisk**（topjohnwu）
- **OnePlusOSS** —— 官方内核源码

尤其感谢这些社区补丁的作者们长期无偿的维护。
