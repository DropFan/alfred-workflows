# Weather Plus

Weather Plus 是一个基于 Open-Meteo 的 Alfred 5 天气 Workflow，无需 API Key 或第三方依赖。

## 功能

- 当前天气、体感温度、湿度、风速和降水。
- 默认查询同时展示未来 3 小时摘要以及今天、明天天气。
- US AQI、PM2.5 和 PM10 空气质量。
- 未来 4、6、8 或 12 小时逐小时预报。
- 7 日天气、温度区间、降雨概率和日出日落。
- 支持中文和英文、公制和英制单位。
- 支持城市名称、国家代码和经纬度查询。
- 网络失败时回退到已有缓存，并明确标记缓存数据。

## 安装

从 GitHub Releases 下载最新的 `weather-plus-*.alfredworkflow`，双击导入 Alfred。

要求：macOS 12 或更高版本、Alfred 5、系统自带 `/usr/bin/python3`。

## 使用

| 输入 | 作用 |
| --- | --- |
| `wt` / `weather` | 查询当前天气、空气质量、未来 3 小时及今明概览 |
| `wt 上海` | 查询指定城市的当前天气 |
| `wt hourly 上海` | 查询未来逐小时天气 |
| `wt daily 上海` | 查询未来 7 日天气 |
| `wt 上海 hourly` | 查询模式也可以放在城市之后 |
| `wt Paris, FR` | 使用国家代码消除同名城市歧义 |
| `wt 31.23, 121.47` | 直接按经纬度查询 |
| `wt 上海 !` | 忽略有效缓存并立即刷新 |
| `weatherconfig` | 打开 Workflow 配置 |

查询模式还支持 `current`、`now`、`hour` 和 `day` 别名。`weather` 始终可用；`wt` 可以在配置中改为其他主关键词。

## 配置

- `Keyword`：主查询关键词，默认为 `wt`。
- `Default City`：默认城市；留空时需要在每次查询中输入城市。
- `Language`：中文或 English。
- `Units`：摄氏度和 km/h，或华氏度和 mph。
- `Hourly Forecast`：逐小时模式展示 4、6、8 或 12 小时。

## 隐私与缓存

Weather Plus 不调用 Shortcuts、AppleScript 或 CoreLocation，也不会请求 macOS 定位权限。城市只来自明确输入或 Workflow 配置，天气和空气质量数据由 Open-Meteo 提供。

城市解析缓存 30 天，天气缓存 10 分钟，空气质量缓存 15 分钟。缓存保存在 Alfred 为 Workflow 提供的缓存目录中。

## 开发

在仓库根目录运行：

```bash
scripts/check-workflow.sh workflows/weather-plus
scripts/package-workflow.sh workflows/weather-plus
```

## License

[MIT](../../LICENSE)
