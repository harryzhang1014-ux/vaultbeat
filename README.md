# vaultbeat

> Every day, pull what you saved (X bookmarks first) into your Obsidian vault, so every AI agent you use — Claude Code, Codex, Muse — works from the same context about you.

vaultbeat 是一个**每天运行一次的心跳任务**：把你在各平台收藏的内容（先支持 X 收藏）整理成 Obsidian 笔记，并维护一份「关于你」的档案。这样不管你用哪个 agent，都能从同一个知识库读到最新的上下文。

```
开源仓库（这个项目，只有代码）         你的私有知识库仓库
vaultbeat ──── 每天由 GitHub Actions 运行 ───▶  Inbox/X/2026-11-23 - 作者 - 标题.md
                                             Daily/2026-11-23.md
                                             About-Me/当前关注点.md
                                             AGENTS.md  ← 各 agent 的读库指南
                       ┌───────────────┬─────────────┴──────────┐
                Obsidian（Mac 端用      Claude Code / Codex      Muse
                obsidian-git 自动拉取）   （本地读取仓库）          （通过 GitHub 连接器）
```

**代码和数据始终分开：** 本仓库开源，只放代码；你的笔记和个人档案只放在你自己的私有仓库。

## 功能（v0.1）
- 通过官方 X API（OAuth 2.0，权限为 `bookmark.read`）增量拉取收藏，按推文 ID 去重
- 长推和引用推都保留全文；短链接会还原成原始链接；外链文章会抓取标题和正文摘录
- 可选：用 Claude 生成标题、摘要、要点和主题（存进 `topics` 属性或 `tags`，语言可配置）；摘要放在原文之后，单独标注为「机器生成，未核实」
- 每条收藏写成一篇来源笔记，文件名格式和存放目录都可配置；会跳过知识库里已经存在的同一帖子（按 `archive_id` 判断，手动保存的也算）
- 当天的日记里自动维护一个汇总区块；日记不存在时按你的日记模板新建，你手写的内容不会被改动
- 根据最近 N 天的收藏，自动生成 `About-Me/当前关注点.md`（高频主题、常收藏的作者、最近收藏）
- `vaultbeat init-vault` 会往知识库里放入 `AGENTS.md`、`CLAUDE.md` 和 `About-Me/` 模板

## 快速开始

### 1. 申请 X 开发者应用
在 <https://developer.x.com> 创建一个应用，开启 OAuth 2.0：
- 类型：Native App（公开客户端）即可
- 回调地址：`http://127.0.0.1:8765/callback`
- 权限范围：`tweet.read users.read bookmark.read offline.access`

X API 按调用次数计费，读取自己的收藏属于 Owned Reads，**以官方定价页和你后台的实际扣费为准**。

### 2. 本地授权一次，拿到 refresh token
```bash
pip install "vaultbeat[llm] @ git+https://github.com/harryzhang1014-ux/vaultbeat"
export X_CLIENT_ID=你的ClientID
vaultbeat auth x --out x_refresh.token
```

### 3. 初始化知识库，并在本地试跑
```bash
vaultbeat init-vault ~/path/to/vault
export X_REFRESH_TOKEN=$(cat x_refresh.token) X_REFRESH_TOKEN_OUT=x_refresh.token
vaultbeat run --vault ~/path/to/vault
```
没有设置 `ANTHROPIC_API_KEY` 时，笔记照常写入，只是不生成摘要和主题。

### 4. 在私有知识库仓库里配置每日心跳
把 [`examples/vault-heartbeat.yml`](examples/vault-heartbeat.yml) 复制到知识库仓库的 `.github/workflows/heartbeat.yml`，再按文件开头的说明配置好 Secrets。默认每天北京时间 07:00 运行。

> X 每次刷新 token 时，可能会换发一个新的 refresh token。workflow 会用 `SECRETS_PAT` 把新 token 写回 Secrets，否则第二天就会认证失败。

### 5. 让各个 agent 用起来
- **Claude Code / Codex**：在知识库目录下工作，或者把知识库加为额外目录。它们会读取 `CLAUDE.md` / `AGENTS.md`。
- **Muse**：通过 GitHub 连接器授权访问知识库仓库，再告诉它先读 `AGENTS.md`。
- **Obsidian**：安装 obsidian-git 插件，开启自动拉取。

## 配置
见 [`vaultbeat.example.yaml`](vaultbeat.example.yaml)。密钥只从环境变量读取，见 [`.env.example`](.env.example)。

## 扩展新的数据来源
实现 `vaultbeat.sources.base.Source`（`name`、`inbox_dir`、`fetch_new(state)`），然后在 `pipeline.build_sources` 里注册。计划中的来源：RSS、YouTube、微信公众号、论文。

## 开发
```bash
python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev,llm]"
pytest -q
```

## License
MIT
