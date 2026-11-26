# Calendar Plus

Calendar Plus 是一个无需第三方依赖的 Alfred 5 月历 Workflow。

## 功能

- 公历月视图，支持周日或周一作为每周第一天。
- 农历日期、干支年份、传统节日和二十四节气。
- 当前日期高亮，可选择显示相邻月份日期。
- 使用语义图标标记节日和节气。
- 按回车在系统 Calendar 中打开对应的日、周或月。
- 支持中英文界面。

## 安装

从 GitHub Releases 下载最新的 `calendar-plus-*.alfredworkflow`，双击导入 Alfred。

要求：macOS 12 或更高版本、Alfred 5、系统自带 `/usr/bin/python3`。

## 使用

| 输入 | 作用 |
| --- | --- |
| `cal` | 当前月 |
| `cal 8 2026` | 2026 年 8 月 |
| `cal aug 2026` | 使用英文月份查询 |
| `cal 2026年8月` | 使用中文年月查询 |
| `cal <` / `cal ,` / `cal ，` / `cal 《` | 上一月 |
| `cal >` / `cal .` / `cal 。` / `cal 》` | 下一月 |
| `calconfig` | 打开 Workflow 配置 |

## 开发

在仓库根目录运行：

```bash
scripts/check-workflow.sh workflows/calendar-plus
scripts/package-workflow.sh workflows/calendar-plus
```

## License

[MIT](../../LICENSE)
