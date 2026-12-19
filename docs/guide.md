# Earth Code 使用指南

回到 [README](../README.md)。以下 PowerShell 命令在项目根目录运行，使用快速开始里创建的 Python 3.11 环境。

~~~powershell
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
~~~

## 本地分析示例

下面的流程不需要模型。先运行内置示例，核对空间连接，再对两个合成区域做 40 米平面缓冲。这里使用米制投影 EPSG:32650，处理自己的数据时请根据研究区选择合适的坐标系。

~~~powershell
& $py scripts/demo.py --out outputs/demo
Get-Content outputs/demo/geo.json
& $py scripts/geo.py buffer outputs/demo/zones.gpkg --crs EPSG:32650 --meters 40 --out outputs/buffer
~~~

五个示例点中，三个只属于一个区域，一个在公共边界上，一个在区域外。查看 `geo.json` 的 `assigned`、`ambiguous` 和 `outside` 字段，分别应为 3、1、1。边界点没有计入任一区域的单独点数。

也可以用随附的 CSV 检查字段并绘制直方图。

~~~powershell
& $py scripts/analyze.py explore samples/groups.csv --out outputs/profile
& $py scripts/figures.py samples/groups.csv --panel 'hist,value' --interactive --out outputs/charts
~~~

`scripts/analyze.py` 还支持 Excel、Parquet 和 SQLite，提供分类、回归、已保存模型推理及随机、时间、分组和空间切分。请只加载可信来源的模型文件。

## 可复现任务

~~~powershell
& $py scripts/research.py demo --wait
& $py scripts/research.py history
~~~

每次执行都会在 `outputs/runs/<任务ID>/` 下保存输入快照、成果目录、执行日志和 `run.json`。使用 `status <任务ID>` 查看记录，`rerun <任务ID> --wait` 会核对输入摘要并创建新任务。使用 `run` 启动模型任务前先配置 OpenCode 登录，命令行不会自动读取工作台表单中的 Key。详细参数见 `scripts/research.py run --help`。

## 可选连接

| 功能 | 配置说明 |
| --- | --- |
| 本机与远程计算 | 把 `compute.example.json` 复制为 `compute.local.json`。SSH 使用自己的 OpenSSH 主机别名。提交前先运行 `scripts/compute.py plan --help` 查看预算、输入与运行参数。 |
| Google Earth Engine | 运行 `& $py -m pip install -r requirements-gee.txt`，重启工作台，在「GEE 配置」中填写有访问权限的项目 ID 并完成登录验证。 |
| QGIS | 启动与项目配置匹配的 [QGIS MCP 插件](https://github.com/nkarasiak/qgis-mcp)，默认端口 9876。客户端使用 uvx，版本定义在 `scripts/integrations.py`。 |
| ArcGIS Pro | 选择已获许可的 ArcPy Python 与允许访问的目录。控制当前窗口另需兼容的本机插件。先在测试工程里验证连接。 |
| 技能库 | 按对话启用技能，可导入经过检查的 SKILL.md 或 ZIP。从 GitHub 查找技能需本机安装 GitHub CLI，并用自己的账号登录。 |
| 社区 | 默认使用本机数据库和本机显示的验证码。共享社区、官方模型、QQ群和管理员配置见[自建指南](community.md)。 |

脚本模式的 GIS 设置可以从 `integrations.example.json` 复制为 `integrations.local.json`，只启用需要的连接。工作台提供「GIS 连接」面板，发送 `/gis` 可检测本机配置。下载边界、路网和高程时请核对数据来源、时间、坐标系和适用范围。项目调用的数据源包括阿里云 DataV、OpenStreetMap、AWS Terrain Tiles 和 Earth Engine。数据许可和署名要求按各来源执行。

## 本地验证

~~~powershell
& $py scripts/desktop.py --check-only --data-dir outputs/desktop-check
& $py tests/check_local_workbench.py
& $py tests/check_community_admin.py
& $py tests/check_official_gateway.py
& $py tests/check_shared_hub.py
& $py tests/check_p0_downloads.py
& $py tests/check_spatial_downloads.py
& $py tests/accept_ssh_contract.py
& $py tests/accept_local.py
~~~

这些检查覆盖本地启动、地图预览和导出、模型配置与密钥隔离、社区登录前后的任务提交与重试、下载恢复、图层去重、空间分析、模型训练、任务重跑和技能变更回滚。对话、SSH 传输及在线数据源使用替身或本地样例。完整分析测试比其他测试耗时更长。

`tests/check_p0_http.py` 需要在线行政区数据服务，`tests/accept_mcp.py` 需要对应 GIS 环境或网络服务。执行前请检查相关配置，使用独立的测试工程。
