# Session 全过程总结（2026-12-26 夜 ~ 2026-12-27 凌晨）

## 目标与起点

用户 OPPO 手机上装了酷安的 `Smartisan OS Icon Pack`（约 1000+ 图标），另下载了一个 4000+ 图标的 ZIP，想「把 4000+ 导入到 1000+ 里」，并提出能否直接操作手机或破解。

**第一条结论**：Android 图标包本质是「PNG + 包名映射表」的 APK，没有运行时导入接口，不能合并两个包。正确做法是直接用 4000+ 那套做成一个独立图标包。

## 阶段 1：素材分析

ZIP 解压位置 `/Users/gusi/Pictures/SOSicon`：
- 根目录 4002 张 PNG，其中 **3973 张**为标准包名命名（如 `com.tencent.mm.png`），统一 192×192
- 剔除 29 张：组件级 `#` 命名、带 ` 2` 的副本、遮罩/文件夹背景等
- `dynamic_icons/` 477 个文件：顶层 418 张中仅 6 张是根目录没有的新包名 PNG，已补入；5 个子目录（日历 23 帧、时钟表盘+指针、天气 15 态）是动态图标零件，静态图标包不支持，无法使用
- 合计可用 **3979 张**，生成过 `SOSicon_for_IconPacker.zip`（34.9 MB）

## 阶段 2：IconPacker 的 1024 上限

用户安装 IconPacker 后发现「只能加载 1024 个，很多 App 没图标」。查源码确认 `TemplateInfo.kt` 模板硬编码 `MAX_SLOTS = 1024`，按 ZIP 条目顺序截断，丢掉 2955 张。
**绕过**：改用本机 Android SDK（aapt2 35.0.1 / javac OpenJDK 17 / d8 / zipalign / apksigner）直接编译标准图标包 APK，Android 本身无此上限。

## 阶段 3：首版 APK、命名与 logo

- 构建脚本 `build_iconpack.py`，包名 `com.sosicon.smartisan`，3979 张 PNG + 7958 条双格式 `appfilter.xml`
- 用户要求改名 **MomoIcon**、加专属 logo：ImageGen 生成奶白陶瓷圆角底 + 珊瑚色立体「M」（`MomoIcon_logo.png`），打进 5 档 mipmap，包名改 `com.momoicon.pack`
- 用户指出 logo 外圈白边导致桌面出现白框：用圆角矩形蒙版抠除外部白底 → `MomoIcon_logo_transparent.png`

## 阶段 4：无线连接真机与「一个图标都没生效」

- 用户开启无线调试而非 USB 调试，通过 `adb pair <IP:配对端口>（按提示输入配对码）` 配对成功，设备 OPPO PGU110 / ColorOS 16 / Android 16
- 读取 490 个包的真实启动 Activity（`device_activities.txt`），其中 **44 个**与图标集精确对应
- 现象：系统列表能列出并选中 MomoIcon，但桌面一个图标都没变
- 反编译 `/system/framework/oplus-framework.jar`、`oplus-services.jar`、`coloros_launcher.apk`，逐层查明：
  1. `assets/appfilter.xml` 解析硬上限 **4000 条**，7958 条被截断 → `fully loaded:false`
  2. `theme_iconpack` / `icon_pack` 字符串数组必需，数组项为 drawable 名（包名 `.` → `_`），缺失报 `array id is 0`
  3. 真开关是 `Settings.System.launcher_iconpack`；`icon_pack_name` 只是派生值
  4. **决定性总开关**：`key_ux_icon_config` 的 bit4–7 为 `theme`，`theme == 5` 时 `OplusUXIconLoader.loadUxIcon()` 直接跳过第三方图标包；必须由用户在图标设置页点底部蓝色「应用」按钮切出 5

## 阶段 5：生效后的覆盖诊断与补救

用户点「应用」后生效，但只有部分应用变化。逐条对照 99 个第三方应用：
- **39 个**在图标集中有精确包名，映射与 PNG 100% 健康（映射缺失 = 0）
- **60 个**图标集未收录（DeepSeek、Google 相册/Gmail/Google 搜索/YouTube、OPPO 自家与近年新 App）
- 系统应用仅 5 个原生包名命中，ColorOS 改名应用全未命中

补救措施：
- `config/mappings.json` 新增 **17 条别名**（ColorOS 计算器/日历/时钟/录音机/天气/文件管理/便签/翻译/相册、heytap 浏览器/音乐、OPPO 商店/相机、麦当劳、大众点评、Gmail、云闪付）
- 发现 **2 个以 Activity 全名命名的图标**（`com.google.android.apps.photos.home.HomeActivity.png`、`com.android.contacts.activities.DialtactsActivity.png`），此前被误当包名写入映射，改由 `component_icons` 绑定精确 `ComponentInfo{包名/Activity}`
- 核查 Google 四应用：`youtube` / `gmail` / `googlequicksearchbox` 在 4008 个文件名中均为 0 命中；Google 相册有图标但命名特殊（已修复）

## 阶段 6：用户自有 App「常记」的图标

- 从手机提取 `com.eztoolab.daylogue` 原图标 `res/B9.png`（1024×1024，米白底 + 砖红巴哥犬 + 常记 Daylogue）
- 基于原 logo 用 ImageGen 图生图生成锤子拟物陶瓷风图标，圆角蒙版抠掉白边，输出 192×192 透明 PNG 到 `assets/custom_icons/com.eztoolab.daylogue.png`
- 脚本新增 `custom_icons` 最高优先级覆盖目录，不改动原始素材目录

## 最终版本

`MomoIcon.apk` v1.5 / versionCode 6 / 包名 `com.momoicon.pack`，36.7 MB：
- 3979 张基础 PNG + 常记自定义图标（覆盖/新增）+ 17 条别名 + 2 条组件级映射
- `assets/appfilter.xml` 共 **3999 条**（给 ColorOS 4000 上限留 1 条余量）
- 系统日志 `loadResourcesFromXmlParser fully loaded:true`、`cache size: 10627`
- 签名证书 `assets/momoicon.jks`（保持覆盖安装兼容）

## 关键经验

1. 判断「未生效」务必先对照原 PNG，锤子重绘版保留品牌轮廓，容易误判为默认图标。
2. 图标包上限不止一处：IconPacker 1024（模板）、ColorOS appfilter 4000（解析）、Android 资源名数量无实际瓶颈。
3. 遇到图标包完全不生效，先抓 `theme` 再抓映射表，`theme==5` 会让所有映射努力白费。
4. 每次重打包递增 `version_code` 且沿用同一 keystore，装完让用户在图标设置页切一次「默认 → MomoIcon → 应用」刷新桌面缓存。
