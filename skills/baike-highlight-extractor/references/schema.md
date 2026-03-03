# Highlight Schema

Each highlight item uses this schema:

```json
{
  "baike": "词条名",
  "tag_title": "可记忆、吸引注意的短标签",
  "tag_belong": "原始句子",
  "tag_content": "包含原始句子的上下文段落",
  "tag_catalog": "目录路径（例如：形态特征_性别与遗传）",
  "tag_type": "摘要 | 猎奇/冷知识 | 特征/核心内容 | 与用户强相关 | 未解之谜"
}
```

Constraints:

- `tag_type` must be one of the 5 fixed values.
- `tag_belong` must be quoted from source markdown sentence.
- `tag_content` should preserve complete semantics and remain concise.
- One baike entry should output 5-10 items.
