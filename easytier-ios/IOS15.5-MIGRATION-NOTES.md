# EasyTier iOS 客户端 —— iOS 15.5 支持适配说明

基于官方仓库 `EasyTier/EasyTier-iOS` 的 `main` 分支，将最低系统要求从 **iOS 16.0** 下调到 **iOS 15.5**，并替换了工程中所有 iOS 16 及以上才提供的 API。

---

## 1. 部署版本调整

`EasyTier.xcodeproj/project.pbxproj` 中，5 个 target（App、EasyTierShared、NetworkExtension、NetworkExtensionPreview、Widget 扩展）的全部构建配置：

- `IPHONEOS_DEPLOYMENT_TARGET`：`16.0` → `15.5`（共 10 处，Debug/Release 各一份）
- `MACOSX_DEPLOYMENT_TARGET` 保持 `13.0` 不变（macOS 端不受影响）

## 2. 新增的兼容层

新增两个文件，集中承载"iOS 16/17+ API 在 iOS 15 上的替代实现"。运行时在 iOS 16 及以上仍走系统原生实现，行为不变。

- `EasyTier/Utils/PlatformCompat.swift`（主 App 使用）
- `EasyTierWidgetExtension/WidgetCompat.swift`（Widget 扩展是独立 target，单独一份）

## 3. 逐项 API 替换

| 原 API（引入版本） | 替换方式 | 涉及数量 |
| --- | --- | --- |
| `NavigationStack`（iOS 16） | `CompatNavigationStack`：iOS 16+ 用 NavigationStack，iOS 15 用 `NavigationView` + `.stack` 样式 | 19 处 |
| `LabeledContent`（iOS 16） | `CompatLabeledContent`：iOS 15 用 `HStack` 呈现"左标签、右值" | 88 处 |
| `.formStyle(.grouped)`（iOS 16） | `compatFormStyleGrouped()`：iOS 15 的 Form 本就是分组样式，等价 | 30 处 |
| `Font.bold()` / `.monospaced()` / `.weight()`（iOS 16） | `compatBold()` / `compatMonospaced()` / `compatWeight()` | 44 处 |
| `View.fontWeight(_:)`（iOS 16） | `compatFontWeight(_:)` | 11 处 |
| `.scrollDismissesKeyboard(.immediately)`（iOS 16） | `compatScrollDismissesKeyboardImmediately()` | 13 处 |
| `ViewThatFits`（iOS 16） | 用 `#available` 包裹，iOS 15 回退为单栏布局 | 1 处 |
| `ToolbarItemPlacement.topBarLeading/.topBarTrailing`（iOS 17） | 改用 iOS 14 起可用的 `.navigationBarLeading/.navigationBarTrailing` | 1 处（常量定义） |
| `.navigationDestination(item:)/(isPresented:)`（iOS 17/16） | iOS 15 回退为隐藏的 `NavigationLink(isActive:)` | 1 处 |
| `.menuIndicator(.hidden)`（iOS 16） | `compatMenuIndicatorHidden()` | 2 处 |
| `.labelIconToTitleSpacing(_:)`（iOS 26） | `compatLabelIconToTitleSpacing(_:)` | 2 处 |
| `.widgetAccentable()`（iOS 16） | `compatWidgetAccentable()` | 2 处 |
| `ToggleVPNConnectionIntent: AppIntent`（iOS 16） | 补充 `@available(iOS 16.0, macOS 13.0, *)`；iOS 15 的 Widget 上隐藏该按钮 | 1 处 |
| `ToggleVPNIntent: SetValueIntent`（iOS 17） | 补充 `@available(iOS 17.0, macOS 14.0, *)` | 1 处 |

无需改动的部分：Rust 核心（`Core/`、`CorePreview/`）、`EasyTierShared`、Network Extension 主体代码，以及已自带 `#available` 保护的 iOS 16.4/17/18/26/27 分支代码。

## 4. 如何编译出 IPA

### 方式一：本地 Xcode（需要 macOS）

环境要求：Xcode 26.1 或更高（工程使用了 Xcode 16+ 的工程格式与 Icon Composer 图标）、Rust 工具链、`protoc`。

```bash
rustup target add aarch64-apple-ios
brew install protobuf

xcodebuild archive \
  -project EasyTier.xcodeproj \
  -scheme EasyTier \
  -configuration Release \
  -destination "generic/platform=iOS" \
  -archivePath /tmp/EasyTier.xcarchive \
  CODE_SIGNING_ALLOWED=NO \
  CODE_SIGNING_REQUIRED=NO
```

产物在 `/tmp/EasyTier.xcarchive/Products/Applications/EasyTier.app`。把它放进 `Payload/` 目录后压缩即可得到 `EasyTier.ipa`。若要给越狱/TrollStore 设备安装，按仓库内 `.github/workflows/nightly.yml` 的做法用 ad-hoc 签名并带上各个 entitlements；若要装到未越狱设备，则需要自己的开发者证书与描述文件重新签名。

### 方式二：仓库自带的 GitHub Actions

工程保留了原仓库的 `.github/workflows/nightly.yml`（推送到 main 或手动触发即构建，产出 ad-hoc 签名的 TrollStore IPA 作为 Release 资产）。

- 该 workflow 使用的 `runs-on: xcode-27` 与 `Xcode_27.2.app` 属于作者自托管/特定命名环境，若你的仓库没有对应 runner，请把这两处改成自己可用的 macOS runner 与 Xcode 路径后再运行。
- 构建出来的 IPA 是 ad-hoc 签名（面向 TrollStore），普通未越狱设备安装仍需用 Apple 证书重签。

## 5. iOS 15 上的表现差异

功能与布局保持一致，仅有少量视觉降级（都写在兼容层里，可在同一处恢复）：

- 字重修饰失效：`.compatFontWeight` 与 `Font.compatWeight` / `compatBold` / `compatMonospaced` 在 iOS 15 上会略去字重/等宽，文字仍正常显示。
- 单列/双列自适应不再尝试切换：`ViewThatFits` 在 iOS 15 上直接使用单列布局。
- 页面跳转：`AdaptiveNavigation` 在 iOS 15 上用 NavigationLink 驱动的推入方式，效果与 iOS 16+ 的 `navigationDestination` 基本一致。
- Widget 控制按钮：iOS 15 的 Widget 不支持 AppIntent 按钮，该按钮会隐藏；其余显示内容正常。

## 6. 重要说明（未在本环境验证编译）

本适配在 Linux 环境完成，**没有 macOS/Xcode 可用，因此未能实际执行 Xcode 编译**。所有替换点都经过逐项核对（类型、API 签名、可用版本都已比对），但仍建议在 macOS 上首次编译时留意：

- 个别调用若出现重载歧义或类型不匹配，按报错定位到对应的 `Compat*` 接口即可。
- 图标：工程使用 Icon Composer 的 `.icon` 资产（iOS 26 风格）。Xcode 会自动为旧系统生成扁平回退图标；若 iOS 15.5 上图标显示异常，可在 `EasyTier/Assets.xcassets` 里补充传统 `AppIcon.appiconset`（含 20/29/40/60/76/83.5pt 及 1024px 各尺寸）。
