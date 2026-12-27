# ColorOS 第三方图标包内部机制（实测反编译结论）

验证环境：OPPO PGU110 / ColorOS 16 / Android 16；`adb` 37.0.1 无线调试，无需 root。
结论来自反编译 `/system/framework/oplus-framework.jar`、`/system/framework/oplus-services.jar`、桌面 `com.android.launcher`，以及 logcat 实证。

## 1. 图标包 APK 的必需结构

| 位置 | 作用 |
|---|---|
| `assets/appfilter.xml` | ColorOS 实际解析的映射表；`<item component="ComponentInfo{pkg/Activity}" drawable="pkg_with_underscores" />`；**硬上限 4000 条 `<item>`** |
| `res/xml/appfilter.xml` | `OplusIconPackManager` 以 `getIdentifier("appfilter","xml",pkg) > 0` 判定这是图标包，缺了不会出现在系统图标包列表 |
| `res/values/arrays.xml` 中 `theme_iconpack` / `icon_pack` | 字符串数组，项为 drawable 名（包名小写、`.` → `_`）；`getIconResMapFromXml` 缺此数组会报 `array id is 0` 并返回空映射 |
| `res/drawable-xxxhdpi/*.png` | 图标本体，文件名与数组项 / appfilter 的 `drawable` 属性同名，统一 192×192 |
| `AndroidManifest.xml` | 声明 `org.adw.launcher.THEMES`、`org.adw.ActivityStarter.THEMES`、`com.novalauncher.THEME`、`com.gau.go.launcherex.theme`、`com.oplus.fancyicon` 以兼容各桌面 |

映射匹配优先级：`ComponentInfo{包名/启动Activity}`（精确） > `ComponentInfo{包名/}`（包名级）。
精确 Activity 通过 `cmd package resolve-activity --brief <包名>` 从真机读取，不能凭空猜。

## 2. 三个真正的开关（按重要性）

1. **`Settings.System.key_ux_icon_config` 的 bit4–7（`theme`）**
   `OplusUXIconLoader.loadUxIcon()` 在 `theme == 5` 时直接跳过 `getDrawableForIconPackTheme()`，第三方图标包一个都不会生效。
   `theme == 5` 对应系统内置图标风格（材料/鹅卵石等）。**必须由用户在「设置 → 个性化定制 → 图标」页面点底部蓝色「应用」按钮**把 theme 切出 5；直接 `settings put` 修改该 long 值不会被 `system_server` 的主题状态同步。
2. **`Settings.System.launcher_iconpack`** = 图标包包名（如 `com.momoicon.pack`）。`icon_pack_name` 只是派生值，单独改它不会让桌面重绘。
3. **桌面图标缓存**：切换主题后系统映射表已加载，但已缓存的桌面图标未必立刻重绘。真机可靠方式：在图标设置页「默认 → 目标包 → 应用」切一次；升级 `versionCode` 会触发 `updateIconPackVersionCode`（缓存大小变化可在日志观察到）。

## 3. 关键 logcat 标志

| 日志 | 含义 |
|---|---|
| `OplusIconPackUtil: iconPackName:com.momoicon.pack` | 系统已选中该包 |
| `OplusIconPackUtil: loadResourcesFromXmlParser fully loaded:true` | `assets/appfilter.xml` 已完整解析（false = 超过 4000 条或解析中断） |
| `OplusIconPackUtil: getIconResMapFromXml cache size: N` | 映射表已加载的条目数 |
| `OplusIconPackUtil: getIconResMapFromXml array id is 0` | 缺少 `theme_iconpack` / `icon_pack` 数组 |
| `OplusIconPackUtil: getDrawableIconForPackage getDrawable id:...` | 映射命中 |
| `OplusIconPackUtil: getDrawableIconForPackage getDrawable id is 0, try mGenerateCache get null` + `OplusUXIconLoader: loadUxIcon drawable null, packageName = ...` | 该应用未命中映射（通常是图标集未收录） |
| `E/lqc: parsePackMapping-time` | 伴随一次映射解析，属于正常日志 |

## 4. 无线调试连接（无需root）

手机：「开发者选项 → 无线调试 → 使用配对码配对设备」，记下 `IP:端口` 与 6 位配对码；
另在无线调试主页面记下「IP 地址和端口」（连接端口通常与配对端口不同）。

```bash
adb pair <IP:配对端口>（按提示输入配对码）
adb connect 192.168.1.31:<连接端口>
```

## 5. 已知边界

- ColorOS 图标包只支持「一个包名/组件 → 一张静态 PNG」，不支持锤子 `dynamic_icons` 的日历跳号、时钟走针、天气动态效果；这些子目录只是逐帧零件。
- 系统主题/图标风格页面由 `com.oplus.uxdesign` 提供（如 `.icon.UxIconStyleActivity`），通过 shell 直接拉起可能被 OPPO 权限拦截，需用户手动点选。
- 图标版权归 Smartisan 及原整理者，仅建议个人使用。
