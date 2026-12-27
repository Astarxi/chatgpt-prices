# ChatGPT 各国价格

最新的价格在 [data 分支](../../tree/data)，每小时更新一次。

给程序读的地址：`prices.json`

- `updated_at`：这次更新的时间；`rates_at`：汇率的时间。
- `cny`：每种货币 1 块钱等于多少人民币。
- `usd_30d`：近 30 天里，1 美元最少和最多换多少这种货币。
- `countries.<国家代码>`
  - `currency`、`tax_percent`：货币、税率。
  - `plans.<套餐>.month`、`year`：税前的月价，当地货币；`year` 是年付时折到每月。
  - `tax_included`：列在里面的（`month`、`year`）是含税价，官方没给税率，拆不出来。
  - `codex_credit`：1 个 Codex 点数的价格。
  - `last_read`：有这一项说明这次没查到，用的是那个时间的价格。

套餐：`go`、`plus`、`prolite`（$100）、`pro`（$200）、`promax`（$500）、`business`（Business Standard）、`business_prolite`（Business Premium），后两个是每人的价。

价格来自 ChatGPT 结账页的公开配置，汇率来自 [Exchange Rate API](https://www.exchangerate-api.com)。
