#!/usr/bin/env python3
"""查一遍各国 ChatGPT 官方价格，写进指定的文件夹。

用法：python3 update.py data

- prices.json   最新价格，给程序读
- README.md     最新价格，给人看
- raw.json      官方返回的原样内容
- changes.csv   哪天哪个国家改了价
- rates.json    近 30 天每天的汇率
- history/      每天一份 prices.json

没查到的国家沿用上一次的价格，并写上 last_read。超过一成没查到就以失败退出，已经查到的照样写好。
"""
import csv
import json
import sys
import threading
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

PRICES = "https://chatgpt.com/backend-anon/checkout_pricing_config/"
RATES = "https://open.er-api.com/v6/latest/CNY"
TAIPEI = timezone(timedelta(hours=8))
PLANS = {"go": "Go", "plus": "Plus", "prolite": "Pro $100", "pro": "Pro $200", "promax": "Pro $500", "business": "Business Standard", "business_prolite": "Business Premium"}
NAMES = json.loads((Path(__file__).parent / "names.json").read_text("utf-8"))
# 官方名单里的这两个不是国家。
NOT_COUNTRIES = {"EU", "US2"}
WORKERS = 4
# 欧元区的税前价偶尔差 1 分，是官方四舍五入，不算改价。
MOVED = 0.005


def get(url):
    request = urllib.request.Request(url, headers={"Accept": "application/json", "User-Agent": "chatgpt-prices/1.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return json.load(response)


def read_countries(codes):
    """每个国家的原样回答。被限流（429）就停下，不再问剩下的。"""
    limited = threading.Event()
    found = {}

    def read(code):
        if limited.is_set():
            return
        try:
            answer = get(PRICES + "configs/" + code)
            config = answer["currency_config"]
            if answer["country_code"] != code or not config["symbol_code"] or not config["plus"]["month"]["amount"] > 0:
                raise ValueError("回答不完整")
            found[code] = config
        except urllib.error.HTTPError as error:
            if error.code == 429:
                limited.set()
            print(f"{code}：HTTP {error.code}")
        except Exception as error:
            print(f"{code}：{type(error).__name__} {error}")

    for wait in (0, 5, 20):
        missing = [code for code in codes if code not in found]
        if not missing or limited.is_set():
            break
        time.sleep(wait)
        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(read, missing))
    return found


def before_tax(price, percent):
    """税前价，和能不能把税拆出来。"""
    override = price.get("psp_override") or {}
    if override.get("tax") == "exclusive":
        return round(override["amount"], 2), True
    if price["tax"] == "exclusive":
        return round(price["amount"], 2), True
    if percent is not None:
        return round(price["amount"] / (1 + percent / 100), 2), True
    return round(price["amount"], 2), False


def country_prices(config):
    percent = config.get("tax_percent")
    plans = {}
    for plan in PLANS:
        entry = {}
        for period in ("month", "year"):
            price = (config.get(plan) or {}).get(period)
            if price:
                entry[period], split = before_tax(price, percent)
                if not split:
                    entry.setdefault("tax_included", []).append(period)
        if entry:
            plans[plan] = entry
    return {"currency": config["symbol_code"], "tax_percent": percent, "plans": plans, "codex_credit": config.get("amount_per_credit")}


def changes(code, old, new):
    for plan in PLANS:
        for period in ("month", "year"):
            before = old["plans"].get(plan, {}).get(period)
            after = new["plans"].get(plan, {}).get(period)
            if not before and not after:
                continue
            if old["currency"] == new["currency"] and before and after and abs(after / before - 1) <= MOVED:
                continue
            yield [code, plan, period, old["currency"], "" if before is None else before, new["currency"], "" if after is None else after]


def table(data):
    cny, countries = data["cny"], data["countries"]

    def name(code):
        return f"{NAMES.get(code, code)} {code}"

    def yuan(code, plan):
        country = countries[code]
        month, rate = country["plans"].get(plan, {}).get("month"), cny.get(country["currency"])
        return month * rate if month and rate else None

    def taxed(code, plan):
        return "month" in countries[code]["plans"][plan].get("tax_included", [])

    def cell(code, plan):
        value = yuan(code, plan)
        return "-" if value is None else f"{value:.2f}" + ("*" if taxed(code, plan) else "")

    lines = [
        "# ChatGPT 各国价格", "",
        f"{data['updated_at'][:16].replace('T', ' ')}（台北时间）更新，{len(countries)} 个国家和地区。月付，税前，按当天汇率换成人民币，1 美元 = {cny['USD']:.4f} 元。Business 是每人的价。",
        "", "带 * 的是含税价，官方没给税率，拆不出来，不和税前价一起排。", "", "## 每个套餐最便宜的 10 个地区", "",
        "| | " + " | ".join(PLANS.values()) + " |", "|---" * (len(PLANS) + 1) + "|",
    ]
    cheapest = []
    for plan in PLANS:
        codes = [c for c in countries if yuan(c, plan) and not taxed(c, plan)]
        cheapest.append(sorted(codes, key=lambda c: yuan(c, plan))[:10])
    for i in range(10):
        lines.append(f"| {i + 1} | " + " | ".join(f"{name(codes[i])} {cell(codes[i], plan)}" for plan, codes in zip(PLANS, cheapest)) + " |")
    lines += ["", "## 全部地区", "", "按 Plus 从便宜到贵排，Plus 只有含税价的在最后。", "", "| 地区 | 货币 | " + " | ".join(PLANS.values()) + " |", "|---" * (len(PLANS) + 2) + "|"]
    for code in sorted(countries, key=lambda c: (yuan(c, "plus") is None or taxed(c, "plus"), yuan(c, "plus") or float("inf"), c)):
        lines.append(f"| {name(code)} | {countries[code]['currency']} | " + " | ".join(cell(code, plan) for plan in PLANS) + " |")
    lines += ["", "[Rates By Exchange Rate API](https://www.exchangerate-api.com)", ""]
    return "\n".join(lines)


def month_of_rates(path, day, cny):
    """记下这一天的汇率，回答近 30 天里 1 美元最少和最多换多少。"""
    days = json.loads(path.read_text("utf-8")) if path.exists() else {}
    days[f"{day:%Y-%m-%d}"] = {currency: float(f"{cny['USD'] / one:.6g}") for currency, one in cny.items()}
    days = {key: days[key] for key in sorted(days) if key >= f"{day - timedelta(days=30):%Y-%m-%d}"}
    path.write_text("{\n" + ",\n".join(f"{json.dumps(key)}: {json.dumps(rates)}" for key, rates in days.items()) + "\n}\n", "utf-8")
    seen = {currency: [rates[currency] for rates in days.values() if currency in rates] for currency in cny}
    return {currency: [min(rates), max(rates)] for currency, rates in seen.items()}


def by_country(countries):
    """一个国家一行，改了什么一眼能看出来。"""
    return "{\n" + ",\n".join(f"{json.dumps(code)}: {json.dumps(countries[code], ensure_ascii=False)}" for code in sorted(countries)) + "\n}"


def dump(data):
    head = "".join(f"{json.dumps(key)}: {json.dumps(value)},\n" for key, value in data.items() if key != "countries")
    return "{\n" + head + '"countries": ' + by_country(data["countries"]) + "\n}\n"


def main(folder):
    now = datetime.now(TAIPEI)
    old = json.loads((folder / "prices.json").read_text("utf-8"))
    raw = json.loads((folder / "raw.json").read_text("utf-8"))

    # 名单也向官方要，新开的国家会自己出现；要不到就用上次的。
    try:
        codes = sorted(set(get(PRICES + "countries")["countries"]) - NOT_COUNTRIES | set(old["countries"]))
    except Exception as error:
        print(f"国家名单：{type(error).__name__} {error}")
        codes = sorted(old["countries"])
    found = read_countries(codes)

    countries, changed = {}, []
    for code in codes:
        before = old["countries"].get(code)
        if code in found:
            countries[code] = country_prices(found[code])
            if before:
                changed += changes(code, before, countries[code])
        elif before:
            countries[code] = {**before, "last_read": before.get("last_read", old["updated_at"])}
    raw.update(found)

    cny, rates_at = old["cny"], old["rates_at"]
    try:
        answer = get(RATES)
        fresh = {c["currency"]: float(f"{1 / answer['rates'][c['currency']]:.6g}") for c in countries.values() if answer["rates"].get(c["currency"])}
        cny = dict(sorted({**cny, **fresh}.items()))
        rates_at = datetime.fromtimestamp(answer["time_last_update_unix"], TAIPEI).isoformat()
    except Exception as error:
        print(f"汇率沿用上次的：{type(error).__name__} {error}")

    usd_30d = month_of_rates(folder / "rates.json", datetime.fromisoformat(rates_at), cny)
    data = {"updated_at": now.isoformat(timespec="seconds"), "rates_at": rates_at, "cny": cny, "usd_30d": usd_30d, "countries": countries}
    text = dump(data)
    (folder / "history").mkdir(exist_ok=True)
    (folder / "prices.json").write_text(text, "utf-8")
    (folder / "history" / f"{now:%Y-%m-%d}.json").write_text(text, "utf-8")
    (folder / "raw.json").write_text(by_country(raw) + "\n", "utf-8")
    (folder / "README.md").write_text(table(data), "utf-8")
    if changed:
        with open(folder / "changes.csv", "a", encoding="utf-8", newline="") as file:
            csv.writer(file, lineterminator="\n").writerows([f"{now:%Y-%m-%d %H:%M}", *row] for row in changed)

    print(f"查到 {len(found)}/{len(codes)} 个，改价 {len(changed)} 处")
    for row in changed:
        print("  " + " ".join(map(str, row)))
    return 1 if len(found) < len(codes) * 0.9 else 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
