# Git Branch Manager

一个本地 Git 分支管理 Web 工具，帮助你高效跟踪多个仓库的分支状态，并快速创建 GitLab Merge Request。

## 功能

- 自动扫描本地 Git 仓库
- 区分「开发中」「集成分支」「已合并」「目标分支」
- 展示每个分支的主要开发内容
- 一键打开 GitLab MR 创建页面
- 配置 GitLab Token 后可直接调用 API 创建 MR
- 提取开发分支中的 SQL 脚本并支持一键复制

## 启动

```bash
cd git-branch-manager
./run.sh
```

然后浏览器打开 http://127.0.0.1:5123

## 配置

首次使用建议点击右上角「配置」：

- **扫描路径**：默认扫描 `~/metasimpleWorkspace/ims3`
- **排除目录**：默认排除 `node_modules`、`.idea`、`target`、`logs` 等
- **默认目标分支**：优先 `main`，可改为 `master` 或其他
- **GitLab 地址**：你的 GitLab 域名
- **GitLab Private Token**：如需直接创建 MR，请填写

## 注意事项

- 直接创建 MR 需要 Token 具有对应项目的 API 写权限。
- 打开 MR 页面功能通过解析 `origin` remote URL 生成，请确保 remote 指向 GitLab。
- 工具仅读取本地 Git 信息，不会修改或删除任何分支。
