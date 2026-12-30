# On-Device Userland Components (体检与修复)

刷入 `boot.img` + `vendor_boot.img` 不会自动安装全部用户态组件。本仓库用
[`userland-components.json`](../userland-components.json) 记录每个组件应安装的文件、
launchd 服务、源码/构建位置与修复命令，并提供体检脚本让使用者（或其 AI Agent）
直接知道“缺了什么、怎么补”。

## 一眼体检

```sh
# 在平板上（建议 root）：
python3 scripts/check-userland-components.py
# 缺 required/recommended 时退出码非零，适合 CI/AI 判断：
python3 scripts/check-userland-components.py --strict
# 机器可读（给 AI Agent 解析）：
python3 scripts/check-userland-components.py --json
# 只看某个组件：
python3 scripts/check-userland-components.py --component rotation
```

输出示例：

```text
[OK     ] rotation           (recommended) 四向自动旋转 (uke-rotationsync)
[MISSING] dynamic-island     (recommended) 灵动岛 (26C5035r Dynamic Island)
   缺失文件: /private/var/ngpu/npu/bin/uke-island-setup, ...
   修复: install -d /private/var/ngpu/npu/bin
         clang -O2 ...
```

脚本同时检查文件与 `launchctl print system/<label>`；缺失组件的 `修复` 字段直接
给出可执行命令（`--verbose` 会显示 optional 组件的修复命令）。

## 组件表

| id | 级别 | 说明 | 源码/产物位置 |
|---|---|---|---|
| `rotation` | recommended | 四向自动旋转 `uke-rotationsync` + LaunchDaemon | `tools/rotationsync/` |
| `sep-sync` | required | `MinimalAppleSEP` 密码同步 `uke-sep-tool` + `com.uke.sep-sync.plist`（`acm=3 sep=3` 必需） | `tools/sep/` |
| `gunyah` | optional | Gunyah EL2 Linux 运行器 `uke-vmm` + `uke-linux` | `tools/gunyah/` |
| `dynamic-island` | recommended | 26C5035r 灵动岛（`uke-island-setup` + `uke-bind-mount`） | `tools/dynamic-island/` |
| `npu-ane` | optional | Hexagon NPU / ANE 用户态套件（`x1e-aned`/`x1e-npud` 等） | `tools/npu/`（源码 pin 在 `sqlsec/Snapdragon-Hackintosh`，见其 README；**内核 CDSP/ANEDriver 支持尚未进入本公共仓**） |
| `apple-auth-store` | recommended | Apple ID / App Store / iCloud 三件套 + FairPlay 引擎 | `build-apple-auth-store.yml` → `uke-apple-auth-store`（推荐用 `UniXNU Updater` 安装） |
| `turnip-vulkan` | optional | TurnipDarwinWSI / Vulkan ICD | 外部仓库 `TongHuaQWQ/TurnipDarwinWSI` |
| `gunyah-extra` | optional | `uke-docker` / `gunyah-vfkit` / `gunyah-gui` / `gunyah-vkd` | 源码暂不在本仓库 |
| `sep-enroll` | optional | `uke-sep-enroll` | 源码暂不在本仓库 |

## 旋转（rotation）

```sh
sudo bash tools/rotationsync/install.sh
/usr/local/bin/uke-rotationsync --status
```

`install.sh` 会用 `--pagesize 16384` 签名、安装 `/Library/LaunchDaemons/com.uke.rotationsync.plist`
并 kickstart。

## 灵动岛（dynamic-island）

```sh
install -d /private/var/ngpu/npu/bin
clang -O2 -Wall -Wextra tools/dynamic-island/uke_island_setup.c \
  -o /private/var/ngpu/npu/bin/uke-island-setup
codesign --force --sign - --timestamp=none --pagesize 16384 \
  /private/var/ngpu/npu/bin/uke-island-setup
clang -O2 -Wall -Wextra -arch arm64 tools/dynamic-island/uke_bind_mount.c \
  -o /private/var/ngpu/npu/bin/uke-bind-mount
codesign --force --sign - --timestamp=none \
  --entitlements tools/dynamic-island/uke-bind-mount.entitlements \
  /private/var/ngpu/npu/bin/uke-bind-mount
sudo install -m 644 -o root -g wheel tools/dynamic-island/org.unixnu.dynamic-island.plist \
  /Library/LaunchDaemons/org.unixnu.dynamic-island.plist
sudo launchctl bootout system/org.unixnu.dynamic-island 2>/dev/null || true
sudo launchctl bootstrap system /Library/LaunchDaemons/org.unixnu.dynamic-island.plist
sudo /private/var/ngpu/npu/bin/uke-island-setup
```

要求：内核含 bindfs 支持（见 `patches/xnu/series` 中的
`uke-macos27-userland.patch`）、精确的 26C5035r `MenuBarAgent`（15,876,048 B）。
详见 `tools/dynamic-island/README.md`。关闭方式：`touch /private/var/db/uke-dynamic-island-disabled`
后 `killall -9 MenuBarAgent`。

> **TrustCache 注意**：`uke-bind-mount` 带 `com.apple.private.bindfs-allow`
> 私有 entitlement，**新编译的二进制如果 CDHash 不在内核 trustcache 中会被
> AMFI 直接 `Killed: 9`**（已在真机验证：现有 r24 trustcache 内的二进制可
> 成功 mount，新编译的会被杀）。`uke-island-setup` 无私有 entitlement，可在
> 本机编译（已真机编译通过）。若需要新编译 `uke-bind-mount`，必须先把其
> CDHash 登记进 `/Library/Application Support/UniXNUUpdater/trust-registry.json`
> 并重包 `vendor_boot` 的 trustcache；已登记在 r24 trustcache 的已知
> CDHash 为 `181683a7fbc26a77e24c1034a867243a8915e032`。

## NPU / ANE（npu-ane）

```sh
sh tools/npu/fetch-x1e-sources.sh /private/var/ngpu/npu-src
# 按 tools/npu/README.md 构建 libcdsprpc.dylib / x1e-npud / x1e-aned /
# x1e-ane-stat / x1e-npu-bench / libX1EAneBridge.dylib / libx1e_npu_skel.so
```

注意：该套件还依赖 SM7675 CDSP/`X1ECdsp`/`ANEDriver` 内核支持，**目前不在公共
设备仓内**；公共构建上它会被体检标为 `MISSING`，等内核驱动上游后再补齐。
另需 `proprietary-files.txt` 中的 `fastrpc_shell_unsigned_3`（绝不入库）。
`x1e-aned` 还带 `com.apple.ane.iokit-user-access` 私有 entitlement，同样需要
其 CDHash 在 trustcache 中。

## AppleAuthStore

推荐在 `UniXNU Updater.app` 中一键安装/更新：先触发 `build-apple-auth-store.yml`
（`platform=macos`, `pagesize=16384`），等构建成功后再次「检查更新」并安装三件套。
安装器会自动补齐 FairPlay 引擎、`auth_native_mode.txt=fast`、`cdpd_guard.txt=0`
与 `/System/Volumes/Data/Library/Apple` 实目录修复，不需要手工步骤。

## 新增用户态组件时

1. 把源码/构建脚本放到 `tools/<name>/`（或 external 仓库）；
2. 在 `userland-components.json` 增加条目（`files`、`services`、`tier`、`repair`、`verify`）；
3. 若 `UniXNU Updater` 也要能安装该路径，同步把目标路径加入
   `work/push/UniXNU-Updater/src/UniXNUUpdater.m` 的精确白名单 `isAllowedUserlandInstallPath`；
4. 通过签名的 `ota-changelog.json` `userland_updates`（`.sig` 重新生成）下发更新；
5. 真机跑一遍 `--strict` 体检，把结果写进交接记录。

## OTA 推送（`ota-changelog.json` + `userland_updates`）

仓库内置一条用户态 OTA 发布流水线 `.github/workflows/publish-userland.yml`：

1. 打并推送 tag `userland-v*`（例如 `userland-v1`）；
2. `macos-26` runner 上编译 `uke-rotationsync` / `uke-sep-tool` / `uke-vmm` /
   `uke-linux` / `uke-island-setup` / `uke-bind-mount`（带
   `com.apple.private.bindfs-allow` entitlement），并在 tag 上创建 GitHub Release，
   上传这些二进制与 plist；
3. `scripts/publish-userland-ota.py` 为每个文件计算 SHA-256 并用 `OTA_SIGNING_KEY`
   做 Ed25519 签名，写入 `ota-changelog.json` 的 `userland_updates`，随后重签
   `ota-changelog.json.sig` 并由 CI 提交回 `main`。

客户端行为（`UniXNU Updater`）：

- v0.4.2+ 的 GitHub 通道读取 `ota-changelog.json`（验签）→「其他可用更新」出现
  旋转 / SEP / Gunyah / 灵动岛条目；
- 每个文件按 `sha256` 校验并在 `file` 安装白名单内安装；`ed25519_sig` 也会校验；
- `uke-bind-mount` 项带 `"trustcache": true`：**需要 Updater v0.4.6+**，安装后会把
  它的 CDHash 合并进 `/Library/Application Support/UniXNUUpdater/trust-registry.json`
  并复用 vendor_boot 重包流程重建 trustcache、写入备用槽并切槽（需要重启）；
  v0.4.5 及更早只会安装文件而不会更新 trustcache，灵动岛会在 AMFI 侧失败。
- 首次通过 OTA 安装带 LaunchDaemon 的组件（旋转/SEP）时，服务需要重启后才被 launchd
  加载；后续更新会自动 kickstart。
- NPU/ANE 不在本条 OTA 中（内核驱动尚未进入公共仓）。

> 重新发布：换一个 tag（如 `userland-v2`）再推；工作流会覆盖 Release 资产并更新
> `ota-changelog.json`。若 `OTA_SIGNING_KEY` 未配置，工作流会直接失败，避免写出
> 无签名的 OTA 清单。
