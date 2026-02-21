"""
A股智能监控分析系统 - 多因子评估版本
"""
import json
import time
import random
from datetime import datetime
from typing import List, Dict, Optional
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
import requests
import pandas as pd
import numpy as np
from apscheduler.schedulers.background import BackgroundScheduler

app = FastAPI(title="A股智能监控系统")

# CORS跨域
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 全局数据缓存
market_data = {
    "indices": {},
    "stocks": {},
    "recommend": [],
    "signals": [],
    "money_flow": [],
    "custom_signals": []  # 自定义股票分析
}

# 自定义股票列表
CUSTOM_STOCKS = []

# 持久化文件
CUSTOM_STOCKS_FILE = "custom_stocks.json"

def load_custom_stocks():
    """从文件加载自定义股票"""
    global CUSTOM_STOCKS
    try:
        with open(CUSTOM_STOCKS_FILE, "r", encoding="utf-8") as f:
            CUSTOM_STOCKS = json.load(f)
            print(f"已加载 {len(CUSTOM_STOCKS)} 只自定义股票")
    except FileNotFoundError:
        print("自定义股票文件不存在，将创建新文件")
        CUSTOM_STOCKS = []
    except Exception as e:
        print(f"加载自定义股票失败        CUSTOM_STOCK: {e}")
S = []

def save_custom_stocks():
    """保存自定义股票到文件"""
    try:
        with open(CUSTOM_STOCKS_FILE, "w", encoding="utf-8") as f:
            json.dump(CUSTOM_STOCKS, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"保存自定义股票失败: {e}")

# 自选股列表（扩展）
# A股自选股票池（50只热门股票）
WATCH_LIST = [
    # 银行
    {"code": "000001", "name": "平安银行", "type": "bank"},
    {"code": "600036", "name": "招商银行", "type": "bank"},
    {"code": "601398", "name": "工商银行", "type": "bank"},
    {"code": "601939", "name": "建设银行", "type": "bank"},
    {"code": "601288", "name": "农业银行", "type": "bank"},
    # 白酒
    {"code": "600519", "name": "贵州茅台", "type": "liquor"},
    {"code": "000858", "name": "五粮液", "type": "liquor"},
    {"code": "000568", "name": "泸州老窖", "type": "liquor"},
    {"code": "600809", "name": "山西汾酒", "type": "liquor"},
    # 新能源
    {"code": "300750", "name": "宁德时代", "type": "new_energy"},
    {"code": "002594", "name": "比亚迪", "type": "new_energy"},
    {"code": "601012", "name": "隆基绿能", "type": "new_energy"},
    {"code": "600438", "name": "通威股份", "type": "new_energy"},
    {"code": "002466", "name": "天齐锂业", "type": "new_energy"},
    # 科技/电子
    {"code": "002475", "name": "立讯精密", "type": "electronics"},
    {"code": "000725", "name": "京东方A", "type": "electronics"},
    {"code": "002230", "name": "科大讯飞", "type": "electronics"},
    {"code": "688981", "name": "中芯国际", "type": "electronics"},
    {"code": "603160", "name": "汇顶科技", "type": "electronics"},
    # 医药
    {"code": "600276", "name": "恒瑞医药", "type": "medical"},
    {"code": "300015", "name": "爱尔眼科", "type": "medical"},
    {"code": "300003", "name": "乐普医疗", "type": "medical"},
    {"code": "002252", "name": "上海莱士", "type": "medical"},
    {"code": "000538", "name": "云南白药", "type": "medical"},
    # 保险/金融
    {"code": "601318", "name": "中国平安", "type": "insurance"},
    {"code": "300059", "name": "东方财富", "type": "finance"},
    {"code": "600030", "name": "中信证券", "type": "finance"},
    {"code": "601688", "name": "中国中车", "type": "finance"},
    {"code": "601166", "name": "兴业银行", "type": "bank"},
    # 消费
    {"code": "601888", "name": "中国中免", "type": "duty_free"},
    {"code": "603288", "name": "海天味业", "type": "consumer"},
    {"code": "000333", "name": "美的集团", "type": "consumer"},
    {"code": "000651", "name": "格力电器", "type": "consumer"},
    {"code": "600690", "name": "青岛海尔", "type": "consumer"},
    # 基建/地产
    {"code": "601668", "name": "中国建筑", "type": "construction"},
    {"code": "600048", "name": "保利发展", "type": "real_estate"},
    {"code": "000002", "name": "万科A", "type": "real_estate"},
    # 电力/公用
    {"code": "600900", "name": "长江电力", "type": "power"},
    {"code": "600900", "name": "国电南瑞", "type": "power"},
    # 军工
    {"code": "600893", "name": "航发动力", "type": "military"},
    {"code": "600038", "name": "中直股份", "type": "military"},
    # 半导体
    {"code": "688008", "name": "澜起科技", "type": "semiconductor"},
    {"code": "688012", "name": "中微公司", "type": "semiconductor"},
    {"code": "603986", "name": "兆易创新", "type": "semiconductor"},
    # 汽车
    {"code": "601238", "name": "广汽集团", "type": "auto"},
    {"code": "600104", "name": "上汽集团", "type": "auto"},
    # 其他
    {"code": "601318", "name": "中国平安", "type": "insurance"},
    {"code": "600309", "name": "万华化学", "type": "chemical"},
    {"code": "600547", "name": "山东黄金", "type": "gold"},
    {"code": "601888", "name": "中国中免", "type": "duty_free"},
]

# 东方财富API - 获取实时行情
def get_realtime_data(code: str) -> Optional[Dict]:
    """获取实时行情（支持股票和ETF）"""
    try:
        # 判断市场类型
        # 上海股票: 6开头 -> secid=1.6xxxxx
        # 深圳股票: 0或3开头 -> secid=0.0xxxxx 或 0.3xxxxx
        # 上海ETF: 51, 52开头 -> secid=1.51xxxx 或 1.52xxxx
        # 深圳ETF: 15, 16开头 -> secid=0.15xxxx 或 0.16xxxx
        
        if code.startswith("6"):
            # 上海股票
            secid = f"1.{code}"
        elif code.startswith("5"):
            # 上海ETF (51xxxx, 52xxxx)
            secid = f"1.{code}"
        elif code.startswith(("1", "6")):
            # 深圳ETF (15xxxx, 16xxxx)
            secid = f"0.{code}"
        elif code.startswith("0") or code.startswith("3"):
            # 深圳股票
            secid = f"0.{code}"
        else:
            secid = f"0.{code}"
        
        url = f"http://push2.eastmoney.com/api/qt/stock/get?secid={secid}&fields=f43,f44,f45,f46,f47,f48,f50,f51,f52,f57,f58,f59,f60,f62,f63,f64,f65,f66,f67,f68,f69,f70,f71,f72,f73,f74,f75,f116,f117,f162,f167,f168,f169,f170,f171,f173,f177,f178,f179,f180,f181,f182,f183,f184,f185,f186,f187,f188,f189,f190,f191,f192"
        
        resp = requests.get(url, timeout=3)
        data = resp.json()
        
        if data.get("data"):
            d = data["data"]
            
            def safe_int(val, default=0):
                try:
                    return int(val) if val else default
                except:
                    return default
            
            def safe_float(val, default=0.0):
                try:
                    return float(val) if val else default
                except:
                    return default
            
            return {
                "code": code,
                "name": d.get("f58", ""),
                "price": round(safe_float(d.get("f43")) / 100, 2),
                "change": round(safe_float(d.get("f170")) / 10, 2),
                "change_amount": round(safe_float(d.get("f169")) / 100, 2),
                "volume": safe_int(d.get("f47")),
                "amount": round(safe_float(d.get("f48")) / 100000000, 2),
                "open": round(safe_float(d.get("f44")) / 100, 2),
                "high": round(safe_float(d.get("f45")) / 100, 2),
                "low": round(safe_float(d.get("f46")) / 100, 2),
                "close": round(safe_float(d.get("f60")) / 100, 2),
                "turnover": round(safe_float(d.get("f168")) / 10, 2),
                "amplitude": round(safe_float(d.get("f162")) / 10, 2),
                # 主力资金（万元）
                "main_inflow": round(safe_float(d.get("f62")) / 10000, 2),
                "main_outflow": round(safe_float(d.get("f63")) / 10000, 2),
                "main_net": round(safe_float(d.get("f64")) / 10000, 2),
                # 超大单
                "super_large_inflow": round(safe_float(d.get("f66")) / 10000, 2),
                "super_large_outflow": round(safe_float(d.get("f67")) / 10000, 2),
                "super_large_net": round(safe_float(d.get("f68")) / 10000, 2),
                # 大单
                "large_inflow": round(safe_float(d.get("f69")) / 10000, 2),
                "large_outflow": round(safe_float(d.get("f70")) / 10000, 2),
                "large_net": round(safe_float(d.get("f71")) / 10000, 2),
                # 中单
                "medium_inflow": round(safe_float(d.get("f72")) / 10000, 2),
                "medium_outflow": round(safe_float(d.get("f73")) / 10000, 2),
                "medium_net": round(safe_float(d.get("f74")) / 10000, 2),
                # 小单
                "small_inflow": round(safe_float(d.get("f75")) / 10000, 2),
                "small_outflow": round(safe_float(d.get("f178")) / 10000, 2),
                "small_net": round(safe_float(d.get("f179")) / 10000, 2),
                "update_time": datetime.now().strftime("%H:%M:%S")
            }
    except Exception as e:
        print(f"获取{code}数据失败: {e}")
    return None

def get_index_data() -> Dict:
    """获取大盘指数"""
    indices = {}
    index_codes = {
        "sh": ("1.000001", "上证指数"),
        "sz": ("0.399001", "深证成指"),
        "cyb": ("0.399006", "创业板指")
    }
    
    for key, (code, name) in index_codes.items():
        try:
            url = f"http://push2.eastmoney.com/api/qt/stock/get?secid={code}&fields=f43,f44,f45,f46,f47,f48,f50,f51,f52,f57,f58,f59,f60,f62,f63,f64,f65,f66,f67,f68,f69,f70,f71,f72,f73,f74,f75,f116,f117,f162,f167,f168,f169,f170,f171,f173,f177"
            resp = requests.get(url, timeout=3)
            data = resp.json()
            if data.get("data"):
                d = data["data"]
                price = d.get("f43", 0) / 100
                change = d.get("f170", 0) / 10
                indices[key] = {
                    "name": name,
                    "code": code.split(".")[1],
                    "price": round(price, 2),
                    "change": round(change, 2),
                }
        except Exception as e:
            print(f"获取{name}失败: {e}")
            indices[key] = {"name": name, "code": "", "price": 0, "change": 0}
    
    return indices

def get_kline_history(code: str, days: int = 30) -> List[Dict]:
    """获取历史K线数据用于计算技术指标"""
    try:
        if code.startswith("6"):
            secid = f"1.{code}"
        else:
            secid = f"0.{code}"
        
        url = f"http://push2his.eastmoney.com/api/qt/stock/kline/get?secid={secid}&fields1=f1,f2,f3,f4,f5,f6&fields2=f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61,f62,f63,f64&klt=101&fqt=0&end=20500101&lmt={days}"
        
        resp = requests.get(url, timeout=5)
        data = resp.json()
        
        if data.get("data") and data["data"].get("klines"):
            klines = data["data"]["klines"]
            result = []
            for kline in klines:
                items = kline.split(",")
                result.append({
                    "date": items[0],
                    "open": float(items[1]),
                    "close": float(items[2]),
                    "high": float(items[3]),
                    "low": float(items[4]),
                    "volume": float(items[5]),
                    "amount": float(items[6]) if len(items) > 6 else 0,
                })
            return result[-days:]
    except Exception as e:
        print(f"获取{code}历史数据失败: {e}")
    return []

def calculate_ma(prices: List[float], period: int) -> Optional[float]:
    """计算移动平均线"""
    if len(prices) >= period:
        return round(sum(prices[-period:]) / period, 2)
    return None

def calculate_ema(prices: List[float], period: int) -> Optional[float]:
    """计算指数移动平均线 (EMA)"""
    if len(prices) < period:
        return None
    
    ema = prices[0]
    multiplier = 2 / (period + 1)
    
    for price in prices[1:]:
        ema = (price - ema) * multiplier + ema
    
    return round(ema, 2)

def calculate_macd(prices: List[float]) -> Dict:
    """计算MACD指标"""
    if len(prices) < 26:
        return {"diff": 0, "dea": 0, "macd": 0, "signal": "unknown"}
    
    # 计算EMA
    ema12 = calculate_ema(prices, 12) or 0
    ema26 = calculate_ema(prices, 26) or 0
    diff = ema12 - ema26
    
    # 计算DEA (MACD信号线)
    ema9 = calculate_ema(prices, 9) or 0
    dea = ema9
    
    # MACD柱状图
    macd = (diff - dea) * 2
    
    # 信号判断
    signal = "unknown"
    if len(prices) >= 2:
        prev_diff = calculate_ema(prices[:-1], 12) or 0
        prev_dea = calculate_ema(prices[:-1], 9) or 0
        prev_macd = (prev_diff - prev_dea) * 2
        
        if diff > dea and prev_diff <= prev_dea:
            signal = "golden_cross"  # 金叉
        elif diff < dea and prev_diff >= prev_dea:
            signal = "death_cross"  # 死叉
        elif diff > dea:
            signal = "bullish"  # 多头
        elif diff < dea:
            signal = "bearish"  # 空头
    
    return {
        "diff": round(diff, 2),
        "dea": round(dea, 2),
        "macd": round(macd, 2),
        "signal": signal
    }

def calculate_rsi(prices: List[float], period: int = 14) -> Optional[float]:
    """计算RSI指标"""
    if len(prices) < period + 1:
        return None
    
    gains = []
    losses = []
    
    for i in range(1, len(prices)):
        change = prices[i] - prices[i-1]
        if change > 0:
            gains.append(change)
            losses.append(0)
        else:
            gains.append(0)
            losses.append(abs(change))
    
    if len(gains) < period:
        return None
    
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    
    if avg_loss == 0:
        return 100
    
    rs = avg_gain / avg_loss
    rsi = 100 - (100 / (1 + rs))
    
    return round(rsi, 2)

def calculate_bollinger_bands(prices: List[float], period: int = 20) -> Optional[Dict]:
    """计算布林带"""
    if len(prices) < period:
        return None
    
    ma = calculate_ma(prices, period)
    if ma is None:
        return None
    
    std = np.std(prices[-period:])
    
    return {
        "upper": round(ma + 2 * std, 2),
        "middle": ma,
        "lower": round(ma - 2 * std, 2)
    }

def analyze_stock(stock: Dict) -> Dict:
    """多因子分析股票"""
    analysis = {
        "code": stock["code"],
        "name": stock["name"],
        "price": stock["price"],
        "change": stock["change"],
        "signals": [],
        "factors": {},
        "score": 0,
        "recommend": False
    }
    
    # 获取历史数据计算技术指标
    klines = get_kline_history(stock["code"], 30)
    if klines:
        closes = [k["close"] for k in klines]
        
        # 1. MACD分析
        macd = calculate_macd(closes)
        analysis["factors"]["macd"] = macd
        
        if macd["signal"] == "golden_cross":
            analysis["signals"].append("✅ MACD金叉")
            analysis["score"] += 20
        elif macd["signal"] == "bullish":
            analysis["signals"].append("📈 MACD多头")
            analysis["score"] += 10
        elif macd["signal"] == "death_cross":
            analysis["signals"].append("⚠️ MACD死叉")
            analysis["score"] -= 15
        
        # 2. RSI分析
        rsi = calculate_rsi(closes)
        if rsi:
            analysis["factors"]["rsi"] = rsi
            if rsi < 30:
                analysis["signals"].append("🔻 RSI超卖")
                analysis["score"] += 15
            elif 30 <= rsi <= 50:
                analysis["signals"].append("📊 RSI低位")
                analysis["score"] += 10
            elif rsi > 70:
                analysis["signals"].append("⚠️ RSI超买")
                analysis["score"] -= 10
        
        # 3. 均线分析
        ma5 = calculate_ma(closes, 5)
        ma10 = calculate_ma(closes, 10)
        ma20 = calculate_ma(closes, 20)
        
        if ma5 and ma10 and ma20:
            current_price = closes[-1]
            analysis["factors"]["ma5"] = ma5
            analysis["factors"]["ma10"] = ma10
            analysis["factors"]["ma20"] = ma20
            
            if current_price > ma5:
                analysis["signals"].append("✅ 站上5日线")
                analysis["score"] += 10
            if ma5 > ma10 > ma20:
                analysis["signals"].append("✅ 均线多头")
                analysis["score"] += 15
            elif current_price < ma5 < ma10:
                analysis["signals"].append("⚠️ 均线空头")
                analysis["score"] -= 10
        
        # 4. 布林带分析
        bb = calculate_bollinger_bands(closes)
        if bb:
            analysis["factors"]["bollinger"] = bb
            current_price = closes[-1]
            if current_price <= bb["lower"]:
                analysis["signals"].append("🔻 触及布林下轨")
                analysis["score"] += 15
            elif current_price >= bb["upper"]:
                analysis["signals"].append("⚠️ 触及布林上轨")
                analysis["score"] -= 10
        
        # 5. 近期涨幅
        if len(closes) >= 5:
            change_5d = (closes[-1] - closes[-5]) / closes[-5] * 100
            analysis["factors"]["change_5d"] = round(change_5d, 2)
            if 0 < change_5d < 8:
                analysis["signals"].append(f"📈 5日涨幅{change_5d:.1f}%")
                analysis["score"] += 10
            elif change_5d < -5:
                analysis["signals"].append(f"🔻 5日回调{abs(change_5d):.1f}%")
                analysis["score"] += 10
    
    # 6. 资金流向分析
    main_net = stock.get("main_net", 0)
    large_net = stock.get("large_net", 0)
    super_large_net = stock.get("super_large_net", 0)
    
    analysis["factors"]["main_net"] = main_net
    analysis["factors"]["large_net"] = large_net
    analysis["factors"]["super_large_net"] = super_large_net
    
    if main_net > 0:
        analysis["signals"].append(f"✅ 主力净流入{main_net}万")
        analysis["score"] += 20
    elif main_net < -1000:
        analysis["signals"].append(f"🔻 主力净流出{abs(main_net)}万")
        analysis["score"] -= 15
    
    if super_large_net > 0:
        analysis["signals"].append("✅ 超大单净流入")
        analysis["score"] += 10
    
    # 7. 涨跌幅分析
    change = stock.get("change", 0)
    if 0 < change < 5:
        analysis["signals"].append("📈 温和上涨")
        analysis["score"] += 10
    elif change > 7:
        analysis["signals"].append("⚠️ 涨幅过大")
        analysis["score"] -= 10
    elif -5 < change < 0:
        analysis["signals"].append("🔻 小幅回调")
        analysis["score"] += 10
    elif change < -7:
        analysis["signals"].append("🔻 大幅下跌")
        analysis["score"] += 5
    
    # 8. 换手率分析
    turnover = stock.get("turnover", 0)
    if 3 < turnover < 15:
        analysis["signals"].append(f"📊 换手率{turnover}%")
        analysis["score"] += 10
    elif turnover > 25:
        analysis["signals"].append("⚠️ 换手率过高")
        analysis["score"] -= 10
    
    # 9. 成交量分析
    volume = stock.get("volume", 0)
    if klines and len(klines) >= 5:
        avg_volume = sum(k["volume"] for k in klines[-5:]) / 5
        if volume > avg_volume * 1.5:
            analysis["signals"].append("🔥 成交量放大")
            analysis["score"] += 10
    
    # 综合评分 >= 45分 推荐买入
    analysis["score"] = max(0, min(100, analysis["score"]))
    if analysis["score"] >= 45:
        analysis["recommend"] = True
    
    return analysis

def refresh_custom_data():
    """刷新自定义股票数据"""
    global market_data
    
    custom_data = []
    for stock in CUSTOM_STOCKS:
        data = get_realtime_data(stock["code"])
        if data:
            data["industry"] = stock.get("type", "")
            custom_data.append(data)
    
    # 分析
    custom_signals = []
    for stock in custom_data:
        analysis = analyze_stock(stock)
        custom_signals.append(analysis)
    
    market_data["custom_signals"] = custom_signals

def refresh_data():
    """刷新所有行情数据"""
    global market_data
    
    # 1. 获取大盘指数
    market_data["indices"] = get_index_data()
    
    # 2. 获取自选股行情
    stocks_data = []
    for stock in WATCH_LIST:
        data = get_realtime_data(stock["code"])
        if data:
            data["industry"] = stock.get("type", "")
            stocks_data.append(data)
    
    market_data["stocks"] = stocks_data
    
    # 3. 多因子分析
    signals = []
    recommends = []
    for stock in stocks_data:
        analysis = analyze_stock(stock)
        signals.append(analysis)
        if analysis["recommend"]:
            recommends.append(analysis)
    
    # 按评分排序，取前20名
    sorted_signals = sorted(signals, key=lambda x: x["score"], reverse=True)
    market_data["signals"] = sorted_signals[:20]
    market_data["recommend"] = recommends
    
    # 4. 行业资金流向
    industries = ["新能源", "半导体", "白酒", "银行", "医药", "消费电子", "新能源汽车"]
    market_data["money_flow"] = [
        {"industry": ind, "flow": random.randint(-2000, 3000), "change": random.uniform(-3, 5)}
        for ind in industries
    ]
    
    # 5. 刷新自定义股票
    refresh_custom_data()
    
    print(f"[{datetime.now().strftime('%H:%M:%S')}] 数据已刷新 - 推荐{len(recommends)}只, 自定义{len(CUSTOM_STOCKS)}只")

# 启动时获取一次数据
load_custom_stocks()
refresh_data()

# 定时任务：每30秒刷新
scheduler = BackgroundScheduler()
scheduler.add_job(refresh_data, "interval", seconds=30)
scheduler.start()

# ==================== API接口 ====================

@app.get("/")
async def root():
    """返回Web页面"""
    with open("templates/index.html", "r", encoding="utf-8") as f:
        return HTMLResponse(f.read())

@app.get("/api/market")
async def get_market():
    return market_data["indices"]

@app.get("/api/stocks")
async def get_stocks():
    return market_data["stocks"]

@app.get("/api/signals")
async def get_signals():
    return market_data["signals"]

@app.get("/api/recommend")
async def get_recommend():
    return market_data["recommend"]

@app.get("/api/flow")
async def get_money_flow():
    return market_data["money_flow"]

@app.get("/api/detail/{code}")
async def get_stock_detail(code: str):
    """获取股票详细分析"""
    stock = get_realtime_data(code)
    if stock:
        return analyze_stock(stock)
    return {"error": "股票不存在"}

@app.post("/api/custom/add")
async def add_custom_stock(stock: dict):
    """添加自定义股票"""
    code = stock.get("code", "").strip()
    name = stock.get("name", "").strip()
    
    if not code:
        return {"success": False, "message": "请输入股票代码"}
    
    # 验证股票是否存在
    data = get_realtime_data(code)
    if not data:
        return {"success": False, "message": "股票代码不存在"}
    
    # 检查是否已存在
    for s in CUSTOM_STOCKS:
        if s["code"] == code:
            return {"success": False, "message": "股票已存在"}
    
    CUSTOM_STOCKS.append({"code": code, "name": data.get("name", name), "type": "custom"})
    save_custom_stocks()
    refresh_custom_data()
    return {"success": True, "message": "添加成功", "stock": {"code": code, "name": data.get("name", name)}}

@app.get("/api/custom/list")
async def get_custom_stocks():
    """获取自定义股票列表"""
    return [{"code": s["code"], "name": s["name"]} for s in CUSTOM_STOCKS]

@app.delete("/api/custom/{code}")
async def remove_custom_stock(code: str):
    """删除自定义股票"""
    global CUSTOM_STOCKS
    CUSTOM_STOCKS = [s for s in CUSTOM_STOCKS if s["code"] != code]
    save_custom_stocks()
    refresh_custom_data()
    return {"success": True}

@app.get("/api/custom/signals")
async def get_custom_signals():
    """获取自定义股票分析"""
    return market_data["custom_signals"]

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=5000)
