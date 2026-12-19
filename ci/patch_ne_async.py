#!/usr/bin/env python3
"""（已退役）iOS 15.5 并发安全改造已固化进仓库源码，本脚本只做校验。

历史问题：iOS 15.5 上 saveToPreferences 的回调恢复任务会让 libswift_Concurrency 崩
（EXC_BAD_ACCESS / possible pointer authentication failure）。修法是把 connect() 改成纯回调链，
并给 saveToPreferences / removeFromPreferences 加 etSave() / etRemove() 包装。

这些改造在 build 10–11 已写入源码，而 workflow 会把打过补丁的源码提交回 main，因此
本脚本若继续“插入回调版 install()”，每次构建都会再多插一份，导致
`error: invalid redeclaration of 'install(for:completion:)'`（build 12 实测）。

所以这里退役为校验器：若源码里的回调链不在了，直接报错，避免惄惄退回到会闪退的版本。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "easytier-ios/EasyTier/Utils/NetworkExtensionManager.swift"

if not TARGET.exists():
    print(f"[FAIL] 找不到 {TARGET}")
    sys.exit(1)

body = TARGET.read_text(encoding="utf-8")
checks = {
    "回调版 install(for:completion:)": "completion: @escaping (Result<NETunnelProviderManager, any Error>) -> Void",
    "connect() 回调链": "connect() install failed",
    "etSave 包装": "func etSave(",
    "etRemove 包装": "func etRemove(",
}

missing = [name for name, marker in checks.items() if marker not in body]
if missing:
    print("[FAIL] 并发安全改造缺失：" + "、".join(missing))
    sys.exit(1)

print("[skip]    并发安全改造已在源码中（本脚本仅做校验，不再重复插入代码）")
