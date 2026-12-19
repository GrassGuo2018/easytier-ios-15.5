#!/usr/bin/env python3
"""修复 iOS 15.5（免签 / TrollStore 安装）上扩展读不到配置的问题。

设备日志实证（build 11，2026-12-19 23:04:37）：
    EasyTierNetworkExtension <ERROR>: startTunnel() options is nil
    EasyTierNetworkExtension <INFO>: [Extension cn.easytier.tunnel]: Started with error "options is nil"

说明配置校验已通过（build 11 补的 loadFromPreferences 生效，扩展真的被拉起了），
但扩展从 App Group 的 UserDefaults(suiteName: "group.cn.easytier") 里读不到 "VPNConfig"。
免签 / ad-hoc 签名安装时 App Group 共享容器不一定被创建，App 侧 saveOptions()
会静默写进一个不共享的域，扩展侧读到的就是 nil（App 侧却读得到，所以看起来一切正常）。

修复：不再依赖 App Group 传配置，改用系统自带通道——
App 把配置 JSON 塞进 NETunnelProviderProtocol.providerConfiguration，
随 NE 偏好设置一起保存，由系统下发给扩展；扩展优先从这里读，App Group 仅作兜底。
另在 App 进程内缓存一份 JSON，防止 App Group 完全不可用时注入失败。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "easytier-ios"
APP = SRC / "EasyTier/Utils/NetworkExtensionManager.swift"
EXT = SRC / "EasyTierNetworkExtension/PacketTunnelProvider.swift"

# ---------- 1. App 侧：内存里带一份配置 JSON ----------

APP_CACHE_OLD = '''    private static let logger = Logger(subsystem: APP_BUNDLE_ID, category: "NEManager")'''

APP_CACHE_NEW = '''    private static let logger = Logger(subsystem: APP_BUNDLE_ID, category: "NEManager")
    /// 免签安装下 App Group 共享容器可能不可用，这里另存一份当前配置，供 startTunnel() 注入。
    private static var cachedConfigJSON: String?'''

APP_SAVE_OLD = '''            logger.debug("save options: \(String(data: configData, encoding: .utf8) ?? "nil")  ")
            defaults?.set(configData, forKey: "VPNConfig")'''

APP_SAVE_OLD = '''            logger.debug("save options: \(String(data: configData, encoding: .utf8) ?? "nil")")
            defaults?.set(configData, forKey: "VPNConfig")'''

APP_SAVE_NEW = '''            logger.debug("save options: \(String(data: configData, encoding: .utf8) ?? "nil")")
            NetworkExtensionManager.cachedConfigJSON = String(data: configData, encoding: .utf8)
            defaults?.set(configData, forKey: "VPNConfig")'''

# ---------- 2. App 侧：启动隧道前把配置注入 providerConfiguration ----------

APP_OLD = '''    private func startTunnel(on manager: NETunnelProviderManager) {
        connectWithManager(manager, logger: Self.logger) { error in'''

APP_NEW = '''    private func startTunnel(on manager: NETunnelProviderManager) {
        // 免签安装下 App Group 共享容器可能不可用，改用系统通道：
        // 配置随 NE 偏好设置的 providerConfiguration 下发给扩展。
        var etOptionsJSON: String?
        if let configData = UserDefaults(suiteName: APP_GROUP_ID)?.data(forKey: "VPNConfig") {
            etOptionsJSON = String(data: configData, encoding: .utf8)
        }
        if etOptionsJSON == nil {
            etOptionsJSON = NetworkExtensionManager.cachedConfigJSON
        }
        if let proto = manager.protocolConfiguration as? NETunnelProviderProtocol,
           let configJSON = etOptionsJSON {
            var providerConfig = proto.providerConfiguration ?? [:]
            providerConfig["options"] = configJSON
            proto.providerConfiguration = providerConfig
            manager.protocolConfiguration = proto
            Self.logger.info("startTunnel(): options injected \(configJSON.count, privacy: .public) bytes")
        } else {
            Self.logger.error("startTunnel(): options injection failed, will rely on app group")
        }
        connectWithManager(manager, logger: Self.logger) { error in'''

# ---------- 3. 扩展侧：优先读 providerConfiguration ----------

EXT_OLD = '''            let defaults = UserDefaults(suiteName: APP_GROUP_ID)
            guard let configData = defaults?.data(forKey: "VPNConfig"),
                  let options = try? JSONDecoder().decode(EasyTierOptions.self, from: configData) else {'''

EXT_NEW = '''            var etConfigData: Data?
            var etConfigSource = "none"
            if let protoConfig = (self.protocolConfiguration as? NETunnelProviderProtocol)?.providerConfiguration,
               let optionsJSON = protoConfig["options"] as? String {
                etConfigData = Data(optionsJSON.utf8)
                etConfigSource = "providerConfiguration"
            } else if let groupData = UserDefaults(suiteName: APP_GROUP_ID)?.data(forKey: "VPNConfig") {
                etConfigData = groupData
                etConfigSource = "appGroup"
            }
            logger.warning("startTunnel(): config source = \(etConfigSource, privacy: .public)")
            guard let configData = etConfigData,
                  let options = try? JSONDecoder().decode(EasyTierOptions.self, from: configData) else {'''


def patch(path: pathlib.Path, old: str, new: str, marker: str, label: str) -> None:
    if not path.exists():
        print(f"[FAIL] 找不到 {path}")
        sys.exit(1)
    body = path.read_text(encoding="utf-8")
    if marker in body:
        print(f"[skip]    {label}（已是补丁后状态）")
        return
    if old not in body:
        print(f"[FAIL] 锚点未命中：{label}")
        sys.exit(1)
    path.write_text(body.replace(old, new, 1), encoding="utf-8")
    print(f"[patched] {label}")


patch(APP, APP_CACHE_OLD, APP_CACHE_NEW, "cachedConfigJSON", "App 侧缓存配置 JSON")
patch(APP, APP_SAVE_OLD, APP_SAVE_NEW, "NetworkExtensionManager.cachedConfigJSON = String", "App 侧 saveOptions() 写入缓存")
patch(APP, APP_OLD, APP_NEW, "options injected", "App 侧 startTunnel() 注入 providerConfiguration")
patch(EXT, EXT_OLD, EXT_NEW, "etConfigSource", "扩展侧 startTunnel() 优先读 providerConfiguration")

print("\n配置下发补丁就绪。")
