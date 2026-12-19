import SwiftUI

// MARK: - iOS 15 兼容层
//
// 本文件为 iOS 16/17 才提供的 SwiftUI API 提供 iOS 15 可用的替代实现，
// 使工程可以把最低部署版本降到 iOS 15.5。
// 在 iOS 16 及以上系统中仍然使用系统原生实现，行为保持不变。

// MARK: - NavigationStack（系统要求 iOS 16.0+）

struct CompatNavigationStack<Content: View>: View {
    private let content: Content

    init(@ViewBuilder content: () -> Content) {
        self.content = content()
    }

    @ViewBuilder
    var body: some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            NavigationStack { content }
        } else {
            #if os(iOS)
                NavigationView { content }
                    .navigationViewStyle(.stack)
            #else
                NavigationView { content }
            #endif
        }
    }
}

// MARK: - LabeledContent（系统要求 iOS 16.0+）

struct CompatLabeledContent<Label: View, Content: View>: View {
    private let label: Label
    private let content: Content

    init(@ViewBuilder content: () -> Content, @ViewBuilder label: () -> Label) {
        self.content = content()
        self.label = label()
    }

    @ViewBuilder
    var body: some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            LabeledContent { content } label: { label }
        } else {
            HStack(alignment: .firstTextBaseline, spacing: 8) {
                label
                Spacer(minLength: 8)
                content
            }
        }
    }
}

extension CompatLabeledContent where Label == Text {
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
}

// MARK: - formStyle(.grouped)（系统要求 iOS 16.0+）

extension View {
    /// iOS 16 起才提供 `.formStyle(.grouped)`；iOS 15 的 `Form` 默认就是分组样式，所以保持原样。
    @ViewBuilder
    func compatFormStyleGrouped() -> some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            self.formStyle(.grouped)
        } else {
            self
        }
    }
}

// MARK: - Font 上的 iOS 16 方法

extension Font {
    func compatBold() -> Font {
        if #available(iOS 16.0, macOS 13.0, *) {
            return self.bold()
        } else {
            return self
        }
    }

    func compatMonospaced() -> Font {
        if #available(iOS 16.0, macOS 13.0, *) {
            return self.monospaced()
        } else {
            return self
        }
    }

    func compatWeight(_ weight: Font.Weight) -> Font {
        if #available(iOS 16.0, macOS 13.0, *) {
            return self.weight(weight)
        } else {
            return self
        }
    }
}

// MARK: - View.fontWeight（系统要求 iOS 16.0+）

extension View {
    /// iOS 15 没有这个修饰符，降级时忽略字重（不影响布局与功能）。
    @ViewBuilder
    func compatFontWeight(_ weight: Font.Weight?) -> some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            self.fontWeight(weight)
        } else {
            self
        }
    }

    /// scrollDismissesKeyboard 自 iOS 16 起提供；iOS 15 上保持系统默认行为。
    @ViewBuilder
    func compatScrollDismissesKeyboardImmediately() -> some View {
        #if os(iOS)
            if #available(iOS 16.0, *) {
                self.scrollDismissesKeyboard(.immediately)
            } else {
                self
            }
        #else
            self
        #endif
    }

    /// menuIndicator 自 iOS 16 起提供；iOS 15 保持默认的菜单指示器。
    @ViewBuilder
    func compatMenuIndicatorHidden() -> some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            self.menuIndicator(.hidden)
        } else {
            self
        }
    }

    /// labelIconToTitleSpacing 自 iOS 26 起提供；更低系统上保持默认间距。
    @ViewBuilder
    func compatLabelIconToTitleSpacing(_ spacing: CGFloat) -> some View {
        if #available(iOS 26.0, macOS 26.0, *) {
            self.labelIconToTitleSpacing(spacing)
        } else {
            self
        }
    }
}
