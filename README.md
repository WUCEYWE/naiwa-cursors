# 奶蛙鼠标光标套装（Windows）

一套 17 个指针状态的可爱「奶蛙」鼠标光标，可直接在 Windows 10 / 11 上安装替换系统指针，附 1024px 透明底设计母版，方便二次创作。

![17 状态总览](./总览.png)

## 特点

- 17 个 `.cur` 与 Windows 11「设置 → 辅助功能 → 鼠标指针与触控」中的 17 个指针角色一一对应
- 每个 `.cur` 内嵌 32 / 48 / 64 / 128 / 256 五档 32bpp 图像，热点按档位等比缩放
- 全部 17 个文件已用 Windows `LoadImageW` 实际加载验证通过
- 含 1024px 母版与热点表，改图后可按表重新导出，不用重新对位

## 安装（二选一）

**方式 A：inf 安装**

1. 右键 `右键安装.inf` → 安装
2. 打开「鼠标属性 → 指针 → 方案」，选择 `NaiwaCursors`，点应用

**方式 B：脚本安装**

双击 `双击安装.bat`，脚本会把光标复制到 `%LOCALAPPDATA%` 并刷新系统光标。

恢复默认：鼠标属性 → 指针 → 方案改回「Windows 默认」即可。

## 重新生成光标

修改 `manifest.json` 的热点或替换 `cursor_assets/masters/*.png` 母版后，用下面的命令重新生成 17 个 `.cur`：

```powershell
python generate_cursors.py --force
```

`--force` 表示允许覆盖项目根目录已有的 `.cur`；确认只想检查配置与现有文件是否一致时，用：

```powershell
python generate_cursors.py --check
```

脚本依赖 Pillow（`python -m pip install Pillow`），会按 `manifest.json` 中的 `static_cur_sizes` 和 `hotspot_256` 生成对应的多尺寸 32bpp CUR。也可以 `--output <目录>` 生成到别处，或 `--sizes 16,32,48,64,128,256` 临时指定尺寸档位。

## 文件说明

| 路径 | 说明 |
| --- | --- |
| `*.cur` | 17 个可安装光标 |
| `cursor_assets/masters/*.png` | 1024px 透明底设计母版 |
| `manifest.json` | 主题规格、17 状态命名与热点表 |
| `状态映射表.csv` | 逐状态对照表，可直接用 Excel 打开 |
| `总览.png` | 17 状态视觉总览，红色十字为热点位置 |
| `双击安装.bat` / `install-cursors.ps1` | 一键安装脚本 |
| `右键安装.inf` | 右键安装方案注册 |
| `generate_cursors.py` | 从母版与 manifest 重新生成/校验 CUR 的脚本 |

## 热点口径

- 箭头 / 指向类：取符号尖端
- 蓝环 / 禁止符 / 准星类：取符号中心
- 向上箭头：取顶端
- 定位针：取针尖
- 其余：取符号中心

改热点只需编辑 `manifest.json` 或 `状态映射表.csv` 后重新转换，母版不必重画。

## 注意

部分浏览器、游戏和专业软件会自行绘制光标，个别界面不显示系统主题属于软件自身机制，与主题包无关。
