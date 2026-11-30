# ghweek

> `git log` tells you what changed. ghweek tells you **what happened this week**.

把任意 GitHub 仓库在一个时间窗口内的全部动静，压成一页能直接读、直接贴、直接喂给模型的 Markdown。

## 它解决的痛点

维护一个仓库，每周要交周报 / 写 release notes，于是你打开 GitHub 开始手动翻：

- Commits 页面，200 条 `Merge pull request #...`，看不出哪些是真的改动
- Pull requests 页面，`is:pr is:merged merged:>2026-11-23` 要自己拼搜索语法
- Issues 页面，按 `updated` 排序，混着一堆机器人
- Releases 页面，只告诉你版本号
- 最后打开四个 tab，复制粘贴半小时，写出一段"本周更新若干"

关注别人的项目也一样：`releases` 只有 tag 和一堆 changelog，**看不出这个项目最近是死是活、谁在干活、issue 有没有人管**。

而当你想把一个项目的近期动向丢给 AI 总结时，直接把 200 条 commit message 贴过去，模型只会给你一段没用的概括。

**ghweek 就是那个"时间切片"**：一条命令，把窗口内的 commits / merged PR / 新开 issue / 关闭 issue / release / 贡献者排行，整理成结构化的 Markdown。

## 安装

单文件，Python 3.8+，标准库，无依赖：

```bash
curl -fsSL https://raw.githubusercontent.com/jiang114514s/ghweek/main/ghweek.py -o ~/.local/bin/ghweek
chmod +x ~/.local/bin/ghweek
```

Windows 用 `python ghweek.py ...` 也一样跑。

## 用法

```bash
ghweek sharkdp/fd                      # 最近 7 天
ghweek torvalds/linux --since 30d      # 时间窗：7d / 2w / 3m / 2026-11-01
ghweek owner/repo --limit 60           # 每个列表最多列多少条
ghweek owner/repo --out weekly.md      # 写文件（周报存档）
ghweek owner/repo --json               # 原始数据，自己接管道
```

| 参数 | 作用 |
| --- | --- |
| `repo` | `owner/repo`，必填 |
| `--since` | `7d` / `2w` / `3m` / `2026-11-01`，默认 `7d` |
| `--limit` | 每个列表最多列多少条，默认 20 |
| `--out` | 写入文件而不是 stdout |
| `--json` | 输出采集到的原始 JSON |

设 `GITHUB_TOKEN`（或 `GH_TOKEN`）后 API 限额从 60/h 提到 5000/h —— 大仓库一次摘要要几十个请求，不设很快就被限流。

## 输出长这样

```markdown
# sharkdp/fd: 2026-10-01 to 2026-11-30

> A simple, fast and user-friendly alternative to 'find'

**30 commits** by 11 contributors | **18 merged PRs** | **8 new issues** (4 closed) | **2 releases**

## Releases

### v10.5.2 (2026-11-07)

## Bugfixes
- Fix invalid syntax in zsh completions. See #2216
- Write raw bytes instead of replacing them with U+FFFD ...

## Merged
- #2243 fix: keep the ./ prefix in {} placeholders for names that start with - (@r00tkrnl)
- #2105 Escape Unicode line/paragraph separators (@nikolauspschuetz)
- #2223 build(deps): bump softprops/action-gh-release [`dependencies` `github_actions`]

## New issues
- #2236 [BUG] Exec placeholder without extension passes dash file names as options (@curious-rabbit)
- #2217 Speed up Windows startup by delay-loading unused DLLs (@azchohfi)

## Contributors

| who | commits |
| --- | --- |
| @tmccombs | 20 #################### |
| @r00tkrnl | 1 # |
```

两种典型用法：

```bash
# 1) 写周报：存成本地文件，加两句自己的话就发
ghweek myorg/myrepo --since 1w --out notes/weekly.md

# 2) 给模型：直接管道过去，让它提炼要点
ghweek someorg/somerepo --since 30d | claude -p "这个项目最近 30 天最值得注意的三件事是什么？"
```

## 设计取舍

- **只读公开东西，且只要一次**：不 clone、不建索引、不留缓存。每次运行都是新鲜的。
- **不做 diff 统计**（+1204/-388）：那需要拉每个 commit 的详情，几十倍的请求量。想看行数用 `git log --shortstat`。
- **不评判项目健康度**：不给你打分、不给结论，只给事实，判断留给人（或模型）。
- **输出是 Markdown 而不是 TUI**：能存、能贴、能 diff、能进任何 `pipeline`。TUI 看完就没了。

## 和别的工具的区别

| 工具 | 做的事 |
| --- | --- |
| `github-changelog-generator` | 从 PR 标签生成 **某个版本** 的 changelog |
| `repomix` | 把 **当前代码库** 打包成一份文件给模型 |
| gh-dash / spool / gh-notifs | **待办视角**：谁在等你、什么没读 |
| **ghweek** | **时间视角**：这 N 天这个仓库发生了什么，一页说清 |

它们互补：repomix 回答"代码长什么样"，ghweek 回答"这周发生了什么"，gh-dash 回答"谁在等我"。

## License

MIT
