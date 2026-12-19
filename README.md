# Earth Code

**本地 AI 地理科研工作台** · [快速开始](#快速开始) · [配置模型](#配置模型) · [进阶用法](docs/guide.md) · [使用许可](#使用许可)

导入一份 GeoTIFF，检查坐标系、预览地形，再导出论文插图。每条对话都有自己的输入图层、处理脚本和产出文件。你可以直接在地图画布上制图，也可以接入 OpenCode，让模型执行空间分析。

> **源码公开，非商业使用免费。** 本项目采用 [PolyForm Noncommercial 1.0.0](LICENSE)。商业用途请先确认许可范围，超出范围需联系作者另行授权。

![Earth Code 工作台展示合成 DEM、地形配色、等高线和导出控件](docs/workbench.png)

*图中为程序生成的演示地形，供试用制图功能。作者为抖音「地理小白」 · [@limi124](https://github.com/limi124)。*

## 快速开始

推荐 Windows 64 位和 Python 3.11。在 PowerShell 运行以下命令。也可以[下载源码 ZIP](https://github.com/limi124/EarthCode/archive/refs/heads/main.zip)，解压后在含有 README 的目录打开 PowerShell，从第三行开始执行。

~~~powershell
git clone https://github.com/limi124/EarthCode.git
cd EarthCode
py -3.11 -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip install -r requirements-win-py311.lock.txt
& $py scripts/desktop.py
~~~

下次启动可双击 `启动工作台.bat`。如需使用浏览器，运行 `& $py scripts/workbench.py --port 8765` 并打开 [本机工作台](http://127.0.0.1:8765/)。使用新终端时请重新设置上面的 `$py` 变量。

### 第一张图

1. 首次启动会打开「岷江流域地形示例」。选中「合成地形 DEM」，无需账号、模型或 API Key。
2. 在右侧「出图风格」里选「地形图集」，点「自定义」调整色带、等高线、标题和分辨率。
3. 选择 PNG、PDF 或 SVG，点「导出」。可在「产出文件」里再次下载。示例数据不适合作为真实研究结论的依据。

换用自己的数据时，点击「上传本地图层」。支持 GeoJSON、GeoPackage、KML、FlatGeobuf、单个 Shapefile 的 ZIP 和 GeoTIFF。单次上传上限为 48 MB，ZIP 解压后也受此限制。每次预览和导出使用当前选中的一个图层。

## 配置模型

只有 AI 对话等功能需要额外安装 [OpenCode](https://github.com/anomalyco/opencode)。将其可执行文件加入 PATH，或在启动前设置 `$env:RESEARCH_OPENCODE` 为可执行文件的完整路径。工作台「设置」提供以下方式。

| 方式 | 需要填写 |
| --- | --- |
| OpenCode 已有登录 | 在 OpenCode 完成登录，填写完整的 `provider/model` |
| 选择具体服务商 | 填写该服务商的模型名称和自己的 Key |
| 自定义兼容接口 | 填写模型名称、API Base URL 和服务所需的 Key。远程地址用 HTTPS，本机回环地址也支持 HTTP |

社区登录与模型使用相互独立。Earth Code 不提供模型额度，调用费用由所选服务商决定。可以先上传一个你有权处理的小型图层，再试试这条指令。

> 先检查当前图层的坐标系、范围和缺失值。把检查结果写入 summary.csv，把复现脚本和输出放在 artifacts 目录。说明使用的单位和统计口径。

**使用前请了解数据流向。** 工作台默认在本机 `.workbench/` 保存对话、图层、任务记录和社区数据。表单填写的 Key 以明文保存在该目录的 `secrets.json`。启用模型后，提示词、上下文和工具结果可能发往所选服务。智能体能执行本机命令，请只使用可信任务、文件和技能，避免把敏感资料发给外部服务。[数据与权限说明](SECURITY.md)

## 可以做什么

| 工作 | 入口 |
| --- | --- |
| 选定研究区，下载边界、OSM 矢量或高程，查看进度和重试 | 设置研究区、下载任务 |
| 调用 Google Earth Engine，或连接 QGIS 和 ArcGIS Pro | GEE 配置、GIS 连接 |
| 在不同对话中启用分析、出图、机器学习等技能 | 技能库，内置 5 个技能 |
| 运行可复现的空间分析、表格分析与模型评估 | [脚本示例和测试](docs/guide.md) |
| 在本机社区分享地图、提问和评论 | 地理社区，默认数据仅保存在本机 |

## 使用许可

适用 [PolyForm Noncommercial License 1.0.0](LICENSE)。许可允许非商业使用、修改和分发。教育机构、公共研究机构、慈善组织、公共安全或卫生组织、环保组织和政府机构的使用属于许可列明的允许用途，具体以[许可原文](https://polyformproject.org/licenses/noncommercial/1.0.0)为准。

分发时请附带许可条款或其网址，并保留 [NOTICE](NOTICE) 中的 Required Notice。超出许可范围的商业使用，请联系作者 [@limi124](https://github.com/limi124)（抖音「地理小白」）另行取得授权。第三方软件、模型、服务与数据各有自己的许可和条款。

欢迎通过 [Issues](https://github.com/limi124/EarthCode/issues) 反馈可复现的问题。提交前请阅读[贡献指南](CONTRIBUTING.md)，移除凭据、私人路径和研究数据。
