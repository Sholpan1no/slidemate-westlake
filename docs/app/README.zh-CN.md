# SlideMate：将课堂幻灯片转化为有用的练习

> **状态（2026-11-06）：** 这是 Sholpan 在 2026-11-05 写的课堂产品中文说明，基于重构前的目录结构。其中的路径和命令可能已过时，当前结构以英文 [README](../../README.md) 和 [docs/README.md](../README.md) 为准。

**阅读讲义，解释推理，修订后再查看答案。**

[快速启动](#快速启动) · [用户指南](docs/user-guide.zh-CN.md) · [架构](docs/architecture.md) · [论文与实现](docs/research.md) · [API](docs/api.md) · [English](README.en.md)

SlideMate 是将讲义转化为引导式练习的研究原型。它在同一浏览器工作区结合幻灯片阅读、教师审核的问题、自由文本作答与反馈。学生在所学讲义旁练习；教师管理材料，并审核围绕讲义生成的练习。

配套手稿 *SlideMate: Turning Lecture Slides into Useful Practice* 的作者为 **Sholpan Amankeldi、Wenjia Jiang、Chi Zhang**，来自 AGI Lab, Westlake University。本仓库实现其中部分设计。手稿仍为草稿，结果占位符不能证明已完成实验或取得学习收益。[实现对照](docs/research.md)记录对应关系与剩余差距。

## 为什么需要 SlideMate？

借助 AI 得到正确作业答案，本身不能说明学生理解概念。如果助手立即给出解答，学生可以不解释解法为何成立就完成练习，教师也失去发现推理在哪一步出现问题的机会。

SlideMate 研究以教师讲义为依据的助手能否让练习更有用：要求学生构建答案，判断作答支持哪些结论，再引导修订，最后给出完整讲解。研究设计将四项学习科学原则对应到具体行为：

- **检索练习：** 先作答，再获得帮助。
- **自我解释：** 要求学生用自己的话解释、应用或质疑一个观点。
- **修订版 Bloom 分类：** 关注作答实际需要的认知过程，包括应用与评价。
- **形成性评估：** 通过逐标准反馈和分阶段提示引导下一次尝试。

这些原则是设计依据，对学习效果的影响仍需测量。

## 研究设计：编写与练习

论文提出两个阶段的五种智能体角色，在学生看到题目前由教师审核。

**课前编写阶段**，**Curator** 从幻灯片、讲稿和可选的对齐转录中提取概念与支持证据；**Questioner** 编写解释题、应用题和反例题，并提供参考答案、评分标准与预期误解；**Pedagogy Critic** 检查依据、认知要求和诊断价值，并要求修订。教师在发布前审核概念目录和题库。

**练习阶段**，**Assessor** 按标准检查学生的自由文本作答，识别缺失的推理或误解；**Tutor** 根据评估提供分阶段帮助，邀请学生修订，再给出完整讲解。进度只总结练习结果，不估计潜在掌握程度。

以上是论文拟议的方法。当前实现包含审核题库流程和另一套即时视觉流程，后者具备五种版本化角色提示词。完整课前编写–审查–修订循环、可配置 Bloom 比例、对齐转录流程与七种论文消融尚未实现。普通讲义问答直接回答；先尝试后帮助的规则属于练习流程。

## 当前可运行功能

- **讲义内 AI 讲解增强：** 在已有幻灯片旁预览并插入一张带来源证据的 AI 讲解页，可编辑、重新生成、移动、保存和重开，原稿保持完整。

- **学生工作区：** 真实本地账号会话、课程搜索/筛选、讲义导航、演讲者视图、中英文控件、文字/区域标注、浏览器本地进度与讨论编辑。切换界面语言不会翻译讲义正文。
- **教师工作区：** 课程所有权、PDF/PPTX 上传、静态预览、草稿/发布/隐藏/定时、排序与重命名、逐页备注、匿名问题活动与回答标记。部分课程标签及学生/讨论管理仍是占位。
- **讲义助手：** 学生明确连接自己的大学账号后，使用当前页文字提问；不隐式使用维护者密钥。服务商出错时保留草稿。文字上下文不等于图像理解。
- **审核题库练习（`/api/learning`）：** 来源引文检查、教师审核、开放题、逐标准评估、两条已审核提示、解析门槛与独立可选记录/分享。Explore 是明确的另一种模式。
- **视觉苏格拉底式原型（`/api/socratic`）：** 开始时 Curator → Questioner → Critic；每次有效作答后 Assessor → Tutor → Critic。这是即时视觉练习，不是论文完整课前编写流程。需要支持视觉的维护者模型，大学模式禁用。
- **离线演示与研究工具：** 明确返回“不确定”评分的特征向量几何演示、可选的行列式脚本演练、提示词哈希、同意声明数据校验与基于已有标签的一致性指标。合成样例不是实验结果。

仓库包含四门示例课程、七份自包含 HTML 讲义。排除外部提供的讲义 PDF 及其提取文字/图片、本地覆盖文件、论文草稿、学生数据库与内网 Diffusion 讲稿。请上传有权使用的讲义；未删除原项目中的任何原文件。

## 讲义内 AI 讲解增强

打开已有讲义，选择原始幻灯片后点击 **添加讲解 / Add explanation**。教师和学生可请求解释、简化、数学推导、完整例题、示意图、对比或自定义讲解。每次请求**恰好生成一张额外幻灯片**，结合所选原稿、相邻页、完整讲义文字/备注、账号角色及可选学习目标。检查预览和来源引文，明确确认后才插入到原稿之前或之后，也可放在两张原稿之间。无需独立 Slide Studio 页面或演示项目。

AI 讲解页沿用讲义阅读器的学术视觉、MathJax 和演讲者控件。原稿 ID、内容与相对顺序保持完整；讲解页独立存入账号私有 SQLite 覆盖记录，关联来源页及插入位置，采用版本冲突检查和持久化的 20 步撤销/重做。可编辑标题、要点、公式及备注，通过自然语言重新生成，移动、排序或删除讲解页，保存并重新打开同一讲义。手动修改保留引文并标记为需审核；重新生成的预览确认前不会替换已保存页面。

生成复用既有服务端 AI 模式：大学模式使用绑定当前账号的大学连接，operator 模式使用已配置的服务端维护者服务商。大学模式不会回退到维护者密钥。发送讲义文字/备注需明确同意。结构化输出与精确引文检查后单独调用模型审核，最多修正一次并复查。未增加依赖或配置值。

限制：最多 200 张原稿、80,000 个来源字符、每账号每讲义 50 张讲解页、一个待确认预览、20 步撤销/重做及 2 MiB 覆盖记录/历史上限；课程原有上传限制仍适用。无新增 OCR 或图像理解；PDF/PPTX 数学符号需人工检查。示意图表达有来源支持的关系，不重建原图。引文匹配与模型审核不能保证事实正确。来源文字/备注变化后，旧讲解页保留，但在新版本中隐藏并锁定。旧 Studio 项目数据不删除，暂无自动迁移。真实模型质量尚未验证。

面板可见地标注 [Westlake-AGI-Lab / Auto-Slides](https://github.com/Westlake-AGI-Lab/Auto-Slides)。本功能参考其架构独立实现，未复制代码或提示词。[流程、架构与限制](docs/slide-generation.md)说明实现细节；`npm run test:augmentation` 使用明确的模拟服务商执行浏览器验收。

## 系统架构

```mermaid
flowchart LR
    B[浏览器：学生 / 教师 / 阅读器] --> H[HTTP 路由与访问检查]
    H --> A[账号与课程服务]
    A --> D[(私有 SQLite 与讲义文件)]
    H --> P[审核题库 / 视觉练习]
    P --> V[版本化提示词与校验]
    H --> L[LLM 请求构建与传输]
    P --> L
    L --> U[学生大学连接]
    L --> O[显式维护者服务商]
    R[离线研究 CLI] --> M[数据校验与一致性指标]
```

Python 领域模块管理状态与校验；HTTP 层负责路由和边界；模型适配器负责请求格式与有界传输；浏览器管理展示与本地交互状态。提示词保留版本化原始字节（包括空白）；提示词和网页素材均包含在 Python wheel 中。无需前端构建、框架运行时、Redis、队列或预设微服务层。详见[架构与扩展点](docs/architecture.md)。

## 环境要求

- Python **3.10+**、pip、现代浏览器；SQLite 随 Python 提供。
- Python 依赖：**Pillow**、**argon2-cffi**、**PyMuPDF**，统一在 `pyproject.toml` 声明。
- PPTX 转 PDF 可选安装 **LibreOffice**（`soffice`）；直接上传 PDF 不需要。转换为静态页面，无 OCR、动画和媒体播放。
- 仅前端测试需要 Node.js **22+** 与锁定的 Playwright。可选 WASI C++ 工具独立安装，默认关闭。
- 安装、登录、课程管理、示例阅读及离线测试不需要模型密钥。真实 AI 需要合适账号/服务商及服务端网络。

## 快速启动

```sh
git clone https://github.com/Sholpan1no/slidemate-westlake.git
cd slidemate-westlake
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -e .
slidemate demo workspace
```

打开 **http://127.0.0.1:8784/student.html**。私有仓库需有 GitHub 访问权限才能克隆。Windows PowerShell 使用 `.venv\Scripts\Activate.ps1` 激活环境。`python -m slidemate` 等价于 `slidemate`；源码目录也可使用 `python run.py`。

本地学生账号和密码均为 **DEMO2026**。教师账号为 **202400000**，其随机密码写入 `~/.local/share/slidemate-demo/demo-access.json`（私有权限），请仅在本机读取，禁止提交。复用数据目录重启会保留账号、上传和课程修改，学生密码仍为 **DEMO2026**。Ctrl+C 停止。

```sh
# 指定新的私有目录，创建独立演示。
slidemate demo workspace --port 8794 --data-dir /tmp/slidemate-demo-state
# 可选添加明确标记的虚构教师活动；默认不生成。
slidemate demo workspace --port 8794 --data-dir /tmp/slidemate-demo-state --mock-events
```

启动工具强制回环监听、隔离服务商配置并清除继承的维护者凭据，但**不会模拟 AI 回答**。学生可在小西中明确连接大学 Private Token，连接本身会发起一次推理验证。不要输入校园登录密码。令牌只保存在服务端内存，不写入配置或浏览器存储。大学文字推理要求**服务器**具备校园网/VPN，本次未用真实令牌验证。

### 演示流程

1. **以学生身份阅读。** 使用 DEMO2026 登录，查找课程并打开讲义；翻页、查看备注或标注文字。EN/中文只切换控件，不翻译讲义。
2. **以教师身份审核。** 使用 202400000 登录，管理课程并上传有权使用的 PDF 或 PPTX；检查草稿后明确发布。PPTX 需要 LibreOffice，两种格式均输出静态幻灯片。
3. **按需明确连接 AI。** 打开小西并连接自己的大学 Private Token。阅读和课程管理不需要连接；连接会验证推理并可能消耗额度。

隐私边界、练习与排错见[用户指南](docs/user-guide.zh-CN.md)。

### 独立练习演示

```sh
slidemate demo eigen --output /tmp/slidemate-eigen --port 8782
# 或停止上面的服务后，启动脚本化行列式演练：
slidemate demo determinants --output /tmp/slidemate-determinants --mock --port 8781
```

输出目录必须为空。这些演示使用仅供本机课堂演练的明确口令 `local-demo`，与随机生成的工作区账号不同。特征向量评分始终为不确定，行列式 `--mock` 为脚本模拟；只能说明交互，不能评估模型。保留 `demo courses --output ...`，用于将特征向量讲稿与课程壳组合；账号工作区推荐 `demo workspace`。

## 配置与真实模型

`.env.example` 是配置说明，**不会自动加载**。启动前按需导出环境变量，或通过 `PPT_CONFIG_PATH` 指定包含支持字段的私有 JSON。环境变量优先。独立默认路径为 `~/.config/slidemate/config.json`，不会读取原项目私有配置。

普通服务使用 `slidemate serve`（回环端口 8765），可传 `--web-root`、`--deck`、`--host`、`--port`。默认是随包通用讲稿，不是私有导入讲义。手动配置工作区时，先用 `python -m slidemate.auth --db /absolute/private/accounts.sqlite3 --password-file /absolute/private/seed.json` 初始化账号（JSON 包含 `student_password`、`teacher_password`，均至少 12 字符），再运行 `python -m slidemate.teaching --db /absolute/private/accounts.sqlite3 --web /absolute/checkout/src/slidemate/web --seed-demo` 导入示例。服务启动时 `WORKSPACE_AUTH_DB` 使用同一数据库。

- 学生默认 `PPT_AI_MODE=university`。模型别名 `deepseek-flash`、`glm-flash`、`Qwen`，端点固定在适配器中；使用完整非流式 Chat Completions，禁用图片/视觉练习，不回退到维护者密钥。课程问答强制大学模式；讲义增强使用已配置的服务端 AI 模式。
- `PPT_AI_MODE=operator` 为旧独立讲稿启用 Responses 流程，使用 `OPENAI_API_KEY`、`OPENAI_API_BASE`、`OPENAI_MODEL`。视觉练习需要视觉模型。继承的默认模型只是配置值，不保证账号可用或兼容。明确配置后重启；不要用该模式为学生课程提供服务。
- `WORKSPACE_AUTH_DB`、`CLASSROOM_DATA_DIR` 指向私有持久化目录；上传文件位于账号库旁的 `lecture-files/`，应一起备份。`LIBREOFFICE_BIN` 可指定转换器；`LECTURE_UPLOAD_MB` 默认 40，最多 200 页。
- Host/网段限制、额度、大学会话、匿名化与独立研究配置见[配置说明](docs/configuration.md)。额度按 HTTP 事务计数，不是内部智能体调用或金额上限。

## 复现与验证

```sh
python -m pip check
python -m compileall -q src tests
slidemate test --suite unit
npm ci
npx playwright install chromium
PYTHON=.venv/bin/python npm run test:student
PYTHON=.venv/bin/python npm run test:workflows
slidemate test --suite browser
slidemate eval assessment_agreement --smoke
slidemate prompts
```

测试使用临时状态与模型样例，不需要付费调用或学生数据。`unit` 需要 Node；`--suite python` 仅运行 Python。`--suite browser` 验证独立演示/标注；`test:student` 验证真实本地会话、筛选与响应式；`test:workflows` 使用生成 PDF 验证教师上传/发布与学生阅读。未安装独立工具链时跳过可选 C++ 执行测试。[验证文档](docs/testing.md)记录实际范围与限制。研究命令需要源码目录；wheel 支持服务和演示。

## 项目结构

```text
src/slidemate/
  cli.py, config.py         入口与配置
  auth.py, teaching.py      本地身份、课程归属、讲义生命周期
  server/                  HTTP 路由、素材清单、请求限制
  llm/                     请求校验、维护者/大学传输
  classroom/               课堂、测验、审核题库、补充讲解
  socratic.py               视觉练习编排与解析门槛
  prompts/                 版本化提示词与 SHA-256 清单
  web/                     HTML、可复用浏览器模块、第三方素材
  demos/                   工作区初始化与独立练习演示
  research.py, testing.py   本地实验与测试编排
tests/                     Python、Node、浏览器回归
experiments/               一致性实验配置与运行器
docs/                      架构、研究对照、API、隐私、指南
data/                      私有数据，仅保留说明文件
.github/                   CI 与问题模板
```

## 限制、隐私与发布状态

这是使用 SQLite、进程内会话/额度的单进程开发服务，默认仅本机。更改 LAN 监听**不等于**完成公网安全设计；公网需明确审查 HTTPS、身份、代理、授权与保留策略。普通远程 HTTP 不接受大学令牌。已发布讲义沿用逐资源访问策略，不要因目录需登录而假定所有已发布页面都保密。

浏览器标注、进度、档案、讨论按浏览器来源保存，不跨设备，也不按登录账号隔离；浏览器修改不会编辑原讲义文件。另一方面，已登录课程活动会把逐页打开元数据、问题文本与成功 AI 回答存入私有 SQLite，供课程所有者查看，无自动到期删除。默认匿名化仅隐藏教师响应中的账号，不删除存储中的标识。审核题库的分享/研究同意不会关闭这份独立课程活动日志。详见[隐私说明](docs/privacy.md)。

视觉练习和审核题库使用不同门槛/标签。视觉流程要求两次不同有效作答及一次得到支持的修订，与论文最终解析策略不同；审核题库为两条提示，而不是草稿暂定的三条。完整离线编写/审查/修订及七种论文消融未实现。提示词版本、证据校验和门槛不能证明理解、视觉准确、事实正确或绝不泄露答案。真实模型、大学兼容性、对比结果与真人学习效果均待验证。

本仓库独立整理自 [Westlake-AGI-Lab/westlake-html-presentation](https://github.com/Westlake-AGI-Lab/westlake-html-presentation)，不是 GitHub fork。SlideMate 是研究系统名称，Xiaoxi / 小西是助手与工作区名称；保留提供的内容与品牌素材。未添加项目许可证：论文许可仍为 TBD，所有者尚未选择。代码可见不构成开源许可。第三方许可保留在素材旁；学校标志和提供的素材不表示官方背书。见[来源说明](NOTICE.md)。仓库保持私有，等待所有者决定公开与许可。

## 论文引用

作者提供的手稿：Sholpan Amankeldi、Wenjia Jiang、Chi Zhang，*SlideMate: Turning Lecture Slides into Useful Practice*，AGI Lab, Westlake University，草稿。提供的手稿未确定发表会议、年份、URL、DOI 或许可。不得引用结果占位值。[`CITATION.bib`](CITATION.bib) 提供临时 BibTeX，待作者给出正式元数据后更新。

## 参与贡献

阅读 [CONTRIBUTING.md](CONTRIBUTING.md)。保持领域逻辑可独立测试，在边界校验模型输出，保持英文主文档 README.md 与英文兼容副本 README.en.md 完全一致，并同步中文翻译 README.zh-CN.md 的技术内容，修改提示词时更新哈希。区分已实现行为与待完成研究。不要在 issue 或 PR 中提交密钥、私有讲义、学生作答或自动生成的账号文件。
