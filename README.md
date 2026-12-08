# 河湾社区绕桩计时赛

本地服务接收赛务点位表、检录状态、现场整数毫秒和裁判罚时代码。主持人凭签发号领取带原跑单和完赛原执出处的冻结榜单。运行环境为 Python 3.11 标准库，持久状态保存在指定 SQLite 文件。

## 运行

```sh
python3 -B service.py init --db riverbend.sqlite3
python3 -B service.py serve --db riverbend.sqlite3 --port 8765
```

`init` 装入样例比赛版、检录和原跑单，输出版号和跑单。反复初始化返回首次装入的清单，保留已有原单和此后修改的检录状态。`serve` 默认监听 `127.0.0.1`，也可在空数据库上启动并通过接口准备比赛。

```sh
python3 -B check_project.py
python3 -B service.py demo
```

回归入口由运行平台在导出时提供，执行完整 `tests` 套件。演示在测试临时目录使用独立数据库，实际办理样例的点记、核分和签榜，然后重开并复领。任何核对失败都会以非零状态退出。

## 请求

写请求使用 UTF-8 JSON 对象，成功返回 200。所有标识均为非空字符串。路径内的标识按 URL 路径段编码。

| 方法与路径 | 请求字段 | 成功响应 |
| --- | --- | --- |
| `POST /editions` | `race_id`, `checkpoints`, `penalties` | `edition_id`、比赛号、有序点位和罚时表 |
| `GET /editions/{edition_id}` | 路径中的冻结版号 | 冻结版 |
| `POST /checkins` | `runner_id`, `checked_in` | 选手标识和布尔检录状态 |
| `POST /cards` | `edition_id`, `batch_id`, `runner_id`, `operation_id` | `run_id`、原版、人员、批、有序点位和首次发单号 `issued_by` |
| `GET /cards/{run_id}` | 路径中的跑单号 | 原跑单 |
| `POST /timings` | `run_id`, `operation_id`, `point_id`, `at_ms` | `run_id`、实际 `point`，终点另含 `finish` |
| `POST /results` | `run_id`, `receipt_id`, `penalty_codes` | 正式成绩及计算明细 |
| `POST /boards` | `batch_id`, `board_id` | 本批签发快照，`rows` 为带 `rank` 的正式成绩 |
| `GET /boards/{board_id}` | 路径中的签发号 | 原签发快照 |

冻版请求示例。

```json
{"race_id":"riverbend-day","checkpoints":["S","M","F"],"penalties":{"P500":500,"P0":0}}
```

`checkpoints` 依次是起点、段界、终点，三项身份互异。`penalties` 是代码到非负整数毫秒的对象。新冻版不会改写旧版。跑单按批和人员唯一。发单与点记各自独立使用操作号，成功的同号同参返回首次响应，成功号变参冲突。对同批同一选手再次领单，已有原单及原版优先。检录状态约束新发单。拒绝的写请求不消耗操作号。

点记响应中的 `position` 从零开始，完赛原执中的 `segment_no` 从一开始。原执含三次实际点记、两个相邻差值及其端点。正式成绩字段 `net_ms` 为两段之和，`penalty_ms` 为冻结版的已选代码之和，`total_ms` 为二者之和。`penalty_codes` 是字符串数组，空数组表示无罚时，同码只计一次。正式成绩固定后可用等价请求复领。签榜号绑定一批，同号同批复领首次快照；同批新增有效跑单只影响新的签发。相同总成绩共享名次，随后按已排人数跳号。

错误返回 JSON `error` 和 `message`，缺员拒绝可另含 `missing_run_ids`。非法业务输入返回 422，未知版、跑单、发单批或榜单返回 404。资格冲突、乱序、时刻未严格递增、引用未完成或别趟的原执，以及批内缺成绩均返回 409。无法解析的 HTTP JSON 返回 400。

`sample_day.json` 给定三人的点记。独立手算得到两段分别为 `[4000,5000]`、`[4500,4500]`、`[4000,5000]`。丙选 P500，正式总成绩为 `9000, 9000, 9500`，签发名次为 `1, 1, 3`。
