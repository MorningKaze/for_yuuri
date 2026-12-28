# astrbot-plugin-for-yuuri  

一款为可爱的尤莉量身定制的 AstrBot 插件 / A plugin tailored for the adorable Yuuri.

当前版本：v1.2.19。更新记录见 [CHANGELOG.md](CHANGELOG.md)。

> 本插件专为 [AstrBot](https://github.com/AstrBotDevs/AstrBot) 开发，目前包含 MC百科搜索、osu! 查询、猫猫图、Minecraft 服务器状态查询等功能。

## 每日游戏报告

在服务器创建 C:\GameReports\inbox，插件配置「每日游戏报告 · QQ 群号」只填数字群号。单个 OneBot 机器人自动识别，多个时另填目标平台实例 ID，保存并重载。留空关闭。先发文字，再以一条 QQ 合并转发展示 MAA 和 AALC 结束窗口。截图随 JSON 保存，窗口不可用时标明缺图。每 5 秒检查一次，发送后移入同级 archive。发送失败稍后重试，平台接收不代表群成员已读。
本机复用 HomeServer 配置和已加载的 deployer 身份。上传失败保留在 outbox，下次运行自动补发，也可运行 daily.ps1 -Flush。-Check 不上传。

## 功能列表

| 指令 | 功能 | 说明 |
| --- | --- | --- |
| `/s 关键词` | MC百科搜索 | 搜索 MC百科中的 Mod、整合包、物品等条目，并优先展示整合包结果。 |
| `/osu` | osu! 帮助 | 查看 osu! 相关子命令。 |
| `/osu bind xxx` | 绑定 osu! ID | 将当前 QQ/用户 ID 与 osu! ID 绑定。 |
| `/osu unbind` | 解绑 osu! ID | 解除当前用户的 osu! 绑定。 |
| `/osu profile` | 查询 osu! 档案 | 查询已绑定用户的 osu!std 基本信息。 |
| `/osu recent` | 查询最近游玩 | 查询最近 24 小时内的游玩记录，并渲染为图片。 |
| `/meow` | 猫猫图 | 从 TheCatAPI 获取一张猫猫图并发送。 |
| `/list` | 服务器列表 | 查看数据库中已配置的 Minecraft 服务器。 |
| `/list 服务器名` | 服务器状态 | 查询指定 Minecraft 服务器在线状态，并渲染为图片。 |
| `/mc online 服务器名` | 在线名单 | 查看指定服公开的玩家样本。 |
| `/mc find 游戏名` | 跨服查人 | 在四个服的样本中查找游戏名。 |
| `/mc me`、`/mc where` | 我的账号 | 查看全局绑定、跨服查自己。 |
| `/mcbind init`、`add`、`del` | 管理员 | 初始化、绑定或解绑正版游戏名。 |
| @机器人申请物品 | 物品申请 | 模型理解代称，按原版物品库核对并追问。 |
| `/approval` | 管理员 | 初始化、查询及单次审批。 |
| `/testdb` | 数据库测试 | 测试 SQL Server 连接并列出 `serverTable` 中的服务器。 |
| `/helloworld` | 示例指令 | AstrBot 插件模板保留的示例指令。 |

## 功能说明

### Minecraft 运维

授权管理员可说“给 Steve 开 OP”或“收回 Steve 的 OP”。授予需玩家在线，撤销可离线。OP 持续有效，直到撤销；只影响所选游戏服。

AstrBot 控制台按服名记录实际 RCON 命令和返回结果，游戏规则修改、回读分行显示。名单仅记人数，群内不显示调试信息。

管理员可直接问游戏规则或修改开关、整数，例如“蜜蜂服玩家睡眠百分比调成 0%”。缺值时 90 秒内再次 @机器人补充。只接入 BEE 时可省略服名；多服请点名，未接入的服不会转到 BEE。可选接入同机 neh、ssibalnh、susy：在插件面板为各服填写独立 RCON 端口与密码，共用原授权。重启与物品发放仍仅 BEE，游戏规则按 Java 1.21.1，旧版以实际支持为准。

授权管理员在授权群直接 @机器人，用自然语言操作蜜蜂服。支持查在线、难度、游戏时间，调整难度、天气和时间，保存世界、清理掉落物、同维度传送和重启。沿用已启用的 RCON 配置。清理默认覆盖全部维度已加载的掉落物，可指定维度；传送须明确游戏名及三个整数坐标，不检查落点。保存不是备份。

重启依赖 HomeServer 允许执行 commands/bee_restart.ps1、同一个 Java 进程监听 23333 和 25575，且 C:\MC\BEE\start-BEE.bat 能独立启动。先保存并公告，10 秒后正常停服，等旧进程退出再启动。首次请在维护窗口测试，若未恢复，确认旧进程已退出再手动启动。

### MC百科搜索 `/s`

示例：

```text
/s GTNH
/s 工业时代2
```

搜索逻辑：

- 会先搜索 MC百科整合包结果。
- 再搜索普通结果。
- 自动合并并去重。
- 优先显示整合包 `/modpack/`。
- 当前会保留 `/class/`、`/modpack/`、`/item/` 结果。
- 会过滤教程 `/post/` 和分类页 `/class/category/`。

### osu! 查询 `/osu`

示例：

```text
/osu bind your_osu_id
/osu profile
/osu recent
/osu unbind
```

`/osu recent` 会调用 osu! legacy API 获取最近游玩记录，并使用 800 × 568 的 HTML 卡片展示成绩。

模板位置：

```text
resources/templates/osu_recent.html
```

> 注意：目前仅支持 osu!std，且 recent 数据来自 osu! legacy API 的最近 24 小时记录。

### 猫猫图 `/meow`

示例：

```text
/meow
```

会调用 TheCatAPI 获取一张随机猫猫图，并以一条消息链发送文字和图片。

### Minecraft 服务器查询 `/list`

示例：

```text
/list
/list BEE
```

`/list` 会列出数据库中已配置的服务器名。

`/list 服务器名` 会通过 Minecraft Server List Ping 协议查询服务器状态，并渲染为图片。

模板位置：

```text
resources/templates/mc_server_status.html
```

当前服务器状态查询包含：

- 服务器名
- 地址
- 在线人数 / 最大人数
- 版本名称
- 玩家 sample 列表，如果服务器公开
- 服务器 favicon，如果服务器返回

> 已按当前需求移除 RCON 查询逻辑。由于高版本 Minecraft 服务器可能匿名化或隐藏玩家 sample，因此有时只能显示在线人数，无法显示具体玩家名。

### Minecraft 玩家与绑定 `/mc`、`/mcbind`

首次使用或从旧版升级时，由 AstrBot 管理员在群聊或私聊执行 /mcbind init。只在首次建表时合并旧记录：同一对跨服重复只算一次；一对多或多对一均跳过，管理员核实后手动补绑。重复初始化不会恢复已解除的绑定。
管理员核对归属后使用 /mcbind add QQ号 Steve，也可把 QQ号 换成真实 @群成员。解绑用 /mcbind del QQ号 Steve。一个 QQ 对应一个正版游戏名，所有服通用。只用于查询，不验证 UUID 或账号所有权；改名需解除后重新绑定。

用 `/mc me` 查看绑定，再用 `/mc where` 查自己。也可直接用 `/mc online BEE` 或 `/mc find Steve`，无需绑定。群内查询会显示游戏名。示例的 / 可替换为机器人实际指令前缀。

启用支持工具调用的对话模型和 yuuri_mc_status 后，可问「蜜蜂服现在有多少人在线？」。支持 BEE（蜜蜂服、蜂服、蜜蜂空岛）、neh、ssibalnh、susy。仅查询响应状态和人数，不判断玩家身份。 启用 yuuri_mc_players 后可问「蜜蜂服有谁」「我在哪个服」。Ping 样本不一定完整，没找到不代表离线。

### 群内物品申请与审批

管理员首次使用执行 `!approval init`，已有审批表无需重复初始化。使用当前会话的聊天模型，不再需要启用 yuuri_item_request 工具。仅在 OneBot 群聊（aiocqhttp）启用。玩家先绑定游戏名，再 @机器人说「给我一组小黑珍珠」。进入模型回复流程的群内唤醒消息会先单独解析本人正文及草稿；普通对话还会继续原模型调用，因此会增加请求量和等待时间。

物品理解规则随插件一起更新，无需在 AstrBot 另装 Skill。比如「给我几个瓶子装水」应识别为玻璃瓶并追问数量；即使候选全错，也可以说「都不是，是玻璃瓶」纠正，已有数量保留。

「给我一组橡木」需要先确认原木、六面树皮的橡木或木板。仅本人明确索要才可新建申请，旁人解释不算申请；物品、数量或单位不明确时先保存个人草稿，每轮回答可只补一项。例如「给我来几个做附魔台用的钻石」→ 追问数量 →「来10个」；给出配方不等于指定数量。原玩家在同群 5 分钟内引用机器人向自己发出的最新追问或再次 @机器人回答「砍树那个」。通过 QQ 消息 ID 核对引用；如适配器没返回消息编号，请直接 @ 机器人补充。草稿按机器人、群、发送者隔离，重载后清空。按物品默认堆叠数换算，每单最多 64 个；不支持模组物品及自定义组件，未启用 RCON 时只演练，裸数字按个计算；“发个圆石”按 1 个理解，“发几个圆石”仍需补数量。

管理员在同群 5 分钟内引用机器人发出的申请，用自己的话表达决定。当前会话模型结合原申请理解回复，暂缓或改数量不会触发发放。群内不显示单号，后台日志保留。消息关联在内存中，插件重载后需重新申请。

数据：Java 1.21.1 的 [注册表](https://github.com/misode/mcmeta/tree/1.21.1-registries/item)、[组件](https://github.com/misode/mcmeta/tree/1.21.1-summary/item_components)及该版本游戏语言数据。按 ID 存储中文名、英文名、区分重名的标签和堆叠上限。空气与实验性收纳袋不接单。

### BEE RCON 配置（真实发放默认关闭）

1. 仅在受保护的 AstrBot 管理界面打开插件 → ForYuuri → 配置 → BEE RCON。保持 enabled 关闭。填写机器人 QQ、授权群号、管理员 QQ、原有固定玩家 QQ、正版游戏名和已核对的 UUID；密码由用户在本机面板填写。配置可能明文落盘，限制配置及备份的访问，不截图、不提交仓库。不修改启动脚本或环境变量。
2. 本版固定连接同机 127.0.0.1:25575，固定 BEE，支持原版常用物品，一次 1–64 个；不含命令方块、刷怪蛋、需指定效果的药水等。回环连接不等于服务端只监听回环；须由总控另行确认防火墙对 IPv4、IPv6 外部入站的限制。依赖 rcon==2.4.9 应装在 AstrBot 使用的解释器中。
3. 保持开关关闭，授权群中由兼具 AstrBot 管理员与配置授权的账号执行 `!approval check`。身份不匹配时逐项说明未读取、格式错误或与消息不符，不回显号码。全部匹配后只调用 list uuids，不需要建表，不输出玩家名单或凭据。正常返回只代表进程内连接可用，不代表真实发放已验收。
4. 已启用的 BEE 授权群沿用原配置。管理员核对后绑定的其他在线玩家可直接申请，从在线名单取得 UUID，发放前再次核对。固定玩家保留原配置校验。按 QQ 引用定位，不根据聊天正文或编号批准实单。模拟单不会转成实单。

## 项目结构

```text
ForYuuri/
├─ main.py                         # AstrBot 插件入口与命令注册
├─ metadata.yaml                   # AstrBot 插件元数据
├─ README.md
├─ LICENSE
├─ logo.png
├─ _conf_schema.json               # AstrBot 可视化配置 Schema
├─ skills/minecraft-items/         # 模型理解物品用途与纠正的规则
├─ commands/                       # 指令业务逻辑
│  ├─ __init__.py
│  ├─ mcmod_search.py              # MC百科搜索
│  ├─ meow.py                      # 猫猫图
│  ├─ osu.py                       # osu! 查询与绑定
│  ├─ item_intent.py               # 结构化意图解析
│  ├─ item_requests.py             # 原版候选与待确认状态
│  ├─ delivery.py                  # 可选单服 RCON 发放
│  ├─ approval_intent.py           # 管理员引用语义判断
│  ├─ approval_replies.py          # QQ 引用与申请对应关系
│  ├─ approval.py                  # 审批分流
│  ├─ mc_players.py                # 玩家查询与全局绑定
│  └─ server_list.py               # Minecraft 服务器状态查询
├─ utils/
│  ├─ __init__.py
│  └─ sql_ops.py                   # SQL Server 数据库操作
└─ resources/
   ├─ items/                       # 版本化原版索引
   └─ templates/
      ├─ osu_recent.html           # osu! recent 图片模板
      └─ mc_server_status.html     # Minecraft 服务器状态图片模板
```

## 依赖与环境

### 基础环境

- AstrBot
- Python 3.10+，建议与 AstrBot 运行环境保持一致

### Python 依赖

本插件大部分网络请求使用 Python 标准库。

数据库功能需要：

```powershell
pip install pyodbc
```

### SQL Server / ODBC Driver

数据库工具使用 `pyodbc` 连接 SQL Server，需要运行环境安装 Microsoft ODBC Driver for SQL Server。

当前数据库连接配置通过 AstrBot 插件配置管理，配置 Schema 位于：

```text
_conf_schema.json
```

首次加载插件后，AstrBot 会根据该 Schema 在管理面板中生成可视化配置项，并在 `data/config/` 下生成对应插件配置文件。

默认配置为：

```text
server: localhost
port: 1433
database: forYuuri
username: 空
password: 空
driver: ODBC Driver 17 for SQL Server
trust_server_certificate: true
```

如你的机器安装的是其他版本驱动，例如 `ODBC Driver 18 for SQL Server`，请在 AstrBot 插件配置页面修改 `database.driver`。

## 数据库表

插件会在需要时调用 `SqlOps.create_tables()` 创建以下表：

### `osuTable`

用于 osu! 绑定。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | `VARCHAR(32)` | osu! ID，主键 |
| `qq` | `VARCHAR(32)` | QQ/用户 ID |

### `serverTable`

用于 Minecraft 服务器列表。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `name` | `VARCHAR(32)` | 服务器名，主键 |
| `ip` | `VARCHAR(400)` | 服务器地址，例如 `example.com:25565` |
| `rcon_port` | `VARCHAR(32)` | 历史字段，目前 `/list` 不再使用 RCON |

### `dbo.yuuriApproval`

按机器人和群隔离，记录申请编号、申请人、消息编号、游戏名、物品、数量、决定、审批人和 UTC 时间。到期状态按查询时间计算。

### `dbo.yuuriMcAccount`

QQ 号 `qq` 为主键，游戏名 `player` 唯一且不区分大小写，不存服务器。旧表 `dbo.yuuriMcBinding` 保留，不再写入。

### `vtbTable`

从旧版功能迁移保留。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `uid` | `INT` | VTB UID |
| `islive` | `BIT` | 是否直播中 |
| `groupid` | `BIGINT` | 群号 |

## 配置说明

本插件已接入 AstrBot 插件配置系统，配置定义文件为：

```text
_conf_schema.json
```

AstrBot 会在载入插件时自动解析该文件，并在管理面板中提供可视化配置。当前可配置项包括：

### `osu`

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| `osu.api_key` | osu! legacy API key，用于 `/osu profile` 和 `/osu recent` | 空 |
| `osu.user_agent` | 请求 osu! API 时使用的 User-Agent | `yuuri` |

> 如果不配置 `osu.api_key`，osu! 查询相关功能无法正常调用 osu! API。

### `cat_api`

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| `cat_api.api_key` | TheCatAPI API key，用于 `/meow` | 空 |
| `cat_api.user_agent` | 请求 TheCatAPI 时使用的 User-Agent | `yuuri` |

> TheCatAPI key 可以留空，插件会尝试不带 key 请求接口；如果接口限流或不可用，建议配置自己的 API key。

### `database`

| 配置项 | 说明 | 默认值 |
| --- | --- | --- |
| `database.server` | SQL Server 地址 | `localhost` |
| `database.port` | SQL Server 端口 | `1433` |
| `database.database` | 数据库名 | `forYuuri` |
| `database.username` | 数据库用户名 | 空 |
| `database.password` | 数据库密码 | 空 |
| `database.driver` | ODBC Driver 名称 | `ODBC Driver 17 for SQL Server` |
| `database.trust_server_certificate` | 是否信任服务器证书 | `true` |

目前代码中不再硬编码 osu! API key、TheCatAPI key 或数据库账号密码。请在 AstrBot 管理面板的插件配置中填写。

## 安装方式

1. 下载或克隆本仓库。
2. 确认插件目录名和 `metadata.yaml` 正常。
3. 将插件目录放入 AstrBot 插件目录，或通过 AstrBot 插件导入 ZIP。
4. 在 AstrBot 管理面板中填写插件配置：
   - `osu.api_key`
   - `cat_api.api_key`，可选
   - `database.*`
5. 如果需要使用数据库相关功能，安装 `pyodbc` 并配置 SQL Server。
6. 重启 AstrBot 或在 AstrBot 中重新加载插件。

## 注意事项

- `/osu recent`、`/list 服务器名` 使用 AstrBot 的 `html_render()` 渲染图片，需要 AstrBot 当前环境支持 HTML 渲染。
- 网络请求、数据库请求目前为同步实现，短时间使用问题不大；如果并发量较大，后续可以改为 `asyncio.to_thread(...)` 或异步 HTTP/数据库实现。
- Minecraft 服务器查询不使用 RCON，因此玩家名显示取决于服务器 ping 返回的 `sample` 字段。
- 本插件不再在代码中保存真实 API key 或数据库账号密码，请在 AstrBot 插件配置中填写敏感信息。

## 支持

- [mgKze 的仓库](https://github.com/MorningKaze/for_yuuri)
