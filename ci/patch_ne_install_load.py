#!/usr/bin/env python3
"""修复 iOS 15.5 上 startVPNTunnel() 抛 NEVPNErrorDomain Code=1（configurationInvalid）。

设备日志实证：
    EasyTier <ERROR>: connect() start vpn tunnel failed: Error Domain=NEVPNErrorDomain Code=1
    （同一时刻 nesessionmanager/neagent 无任何扩展启动记录，说明隧道根本没被拉起）

苹果对 configurationInvalid 的说明之一：配置在“从 Network Extension 偏好设置成功加载”
之前就被使用。上一版为绕开并发崩溃删掉了 install 之后的 load()，于是拿着刚保存、
未加载的 manager 去启动，iOS 15 直接拒绝。新系统对这个顺序更宽容，所以上游没暴露。

修复：install 的保存回调里补一次 loadFromPreferences，再把“已加载”的 manager 交给
调用方去 startVPNTunnel；同时补上 providerConfiguration（iOS 15 的配置校验更严）。
全程仍是回调链，不产生挂起点，不会回到之前的崩溃。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "easytier-ios"
TARGET = SRC / "EasyTier/Utils/NetworkExtensionManager.swift"

START = """    static func install(
        for version: EasyTierCoreVersion,
        completion: @escaping (Result<NETunnelProviderManager, any Error>) -> Void
    ) {"""

END = """    static func install(for version: EasyTierCoreVersion = .current()) async throws -> NETunnelProviderManager {"""

NEW = """    static func install(
        for version: EasyTierCoreVersion,
        completion: @escaping (Result<NETunnelProviderManager, any Error>) -> Void
    ) {
        Self.logger.info("install(\\(version.rawValue))")
        let manager = NETunnelProviderManager()
        manager.localizedDescription = version.localizedProfileDescription
        let tunnelProtocol = NETunnelProviderProtocol()
        tunnelProtocol.providerBundleIdentifier = version.providerBundleIdentifier
        tunnelProtocol.serverAddress = "localhost"
        // iOS 15 的配置校验要求 providerConfiguration 非空
        tunnelProtocol.providerConfiguration = ["configSource": "app-group"]
        manager.protocolConfiguration = tunnelProtocol
        manager.isEnabled = true
        manager.saveToPreferences { error in
            if let error {
                Self.logger.error("install() save failed: \\(String(describing: error), privacy: .public)")
                completion(.failure(error))
                return
            }
            // 关键：startVPNTunnel() 之前必须先从偏好设置加载，
            // 否则 iOS 15.5 抛 NEVPNErrorDomain Code=1（configurationInvalid）
            manager.loadFromPreferences { loadError in
                if let loadError {
                    Self.logger.error("install() load failed: \\(String(describing: loadError), privacy: .public)")
                    completion(.failure(loadError))
                } else {
                    Self.logger.info("install() loaded, ready to start")
                    completion(.success(manager))
                }
            }
        }
    }

"""

if not TARGET.exists():
    print(f"[FAIL] 找不到 {TARGET}")
    sys.exit(1)

body = TARGET.read_text(encoding="utf-8")

i_start = body.find(START)
if i_start < 0:
    print("[FAIL] 找不到回调版 install() 起始位置")
    sys.exit(1)
i_end = body.find(END, i_start)
if i_end < 0:
    print("[FAIL] 找不到 async 版 install() 位置（结束标记）")
    sys.exit(1)

current_block = body[i_start:i_end]
if "loadFromPreferences" in current_block:
    print("[skip]    install() 已包含 loadFromPreferences")
else:
    body = body[:i_start] + NEW + body[i_end:]
    TARGET.write_text(body, encoding="utf-8")
    print("[patched] install() 补上 loadFromPreferences + providerConfiguration")

print("\n连接顺序补丁就绪。")
