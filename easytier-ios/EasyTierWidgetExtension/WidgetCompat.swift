import SwiftUI
import WidgetKit

// MARK: - iOS 15 兼容层（Widget 扩展）
//
// Widget 扩展是独立的 target，无法共享主 App 的兼容文件，
// 因此这里为它单独提供 iOS 16+ 字体 API 的兼容实现。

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

extension View {
    @ViewBuilder
    func compatFontWeight(_ weight: Font.Weight?) -> some View {
        if #available(iOS 16.0, macOS 13.0, *) {
            self.fontWeight(weight)
        } else {
            self
        }
    }

    /// widgetAccentable 自 iOS 16 起提供；iOS 15 的 Widget 上忽略该修饰符。
    @ViewBuilder
    func compatWidgetAccentable() -> some View {
        #if os(iOS)
            if #available(iOS 16.0, *) {
                self.widgetAccentable()
            } else {
                self
            }
        #else
            self
        #endif
    }
}
