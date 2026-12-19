![Earth Code](earth-code.jpg)

## A local workbench for geospatial research and cartography

[简体中文](../README.md) · [Quick start](#quick-start) · [Analysis examples](guide.md) · [Community setup](community.md) · [Contributing](../CONTRIBUTING.md)

Open a GeoTIFF, adjust the elevation colors and contour lines, then export a map as PNG, PDF or SVG. Each conversation keeps its own input layers, scripts and results. You can make your first map without an account, a model or an API key.

![Earth Code displaying a synthetic elevation model with contour lines, a color scale and export controls](workbench.png)

## Quick start

On 64-bit Windows, install Git and Python 3.11, then run these commands in PowerShell.

~~~powershell
git clone https://github.com/limi124/EarthCode.git
cd EarthCode
py -3.11 -m venv .venv
$py = (Resolve-Path .\.venv\Scripts\python.exe).Path
& $py -m pip install -r requirements-win-py311.lock.txt
& $py scripts/desktop.py
~~~

The interface is in Chinese. The [eight-step tour](onboarding.png) opens on first use. Use the arrow keys to navigate or Esc to skip. Open **使用教程** at the top of the sidebar to replay it or browse the local instructions.

Select **合成地形 DEM** (synthetic terrain), choose **地形图集** (terrain atlas) and click **导出** (export). The sample terrain is for practice only.

## Working with your data

Import GeoTIFF, GeoJSON, GeoPackage, KML, FlatGeobuf or a zipped Shapefile. Each upload is limited to 48 MB, including the expanded contents of a ZIP. Preview and export work on one selected layer at a time.

Define a study area to download boundaries, OpenStreetMap features or elevation data. The [analysis guide](guide.md) covers reproducible scripts, spatial joins, buffers and optional connections to Google Earth Engine, QGIS and ArcGIS Pro.

## Optional AI assistance

Install [OpenCode](https://github.com/anomalyco/opencode) locally and add it to your PATH. Under **设置** (settings), choose how to connect.

| Mode | How it works |
| --- | --- |
| **自带 API** · Personal, the default | Use an existing OpenCode login, your provider key or an OpenAI-compatible endpoint. No community account is required. |
| **官方模型** · Community-hosted | Connect to a shared community that offers a model, verify your email and confirm the service address and request limits. |

Earth Code keeps your personal settings when you switch modes. It never switches providers automatically. The repository includes no public server address or model credentials.

**Data and permissions.** The workbench stores project files under `.workbench/` by default. Keys saved through the form are stored in plain text in `.workbench/secrets.json`. The agent can run local commands. Prompts, context and tool outputs may reach the selected service and its upstream provider. [Review data handling](../SECURITY.md) before working with sensitive files.

## Community

Community posts stay local by default. Teams can [host a shared community](community.md) to showcase maps, answer questions and recruit collaborators. Verified administrators can moderate posts, track activity and see each account’s use of the community-hosted model. To report a reproducible issue or submit a change, see [Contributing](../CONTRIBUTING.md).

## License

Earth Code is source-available under the [PolyForm Noncommercial License 1.0.0](../LICENSE). Include the license terms or their URL and the [required notice](../NOTICE) when redistributing the software. For commercial use outside the license, contact [@limi124](https://github.com/limi124).
