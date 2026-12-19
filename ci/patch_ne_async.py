#!/usr/bin/env python3
"""绕开 iOS 15.5 上的 Swift 并发运行时缺陷：连接时闪退。

崩溃栈（两条 .ips 完全一致）：
    -[NEVPNManager saveToPreferencesWithCompletionHandler:]_block_invoke_2
    -> swift_task_enqueueImpl(swift::Job*, swift::ExecutorRef)
    -> swift_getObjectType -> objc_opt_class  -> SIGSEGV

即：saveToPreferences 的回调在主队列投递后，恢复挂起任务时用了新编译器生成的派发
ABI，而 iOS 15.5 自带的 libswift_Concurrency 处理不了这个 ExecutorRef，直接段错误。

处理方式：
1. connect() 改成纯回调链（用 EasyTierShared 里已有的回调版 connectWithManager），
   安装配置阶段也不再 await saveToPreferences —— 整条链路不产生挂起点。
2. 其余仍在 await NETunnelProviderManager 的地方，改用显式 continuation 包装，
   并把 resume 放到后台队列，避开主队列投递后的恢复路径。

脚本幂等，重复执行会跳过。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "easytier-ios"
TARGET = SRC / "EasyTier/Utils/NetworkExtensionManager.swift"

errors = []


def patch(rel, old, new):
    path = SRC / rel
    if not path.exists():
        errors.append(f"{rel}: 文件不存在")
        return
    text = path.read_text(encoding="utf-8")
    if new in text:
        print(f"[skip]    {rel}（已应用）")
        return
    if old in text:
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"[patched] {rel}")
        return
    errors.append(f"{rel}: 定位失败")
    print(f"[FAIL]    {rel}: 找不到待替换片段")


REL = "EasyTier/Utils/NetworkExtensionManager.swift"

# ---- 1. 回调版 install（不挂起） ----
patch(
    REL,
    """    static func install(for version: EasyTierCoreVersion = .current()) async throws -> NETunnelProviderManager {""",
    """    static func install(
        for version: EasyTierCoreVersion,
        completion: @escaping (Result<NETunnelProviderManager, any Error>) -> Void
    ) {
        Self.logger.info("install(\\(version.rawValue))")
        let manager = NETunnelProviderManager()
        manager.localizedDescription = version.localizedProfileDescription
        let tunnelProtocol = NETunnelProviderProtocol()
        tunnelProtocol.providerBundleIdentifier = version.providerBundleIdentifier
        tunnelProtocol.serverAddress = "localhost"
        manager.protocolConfiguration = tunnelProtocol
        manager.isEnabled = true
        manager.saveToPreferences { error in
            if let error {
                Self.logger.error("install() failed: \\(String(describing: error), privacy: .public)")
                completion(.failure(error))
            } else {
                completion(.success(manager))
            }
        }
    }

    static func install(for version: EasyTierCoreVersion = .current()) async throws -> NETunnelProviderManager {""",
)

# ---- 2. connect()：安装 + 启动改成回调链 ----
patch(
    REL,
    """        if status == .invalid {
            _ = try await NetworkExtensionManager.install(for: coreVersion)
            try await load()
        }
        guard let manager else {
            Self.logger.error("connect() failed: manager is nil")
            return
        }

        do {
            try await connectWithManager(manager, logger: Self.logger)
        } catch {
            Self.logger.error("connect() start vpn tunnel failed: \\(String(describing: error))")
            throw error
        }
        Self.logger.info("connect() started")
        // Immediately sync widget state after initiating connection
        syncWidgetState()
    }""",
    """        if status == .invalid {
            // 不能在这里 await：iOS 15.5 的并发运行时会在 saveToPreferences 回调恢复时崩溃，
            // 改成回调链，安装完成后直接启动隧道。
            let version = coreVersion
            NetworkExtensionManager.install(for: version) { result in
                switch result {
                case .failure(let error):
                    Self.logger.error("connect() install failed: \\(String(describing: error), privacy: .public)")
                case .success(let installed):
                    self.setManager(manager: installed)
                    self.startTunnel(on: installed)
                }
            }
            return
        }
        guard let manager else {
            Self.logger.error("connect() failed: manager is nil")
            return
        }
        startTunnel(on: manager)
    }

    private func startTunnel(on manager: NETunnelProviderManager) {
        connectWithManager(manager, logger: Self.logger) { error in
            if let error {
                Self.logger.error("connect() start vpn tunnel failed: \\(String(describing: error), privacy: .public)")
                return
            }
            Self.logger.info("connect() started")
            // Immediately sync widget state after initiating connection
            self.syncWidgetState()
        }
    }""",
)

# ---- 3. 其它 save / remove 也改走安全包装 ----
patch(
    REL,
    """            try await manager.saveToPreferences()
            return manager""",
    """            try await manager.etSave()
            return manager""",
)

patch(
    REL,
    """        try? await manager.saveToPreferences()""",
    """        try? await manager.etSave()""",
)

patch(
    REL,
    """        manager.isOnDemandEnabled = enabled
        try await manager.saveToPreferences()
        isAlwaysOnEnabled = enabled""",
    """        manager.isOnDemandEnabled = enabled
        try await manager.etSave()
        isAlwaysOnEnabled = enabled""",
)

patch(
    REL,
    """                try await m.saveToPreferences()""",
    """                try await m.etSave()""",
)

patch(
    REL,
    """                try? await m.removeFromPreferences()""",
    """                try? await m.etRemove()""",
)

# ---- 4. 追加安全包装实现 ----
WRAPPER = """

// MARK: - iOS 15.5 并发运行时安全包装
//
// iOS 15.5 自带的 libswift_Concurrency 无法处理新编译器为「从 ObjC 回调恢复任务」
// 生成的派发路径（swift_task_enqueueImpl + ExecutorRef），会直接 SIGSEGV。
// 这里用显式 continuation，并把 resume 放到后台队列，避开主队列投递后的恢复路径。
extension NETunnelProviderManager {
    func etSave() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, any Error>) in
            self.saveToPreferences { error in
                DispatchQueue.global(qos: .userInitiated).async {
                    if let error {
                        continuation.resume(throwing: error)
                    } else {
                        continuation.resume()
                    }
                }
            }
        }
    }

    func etRemove() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, any Error>) in
            self.removeFromPreferences { error in
                DispatchQueue.global(qos: .userInitiated).async {
                    if let error {
                        continuation.resume(throwing: error)
                    } else {
                        continuation.resume()
                    }
                }
            }
        }
    }
}
"""

if TARGET.exists():
    body = TARGET.read_text(encoding="utf-8")
    marker = "MARK: - iOS 15.5 并发运行时安全包装"
    if marker in body:
        print("[skip]    NetworkExtensionManager.swift（包装器已存在）")
    else:
        TARGET.write_text(body.rstrip("\n") + "\n" + WRAPPER, encoding="utf-8")
        print("[patched] NetworkExtensionManager.swift（追加安全包装）")
else:
    errors.append(f"{REL}: 文件不存在")

if errors:
    print("\n补丁失败：")
    for e in errors:
        print(" -", e)
    sys.exit(1)

print("\n连接链路补丁就绪。")
