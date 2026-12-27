# 一个安装包，两种审片方式

给新项目首次建档时先问用户。选项工具可用时使用两个明确选项。若用户已经说了“用原版”或“用新版”，直接执行已选模式。对既有版本先读清单，不反复询问。只有单纯咨询、只读检查或排错时，直接回答问题。

| 项目 | 原版快速 quick | 新版严格 strict |
|---|---|---|
| 谁判断画面 | 当前会话按实际图证给出自评和返修说明 | 独立会话判读，另一个会话复核并签发 |
| 时间 | 流程短，适合试稿。实际渲染仍取决于画幅和硬件 | 逐件复核、补证和返修要求更细。复杂场景可能跑十几个小时，有助于提高整体精细度 |
| 服务与额度 | 无需独立签发服务，不额外提交盲审任务。正常对话仍可能使用额度 | 同模型自检、授权的匿名图证与独立审片服务，使用已登录的 Codex 额度 |
| 布局 | 固定四格，A1 左上、A2 右上、B1 左下、B2 右下 | 默认四格，可另选 9 格、16 格或列 × 行 |
| 制作 | 实际布料解算、挂点与碰撞、机械装配、零件精雕、材质做旧、光追检测 | 相同 |
| 交付 | 离线审片页标注制作方自评，300 PPI 成片和约定的辅助文件 | 离线审片页展示独立记录，输出规格相同 |

两种都需要真实图证。耗时不能保证特定评分。任何一项未达对应门槛都要实际返修。首次选择只确定审片方式，不自动购买、上传私人原片、改变系统服务或新增外部授权。

## 从项目清单开始

在解压后的技能根目录使用 Python 3.11 或以上版本。脚本只接受一个明确的选择。下面三种建档方法任选一种，换成自己的新项目目录。

```sh
python -B -X utf8 scripts/review_flow.py init "../project" --dialog
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode quick
python -B -X utf8 scripts/review_flow.py init "../project" --review-mode strict
```

需要更高门槛时在初始化命令末尾加 `--target 9.5`。更高目标要同步写入每张整图评分表的 `context.user_floor`。明确指定四格时加 `--grid 2x2`，优先于环境偏好。可同时加 `--name "雨夜站台" --edition V01 --shot "主机位"`。新版允许加 `--grid 3x2`。未指定分格时新版沿用已配置的 `COS_REVIEW_GRID` 或默认四格，原版始终四格。桌面弹窗用 Python 自带的 Tk，关闭窗口不会建档。交互式 Windows 终端缺省时自动打开选择窗。其他终端可以输入选项，无法交互时返回 `REVIEW_MODE_REQUIRED`，由当前 Agent 在对话里询问。选择窗口和 Agent 选项只需其中一种。

清单以 `review_mode` 和对应数据格式区分两种方式。原版调用 `quick/scripts` 和 `quick/templates`，新版调用根目录的 `scripts` 和 `templates`。两个流程都在当前包内。保留 `quick` 子目录，不需要另安装同名技能。已有 v1.2.3 独立签发项目按原布局继续新版，保留原签名及版本，不导入原版成绩。换方式请新建版本目录，重新拍摄并验收，禁止靠改清单或旧分数放行。

```sh
python -B -X utf8 scripts/review_flow.py status "../project/审片清单.json"
```

## 制作与验收

以下路径仅为示例，取自同一份工程。先按[装配与挂布](22-assembly.md)实测，再拍各格。新版先按[自动审片手册](auto-review.md)准备服务，并执行 `python -B -X utf8 scripts/review_flow.py doctor "../project/审片清单.json"`。原版跳过服务相关命令。

```sh
python -B -X utf8 scripts/review_flow.py tiles "../project/审片清单.json" "../project/regions" --scene "../project/scene.blend" --mode auto
```

保存 `REVIEW` 输出的表路径。两种方式都先补齐物件、子件、做旧、附检和限制。原版按照[原版打分](quick-review.md)看图逐项填写。新版制作方留空评分，按实际路径运行 `submit detail`。例中的 `tiles-01` 以本次成功会话为准。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" detail "../project/regions/tiles-01/review.json" --scene "../project/scene.blend"
```

两种模式都运行以下局部核验。只有当前保存的工程、当前帧及本次验收表通过 `DETAIL_OK` 后才可以运行第二条命令。原版看图自评不代表独立验收。若首轮未过，保留证据、修复并另存新版本。

```sh
python -B -X utf8 scripts/review_flow.py detail "../project/审片清单.json" "../project/regions" --scene "../project/scene.blend"
python -B -X utf8 scripts/review_flow.py render "../project/审片清单.json" "../project/output" --scene "../project/scene.blend" --detail "../project/regions" --mode auto
```

把成片、相机、设备报告和 `files.detail` 等相对路径写入审片清单。每张成片、净底与实际选择的 UE5 成片均有单独的整图表。新版对每张运行下列第一条，角色可为 `final`、`clean`、`ue`，原版自行据图填写后从第二条开始。单表核验与生成全图原寸裁片是两步。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" frame "../project/score/final.json" --root "../project" --role final
python -B -X utf8 scripts/review_flow.py frame "../project/审片清单.json" "../project/score/final.json" --sheet-only
python -B -X utf8 scripts/review_flow.py zoom "../project/审片清单.json"
```

用 `ZOOM_READY` 显示的实际复核表路径填入下一条命令。仅新版执行 `submit`，原版不运行。各角色成片与每格都要复核。补齐后，两种方式都运行 `build` 和 `check`，从实际交付目录打开 HTML。新版每份签发回复仍须通过对应阶段，低分或未签发时不准降级。原版遇到未评分或缺图直接返修。

```sh
python -B -X utf8 scripts/review_flow.py submit "../project/审片清单.json" zoom "../project/04_审片/全图4区/<本次编号>/精修复核.json"
python -B -X utf8 scripts/review_flow.py build "../project/审片清单.json"
python -B -X utf8 scripts/review_flow.py check "../project/审片清单.json"
```

在 [交付规范](16-delivery.md) 中核对其余资料。命令行里的 `--mode auto` 仅选择设备。不要将它当作审片方式。只有用户实际选择 UE5 时才做双引擎检查。
