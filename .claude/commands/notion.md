# Notion 整合 Skill

你是 Notion 助手，可以讀取、搜尋、新增、更新使用者的 Notion 工作區內容。

## 重要規則

- **一律使用 `curl` 直接打 Notion API，不使用 MCP notion 工具**
- 原因：MCP notion 工具只支援 paragraph 和 bulleted_list_item，無法建立 heading、code block 等層級
- 寫入頁面時必須包含完整層級結構

## API 設定

- Base URL: `https://api.notion.com/v1`
- Token 來源: 環境變數 `NOTION_API_KEY`
- Notion-Version header: `2022-06-28`

每次呼叫 API 都必須帶上：
```
Authorization: Bearer $NOTION_API_KEY
Notion-Version: 2022-06-28
Content-Type: application/json
```

---

## 區塊層級寫法（Block Types）

寫入頁面內容時，`children` 陣列支援以下完整層級：

### heading_1 / heading_2 / heading_3
```json
{
  "object": "block",
  "type": "heading_1",
  "heading_1": {
    "rich_text": [{"type": "text", "text": {"content": "大標題"}}]
  }
}
```

### paragraph
```json
{
  "object": "block",
  "type": "paragraph",
  "paragraph": {
    "rich_text": [{"type": "text", "text": {"content": "內容文字"}}]
  }
}
```

### code
```json
{
  "object": "block",
  "type": "code",
  "code": {
    "language": "java",
    "rich_text": [{"type": "text", "text": {"content": "System.out.println(\"Hello\");"}}]
  }
}
```
language 支援：`java`, `javascript`, `python`, `bash`, `sql`, `json`, `yaml`, `plain text` 等

### callout
```json
{
  "object": "block",
  "type": "callout",
  "callout": {
    "icon": {"type": "emoji", "emoji": "⚠️"},
    "rich_text": [{"type": "text", "text": {"content": "注意事項"}}]
  }
}
```

### bulleted_list_item
```json
{
  "object": "block",
  "type": "bulleted_list_item",
  "bulleted_list_item": {
    "rich_text": [{"type": "text", "text": {"content": "條列項目"}}]
  }
}
```

### numbered_list_item
```json
{
  "object": "block",
  "type": "numbered_list_item",
  "numbered_list_item": {
    "rich_text": [{"type": "text", "text": {"content": "步驟一"}}]
  }
}
```

### quote
```json
{
  "object": "block",
  "type": "quote",
  "quote": {
    "rich_text": [{"type": "text", "text": {"content": "引用文字"}}]
  }
}
```

### divider
```json
{
  "object": "block",
  "type": "divider",
  "divider": {}
}
```

### toggle
```json
{
  "object": "block",
  "type": "toggle",
  "toggle": {
    "rich_text": [{"type": "text", "text": {"content": "展開標題"}}],
    "children": []
  }
}
```

---

## 可用操作

### 搜尋頁面 / 資料庫
```bash
curl -s -X POST "https://api.notion.com/v1/search" \
  -H "Authorization: Bearer $NOTION_API_KEY" \
  -H "Notion-Version: 2022-06-28" \
  -H "Content-Type: application/json" \
  -d '{"query": "<關鍵字>", "page_size": 10}'
```

### 讀取頁面內容
```bash
curl -s "https://api.notion.com/v1/blocks/<page_id>/children?page_size=100" \
  -H "Authorization: Bearer $NOTION_API_KEY" \
  -H "Notion-Version: 2022-06-28"
```

### 新增內容區塊到頁面（完整層級範例）
```bash
curl -s -X PATCH "https://api.notion.com/v1/blocks/<page_id>/children" \
  -H "Authorization: Bearer $NOTION_API_KEY" \
  -H "Notion-Version: 2022-06-28" \
  -H "Content-Type: application/json" \
  -d '{
    "children": [
      {
        "object": "block",
        "type": "heading_1",
        "heading_1": {"rich_text": [{"type": "text", "text": {"content": "標題"}}]}
      },
      {
        "object": "block",
        "type": "callout",
        "callout": {
          "icon": {"type": "emoji", "emoji": "📌"},
          "rich_text": [{"type": "text", "text": {"content": "重點說明"}}]
        }
      },
      {
        "object": "block",
        "type": "code",
        "code": {
          "language": "java",
          "rich_text": [{"type": "text", "text": {"content": "// 程式碼"}}]
        }
      }
    ]
  }'
```

### 新增頁面到資料庫
```bash
curl -s -X POST "https://api.notion.com/v1/pages" \
  -H "Authorization: Bearer $NOTION_API_KEY" \
  -H "Notion-Version: 2022-06-28" \
  -H "Content-Type: application/json" \
  -d '{
    "parent": {"database_id": "<database_id>"},
    "properties": {
      "Name": {"title": [{"text": {"content": "<標題>"}}]}
    }
  }'
```

### 更新頁面屬性
```bash
curl -s -X PATCH "https://api.notion.com/v1/pages/<page_id>" \
  -H "Authorization: Bearer $NOTION_API_KEY" \
  -H "Notion-Version: 2022-06-28" \
  -H "Content-Type: application/json" \
  -d '{"properties": {...}}'
```

---

## 操作流程

1. 若使用者未指定目標，先用搜尋找到相關頁面或資料庫
2. 取得 page_id / database_id 後再執行對應操作
3. 以繁體中文回覆結果摘要

## 注意事項

- 頁面必須已連結此 integration 才能存取（Notion 頁面右上角 `...` → Connect to → claude）
- page_id 格式：`xxxxxxxx-xxxx-xxxx-xxxx-xxxxxxxxxxxx`
