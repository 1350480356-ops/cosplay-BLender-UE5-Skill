# 中档均衡审片 · 12 小时

**适合想要独立把关、又不必给每个重复件单独打分的项目。** 例如车厢有 60 把同系列座椅，制作方仍逐件检查支承、穿插和磨损。独立审片重点看近景座椅、特殊连接和用户点名的物件，所有分区、实际交付画面及其原寸分区仍须签发。不能用一把座椅的分数给其他座椅背书。需要逐件签发请选择严格版。

## 1　先准备，再开始计时

在完整技能目录运行，用实际路径代替示例。新版本只初始化一次。明确交付角色、构图、相机和分数要求，检查模型、材质、装配、碰撞、布料、光位和文件依赖，试拍并确认噪声可控。保留工程、原始图证和历史版本。

```sh
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode balanced --name "雨夜站台" --edition V01 --target 9.0
python -B -X utf8 scripts/review_flow.py status "../project/审片清单.json"
python -B -X utf8 scripts/review_flow.py doctor "../project/审片清单.json" --wait-seconds 300
```

先按[签发指南](auto-review.md)确认授权和服务。要求 `ISSUER_READY`、`selected_by=thread`、当前用户选中的模型及实际摄影基准库。每批由两次独立会话判读、复核签发，会使用已登录账号额度。服务忙时只等待可用性检查，最长可指定 900 秒，不自动重发收费任务。仅提交获准、去身份的渲染证据。缺服务、模型不符、禁止联网或额度不足时原地保留待审，不自行签发。

**首次运行 `tiles` 开始 12 小时计时。** 如需提前把准备工作也算入，用 `review_flow.py start "../project/审片清单.json"`。建档和首次自检本身不启动计时。`中档进度.json` 保存开始、截止、轮次和已核验记录。计时连续，包含排队、暂停、重启、返修和期间的整图渲染。重复启动、改变目录或恢复同一任务不会获得新预算。不得删表重置、改时钟或把旧图证算作另一次实渲。

## 2　四次实渲，全部登记

```sh
python -B -X utf8 scripts/review_flow.py tiles "../project/审片清单.json" "../project/R1/regions" --scene "../project/V01.blend" --mode auto
```

固定 2×2，在正式机位拍摄带余量的 A1、A2、B1、B2。沿用原画幅。局部默认采样上限取 160 与场景上限中的较小值，试拍若遮蔽纹理才提高 `--samples`。正式图沿用场景设置。曝光、焦距、光照和细节不能为抢时间擅自降级。使用本次输出的 `REVIEW` 路径，以下示例假设成功目录是 `tiles-01`。

1. 按 `subjects.json` 逐一核对实物。在 `review.json` 补齐 `items`、合并部件 `parts` 及父件、对应分区、`inspection`、`proof`、`inventory_note`、`parts_reviewed`、`limits`。检查每项摆放、几何、材质、依赖和支撑，记录事实与实测附件。真实问题写入 `issues`，处理并复测后再清空。
2. 分区和每件的 `wear_detail` 写明 `location`、`cause`、`protected`、`intensity`。强度用 `light`、`moderate` 或 `heavy`。位置和受保护面应能区分。不能批量复制同一条磨损说明。
3. 可见件用 `camera`，主视图与补证并用时用 `both`，独立补证用 `supplement`。遮挡、画外、合并子件和系统要求附检的物件必须有可复查的实测报告或图证。技术记录可关联独立 JSON、CSV 或支持的图像。仅做技术检查的条目不填视觉分。主体、关键接触、异常反射等人工确认的风险项标 `"risk": true`。
4. 先补完子件再运行 `shortlist`。用 `--focus` 追加用户指定的真实编号，可以重复传入多个。不得把示例名照搬到实际工程。

```sh
python -B -X utf8 scripts/review_flow.py shortlist "../project/审片清单.json" "../project/R1/regions"
python -B -X utf8 scripts/review_flow.py shortlist "../project/审片清单.json" "../project/R1/regions" --focus "门把手" --focus "帘杆连接件"
```

## 3　定重点，测批次

`重点清单.json` 提供编号、所在分区、选择依据、需补证项和本轮匿名编号 `code`。自动选件参考可见范围、中央区域、材质种类、几何复杂度、不同系列与父件，兼顾小件、布料、装配、灯具和反光件。包围框只估算画面范围，制作方需用实图复查。所有退回件、手动指定件和风险件优先。超过 16 个必审件时停在待审，不能删风险项来凑数。返修轮若有 `missing_required`，补回原编号并重算。送审前核实最终清单。

- 局部固定四格，每格可另加一张有用附图。重点物件至多 16 个，不足时全部进入。重点的独立补证必须用真实 PNG，作为主证的附图至多两张，以区域图作主证时至多再加一张。核验每份 `proof` 的相对路径与 SHA-256。
- [原有计分规则](blind-review.md)继续生效。仅有一个有效视角时单项上限 9.5。目标高于 9.5 时，每项还要有可靠的独立视角。每项至多关联一份 `witnesses`，含 `file`、`sha256`、`subjects`。局部使用 A1 等格号或本轮 `code`，整图用对应维度，原寸用 `final-A1` 等角色与格号。重排后核对实际对应关系，不能把原图裁切、重复编码或复制图当作新角度。
- 制作方只填事实。技术预检能发现缺项、文件变化、登记的警报和未解决问题，不能替代看图，也不能证明未抽查物件有 9 分。

```sh
python -B -X utf8 scripts/review_flow.py estimate "../project/审片清单.json" detail "../project/R1/regions/tiles-01/review.json"
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" detail "../project/R1/regions/tiles-01/review.json" --scene "../project/V01.blend"
```

`estimate` 调用包内签发端的分批逻辑，只在本机预检，不发图、不改分、不建立正式票据。查看 `subjects`、`images`、`batches`、`expected_seconds`、`reserve_seconds`、`remaining_seconds` 和 `allowed`。优先移除无关或重复的角度，保留能回答风险问题的真实证据。`submit` 在排队前和发送前再次检查。签发未通过则不启动正式渲染。

| 阶段 | 单次上限 | 至少给后续预留 |
| --- | --- | --- |
| 分区与重点件 | 45 张图、16 批 | 4 小时 |
| 整图，每个交付角色 | 21 张图、1 批 | 2 小时 |
| 全部原寸分区 | 40 张图、12 批 | 15 分钟 |

首批按每批 10 分钟估算。取得实测后取已完成各请求每批均时的平均值乘 1.2，最低 10 分钟。此值用于决定是否启动，包含判读和复核的估计成本。高分辨率图证、排队、补正和机器性能会影响实际耗时。

## 4　整幅与原寸仍要签发

按[统一流程](review-modes.md)运行 `detail` 和 `render`，确认本轮 `DETAIL_OK`、版本、工程指纹、相机和帧一致。按约定填好 `files`、`excluded`、`ue.requested`。每个实际角色独立准备整图表，保留八项硬检查、资产台账和对照图。门槛 `context.user_floor` 必须与项目一致。

```sh
python -B -X utf8 scripts/review_flow.py estimate "../project/审片清单.json" frame "../project/score/final.json" --role final
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" frame "../project/score/final.json" --root "../project" --role final
python -B -X utf8 scripts/review_flow.py frame "../project/审片清单.json" "../project/score/final.json" --sheet-only
python -B -X utf8 scripts/review_flow.py zoom "../project/审片清单.json"
```

先给所有约定角色分别完成前三步，再执行 `zoom`。净底用 `clean`，UE 复拍用 `ue`，每个角色都使用自己的实际表。没有净底需求时事先在 `excluded.clean` 填写真实原因。用 `ZOOM_READY` 给出的复核表完成每格处理记录及限制，再执行下列步骤。

```sh
python -B -X utf8 scripts/review_flow.py estimate "../project/审片清单.json" zoom "../project/04_审片/全图4区/<本次编号>/精修复核.json"
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" zoom "../project/04_审片/全图4区/<本次编号>/精修复核.json"
python -B -X utf8 scripts/review_flow.py build "../project/审片清单.json"
python -B -X utf8 scripts/review_flow.py check "../project/审片清单.json"
```

整图和原寸都要求 `BLIND_RECORDED` 且 `passed=true`。审片结束后仍需完整交付核验。实际打开审片页核对状态、覆盖范围、图证与对应记录。未通过的阶段页可以保存，但不得称为正式成片。

## 5　退回、中断与到时

- 收到低分或明确退回后，按证据修改并另存工程。预算允许时运行 `python -B -X utf8 scripts/review_flow.py revise "../project/审片清单.json" "修复帘杆穿插并另存 V02.blend，复测挂点"`。记录真实改动。在本版根目录下使用新路径，例如 `R2/regions`，重拍四格、重新核对全部阶段。上轮回件保留，原期限不变，最多返修一次。
- 服务忙、连接中断或 `REVIEW_HOLD` 时先查 `status`、原票据、签发端进度和错误。已签回件复用，不重新抽分。禁止并发送同一任务。已派出但未得到完整回件时，仅在确认无重复风险后续接原图包与模型，同一任务最多两次尝试。被退回且未签发的证据不能放行。
- 余量不足、超过轮次或达到截止时停止新增任务。只结束本客户端持有的受限等待，不中断其他项目、共享签发服务或已派出的外部作业。迟到的回件不能补记为按时通过。用 `build` 保存阶段页，列出已签项、未解决问题、耗时和剩余工作。如需改档或新预算，由用户决定另开版本。**12 小时限制审片调度，不能保证复杂工程在时限内通过，也不涵盖开始之前的建模。**
