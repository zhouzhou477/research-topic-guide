# 本机 API

使用 Flask 工厂 `create_app(data_dir, token="test-token")`。测试请求均可带 `X-MVP-Token: test-token`。浏览器使用启动链接登录后获得 HttpOnly 会话 cookie。成功 JSON 直接返回对象，失败返回 `{"error":"原因"}` 和相应状态码。

| 方法 | 路径 | 输入及输出 |
|---|---|---|
| GET | /api/state | 返回 `documents` 列表，`versions` 摘要列表，`draft`（ids、topic、conditions）及 `limits`（files、bytes、pages）。 |
| POST | /api/documents | multipart 重复字段 `files`；201 返回 `{"documents":[...]}`，单件不可读或重复也有记录。 |
| PATCH | /api/draft | JSON `{ids,topic,conditions}`，200 返回 `{"draft":...}`，允许空 ids。 |
| POST | /api/analyze | JSON `{ids:[文献id],topic:"",conditions:{data_access:"yes/no/unknown",weeks:数值或空,methods:""}}`；200 返回完整分析版本。相同快照复用 id，原任务尚未完成时返回 202，可查询版本状态。空或无效范围为 400。 |
| GET | /api/versions/<id> | 返回完整分析版本。 |
| POST | /api/versions/<id>/decision | JSON `{choice:题号或"pause",reason:可选文字}`，返回更新后版本。 |
| GET | /api/versions/<id>/export | 下载 UTF-8 Markdown。候选存在且本人未作决定时返回 409。零候选可直接下载暂缓简报。 |
| GET | /api/documents/<id>/pdf | 本地原文，页码在链接 `#page=N`。 |
| GET | /api/documents/<id>/impact | 返回删除前的影响范围 `{"versions":["V1"]}`。 |
| DELETE | /api/documents/<id> | 200，返回 `revoked` 版本标识列表；删除后原文与受影响版本的接口返回 404。 |
| DELETE | /api/project | 清空本项目文献、版本、草稿。 |

文献字段有 `id, filename, title, author, status, page_count, failed_pages, duplicate_of, error, profile`。status 为 readable、partial、duplicate、failed。分析版本字段有 `id, version, status, ids, topic, conditions, documents, gaps, candidates, recommendation, decision, follow_up`。完整版本 status 为 completed，`recommendation` 为候选 id 或 null。`decision` 为 null 或包含 choice、reason 的对象。缺口含 `id, type, source, title, dimension, evidence, next_step`，候选含 `id, gap_id, title, question, scope, value, data, method, time, feasibility, novelty_check, next_step`。证据含 `document_id, title, page, quote, role, url`，quote 是对应 PDF 页抽取文本中的可核对片段。
