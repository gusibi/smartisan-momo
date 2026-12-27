# MomoIcon

[![License: MITNC-1.1](https://img.shields.io/badge/License-MITNC--1.1-red.svg)](https://github.com/the-shop/mitnc/blob/v1.1/LICENSE)

用手机里应用的原标，制作并打包一套「锤子风」Android 图标包；整套流程也沉淀成了一个可复用的 Skill。

- 4002 张锤子风基础图标（`SOSicon/`，来源见[素材来源与版权](#素材来源与版权)）
- 44 枚自定义图标（`assets/custom_icons/`），按应用包名高优先级覆盖
- 面向 OPPO / 一加 ColorOS 真机验证的映射表与构建脚本
- 支持别名映射、组件级精确映射、设备快照核对与签名 APK 覆盖安装

## 缘起

装了一套锤子风主题包之后，发现很多新 App 没有适配，桌面图标风格一下子乱了。于是：

1. 先让 WorkBuddy 摸清 ColorOS 的图标包映射规则，写出打包脚本，把缺的图标补进一个可覆盖安装的新包；
2. 再用 Codex 批量生成了一批新图标，统一成轻拟物 3D 的锤子风质感；
3. 最后把「查原标 → 确认风格 → 导出 192×192 → 校验组件映射 → 打包签名 APK → 覆盖安装」整条流程沉淀成 `momo-icon` Skill，以后新增应用直接接着做。

## 效果预览

| 封面 | 图标样例 |
|---|---|
| ![MomoIcon 封面](share/01-封面.png) | ![MomoIcon 图标样例](share/02-图标样例.png) |

## 目录结构

```text
.
├── SKILL.md                    # Skill 入口说明（做图标 / 检查 / 打包安装 / 连接排查）
├── README.md
├── SOSicon/                    # 4002 张锤子风基础图标（第三方素材，见版权声明）
├── assets/
│   ├── custom_icons/           # 自定义图标，优先于基础素材与别名
│   ├── examples/               # 品牌标志与示例预览
│   └── momoicon.jks            # 签名密钥（已 .gitignore，不随仓库分发）
├── config/mappings.json        # 版本、别名、组件级映射与剔除清单
├── scripts/
│   ├── build_iconpack.py       # 构建并检查签名 APK
│   ├── device_audit.py         # 设备连接、真机桌面审计与覆盖安装
│   ├── make_transparent_icon.py# 透明图标居中导出 192×192
│   └── package_skill.py        # 重新打包可导入的 Skill ZIP
├── references/                 # ColorOS 内部机制、排查记录、会话历史
├── dist/                       # 历史签名 APK 与 Skill 包
├── device_activities.txt       # 真机 Activity 历史快照
└── thirdparty_activities.txt   # 第三方应用 Activity 历史快照
```

## 快速开始

### 本地依赖

- Python 3.9+，处理图片需要 Pillow
- Android SDK Platform Tools、Build Tools、Android 34 平台与 JDK
  - macOS 默认查找 `~/Library/Android/sdk`，其他位置通过 `ANDROID_HOME` 或 `ANDROID_SDK_ROOT` 指定
- 真机流程以 OPPO ColorOS 为主要验证环境（无线调试或 USB 调试均可，无需 root）

### 常用命令

在项目根目录执行：

```bash
# 连接与检查设备
python3 scripts/device_audit.py devices
python3 scripts/device_audit.py discover
python3 scripts/device_audit.py pair <IP:配对端口>
python3 scripts/device_audit.py connect <IP:连接端口>
python3 scripts/device_audit.py --serial <设备标识> status

# 对照真机桌面入口、APK 映射与图片
python3 scripts/device_audit.py --serial <设备标识> audit --live --apk dist/MomoIcon-1.12.apk
# 或基于历史快照离线检查
python3 scripts/device_audit.py audit --activities device_activities.txt --apk dist/MomoIcon-1.12.apk

# 处理自定义图稿（已透明稿件用 --preserve-alpha 居中导出 192×192）
python3 scripts/make_transparent_icon.py source.png preview.png --preserve-alpha

# 递增 config/mappings.json 中的 version_code / version_name 后打包
python3 scripts/build_iconpack.py --out dist/MomoIcon-新版本.apk

# 用户明确要求安装时，备份旧包并覆盖安装
python3 scripts/device_audit.py --serial <设备标识> install --apk dist/MomoIcon-新版本.apk
```

打包沿用同一份签名密钥，保证可以覆盖升级；首次构建会生成并保留本机密钥与密码文件（已 `.gitignore`）。ColorOS 对 `assets/appfilter.xml` 的条目有 4000 条上限，构建脚本会按最终条目数检查。

### 装好后图标没变

「已安装」「已选中」「桌面实际显示」是三个不同状态。若桌面仍显示旧图，请到 **设置 → 个性化定制 → 图标**，先切回默认，再选回 MomoIcon 并点「应用」刷新桌面缓存。更多排查见 [references/troubleshooting.md](references/troubleshooting.md) 与 [references/coloros-internals.md](references/coloros-internals.md)。

## 作为 Skill 使用

把本目录（连同所需素材与脚本）放到客户端支持的 Skill 目录即可，入口见 [SKILL.md](SKILL.md)。它支持四件事：

1. **做图标**：对照应用原标与现有素材，输出轻拟物 3D 重绘稿；确认后写入 `assets/custom_icons/<包名>.png`
2. **检查缺什么**：对照桌面入口、APK 映射和图片，列出待补清单
3. **打包或安装**：构建签名 APK，可仅在本地产出，也可在用户明确要求时安装到手机
4. **连接或排查手机**：检查 USB / 无线调试与图标生效状态

维护者可运行 `python3 scripts/package_skill.py` 重新生成可导入的 ZIP。导出的 Skill 包不含签名密钥与设备快照。

## 素材来源与版权

- `SOSicon/` 中的锤子风基础图标来自微信公众号 **Sunbelife** 发布并整理的 Smartisan OS 锤子图标包（相关文章：《又来瞎鼓捣 Vol.2｜我又双叒叕做了个 Smartisan OS 锤子图标包，这次几乎全安卓都能用》）。
- 相关图标素材版权归原设计师及原作者所有；原作者版权说明与联系方式为 `i@Sunbelife.com`。
- 本项目仅用于个人学习与适配扩展。**公开仓库中如需分发 `SOSicon/` 或包含这些图标的 APK，请先确认授权**；如未获授权，建议将 `SOSicon/` 及预构建的 `dist/*.apk` 加入 `.gitignore`，仅保留脚本、配置与自有素材。
- `assets/custom_icons/` 中的自定义图标基于各自应用的原标制作，商标与图形版权归相应权利人所有；分享和再分发时请只使用有授权的素材。

## 许可证

本项目自有代码、脚本、配置与文档采用 [MITNC-1.1（MIT + No Capture License）](LICENSE)，版权所有 © 2026 gusibi。

- 对非排除方，可自由使用、复制、修改、合并、发布、分发、再授权和出售，需保留版权与许可声明；MITNC-1.1 属于 source-available 许可，不是 OSI 定义的开源许可证，GitHub 会显示为 `Other`。
- 排除条款及安全港见 `LICENSE` 第 2 节；协议原文与说明见 [the-shop/mitnc](https://github.com/the-shop/mitnc)。

`SOSicon/` 的第三方图标与 `assets/custom_icons/` 中基于各应用原标制作的图标**不受本许可证授权**，其权利归原设计师、原作者及相应商标权利人所有；本项目不对第三方素材主张任何权利，也不提供商标授权。详见[素材来源与版权](#素材来源与版权)。
