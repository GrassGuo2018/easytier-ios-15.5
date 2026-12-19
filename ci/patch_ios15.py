#!/usr/bin/env python3
"""把 EasyTier iOS 工程里 iOS 16+ / Xcode 27 SDK 才提供的 API 降级到 iOS 15.5 + Xcode 26 SDK。

背景：作者是在 Xcode 27.2（iOS 27.1 SDK）下写的工程，其中若干 API 在 Xcode 26 的
iOS 26 SDK 里根本不存在，#available 保护不了「符号不存在」的编译错误，因此需要在
CI 里做一次性降级。脚本幂等，重复执行会跳过。

用法：python3 ci/patch_ios15.py
"""

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "easytier-ios"

errors = []


def apply(rel, old, new, absence=None):
    path = SRC / rel
    if not path.exists():
        errors.append(f"{rel}: 文件不存在")
        return
    text = path.read_text(encoding="utf-8")
    if old in text:
        path.write_text(text.replace(old, new, 1), encoding="utf-8")
        print(f"[patched] {rel}")
        return
    if new.strip() and new in text:
        print(f"[skip]    {rel}（已应用）")
        return
    if absence and absence not in text:
        print(f"[skip]    {rel}（已应用）")
        return
    errors.append(f"{rel}: 定位失败")
    print(f"[FAIL]    {rel}: 找不到待替换片段")


# 1. AdaptiveNavigation：GeometryProxy.contentMargins 是 iOS 27.1 API，SDK 26 没有
apply(
    "EasyTier/Components/AdaptiveNavigation.swift",
    """            .background {
                if #available(iOS 27.1, macOS 27.1, *) {
                    GeometryReader { proxy in
                        let margins = proxy.contentMargins(for: .container, edges: edge == .leading ? .leading : .trailing)
                        let systemMargin = edge == .leading ? margins.leading : margins.trailing
                        Color.clear.onChange(of: systemMargin, initial: true) { _, newValue in
                            extra = max(0, minimum - newValue)
                        }
                    }
                }
            }
""",
    "",
    absence="27.1",
)

# 2. Compatibility：toolbarVerticalEdge / axisBehavior 为 iOS 27.1 API
apply(
    "EasyTier/Utils/Compatibility.swift",
    """    @ViewBuilder
    func adaptiveToolbarLabelStyle(padding: CGFloat) -> some View {
        if #available(iOS 27.1, macOS 27.1, *) {
            modifier(VerticalBarAwareLabelStyle(padding: padding))
        } else {
            self.labelStyle(.titleAndIcon).padding(padding)
        }
    }
""",
    """    func adaptiveToolbarLabelStyle(padding: CGFloat) -> some View {
        self.labelStyle(.titleAndIcon).padding(padding)
    }
""",
    absence="27.1",
)

apply(
    "EasyTier/Utils/Compatibility.swift",
    """@available(iOS 27.1, macOS 27.1, *)
private struct VerticalBarAwareLabelStyle: ViewModifier {
    @Environment(\\.toolbarVerticalEdge) private var toolbarVerticalEdge
    let padding: CGFloat

    func body(content: Content) -> some View {
        if toolbarVerticalEdge != nil {
            content.labelStyle(.iconOnly)
        } else {
            content.labelStyle(.titleAndIcon).padding(padding)
        }
    }
}

""",
    "",
    absence="toolbarVerticalEdge",
)

apply(
    "EasyTier/Utils/Compatibility.swift",
    """#if os(iOS)
        if #available(iOS 27.1, *) {
            self.axisBehavior(.verticalPreferred)
        } else {
            self
        }
#else
        self
#endif
""",
    """        self
""",
    absence="axisBehavior",
)

# 3. 多行 TextField：TextField(axis:) 与 lineLimit(_:reservesSpace:) 均为 iOS 16
apply(
    "EasyTier/Components/MultilineFieldRow.swift",
    """            TextField(
                placeholder,
                text: $text,
                prompt: Text(placeholder),
                axis: .vertical
            )
            .labelsHidden()
            .font(monospaced ? .body.compatMonospaced() : .body)
            .lineLimit(lineLimit)
""",
    """            Group {
                if #available(iOS 16.0, macOS 13.0, *) {
                    TextField(placeholder, text: $text, prompt: Text(placeholder), axis: .vertical)
                        .lineLimit(lineLimit)
                } else {
                    TextField(placeholder, text: $text)
                }
            }
            .labelsHidden()
            .font(monospaced ? .body.compatMonospaced() : .body)
""",
)

apply(
    "EasyTier/Views/ACLSettingsView.swift",
    """                TextField("acl.chain_description_placeholder", text: $chain.description, axis: .vertical)
                    .lineLimit(2...4)
""",
    """                Group {
                    if #available(iOS 16.0, macOS 13.0, *) {
                        TextField("acl.chain_description_placeholder", text: $chain.description, axis: .vertical)
                            .lineLimit(2...4)
                    } else {
                        TextField("acl.chain_description_placeholder", text: $chain.description)
                    }
                }
""",
)

apply(
    "EasyTier/Views/ACLSettingsView.swift",
    """                TextField("acl.rule_description_placeholder", text: $rule.description, axis: .vertical)
                    .lineLimit(2...4)
""",
    """                Group {
                    if #available(iOS 16.0, macOS 13.0, *) {
                        TextField("acl.rule_description_placeholder", text: $rule.description, axis: .vertical)
                            .lineLimit(2...4)
                    } else {
                        TextField("acl.rule_description_placeholder", text: $rule.description)
                    }
                }
""",
)

apply(
    "EasyTier/Views/DNSSettingsView.swift",
    """                    TextField(
                        "dns.record_value_placeholder",
                        text: valueBinding,
                        prompt: Text("dns.record_value_placeholder"),
                        axis: .vertical
                    )
                    .font(.body.compatMonospaced())
                    .lineLimit(2...4)
""",
    """                    Group {
                        if #available(iOS 16.0, macOS 13.0, *) {
                            TextField(
                                "dns.record_value_placeholder",
                                text: valueBinding,
                                prompt: Text("dns.record_value_placeholder"),
                                axis: .vertical
                            )
                            .lineLimit(2...4)
                        } else {
                            TextField("dns.record_value_placeholder", text: valueBinding)
                        }
                    }
                    .font(.body.compatMonospaced())
""",
)

apply(
    "EasyTier/Views/NetworkEditView.swift",
    """                    TextField(
                        "peer_public_key",
                        text: $publicKey,
                        prompt: Text("peer_public_key"),
                        axis: .vertical
                    )
                    .labelsHidden()
                    .font(.body.compatMonospaced())
                    .lineLimit(2...4)
""",
    """                    Group {
                        if #available(iOS 16.0, macOS 13.0, *) {
                            TextField(
                                "peer_public_key",
                                text: $publicKey,
                                prompt: Text("peer_public_key"),
                                axis: .vertical
                            )
                            .lineLimit(2...4)
                        } else {
                            TextField("peer_public_key", text: $publicKey)
                        }
                    }
                    .labelsHidden()
                    .font(.body.compatMonospaced())
""",
)

# 4. NavigationLink(_:value:) 是 iOS 16 API
apply(
    "EasyTier/Views/NetworkEditView.swift",
    """            List(selection: $selectedPane) {
                basicSettings
                NavigationLink("advanced_settings", value: EditPane.advanced)
                NavigationLink("dns_settings", value: EditPane.dns)
                NavigationLink("route_settings", value: EditPane.route)
                NavigationLink("port_forwards", value: EditPane.portForwards)
                NavigationLink("acl.title", value: EditPane.acl)
            }
""",
    """            List(selection: $selectedPane) {
                basicSettings
                if #available(iOS 16.0, macOS 13.0, *) {
                    NavigationLink("advanced_settings", value: EditPane.advanced)
                    NavigationLink("dns_settings", value: EditPane.dns)
                    NavigationLink("route_settings", value: EditPane.route)
                    NavigationLink("port_forwards", value: EditPane.portForwards)
                    NavigationLink("acl.title", value: EditPane.acl)
                } else {
                    NavigationLink("advanced_settings") { advancedSettings }
                    NavigationLink("dns_settings") { DNSSettingsView(profile: $profile) }
                    NavigationLink("route_settings") { routeSettings }
                    NavigationLink("port_forwards") { portForwardsSettings }
                    NavigationLink("acl.title") { ACLSettingsView(acl: $profile.acl) }
                }
            }
""",
)

apply(
    "EasyTier/Views/SettingsView.swift",
    """#if os(iOS)
                NavigationLink("about.license", value: SettingsPane.license)
#else
""",
    """#if os(iOS)
                if #available(iOS 16.0, macOS 13.0, *) {
                    NavigationLink("about.license", value: SettingsPane.license)
                } else {
                    NavigationLink("about.license") { openSourceLicenseView }
                }
#else
""",
)

# 5. Task.sleep(for:) 是 iOS 16 API
apply(
    "EasyTier/Utils/NetworkExtensionManager.swift",
    "try? await Task.sleep(for: .milliseconds(100))",
    "try? await Task.sleep(nanoseconds: 100_000_000)",
)

apply(
    "EasyTier/Views/DashboardView.swift",
    "try? await Task.sleep(for: .seconds(2))",
    "try? await Task.sleep(nanoseconds: 2_000_000_000)",
)

if errors:
    print("\n补丁失败：")
    for e in errors:
        print(" -", e)
    sys.exit(1)

print("\n全部补丁就绪。")
