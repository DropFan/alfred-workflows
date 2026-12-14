# Alfred Workflows

一组轻量、独立发布的 Alfred 5 Workflows。

## Workflows

| Workflow | 功能 | 状态 |
| --- | --- | --- |
| [Calendar Plus](workflows/calendar-plus/) | 月历、农历、传统节日和二十四节气 | 1.8.1 |
| [Weather Plus](workflows/weather-plus/) | 当前、小时级和未来天气查询 | 1.1.0 |
| [Youdao Plus](workflows/youdao-plus/) | 单词释义、句子翻译和美英发音 | 1.0.0 |

## 目录

```text
alfred-workflows/
├── workflows/          # 每个 Workflow 的独立源码和说明
├── scripts/            # 公共打包与检查脚本
├── .gitignore
└── README.md
```

每个 Workflow 独立维护版本号。发布标签使用 `<workflow>-v<version>`，例如
`calendar-plus-v1.8.1`。GitHub Release 附加对应的 `.alfredworkflow` 安装包。

## 开发与发布

```bash
# 检查
scripts/check-workflow.sh workflows/calendar-plus

# 生成 dist/calendar-plus-v1.8.1.alfredworkflow
scripts/package-workflow.sh workflows/calendar-plus

# 在 main 已推送且工作区干净时创建签名 tag 和 GitHub Release
scripts/release-workflow.sh workflows/calendar-plus
```

项目采用 [MIT License](LICENSE)。

## 开发约定

- 不提交 `prefs.plist`、缓存、日志、个人路径和本地密钥。
- Workflow 的 `info.plist`、图标、源码、README 和 CHANGELOG 放在各自目录。
- 每个 Workflow 使用 `.package-files` 明确列出安装包内容。
- 打包产物只上传到 GitHub Release，不提交到仓库。
