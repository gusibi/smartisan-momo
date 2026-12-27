# 问题排查手册（按症状定位）

## 症状 A：装好图标包后，一个图标都没变

按顺序逐项排除，每一步都有日志可验证：

1. **系统 `theme == 5`（最常见、最隐蔽）**
   - 现象：图标包已出现在系统列表并高亮，`cache size` 正常，但桌面预览和桌面图标全是默认。
   - 根因：`key_ux_icon_config` bit4–7 为 5 时，`OplusUXIconLoader` 根本不调用图标包加载分支。
   - 修复：让用户在「设置 → 个性化定制 → 图标」点页面底部蓝色「**应用**」按钮，不能只点卡片。
2. **缺 `theme_iconpack` / `icon_pack` 字符串数组**
   - 日志：`getIconResMapFromXml array id is 0`。
   - 修复：生成数组，项为 drawable 名（包名小写、`.` → `_`），与 PNG 文件名一致。
3. **`assets/appfilter.xml` 超过 4000 条**
   - 日志：`loadResourcesFromXmlParser fully loaded:false`。
   - 修复：每个包只写一条 `<item>`，总数留余量（当前 3999 条）；不要为每个包写多格式冗余条目。
4. **缺 `res/xml/appfilter.xml`**
   - 现象：系统图标包列表里根本看不到该 APK。
   - 修复：`OplusIconPackManager` 靠 `getIdentifier("appfilter","xml",pkg) > 0` 准入，需同时放 `res/xml/appfilter.xml` 与 `assets/appfilter.xml`。
5. **偏好 / 缓存没刷新**
   - `launcher_iconpack` 才是真开关，`icon_pack_name` 只是派生值；单改后者无效。
   - 升级 `versionCode` 会触发版本检测；桌面缓存未整体重绘时，让用户在设置页切「默认 → MomoIcon → 应用」。
   - 不要擅自 `pm clear com.android.launcher`，会重置桌面排版。

## 症状 B：只有部分应用生效

先用 `device_audit.py audit` 分类，不要凭截图猜：

```bash
python3 scripts/device_audit.py activities --out device_activities.txt
python3 scripts/device_audit.py audit --activities device_activities.txt --third-party-only
```

输出分三类：`covered`（图标+映射都有）、`missing icon`（素材未收录）、`broken mapping`（有图标但映射缺失）。

实测 99 个第三方应用中：39 个原本精确命中，60 个素材缺失，`broken mapping = 0`。也就是说**绝大多数是素材缺失，不是适配坏了**。

容易误判的两点：
- 锤子图标保留了很多应用的品牌轮廓（百度地图、Chrome、贝壳、爱回收、百度网盘等），视觉上接近默认图标，需打开原 PNG 对照确认，不要凭缩略图判定未生效。
- 部分图标以 **Activity 全名**而非包名命名，例如 `com.google.android.apps.photos.home.HomeActivity.png`、`com.android.contacts.activities.DialtactsActivity.png`。这类文件会被当成包名写进映射而失效，需在 `config/mappings.json` 的 `component_icons` 中显式绑定 `ComponentInfo{包名/Activity}`。

OPPO/ColorOS 改名应用（`com.coloros.*`、`com.heytap.*`、`com.oplus.*`）与锤子时代老包名（`com.android.*`、`com.meizu.*`、`com.huawei.*`）不同，通过 `config/mappings.json` 的 `aliases` 补别名；目前已补 17 条（计算器、日历、时钟、录音机、天气、文件管理、便签、翻译、相册、浏览器、音乐、应用商店、相机、麦当劳、大众点评、Gmail、云闪付）。

## 症状 C：IconPacker 只能加载 1024 个图标

`MuxiaoWF/IconPacker` 模板硬编码 `MAX_SLOTS = 1024`，按 ZIP 条目顺序只取前 1024 张，剩余丢弃。
**绕过方式**：不用它的模板，直接用 `scripts/build_iconpack.py` 调用 Android SDK `aapt2` / `d8` / `zipalign` / `apksigner` 从零编译标准图标包 APK；Android 本身没有 1024 上限，只有 ColorOS appfilter 的 4000 条上限。

## 症状 D：图标 App 自己的 logo 有一圈白边

ImageGen 生成的圆角图标方块外常带浅色背景，Android 再套圆角/圆形蒙版后露出白边。
用 `scripts/make_transparent_icon.py` 以圆角矩形蒙版把方块外区域 alpha 置 0，方块本身奶白材质保留；默认参数为实测比例（`--box 0.008,0.006,0.992,0.990 --radius 0.185`），可用 `--box 4,3,508,507 --radius 95` 这类绝对值微调。

## 症状 E：adb screencap 输出不是合法 PNG

某些 ColorOS 版本会在 PNG 数据前输出警告文本。`device_audit.py capture` 会自动查找 `\x89PNG\r\n\x1a\n` 魔数并剥离前置字节，再缩放保存。

## 症状 F：升级后图标不刷新、某些新加图标不出现

1. 每次重打包递增 `config/mappings.json` 的 `version_code`（当前 6），保持 `assets/momoicon.jks` 不变，否则无法覆盖安装。
2. 安装完成后在图标设置页切一次「默认 → MomoIcon → 应用」触发桌面重绘。
3. 用 `device_audit.py logs` 检查 `fully loaded:true` 与 `cache size` 是否增长。
