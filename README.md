# easytier-ios-15.5

EasyTier iOS 客户端 iOS 15.5 适配版的自动构建（未签名 TrollStore IPA）

![build](https://github.com/GrassGuo2018/easytier-ios-15.5/actions/workflows/build-ipa.yml/badge.svg?branch=main)

- **下载**（每次构建覆盖，TrollStore 安装）：[EasyTier-iOS15.5-unsigned.ipa](https://github.com/GrassGuo2018/easytier-ios-15.5/releases/download/build-latest/EasyTier-iOS15.5-unsigned.ipa)
- **移植改造与排错过程**（三层闪退/闪断的真实原因与修法）：[BUILD-NOTES.md](BUILD-NOTES.md)
- 推送到 `ci/**`、`easytier-ios/**`、`.github/workflows/**` 会自动触发构建，约 18–20 分钟；新增补丁放进 `ci/patch_*.py` 即自动生效
