# 给 AI Agent 的读库指南

这是我（库主）的 Obsidian 知识库，也是我和所有 AI agent（Claude Code / Codex / Muse 等）共享的信息中枢。
开始任何任务前，请按下面的顺序获取上下文。

## 1. 先了解我
1. `About-Me/identity.md` —— 我是谁、目标、长期偏好。**由我手写，agent 只读，不要修改。**
2. `About-Me/preferences.md` —— agent 观察到的偏好。可以追加，但每条必须写明依据（来自哪篇笔记或哪次对话）和日期。
3. `About-Me/current-focus.md` —— 最近 14 天的关注点，由 vaultbeat 每天自动生成，不要手改。

## 2. 再看最近发生了什么
- `Daily/` 最近 7 天的日记。`<!-- vaultbeat:... -->` 标记之间的内容是自动生成的收藏汇总。
- `Inbox/X/<日期>/` 是 X 收藏，每条一篇笔记，frontmatter 里有 `tags`、`url`、`author`。

## 3. 找资料
- 按标签检索：frontmatter 的 `tags` 字段，或正文里的 `#标签`。
- 引用库里的内容时，用 `[[路径|标题]]` 双链，方便我回溯。

## 4. 写回规则
- 允许直接修改笔记，但**不要删除**自动生成的标记块，也不要改 `.vaultbeat/` 下的文件。
- 新建的分析、总结、交接材料放进 `Agents/<agent 名>/`，文件名格式为 `YYYY-MM-DD-主题.md`。
- 做完一件值得其他 agent 知道的事，就在当天 `Daily/` 末尾追加一行：`- [agent名] 做了什么 → [[链接]]`。
- 不要编造事实或数字。不确定的内容要标明「待确认」。
