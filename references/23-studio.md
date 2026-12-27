# Tripo Studio 任务与扣费核对

只有需要 Studio 时才读本页。公共包提供本地操作记录、回读工具和 Agent 调用步骤。实际云端调用由已连接的宿主完成。仓库不保存账号、OAuth 令牌、用户上传、项目账本或下载地址。

## 连接与范围

- 按[官方 Studio MCP 安装说明](https://github.com/Tripo-Developer/Tripo-Studio-MCP)配置 Streamable HTTP 端点 `https://msapi.tripo3d.ai/mcp`，由账号持有人通过浏览器完成 OAuth。宿主工具清单未刷新时先重载会话。没有连接也能用本地查库、TripoSG 和 Blender。
- 先只读调用 `tripo_list_model_assets`、`tripo_list_model_tasks`、`tripo_list_model_exports`，按需要翻页。空结果可能来自不同工作区。网页、MCP 和独立 API 的订单或额度分别核实。不要用独立 API 密钥替代 Studio 登录。
- 从实际界面、[当前积分说明](https://www.tripo3d.ai/zh/product-doc/studio/getting-started/pricing-credits)和工具参数核对模型系列、版本、可见性、生成、贴图和导出总价。权限、额度、隐私有任一项不明确，保持只读。套餐升级或登录成功不自动等于授权公开素材、消费或购买。额度只对用户明确指定的项目有效。
- 优先使用单物裁片或专门为道具制作的参考图。禁止提交整套场景、人物原片或私人素材，除非相应范围已获明确授权。实际隐私设置以服务为准，无法核实私密状态时禁止按私密提交。
- 当前记录工具覆盖单次建模及其导出。需要 PBR 时优先选择同一次生成支持的参数并纳入报价。另行收费的重拓扑、单独贴图、四视图生成等操作不在这个流程内，停止并单独核清授权、报价与累计支出。

## 项目内只维护一本账

将实际获准的输入范围、可见性、用途和整数积分上限写入包外的 `approval.txt`。使用同一项目根目录，后续版本共用同一文件。下列 `CAP`、`PRICE`、`EXPORT_PRICE` 是必须替换的当前整数值，ID 也要换成实际结果。若服务报价含有小数，按向上取整保守预留，总额不得超出已获准的额度。未知报价不能填零。

~~~sh
python -B -X utf8 scripts/tripo_jobs.py init ../shot/project.tripo-jobs.json --approval ../shot/approval.txt --budget CAP
python -B -X utf8 scripts/tripo_jobs.py status ../shot/project.tripo-jobs.json
~~~

这些命令只更新本地账本，既不执行远程操作，也不代替平台扣费记录。`init` 只执行一次。每个付费或零价写操作都先预留，成功打印 `RESERVED_ONCE` 后，Agent 才按授权发起一次。把返回的 `key` 原样用于该次 MCP 操作的 `idempotency_key`。可见性为公开还需明确允许并加 `--allow-public`。不要为了通过步骤改写真实授权。

### 新建缺件

~~~sh
python -B -X utf8 scripts/tripo_jobs.py begin ../shot/project.tripo-jobs.json --asset hanging-lamp --step generate --channel mcp --tool tripo_image_to_model --quote PRICE --approval ../shot/approval.txt --visibility private --input ../shot/prop.png --allow-upload
~~~

1. MCP 新建时 `--tool` 要填实际工具全名，文本和多视图需按下一步改名。账本会保存 `creation_tool` 和恢复键。导出自动记 `tripo_export_model`，网页与导出都不传 `--tool`。实际调用前确认输入哈希与登记一致。单图用 `tripo_create_image_upload_grant` 传真实的 `content_type` 和 `size_bytes`。只向授权给出的 HTTPS 地址按原方法、原始字节和 `required_headers` 上传。禁用重定向，不附加登录信息。不要输出带签名的地址。取 `upload_grant.object_key` 作为 `image_key`。
2. 按当前服务能力选择一个工具。`tripo_image_to_model` 使用已上传的 `image_key` 或已有 `image_id`。`tripo_text_to_model` 使用 `prompt_text`，账本以相同文本文件为输入。`tripo_multiview_to_model` 使用 `front` 和实际对应的辅助方向，多图输入用包含各图哈希与方位的本地清单，逐张核对。统一带上本次 `idempotency_key` 和当前工具支持的 `family`、`model_version`、`texture` 等实际选项。不能用同一张图假装多个视角。
3. 收到任务号就记录 `running`。用 `tripo_get_model_task(task_id)` 轮询至终态，按服务提示退避。成功后从结果的模型列表选用正确的 `model_id`，以 `tripo_get_model_asset(model_id)` 复核。成功前禁止进入导出。

~~~sh
python -B -X utf8 scripts/tripo_jobs.py update ../shot/project.tripo-jobs.json --asset hanging-lamp --step generate --state running --task TASK_ID
python -B -X utf8 scripts/tripo_jobs.py update ../shot/project.tripo-jobs.json --asset hanging-lamp --step generate --state succeeded --task TASK_ID --result MODEL_ID
~~~

### 已有模型

已经下载的本地资产按 `reused` 处理。只有旧模型、没有可用导出时，用只读查询的脱敏证明直接登记原模型，跳过整段生成。该步骤和新建缺件二选一。已有导出直接通过原 `export_id` 重新取回，不发起新导出。

~~~sh
python -B -X utf8 scripts/tripo_jobs.py attach ../shot/project.tripo-jobs.json --asset hanging-lamp --model MODEL_ID --channel mcp --visibility private --proof ../shot/lookup.txt
~~~

### 导出与回读

~~~sh
python -B -X utf8 scripts/tripo_jobs.py begin ../shot/project.tripo-jobs.json --asset hanging-lamp --step export --channel mcp --quote EXPORT_PRICE --approval ../shot/approval.txt --visibility private
~~~

调用 `tripo_export_model` 时用新返回的 `key`、`source_model_id` 和 `format=glb`。查询导出任务成功后的 `export_id`，再调用 `tripo_get_model_export(export_id)` 获取现行下载。只下载到新文件，检查大小、头部、完整性和引用。链接过期只刷新同一导出。遇到 403 时可用支持 HTTP/2 的客户端按原链接重试一次，不重开导出。回读压缩 GLB 优先用当前 Blender 原生导入，保留原始压缩文件。

~~~sh
python -B -X utf8 scripts/tripo_jobs.py update ../shot/project.tripo-jobs.json --asset hanging-lamp --step export --state running --task EXPORT_TASK_ID
python -B -X utf8 scripts/tripo_jobs.py update ../shot/project.tripo-jobs.json --asset hanging-lamp --step export --state succeeded --task EXPORT_TASK_ID --result EXPORT_ID --glb ../shot/prop.glb
~~~

继续[回读与精修](23-tripo.md)。`Tripo Studio` 行保留 `channel`、`ledger`、`approval`，MCP 使用独立的 `task_id`、`model_id`、`export_task_id`、`export_id`。使用 `attach` 的原模型以 `lookup_proof` 代替当初的 `input` 和新建任务凭据。新变体需另有明确授权，使用不同标识和 `--variant-approval`，并在来源表填 `variant_approval`。

### 恢复与网页工作台

- 请求断开时用 `update` 将相应步骤置为 `--state uncertain`。同一步再执行 `begin` 仅返回 `RECOVER_ONLY` 和退出码 3。先读 `status`，有任务号查原任务，无任务号使用 `tripo_get_model_task_by_idempotency_key`，传原 `creation_tool` 和原 `idempotency_key`。未确定结果时不创建新键，不换渠道，不释放预算。失败用 `failed` 记录，不能改写为成功。未知和已失败操作均保守占用额度。
- 只有网页渠道实际获准且适用时才能选择 `--channel web`。查询作品和记录，按工作台编号定位。`begin` 返回的本地键只用于本地防重，网页不保证远程幂等。生成成功的 `update` 使用 `--result WORKSPACE_ID --evidence 创建证明文件`。导出成功使用 `--evidence 导出证明文件 --glb 实际模型文件`。两个阶段都不传 `--task`。记录 `workspace_id`、`creation_proof`、`export_proof`，已有模型用 `lookup_proof` 替代创建证明。保存脱敏证据，不能编造 MCP 任务号。
- 只执行过模型导入再导出时，标为传输验证或复用。已有本地网格经过 MCP 回传，仍不能作为云端生成的效果证明。总表是操作者记录和文件一致性检查，无法独立核实第三方账单或证明用户同意。
