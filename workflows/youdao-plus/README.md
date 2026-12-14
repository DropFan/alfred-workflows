# Youdao Plus

Youdao Plus 是一个基于有道词典公开接口的 Alfred 5 翻译 Workflow，无需 API Key 或第三方依赖。

## 功能

- 单词查询展示美音、英音音标和多条基础释义。
- 展示词形变化以及可配置数量的网络释义。
- 支持英文短语、英文句子和中文句子翻译。
- 回车复制所选结果。
- Command + 回车播放美音，Option + 回车播放英音。
- 双击 Option 快速唤起 Alfred 并预填 `yd`。
- 翻译结果和发音文件使用本地缓存。

## 安装

从 GitHub Releases 下载最新的 `youdao-plus-*.alfredworkflow`，双击导入 Alfred。

要求：macOS 12 或更高版本、Alfred 5、系统自带 `/usr/bin/python3`。

## 使用

| 输入或操作 | 作用 |
| --- | --- |
| `yd apple` | 查询音标、基础释义、词形和网络释义 |
| `yd hello world` | 查询英文短语 |
| `yd 今天天气很好` | 将中文句子翻译为英文 |
| 回车 | 复制当前结果 |
| Command + 回车 | 播放美音 |
| Option + 回车 | 播放英音 |
| 双击 Option | 快速打开 `yd` 查询 |
| `ydconfig` | 打开 Workflow 配置 |

## 配置

- `Keyword`：查询关键词，默认为 `yd`。
- `Web Results`：展示 0、3、5 或 8 条网络释义。
- `Cache`：翻译结果缓存 1、6、24 或 72 小时。

## 数据与缓存

翻译数据和发音来自有道词典公开接口。公开接口可能随服务端调整而变化。查询结果与发音文件保存在 Alfred 为 Workflow 提供的缓存目录中。

## 开发

在仓库根目录运行：

```bash
scripts/check-workflow.sh workflows/youdao-plus
scripts/package-workflow.sh workflows/youdao-plus
```

## License

[MIT](../../LICENSE)
