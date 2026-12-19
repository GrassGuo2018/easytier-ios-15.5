# EasyTier iOS 15.5 移植与排错笔记

目标：iPhone 13 Pro（iPhone14,2），iOS 15.5（19F77），TrollStore 安装未签名 IPA。

## 1. 为什么必须云端构建

本机只装了 Command Line Tools，没有 `xcodebuild`、没有 iOS SDK，本地无法编译。因此全部构建放在 GitHub Actions 的 `macos-15` runner（Xcode 26.x）上，产物为未签名 IPA + ad-hoc 赋权。

- 工作流：`.github/workflows/build-ipa.yml`，push 到 `main` 且命中 `ci/**`、`easytier-ios/**`、`.github/workflows/**` 时触发
- 固定下载：`releases/download/build-latest/EasyTier-iOS15.5-unsigned.ipa`
- 单次构建约 18–20 分钟；raw.githubusercontent.com 有 5–10 分钟 CDN 滞后

构建要点（`ci/build.sh`）：`xcodebuild archive` + `CODE_SIGNING_ALLOWED=NO`，归档后对 App 与三个 appex 分别注入 entitlements，再 `codesign --force --sign -` 自签，最后打包成 Payload 结构。

## 2. 补丁链（按文件名顺序执行）

`for p in ci/patch_*.py; do python3 "$p"; done`，**新增补丁只要放进 `ci/` 即自动生效**。

| 脚本 | 作用 |
|---|---|
| `patch_ios15.py` | 13 处 Xcode 26 SDK 新 API 降级（`contentMargins(for:edges:)`、`TextField(axis:)`、`NavigationLink(_:value:)`、`Task.sleep(for:)` 等） |
| `patch_l10n.py` | 中文本地化：给 `CompatLabeledContent` 的 StringProtocol 重载加 `@_disfavoredOverload` |
| `patch_ne_async.py` | **已退役为校验器**，并发安全改造已固化进源码 |
| `patch_ne_install_load.py` | `install()` 保存后补 `loadFromPreferences` |
| `patch_ne_opts.py` | 配置改走 `providerConfiguration` 下发 |
| `patch_z_dedup.py` | 兜底闸门：收敛重复的 `install(for:completion:)` |

**重要机制**：workflow 会把打过补丁的源码 `git commit` 回 `main`（带 `[skip ci]`）。所以下一次构建是在**已打补丁的树**上再跑一遍补丁脚本，每个补丁的幂等判据必须针对「自己的输出」成立，否则会重复插入代码块，表现为 `invalid redeclaration`。

## 3. 三层问题与对应修法

### 3.1 点「连接」立即闪退

崩溃栈：`saveToPreferences` 回调 → `swift_task_enqueueImpl` → `swift_getObjectType`（EXC_BAD_ACCESS，possible pointer authentication failure）。原因：iOS 15.5 的 `libswift_Concurrency` 处理不了新编译器为「从 ObjC 回调恢复任务」生成的派发路径。`SWIFT_APPROACHABLE_CONCURRENCY=NO` 等编译设置实测无效。

解法：`connect()` 改纯回调链，并给 `saveToPreferences`/`removeFromPreferences` 加显式 continuation 包装，resume 挪到全局队列。

### 3.2 不闪退，但隧道一闪即断，扩展不启动

日志实证：`connect() start vpn tunnel failed: Error Domain=NEVPNErrorDomain Code=1`（`configurationInvalid`），同一时刻 `nesessionmanager`/`neagent` 无任何扩展启动记录。

解法：`install()` 的保存回调里补 `loadFromPreferences`，把「已加载」的 manager 交给调用方再启动。

### 3.3 扩展启动了，仍然闪断（最终卡点）

日志实证：`startTunnel() options is nil`。配置原本通过 App Group `group.cn.easytier` 的 `UserDefaults` 里 `VPNConfig` 传递，**免签/ad-hoc 安装下共享容器不一定被创建**，App 侧写入看似成功，扩展读到 nil。这也解释了 App 内「日志」页空白、provider 报错不弹窗。

解法：App 把配置 JSON 塞进 `NETunnelProviderProtocol.providerConfiguration`（另在内存缓存一份），扩展优先从这里读，App Group 仅作兜底，并打印 `config source = …`。

## 4. 出包前验证清单

```bash
unzip -q xxx.ipa -d x
plutil -extract CFBundleVersion raw x/Payload/EasyTier.app/Info.plist        # 应等于 run number
plutil -extract MinimumOSVersion raw x/Payload/EasyTier.app/Info.plist       # 15.5
codesign --verify --deep x/Payload/EasyTier.app                              # 无输出即通过
codesign -d --entitlements :- x/Payload/EasyTier.app | grep packet-tunnel-provider
lipo -info x/Payload/EasyTier.app/EasyTier                                   # arm64
strings -a x/Payload/EasyTier.app/EasyTier | grep "options injected"
strings -a x/Payload/EasyTier.app/PlugIns/EasyTierNetworkExtension.appex/EasyTierNetworkExtension | grep "config source ="
```

功能验证：关掉 WiFi 用蜂窝连接，访问代理网段内的设备（如 `http://10.0.0.1`）。能打开说明配置下发 + 隧道建立 + 路由代理全通。

## 5. 无 Xcode 时抓设备日志

`log collect --device` 需 root，不可行；无需 Homebrew 的方案：

```bash
python3 -m venv /tmp/pmd4
/tmp/pmd4/bin/pip install --only-binary=:all: --no-cache-dir pymobiledevice3
nohup /tmp/pmd4/bin/pymobiledevice3 syslog live --out /tmp/iplog_all.txt > /tmp/syslog_stdout.txt 2>&1 &
```

设备重启、TrollStore 覆盖安装、USB 重连都会让这条流静默中断——**每次测试前先确认文件尾部时间戳是新的**，否则会误判成「没有日志」。噪音约 1MB/6s，抓完 `pkill -f "pymobiledevice3 syslog live"`。

## 6. 已知限制

- App 内「日志」页保持空白，provider 错误弹窗失效（仍写在不可用的共享容器）
- 改配置后不生效时，删掉 VPN 描述重建最干净
- 产物无签名，仅适用于可 TrollStore 的设备

## 7. 客户端配置要点

- `ipv4` 用同网段内唯一地址；`dhcp = false`
- 手机侧删掉 `listeners`、`instance_id`、`rpc_portal`、`proxy_network`
- 路由器侧需要 `proxy_network` 才会把内网网段暴露给客户端
- 建议保留多 peer 兼顾稳定与速度，`mtu = 1380` 更稳
