"""15:40 IST market close recap: Nifty, Sensex, Bank Nifty, VIX, top movers, sectors, breadth.

Data: NSE allIndices (indices, sectors, breadth), NSE live-analysis-variations (Nifty 50
gainers and losers) and Yahoo's chart API for the Sensex. All are free, need no key,
and already answer from GitHub Actions runners (the bot reads NSE and Yahoo today).
"""
from __future__ import annotations

import html
import logging
from datetime import datetime

from src.scheduler import IST

logger = logging.getLogger("MarketClose")

NSE = "https://www.nseindia.com"
SECTORS = ("NIFTY AUTO", "NIFTY BANK", "NIFTY FMCG", "NIFTY IT", "NIFTY METAL", "NIFTY PHARMA", "NIFTY REALTY",
           "NIFTY ENERGY", "NIFTY MEDIA", "NIFTY PSU BANK", "NIFTY FIN SERVICE", "NIFTY OIL & GAS",
           "NIFTY HEALTHCARE INDEX", "NIFTY CONSUMER DURABLES", "NIFTY PRIVATE BANK")


def fetch_close(session=None) -> dict:
    from curl_cffi import requests
    s = session or requests.Session(impersonate="chrome120")
    s.get(NSE, timeout=15)
    out = {"indices": s.get(f"{NSE}/api/allIndices", timeout=15,
                            headers={"Referer": f"{NSE}/market-data/live-market-indices"}).json()}
    for side, key in (("gainers", "gainers"), ("losers", "loosers")):
        try:
            out[side] = s.get(f"{NSE}/api/live-analysis-variations?index={key}", timeout=15,
                              headers={"Referer": f"{NSE}/market-data/top-gainers-losers"}).json()
        except Exception as e:
            logger.warning("NSE %s failed: %s", side, e)
    try:
        from sources.market_cues import YAHOO_URL, parse_yahoo
        out["sensex"] = parse_yahoo(s.get(YAHOO_URL.format(sym="%5EBSESN"), timeout=15).json())
    except Exception as e:
        logger.warning("Sensex quote failed: %s", e)
    return out


def _sector(name: str) -> str:
    words = name.replace("NIFTY ", "").replace(" INDEX", "").split()
    return " ".join(w if w in ("IT", "FMCG", "PSU", "&") else w.capitalize() for w in words)


def _signed(x: float, digits: int = 2) -> str:
    return f"{x:+,.{digits}f}".replace("-", "−")


def _dot(pct: float) -> str:
    return "🟢" if pct > 0 else "🔴" if pct < 0 else "⚪"


def _line(name: str, last: float, change: float, pct: float) -> str:
    return f"{_dot(pct)} <b>{name}:</b> {last:,.2f} ({_signed(change)} | <b>{_signed(pct)}%</b>)"


def _movers(payload: dict | None, n: int = 3) -> list[str]:
    rows = ((payload or {}).get("NIFTY") or {}).get("data") or []
    return [f"{html.escape(r['symbol'])} {_signed(float(r['perChange']))}%" for r in rows[:n] if r.get("perChange") is not None]


def build_close(data: dict, now: datetime) -> str | None:
    """None on holidays or when NSE still shows another day's close."""
    idx = data.get("indices") or {}
    try:
        stamp = datetime.strptime(str(idx.get("timestamp")), "%d-%b-%Y %H:%M").replace(tzinfo=IST)
    except ValueError:
        return None
    if stamp.date() != now.astimezone(IST).date():
        return None
    by = {r.get("index"): r for r in idx.get("data") or []}
    nifty, bank, vix = by.get("NIFTY 50"), by.get("NIFTY BANK"), by.get("INDIA VIX")
    if not nifty:
        return None
    lines = [f"<b>🔔 MARKET CLOSE – {now.astimezone(IST):%d %b %Y}</b>", "",
             _line("Nifty 50", nifty["last"], nifty["variation"], nifty["percentChange"])]
    sx = data.get("sensex")
    if sx:
        lines.append(_line("Sensex", sx["last"], sx["change"], sx["pct"]))
    if bank:
        lines.append(_line("Bank Nifty", bank["last"], bank["variation"], bank["percentChange"]))
    if vix:
        lines.append(f"{'😟' if vix['percentChange'] > 0 else '😌'} <b>India VIX:</b> {vix['last']:,.2f} "
                     f"(<b>{_signed(vix['percentChange'])}%</b>)")
    gain, lose = _movers(data.get("gainers")), _movers(data.get("losers"))
    if gain or lose:
        lines.append("")
    if gain:
        lines.append("📈 <b>Top gainers:</b> " + ", ".join(gain))
    if lose:
        lines.append("📉 <b>Top losers:</b> " + ", ".join(lose))
    sectors = sorted((r for name, r in by.items() if name in SECTORS and r.get("percentChange") is not None),
                     key=lambda r: r["percentChange"])
    if len(sectors) >= 2:
        best, worst = sectors[-1], sectors[0]
        lines.append(f"🏭 <b>Sectors:</b> {html.escape(_sector(best['index']))} {_signed(best['percentChange'])}% led · "
                     f"{html.escape(_sector(worst['index']))} {_signed(worst['percentChange'])}% lagged")
    try:
        adv, dec = int(nifty.get("advances")), int(nifty.get("declines"))
        lines.append(f"⚖️ <b>Breadth (Nifty 50):</b> {adv} up · {dec} down")
    except (TypeError, ValueError):
        pass
    mood = "rose" if nifty["percentChange"] > 0 else "fell" if nifty["percentChange"] < 0 else "was flat"
    if len(sectors) >= 2:
        lines += ["", f"💡 Nifty {mood} {abs(nifty['percentChange']):.2f}%: {html.escape(_sector(best['index']))} stocks "
                      f"did best, {html.escape(_sector(worst['index']))} the worst."]
    return "\n".join(lines)
