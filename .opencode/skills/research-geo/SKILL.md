---
name: research-geo
description: 基础地理分析，包括矢量叠加、缓冲、空间连接、分区统计和专题图。
---

- 使用 GeoPandas、Shapely 与 pyproj 处理矢量，按任务添加 Rasterio 处理栅格。
- 检查坐标系、几何类型、空和无效几何。投影转换和给未知坐标赋 CRS 是不同操作。距离和面积计算先选合适的度量坐标系，并记录单位。
- 明确空间连接谓词以及边界、一对多、无匹配处理口径。记录输入和输出要素数，核对汇总守恒。
- 附带结果图层、统计表和地图。题目涉及经纬度预测时，评估随机划分可能带来的空间泄漏。
- 本地可调用 `scripts/geo.py --help`。本机 QGIS 工程用 `qgis-desktop`。已保存的 ArcGIS Pro `.aprx` 用 `arcgis-pro`，Portal 和 Web 要素层用 `arcgis-web`。检查当前工具和许可，不可用时告知用户再切换引擎。仅操作获准的工程和路径。
