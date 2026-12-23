# wechat-auto

微信 4.x（Windows / `mmui::MainWindow`）**后台**自动化命令行工具：发文件、读消息、自动回复、一键撤回。
UI Automation 定位控件，Win32 消息执行操作。通常无需移动鼠标，但 Qt 和文件对话框可能激活窗口，前台归还仅尽力执行。

> 仅在 Windows 上运行；只对 `allow.chats` 白名单里的会话动作，默认只放「文件传输助手」。

---

## 1. 安装

```powershell
cd D:\codenote\wechat_auto
py -3.13 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e .
# 或者不装，直接用：$env:PYTHONPATH="src"; python -m wechat_auto.cli ...
```

依赖：`uiautomation`、`comtypes`（Windows 自带 Win32 API，无需 pywin32）。

复制配置：

```powershell
Copy-Item config.example.toml config.toml
```

## 2. 自检

```powershell
wechat-auto doctor
wechat-auto sessions
```

`doctor` 检查窗口与控件。如果列表缺失，先还原窗口并切到聊天页，等待渲染后再检查选择器。

## 3. 四个功能

### 发文件

```powershell
wechat-auto send-file 文件传输助手 .\报告.pdf .\数据.xlsx
```

点「发送文件」→ 在新出现的原生文件框写入完整路径并回读 → 异步投递一次 IDOK → 比对同名已完成气泡数量。校验超时不重发。若微信弹出二次发送确认，请手动核对。

### 读消息

```powershell
wechat-auto read 文件传输助手 -n 50            # 打印最近 50 条并落库
wechat-auto read 文件传输助手 -n 50 --no-save  # 只看不存
```

### 自动回复

```powershell
wechat-auto reply 文件传输助手            # 单轮；UIA 消息方向未知时也可能命中规则
wechat-auto reply 文件传输助手 --loop --rounds 20 --interval 5
```

规则在 `config.toml` 的 `[[reply.rules]]`，支持 `keyword` / `prefix` / `regex` / `always`，按 `priority` 从高到低匹配；带冷却、每日上限、免打扰时段，并会用 `is_recent_echo` 防自回环。

### 一键撤回

```powershell
wechat-auto recall 文件传输助手                     # 最后一条候选；建议指定唯一文本
wechat-auto recall 文件传输助手 --text "测试"        # 按文本定位
wechat-auto recall 文件传输助手 --index 3           # 按消息序号
```

仅点击菜单内的「撤回」，默认要求目标消息数量减少且新增系统撤回提示。方向未知时依赖微信实际菜单，索引从 0 起，排除时间和系统消息。文件传输助手是否有此菜单尚待实测。

## 4. 名册与导出

```powershell
wechat-auto roster sessions              # 会话列表（含置顶/未读/预览）
wechat-auto roster contacts              # 通讯录
wechat-auto roster members 某个群         # 群成员
wechat-auto roster profile 某人           # 联系人详情
wechat-auto roster raw --depth 6         # 原始控件树（排障用）

wechat-auto export --chat 文件传输助手    # 导出 JSON 到 data/export/
wechat-auto stats                        # 库内统计
```

## 5. 常用参数

| 参数 | 含义 |
| --- | --- |
| `-c/--config` | 指定 toml 配置 |
| `--dry-run` | 放在子命令前。文字、文件、撤回不连接微信；回复仍读取界面但不发送 |
| `send-text --no-verify` | 跳过回读校验（不建议） |
| `send-text/send-file/recall --force` | 跳过前台守卫，仍检查白名单 |
| `--quiet-ui` | 只走当前会话的直接动作（Invoke/Value），不回退到点击 |
| `--no-activate` / `--activate` | 显示微信时是否抢前台。默认取配置（`no_activate = true`）；`--activate` 回到旧行为 |
| `--offscreen` / `--no-offscreen` | 显示后是把窗口挪到屏幕外（默认）还是只压到 z 序最底 |

## 6. 目录结构

```
src/wechat_auto/
  win32.py       Win32 消息投递（SendMessageW / 窗口枚举 / 前后台）
  selectors.py   控件名与 aid 常量（版本变化时只改这里）
  models.py      Session / Message / SendResult / RecallResult
  diff.py        指纹、消息分类、增量窗口
  store.py       SQLite：会话、消息、发送、回复、撤回、导出
  config.py      toml 配置与白名单
  services.py    业务编排（send_text/send_file/read/reply/recall/roster/export）
  cli.py         命令行入口
  ui/
    client.py    主窗口：切会话、读消息、发文字、焦点归还、就绪自愈
    files.py     发文件（原生对话框）
    recall.py    撤回（右键菜单 + 确认框）
    roster.py    会话/通讯录/群成员/资料
    controls.py  UIA 树遍历小工具
tests/test_offline.py  离线单测（配置/指纹/存储/规则匹配）
tools/                 历史探针脚本（排障参考）
```

## 7. 设计要点

- **前台**：窗口消息不会移动真实鼠标。`focus_unchanged` 比较操作前后的光标和前台句柄，不代表中途从未激活。
- **不抢前台**：`[behavior] no_activate = true` 时用 `SW_SHOWNOACTIVATE` 显示，再把窗口移到 (-32000,-32000)（`offscreen = true`，默认）或压到 z 序最底；命令结束（`Service.close()`）自动挪回原坐标、原本隐藏的再隐藏。移出屏幕不影响 UIA 读取，用户看不到窗口，前台也不切换。
- **可验证**：发文字后回读输入框是否清空、消息列表是否出现该文本；发文件后等气泡；撤回后等系统提示。
- **白名单**：发送、撤回、read 和启用的自动回复检查 `allow.chats`，未命中时报 `ConfigError`。
- **可恢复**：会话列表没渲染（停在发现页 / 最小化）时 `ensure_ready()` 会点回「微信」标签并等待重建。

## 8. 排障

| 现象 | 处理 |
| --- | --- |
| `没找到左侧会话列表` | 微信没停在聊天页或被最小化；跑 `doctor`，必要时手动点回「微信」标签 |
| `输入框回读不一致` | UIA 写入被拦（输入框未聚焦）；重试或改用 `--force` |
| `点击「发送」后输入框未清空` | 发送按钮没点中；确认 `SEND_BUTTON_NAME` 与当前版本一致 |
| `未确认新增文件气泡` | 先检查实际消息、二次确认框和上传状态，再决定是否重试；同名旧气泡滚出窗口可能导致漏判 |
| `未找到可见的撤回菜单项` | 检查气泡位置、所属方、消息时效及菜单结构；未找到不代表超时 |
| `focus_unchanged=False` | 光标或前台句柄发生变化，检查是否还原过窗口或手动切换了前台 |

## 9. MCP 服务器与 Skill

`src/wechat_auto/mcp_server.py` 把同一套 `Service` 暴露成 MCP 工具（stdio，JSON-RPC 2.0，零第三方依赖）：

```powershell
python -u -m wechat_auto.mcp_server --config <仓库目录>/config.toml
# 不装包：python -u src/wechat_auto/mcp_server.py --config config.toml
```

工具（11 个）：`wechat_auto_doctor`、`wechat_auto_sessions`、`wechat_auto_read`、`wechat_auto_send_text`、`wechat_auto_send_file`、`wechat_auto_recall`、`wechat_auto_contacts`、`wechat_auto_members`、`wechat_auto_profile`、`wechat_auto_export`、`wechat_auto_stats`。
`--dry-run` 可让整个服务器默认只做检查。

### WorkBuddy

1. 在 `~/.workbuddy/mcp.json`（Windows：`C:\Users\<你>\.workbuddy\mcp.json`）写入：

```json
{
  "mcpServers": {
    "wechat_auto": {
      "type": "stdio",
      "command": "python",
      "args": ["-u", "-m", "wechat_auto.mcp_server", "--config", "D:/codenote/wechat_auto/config.toml"],
      "env": { "PYTHONPATH": "D:/codenote/wechat_auto/src" }
    }
  }
}
```

2. 把 `skills/wechat-auto/` 整个目录复制到 `~/.workbuddy/skills/wechat-auto/`。
3. 重启 WorkBuddy，新会话里问「有哪些 wechat_auto 工具」验证。

### DSH

在 profile 的 `cordis.patch.yml` 里注册同一个 `command`/`args`（serverName 用 `wechat_auto`），再把 `skills/wechat-auto/` 复制到 `~/.dsh/skills/`。

## 10. 测试

```powershell
$env:PYTHONPATH="src"
python -m pytest tests -q
```

端到端验证只对「文件传输助手」做，避免打扰真实联系人。
