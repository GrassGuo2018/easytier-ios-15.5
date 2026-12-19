#!/usr/bin/env python3
"""修复 EasyTier iOS 简体中文界面上残留的英文 / 原始 key。

问题一（主因）：EasyTier/Utils/PlatformCompat.swift 里 CompatLabeledContent 的
`init<S: StringProtocol>` 重载没有标 @_disfavoredOverload，字符串字面量因此优先命中
String 重载，标签走 `Text(String)`（按原文渲染，不查本地化表），全工程 84 处
「标签: 取值」行都显示成 status_refresh_rate 这类 key。加上属性后字面量回到
LocalizedStringKey 重载。

问题二：状态详情页若干取值是硬编码英文（Client / Server / None / Yes / No /
event.Unknown、功能标记名），需要走 String(localized:) 并补齐词条。

脚本幂等，重复执行会跳过。
"""

import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "easytier-ios"

errors = []


def patch(rel, old, new):
    path = SRC / rel
    if not path.exists():
        errors.append(f"{rel}: 文件不存在")
        return
    text = path.read_text(encoding="utf-8")
    if old in text:
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"[patched] {rel}")
        return
    if new in text:
        print(f"[skip]    {rel}（已应用）")
        return
    errors.append(f"{rel}: 定位失败")
    print(f"[FAIL]    {rel}: 找不到待替换片段")


# ---- 问题一：让字符串字面量重新走本地化重载 ----
patch(
    "EasyTier/Utils/PlatformCompat.swift",
    """extension CompatLabeledContent where Label == Text {
    init(_ titleKey: LocalizedStringKey, @ViewBuilder content: () -> Content) {
        self.init(content: content) { Text(titleKey) }
    }

    init<S: StringProtocol>(_ title: S, @ViewBuilder content: () -> Content) {
        self.init(content: content) { Text(title) }
    }

    init(_ titleKey: LocalizedStringKey, value: String) where Content == Text {
        self.label = Text(titleKey)
        self.content = Text(value)
    }

    init<S: StringProtocol>(_ title: S, value: String) where Content == Text {
        self.label = Text(title)
        self.content = Text(value)
    }
}""",
    """extension CompatLabeledContent where Label == Text {
    init(_ titleKey: LocalizedStringKey, @ViewBuilder content: () -> Content) {
        self.init(content: content) { Text(titleKey) }
    }

    @_disfavoredOverload
    init<S: StringProtocol>(_ title: S, @ViewBuilder content: () -> Content) {
        self.init(content: content) { Text(title) }
    }

    init(_ titleKey: LocalizedStringKey, value: String) where Content == Text {
        self.label = Text(titleKey)
        self.content = Text(value)
    }

    @_disfavoredOverload
    init<S: StringProtocol>(_ title: S, value: String) where Content == Text {
        self.label = Text(title)
        self.content = Text(value)
    }
}""",
)

# ---- 问题二：状态详情页的硬编码英文取值 ----
patch(
    "EasyTier/Components/StatusSheet.swift",
    """    private func triState(_ value: Bool?) -> String {
        guard let value else { return "event.Unknown" }
        return value ? "Yes" : "No"
    }""",
    """    private func triState(_ value: Bool?) -> String {
        guard let value else { return String(localized: "unknown") }
        return value ? String(localized: "yes") : String(localized: "no")
    }""",
)

patch(
    "EasyTier/Components/StatusSheet.swift",
    'CompatLabeledContent("role", value: conn.isClient ? "Client" : "Server")',
    'CompatLabeledContent("role", value: conn.isClient ? String(localized: "client") : String(localized: "server"))',
)

patch(
    "EasyTier/Components/StatusSheet.swift",
    'CompatLabeledContent("features", value: conn.features.isEmpty ? "None" : conn.features.joined(separator: ", "))',
    'CompatLabeledContent("features", value: conn.features.isEmpty ? String(localized: "none") : conn.features.joined(separator: ", "))',
)

patch(
    "EasyTier/Components/StatusSheet.swift",
    """        if flags.isPublicServer { enabled.append("is_public_server") }
        if flags.avoidRelayData { enabled.append("avoid_relay_data") }
        if flags.kcpInput { enabled.append("kcp_input") }
        if flags.noRelayKcp { enabled.append("no_relay_kcp") }
        if flags.supportConnListSync { enabled.append("support_conn_list_sync") }
        return enabled.isEmpty ? "None" : enabled.joined(separator: ", ")""",
    """        if flags.isPublicServer { enabled.append(String(localized: "flag.is_public_server")) }
        if flags.avoidRelayData { enabled.append(String(localized: "flag.avoid_relay_data")) }
        if flags.kcpInput { enabled.append(String(localized: "flag.kcp_input")) }
        if flags.noRelayKcp { enabled.append(String(localized: "flag.no_relay_kcp")) }
        if flags.supportConnListSync { enabled.append(String(localized: "flag.support_conn_list_sync")) }
        return enabled.isEmpty ? String(localized: "none") : enabled.joined(separator: ", ")""",
)

# ---- 补齐上面新引用到的词条 ----
NEW_STRINGS = [
    ("client", "Client", "客户端"),
    ("none", "None", "无"),
    ("yes", "Yes", "是"),
    ("no", "No", "否"),
    ("flag.is_public_server", "Public Server", "公共服务器"),
    ("flag.avoid_relay_data", "Avoid Relay Data", "避免中转数据"),
    ("flag.kcp_input", "KCP Input", "KCP 输入"),
    ("flag.no_relay_kcp", "No Relay KCP", "中转不走 KCP"),
    ("flag.support_conn_list_sync", "Conn List Sync", "支持连接列表同步"),
]


def patch_catalog():
    path = SRC / "Localizable.xcstrings"
    if not path.exists():
        errors.append("Localizable.xcstrings: 文件不存在")
        return
    data = json.loads(path.read_text(encoding="utf-8"))
    strings = data.setdefault("strings", {})
    changed = 0
    for key, en, zh in NEW_STRINGS:
        entry = strings.get(key)
        if entry is None:
            strings[key] = {
                "localizations": {
                    "en": {"stringUnit": {"state": "translated", "value": en}},
                    "zh-Hans": {"stringUnit": {"state": "translated", "value": zh}},
                }
            }
            changed += 1
            print(f"[patched] Localizable.xcstrings + {key}")
            continue
        loc = entry.setdefault("localizations", {})
        if "zh-Hans" not in loc:
            loc["zh-Hans"] = {"stringUnit": {"state": "translated", "value": zh}}
            changed += 1
            print(f"[patched] Localizable.xcstrings zh-Hans + {key}")
    if changed:
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
    else:
        print("[skip]    Localizable.xcstrings（已应用）")


patch_catalog()

if errors:
    print("\n补丁失败：")
    for e in errors:
        print(" -", e)
    sys.exit(1)

print("\n本地化补丁就绪。")
