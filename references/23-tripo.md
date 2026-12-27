# 缺少道具时先用 Tripo

用于新增需要独立造型的母件。一个母件可以有多个实例。按最终相机的投影大小、使用痕迹和受力关系分别审每一个实例。只查资料、打开历史审片页或调整已有模型时，无需为了走流程而生成新模型。

## 先复用

1. 先列物件和安装空间，选一个已知尺寸。查工程内的集合、链接与未用候选，再查主库、备用库和已归档的 Tripo 资产。按中英文名称、结构、材质、时代和同义词分别检索。参见[检索与授权](02-assets.md)。
2. 查到候选时，先检查原件哈希、许可、比例、接口、背面、贴图和近景质量。能修的直接另存精修。已归档的灯、树、雕件优先复用，不重复生成。已有 Studio 导出只取现成文件，避免再开一次生成或付费导出。
3. 本地确实不合用，再查授权范围内的 [PBRMAX](https://www.pbrmax.cn/discover?lan=zh-CN) 等站点。离线、未配置、只查了前几条、下载中、没有权限都要如实记录。目录结果为候选，不能凭单次零命中断定全库没有。
4. 仍缺的独立道具，优先生成 Tripo 母形，随后进 Blender。尺寸确定的连接销、截面、地面、实例阵列、程序水面和布料模拟可直接在 Blender 完成。复杂门楼的榫口可量，门楣雕件仍单独走缺件流程。不得将整件道具笼统记成技术结构。
5. 缺授权、服务暂不可用时，先推进其他物件、测量和构图。既无可用 Tripo 路线，也无明确例外授权时，该件保持待处理。只有用户明确指定其他路线，或遇到失败并获准例外时，才可改用手工、混元等方案。保留原因和授权依据。已有授权覆盖本次范围时直接执行。

## 一次试跑

以下命令在 Skill 根目录执行。工程和私人设置放在包外。路径为示例。Python 3.11+ 用于通用脚本。`--blender` 或环境变量 `BLENDER_BIN` 指向可信的 Blender。可用 `--cache` 或 `COS_BLENDER_CACHE` 指定临时目录。无需安装云端连接即可复用本地资产。

~~~sh
python -B -X utf8 scripts/tripo_flow.py find 宫灯 灯笼 "hanging lantern" --project ../shot --primary ../library --backup ../reserve --verify
~~~

多组目录可重复传入。引号内词全部匹配，不同参数任选一组。`--config` 可读取[目录示例](../templates/tripo-paths.example.json)的副本，相对路径从配置文件所在处计算。`--index` 支持 [asset_index.py](../scripts/asset_index.py) 的只读 SQLite 快照，`--catalog` 支持带相对路径的 `tripo-search-v1` 归档。核对输出的 `warnings`，加大 `--limit` 或缩小检索范围。搜索本身不会提交生成任务。

## 选择一条 Tripo 路线

| 条件 | 下一步 |
|---|---|
| 有干净单物图，需保密或先确认轮廓 | 用本地 TripoSG。只产网格，缺 UV、材质和薄片交给 Blender。 |
| 要求带贴图的候选、文字描述或多视图，已有相应云端授权 | 依[Studio 操作单](23-studio.md)先查已有模型及任务。优先用官方 MCP。网页工作台单独核实。 |
| 只有文字且不能外发 | 可在本地制作隔离参考或量体草图，交给 TripoSG。不得用临时占位模型充作生成成果。 |
| 任务状态不明 | 查原任务和原导出，保持预算占用。禁止跨渠道重提。 |

不要同时开两路作为默认对比。没有明确的费用、可见性或素材授权，就保持本地处理。TripoSG、本地其他重建模型、网页 Studio、Studio MCP 和独立 API 分开记录。

### 本地 TripoSG

另建可信的 [TripoSG 环境](https://github.com/VAST-AI-Research/TripoSG)，按上游说明安装 CUDA、PyTorch、管线依赖并自行取得[图像条件权重](https://huggingface.co/VAST-AI/TripoSG)。下例的 `python` 使用该环境。`--source` 指向包含 `triposg` 包的受信源码根目录，已安装时可省略。`--weights` 指向含 `model_index.json` 的本地 safetensors 目录。勿指向来历不明的工程代码。脚本关闭在线权重获取，使用本机设备，默认不启用可选的 FlashVDM。

~~~sh
python -B -X utf8 scripts/triposg_local.py ../shot/prop.png ../shot/prop.glb --source ../tools/TripoSG --weights ../models/TripoSG --cache ../cache/tripo --preset preview
~~~

使用单件完整的透明背景图。已检查纯色背景的单物可加 `--plain`。`preview` 看大形，`standard` 为默认，`fine` 增加细分和显存开销。预留显存，避免与大型渲染抢设备。每次写新版本。保留图、GLB 和 `prop.tripo.json`，三者哈希须一致。安装包不含管线、权重、模型或第三方账号。无合适显卡时仍可查库和回读已有产物。

### 从 GLB 回到 Blender

~~~sh
python -B -X utf8 scripts/tripo_flow.py receive ../shot/prop.glb ../shot/master.blend --asset hanging-lamp --height-m 0.42 --tags lantern 宫灯
~~~

高度使用实际测量或明确标注的估算。对带贴图的导出按约定增加 `--min-maps 3` 等要求。只收内嵌数据的静态 GLB。拒绝外链、截断文件和动画。脚本用独立后台进程、关闭自动脚本执行，按世界空间顶点校准高度，底部居中，创建资产集合，打包贴图，保存新文件并重新打开。`master.readback.json` 记录面数、UV、材质、贴图尺寸与哈希。贴图张数不能证明通道接对，仍要在 Blender 检查法线方向、粗糙度、金属度及烘入光照。

- 通过追加集合或链接副本把母件送入独立的 `set.blend`。保留原始 GLB、生成凭据、只读母件和回读结果。脚本用新文件保护原件，不改变操作系统权限。不要直接编辑母件覆盖原始记录。
- 依[初形精修](03-shape.md)在正面、侧面、背面、最终机位和斜光下检查孔洞、底面、胶连、比例和穿插。补真实厚度、倒角、受力件、透空、薄片、内壁和 UV。按材料、年代与使用方式做局部磨损。连接点和布料另做[装配实测](22-assembly.md)。
- 准备复用时可在私人库保存可检索的初形。相同 GLB 与母件组合再归档会返回 `FOUND`。保留 `pending` 状态，另存通过验收的精修版及其原始来源。原始下载与可商用授权分别记录。

~~~sh
python -B -X utf8 scripts/tripo_flow.py archive ../shot/prop.glb ../shot/master.blend --library ../reserve --title "挂灯初形" --rights "仅限本次内部试摆" --tags lantern 宫灯
~~~

## 锁定来源后再拍十六区

~~~sh
python -B -X utf8 scripts/tripo_flow.py draft ../shot/set.blend
~~~

草稿写在工程旁的 `set.sources.json`。同一帧可显式传 `--frame`。既有来源表用 `--seed 旧表 --output 新表` 在当前工程旁另存，核对相对路径，保留旧表后让正式文件与工程同名。旧版放置记录仅为线索，必须核对每个物件。仅当整份旧试摆只有一个来源时可加 `--single-asset-seed` 把所有原物件分给它。草稿不会覆盖已有文件，也不会自动判通过。

将相同母件的物件名合并到 `objects` 数组。全部可渲染原物件的 `name_full` 只能各归一组，集合与几何节点重复实例仍逐个审。稳定的 `id` 由字母、数字、汉字、点、短横线或下划线组成，与[资产表](../templates/assets.csv)及 Studio 操作记录一致。可参考[来源行样例](../templates/tripo-rows.example.json)，按路线补齐字段。路径相对 `set.sources.json`，或用仅保存在本机的绝对路径。

| 所需行 | 需要补齐的依据 |
|---|---|
| 全部 | `project_search`、`primary_search`、`backup_search` 写检索词、结果或不可用的原因。`rights` 写用途限制，`integration` 写实际接触、尺寸与修复结果。技术核对后才将 `review` 从 `pending` 改为 `pass`。该值不计入画质评分。 |
| `reused` | `library_source` 为保留的原件，`source_sha256` 为该文件的哈希。旧工程用只读快照及独立工作副本。 |
| `structure` | `kind` 只可取 `interface`、`measured`、`rig`、`procedural`、`simulation`。`basis` 给出几何测量、支承或模拟依据。 |
| 其余新件 | `online_search`、`missing_reason` 解释线上检索结果和缺件原因。 |
| `TripoSG` 或 `Tripo Studio` | `input`、`model`、`mesh_sha256`、`master`、`readback` 分别对应参考、GLB、GLB 校验值、独立母件和回读文件。TripoSG 另填 `receipt`。Studio 补[渠道记录](23-studio.md)。 |
| `manual` 或 `alternative` | `exception_authorization` 写例外范围。`failure_record` 记录实测失败、不可用或按明确指示跳过的原因。`authorization_record` 单独保存用户授权。 |

~~~sh
python -B -X utf8 scripts/tripo_flow.py check ../shot/set.blend
python -B -X utf8 scripts/gpu_render.py render ../shot/regions --scene ../shot/set.blend --task tiles
~~~

生产入口校验场景、物件覆盖、原件、回读和依据。采集后换源、换模型或改表，需重新核对和采集。旧版完成的审片存档仍可读，新制作需按新规则建表。物件小到看不清时另补特写，按[十六区验收](19-regions.md)独立盲审。公开审片页的来源栏仅显示分类和数量。不要把私人来源表、授权记录、临时链接、原始图片和操作账本交给盲审者或提交到公共仓库。
