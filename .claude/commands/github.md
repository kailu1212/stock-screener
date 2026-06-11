---
description: GitHub 工作流程指引：建倉、branch 規範、commit message、PR 建立與常用 gh 指令
---

# GitHub 工作流程

本專案目前**尚未推上 GitHub**（無 remote）。以下為建倉後的標準工作流程。

---

## 建立 Remote（首次）

```bash
# 在 GitHub 建立 repo 後
git remote add origin https://github.com/<user>/stock-screener.git
git branch -M main
git push -u origin main
```

---

## 日常開發流程

```bash
# 建 feature branch
git checkout -b feat/<feature-name>

# 開發、測試
docker compose exec backend pytest backend/tests/ -v

# commit
git add <files>
git commit -m "feat: <description>"

# push & PR
git push -u origin feat/<feature-name>
gh pr create --title "<title>" --body "<body>"
```

---

## Commit Message 規範

| Prefix | 用途 |
|--------|------|
| `feat:` | 新功能 |
| `fix:` | Bug 修正 |
| `chore:` | 維護、依賴更新 |
| `docs:` | 文件 |
| `refactor:` | 重構（無功能變更） |
| `test:` | 測試相關 |

---

## 常用 gh 指令

```bash
gh pr list                        # 列出 PR
gh pr view <number>               # 查看 PR 詳情
gh pr merge <number> --squash     # Squash merge
gh issue list                     # 列出 issues
gh issue create --title "..."     # 建立 issue
gh run list                       # 查看 CI 狀態
```
