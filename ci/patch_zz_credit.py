#!/usr/bin/env python3
"""在「设置 → 关于」里加一行移植署名：iOS 15.5 移植版 by GrassGuo。

官方 EasyTier-iOS 并不支持 iOS 15.5，这个包是为 iOS 15.5（TrollStore 免签）单独移植的，
署一行便于和官方版本区分。放在「App」与「版本」之间，随其它信息一起展示。
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
TARGET = ROOT / "easytier-ios/EasyTier/Views/SettingsView.swift"

OLD = '''                CompatLabeledContent("app") {
                    Text("EasyTier")
                }
                CompatLabeledContent("version") {'''

NEW = '''                CompatLabeledContent("app") {
                    Text("EasyTier")
                }
                HStack {
                    Text(verbatim: "iOS 15.5 移植版")
                    Spacer()
                    Text(verbatim: "by GrassGuo")
                        .foregroundColor(.secondary)
                }
                CompatLabeledContent("version") {'''

MARKER = "by GrassGuo"

if not TARGET.exists():
    print(f"[FAIL] 找不到 {TARGET}")
    sys.exit(1)

body = TARGET.read_text(encoding="utf-8")
if MARKER in body:
    print("[skip]    署名已存在")
    sys.exit(0)
if OLD not in body:
    print("[FAIL] 锚点未命中：SettingsView 的「关于」区块")
    sys.exit(1)

TARGET.write_text(body.replace(OLD, NEW, 1), encoding="utf-8")
print("[patched] 设置页「关于」加入移植署名")
