#!/bin/bash
# EasyTier iOS 15.5 未签名 IPA 构建脚本（在 GitHub Actions macOS runner 上执行）
# 前置：已 checkout 仓库、源码位于 ${SRC_DIR}、已选好 Xcode、已装 rust target 与 protoc。
set -euo pipefail

SRC_DIR="${SRC_DIR:-easytier-ios}"
SCHEME="${SCHEME:-EasyTier}"
TEAM_ID="${TEAM_ID:-M2G6355ZK7}"
IPA_NAME="${IPA_NAME:-EasyTier-iOS15.5-unsigned.ipa}"
ARCHIVE="${RUNNER_TEMP}/EasyTier.xcarchive"
LOG="${RUNNER_TEMP}/xcodebuild.log"

echo "==> Xcode: $(xcodebuild -version | head -1)"
echo "==> rust: $(rustc --version)"
echo "==> protoc: $(protoc --version)"

echo "==> 归档（未签名，arm64 device only）"
# SWIFT_APPROACHABLE_CONCURRENCY 必须关闭：
# Xcode 26 默认开启后会启用 NonisolatedNonsendingByDefault，非隔离 async 函数改为
# @isolated(any) 动态派发（swift_task_enqueueImpl），而 iOS 15.5 自带的
# libswift_Concurrency 不支持这条路径，会在 ObjC async 回调处 SIGSEGV
# （crash: saveToPreferencesWithCompletionHandler -> swift_task_enqueueImpl -> swift_getObjectType）。
set +e
xcodebuild archive \
  -project "${SRC_DIR}/EasyTier.xcodeproj" \
  -scheme "${SCHEME}" \
  -configuration Release \
  -destination "generic/platform=iOS" \
  -archivePath "${ARCHIVE}" \
  CODE_SIGNING_ALLOWED=NO \
  CODE_SIGNING_REQUIRED=NO \
  AD_HOC_CODE_SIGNING_ALLOWED=NO \
  CODE_SIGN_IDENTITY="" \
  DEVELOPMENT_TEAM="${TEAM_ID}" \
  ARCHS=arm64 \
  ONLY_ACTIVE_ARCH=NO \
  CURRENT_PROJECT_VERSION="${GITHUB_RUN_NUMBER:-1}" \
  SWIFT_APPROACHABLE_CONCURRENCY=NO \
  SWIFT_UPCOMING_FEATURE_NONISOLATED_NONSENDING_BY_DEFAULT=NO \
  SWIFT_STRICT_CONCURRENCY=minimal \
  2>&1 | tee "${LOG}"
STATUS=${PIPESTATUS[0]}
set -e
if [ "${STATUS}" -ne 0 ]; then
  echo "::error::xcodebuild archive 失败（退出码 ${STATUS}）"
  exit "${STATUS}"
fi

APP="${ARCHIVE}/Products/Applications/EasyTier.app"
if [ ! -d "${APP}" ]; then
  echo "::error::归档产物里没有 EasyTier.app"
  exit 1
fi

echo "==> ad-hoc 赋权签名（TrollStore 用）"
sign_one() {
  local ent_src="$1" bundle="$2" out="$3" bid
  bid=$(/usr/libexec/PlistBuddy -c "Print :CFBundleIdentifier" "${bundle}/Info.plist")
  cp "${ent_src}" "${out}"
  /usr/libexec/PlistBuddy \
    -c "Add :application-identifier string ${TEAM_ID}.${bid}" \
    -c "Add :com.apple.developer.team-identifier string ${TEAM_ID}" \
    -c "Add :keychain-access-groups array" \
    -c "Add :keychain-access-groups:0 string ${TEAM_ID}.${bid}" \
    "${out}" >/dev/null
  codesign --force --sign - --timestamp=none --generate-entitlement-der \
    --entitlements "${out}" "${bundle}"
}

for appex in "${APP}"/PlugIns/*.appex; do
  [ -d "${appex}" ] || continue
  name=$(basename "${appex}" .appex)
  case "${name}" in
    EasyTierNetworkExtension|EasyTierNetworkExtensionPreview)
      ent="${SRC_DIR}/EasyTierNetworkExtension/EasyTierNetworkExtension.entitlements" ;;
    EasyTierWidgetExtension)
      ent="${SRC_DIR}/EasyTierWidgetExtension/EasyTierWidgetExtension.entitlements" ;;
    *)
      ent="" ;;
  esac
  if [ -n "${ent}" ]; then
    echo "    sign appex: ${name}"
    sign_one "${ent}" "${appex}" "${RUNNER_TEMP}/${name}.entitlements"
  fi
done
echo "    sign app: EasyTier"
sign_one "${SRC_DIR}/EasyTier/EasyTier.entitlements" "${APP}" "${RUNNER_TEMP}/EasyTier.entitlements"

echo "==> 产物校验"
mkdir -p ci-logs
{
  echo "=== arch (main) ==="; lipo -info "${APP}/EasyTier"
  echo "=== arch (appex) ==="
  for e in "${APP}"/PlugIns/*.appex; do
    lipo -info "${e}/$(basename "${e}" .appex)"
  done
  echo "=== MinimumOSVersion ==="; /usr/libexec/PlistBuddy -c "Print :MinimumOSVersion" "${APP}/Info.plist"
  echo "=== bundle id ==="; /usr/libexec/PlistBuddy -c "Print :CFBundleIdentifier" "${APP}/Info.plist"
  echo "=== app entitlements ==="; codesign -d --entitlements :- "${APP}" 2>/dev/null
  echo "=== tunnel entitlements ==="; codesign -d --entitlements :- "${APP}/PlugIns/EasyTierNetworkExtension.appex" 2>/dev/null
  echo "=== dylibs ==="; otool -L "${APP}/EasyTier" | head -20
} | tee ci-logs/verify.txt

echo "==> 打包 IPA"
mkdir -p "${RUNNER_TEMP}/pkg/Payload" "${RUNNER_TEMP}/out"
cp -R "${APP}" "${RUNNER_TEMP}/pkg/Payload/EasyTier.app"
( cd "${RUNNER_TEMP}/pkg" && /usr/bin/zip -qry "${RUNNER_TEMP}/out/${IPA_NAME}" Payload )
ls -lh "${RUNNER_TEMP}/out/${IPA_NAME}"
shasum -a 256 "${RUNNER_TEMP}/out/${IPA_NAME}" | tee ci-logs/sha256.txt
