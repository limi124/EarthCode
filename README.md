<p align="center">
  <img src="docs/earth-code.jpg" width="100%" alt="Earth Code · 本地 AI 空间分析与制图工作台，封面为程序生成的合成地形">
</p>

<p align="center">
  <a href="https://github.com/limi124/EarthCode/actions/workflows/windows.yml"><img src="https://github.com/limi124/EarthCode/actions/workflows/windows.yml/badge.svg?branch=main" alt="Windows 自动测试"></a>
  <a href="version.json"><img src="docs/platform.svg" alt="v0.2.1 · Windows x64 · Python 3.11"></a>
  <a href="LICENSE"><img src="docs/license.svg" alt="PolyForm Noncommercial 1.0.0"></a>
</p>

<p align="center">
  <strong>简体中文</strong> · <a href="docs/README.en.md">English</a>
</p>

<p align="center">
  <a href="#快速开始"><strong>快速开始</strong></a>　·　<a href="docs/guide.md">分析示例</a>　·　<a href="#模型接入">模型接入</a>　·　<a href="docs/community.md">自建社区</a>　·　<a href="CONTRIBUTING.md">参与贡献</a>
</p>

**Earth Code** 把研究对话、地图和分析脚本放在同一个本地工作台。打开一份 GeoTIFF 就能看地形、调色带、导出论文插图。接入 [OpenCode](https://github.com/anomalyco/opencode) 后，还可以用自然语言调用 GIS 工具，在同一条对话里保留输入、脚本和结果。

![工作台实机截图。左侧管理数据和研究对话，中间讨论分析任务，右侧预览地图并导出成果。](docs/workbench.png)

## 快速开始

**第一张图无需模型，也无需注册。** 准备 Windows 64 位和 Python 3.11，在 PowerShell 中运行以下命令。也可以[直接下载源码](https://github.com/limi124/EarthCode/archive/refs/heads/main.zip)，解压后在含有 README 的目录从第三行开始运行。

~~~powershell
git clone https://github.com/limi124/EarthCode.git
cd EarthCode
py -3.11 -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip install -r requirements-win-py311.lock.txt
& $py scripts/desktop.py
~~~

首次打开会显示 [8 步新手引导](docs/onboarding.png)。用左右方向键翻页，按 Esc 跳过。完成或跳过后，同一工作目录不会再次自动弹出。随时可以在侧栏顶部的「使用教程」中查阅操作说明或重看引导。

在「岷江流域地形示例」里选中 **合成地形 DEM**。试着切换右侧的「出图风格」，再点「自定义」调整等高线、色带和分辨率。下次启动可双击 `启动工作台.bat`。

| 学术白底 · Viridis | 蓝色等高 · Blues | 暗色科研 · Magma |
| :---: | :---: | :---: |
| ![Viridis 渲染](docs/dem-paper_clean.png) | ![蓝色等高线渲染](docs/dem-blue.png) | ![Magma 渲染](docs/dem-dark.png) |

同一份合成高程数据，三种工作台实际输出。图中数值仅供演示。可导出 **PNG、PDF、SVG**，也可以从对话的「产出文件」重新下载。

<details>
<summary><strong>用浏览器启动，或导入自己的数据</strong></summary>

在项目目录运行以下命令，打开 [本机工作台](http://127.0.0.1:8765/)。如需另外存放工作数据，可追加 `--data-dir` 和本机目录路径。

~~~powershell
& .\.venv\Scripts\python.exe scripts/workbench.py --port 8765
~~~

点击「上传本地图层」。支持 GeoTIFF、GeoJSON、GeoPackage、KML、FlatGeobuf 和包含一个 Shapefile 的 ZIP。单次上传上限 48 MB，ZIP 解压后也受此限制。单次预览和导出使用选中的一个图层。

</details>

## 从研究区到成果

| 工作环节 | 在 Earth Code 里做什么 | 参考 |
| --- | --- | --- |
| 准备数据 | 选定研究区，下载行政区边界、OSM 要素或高程，查看进度和重试 | [下载队列](scripts/workbench_downloads.py) |
| 空间分析 | 检查坐标系，执行重投影、缓冲、裁剪、空间连接和分区统计 | [本地分析示例](docs/guide.md#本地分析示例) |
| 遥感与桌面 GIS | 按需连接 Google Earth Engine、QGIS 和 ArcGIS Pro | [连接指南](docs/guide.md#可选连接) |
| 制图与建模 | 调整专题图，分析表格数据，比较回归与分类结果 | [制图脚本](scripts/figures.py) · [建模脚本](scripts/analyze.py) |
| 复现研究 | 保存输入快照、脚本、成果和任务记录，按任务 ID 核对和重跑 | [任务指南](docs/guide.md#可复现任务) |

**试一个能手算验证的小实验。** 五个样点落在两个相邻区域附近。边界上的点会被重复统计吗？运行[空间连接示例](docs/guide.md#本地分析示例)，检查三个唯一归属点、一个边界点和一个区域外点，再用自己的数据替换示例。

## 模型接入

AI 功能需要在本机安装 [OpenCode](https://github.com/anomalyco/opencode)。让 `opencode` 在 PATH 中可用，或把环境变量 `RESEARCH_OPENCODE` 设为可执行文件的完整路径。打开「设置」选择模型来源。

| | 自带 API · 默认 | 官方模型 · 可选 |
| --- | --- | --- |
| 谁提供服务 | 你选择的模型服务商或本地接口 | 所连接的共享社区运营方 |
| 如何启用 | 已有 OpenCode 登录、个人 Key 或兼容接口 | 核对服务地址，用邮箱验证登录 |
| 如何统计 | 社区不统计个人 API 调用 | 可查看个人每日额度，管理员可见官方模型用量 |

源码版默认使用本机社区，未预置公共服务器或模型密钥。两种来源可以手动切换，个人配置保留在本机。官方模型需由运营方[配置并启用](docs/community.md)。

<details>
<summary><strong>配置模型 ID、接口地址与第一条研究指令</strong></summary>

- **OpenCode 登录**　填写已登录服务的完整 `provider/model`。
- **选择服务商**　填写供应商提供的模型名和个人 Key。
- **兼容 OpenAI 的接口**　填写模型名、API Base URL 和接口要求的 Key。远程地址使用 HTTPS，本机回环地址支持 HTTP。

上传一份允许模型处理的图层，然后试试这条指令。

> 检查当前图层的坐标系、范围和缺失值。把检查结果写入 summary.csv，将复现脚本和输出放在 artifacts 目录，说明使用的单位和统计口径。

</details>

> [!IMPORTANT]
> 表单填写的 Key 默认以明文保存在本机 `.workbench/secrets.json`。智能体可以运行本机命令。提示词、上下文和工具结果可能发送给所选服务及其上游。使用敏感数据前，请阅读[数据与权限说明](SECURITY.md)。

## 社区与贡献

地理社区支持分享地图、技术答疑、点赞和发布共建招募。连接同一共享服务的成员可以协作，本机帖子不会自动上传。**QQ 交流群正在筹备**，群号配置后可在社区页复制。

| [地理社区](docs/community.png) | [管理员面板](docs/dashboard.png) |
| :---: | :---: |
| ![作品、答疑和招募入口](docs/community.png) | ![用户明细、七日趋势和官方调用统计](docs/dashboard.png) |

两张截图均使用隔离测试数据。管理员可查看注册、活跃、发帖、评论和官方模型用量。部署方式与统计口径见[运营指南](docs/community.md)。

**第一次参与？** 可以从验证一份合成数据、补充教程或复现一条报错开始。请在 Issue 中认领任务，让后来的参与者知道进展。

[报告问题](https://github.com/limi124/EarthCode/issues/new?template=bug.md)　·　[发起共建](https://github.com/limi124/EarthCode/issues/new?template=contribution.md)　·　[贡献指南](CONTRIBUTING.md)　·　[本地测试](docs/guide.md#本地验证)

## 使用许可

Earth Code 采用 [PolyForm Noncommercial 1.0.0](LICENSE)，源码公开，允许非商业使用、修改和分发。教育机构、公共研究机构等享有许可列明的适用范围。分发时请附上许可条款或其网址，并保留 [NOTICE](NOTICE) 中的 Required Notice。

超出许可范围的商业使用请联系作者 [@limi124](https://github.com/limi124)（抖音「地理小白」）另行取得授权。第三方软件、地图数据、模型和服务遵循各自的条款。
