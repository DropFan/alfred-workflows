# Workflows

每个子目录对应一个可独立安装和发布的 Alfred Workflow。

建议结构：

```text
workflow-name/
├── README.md
├── CHANGELOG.md
├── info.plist
├── icon.png
└── src/
```

如果脚本数量很少，可以直接放在 Workflow 目录，不必为了统一而增加 `src/`。
