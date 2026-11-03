# User guide / 使用说明

## Start / 启动

Install with `python -m pip install -e .`, then run `slidemate demo workspace`. Open http://127.0.0.1:8784/student.html. Read generated passwords locally from `~/.local/share/slidemate-demo/demo-access.json`; student ID is DEMO2026 and teacher ID is 202400000. Do not publish that file. A reused data directory preserves edits and accounts. Use `--port` if the port is occupied, `--data-dir` for a new isolated demo. Stop with Ctrl+C.

安装后运行上述命令，在本机读取随机密码。复用数据目录会保留账号与修改；端口占用可用 `--port`，独立演示可用 `--data-dir`。不要公开密码文件。

## Student / 学生

1. Sign in, search/filter a course, select a lecture. Four courses/seven HTML examples are bundled. Interface EN/中文 does not translate content.
2. Navigate slides, open contents, use notes/highlights or presenter view. Browser annotations remain local and do not modify the source file.
3. Open Xiaoxi. For real campus text inference, explicitly connect your own Private Token and choose an available alias. Never enter campus login passwords. Connecting probes the provider and may consume quota; it does not send your question draft automatically. Send explicitly, or disconnect to delete the in-memory connection.
4. My progress and local discussions represent browser activity, not grades, institutional records or cross-device synchronization. Shared profiles retain records after sign-out.

登录→筛选课程→选择讲义；阅读、标注和演讲者模式均可使用。小西需明确连接自己的大学令牌；连接会验证推理但不会自动发送草稿。进度/讨论是浏览器本地数据，不代表成绩，也不按账号隔离。

## Teacher / 教师

1. Sign in as the generated teacher. Open Courses, manage an example course or create a new one.
2. Upload a permitted PDF; PPTX additionally requires LibreOffice. Default 40 MiB, at most 200 pages. Processing is synchronous; retry the file on failure. No OCR; image-only PDF text can be empty.
3. Review the Draft, extracted text and rendering. Publish explicitly. Hide/Unpublish removes student access. Scheduled publication takes effect on the next catalog/resource request.
4. Inspect per-slide questions/answers, save notes, flag answers. Unsaved note drafts survive reader loading and slide switches within the open lecture; reload/navigation away can discard unsaved drafts. Default anonymization hides IDs in teacher responses, but question/answer text remains stored in SQLite without automatic expiry.
5. Replacement creates a new Draft and archives the prior version. Deletion removes the lecture, its activity and unshared uploaded versions; unrelated/shared files remain. Back up private database and lecture-files together before destructive operations. No version restoration UI is provided.

教师可创建课程、上传/审核/发布讲义、查看逐页提问与保存备注。PPTX 是静态转换，无原动画；扫描 PDF 无 OCR。课程问题和成功回答会存入私有数据库。替换保留旧版本，删除会清理该讲义及未共享上传版本，操作前一起备份数据库与文件。

## Practice / 练习

The separate `slidemate demo eigen --output /tmp/slidemate-eigen` demonstration has five reviewed concepts with uncertain offline assessment. Written attempts unlock staged assistance. It is not model evaluation. The visual Practice action in a vision-enabled standalone operator deck uses a separate stricter two-attempt/revision gate; university mode disables it. Source lecture content remains visible, so assistance gates are not exam access control. See the research audit for paper differences.

独立特征向量演示的离线评分始终“不确定”；视觉练习需要支持视觉的独立维护者模式，大学模式禁用。提示门槛不是考试防作弊。不要据此声称模型准确率或学习收益。

## Troubleshooting / 排错

- `Address already in use`: choose another port; leave the original demo running.
- AI disconnected: check server campus/VPN connectivity, quota and token; no maintainer-key fallback exists. Do not post tokens or provider response bodies to issues.
- PPTX unavailable: install `soffice` or set `LIBREOFFICE_BIN`, restart; direct PDF upload remains available.
- Empty extracted text: scanned documents have no OCR; text-only AI lacks visual understanding.
- Browser history seems shared across accounts: local records are origin-scoped; use separate browser profiles for isolation.
- Missing Node/browser: install test dependencies with `npm ci` and `npx playwright install chromium`; Node is not needed for normal serving.

端口冲突请换端口；AI 排错先检查服务器网络/令牌/额度；PPTX 需转换器；扫描件无文字不等于已理解图片；共用浏览器会保留本地记录。完整配置见 configuration.md。

On macOS with Python 3.14, if an editable install succeeds but the module cannot be imported, check whether the generated `.pth` file is marked hidden. Python skips such files. Clear that local file flag with `chflags nohidden .venv/lib/python*/site-packages/__editable__*.pth`, or use `python run.py` from the checkout. This changes only the generated environment; never commit it.

macOS / Python 3.14 若可编辑安装成功但无法导入，请检查生成的 `.pth` 隐藏标记；上述命令可清除本地标记，也可从源码使用 `python run.py`。不要提交虚拟环境。
