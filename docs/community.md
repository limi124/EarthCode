# 自建共享社区和官方模型

Earth Code 默认可单机运行。只有把客户端连到同一个共享服务，大家才能共同发帖和参与统计。仓库不提供公共服务地址、群号、账号或 API Key。

| 你想做的事 | 最少需要的配置 |
| --- | --- |
| 在本机使用个人模型 | 工作台「设置 → 自带 API」，无需社区账号 |
| 运营共享社区 | 运行独立社区服务，准备 HTTPS 地址和支持 TLS 的 SMTP 发信账号 |
| 查看用户面板 | 服务端配置管理员邮箱，在客户端用这个邮箱收验证码登录 |
| 展示 QQ 群号 | 在服务端填写 `EARTHCODE_QQ_GROUP`，重启后刷新社区页 |
| 提供官方模型 | 在服务端填写上游地址、模型和 Key。客户端选「官方模型」并登录 |

## 1. 准备独立服务

在服务器上安装 Python 3.11 和项目依赖。Windows 环境可沿用 [README](../README.md) 的锁定依赖，其他系统使用 `requirements.txt`。用独立的系统账号运行。不要把桌面的工作目录备份作为服务端数据库。

复制 [community.example.json](../community.example.json) 到仓库外的私人目录，命名为 `community.local.json`。文件是明文，只允许服务账号和维护者读取。不要修改并提交示例文件。配置也能通过同名环境变量注入，已有环境变量优先。以下几组字段可以分阶段填写。

**社区和邮箱**

- `RESEARCH_COMMUNITY_PUBLIC_ORIGIN` 填 HTTPS 根地址，例如 `https://community.example.org`，不带 API 路径。此处的域名仅为示例。
- `RESEARCH_SMTP_HOST` 和 `RESEARCH_SMTP_FROM` 必填。SMTP 使用直接 TLS，`RESEARCH_SMTP_PORT` 默认 465。发信服务需要登录时填写 `RESEARCH_SMTP_USER` 与 `RESEARCH_SMTP_PASSWORD`。
- `RESEARCH_COMMUNITY_ADMIN_EMAIL` 填维护者可收信的邮箱。管理员必须通过真实邮件验证码登录。本机显示的验证码不能取得管理权限。
- `EARTHCODE_QQ_GROUP` 填 5 到 12 位群号字符串，留空显示「筹备中」。配置后所有能访问社区的访客都能看到并复制群号。

**可选的官方模型**

以下三个字段全部留空时只启用社区。提供服务前请确认上游允许相应使用场景，并在供应商处设置费用上限。请勿把上游 Key 发到 QQ 群、客户端、GitHub 或日志中。

- `EARTHCODE_HOSTED_UPSTREAM` 填完整的 HTTPS Chat Completions 接口地址，例如 `https://api.example.org/v1/chat/completions`。
- `EARTHCODE_HOSTED_MODEL` 填上游实际模型名。使用支持工具调用的兼容模型。
- `EARTHCODE_HOSTED_KEY` 仅在独立服务进程中提供。桌面端只接收有效期 10 分钟的会话票据，账号登出后票据失效。上游响应完成后，网关将其转换成客户端需要的 JSON 或 SSE 格式。

| 配置 | 默认值 | 口径 |
| --- | ---: | --- |
| EARTHCODE_HOSTED_DAILY_LIMIT | 30 | 每账号每日请求数 |
| EARTHCODE_HOSTED_SITE_DAILY_LIMIT | 300 | 全站每日请求数 |
| EARTHCODE_HOSTED_PER_MINUTE | 6 | 每账号滚动 60 秒请求数 |
| EARTHCODE_HOSTED_MAX_CONCURRENT | 3 | 全站同时处理的请求数，每账号最多 1 个 |
| EARTHCODE_HOSTED_MAX_OUTPUT_TOKENS | 2048 | 单次上游输出的 Token 上限 |

每日额度在北京时间零点重置。一次任务或技能检索可能触发多次模型请求。已占用额度的转发即使失败也计次，因限额被拒绝的请求不计。面板只统计成功的官方调用及上游返回的用量，缺失用量按零记。额度以请求数为单位，无法换算成精确的账单。项目未实现收款或充值。

## 2. 启动共享服务

从项目根目录运行。示例中的配置路径与数据路径均需按实际环境替换。为服务器单独指定持久化数据目录，更新前备份 SQLite 数据库。

~~~sh
python scripts/workbench.py --community-only --port 8766 --community-config /etc/earthcode/community.local.json --data-dir /var/lib/earthcode
~~~

Windows 可以在 PowerShell 里使用以下形式，先在项目上级目录创建 `earthcode-private` 并存放配置。

~~~powershell
& .\.venv\Scripts\python.exe scripts/workbench.py --community-only --port 8766 --community-config ..\earthcode-private\community.local.json --data-dir ..\earthcode-private\data
~~~

服务仅监听回环地址。用 HTTPS 反向代理仅转发 `/api/community/` 前缀到 `127.0.0.1:8766`，保留 Host、Cookie 和 Authorization，允许 9 MB 请求体，模型请求等待时间需覆盖上游响应。不要代理桌面端 8765 端口。下面是一个 Caddy 配置示例。

~~~text
community.example.org {
    handle /api/community/* {
        reverse_proxy 127.0.0.1:8766
    }
    handle {
        respond 404
    }
}
~~~

目前适合单实例小规模试用。票据保存在进程内，重启会使已有票据失效。正式开放注册前，请先配置入口限流、发信额度、备份和内容治理流程，检查反向代理日志是否包含敏感字段。在你自己的环境完成真实邮件、上游模型和费用控制测试。

## 3. 连接客户端

只需要向用户提供共享社区的根地址。以下示例只影响当前 PowerShell 会话及其启动的进程。

~~~powershell
$env:RESEARCH_COMMUNITY_URL = 'https://community.example.org'
& .\.venv\Scripts\python.exe scripts/desktop.py
~~~

进入「地理社区」确认显示「共享社区」。首次登录时使用邮箱验证码注册。使用官方模型时打开「设置 → 官方模型」，核对运营方地址、账号和额度，再保存。切换后，当前任务资料、工具结果和上下文可能发给该服务及上游供应商。敏感任务建议另建对话。切回「自带 API」即可使用原有个人配置。

更换共享地址后需重新确认官方模型。服务不可用时不会自动切换到个人 Key。移除 `RESEARCH_COMMUNITY_URL` 并重启可返回本机社区。本机与共享社区的数据独立。

## 4. 运营和统计

用已验证的管理员账号进入「地理社区 → 用户统计」，或在「社区账号」中打开面板。普通成员没有该权限。截图中的数据来自隔离测试环境。

![用户统计面板，使用演示账号和模拟模型用量](dashboard.png)

- 注册人数按账号统计。近 7 天包含北京时间今天及此前 6 个自然日。活跃包含登录、修改资料、发帖、评论、点赞、问答处理、撤帖、审核或成功使用官方模型，纯浏览不计入。
- 发帖和评论按当前可见内容统计。贡献者是发布过可见帖子或评论的去重账号，GitHub 的提交和 PR 没有自动计入。旧数据库缺失的时间显示为「—」。
- 用户表可按昵称、单位或账号 ID 搜索。面板不显示登录邮箱、Key、提示词和模型回复。服务端数据库会保存登录邮箱、会话摘要、互动记录和官方模型请求的账号、时间、状态及 Token 数。个人 API 调用、纯本地用户与下载量不会进入面板。
- 成员可在「共建招募」里发起任务，注明复现步骤、所需帮助和对应的 GitHub Issue 编号。作者可将自己的问答标为已解决或重新打开。管理员可确认下架不合适的帖子，下架保留数据库记录，访客无法再读取帖子、预览和评论。

## 上线前检查

在两个独立浏览器配置或两台设备上分别登录管理员和普通账号。验证能看到同一篇招募帖，普通账号看不到管理入口。切换自带 API 后检查官方计数不变。最后用不涉及隐私的测试任务验证官方模型的调用计数和限额。

仓库的 [离线测试](guide.md#本地验证)使用模拟发信和模型响应，不会验证你的正式 DNS、HTTPS、SMTP 和模型供应商。
