# 三档审片与项目清单

先读本版 `审片清单.json`。有明确选择就沿用，未选择的新项目先在对话中一次给出三项，等用户确认。检查文件、查库和咨询无需选择。已有签发记录的老项目继续严格审片。单说“四格”“9.5 分”或“用 UE”不代表已经选档。

| 审片方式 | 谁检查，检查什么 | 时间和额度 |
| --- | --- | --- |
| 原版快速 `quick` | 当前会话查看真实图证，逐格、逐件、整图与原寸自评。结果标明制作方自评 | 适合试稿和快速迭代，无独立送审 |
| 中档均衡 `balanced` | 全部物件与子件做技术检查。四格和最多 16 个重点件由独立会话看图，整图和原寸仍需独立签发 | 从首次四格任务起共 12 小时，含排队和最多一次返修。消耗 Codex 额度，超时保留待审 |
| 新版严格 `strict` | 对每个分区、每件物品及子件、每张交付画面和原寸裁片独立判读、复核签发 | 适合逐件精细验收。复杂项目可能超过 50 小时，使用 Codex 额度 |

三档都保留布料模拟、装配检测、零件精雕、做旧、显卡能力检查、300 PPI 和离线审片页。四格按 A1 左上、A2 右上、B1 左下、B2 右下排列。中档与严格都按同一套签发标准判定所送项目，技术核查没有视觉分。每档的覆盖范围必须如实展示。选择审片方式不会自动授权上传私人原片、购买服务或修改机器配置。

## 从项目清单开始

在技能根目录使用 Python 3.11 或以上版本。以下建档命令选一条。对话中已经选定时用对应名称，不再弹窗。

```sh
python -B -X utf8 scripts/review_flow.py init "../project" --dialog
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode quick
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode balanced
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode strict
```

可加 `--name "雨夜站台" --edition V01 --shot "主机位" --target 9.5`，每张整图表的 `context.user_floor` 保持同一目标。原版和中档固定四格。严格默认四格，可指定 `--grid 3x2` 等布局，未指定时也会读取 `COS_REVIEW_GRID`。用户指定四格时显式加 `--grid 2x2`。

Windows 交互终端省略选项时尝试打开 Tk 选择窗，关闭或取消不建档。无交互环境返回 `REVIEW_MODE_REQUIRED`，由当前 Agent 给出三项。终端参数推荐使用名称，旧数字 1 和 2 仍表示原版和新版，3 表示中档。

```sh
python -B -X utf8 scripts/review_flow.py status "../project/审片清单.json"
```

保留完整包。`review_flow.py` 为原版选择 `quick/`，为中档和严格选择根目录下的脚本。三档使用各自的数据格式，禁止混用表单、成绩或签名。用户要求切换时另建版本重新取证，不修改旧工程。中档开始前读[中档操作手册](balanced-review.md)，按其中的步骤筛查重点和预估批次。

## 制作与验收

以下路径仅为示例，取自同一份工程。先按[装配与挂布](22-assembly.md)实测，再拍各格。中档和严格先按[自动审片手册](auto-review.md)准备服务，并执行 `python -B -X utf8 scripts/review_flow.py doctor "../project/审片清单.json"`。原版跳过服务相关命令。

```sh
python -B -X utf8 scripts/review_flow.py tiles "../project/审片清单.json" "../project/regions" --scene "../project/scene.blend" --mode auto
```

保存 `REVIEW` 输出的表路径。三档都先补齐物件、子件、做旧、附检和限制。原版按照[原版打分](quick-review.md)看图逐项填写。中档制作方完成清单后先运行 shortlist 与 estimate。中档与严格的制作方都留空分数，按实际路径运行 `submit detail`。例中的 `tiles-01` 以本次成功会话为准。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" detail "../project/regions/tiles-01/review.json" --scene "../project/scene.blend"
```

三档都运行以下局部核验。只有当前保存的工程、当前帧及本次验收表通过 `DETAIL_OK` 后才可以运行第二条命令。原版看图自评不代表独立验收。若首轮未过，保留证据、修复并另存新版本。

```sh
python -B -X utf8 scripts/review_flow.py detail "../project/审片清单.json" "../project/regions" --scene "../project/scene.blend"
python -B -X utf8 scripts/review_flow.py render "../project/审片清单.json" "../project/output" --scene "../project/scene.blend" --detail "../project/regions" --mode auto
```

把成片、相机、设备报告和 `files.detail` 等相对路径写入审片清单。每张成片、净底与实际选择的 UE5 成片均有单独的整图表。中档和严格对每张运行下列第一条，角色可为 `final`、`clean`、`ue`，原版自行据图填写后从第二条开始。单表核验与生成全图原寸裁片是两步。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" frame "../project/score/final.json" --root "../project" --role final
python -B -X utf8 scripts/review_flow.py frame "../project/审片清单.json" "../project/score/final.json" --sheet-only
python -B -X utf8 scripts/review_flow.py zoom "../project/审片清单.json"
```

用 `ZOOM_READY` 显示的实际复核表路径填入下一条命令。仅中档和严格执行 `submit`，原版不运行。各角色成片与每格都要复核。补齐后，三档都运行 `build` 和 `check`，从实际交付目录打开 HTML。中档和严格的每份签发回复仍须通过对应阶段，低分或未签发时不准降级。原版遇到未评分或缺图直接返修。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" zoom "../project/04_审片/全图4区/<本次编号>/精修复核.json"
python -B -X utf8 scripts/review_flow.py build "../project/审片清单.json"
python -B -X utf8 scripts/review_flow.py check "../project/审片清单.json"
```

在 [交付规范](16-delivery.md) 中核对其余资料。命令行里的 `--mode auto` 仅选择设备。不要将它当作审片方式。只有用户实际选择 UE5 时才做双引擎检查。
