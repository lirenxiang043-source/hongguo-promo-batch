---
name: hongguo-promo-batch
description: 红果短剧/漫剧推广素材的完整批量生产流水线——从抖音精准抓取带官方投放编号的爆款素材、补真实短链出分享口令清单，到建立文案库(口播原版ASR转写)与画面迭代库(Seedream 5.5换主体)，再到用豆包多开账号批量图生视频(15s)、严格串行剪辑(字幕标黄+多段录屏+logo)、质检与发布。当用户要"抓取红果推广素材""精准筛选投放素材""出分享口令清单""迭代画面""入文案库/画面库""用N张画面+N条口播批量生视频""一次跑多条成片",或遇到豆包生视频"未找到时长滑块""连续生成两个""账号额度/窗口状态"问题时使用。适用于成批(10条以上)生产红果推广视频,含多账号额度与页面状态根治方案。
agent_created: true
---

# 红果短剧推广 · 批量生产流水线

## 概览

把红果短剧/漫剧推广从「找素材」到「出成片」全链路串起来，专为**批量**（一批 10 条以上）生产设计：

**精准抓取 → 补链出口令清单 → 文案库+画面库 → 批量图生视频(15s) → 串行剪辑 → 质检 → 发布**

与两个更细分的 skill 的分工：
- `hongguo-douyin-material`：单条素材抓取/口播改写的细节
- `hongguo-promo-pipeline`：单条视频生成剪辑的细节
- **本 skill**：把两者连成批量流水线，并沉淀多账号额度管理、页面状态根治、双库联动等实战经验。

脚本顶部有机器特定的绝对路径，首次运行前先按 `references/configuration.md` 适配。

## ⚠️ 出片前必做：桥接时长自检（否则一直出 10s）

**这是本 skill 最容易踩的坑，务必先看。** gen_one.py 写 `'duration': 15` 只是"想要 15s"，
真正把豆包滑块推到 15s 靠的是桥接客户端 `app.asar` 里的键盘驱动代码（读滑块 max →
按 End 到最大档 → 面板关闭前校验）。豆包时长控件是 `div[role=slider]`，JS 改 `.value` 无效：

- **桥接是原版/旧版**（JS 改值写法）→ 滑块停在默认 **10s**，就是你看到的"一直生成 10s"
- **桥接打过补丁**（键盘驱动）→ 稳定出 15s

任何批量出片**之前**，先跑自检：

```bash
python scripts/patch_bridge.py check     # RESULT=OK 才能批量出片
```

- `RESULT=OK`：桥接支持 15s，正常跑。
- `RESULT=NEED_PATCH`：这就是 10s 根因。跑 `python scripts/patch_bridge.py apply` → 重启豆包多开客户端 → 重跑 check。
- `RESULT=UNKNOWN` / `NO_ASAR`：客户端版本无法自动修，改用内置键盘驱动补丁的豆包多开客户端。

`python scripts/patch_bridge.py doctor` 给出针对本机的一句话建议。打补丁细节见 `references/bridge-rootfix.md`。
即使没打补丁，`gen_one.py` 的时长硬拦截也会把 <14s 的片判失败并换号重出，10s 片不会流入发布。

## 决策树（先判用户需求属于哪一段）

| 用户说 | 走哪段 |
|---|---|
| "抓取 / 重新抓 / 精准筛选 / 出分享口令" | 阶段 A（1→2→3） |
| "文案入库吗 / 口播原版 / 迭代画面 / 生十张" | 阶段 B（4→5） |
| "用这几张画面+这段口播生视频 / 跑 N 条 / 一条一条来" | 阶段 C（6→7→8） |
| "发布 / 发到某账号" | 阶段 9 |
| 报"未找到时长滑块 / 连续生成两个 / 弹首页 / 10s不是15s" | 先跑 `python scripts/patch_bridge.py check`，再读 `references/bridge-rootfix.md` |

## 阶段 A｜精准抓取与口令清单

### A1 抓取
用 `hongguo-douyin-material` 的 `dy_login.py` / `dy_search.py` 抓登录态数据。
关键词必须同时覆盖 **红果短剧**（真人）和 **红果漫剧**（动态漫/仿真人剧），起量素材集中在漫剧线。
合并全量后存 `douyin_awemes_all.json`。

### A2 精准筛选 —— 核心判据（本次最重要经验）
**判断是否红果官方投放素材的唯一可靠判据 = 描述里带 `MMDD-渠道码-话术` 官方投放编号**，
例如 `1118-LYT-不用逐集解锁漫剧`、`1115-ZQW-别再解锁追漫剧了`。

- 正则：`\b\d{4}-[A-Z]{2,6}-`
- 必须**同时满足**：带编号 + 点赞≥100 + 编号月份≥11（剔除更早）
- **严禁**把"红果/短剧/免费/全集"当泛词正向匹配——会让蹭话题的普通追剧分享混进来。
  用户明确纠偏过："前面1234都不是我想要的，第五个才是"——第五个就是带编号的官方投放素材。
- 运行 `scripts/筛选精准_投放编号.py` → `filtered_precise.json`

### A3 补链 + 清单三件套
`scripts/补链_precise.py`（可见浏览器 + 登录态，做视频 ID 级校验，短码降级要剔除）→ `links_precise.json`。
`scripts/生成清单_precise.py` → HTML（卡片顶蓝框显示投放编号）/ CSV / TXT 三件套。
HTML 复制按钮用事件绑定 + `execCommand` 兜底，不要把 JSON 内联进 onclick（转义会坏）。

## 阶段 B｜文案库与画面库

### B1 文案库 —— 入"视频里的实际口播"，不是标题
**铁律**：文案库要的是视频里**实际念的口播**（从音轨 ASR 转写），不是 desc 标题/提词稿。

**铁律2：分类白名单** —— 文案库只允许 `短剧口播原版 / 漫剧口播原版 / 口播迭代 / 口播成片 / 多功能综述原版` 5 类。
抓取话术、优化话术、口播卡片、投放·精准、投放·短剧、其他话术等一律不入：
`build_copy_library.py` 有 ALLOWED_CATS 过滤，`文案库管理.py` 和页面也会拒绝非法分类。
2026-11-25 已把库从 414 条精简到 46 条，精简前备份 `文案库_精简前备份_1125.json`。
- 下载视频：`scripts/grab_precise_audio.py`
- 用宿主 `AudioTranscribe` 工具对 mp4 转录（不要自己接 ASR）
- 转写结果写入 `文案库_新增.json`，`cat` 用 `漫剧口播原版` / `短剧口播原版` / `多功能综述原版`，再 `scripts/build_copy_library.py` + `build_copy_library_html.py` 重建

**文案库增删改查**（直接操作 `文案库.json`，页面改动实时落盘）：
- `python scripts/文案库管理.py serve` → 打开 `http://127.0.0.1:8791`，页面支持搜索/分类/来源/排序 + 新增/编辑/删除/复制/导出
- 命令行：`list --q 关键词`、`add --text ... --cat ...`、`update <id> --text ...`、`del <id>`
- 不启动服务时直接双击 `文案库.html` 也能增删改查，改动存浏览器 localStorage，点「导出 JSON」落盘
- 每次写操作会同步写入 `文案库_手工.json` 覆盖层；日后重跑 `build_copy_library.py` 重建不会丢失手工改动

**铁律：每天抓取的下载视频必须清理**
- 下载到 `video_audio/` 的 mp4 只用于 ASR 转写；转写入库后立即运行 `
  `python scripts/清理下载视频.py --yes` 清空该目录（默认只列清单，`--yes` 才真删）
- 脚本只删 `video_audio/` 下的 mp4，不递归；成片目录、`promo/batch_out/raw`、
  `promo/batch_out/final_v2`、根目录成片一律不动
- 已配置每日 23:30 自动化兜底（`--hours 2`，避免误删刚下载未转写的视频）

关键坑：
- `build_copy_library.py` 的 `clean_desc` 正则会**剥离官方投放编号**。若想保留编号（精准素材核心标识），
  必须走 `文案库_新增.json` 的 `added` 分支（不经过 clean_desc）。
- HTML 需同步在 `build_copy_library_html.py` 的 CAT_COLORS 加新分类配色，否则新分类无色。
- 新增分类如 `投放·精准`（#e11d48）、配色要补。
- 条目 `id` 是稳定身份（基于首次入库正文），编辑正文也不要改 id，否则删除与覆盖层会错位。

#
**画面库增删改查**：`python scripts/画面库管理.py serve` → http://127.0.0.1:8792，页面可新增/编辑/删除/导出，改动写 `画面迭代库_手工.json` 覆盖层，重建 build_visual_library.py 时自动套用；删除只从库移除、不动磁盘图片。
## B2 画面迭代库 —— Seedream 5.5 + 固定场景换主体
- 生图统一用 **Seedream 5.5**（`HGP_IMG_MODEL` 可覆盖），`scripts/gen_image.py`
- 迭代模式 = **固定场景/光位/构图/道具，只换动物主体**（一次只换一个变量，否则数据无法归因）
- 先抽原视频帧看清原画面：`ffmpeg -v error -y -i in.mp4 -vf "fps=1/3" frames/f_%02d.jpg`
  实测推广素材是 1280×720 **横屏**，不是竖屏。
- 出图居中裁 16:9：`crop=1536:864:0:80,scale=1280:720`
- **水印铁律**：网关的 `source_watermarked` 标记**不可信**，Seedream 5.5 默认带"豆包AI生成"水印，
  批量生图后必须**无条件 delogo 擦除**右下角，并更新 `画面迭代库_生成记录.json` 的标记 + 重建缩略图。
- `scripts/build_visual_library.py` 重建 `画面迭代库.html`。
- 按张计费，动手前先告诉用户出几张。

## 阶段 C｜批量生视频与剪辑（本次核心工程）

### C0 桥接自检（强制前置）
```bash
python scripts/patch_bridge.py check
```
必须是 `RESULT=OK` 才继续。`NEED_PATCH` 就 `apply` + 重启客户端 + 重 check。
没有这一步，别人用原版桥接会每一条都出 10s（详见文首"出片前必做"）。

### C1 批量脚本
基于 `scripts/batch_l13.py` / `batch_b1.py`：一条一条**严格串行**（生视频→字幕→标黄→渲染），
已完成（raw+成片存在）自动跳过。口播全文常量 `ORAL`，所有条字节级一致。

```
HGP_ACCOUNTS=2,4 python batch_b1.py          # 指定账号池轮询
python batch_b1.py --one B1雨巷橘猫          # 单条验证
python batch_b1.py --gen-only / --render-only
```

### C2 生视频脚本 gen_one.py —— 两个根治补丁（务必保留）
1. **`single=1` 参数**：指定账号失败后**只提交1次就退出**，由 batch 层换号。
   - 没有它时：`resolve_account(preferred)` 忽略 tried，同一账号会连试7次，把窗口页面搞劣化、账号搞进 cooling。
   - batch 的 `gen()` 调用必须传第6个参数 `1`。
2. **`awaiting_confirmation` 自动确认**：每个任务只确认一次，避免卡在参数确认卡。
3. 出片后 ffprobe 核对时长，**<14s 硬拦截**：删残片 + 换号重出（退出码 3），10s 片绝不流入发布。

### C3 账号池规则（硬性）
- 选账号按 **1→7 顺序**，每账号每天**最多4条**视频，满了自动跳下一个；**图片不占额度**。
- 每账号**固定同一会话**，绝不新建对话（会话 URL 存 `canvas-account-conversations.json`）。
- 15s 是滑块最大档；滑块用**真实键盘事件**驱动（End 到最大档），JS 改 value 无效。
- 视频 15s 排队可能 10 分钟以上，桥接按**12分钟时间窗**恢复（不是次数上限）。

### C4 豆包桥接根治补丁 panelfix（在 asar 里，不在本 skill）
"未找到时长滑块"反复出现的根因：`page-composer.js` 的 `openTrigger` 只看 innerText 含
"比例/时长"就认定参数面板已展开 → 不点触发按钮 → 找不到滑块。复位后会话历史里恰好有这些词 → 误判。
每成功一条历史多一条，所以每次复位只能跑 2-3 条。

修法：新增 `panelAlive()` 检测**真实控件**（可见 `input[type=range]/[role=slider]` 或 16:9/9:16 比例按钮），
只有真控件存在才算面板打开；点触发按钮后轮询最多 3s 等 `panelAlive`。
改完打包 asar 并**重启豆包多开客户端**才生效。完整步骤见 `references/bridge-rootfix.md`。

### C5 剪辑与渲染
- `auto_subtitle.py <tag> "<口播>" 15.05` → 按标点切句、按字比 allocation
- `rebuild_ass.py <tag>` → 严格只高亮完整词 `红果短剧` + 顶部 AI 声明行
- `render_v2.py <tag> raw_<tag>.mp4` → 多段录屏叠加 + 手机框 + logo + 音效
  - `资源.mp4` 段由 `HGP_RES_FILE` 指定；文案含"资源非常丰富"时用资源段
  - 小说句匹配 `小说.mp4`；**若成片小说段显示电影列表，先验证素材本身**（抽帧确认素材没错）→
    素材没问题就直接**重渲染**（第一次渲染时素材可能正被写入）
- QC：`ffprobe` 15.05s / 1280×720；抽品牌句帧确认标黄+logo；抽小说段帧确认书城界面；
  录屏段要**动**（两帧像素变化 >20%），静态说明 setpts 偏移坏了。

## 阶段 9｜发布
`scripts/publish_range.py`，文件名编码参数：
`还得是红果短剧---#红果短剧 #你的短剧搭子---<task_id>.mp4`
任务 ID 用 `HGP_TASK_ID` 覆盖。发布助手日志确认"自主声明：已选择"+"Published"。

## 额度与窗口故障处理
今日额度耗尽是硬约束：每账号4条，10条批量至少需3个账号且窗口状态良好。
账号状态看 `GET http://127.0.0.1:3219/accounts`：
- `quota_exhausted` / used=4/4 → 今日无额度，明天刷新再跑
- `cooling` → 刚提交过，等冷却
- `needs_attention: 目标账号未出现输入框 / 未找到比例入口` → 窗口停在非输入页，需人工复位到"视频生成+16:9+15s"
- **"消息已提交但结果未确认"必须人工收片，绝不自动重发**（防重复烧额度）

## 资源索引
| 文件 | 何时读 |
|---|---|
| `references/configuration.md` | 首次运行，适配机器路径/常量/素材清单 |
| `references/precise-material.md` | 阶段 A 精准筛选判据与清单规范 |
| `references/libraries.md` | 阶段 B 文案库/画面库构建与坑 |
| `references/bridge-rootfix.md` | 阶段 C 报错根治：补丁、打包、重启、额度 |
| `references/batch-workflow.md` | 阶段 C 批量串行脚本细节与 QC 配方 |
| `scripts/patch_bridge.py` | 出片前必跑：`check` 自检桥接时长能力，`apply` 打补丁，`doctor` 给建议 |
| `scripts/` | 全部可复用脚本 |

## 交付规范
- 一次给三件套：HTML（看）/ CSV（进表格）/ TXT（复制）
- 成片放独立交付目录，命名 `红果推广_NN_主体.mp4`，主回复贴结论+清单，不只说"已生成"
- 批量条数先报进度（如 8/10），未完成的说清原因（额度/窗口）与补跑命令
