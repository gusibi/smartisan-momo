---
name: momo-icon
description: 为 Android 制作和维护自定义锤子风图标包。适用于连接手机、检查漏配或不生效、从原标新增和重绘图标、生成预览、构建签名 APK 和覆盖安装。优先支持 OPPO ColorOS。
---

# 自定义锤子风图标包

用户已明确目标时直接执行。首次使用且目标不明确时，给出四个选项。

1. **做图标**。用户给应用名、截图或包名，助手找到原标并给图稿对照。
2. **检查缺什么**。助手对照手机上的桌面入口、APK 映射和图片，给待补清单。
3. **打包或安装**。用户可只拿 APK，也可明确要求安装到手机。
4. **连接或排查手机**。助手检查 USB、无线调试和图标生效状态。

优先用客户端的选择题控件显示这四项，控件不可用时显示可直接回复的编号。用户只需选择应用、图稿和交付方式。脚本由助手运行，不把命令交给用户照抄。手机上的系统授权和桌面启用由用户操作。版本、包名和启动入口尽量从项目和手机查证。一次只问下一步确实缺的信息。

## 导入后第一次打包

独立导入包用自己的 Android 包名。首次构建会生成并保留本机签名密钥和密码文件，之后继续用同一个目录便可覆盖升级。继续维护原有手机图标包时，在有原密钥的原项目中构建。没有 APK 或手机时，可以先做图稿，也可以先构建试用 APK；覆盖检查结果要注明测的是哪个 APK。

## 做图标

- 对照 assets/custom_icons、SOSicon 和 config/mappings.json，查已有图和别名。手机可用时，以具体桌面入口的原标为准。可用 device_audit.py original <包名> --out <PNG> 读取 APK 中可直接导出的位图，遇到独立矢量或分层图标时改用桌面截图确认。显示名有歧义时给用户看原标确认。只要求补已有图时复用可确认的同款旧标。
- 采用 SOSicon 的轻拟物 3D。使用浅体积、柔和光影，按原标和辨识度选择圆形、方形或异形。风格尚未确定时先出一两枚。给用户原标对照和 48 像素预览。
- 用 make_transparent_icon.py --preserve-alpha 将已透明的稿件居中导出 192×192 PNG。不透明圆角底图才用原有蒙版流程。确认后保存到 assets/custom_icons/<包名>.png，该目录优先于原素材和别名。
- 有多个桌面入口时核对每个 Activity。需要共用图标时，通过 component_icons 让多个完整组件指向同一图标。验证 APK 已包含对应 drawable。

## 连接、检查和安装

- **连接**。先用 device_audit.py devices。USB 需要手机点授权。无线调试先试 discover，必要时用配对弹窗地址和配对码配对，再连接无线调试首页的地址。配对码走终端提示或标准输入。连好后使用 status 验证型号和版本。多条可用连接时用 --serial 指定目标，自定义 adb 服务端口用 --adb-port，两者写在子命令前。
- **检查**。用 device_audit.py audit --live --apk <APK> 核对真实桌面入口及 APK 内映射和图片。可加 --third-party-only。用 status 区分手机实际安装版本和选中的包。检查已安装版本时，确认本地 APK 与手机上的 APK 对应，必要时读取手机上的 APK。用 audit --activities <快照> --apk <APK> 离线检查时，在结果里注明来源是快照。
- **打包**。改动图标后递增 config/mappings.json 中的 version_code 和 version_name，运行 build_iconpack.py --out dist/MomoIcon-<版本>.apk。保留旧签名 APK，检查新包签名、目标组件映射和图片。ColorOS 上限 4000，按最终 appfilter.xml 条目计。
- **安装**。用户明确要求安装时，用 device_audit.py --serial <设备> install --apk <APK>。脚本验证签名、检查包名和版本、备份原 APK、覆盖安装并读回手机状态。更新保持同一签名密钥。独立项目使用自己的包名和密钥。
- **生效检查**。已安装、已选中和桌面实际显示属于三个状态。桌面显示旧图时，提示用户到「设置 → 个性化定制 → 图标」切到默认，再选回并点「应用」。用 logs 或用户截图确认。只要求检查时保持只读。

## 按需查阅

- [README.md](README.md) 提供新手入口、依赖和命令示例。
- [references/troubleshooting.md](references/troubleshooting.md) 给出图标包应用、缓存和匹配问题的排查方法。
- [references/coloros-internals.md](references/coloros-internals.md) 记录 ColorOS 的映射、资源和启动器限制。
