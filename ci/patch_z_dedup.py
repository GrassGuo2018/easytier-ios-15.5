#!/usr/bin/env python3
"""删除重复的 install(for:completion:) 定义（补丁链最后一道闸）。

背景：CI 会把打过补丁的源码写回仓库（workflow 里 git commit "[skip ci]"），于是下一次构建
是在“已打补丁”的树上再跑一遍 patch_*.py。任何一个补丁脚本的幂等判据失效，就会重复插入
代码块，表现为重复声明（例如 invalid redeclaration of 'install(for:completion:)'）。

本脚本排在所有 patch_*.py 之后，把重复的回调版 install() 收敛成一份：优先保留带
loadFromPreferences 的那份。无重复时不动文件（幂等）。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "easytier-ios/EasyTier/Utils/NetworkExtensionManager.swift"

MARKER = "\n    static func install("
CB_HEAD = "\n        for version: EasyTierCoreVersion,\n        completion: @escaping (Result<NETunnelProviderManager, any Error>) -> Void"

if not TARGET.exists():
    print(f"[FAIL] 找不到 {TARGET}")
    sys.exit(1)

body = TARGET.read_text(encoding="utf-8")
segments = body.split(MARKER)

callbacks = [i for i, seg in enumerate(segments) if seg.startswith(CB_HEAD)]
print(f"[info]    回调版 install() 共 {len(callbacks)} 处")

if len(callbacks) <= 1:
    print("[skip]    无重复定义，保持原样")
    sys.exit(0)

keep = next((i for i in callbacks if "loadFromPreferences" in segments[i]), callbacks[0])
kept = [seg for i, seg in enumerate(segments) if i == 0 or i not in callbacks or i == keep]
TARGET.write_text(MARKER.join(kept), encoding="utf-8")
print(f"[patched] 已删除 {len(callbacks) - 1} 处重复的回调版 install()")
