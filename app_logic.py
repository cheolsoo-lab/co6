"""
app_logic.py — 화면(app.py)에서 쓰는 순수 로직 모음 (Streamlit 의존 없음 → 단독 테스트 가능)
카드 HTML 생성, 가격 포맷, 레버리지 상한 가이드, 주문 메모 텍스트 등.
"""
import html
import math
from typing import Dict, Optional, Tuple

import pandas as pd

REGIME_INFO = {
    "uptrend": {"emoji": "🟢", "title": "상승장", "color": "#16a34a", "bg": "rgba(22,163,74,.13)",
                "desc": "롱 위주. 급등 추격 말고 눌림목(되돌림 지정가)에서 진입"},
    "downtrend": {"emoji": "🔴", "title": "하락장", "color": "#dc2626", "bg": "rgba(220,38,38,.13)",
                  "desc": "숏 위주. 급락 추격 말고 반등 구간에서 진입"},
    "sideways": {"emoji": "🟡", "title": "횡보장", "color": "#d97706", "bg": "rgba(217,119,6,.13)",
                 "desc": "박스 경계에서만 진입. 방향은 기울기 점수로 판단하고 중간 구간은 관망"},
}
TREND_ICON = {"uptrend": "↑", "downtrend": "↓", "sideways": "→"}
TF_LABEL = {"4h": "4시간봉", "1h": "1시간봉"}

# bias → (방향, 한글 방향, 설명)
BIAS_INFO = {
    "long": ("long", "롱", "추세 눌림목 진입"),
    "short": ("short", "숏", "추세 반등 매도"),
    "wait_breakout_long": ("long", "롱", "박스 상단 돌파 · 봉 마감 직후 시장가"),
    "wait_breakout_short": ("short", "숏", "박스 하단 이탈 · 봉 마감 직후 시장가"),
    "range_fade_long": ("long", "롱", "박스 하단 반등(평균회귀)"),
    "range_fade_short": ("short", "숏", "박스 상단 저항(평균회귀)"),
    "donchian_long": ("long", "롱", "신고점 돌파(약 20일) · 시장가"),
    "donchian_short": ("short", "숏", "신저점 이탈(약 20일) · 시장가"),
    "st_long": ("long", "롱", "ATR 추적선 상승 전환 · 시장가"),
    "st_short": ("short", "숏", "ATR 추적선 하락 전환 · 시장가"),
    "retest_long": ("long", "롱", "🔁 돌파 후 되돌림(경계 지지 확인) · 시장가"),
    "retest_short": ("short", "숏", "🔁 이탈 후 되돌림(경계 저항 확인) · 시장가"),
    "div_long": ("long", "롱", "📐 위치 다이버전스(상승 추세 속 저점) · 시장가"),
    "div_short": ("short", "숏", "📐 위치 다이버전스(하락 추세 속 고점) · 시장가"),
    "pb_long": ("long", "롱", "📈 추세 눌림목(상승 추세 속 눌림 → 20EMA 위로 회복) · 시장가"),
    "pb_short": ("short", "숏", "📉 반등 숏(하락 추세 속 반등 → 20EMA 아래로 재마감) · 시장가"),
    "diag_long": ("long", "롱", "🧪 상승 빗각 지지(일봉 · 한국 09시 마감) · 시장가"),
    "wick_long": ("long", "롱", "🧪 아래꼬리 2연속(일봉 · 한국 09시 마감) · 시장가"),
    "spring_long": ("long", "롱", "👻 스프링(지지 살짝 이탈 → 복귀 → 박스 상단 돌파 확인)"),
    "spring_short": ("short", "숏", "👻 거울 스프링(저항 살짝 돌파 → 복귀 → 박스 하단 이탈 확인)"),
    "rx_long": ("long", "롱", "👻 20/50 눌림 재교차(50선 상승 중 두 번째 골든크로스)"),
    "rx_short": ("short", "숏", "👻 20/50 반등 재교차(50선 하락 중 두 번째 데드크로스)"),
}
FAMILY_TAG = {"돌파 후 되돌림": "🔁 돌파 후 되돌림", "위치 다이버전스": "📐 위치 다이버전스", "추세 눌림목": "📈 추세 눌림목",
              "빗각 지지": "🧪 빗각 지지", "아래꼬리 연속": "🧪 아래꼬리 연속"}

CSS = """
.block-container{padding-top:1.1rem;padding-bottom:3rem;max-width:720px}
.regime{border-radius:16px;padding:14px 16px;margin:6px 0 10px 0;border:1px solid rgba(128,128,128,.25)}
.regime .t{font-size:1.35rem;font-weight:800;line-height:1.3}
.regime .d{font-size:.88rem;opacity:.9;margin-top:8px;line-height:1.5}
.gauge{margin-top:12px}
.gauge-track{position:relative;height:8px;border-radius:999px;
  background:linear-gradient(90deg,#dc2626,#9ca3af,#16a34a)}
.gauge-mark{position:absolute;top:-4px;width:16px;height:16px;border-radius:50%;
  background:#fff;border:3px solid #111827;transform:translateX(-50%);box-shadow:0 1px 3px rgba(0,0,0,.4)}
.gauge-lbl{position:absolute;top:10px;font-size:.68rem;opacity:.65}
.gauge-lbl.left{left:0}.gauge-lbl.right{right:0}
.brk{margin-top:14px;font-size:.82rem;background:rgba(128,128,128,.12);border-radius:10px;padding:7px 10px}
.unver{margin-top:8px;font-size:.74rem;opacity:.65;font-style:italic}
.conf{margin-top:10px;font-size:.78rem;opacity:.85}
.conf .hint{opacity:.7;font-size:.72rem}
.regime .act{margin-top:6px;font-size:.92rem;font-weight:650;line-height:1.45}
.gauge-lbl.mid{left:50%;transform:translateX(-50%)}
.drow{margin-top:10px;padding:9px 11px;border-radius:12px;background:rgba(128,128,128,.08);line-height:1.5}
.drow .h{font-size:.78rem;opacity:.7;font-weight:700}
.drow .v{font-size:1.05rem;font-weight:800;margin-top:1px}
.drow .s{font-size:.82rem;opacity:.9;margin-top:3px}
.drow.main{background:rgba(128,128,128,.13);border:1px solid rgba(128,128,128,.25)}
.drow.muted .v{font-size:.92rem;font-weight:650;opacity:.85}
.rnote{margin-top:8px;font-size:.8rem}
.altv{margin-top:8px;font-size:.84rem;font-weight:600}
.flow{margin:6px 0 2px;font-size:.88rem;line-height:1.5;padding:8px 10px;border-radius:10px;background:rgba(128,128,128,.08)}
.allot{font-size:.86rem;line-height:1.6;padding:8px 10px;border-radius:10px;background:rgba(59,130,246,.08);margin-bottom:6px}
.valn{margin-top:6px;font-size:.78rem;opacity:.8}
.tf{display:flex;flex-direction:column;gap:6px}
.tfrow{display:flex;justify-content:space-between;align-items:center;gap:8px;
  background:rgba(128,128,128,.08);border-radius:10px;padding:7px 10px}
.tfl{font-size:.82rem}.tfw{display:block;font-size:.68rem;opacity:.6}
.tfv{font-size:.85rem;text-align:right}
.chips{display:flex;gap:6px;flex-wrap:wrap;margin-top:4px}
.chip{font-size:.75rem;padding:3px 9px;border-radius:999px;background:rgba(128,128,128,.16)}
.cc{border:1px solid rgba(128,128,128,.28);border-left:5px solid var(--c);border-radius:14px;
    padding:12px 14px;margin:10px 0 4px 0;background:rgba(128,128,128,.06)}
.cc.long{--c:#16a34a}.cc.short{--c:#dc2626}
.cc-head{display:flex;align-items:center;gap:8px;flex-wrap:wrap}
.pill{font-weight:700;font-size:.78rem;padding:2px 10px;border-radius:999px;color:#fff}
.pill.long{background:#16a34a}.pill.short{background:#dc2626}
.sym{font-size:1.15rem;font-weight:800}
.tag{font-size:.72rem;padding:1px 8px;border-radius:999px;background:rgba(245,158,11,.22)}
.sub{opacity:.75;font-size:.82rem;margin:3px 0 8px}
.grid{display:grid;grid-template-columns:repeat(3,1fr);gap:8px}
.lad{margin:6px 0 4px;border-radius:12px;overflow:hidden;border:1px solid rgba(128,128,128,.25)}
.lr{display:grid;grid-template-columns:7.2em 1fr auto;gap:2px 8px;padding:7px 10px;align-items:baseline}
.lr+.lr{border-top:1px dashed rgba(128,128,128,.3)}
.lr.tp{background:rgba(22,163,74,.10)}.lr.sl{background:rgba(220,38,38,.10)}.lr.en{background:rgba(59,130,246,.08)}
.lr .ll{font-weight:700;font-size:.84rem}.lr .lp{font-weight:800;font-size:1.02rem}
.lr .lm{font-size:.84rem;text-align:right;font-weight:700}.lr.tp .lm{color:#16a34a}.lr.sl .lm{color:#dc2626}
.lr .lc{font-size:.74rem;opacity:.7;margin-left:4px;font-weight:600}
.lr .ln{grid-column:1/-1;font-size:.76rem;opacity:.85}
.steps{margin:6px 0 2px 1.1em;padding:0;font-size:.82rem;line-height:1.55}
.steps li{margin:1px 0;font-size:.82rem !important;line-height:1.5 !important}.steps b{font-weight:800}
.chipline{font-size:.76rem;opacity:.8;margin:2px 0 4px}
details.more{margin-top:6px;font-size:.8rem}details.more summary{cursor:pointer;opacity:.8;font-weight:650}
.famt{font-size:.8rem;opacity:.75;margin-left:6px}
.tpact{font-size:.82rem;margin:4px 2px 2px;font-weight:600}
.szl{font-size:.82rem;margin:2px 2px 4px}
.flags{margin:2px 0}.fl{display:inline-block;font-size:.72rem;padding:1px 7px;margin:2px 4px 0 0;border-radius:999px;
 background:rgba(128,128,128,.14)}.fl.crit{background:rgba(220,38,38,.16);color:#b91c1c;font-weight:700}
.tags2{margin:4px 0}
.hc{border:1px solid rgba(128,128,128,.25);border-left:5px solid #888;border-radius:12px;padding:9px 11px;margin:8px 0}
.hc.long{border-left-color:#16a34a}.hc.short{border-left-color:#dc2626}
.hc-h{display:flex;justify-content:space-between;align-items:baseline;font-size:.95rem}
.hpl{font-weight:800}.hpl.pos{color:#16a34a}.hpl.neg{color:#dc2626}
.hact{margin:5px 0 6px;padding:5px 8px;border-radius:8px;background:rgba(128,128,128,.10);font-size:.86rem;font-weight:650}
.hact.need{background:rgba(250,204,21,.30)}
.hg{display:grid;grid-template-columns:1fr 1fr;gap:5px 10px}.hg .k{display:block;font-size:.7rem;opacity:.7}
.hg .v{font-size:.85rem;font-weight:700}.hg .v.sl{color:#dc2626}.hg .v.tp{color:#16a34a}
.hc.closed{border-left-color:#9ca3af;background:rgba(128,128,128,.06)}
.hact.urg{background:rgba(220,38,38,.20)}
.mstrip{border-radius:12px;padding:9px 12px;margin:4px 0 8px;background:rgba(128,128,128,.08)}
.mstrip .mt{font-size:1.02rem;font-weight:800}
.mstrip .mc{display:inline-block;font-size:.78rem;padding:2px 8px;margin:5px 5px 0 0;border-radius:999px;background:rgba(128,128,128,.14)}
.mstrip .mc.w{background:rgba(245,158,11,.22);font-weight:700}
.mtw{overflow-x:auto}.mtab{width:100%;border-collapse:collapse;font-size:.76rem;line-height:1.3}
.mtab th{text-align:left;font-weight:700;opacity:.75;padding:4px 4px;border-bottom:2px solid rgba(128,128,128,.3);white-space:nowrap}
.mtab td{padding:5px 4px;border-bottom:1px solid rgba(128,128,128,.18);vertical-align:top}
.mtab td.a{font-weight:700;border-radius:6px}.mtab td.a.need{background:rgba(250,204,21,.30)}.mtab td.a.urg{background:rgba(220,38,38,.22)}
.mtab tr.closed td{color:rgba(120,120,120,1)}.mtab tr.closed td.a{color:inherit}
.mtab .pos{color:#16a34a;font-weight:800}.mtab .neg{color:#dc2626;font-weight:800}.mtab .sl{color:#dc2626}.mtab .tp{color:#16a34a}
.mtab .sub{display:block;font-size:.68rem;opacity:.7;font-weight:500}
.grid div{background:rgba(128,128,128,.11);border-radius:10px;padding:6px 8px}
.k{display:block;font-size:.68rem;opacity:.7}
.v{display:block;font-weight:650;font-size:.9rem;word-break:break-all}
.v.sl{color:#dc2626}.v.tp{color:#16a34a}
.foot{font-size:.8rem;opacity:.9;margin-top:8px;line-height:1.55}
.warn{margin-top:6px;font-size:.78rem;color:#d97706}
.status{font-size:.82rem;font-weight:650;margin-top:4px}
.plan{margin-top:8px;font-size:.8rem;line-height:1.5;background:rgba(59,130,246,.10);border-radius:10px;padding:6px 9px}
.over{margin-top:6px;font-size:.78rem;color:#dc2626;font-weight:650}
.perp{margin-top:4px;font-size:.78rem;background:rgba(245,158,11,.15);border-radius:8px;padding:4px 8px}
.tag.ct{background:rgba(147,51,234,.18)}
.tag.lab{background:rgba(59,130,246,.16)}
.tag.grp{background:rgba(16,185,129,.18);font-weight:650}
.dead{font-size:.85rem;padding:6px 2px;border-bottom:1px solid rgba(128,128,128,.2)}
.watch{font-size:.86rem;padding:7px 2px;border-bottom:1px solid rgba(128,128,128,.2);line-height:1.5}
.hot{margin-top:3px;font-size:.78rem;color:#dc2626;font-weight:650}
"""


def fmt_price(x: Optional[float]) -> str:
    """가격 크기에 맞춰 소수점 자리수를 자동 조절."""
    if x is None or (isinstance(x, float) and math.isnan(x)):
        return "-"
    ax = abs(x)
    if ax >= 1000:
        return f"{x:,.2f}"
    if ax >= 10:
        return f"{x:,.3f}"
    if ax >= 1:
        return f"{x:.4f}"
    if ax >= 0.01:
        return f"{x:.5f}"
    return f"{x:.8f}"


def fmt_money(x: float) -> str:
    return f"{x:,.2f}" if abs(x) < 1000 else f"{x:,.0f}"


def leverage_guide(entry: float, sl: float, liq_multiple: float = 3.0, cap: int = 10) -> int:
    """격리마진 기준 레버리지 상한 가이드.
    청산까지의 거리(≈1/레버리지)가 손절까지의 거리보다 liq_multiple배 이상 멀도록 잡고, 상한은 cap배.
    (수수료·유지증거금은 무시한 근사치입니다. 레버리지가 높을수록 손절 전에 청산될 위험이 커집니다.)"""
    if not entry:
        return 1
    dist = abs(entry - sl) / entry
    if dist <= 0:
        return 1
    return int(max(1, min(cap, math.floor(1 / (liq_multiple * dist)))))


def side_info(bias: str) -> Tuple[str, str, str]:
    return BIAS_INFO.get(bias, ("long", bias, ""))


def sort_key(setup) -> Tuple[float, float]:
    """정렬: 연구실에서 '우선순위'로 통과한 표시가 많은 신호 먼저 → 알트 지수 대비 상대강도(없으면 BTC 대비).
    롱은 강할수록, 숏은 약할수록 위로."""
    from crypto_market_regime import PRIORITY_TAGS  # 지연 임포트
    pri = sum(t in PRIORITY_TAGS for t in (getattr(setup, "tags", None) or []))
    rs_alt = getattr(setup, "rs_alt", None)
    strength = rs_alt if rs_alt is not None else setup.rs
    return (pri, strength if side_info(setup.bias)[0] == "long" else -strength)


STATUS_INFO = {
    "ready": ("✅", "진입가 근처"), "chase": ("⏳", "추격 구간 · 지정가 대기"),
    "invalid": ("❌", "무효 · 손절선을 먼저 넘음"), "missed": ("⌛", "놓침 · 목표1에 먼저 도달"),
}


def exit_plan_text(setup, scale: float = 1.0) -> str:
    """청산 계획 한 줄. v27 규칙(목표1에서 팔지 않고 추적 손절로 전환) 또는 예전 규칙(목표1 절반 익절)."""
    from crypto_market_regime import exit_of  # 지연 임포트
    frac, trail_k, _ = exit_of(setup)
    side = side_info(setup.bias)[0]
    anchor = "최고가" if side == "long" else "최저가"
    trail = (f"{trail_k:g} ATR(≈{fmt_price(trail_k * setup.atr * scale)})"
             if getattr(setup, "atr", 0) else f"{trail_k:g} ATR")
    if frac >= 1:
        return "목표1에서 전량 익절"
    if frac <= 0:
        return f"목표1(추적 시작)에 닿아도 팔지 않음 → 손절을 진입가로 올림 → 이후 {anchor}에서 {trail} 되돌리면 전량 정리"
    return f"목표1에서 {int(round(frac * 100))}% 익절 → 남은 물량 손절을 진입가로 → 이후 {anchor}에서 {trail} 되돌리면 정리"


def tp1_label(setup) -> str:
    from crypto_market_regime import exit_of  # 지연 임포트
    return "목표1(추적 시작)" if exit_of(setup)[0] <= 0 else "목표1"


def market_price(setup) -> float:
    """v30.2: 수량·레버리지 계산 기준 가격. 시장가 신호는 지금 가격(진입가 표시는 신호 때 가격이라, 그사이 가격이
    움직였으면 손절까지 거리가 달라져 실제 손실이 계획한 리스크보다 커질 수 있었음), 지정가 신호는 진입가."""
    cp = getattr(setup, "current_price", None)
    if entry_label(setup) == "진입(시장가)" and cp:
        lg = side_info(setup.bias)[0] == "long"
        if (lg and cp > setup.sl) or (not lg and cp < setup.sl):
            return float(cp)
    return float(setup.entry_price)


def entry_label(setup) -> str:
    """신고점 돌파·즉시 진입은 시장가, 나머지는 지정가."""
    market = setup.bias.startswith(("donchian", "st_", "retest_", "div_", "pb_", "diag_", "wick_")) or "즉시 진입" in (setup.entry_note or "")
    return "진입(시장가)" if market else "진입(지정가)"


def perp_name(setup) -> str:
    ps = getattr(setup, "perp_symbol", "") or ""
    return (ps.split(":")[0] if ps else setup.symbol).replace("/", "")


def exec_rules(setup) -> list:
    """과거 검증과 똑같이 운용하기 위한 실행 규칙: 지정가 유효기간, 최대 보유 기한, 목표1 이후 트레일링 설정값."""
    import pandas as pd  # 지연 임포트
    from crypto_market_regime import TIMEFRAME, exit_of
    frac, trail_k, hold_bars = exit_of(setup)
    bar = pd.Timedelta(TIMEFRAME)
    now_kst = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
    hold_days = int(round(hold_bars * bar / pd.Timedelta("1D")))
    out = []
    sig = getattr(setup, "signal_ts", "") or ""
    if getattr(setup, "live_status", "") == "chase" and sig and entry_label(setup) != "진입(시장가)":
        cancel = pd.Timestamp(sig) + bar * 16 + pd.Timedelta(hours=9)  # 신호 봉 마감 + 15봉
        out.append(f"지정가 유효: {cancel:%m-%d %H}시까지 — 그때까지 안 닿으면 주문 취소")
        out.append(f"보유 기한: 체결 후 최대 {hold_days}일 — 그때까지 목표1·손절 모두 안 닿으면 정리")
    else:
        try:   # v35.9: 엔진(추적·관리표)과 같은 기한 = 신호 봉 마감 + 최대 보유 봉
            end_ = pd.Timestamp(sig) + bar * (1 + hold_bars) + pd.Timedelta(hours=9)
            out.append(f"보유 기한: {end_:%m-%d %H}시까지 — 목표1·손절 모두 안 닿으면 그때 정리")
        except Exception:
            out.append(f"보유 기한: 지금 진입하면 {now_kst + pd.Timedelta(days=hold_days):%m-%d}까지 — "
                       f"목표1·손절 모두 안 닿으면 그날 정리")
    if setup.tp1 is not None and setup.tp1 <= 0:   # v34: 손절폭이 아주 큰 숏은 목표1이 0 아래(도달 불가) → 손절·보유 기한으로만 정리
        out.append("목표1이 0 아래라 도달할 수 없어요 — 손절 주문만 걸고, 보유 기한이 되면 정리(과거 검증도 같은 방식)")
    elif getattr(setup, "atr", 0) and setup.tp1:
        cb = trail_k * setup.atr / setup.tp1 * 100
        if frac <= 0:
            out.append(f"진입 직후: 손절 주문 + 거래소 트레일링 주문(전량, 활성화 가격 = 목표1, 되돌림 {cb:.2f}%)을 미리 걸어두기 "
                       "— 봉 마감마다 손으로 옮기는 것과 결과 비슷(15분봉 5년 시험)")
            out.append("목표1 도달 시: 익절하지 말고 손절 주문만 진입가로 옮기기(본전) — 이후는 트레일링 주문이 정리")
        else:
            out.append(f"목표1 도달 시: {int(frac * 100)}% 익절 → 남은 물량 손절을 진입가로 → "
                       f"거래소 트레일링 주문(활성화 가격 = 목표1, 되돌림 {cb:.1f}%)")
    # 2026-10-16 추세 유효/깨짐 지표 10종 5년 검증: 눌림목은 진입 때 이미 추세가 깨져 보이는 게 정상(약 80%),
    # 그걸 이유로 미리 청산하면 거래당 +0.26R → +0.01~0.10R (3자료 모두). 박스·되돌림은 영향 거의 없음.
    from crypto_market_regime import SETUP_FAMILY
    if SETUP_FAMILY.get(getattr(setup, "bias", ""), "") == "빗각 지지":
        out.append("빗각 지지는 일봉 신호라 손절이 넓어요(진입가 − 2 일봉 ATR) — 수량은 이 손절폭 기준으로 계산했으니 레버리지만 지키기. "
                   "5년 검증: 승률 약 40%, 평균 보유 17일, 수익은 소수의 큰 상승(5R 넘는 거래)에서 나옴 — 작은 이익에 미리 팔지 않기")
    if SETUP_FAMILY.get(getattr(setup, "bias", ""), "") == "아래꼬리 연속":
        out.append("아래꼬리 연속은 일봉 신호라 손절이 넓어요(진입가 − 2 일봉 ATR) — 수량은 이 손절폭 기준으로 계산했으니 레버리지만 지키기. "
                   "5년 검증: 승률 약 43%, 평균 보유 17일, 5R에 닿은 뒤에야 최고가 − 3 ATR(4시간봉)로 따라 올리며, "
                   "수익은 소수의 큰 상승에서 나옴 — 작은 이익에 미리 팔지 않기")
    if SETUP_FAMILY.get(getattr(setup, "bias", ""), "") == "추세 눌림목":
        out.append("눌림목은 진입 때 이미 추세가 깨진 것처럼 보이는 게 정상(고점·저점 이탈·슈퍼트렌드 반대가 약 80%) — "
                   "그걸 이유로 손절·트레일링 전에 미리 청산하지 않기 (5년 검증: 그렇게 청산하면 거래당 +0.26R → +0.01~0.10R)")
    add = pyramid_line(setup)
    if add:
        out.append(add)
    return out


PYRAMID_SIZE = 0.5     # v32.7: 목표1에 닿으면 처음 수량의 0.5배 추가(5년 검증 전 신호 6/6 · 수동 6/6, 두 번 통과)


def pyramid_line(setup) -> Optional[str]:
    """불타기 안내(v32.7): 목표1에 처음 닿을 때 처음 수량의 0.5배 추가 — 추가분도 같은 추적 손절로 함께 정리."""
    from crypto_market_regime import PYRAMID_ON  # 지연 임포트
    if not PYRAMID_ON:   # v35.11: 불타기 권고 끔
        return None
    e_, sl_, tp_ = getattr(setup, "entry_price", None), getattr(setup, "sl", None), getattr(setup, "tp1", None)
    if not e_ or not sl_ or not tp_ or e_ == sl_ or tp_ <= 0:
        return None
    from crypto_market_regime import SETUP_FAMILY, CHOP_FAMILIES, exit_of  # 지연 임포트
    if SETUP_FAMILY.get(getattr(setup, "bias", ""), "") not in CHOP_FAMILIES:
        return None
    lg = side_info(setup.bias)[0] == "long"
    m = int(getattr(setup, "perp_mult", 1) or 1)
    trail_k = exit_of(setup)[1]
    return (f"➕ 불타기: 목표1 {fmt_price(tp_ * m)}에 닿으면 처음 수량의 {PYRAMID_SIZE:g}배 추가 — 진입할 때 목표1 가격에 "
            f"{'매수' if lg else '매도'} 역지정가(조건부) 주문을 같이 걸어 두면 돼요. 추가분도 처음 물량과 같은 추적 손절"
            f"({'최고가 −' if lg else '최저가 +'} {trail_k:g} ATR, 진입가보다 불리해지지 않게)로 함께 정리")


def elapsed_note(setup):
    """시장가 진입 신호의 '신호 봉 마감 후 경과 시간' 안내 (2년·82개 코인 1시간봉 검증 기준).
    반환 (문구, 단계: ok / warn / stop) 또는 None."""
    import pandas as pd  # 지연 임포트
    from crypto_market_regime import TIMEFRAME, ELAPSED_WARN_H, ELAPSED_STOP_H
    sig = getattr(setup, "signal_ts", "") or ""
    if not sig or entry_label(setup) != "진입(시장가)":
        return None
    close = pd.Timestamp(sig) + pd.Timedelta(TIMEFRAME)
    h = (pd.Timestamp.now(tz="UTC").tz_localize(None) - close).total_seconds() / 3600
    if h < 0:
        return None
    t = f"{int(h * 60)}분" if h < 1 else f"{h:.1f}시간"
    if setup.bias.startswith("diag_"):  # v31 5년 검증(Bitget 선물): 09시 +0.51R · 13시 +0.50R · 17시 +0.49R · 21시 +0.44R
        if h >= 13:
            return (f"⛔ 일봉 마감(09시) 후 {t} — 검증해 본 범위(21시까지) 밖이라 건너뛰세요", "stop")
        return (f"⏱ 일봉 마감(09시) 후 {t} — 빗각 지지는 그날 안에 들어가도 괜찮아요"
                f"(5년 검증 거래당: 09시 +0.51R · 13시 +0.50R · 17시 +0.49R · 21시 +0.44R)", "ok")
    if setup.bias.startswith("wick_"):  # v32 5년 검증(Bitget 선물): 09시 +0.71R · 13시 +0.70R · 17시 +0.63R · 21시 +0.62R
        if h >= 13:
            return (f"⛔ 일봉 마감(09시) 후 {t} — 검증해 본 범위(21시까지) 밖이라 건너뛰세요", "stop")
        return (f"⏱ 일봉 마감(09시) 후 {t} — 아래꼬리 연속은 그날 안에 들어가도 괜찮아요"
                f"(5년 검증 거래당: 09시 +0.71R · 13시 +0.70R · 17시 +0.63R · 21시 +0.62R)", "ok")
    if setup.bias.startswith("pb_"):    # 5년 검증: 바로 +0.29R · 4시간 늦게 +0.31R · 8시간 늦게 +0.25R
        if h >= 12:
            return (f"⛔ 신호 후 {t} — 12시간이 넘었어요. 검증해 본 범위(8시간) 밖이라 건너뛰세요", "stop")
        if h >= 8:
            return (f"⚠️ 신호 후 {t} — 8시간 넘게 늦으면 엣지가 줄어요(5년 검증: 8시간 늦게 +0.25R). 리스크를 줄이거나 건너뛰세요", "warn")
        return (f"⏱ 신호 후 {t} — 추세 눌림목은 늦어도 괜찮아요(5년 검증: 바로 +0.29R · 4시간 늦게 +0.31R · 8시간 늦게 +0.25R)", "ok")
    if setup.bias.startswith("div_"):   # 늦은 진입에 강함 (24개월 검증)
        if h >= 12:
            return (f"⛔ 신호 후 {t} — 12시간이 넘었어요. 검증해 본 범위(8시간) 밖이라 건너뛰세요", "stop")
        if h >= 8:
            return (f"⚠️ 신호 후 {t} — 8시간 넘게 늦으면 엣지가 줄어요(검증: 8시간 늦게 +0.70R). 리스크를 줄이거나 건너뛰세요", "warn")
        return (f"⏱ 신호 후 {t} — 위치 다이버전스는 늦어도 괜찮아요(검증: 바로 +0.96R · 4시간 늦게 +0.87R · 8시간 늦게 +0.70R). "
                f"새벽 신호는 아침에 들어가도 돼요", "ok")
    if setup.bias.startswith("retest_"):
        if h >= ELAPSED_STOP_H:
            return (f"⛔ 신호 후 {t} — 진입 비권장. 되돌림 확인 뒤 늦게 들어가면 엣지가 줄어요(5년 검증: 바로 +0.48R → 4시간 늦게 +0.32R)", "stop")
        if h >= ELAPSED_WARN_H:
            return (f"⚠️ 신호 후 {t} — 엣지가 줄고 있어요(5년 검증: 바로 +0.48R → 4시간 늦게 +0.32R). 리스크를 줄이거나 건너뛰세요", "warn")
        return (f"⏱ 신호 후 {t} — 지금 진입이 가장 좋아요(5년 검증: 봉 마감 직후 +0.48R)", "ok")
    don = setup.bias.startswith("donchian")
    if don and h >= 1:
        return (f"⛔ 신호 후 {t} — 신고점 돌파는 1시간 안에 들어가야 해요(2시간 넘으면 검증 결과 마이너스). 건너뛰세요", "stop")
    if h >= ELAPSED_STOP_H:
        return (f"⛔ 신호 후 {t} — 진입 비권장. 늦게 따라 들어간 돌파는 엣지가 크게 줄어요(5년 검증: 바로 +0.51R → 4시간 늦게 +0.38R → 8시간 +0.30R)", "stop")
    if h >= ELAPSED_WARN_H:
        return (f"⚠️ 신호 후 {t} — 엣지가 줄었어요. 리스크를 줄이거나 건너뛰세요(5년 검증: 바로 +0.51R → 4시간 늦게 +0.38R)", "warn")
    if h >= 1:
        return (f"⏱ 신호 후 {t} — 아직 괜찮지만 엣지가 줄기 시작했어요(5년 검증: 늦을수록 줄어 4시간 늦으면 +0.38R)", "ok")
    return (f"⏱ 신호 후 {t} — 지금 진입이 가장 좋아요(5년 검증: 봉 마감 직후 +0.51R)", "ok")


def flow_summary_html(regime) -> str:
    """시장 흐름 한 줄 요약: 일봉 흐름 점수, 며칠째인지, 최근 7일 강해지는지·약해지는지, 지수별 변화."""
    f = getattr(regime, "flow", None) or {}
    if not f.get("score"):
        return ""
    sc = f["score"][-1]
    st_kr = "상승" if sc >= 0.25 else ("하락" if sc <= -0.25 else "횡보")
    color = "#16a34a" if sc >= 0.25 else ("#dc2626" if sc <= -0.25 else "#d97706")
    d7 = f.get("delta7")
    trend = ""
    if d7 is not None:
        trend = " · 최근 7일 " + ("강해지는 중 ▲" if d7 > 0.1 else ("약해지는 중 ▼" if d7 < -0.1 else "큰 변화 없음"))
    chips = []
    if f.get("btc"):
        chips.append(f"BTC {f['btc'][-1] - 100:+.0f}%")
    if f.get("alt"):
        chips.append(f"알트 지수 {f['alt'][-1] - 100:+.0f}%")
    if f.get("b50pct") and f["b50pct"][-1] is not None:
        chips.append(f"50일선 위 코인 {f['b50pct'][-1]:.0f}%")
    days = len(f["score"])
    return (f'<div class="flow"><b style="color:{color}">일봉 흐름 {st_kr} {sc:+.2f}</b> · {f.get("state_days", 1)}일째{trend}'
            f'<br><span class="k">최근 {days}일 변화: {" · ".join(chips)}</span></div>')


def order_memo(setup, sizing: Dict, lev: int) -> str:
    """Bitget 선물 주문용 메모. 1000배 단위로 표기되는 선물은 가격·수량을 선물 기준으로 환산."""
    side, side_kr, sub = side_info(setup.bias)
    m = int(getattr(setup, "perp_mult", 1) or 1)
    lines = [
        f"{perp_name(setup)}  {side_kr} ({sub})",
        f"{entry_label(setup)}: {fmt_price(setup.entry_price * m)}",
        f"손절: {fmt_price(setup.sl * m)}",
        (f"{tp1_label(setup)}: {fmt_price(setup.tp1 * m)}" if tp1_label(setup) != "목표1"
         else f"목표1: {fmt_price(setup.tp1 * m)}  /  목표2(참고): {fmt_price(setup.tp2 * m)}"),
        f"청산: {exit_plan_text(setup, m)}",
        f"수량: {sizing['size'] / m:.4f}  (명목 ${fmt_money(sizing['notional'])})",
    ] + ([f"불타기: 목표1 {fmt_price(setup.tp1 * m)} 역지정가 {'매수' if side == 'long' else '매도'}, 수량 {sizing['size'] * PYRAMID_SIZE / m:.4f}"]
         if setup.tp1 and setup.tp1 > 0 and pyramid_line(setup) else []) + ([f"트레일링: 활성화 {fmt_price(setup.tp1 * m)}, 되돌림 {trail_callback_pct(setup):.2f}%"]
         if trail_callback_pct(setup) else []) + [
        f"레버리지 상한 가이드: {lev}배 이하 (격리)",
    ] + [f"실행: {x}" for x in exec_rules(setup)]
    if m > 1:
        lines.append(f"※ Bitget 선물은 {m:,}배 단위 표기라 가격은 ×{m:,}, 수량은 ÷{m:,} 해서 적었어요")
    return "\n".join(lines)


def watch_line(w: Dict) -> str:
    """돌파 임박 관찰 목록 한 줄. 선물이 1000배 표기면 가격도 선물 기준으로 환산."""
    m = int(w.get("perp_mult", 1) or 1)
    name = (w.get("perp_symbol") or w["symbol"]).split(":")[0].replace("/", "")
    long_side = w["side"] == "long"
    what = "⬆ 상단 돌파 대기 (롱)" if long_side else "⬇ 하단 이탈 대기 (숏)"
    vol = w.get("vol_ratio")
    vol_txt = f" · 거래량 {vol:.1f}배" + (" ↑" if vol and vol >= 1.2 else "") if vol else ""
    hot = ('<div class="hot">🔥 지금 경계를 넘는 중 — 이 봉이 경계 밖에서 마감하면(거래량 1.5배 이상) 추천으로 올라와요</div>'
           if w.get("crossing") else "")
    chk = "✓ Bitget 선물" if w.get("perp_ok") else ("Bitget 선물" if w.get("perp_symbol") else "⚠ 선물 미확인")
    return (f'<div class="watch"><b>{html.escape(name)}</b> <span class="k">({chk})</span> {what}<br>'
            f'<span class="k">경계 {fmt_price(w["trigger"] * m)} · 현재가 {fmt_price(w["price"] * m)} · '
            f'남은 거리 {w["dist_atr"]:.1f} ATR{vol_txt} · 박스 {html.escape(w.get("touches", ""))}</span>{hot}</div>')


def _pm(setup) -> int:
    return int(getattr(setup, "perp_mult", 1) or 1)


def paused_line(setup) -> str:
    """자동 중지된 신호 한 줄 (참고용). v35.9: 가격은 선물 표기(1000PEPE 등 ×배수)."""
    side, side_kr, sub = side_info(setup.bias)
    m = _pm(setup)
    return (f'<div class="dead"><b>{html.escape(setup.symbol)}</b> {side_kr} · {html.escape(sub)} '
            f'<span class="k">(진입 {fmt_price(setup.entry_price * m)} · 손절 {fmt_price(setup.sl * m)})</span></div>')


def skip_line(setup) -> str:
    """v32.9: 흔들림 상위 1/3이라 건너뛴 눌림목 한 줄 (참고용)."""
    side, side_kr, sub = side_info(setup.bias)
    vr = getattr(setup, "vol_rank", None); vp = getattr(setup, "vol_pct", None); vl = getattr(setup, "vol_line", None)
    why = (f"흔들림 {vp * 100:.1f}% (문턱 {vl * 100:.1f}%) · 스캔 코인 중 상위 {max(1, round((1 - vr) * 100)):.0f}%"
           if vr is not None and vp is not None and vl is not None else "흔들림 상위 1/3")
    return (f'<div class="dead"><b>{html.escape(setup.symbol)}</b> {side_kr} · {html.escape(sub)} '
            f'<span class="k">({why} · 진입 {fmt_price(setup.entry_price * _pm(setup))} · 손절 {fmt_price(setup.sl * _pm(setup))})</span></div>')


def shadow_line(setup) -> str:
    """v33: 👻 그림자 기록 신호 한 줄 (진입 대상 아님). 신호 봉 마감 시각(한국)·진입·손절·목표1."""
    import pandas as pd
    side, side_kr, sub = side_info(setup.bias)
    try:
        when = (pd.Timestamp(setup.signal_ts) + _bar_td() + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M")
    except Exception:
        when = "-"
    note = html.escape(str(setup.entry_note).split(" · 👻")[0])
    return (f'<div class="dead"><b>{html.escape(setup.symbol)}</b> {side_kr} · {html.escape(sub)} '
            f'<span class="k">(신호 봉 마감 {when} · 진입 {fmt_price(setup.entry_price * _pm(setup))} · 손절 {fmt_price(setup.sl * _pm(setup))} · '
            f'목표1 {fmt_price(setup.tp1 * _pm(setup))} 뒤 추적)<br>{note}</span></div>')


PORT_ICON = {"신규 진입": "🟢", "비중 조정": "🔄", "정리": "🔴", "유지": "⚪"}


def portfolio_line(r: Dict) -> str:
    """추세 포트폴리오 한 줄. 선물이 1000배 표기면 가격·수량을 선물 기준으로 환산."""
    m = int(r.get("perp_mult", 1) or 1)
    name = (r.get("perp_symbol") or r["symbol"]).split(":")[0].replace("/", "")
    qty = (r.get("qty") or 0.0) / m
    dq = (r.get("delta_qty") or 0.0) / m
    if r["status"] == "정리":
        why = f" — {html.escape(r['reason'])}" if r.get("reason") else ""
        body = f"<b>전량 정리</b> (어제 목표 {r['prev_weight']:.0%} · ${fmt_money(r.get('prev_notional', 0.0))}){why}"
    elif r["status"] == "비중 조정":
        verb = "늘리기" if dq > 0 else "줄이기"
        body = (f"비중 {r['prev_weight']:.0%} → <b>{r['weight']:.0%}</b> · 목표 ${fmt_money(r['notional'])} "
                f"(수량 약 {qty:,.4g}개 · {abs(dq):,.4g}개 {verb})")
    elif r["status"] == "신규 진입":
        body = f"목표 비중 <b>{r['weight']:.0%}</b> · ${fmt_money(r['notional'])} (롱 수량 약 {qty:,.4g}개)"
    else:
        body = f"목표 비중 <b>{r['weight']:.0%}</b> · ${fmt_money(r['notional'])} (수량 약 {qty:,.4g}개)"
    mn = r.get("min_notional") or 5.0                     # 모르면 Bitget 최소 주문 금액 5 USDT로 가정
    small = r["status"] != "정리" and 0 < r.get("notional", 0.0) < mn
    if small:
        body += f'<br>⚠️ 목표 금액이 최소 주문(약 ${fmt_money(mn)})보다 작아요 — 이 코인은 건너뛰세요(배분을 늘리면 해결)'
    return (f'<div class="watch">{PORT_ICON.get(r["status"], "")} <b>{html.escape(name)}</b> {r["status"]} · {body}<br>'
            f'<span class="k">종가 {fmt_price(r["close"] * m)} · 50일선 {fmt_price(r["exit_line"] * m)}'
            f'{" · 30일 수익률 " + format(r["ret30"], "+.1%") if r.get("ret30") is not None else ""}'
            f'{" · 선물 ×" + format(m, ",") + " 표기" if m > 1 else ""}</span></div>')


def portfolio_gate_html(pf: Dict, gate_text: str) -> str:
    """시장 관문 상태 상자"""
    g = pf.get("gate") or {}
    if not g.get("enabled", True):
        return ""
    on = g.get("on")
    head = ("🟢 <b>시장 관문 켜짐</b> — 추세 코인을 보유하는 구간" if on
            else "🔴 <b>시장 관문 꺼짐</b> — 포트폴리오 전부 현금(정리) 구간")
    chg = " · <b>오늘 바뀜</b>" if g.get("changed") else f" · {g.get('days', 0)}일째"
    tail = ""
    if not on:
        need = []
        if not g.get("btc_ok") and g.get("btc_sma"):
            need.append(f"BTC 종가가 100일선({fmt_price(g['btc_sma'])}) 위로 마감")
        if not g.get("breadth_ok"):
            need.append(f"20일선 위 코인 {g.get('need_up', 0)}개 이상(지금 {g.get('n_up', 0)}개)")
        tail = "<br>켜지는 조건: " + " 그리고 ".join(need) + " — 둘 다 맞는 날 09시에 진입 목록이 떠요"
        if pf.get("waiting"):
            tail += "<br>켜지면 들어갈 코인(개별 추세 충족): " + ", ".join(
                html.escape(s.split("/")[0]) for s in pf["waiting"])
    return (f'<div class="allot">{head}{chg}<br><span class="k">{html.escape(gate_text)} · '
            f'최근 90일 중 켜진 날 {g.get("on_ratio_90d", 0):.0%}</span>{tail}</div>')


def portfolio_exec_rules(gross_cap: float, deadline_kst: str) -> str:
    """포트폴리오 주문 방법(마크다운)"""
    margin = gross_cap / 2
    return (f"- ⏰ **언제**: 매일 09시 일봉 마감 뒤 목록이 바뀌어요. **오늘 {deadline_kst}까지** 조정하세요. "
            "검증에서 12시간 안에 하면 효과가 유지됐고, 하루 늦게 하면 대부분 사라졌어요. 놓친 날은 넘기고 다음 날 목록을 따르세요.\n"
            "- 🎯 **얼마나**: 목록의 **목표 금액(명목)** 에 맞추세요. 실제 보유가 앱의 어제 목표와 달라도 목표 금액 기준으로 맞추면 돼요.\n"
            "- 🧾 **주문**: 지정가(Post-only)로 매수 1호가/매도 1호가에 걸고, 30~60분 안에 안 채워지면 시장가로 바꾸세요 "
            "(전부 지정가로 채워지면 비용이 연 3%p 정도 줄어요). 관문이 꺼진 날·정리는 그날 안에 전부 정리.\n"
            f"- 🛡 **증거금**: 격리 마진·**레버리지 2배 고정**. 청산가가 진입가에서 약 −50% 떨어져 있어 급락 꼬리에도 안전해요. "
            f"비중 합계 {gross_cap:.0%}면 증거금은 포트폴리오 배분의 최대 {margin:.0%}가 필요해요. 3배 이상은 급락 때 청산 위험.\n"
            "- 🚫 **손절 주문 없음**: 일봉 종가로만 판단해요(장중 손절은 검증에서 오히려 나빴어요). 대신 관문·50일선이 정리 신호예요.")


def dead_line(setup) -> str:
    """무효·놓침 추천을 한 줄로."""
    side, side_kr, _ = side_info(setup.bias)
    icon, label = STATUS_INFO.get(setup.live_status, ("", setup.live_status))
    return (f'<div class="dead"><b>{html.escape(setup.symbol)}</b> {side_kr} · {icon} {html.escape(label)} '
            f'<span class="k">(현재가 {fmt_price(setup.current_price * _pm(setup))})</span></div>')


def _bar_td() -> "pd.Timedelta":
    """v35.9: 봉 길이(4시간봉 고정이던 계산을 앱 설정 봉에 맞춤)."""
    import pandas as pd  # 지연 임포트
    try:
        from crypto_market_regime import TIMEFRAME
        return pd.Timedelta(TIMEFRAME)
    except Exception:
        return pd.Timedelta(hours=4)


def _bar_h() -> float:
    return _bar_td() / pd.Timedelta(hours=1)


def _hold_text(bars: int) -> str:
    import pandas as pd  # 지연 임포트
    from crypto_market_regime import TIMEFRAME
    d = bars * pd.Timedelta(TIMEFRAME) / pd.Timedelta("1D")
    return f"{d:g}일" if d >= 1 else f"{bars}봉"


def trail_callback_pct(setup) -> Optional[float]:
    """거래소 트레일링 주문 되돌림 %(활성화 가격 = 목표1 기준) — exec_rules와 같은 계산."""
    from crypto_market_regime import exit_of  # 지연 임포트
    tp_ = getattr(setup, "tp1", None)
    if not tp_ or tp_ <= 0 or not getattr(setup, "atr", 0):
        return None
    return exit_of(setup)[1] * setup.atr / tp_ * 100


def ladder_html(setup, sizing: Dict, compact: bool = False) -> str:
    """v35.2 실전 관리용 가격 사다리: 목표1(불타기·본전 이동) / 진입 / 손절을 가격 순서대로, 진입가 대비 %와 손익 금액까지.
    롱은 위가 목표1, 숏은 위가 손절. 1000배 표기 선물은 가격 ×배수 · 수량 ÷배수."""
    from crypto_market_regime import exit_of  # 지연 임포트
    e = html.escape
    lg = side_info(setup.bias)[0] == "long"
    mkt = entry_label(setup) == "진입(시장가)"
    m = int(getattr(setup, "perp_mult", 1) or 1)
    px = market_price(setup); sl = float(setup.sl); tp = float(setup.tp1) if setup.tp1 else 0.0
    q = float(sizing.get("size") or 0.0); risk_amt = float(sizing.get("risk_amount") or 0.0)
    dist = abs(px - sl)
    frac, trail_k, _ = exit_of(setup)
    pct = lambda x: f"{(x - px) / px * 100:+.1f}%" if px else ""
    tp_ok = tp > 0
    pyr = tp_ok and pyramid_line(setup) is not None
    rows = []
    if tp_ok:
        r1 = abs(tp - px) / dist if dist > 0 else 0.0
        note = ["닿으면 손절을 진입가(본전)로"]
        if frac <= 0:
            note.append(f"이후 {'최고가 −' if lg else '최저가 +'} {trail_k:g} ATR 추적")
        if pyr:
            note.append(f"➕ 불타기 {PYRAMID_SIZE:g}배({q * PYRAMID_SIZE / m:.4f}개)")
        rows.append(("tp", "🎯 목표1", fmt_price(tp * m), pct(tp), f"+${fmt_money(r1 * risk_amt)} (+{r1:.1f}R)", " · ".join(note)))
    else:
        rows.append(("tp", "🎯 목표1", "도달 불가", "", "", "목표1이 0 아래 — 손절·보유 기한으로만 정리"))
    rows.append(("en", "▶ 진입 " + ("시장가" if mkt else "지정가"), fmt_price(px * m), "",
                 f"{q / m:.4f}개", f"명목 ${fmt_money(sizing.get('notional', 0.0))}"))
    rows.append(("sl", "🛑 손절", fmt_price(sl * m), pct(sl), f"−${fmt_money(risk_amt)} (−1R)", "전량 손절 주문(물타기·손절 옮기기 없음)"))
    order = rows if lg else rows[::-1]
    body = "".join(f'<div class="lr {c}"><span class="ll">{e(l)}</span><span class="lp">{e(pv)}'
                   f'<span class="lc">{e(pc)}</span></span><span class="lm">{e(mo)}</span>'
                   + ("" if compact else f'<div class="ln">{e(n)}</div>') + '</div>'
                   for c, l, pv, pc, mo, n in order)
    return f'<div class="lad">{body}</div>'


def order_steps_html(setup, sizing: Dict, lev: int) -> str:
    """v35.2 주문 순서 체크리스트(정확한 가격·수량)."""
    import pandas as pd  # 지연 임포트
    from crypto_market_regime import exit_of, TIMEFRAME  # 지연 임포트
    e = html.escape
    lg = side_info(setup.bias)[0] == "long"
    mkt = entry_label(setup) == "진입(시장가)"
    m = int(getattr(setup, "perp_mult", 1) or 1)
    px = market_price(setup); q = float(sizing.get("size") or 0.0)
    tp = float(setup.tp1) if setup.tp1 else 0.0
    frac, trail_k, hold_bars = exit_of(setup)
    cb = trail_callback_pct(setup)
    hold_days = int(round(hold_bars * pd.Timedelta(TIMEFRAME) / pd.Timedelta("1D")))
    now_kst = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
    st_ = []
    st_.append(f"<b>{'시장가' if mkt else '지정가'} {'롱' if lg else '숏'} {q / m:.4f}개</b> (명목 ${fmt_money(sizing.get('notional', 0.0))} · 격리 {lev}배 이하)")
    st_.append(f"<b>손절 주문 {fmt_price(float(setup.sl) * m)}</b> 전량 — 맞으면 −${fmt_money(sizing.get('risk_amount', 0.0))}")
    if tp > 0 and frac <= 0 and cb:
        st_.append(f"<b>트레일링 주문</b> 전량 — 활성화 {fmt_price(tp * m)} · 되돌림 {cb:.2f}%")
    if tp > 0 and pyramid_line(setup):
        st_.append(f"<b>불타기 역지정가 {'매수' if lg else '매도'} {fmt_price(tp * m)} · {q * PYRAMID_SIZE / m:.4f}개</b> "
                   "— 체결되면 추가분도 같은 트레일링으로")
    if tp > 0:
        st_.append(f"목표1 {fmt_price(tp * m)} 닿으면 <b>손절 주문을 {fmt_price(px * m)}(본전)로</b> 옮기기")
    st_.append(f"<b>{(now_kst + pd.Timedelta(days=hold_days)):%m-%d}</b>까지 안 끝나면 그 봉 종가에 정리(최대 {hold_days}일)")
    return '<ol class="steps">' + "".join(f"<li>{x}</li>" for x in st_) + "</ol>"


def held_row(t: Dict) -> Dict:
    """v35.2 보유 중 포지션 한 줄 요약(표) — 지금 손절선·목표1·불타기 상태·남은 기간."""
    lv = t.get("live") or {}
    m = float(t.get("mult") or 1)
    p = lambda x: fmt_price(None if x is None else float(x) * m)
    long_ = t.get("direction") == "long"
    coin = t["symbol"].split("/")[0] if m == 1 else f"{int(m)}{t['symbol'].split('/')[0]}"
    if not lv:
        return {"코인": coin, "방향": "롱" if long_ else "숏", "진입": "-", "지금": "-", "R": None,
                "지금 손절선": "-", "목표1": "-", "불타기": "-", "남은 기간": "-"}
    stage = lv.get("stage", 0)
    no_tp = lv.get("tp1") is not None and float(lv["tp1"]) <= 0
    pyr = lv.get("pyramid") or {}
    pyr_s = ("-" if no_tp else "대기(목표1 주문)" if pyr.get("first_idx") is None
             else "✅ 방금 도달" if pyr.get("now") else "도달함")
    left = max(0, lv.get("hmax", 0) - lv.get("held", 0))
    rn = lv.get("R_now")
    return {"코인": coin, "방향": "롱" if long_ else "숏", "진입": p(lv.get("entry")), "지금": p(lv.get("last_close")),
            "R": None if rn is None else round(float(rn), 2),
            "지금 손절선": p(lv.get("sl") if stage == 0 else lv.get("stop_next")) + ("" if stage == 0 else " (추적)"),
            "목표1": "도달 불가" if no_tp else ("도달 ✅" if stage > 0 else p(lv.get("tp1"))),
            "불타기": pyr_s, "남은 기간": f"{left * _bar_h() / 24:.1f}일"}


def held_table(tracks: list, balance: float, risk_pct: float):
    """v35.3 보유 포지션 관리표(수동 거래용) — 지금 걸어 둘 손절 주문·목표1·불타기·기한·지금 할 일.
    반환: (DataFrame, 할 일 있는 행 표시 목록). 가격은 선물 표기(1000PEPE 등 ×배수), 수량은 지금 설정(계좌·위험%) 기준 추정."""
    rows, need = [], []
    now_kst = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
    for t in tracks:
        lv = t.get("live") or {}
        m = float(t.get("mult") or 1)
        p = lambda x: fmt_price(None if x is None else float(x) * m)
        long_ = t.get("direction") == "long"; sg = 1 if long_ else -1
        coin = t["symbol"].split("/")[0] if m == 1 else f"{int(m)}{t['symbol'].split('/')[0]}"
        if not lv:
            rows.append({"코인": coin, "방향": "롱" if long_ else "숏", "👉 지금 할 일": "계산 전 — 잠시 뒤 확인"}); need.append(False); continue
        ent, last = float(lv["entry"]), float(lv["last_close"])
        stage = lv.get("stage", 0); rn = lv.get("R_now")
        no_tp = lv.get("tp1") is not None and float(lv["tp1"]) <= 0
        stop = float(lv["sl"] if stage == 0 else lv.get("stop_next") or lv["sl"])
        tp1 = float(lv["tp1"]) if lv.get("tp1") is not None else None
        pyr = lv.get("pyramid") or {}
        left = max(0, int(lv.get("hmax", 0)) - int(lv.get("held", 0)))
        end_kst = now_kst + _bar_td() * left
        try:
            end_kst = pd.Timestamp(lv["last_ts"]) + _bar_td() * (left + 1) + pd.Timedelta(hours=9)
        except Exception:
            pass
        rk = abs(float(t.get("entry") or ent) - float(t.get("sl") or lv["sl"]))
        q = (balance * risk_pct / 100 * float(t.get("risk_mult") or 1.0) / rk / m) if rk > 0 and balance else None
        pyr_on = not no_tp
        if not pyr_on: pyr_s = "-"
        elif pyr.get("first_idx") is None: pyr_s = f"대기 @{p(pyr.get('level', tp1))}"
        elif pyr.get("now"): pyr_s = "✅ 방금 도달"
        else: pyr_s = "도달함"
        # 지금 할 일(급한 순)
        if left <= 1: act = "⏰ 이번 봉 마감에 정리"
        elif pyr.get("now"): act = f"➕ 불타기 체결 확인 · 추가분 손절 {p(pyr.get('add_stop') or stop)}"
        elif stage >= 1: act = f"🛑 손절 {p(stop)}로 옮기기(트레일링 주문이면 그대로)"
        elif left <= 6: act = f"⏰ 기한 임박 — {end_kst:%m-%d %H}시 정리"
        elif rn is not None and rn <= -0.5: act = "손절 유지 · 물타기 금지"
        elif tp1 and not no_tp and abs(tp1 - last) / last < 0.01: act = "🎯 목표1 임박 — 불타기·트레일링 주문 확인"
        else: act = "그대로"
        need.append(act != "그대로")
        sl_s = p(stop) + (" 추적" if stage >= 1 else "") + f" ({(stop - last) / last * 100:+.1f}%)"
        tp_s = ("도달 불가" if no_tp else "✅ 도달" if stage > 0 else f"{p(tp1)} ({(tp1 - last) / last * 100:+.1f}%)")
        py_s = pyr_s + (f" · {q * PYRAMID_SIZE:.4f}개" if (q is not None and pyr_on and pyr.get("first_idx") is None) else "")
        rows.append({
            "👉 지금 할 일": act,
            "코인": f"{coin} {'롱' if long_ else '숏'}",
            "손익": (f"{rn:+.2f}R · {sg * (last - ent) / ent * 100:+.1f}%" if rn is not None else "-"),
            "🛑 손절 주문": sl_s, "🎯 목표1": tp_s, "➕ 불타기": py_s,
            "진입 → 지금": f"{p(ent)} → {p(last)}",
            "수량": "-" if q is None else f"{q:.4f}",
            "⏱ 기한": f"{end_kst:%m-%d %H}시 ({left * _bar_h() / 24:.1f}일)",
            "_long": long_, "_rn": rn})
    order = sorted(range(len(rows)), key=lambda i: (not need[i], i))
    return pd.DataFrame([rows[i] for i in order]), [need[i] for i in order]


def held_cards_html(df: "pd.DataFrame", need: list) -> str:
    """v35.3 휴대폰용 보유 포지션 카드(표와 같은 값): 지금 할 일 → 손절 주문 · 목표1 · 불타기 · 진입/지금 · 수량 · 기한."""
    e = html.escape; out = []
    for i, r in df.reset_index(drop=True).iterrows():
        side = "long" if r.get("_long") else "short"
        rn = r.get("_rn"); pl = "pos" if (rn is not None and rn == rn and rn > 0) else ("neg" if (rn is not None and rn == rn and rn < 0) else "")
        cell = lambda k, v, c="": f'<div><span class="k">{e(k)}</span><span class="v {c}">{e(str(v))}</span></div>'
        out.append(f'<div class="hc {side}"><div class="hc-h"><b>{e(str(r["코인"]))}</b><span class="hpl {pl}">{e(str(r.get("손익", "")))}</span></div>'
                   f'<div class="hact{" need" if need[i] else ""}">👉 {e(str(r["👉 지금 할 일"]))}</div>'
                   f'<div class="hg">{cell("🛑 손절 주문", r.get("🛑 손절 주문", "-"), "sl")}{cell("🎯 목표1", r.get("🎯 목표1", "-"), "tp")}'
                   f'{cell("➕ 불타기", r.get("➕ 불타기", "-"))}{cell("진입 → 지금", r.get("진입 → 지금", "-"))}'
                   f'{cell("수량(설정 기준)", r.get("수량", "-"))}{cell("⏱ 기한", r.get("⏱ 기한", "-"))}</div></div>')
    return "".join(out)


def held_detail_html(t: dict) -> str:
    """보유 포지션 한 건의 자세한 할 일(접힘)."""
    import re as _re
    title, lines = held_position_card(t)
    li = "".join(f"<li>{_re.sub(r'[*][*](.+?)[*][*]', r'<b>\1</b>', html.escape(x))}</li>" for x in lines)
    return f'<details class="more"><summary>{html.escape(title)}</summary><ul class="steps">{li}</ul></details>'


def card_html(setup, sizing: Dict, risk_pct: float, over_limit: bool = False) -> str:
    side, side_kr, sub = side_info(setup.bias)
    mkt = entry_label(setup) == "진입(시장가)"
    lev = leverage_guide(market_price(setup), setup.sl)
    e = html.escape
    tags = ""
    if setup.poc_confluence:
        tags += '<span class="tag">🎯 매물대 겹침</span>'
    if setup.sweep_confluence:
        tags += '<span class="tag">🩸 유동성 스윕</span>'
    grp = getattr(setup, "group", "")
    if grp:
        tags += f'<span class="tag grp">{e(grp)}</span>'
    vt = getattr(setup, "vol_tier", "")
    if vt:
        tags += f'<span class="tag">{e(vt.replace("거래량 ", ""))}</span>'
    if getattr(setup, "counter_trend", False):
        tags += '<span class="tag ct">↔ 시장 역행</span>'
    from crypto_market_regime import SETUP_FAMILY, exit_of, TIMEFRAME  # 지연 임포트
    fam_ = SETUP_FAMILY.get(setup.bias, "")
    if fam_ in FAMILY_TAG:
        tags += f'<span class="tag lab">{e(FAMILY_TAG[fam_])}</span>'
    status = getattr(setup, "live_status", "") or ("chase" if setup.is_chase else "ready")
    s_icon, s_label = STATUS_INFO.get(status, ("", ""))
    from crypto_market_regime import TAG_LABELS, PRIORITY_TAGS, LAB_TAGS  # 지연 임포트
    for t in [t for t in (getattr(setup, "tags", None) or []) if t in PRIORITY_TAGS or t in LAB_TAGS]:
        star = "⭐ " if t in PRIORITY_TAGS else ""
        tags += f'<span class="tag lab">{star}{e(TAG_LABELS.get(t, t))}</span>'
    stats = f"BTC 대비 {setup.rs:+.1f}%"
    if getattr(setup, "rs_alt", None) is not None:
        stats += f" · 알트 대비 {setup.rs_alt:+.1f}%"
    warn = ""
    if status == "chase" and setup.entry_price and mkt:
        # v30.2: 시장가 신호(박스 돌파·되돌림·눌림목)는 '지정가 대기'가 검증에서 더 나빴음 → 지정가 안내 대신 시간 기준 안내
        s_icon, s_label = "⏳", "신호 때 가격에서 멀어짐 · 시장가 신호"
        gap = (setup.current_price - setup.entry_price) / setup.entry_price * 100
        warn = (f'<div class="warn">⏳ 현재가가 신호 때 가격보다 {abs(gap):.1f}% {"위" if gap > 0 else "아래"} — '
                f'시장가 신호라 지정가로 되돌림을 기다리지 마세요(5년 검증: 되돌아올 때만 체결되면 크게 가는 신호를 놓쳐 더 나빴어요). '
                f'신호 봉 마감 2시간 안이면 지금 가격으로 진입하고, 지났으면 건너뛰세요. 수량은 지금 가격 기준으로 계산했어요</div>')
    elif status == "chase" and setup.entry_price:
        gap = (setup.current_price - setup.entry_price) / setup.entry_price * 100
        warn = (f'<div class="warn">⏳ 현재가가 진입가보다 {abs(gap):.1f}% '
                f'{"위" if gap > 0 else "아래"} — 지정가만 걸어두고 기다리세요 (지금 시장가 진입은 추격)</div>')

    def cell(k: str, v: str, cls: str = "") -> str:
        return f'<div><span class="k">{e(k)}</span><span class="v {cls}">{e(v)}</span></div>'

    grid_old = "".join([
        cell("현재가", fmt_price(setup.current_price)),
        cell(entry_label(setup), fmt_price(setup.entry_price)),
        cell("손절", fmt_price(setup.sl), "sl"),
        cell(tp1_label(setup), fmt_price(setup.tp1) if setup.tp1 > 0 else "도달 불가(0 아래)", "tp"),
        (cell("최대 보유", _hold_text(exit_of(setup)[2])) if exit_of(setup)[0] <= 0
         else cell("목표2(참고)", fmt_price(setup.tp2), "tp")),
        cell("손익비", f"{setup.rr_ratio:.2f}"),
    ])
    mf_ = int(getattr(setup, "perp_mult", 1) or 1)
    foot = (f"수량 <b>{sizing['size'] / mf_:.4f}</b>{'(선물 표기)' if mf_ > 1 else ''} · 명목 ${fmt_money(sizing['notional'])} · "
            f"손절 시 손실 ${fmt_money(sizing['risk_amount'])} (계좌의 {risk_pct:g}%)<br>"
            f"레버리지 상한 가이드 <b>{lev}배 이하</b> (격리마진)")
    plan = (f'<details class="more"><summary>📖 청산·실행 규칙 자세히</summary><div class="plan">🧭 청산: {e(exit_plan_text(setup, mf_))}'
            + "".join(f"<br>📅 {e(x)}" for x in exec_rules(setup)) + "</div></details>")
    mm_ = int(getattr(setup, "perp_mult", 1) or 1)
    chips_ = [f"현재가 {fmt_price(setup.current_price * mm_)}"]
    if mkt and abs(market_price(setup) - setup.entry_price) > 1e-12:
        chips_.append(f"신호 때 {fmt_price(setup.entry_price * mm_)}")
    chips_.append(f"손익비 {setup.rr_ratio:.2f}")
    if exit_of(setup)[0] > 0 and getattr(setup, "tp2", None):
        chips_.append(f"목표2(참고) {fmt_price(setup.tp2 * mm_)}")
    kw_ = getattr(setup, "kelly_w", 1.0) or 1.0
    if kw_ != 1.0:
        chips_.append(f"⚖️ 켈리 ×{kw_:g}")
    grid = (f'<div class="chipline">{e(" · ".join(chips_))}</div>' + ladder_html(setup, sizing)
            + order_steps_html(setup, sizing, lev))
    m = int(getattr(setup, "perp_mult", 1) or 1)
    perp_note = (f'<div class="perp">Bitget 선물 표기 <b>{e(perp_name(setup))}</b> — 카드의 가격(×{m:,})·수량(÷{m:,})은 '
                 f'선물 주문 기준으로 환산해서 적었어요</div>') if m > 1 else ""
    if over_limit:
        warn += '<div class="over">⛔ 총 리스크 상한 초과 — 지금은 참고만 (보유 포지션이 정리되면 검토)</div>'
    if sizing.get("capped"):
        warn += (f'<div class="over">💧 유동성 상한: 이 코인 24시간 거래대금의 작은 비율(${fmt_money(sizing["cap_notional"])})로 '
                 f'주문 금액을 줄였어요 — 큰 주문은 체결 비용이 커져서 검증 성과를 깎아요</div>')
    el = elapsed_note(setup)
    if el:
        cls = "over" if el[1] in ("warn", "stop") else "plan"
        warn += f'<div class="{cls}">{e(el[0])}</div>'
    if getattr(setup, "event_note", ""):
        warn += (f'<div class="over">📅 {e(setup.event_note)} — 크게 흔들리는 시간대라 권장 리스크를 절반으로 계산했어요. '
                 f'검증에서 이 시간대 진입은 평균 −0.25R이었으니 가능하면 건너뛰세요</div>')
    if getattr(setup, "drift_note", ""):     # v32.3 FOMC 선반영 참고(표시만)
        warn += f'<div class="plan">📐 {e(setup.drift_note)}</div>'
    if getattr(setup, "fixed_risk", None) and fam_ in ("빗각 지지", "아래꼬리 연속"):
        warn += (f'<div class="over">✅ {fam_} 승격 — 실전 30건 확인을 통과했지만 5년 계좌 모의를 0.5배로 해서 '
                 f'위험 {setup.fixed_risk:g}배까지만 써요. 수량은 이미 낮춰서 계산했어요</div>')
    elif getattr(setup, "fixed_risk", None):
        kw2_ = getattr(setup, "kelly_w", 1.0) or 1.0
        warn += (f'<div class="over">📉 추세 눌림목은 위험 {setup.fixed_risk:g}배 고정'
                 + (f' × 켈리 {kw2_:g}' if kw2_ != 1.0 else '') +
                 ' — 거래당 수익이 박스 돌파·되돌림보다 작아, 5년 검증에서 비중을 낮춘 쪽이 계좌 효율(연수익÷낙폭)이 더 좋았어요. '
                 '수량은 이미 낮춰서 계산했어요</div>')
    if getattr(setup, "sunday_half", False):
        warn += ('<div class="over">🗓 일요일 진입 — 5년 검증에서 일요일에 들어간 박스 돌파·되돌림·눌림목은 손절이 잦아'
                 '(72~76%, 다른 날 56~58%) 거래당 손해였어요. 조용한 일요일 변동폭으로 잡은 손절이 월요일 오전 변동성에 걸리기 쉬워 '
                 '리스크를 절반으로 계산했어요</div>')
    if getattr(setup, "funding_half", False):   # v35
        f3_ = getattr(setup, "funding_f3", None) or 0.0
        side_ = "롱" if f3_ > 0 else "숏"
        warn += (f'<div class="over">💸 펀딩 쏠림 — 최근 3일 펀딩이 연 {f3_ * 100:+.0f}%로 {side_} 쪽에 몰려 있어요. '
                 '5년 검증에서 이렇게 쏠린 방향으로 들어간 거래는 성적이 크게 낮아(2021~23 −0.37R, 2024~ +0.05R · 쏠리지 않았을 때 '
                 '+0.47R · +0.42R) 리스크를 절반으로 계산했어요</div>')
    if getattr(setup, "low_vol_half", False):   # v35.12
        warn += (f'<div class="over">💧 거래대금 적음 — 24시간 {(getattr(setup, "vol24h", 0) or 0) / 1e6:.1f}백만$ (기준 3백만$ 미만). '
                 '급등락과 체결 오차가 커서 리스크를 절반으로 계산했어요</div>')
    if getattr(setup, "chop_half", False):
        warn += (f'<div class="over">🌊 시장 출렁임 지수 {getattr(setup, "chop_value", 0) or 0:.1f} (기준 52 초과) — 시장 전체가 방향 없이 출렁이는 구간이에요. '
                 '5년 검증에서 이런 때 박스 돌파·되돌림 성적이 크게 떨어져 리스크를 절반으로 계산했어요</div>')
    if getattr(setup, "half_start", False):
        warn += ('<div class="over">🌱 새 매매법 — 실전 기록이 쌓이기 전이라 리스크를 절반으로 낮춰 수량을 계산했어요 '
                 '(실전 추적 30건 평균이 플러스면 자동으로 정상 리스크)</div>')
    if getattr(setup, "trial", False) and fam_ == "빗각 지지":
        warn += ('<div class="over">🧪 시험 운용 신호(빗각 지지) — 5년 검증에서 거래당 성과는 좋았지만 사전 기준(사이클 교차·전 신호 계좌)을 '
                 '다 넘지 못해 리스크를 ¼로 낮춰 수량을 계산했어요. 실전 30건 평균이 플러스면 0.5배로 승격</div>')
    elif getattr(setup, "trial", False) and fam_ == "아래꼬리 연속":
        warn += ('<div class="over">🧪 시험 운용 신호(아래꼬리 연속) — 5년 검증의 사전 기준(3자료·사이클·플라시보·계좌)을 모두 통과했지만 '
                 '새 매매법이라 실전 30건을 확인할 때까지 리스크를 ¼로 낮춰 수량을 계산했어요. 실전 30건 평균이 플러스면 0.5배로 승격</div>')
    elif getattr(setup, "trial", False):
        warn += ('<div class="over">🧪 시험 운용 신호 — 리스크를 ¼로 낮춰 수량을 계산했어요 '
                 '(실전 30건이 과거 기준선 안에 들면 자동으로 정상 리스크로 승격)</div>')
    # v31: 작은 계좌에서 위험을 낮춘 신호(시험 운용 ¼·눌림목 ½)는 주문 금액이 거래소 최소 주문보다 작을 수 있음
    try:
        from crypto_market_regime import bitget_min_notional  # 지연 임포트
        mult_ = int(getattr(setup, "perp_mult", 1) or 1)
        mn_ = bitget_min_notional(getattr(setup, "perp_symbol", "") or "", market_price(setup) * mult_) or 5.0
    except Exception:
        mn_ = 5.0
    if sizing.get("notional") and 0 < sizing["notional"] < mn_:
        need_ = mn_ / sizing["notional"] * risk_pct
        tip_ = ("시험 운용 신호라 건너뛰고 결과만 지켜보는 걸 권해요(앱이 추천 결과를 자동으로 기록해요)"
                if getattr(setup, "trial", False) else "수량을 억지로 늘리지 말고 건너뛰는 걸 권해요")
        warn += (f'<div class="over">🪙 주문 금액 ${fmt_money(sizing["notional"])}가 Bitget 최소 주문(약 ${fmt_money(mn_)})보다 작아요 — '
                 f'최소 금액으로 넣으면 손절 시 손실이 계좌의 약 {need_:.2f}%(계산한 위험 {risk_pct:g}%)가 돼요. {tip_}</div>')
    if getattr(setup, "health", "") == "caution":
        warn += ('<div class="over">🛡 자동 방어: 이 신호 유형의 최근 실전 성과가 기준 아래라 '
                 '권장 리스크를 절반으로 낮춰 수량을 계산했어요</div>')
    if getattr(setup, "already_tracked", ""):
        warn += (f'<div class="over">📌 같은 코인·같은 방향 추천({e(setup.already_tracked)})이 아직 진행 중이에요 — '
                 '검증 규칙은 코인당 한 포지션이라 이 추천은 실전 추적에 따로 남지 않아요. 앞 포지션을 들고 있으면 추가 진입하지 마세요</div>')
    if getattr(setup, "opposite_tracked", ""):
        warn += (f'<div class="over">↔️ 이 코인은 반대 방향 추천({e(setup.opposite_tracked)})이 아직 진행 중이에요 — '
                 '검증 규칙은 방향과 상관없이 코인당 한 포지션이라 이 추천은 건너뛰고 실전 추적에도 남지 않아요. '
                 '앞 포지션은 원래 손절·목표대로 두세요 (5년 검증에서 이런 경우는 자료마다 4~7번뿐이고, 무시·양쪽 보유·뒤집기의 결과 차이가 거의 없었어요)</div>')
    # v35.3 간단 카드: 사다리(목표1·진입·손절) + 목표1에서 할 일 한 줄 + 수량 한 줄 + 짧은 표시들. 나머지는 '자세히'로 접음.
    frac_, trail_k_, hold_bars_ = exit_of(setup)
    tp_ok_ = bool(setup.tp1 and setup.tp1 > 0)
    q_ = float(sizing.get("size") or 0.0) / mm_
    act_ = []
    if tp_ok_:
        act_.append("손절 → 본전")
        if pyramid_line(setup):
            act_.append(f"➕ 불타기 {q_ * PYRAMID_SIZE:.4f}개")
        cb_ = trail_callback_pct(setup)
        if frac_ <= 0 and cb_:
            act_.append(f"추적 시작(되돌림 {cb_:.2f}%)")
    tp_line = (f'<div class="tpact">🎯 목표1 닿으면: {e(" · ".join(act_))}</div>' if act_ else "")
    now_kst_ = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
    hold_d_ = int(round(hold_bars_ * pd.Timedelta(TIMEFRAME) / pd.Timedelta("1D")))
    size_line = (f'<div class="szl">명목 ${fmt_money(sizing["notional"])} · 손절 시 −${fmt_money(sizing["risk_amount"])}(계좌 {risk_pct:g}%) · '
                 f'레버리지 ≤ {lev}배(격리) · 기한 {(now_kst_ + pd.Timedelta(days=hold_d_)):%m-%d}</div>')
    crit, soft = [], []
    if over_limit: crit.append("⛔ 리스크 상한 초과 — 참고만")
    if status == "chase": crit.append("⏳ 신호 가격에서 멀어짐")
    el_ = elapsed_note(setup)
    if el_ and el_[1] in ("warn", "stop"): crit.append("⏱ 진입 시간 " + ("지남" if el_[1] == "stop" else "늦음"))
    if getattr(setup, "already_tracked", ""): crit.append("📌 같은 코인 진행 중")
    if getattr(setup, "opposite_tracked", ""): crit.append("↔️ 반대 방향 진행 중 — 건너뛰기")
    if "🪙" in warn: crit.append("🪙 최소 주문 미달")
    if getattr(setup, "event_note", ""): crit.append("📅 큰 발표 — ½")
    if getattr(setup, "health", "") == "caution": soft.append("🛡 자동 방어")
    if getattr(setup, "trial", False): soft.append("🧪 시험 운용")
    if getattr(setup, "fixed_risk", None) and fam_ == "추세 눌림목": soft.append("½ 눌림목")
    if getattr(setup, "sunday_half", False): soft.append("½ 일요일")
    if getattr(setup, "chop_half", False): soft.append("½ 출렁임")
    if getattr(setup, "funding_half", False): soft.append("½ 펀딩 쏠림")
    if getattr(setup, "low_vol_half", False): soft.append("½ 거래대금 적음")
    if sizing.get("capped"): soft.append("💧 유동성 상한")
    kwc_ = getattr(setup, "kelly_w", 1.0) or 1.0
    if kwc_ != 1.0: soft.append(f"⚖️ 켈리 ×{kwc_:g}")
    flags = ("".join(f'<span class="fl crit">{e(x)}</span>' for x in crit)
             + "".join(f'<span class="fl">{e(x)}</span>' for x in soft))
    fam_short = FAMILY_TAG.get(fam_, fam_) if fam_ else sub
    sig_ = ""
    try:
        sig_ = (pd.Timestamp(setup.signal_ts) + pd.Timedelta(TIMEFRAME) + pd.Timedelta(hours=9)).strftime("%m-%d %H시 마감")
    except Exception:
        pass
    more = (f'<details class="more"><summary>ⓘ 주문 순서 · 규칙 · 주의 자세히</summary>'
            f'{order_steps_html(setup, sizing, lev)}'
            f'<div class="sub">{e(sub)} · {e(stats)} · 현재가 {fmt_price(setup.current_price * mm_)} · 손익비 {setup.rr_ratio:.2f}</div>'
            f'<div class="tags2">{tags}</div>'
            f'<div class="plan">🧭 청산: {e(exit_plan_text(setup, mm_))}' + "".join(f"<br>📅 {e(x)}" for x in exec_rules(setup)) + "</div>"
            f'<div class="foot">{foot}</div>{warn}</details>')
    return (f'<div class="cc {side}">'
            f'<div class="cc-head"><span class="pill {side}">{e(side_kr)}</span>'
            f'<span class="sym">{e(perp_name(setup) if mm_ > 1 else setup.symbol.split("/")[0])}</span>'
            f'<span class="famt">{e(fam_short)}</span></div>'
            f'<div class="status">{s_icon} {e(s_label)}{(" · " + e(sig_)) if sig_ else ""}</div>'
            f'{ladder_html(setup, sizing, compact=True)}{tp_line}{size_line}'
            f'<div class="flags">{flags}</div>{more}</div>')


BIG_FLOW = {"uptrend": "상승 쪽", "downtrend": "하락 쪽", "sideways": "중립"}


def macro_trade_line(mf: Optional[Dict]) -> str:
    """v29.7: 이 카드가 실제 추천에 주는 영향(거시 필터)을 한 줄로 — 색이 아니라 이 줄이 매매 규칙."""
    mf = mf or {}
    sc = mf.get("score")
    if sc is None:
        return "📌 매매 규칙: 일봉 흐름 점수를 아직 계산하지 못해 롱·숏 모두 추천해요"
    if sc >= 0.25:
        if mf.get("blocked_side") == "숏":
            return (f"📌 매매 규칙: 일봉 흐름 점수 {sc:+.2f} (+0.25 이상) → <b>숏 추천 제외, 롱만</b> "
                    "· 5년 검증에서 이 구간 숏은 평균 −0.08R(2021~23 −0.63R)")
        return (f"📌 일봉 흐름 점수 {sc:+.2f} (+0.25 이상)인데 거시 필터가 꺼져 있어 숏도 추천 중 "
                "· 5년 검증에서 이 구간 숏은 평균 −0.08R(2021~23 −0.63R)")
    if sc <= -0.25:
        if mf.get("blocked_side") == "롱":
            return (f"📌 매매 규칙: 일봉 흐름 점수 {sc:+.2f} (−0.25 이하) → <b>롱 추천 제외, 숏만</b> "
                    "· 5년 검증에서 이 구간 롱은 평균 −0.23R")
        return (f"📌 일봉 흐름 점수 {sc:+.2f} (−0.25 이하)인데 거시 필터가 꺼져 있어 롱도 추천 중 "
                "· 5년 검증에서 이 구간 롱은 평균 −0.23R")
    return (f"📌 매매 규칙: 일봉 흐름 점수 {sc:+.2f} (−0.25~+0.25 중립) → <b>롱·숏 모두 추천</b> "
            "· 5년 검증에서 신호 성과가 가장 좋았던 구간(롱 +0.41R · 숏 +0.82R)")


DIR_COLOR = {"down": ("#dc2626", "rgba(220,38,38,.10)"), "down_w": ("#f97316", "rgba(249,115,22,.09)"),
             "flat": ("#6b7280", "rgba(107,114,128,.10)"), "up_w": ("#65a30d", "rgba(101,163,13,.09)"),
             "up": ("#16a34a", "rgba(22,163,74,.10)")}
def _reason_txt(r: dict) -> str:
    """모델 근거 하나를 쉬운 말로: 무엇이 얼마인지 + 오를 확률을 높였는지·낮췄는지"""
    k, v = r["k"], r["v"]
    txt = {"r7": f"BTC 최근 7일 {v:+.0%}", "r30": f"BTC 30일 {v:+.0%}", "r90": f"BTC 90일 {v:+.0%}",
           "d_e50": f"BTC가 50일 평균보다 {abs(v):.0%} {'위' if v >= 0 else '아래'}",
           "d_s200": f"BTC가 200일선보다 {abs(v):.0%} {'위' if v >= 0 else '아래'}",
           "breadth": f"20일선 위 알트 {v:.0%}", "macro": f"일봉 흐름 점수 {v:+.2f}",
           "alt_r30": f"알트 지수 30일 {v:+.0%}",
           "altbtc_r30": f"알트가 30일간 BTC보다 {abs(v):.0%} {'더 오름' if v >= 0 else '덜 오름'}"}.get(k, f"{k} {v:+.2f}")
    return f"{txt} → 오를 확률 {'높임 ↑' if r['c'] > 0 else '낮춤 ↓'}"


def big_trend_html(oc: dict, lg: dict) -> str:
    """v35.8 큰 흐름(6~12개월): 온체인 바닥권(MVRV<1 → 오름 쪽) + 그 밖엔 200일선. 과열(≥3)은 시기마다 뒤집혀 표시만.
    사전 등록 dir 시험(교차 검토 확인): 200일선만 6개월 적중 62% → 바닥권 더하면 70%, 1년 56% → 69%. 1개월 이내는 '늘 오름' 수준 → 매매 규칙엔 안 씀."""
    from crypto_market_regime import ONCHAIN_DIR_STATS as S, ONCHAIN_HOT
    e = html.escape
    mv = oc.get("mv")
    if mv is not None and mv < 1:
        v, col = f"오름 쪽 — 온체인 저평가 바닥권 (실현가격 {oc['rp']:,.0f} 아래 {mv - 1:+.0%}, MVRV {mv:.2f})", "#16a34a"
        why = (f"과거 이런 날: 6개월 뒤 오른 비율 {S['low']['up180']:.0%} · 1년 뒤 {S['low']['up365']:.0%}(중앙값 {S['low']['med365']:+.0%}) "
               f"— 모든 날은 {S['base180']:.0%}·{S['base365']:.0%}. 단, 그 전에 15~45% 더 빠진 적이 많아요. "
               "할 일은 위 150일선 판단 그대로 — 일찍 사는 이득은 그 사이 낙폭으로 상쇄됐어요.")
    elif lg.get("d_s200") is not None:
        up = lg["d_s200"] >= 0
        hot = mv is not None and mv >= ONCHAIN_HOT
        v, col = (f"{'오름' if up else '내림'} 쪽 — BTC 200일선 {'위' if up else '아래'} ({lg['d_s200']:+.0%})"
                  + (f" · 온체인 과열 구간(MVRV {mv:.2f})" if hot else (f" · 온체인 중립(MVRV {mv:.2f})" if mv is not None else ""))), "#6b7280"
        why = "온체인이 바닥권이 아닐 땐 200일선만 봐요 — 이것만으로는 늘 '오름'이라고 하는 것보다 낫지 않았어요(참고 수준)."
        if hot:
            why += (f" 과열(MVRV ≥ {ONCHAIN_HOT:.0f})은 2014년 이후 1년 뒤 오른 비율 {S['hot']['up365']:.0%}였지만 "
                    f"2010~13년엔 {S['hot']['up365_old']:.0%}로 엇갈려 방향 판단엔 안 써요.")
    else:
        return ('<div class="drow muted"><div class="h">큰 흐름 6~12개월</div><div class="v">계산 못 함</div>'
                '<div class="s">온체인·BTC 일봉 자료를 받지 못했어요</div></div>')
    proof = (f"시험(사전 등록·교차 검토, BTC 2014~): 200일선만 6개월 적중 {S['a180'][0]:.0%} → 바닥권 더하면 {S['a180'][1]:.0%}, "
             f"1년 {S['a365'][0]:.0%} → {S['a365'][1]:.0%} (바뀐 날 있는 연도 {S['years180']}·{S['years365']}에서 나아짐). "
             f"1주·1개월 적중은 {S['short'][0]:.0%}·{S['short'][1]:.0%}로 늘 '오름'({S['short_base'][0]:.0%}·{S['short_base'][1]:.0%})과 같아 "
             "선물 진입·거시 필터엔 안 써요. 독립 사례는 바닥 4~5번뿐.")
    return (f'<div class="drow"><div class="h">큰 흐름 6~12개월 · 온체인 + 200일선</div>'
            f'<div class="v" style="color:{col}">{e(v)}</div><div class="s">{e(why)}</div>'
            f'<div class="s" style="opacity:.75">{e(proof)}</div></div>')


def direction_html(d: dict, macro_filter: Optional[Dict] = None) -> str:
    """v30 메인 거시 카드 — 검증을 통과한 것만 위에, 약한 참고는 아래로.
    ① BTC 보유 판단(150일선, 5년 검증 통과) ② 추천 신호 규칙(거시 필터, 검증 통과)
    ③ 앞으로 2주 기울기(시간 순서 재검증에서 동전 수준 → 참고만) ④ 1~3일(어떤 지표도 50% 못 넘음 → 판단 안 함)"""
    e = html.escape
    mid, sh, hd = (d or {}).get("mid") or {}, (d or {}).get("short") or {}, (d or {}).get("hold") or {}
    from crypto_market_regime import BTC_HOLD_MA, BTC_HOLD_STATS
    sa, sb = BTC_HOLD_STATS["A"], BTC_HOLD_STATS["B"]
    proof = (f'5년 검증: 2021~23 연 {sa["cagr"]:+.0%}(그냥 보유 {sa["bh_cagr"]:+.0%}) · 최대 낙폭 {sa["mdd"]:.0%}({sa["bh_mdd"]:.0%}) | '
             f'2024~ 연 {sb["cagr"]:+.0%}({sb["bh_cagr"]:+.0%}) · 낙폭 {sb["mdd"]:.0%}({sb["bh_mdd"]:.0%}) · 수수료·펀딩 포함, 100·200일선도 비슷하게 통과')
    if hd:
        if hd["above"]:
            col, bg = "#16a34a", "rgba(22,163,74,.10)"
            head = f'✅ BTC 롱 보유 유지 — 일봉 종가가 {BTC_HOLD_MA}일선 위 ({hd["gap"]:+.1%}) · {hd["days"]}일째'
            todo = (f'할 일: 들고 있기. 매일 오전 9시(일봉 마감) 종가가 {BTC_HOLD_MA}일선(지금 {hd["ma"]:,.0f}) 아래로 마감하면 청산')
        else:
            col, bg = "#6b7280", "rgba(107,114,128,.10)"
            head = f'⏸ BTC 청산·대기 — 일봉 종가가 {BTC_HOLD_MA}일선 아래 ({hd["gap"]:+.1%}) · {hd["days"]}일째'
            todo = (f'할 일: 현금으로 기다리기. 종가가 {BTC_HOLD_MA}일선(지금 {hd["ma"]:,.0f}) 위로 마감하면 다시 롱. '
                    '숏은 하지 않기 — 이평선 아래 숏은 2024년 이후 손실이라 검증 탈락')
        hold = (f'<div class="drow main"><div class="h">BTC 보유 판단 · 검증 통과</div>'
                f'<div class="v" style="color:{col}">{e(head)}</div><div class="s">{e(todo)}</div>'
                f'<div class="s" style="opacity:.75">{e(proof)} · {e(hd.get("asof", ""))} 일봉 기준</div></div>')
    else:
        col, bg = "#6b7280", "rgba(107,114,128,.10)"
        hold = ('<div class="drow main"><div class="h">BTC 보유 판단 · 검증 통과</div><div class="v">계산 못 함</div>'
                '<div class="s">BTC 일봉을 받지 못했어요 — 다음 분석 때 다시 계산해요</div></div>')
    rule = f'<div class="act" style="margin-top:10px">{macro_trade_line(macro_filter)}</div>'
    big = big_trend_html((d or {}).get("onchain") or {}, (d or {}).get("long") or {})
    if mid.get("p") is not None:
        b = mid["bin"]
        two = (f'<div class="drow muted"><div class="h">앞으로 2주 · 참고(예측력 확인 안 됨)</div>'
               f'<div class="v">{e(mid["label"])} · BTC 오를 확률 {mid["p"]:.0%}</div>'
               f'<div class="s">과거 이런 확률일 때 BTC 오른 비율 {b["p_up"]:.0%}(평균 {b["mean"]:+.1%}) · 알트 지수 {b["alt_p_up"]:.0%}({b["alt_mean"]:+.1%}). '
               f'근거: {" · ".join(e(_reason_txt(r)) for r in mid.get("reasons", []))}</div>'
               f'<div class="s" style="opacity:.7">실제로 쓸 때처럼 시간 순서로 다시 시험하면(2022-08~2026-09, 매달 다시 학습) 적중 45~51%·AUC 0.49로 동전 수준이었어요. 위 \'과거 비율\'은 미래 자료가 섞인 시험에서 나온 값이라 실제보다 좋게 보여요 — 참고로만 보고 매매엔 쓰지 않아요</div></div>')
    else:
        two = (f'<div class="drow muted"><div class="h">앞으로 2주 · 참고(예측력 확인 안 됨)</div><div class="v">계산 못 함</div>'
               f'<div class="s">{e(mid.get("error", "자료 부족"))}</div></div>')
    r3 = sh.get("r3d")
    short = (f'<div class="drow muted"><div class="h">앞으로 1~3일</div><div class="v">판단 안 함</div>'
             f'<div class="s">5년 검증에서 어떤 지표도 50%(동전 던지기)를 넘지 못했어요'
             + (f' · 사실: 최근 3일 BTC {r3:+.1%}' if r3 is not None else "") + '</div></div>')
    return (f'<div class="regime" style="background:{bg};border-left:5px solid {col}">'
            f'<div class="t">🧭 거시 방향 · 지금 할 일</div>{hold}{rule}{big}{two}{short}'
            f'<div class="unver">지지·저항선, 추세선, 매물대, 오더블록, 피보나치, 라운드 넘버는 5년 검증(31개 코인)에서 아무 가격선보다 '
            f'반등을 더 잘 하지 않았어요 — 선에서의 반등을 미리 믿고 들어가지 마세요.</div></div>')


def regime_html(regime, macro_hours: float = 0.0, macro_filter: Optional[Dict] = None, compact: bool = False) -> str:
    """메인 거시 방향 카드: 한 줄 결론 → 행동 가이드 → 방향 게이지 → 근거 설명 → (횡보) 전환 기준선 → 신뢰도.
    v29.7: 색(큰 흐름 점수)과 글(BTC 일봉·4시간 추세 조합)이 달라 '초록불인데 횡보'처럼 헷갈려서, 제목에 둘을 나눠 쓰고
    실제 추천에 영향을 주는 규칙(거시 필터)과 '색은 진입 신호가 아님'을 함께 보여줌."""
    info = REGIME_INFO[regime.overall]
    score = max(-1.0, min(1.0, regime.score))
    pos_pct = (score + 1) / 2 * 100
    conf_color = {"높음": "#16a34a", "보통": "#d97706", "낮음": "#6b7280"}.get(regime.confidence_label, "#6b7280")
    e = html.escape

    breakout = ""
    if regime.breakout_up and regime.breakout_down:
        from crypto_market_regime import fmt_range  # 지연 임포트(app_logic 단독 임포트 가능하게)
        breakout = (f'<div class="brk">📏 BTC 최근 3일(4시간봉 20개) 범위: 고점 <b>{e(fmt_range(regime.breakout_up))}</b> · '
                    f'저점 <b>{e(fmt_range(regime.breakout_down))}</b><br><span class="hint">4시간마다 새로 계산돼서 '
                    f'계속 바뀌는 참고값이에요. 새 저점이 나오면 그 값으로 내려가고, 오래된 저점이 3일 밖으로 빠지면 다시 올라가요. '
                    f'진입 신호나 전환 기준이 아니에요.</span></div>')
    alt_line = (f'<div class="altv">🪙 {e(regime.alt_view)}</div>' if getattr(regime, "alt_view", "") else "")
    val_line = (f'<div class="valn">📏 {e(regime.validation_note)}</div>' if getattr(regime, "validation_note", "") else "")
    notes = ""
    if regime.shock:
        notes += '<div class="rnote">⚡ BTC 급변 감지 — 국면을 즉시 반영했어요</div>'
    if regime.transition_pending:
        notes += '<div class="rnote">⏳ 새 방향이 나왔지만 아직 확인 중 — 다음 봉 마감 때 확정돼요</div>'
    if regime.lean_verified is False:
        notes += '<div class="unver">ⓘ 횡보 중 방향 판단(기울기)은 아직 실측 검증 전이라 참고용이에요</div>'

    return (
        f'<div class="regime" style="background:{info["bg"]};border-left:5px solid {info["color"]}">'
        f'<div class="t">{info["emoji"]} 큰 흐름 {BIG_FLOW[regime.overall]} · 지금 {e(regime.headline)}</div>'
        + ("" if compact else f'<div class="act">{macro_trade_line(macro_filter)}</div>') +
        f'<div class="act">▶ {e(regime.action)}</div>'
        f'<div class="gauge"><div class="gauge-track">'
        f'<span class="gauge-lbl left">하락</span><span class="gauge-lbl mid">중립</span>'
        f'<span class="gauge-lbl right">상승</span>'
        f'<div class="gauge-mark" style="left:{pos_pct:.1f}%"></div></div></div>'
        f'<div class="d">{e(regime.explanation)}</div>'
        f'{alt_line}{val_line}'
        f'{breakout}{notes}'
        f'<div class="conf">판단 신뢰도 <b style="color:{conf_color}">{e(regime.confidence_label)}</b>'
        f' <span class="hint">· 근거들이 같은 방향을 가리키는 정도</span></div>'
        + ("" if compact else
           f'<div class="unver">🚦 색은 큰 흐름 참고용이지 진입 신호가 아니에요. 일봉 중심이라 하루 이틀 하락으로는 잘 안 바뀌고, '
           f'바뀌어도 봉 2개 마감까지 확인 후 바뀌어요. 5년 검증: 일봉 흐름이 강한 상승(+0.25 이상)일 때 앱의 롱 신호도 '
           f'평균 +0.02R로 이득이 거의 없었어요 — 진입은 추천 카드만.</div>') +
        f'</div>'
    )


def regime_detail_html(regime) -> str:
    """'판단 근거 자세히' 안에 넣는 근거별 정리 (메인 카드에는 결론만)."""
    e = html.escape
    comps = getattr(regime, "components", None)
    if comps:
        rows_ = []
        for c in comps:
            v = c["value"]
            color = "#16a34a" if v > 0.1 else ("#dc2626" if v < -0.1 else "#d97706")
            arrow = "↑" if v > 0.1 else ("↓" if v < -0.1 else "→")
            rows_.append(f'<div class="tfrow"><span class="tfl">{e(c["name"])}<span class="tfw">비중 {c["weight"]:.0%}</span></span>'
                         f'<span class="tfv"><b style="color:{color}">{arrow} {e(c["text"])}</b></span></div>')
        rows_.append(f'<div class="tfrow"><span class="tfl">종합 점수<span class="tfw">−1 ~ +1</span></span>'
                     f'<span class="tfv"><b>{regime.score:+.2f}</b> (±0.25 넘으면 추세)</span></div>')
        return f'<div class="tf">{"".join(rows_)}</div>'
    kr = {"uptrend": "상승", "downtrend": "하락", "sideways": "횡보"}
    color = {"uptrend": "#16a34a", "downtrend": "#dc2626", "sideways": "#d97706"}

    def row(label: str, weight: str, value_html: str) -> str:
        return (f'<div class="tfrow"><span class="tfl">{e(label)}<span class="tfw">{e(weight)}</span></span>'
                f'<span class="tfv">{value_html}</span></div>')

    def trend(t: str) -> str:
        return f'<b style="color:{color[t]}">{TREND_ICON[t]} {kr[t]}</b>'

    rows = [
        row("큰 흐름 · BTC 일봉", "비중 35%", trend(regime.daily_trend)),
        row(f"중기 흐름 · BTC {TF_LABEL.get(getattr(regime, 'timeframe', '4h'), '4시간봉')}", "비중 30%",
            trend(regime.btc_trend)),
    ]
    if regime.breadth_up_pct is not None:
        rows.append(row(f"시장 참여 · 코인 {regime.breadth_n}개", "비중 25%",
                        f'<b style="color:#16a34a">상승 {regime.breadth_up_pct:.0f}%</b> · '
                        f'<b style="color:#dc2626">하락 {regime.breadth_down_pct:.0f}%</b>'))
    else:
        rows.append(row("시장 참여 · 스캔 코인", "비중 25%", "이번엔 스캔 전이라 미반영"))
    span = (regime.snapshot or {}).get("macro_span_hours", 0.0)
    if span >= 24:
        rows.append(row("도미넌스·TOTAL", "비중 10%",
                        f"BTC.D {TREND_ICON[regime.btc_d_trend]} · USDT.D {TREND_ICON[regime.usdt_d_trend]} · "
                        f"TOTAL2 {TREND_ICON[regime.total2_trend]} · TOTAL3 {TREND_ICON[regime.total3_trend]}"))
    else:
        rows.append(row("도미넌스·TOTAL", "비중 10%", f"기록 {span:.0f}시간 — 24시간 이후 반영"))
    rows.append(row("종합 점수", "−1 ~ +1", f"<b>{regime.score:+.2f}</b> (±0.25 넘으면 추세)"))
    return f'<div class="tf">{"".join(rows)}</div>'


# ---------------------------------------------------------------- v35.4 수동 매매 관리표
CLOSED_SHOW_H = 36     # 청산·미체결 기록을 관리표에 남겨 두는 시간(사용자 요청: 최소 하루 → 하루 반)


def _naive(x) -> Optional[pd.Timestamp]:
    try:
        ts = pd.Timestamp(x)
    except Exception:
        return None
    if ts is pd.NaT:
        return None
    return ts.tz_convert(None) if ts.tzinfo is not None else ts


def _qfmt(q: Optional[float]) -> str:
    if q is None or q != q:
        return "-"
    return f"{q:,.0f}" if q >= 100 else (f"{q:,.2f}" if q >= 1 else f"{q:.4f}")


def track_exit_price(t: dict) -> Optional[float]:
    """청산 가격(현물 단위) — 비용 빼기 전 R(gross_R)로 되계산: 진입가 + 방향 × gross_R × 처음 손절폭."""
    try:
        e, sl, g = float(t["entry"]), float(t["sl"]), float(t["gross_R"])
        return e + (1 if t.get("direction") == "long" else -1) * g * abs(e - sl)
    except Exception:
        return None


def track_closed_at(t: dict) -> Optional[pd.Timestamp]:
    """청산이 확정된 시각(UTC): 종료 = 청산 봉 마감, 미체결 = 판정 시각."""
    if t.get("status") == "종료" and t.get("exit_ts"):
        ts = _naive(t["exit_ts"])
        return None if ts is None else ts + _bar_td()
    if t.get("status") == "미체결" and t.get("checked"):
        return _naive(t["checked"])
    return None


def manage_pick(tracks: list, hours: float = CLOSED_SHOW_H) -> list:
    """관리표에 올릴 기록: 보유·지정가 대기 + 최근 hours시간 안에 청산·미체결된 것."""
    now = pd.Timestamp.now(tz="UTC").tz_localize(None)
    out = []
    for t in tracks:
        s = t.get("status")
        if t.get("paused"):   # v35.9: 자동 중지 신호(진입 대상 아님)는 내 포지션이 아니라 관리표에서 뺌
            continue
        if s in ("보유", "대기"):
            out.append(t)
        elif s in ("종료", "미체결"):
            ca = track_closed_at(t)
            if ca is not None and now - ca <= pd.Timedelta(hours=hours):
                out.append(t)
    return out


def _event_mult() -> float:
    try:
        from crypto_market_regime import EVENT_RISK_MULT
        return float(EVENT_RISK_MULT)
    except Exception:
        return 0.5


def _pyr_family(t: dict) -> bool:
    try:
        from crypto_market_regime import CHOP_FAMILIES, PYRAMID_ON
        return PYRAMID_ON and t.get("family") in CHOP_FAMILIES
    except Exception:
        return False


def manage_table(tracks: list, balance: float, risk_pct: float, live: Optional[Dict] = None):
    """v35.4 보유 포지션 관리표(수동 매매용). 반환 (DataFrame, need, urgent).
    - 보유: 지금 걸어 둘 손절가·목표1·불타기(도달하면 진입 + 손절가)·기한. live = {심볼: 실시간 가격(현물 단위)}면
      손절선·목표1을 넘었는지 실시간으로 알려줌(기록 자체는 4시간봉 마감 때 확정).
    - 청산·미체결: CLOSED_SHOW_H시간 동안 남겨 '무엇을 정리할지' 보여줌.
    가격은 선물 표기(1000PEPE 등 ×배수), 수량은 지금 설정(계좌·위험%) 기준 추정."""
    from crypto_market_regime import risk_at     # v35.13: 수량 = 지금 잔고 × 들어갈 때의 위험 %
    live = live or {}
    rows, need, urg = [], [], []
    for t in tracks:
        m = float(t.get("mult") or 1)
        p = lambda x: fmt_price(None if x is None else float(x) * m)
        long_ = t.get("direction") == "long"; sg = 1 if long_ else -1
        base = t["symbol"].split("/")[0]
        coin = base if m == 1 else f"{int(m)}{base}"
        try:
            rk = abs(float(t.get("entry")) - float(t.get("sl")))
        except Exception:
            rk = 0.0
        ev_m = _event_mult() if t.get("event_half") else 1.0   # v35.9: 카드처럼 이벤트 위험 ½ 반영
        rp_ = risk_at(str(t.get("created") or ""), risk_pct)   # v35.13: 들어갈 때의 위험 %로 (설정을 바꿔도 보유 수량 표시는 그대로)
        q = (balance * rp_ / 100 * float(t.get("risk_mult") or 1.0) * ev_m / rk / m) if rk > 0 and balance else None
        qh = None if q is None else q * PYRAMID_SIZE
        pyr_ok = _pyr_family(t)   # v35.9: 불타기는 박스 돌파·되돌림·눌림목만(카드 규칙과 같게)
        row = {"코인": f"{coin} {'롱' if long_ else '숏'}", "수량": _qfmt(q), "_long": long_, "_rn": None, "_closed": False}
        s = t.get("status")
        if s in ("종료", "미체결"):
            ca = track_closed_at(t)
            ck = (ca + pd.Timedelta(hours=9)).strftime("%m-%d %H시") if ca is not None else "-"
            row["_ck"] = ca.timestamp() if ca is not None else 0.0
            R = None; why = t.get("reason", ""); ex = "-"; u = False
            if s == "미체결":
                act, lng = "❌ 미체결 → 주문 취소", "❌ 미체결 → 걸어 둔 지정가 주문 취소"
            else:
                R = float(t.get("R") or 0.0); ex = p(track_exit_price(t))
                fr_ = t.get("frac")
                if fr_ is None:
                    try:
                        from crypto_market_regime import PARTIAL_TP_FRACTION as fr_
                    except Exception:
                        fr_ = 0.5
                fr_ = float(fr_)
                if 0 < fr_ < 1 and why in ("추적손절", "기간만료") and t.get("pyr_hit"):
                    ex = "평균 " + ex      # v35.9: 목표1에서 일부 익절한 뒤 나머지가 나간 경우만 두 가격의 평균
                if why in ("손절", "체결봉 손절"):
                    act, lng = "🛑 손절 → 주문 정리", f"🛑 손절됨({ex}) → 남은 주문 취소"
                elif why == "추적손절":
                    act, lng = (("✅ 익절 → 주문 정리", f"✅ 추적 익절({ex}) → 남은 주문 취소") if R > 0
                                else ("🛑 추적 손절 → 주문 정리", f"🛑 추적 손절({ex}) → 남은 주문 취소"))
                elif why == "기간만료":
                    act, lng, u = "⏰ 기한 → 시장가 정리", "⏰ 보유 기한 끝 → 아직 들고 있으면 지금 시장가로 정리", True
                elif why == "목표1":
                    act, lng = "✅ 익절 → 주문 정리", f"✅ 목표1 익절({ex}) → 남은 주문 취소"
                else:
                    act, lng = "종료 → 주문 정리", f"종료({why}) → 남은 주문 취소"
                if t.get("pyr_hit") and pyr_ok:
                    act += "(불타기분 포함)"; lng += " · 불타기분도 함께"
            row.update({"👉 할 일": act, "_act": lng, "손익": "-" if R is None else f"{R:+.2f}R", "진입가": p(t.get("entry")),
                        "🛑 손절가": f"청산 {ex}", "🎯 목표1": "✅ 도달" if t.get("pyr_hit") else "-",
                        "➕ 불타기": "함께 정리" if t.get("pyr_hit") and pyr_ok else "-", "⏱ 기한·청산": f"청산 {ck}",
                        "_rn": R, "_closed": True})
            rows.append(row); need.append(True); urg.append(u)
            continue
        if s == "대기":
            if t.get("market"):   # v35.9: 시장가 추천은 아직 계산 전일 뿐 — 지정가 대기가 아님
                a_, l_ = "🆕 시장가 진입 대상", f"🆕 시장가 진입 대상 · 손절 {p(t.get('sl'))} · 목표1 {p(t.get('tp1'))} (다음 갱신 때 보유로 계산)"
            else:
                try:
                    cx = (pd.Timestamp(t["signal_ts"]) + _bar_td() * 16 + pd.Timedelta(hours=9)).strftime("%m-%d %H시")
                except Exception:
                    cx = "-"
                a_, l_ = "⏳ 지정가 대기", f"⏳ 지정가 {p(t.get('entry'))} 대기 · 체결되면 손절 {p(t.get('sl'))} · {cx}까지 안 닿으면 취소"
            row.update({"👉 할 일": a_, "_act": l_, "손익": "-",
                        "진입가": p(t.get("entry")), "🛑 손절가": p(t.get("sl")), "🎯 목표1": p(t.get("tp1")),
                        "➕ 불타기": "-", "⏱ 기한·청산": "-"})
            rows.append(row); need.append(False); urg.append(False)
            continue
        lv = t.get("live") or {}
        if not lv:
            row.update({"👉 할 일": "계산 전", "_act": "계산 전 — 잠시 뒤 확인", "손익": "-", "진입가": p(t.get("entry")), "🛑 손절가": p(t.get("sl")),
                        "🎯 목표1": p(t.get("tp1")), "➕ 불타기": "-", "⏱ 기한·청산": "-"})
            rows.append(row); need.append(False); urg.append(False)
            continue
        ent, last_c = float(lv["entry"]), float(lv["last_close"])
        px = live.get(t["symbol"])
        now_p = float(px) if px else last_c
        stage = int(lv.get("stage", 0))
        risk = float(lv.get("risk") or abs(ent - float(lv["sl"])))
        rn = sg * (now_p - ent) / risk if risk else None
        tp1 = float(lv["tp1"]) if lv.get("tp1") is not None else None
        no_tp = tp1 is not None and tp1 <= 0
        stop_now = float(lv["sl"] if stage == 0 else (lv.get("stop_now") or lv["sl"]))
        stop_next = float(lv["sl"] if stage == 0 else (lv.get("stop_next") or stop_now))
        tr_, at_ = float(lv.get("trail") or 0.5), float(lv.get("atr") or 0.0)
        add_stop = None   # 목표1 도달 때 손절(엔진 _live_state와 같음): 롱 max(진입가, 목표1 − 추적×ATR) · 숏 min(…)
        if tp1 is not None and not no_tp:
            add_stop = max(ent, tp1 - tr_ * at_) if long_ else min(ent, tp1 + tr_ * at_)
        pyr = lv.get("pyramid") or {}
        left = max(0, int(lv.get("hmax", 0)) - int(lv.get("held", 0)))
        try:
            end_kst = pd.Timestamp(lv["last_ts"]) + _bar_td() * (left + 1) + pd.Timedelta(hours=9)
        except Exception:
            end_kst = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9 + 4 * left)
        # v35.9: 지금 진행 중인 봉에 적용되는 손절은 stop_next(엔진과 같음). 예전엔 직전 봉 손절(stop_now)과 비교해,
        # 가격이 두 선 사이에 있으면 '손절 옮기기'(현재가보다 위의 손절)만 안내하고 급한 표시가 없었음
        hit_stop = bool(px) and (now_p - stop_next) * sg <= 0
        hit_tp = bool(px) and stage == 0 and not no_tp and tp1 is not None and (now_p - tp1) * sg >= 0
        qs = _qfmt(qh)
        u = False
        if hit_stop and stage >= 1:
            act, lng, u = "🛑 추적 손절선 넘음", f"🛑 추적 손절선 {p(stop_next)} 넘음(실시간) → 지금 시장가 정리", True
        elif hit_stop:
            act, lng, u = "🛑 손절선 넘음", f"🛑 손절선 {p(stop_next)} 넘음(실시간) → 거래소 손절 체결 확인", True
        elif left <= 1:
            act, lng, u = "⏰ 이번 봉 정리", "⏰ 이번 봉 마감에 시장가 정리(보유 기한)", True
        elif hit_tp and pyr_ok:
            act, lng, u = ("🔔 목표1 도달", f"🔔 목표1 도달 → 불타기 역지정가 체결 확인(안 걸었으면 지금 {qs}개) · "
                                        f"손절은 본전 {p(ent)}로, 이 봉 마감 뒤 표의 추적 손절로", True)
        elif hit_tp:
            act, lng, u = "🔔 목표1 도달", f"🔔 목표1 도달 → 손절을 본전 {p(ent)}로, 이 봉 마감 뒤 표의 추적 손절로", True
        elif pyr.get("now") and pyr_ok:
            act, lng = "➕ 불타기 확인", f"➕ 목표1 방금 도달 → 불타기 {qs}개 체결 확인(안 걸었으면 목표1 근처일 때만) · 전체 손절 {p(stop_next)}"
        elif stage >= 1 and abs(stop_next - stop_now) > 1e-12 * max(1.0, abs(stop_now)):
            act, lng = "🛑 손절 옮기기", f"🛑 손절 {p(stop_now)} → {p(stop_next)}로 옮기기"
        elif left <= 6:
            act, lng = "⏰ 기한 임박", f"⏰ 기한 임박 — {end_kst:%m-%d %H}시에 정리"
        elif tp1 and not no_tp and stage == 0 and abs(tp1 - now_p) / now_p < 0.01:
            act, lng = "🎯 목표1 임박", (f"🎯 목표1 임박 — 불타기 역지정가 {qs}개 확인" if pyr_ok else "🎯 목표1 임박 — 손절 주문 유지")
        else:
            act, lng = "그대로", "그대로 — 손절 주문만 유지"
        if no_tp:
            tp_s, py_s = "도달 불가", "-"
        elif stage > 0:
            fk = ""
            if pyr.get("first_ts"):
                fk = " " + (pd.Timestamp(pyr["first_ts"]) + _bar_td() + pd.Timedelta(hours=9)).strftime("%m-%d %H시")
            tp_s = "✅ 도달" + fk
            py_s = ("-" if not pyr_ok else (f"🔔 +{qs}개 체결 확인 → 손절 {p(stop_next)}" if pyr.get("now")
                                           else "도달함(놓쳤으면 건너뛰기)"))
        else:
            tp_s = f"{p(tp1)} ({(tp1 - now_p) / now_p * 100:+.1f}%)"
            py_s = ("-" if not pyr_ok else
                    (f"🔔 지금 +{qs}개(내 진입 수량 ½) · 손절 본전" if hit_tp else f"목표1에 +{qs}개(내 진입 수량 ½) · 손절 본전 → 추적"))
        row.update({"👉 할 일": act, "_act": lng,
                    "손익": (f"{rn:+.2f}R ({sg * (now_p - ent) / ent * 100:+.1f}%)" if rn is not None else "-"),
                    "진입가": p(ent),
                    "🛑 손절가": p(stop_next) + (" 추적" if stage >= 1 else "") + f" ({(stop_next - now_p) / now_p * 100:+.1f}%)",
                    "🎯 목표1": tp_s, "➕ 불타기": py_s,
                    "⏱ 기한·청산": f"{end_kst:%m-%d %H}시", "_left": f"{left * _bar_h() / 24:.1f}일 남음", "_rn": rn})
        rows.append(row); need.append(act != "그대로"); urg.append(u)
    # v35.9: 급한 일 → 보유 중 할 일 → 최근 정리 → 그대로 (예전엔 정리된 기록이 할 일보다 위에 있었음)
    rank = [0 if urg[i] else (2 if rows[i].get("_closed") else (1 if need[i] else 3)) for i in range(len(rows))]
    order = sorted(range(len(rows)), key=lambda i: (rank[i], -rows[i].get("_ck", 0.0), i))   # 청산은 최근 것 먼저
    cols = ["👉 할 일", "코인", "손익", "진입가", "🛑 손절가", "🎯 목표1", "수량", "⏱ 기한·청산",
            "_long", "_rn", "_closed", "_act", "_left"]
    df = pd.DataFrame([rows[i] for i in order]).reindex(columns=cols)
    return df, [need[i] for i in order], [urg[i] for i in order]


def manage_table_html(df: "pd.DataFrame", need: list, urgent: list) -> str:
    """v35.4 PC용 관리표(HTML): 칸 안에서 줄바꿈해 가로 스크롤 없이 한눈에. 괄호 안 거리(%)는 작은 글씨 둘째 줄."""
    import re as _re
    e = html.escape
    cols = ["👉 할 일", "코인", "손익", "진입가", "🛑 손절가", "🎯 목표1", "수량", "⏱ 기한·청산"]
    def two(v):   # '9.3855 (+8.2%)' → 값 + 작은 둘째 줄
        v = "" if v is None or (isinstance(v, float) and v != v) else str(v)
        m_ = _re.match(r"^(.*?) \(([^()]*)\)$", v)
        return f"{e(m_.group(1))}<span class='sub'>{e(m_.group(2))}</span>" if m_ else e(v)
    head = "".join(f"<th>{e(c)}</th>" for c in cols)
    body = []
    for i, r in df.reset_index(drop=True).iterrows():
        rn = r.get("_rn"); ok = rn is not None and rn == rn
        pl = "pos" if (ok and rn > 0) else ("neg" if (ok and rn < 0) else "")
        a_cls = "urg" if urgent[i] else ("need" if need[i] else "")
        tds = [f"<td class='a {a_cls}'>{e(str(r['👉 할 일']))}</td>", f"<td><b>{e(str(r['코인']))}</b></td>",
               f"<td class='{pl}'>{two(r.get('손익'))}</td>", f"<td>{e(str(r.get('진입가', '-')))}</td>",
               f"<td class='sl'>{two(r.get('🛑 손절가'))}</td>", f"<td class='tp'>{two(r.get('🎯 목표1'))}</td>",
               f"<td>{e(str(r.get('수량', '-')))}</td>",
               f"<td>{e(str(r.get('⏱ 기한·청산', '-')))}" + (f"<span class='sub'>{e(r['_left'])}</span>" if isinstance(r.get('_left'), str) else "") + "</td>"]
        body.append(f"<tr class='{'closed' if r.get('_closed') else ''}'>{''.join(tds)}</tr>")
    return f"<div class='mtw'><table class='mtab'><thead><tr>{head}</tr></thead><tbody>{''.join(body)}</tbody></table></div>"


def manage_cards_html(df: "pd.DataFrame", need: list, urgent: list) -> str:
    """v35.4 휴대폰 카드: 할 일 → 진입가·손절가 · 목표1·불타기 · 수량·기한."""
    e = html.escape; out = []
    for i, r in df.reset_index(drop=True).iterrows():
        side = "long" if r.get("_long") else "short"
        closed = bool(r.get("_closed"))
        rn = r.get("_rn"); ok = rn is not None and rn == rn
        pl = "pos" if (ok and rn > 0) else ("neg" if (ok and rn < 0) else "")
        cell = lambda k, v, c="": f'<div><span class="k">{e(k)}</span><span class="v {c}">{e(str(v))}</span></div>'
        cls = "urg" if urgent[i] else ("need" if need[i] else "")
        act = r.get("_act") if isinstance(r.get("_act"), str) else r["👉 할 일"]
        left = r.get("_left") if isinstance(r.get("_left"), str) else ""
        items = [("진입가", r.get("진입가", "-"), ""), ("🛑 손절가", r.get("🛑 손절가", "-"), "sl"),
                 ("🎯 목표1", r.get("🎯 목표1", "-"), "tp"),
                 ("수량(설정 기준)", r.get("수량", "-"), ""), ("⏱ 기한·청산", f'{r.get("⏱ 기한·청산", "-")}' + (f" ({left})" if left else ""), "")]
        grid = "".join(cell(k, v, c) for k, v, c in items if not (closed and str(v) in ("-", "nan")))
        out.append(f'<div class="hc {side}{" closed" if closed else ""}"><div class="hc-h"><b>{e(str(r["코인"]))}</b>'
                   f'<span class="hpl {pl}">{e(str(r.get("손익", "")))}</span></div>'
                   f'<div class="hact {cls}">👉 {e(str(act))}</div><div class="hg">{grid}</div></div>')
    return "".join(out)


def macro_strip_html(res: dict, regime=None, event_txt: str = "") -> str:
    """v35.4 거시 한눈에: 추천 규칙(롱/숏 막힘) · 일봉 흐름 · BTC 보유 판단 · 출렁임 ½ · 이벤트."""
    e = html.escape
    mf = res.get("macro_filter") or {}
    sc = mf.get("score")
    bs = mf.get("blocked_side")
    if sc is None:
        rule, col = "롱·숏 모두 추천 (흐름 점수 계산 전)", "#6b7280"
    elif bs == "롱":
        rule, col = "지금은 숏만 추천 · 롱 쉬는 중", "#dc2626"
    elif bs == "숏":
        rule, col = "지금은 롱만 추천 · 숏 쉬는 중", "#16a34a"
    elif abs(sc) >= 0.25:
        rule, col = "롱·숏 모두 추천 (거시 필터 꺼짐)", "#6b7280"
    else:
        rule, col = "롱·숏 모두 추천", "#d97706"
    chips = []
    f = getattr(regime, "flow", None) or {}
    if sc is not None:
        d7 = f.get("delta7")
        arrow = "" if d7 is None else (" ▲" if d7 > 0.1 else (" ▼" if d7 < -0.1 else ""))
        chips.append(("", f"일봉 흐름 {sc:+.3f}{arrow}" if 0.245 <= abs(sc) < 0.255 else f"일봉 흐름 {sc:+.2f}{arrow}"))
        if bs == "롱":
            chips.append(("", "롱 다시 추천: 흐름 −0.25 위로 오면"))
        elif bs == "숏":
            chips.append(("", "숏 다시 추천: 흐름 +0.25 아래로 오면"))
    hd = (res.get("direction") or {}).get("hold") or {}
    if hd:
        from crypto_market_regime import BTC_HOLD_MA
        chips.append(("", f"BTC 보유 ✅ ({BTC_HOLD_MA}일선 위 {hd['gap']:+.0%})" if hd.get("above")
                      else f"BTC 현금 대기 ({BTC_HOLD_MA}일선 {hd['ma']:,.0f} · {hd['gap']:+.0%})"))
    # v35.7: 온체인 바닥선 칩은 뺌 — 매매 판단을 바꾸지 않는 참고 정보라(강건성 재검토 탈락) '거시 자세히 보기' 탭에만 둠
    ch = res.get("market_chop") or {}
    if ch.get("on"):
        chips.append(("w", "출렁임 큼 → 위험 ½"))
    if event_txt:
        chips.append(("w", f"📅 {event_txt} → 위험 ½"))
    chips.append(("", "보유 방식: 스윙 · 물타기 안 함"))
    cr = res.get("crowd") or {}
    if cr:
        from crypto_market_regime import CROWD_HI
        z = cr["z"]
        t = (f"개미 롱 쏠림 {z:+.2f} → 롱 조심(참고)" if z > CROWD_HI else
             f"개미 숏 쏠림 {z:+.2f} → 숏 조심(참고)" if z < -CROWD_HI else f"개미 쏠림 없음 {z:+.2f}")
        chips.append(("", t + (" · Bitget 자료" if cr.get("src") != "Binance" else "")))
    chip_html = "".join(f'<span class="mc {c}">{e(x)}</span>' for c, x in chips)
    return (f'<div class="mstrip" style="border-left:5px solid {col}"><div class="mt" style="color:{col}">🧭 {e(rule)}</div>'
            f'{chip_html}</div>')


STYLE_NOTE = """**단타·스윙·장기·물타기 — 지금 무엇이 맞나 (rg 시험, 2026-12-24)**

같은 신호를 네 방식으로 들고 가 비교했어요. 거래당 평균 R이고, 1R은 처음 손절까지의 손실이에요.

| 방식 | 2022~23 | 2024~26 |
|---|---|---|
| 단타 (1.5R 익절, 최대 2일) | +0.05R | +0.03R |
| **스윙 (지금 규칙)** | **+0.48R** | **+0.48R** |
| 장기 (넓게 추적, 최대 30일) | +0.45R | +0.38R |
| 물타기 (−1R에서 2배, 같은 최대 손실) | +0.09R | +0.08R |

- **방식 바꾸기:** 추세 세기·출렁임·변동성에 따라 방식을 바꾸는 규칙 4가지는 모두 탈락했어요. 한 기간에서 배운 답이 다른 기간에서 뒤집혔어요.
- **물타기:** 이기는 횟수는 약 60%로 늘지만 버는 돈은 크게 줄어요. 손절이 멀어 이길 때 수익이 작아지기 때문이에요.
- **개미 쏠림:** 개미가 내 방향으로 몰렸을 때 성적이 낮았지만 우연을 배제하지 못해 참고로만 보여줘요. 위험은 바꾸지 않아요."""


# ---------------------------------------------------------------- v35.6 온체인 바닥선(실현가격) — v35.7 참고 정보로 낮춤
ONCHAIN_VERDICT = ("판정: 수익 개선 확인 안 됨 → 참고 정보. 바닥권 분할매수는 150일선 규칙보다 돈은 조금 더 벌었지만"
                   "(월별 시작 120개 중 80%, 중앙값 +6%) 최대 낙폭이 −63% vs −45%로 깊어 위험 대비로는 18%만 나았고, "
                   "4년 한 번에 넣기는 56%·차이 0%, ETH 2017년 시작은 절반으로 졌어요. 선물은 바닥권 거래가 전체의 2~8%뿐이고 "
                   "효과 방향이 시기마다 뒤집혀(2022년 숏 손실, 2019~20년 롱·숏 큰 이익) 규칙으로 못 써요.")
ONCHAIN_WHY = ("1~2년 수익은 잘 설명해요(바닥권 날 이후 1년 중앙값 +93%·99% 상승 vs 전체 날 +59%·67%). 다만 독립 사례는 4~5번뿐이고, "
               "이탈 뒤 보통 15~45% 더 빠지고 몇 달 바닥을 다져서, 150일선 규칙이 늦게 사도 거의 같은 가격에 다시 들어가요. "
               "며칠 들고 있는 선물 매매에는 시간 범위가 맞지 않아요.")


def onchain_html(oc: dict, zone_tracks: Optional[dict] = None) -> str:
    """v35.6 온체인 바닥선 탭(v35.7 참고 정보): 지금 위치 · 판정 · 단계 가격 · 과거 바닥권 · 선물 참고."""
    from crypto_market_regime import ONCHAIN_HISTORY
    e = html.escape
    if not oc:
        return '<div class="mstrip">온체인 자료(CoinMetrics)를 이번엔 못 받았어요. 다음 갱신 때 다시 시도해요.</div>'
    col = "#d97706" if oc.get("zone") else "#6b7280"
    head = (f"BTC 실현가격 {oc['rp']:,.0f} ({e(oc['rp_day'])}) · 지금 {oc['price']:,.0f} → {oc['mv'] - 1:+.1%} (MVRV {oc['mv']:.2f})")
    sub = (f"온체인 바닥권 {e(oc['start'])}부터 {oc['days']}일째" if oc.get("zone") else "바닥권 아님 (가격이 실현가격 위)")
    h = [f'<div class="mstrip" style="border-left:5px solid {col}"><div class="mt" style="color:{col}">⛏ {e(head)}</div>'
         f'<span class="mc">{e(sub)}</span></div>',
         '<p style="font-size:0.86rem;color:#6b7280;margin:6px 0">실현가격 = 모든 BTC를 마지막으로 옮겨진 가격으로 매긴 평균 매입 단가(온체인 바닥선). '
         '유튜브의 CVDD(12-04 기사 50,753)와 지금은 2% 차이라 같은 바닥선으로 봐요 — CVDD는 무료 자료가 없어 실현가격을 써요.</p>']
    h.append(f'<p style="font-size:0.86rem;margin:6px 0;padding:6px 8px;background:rgba(107,114,128,0.10);border-radius:6px">'
             f'🧪 {e(ONCHAIN_VERDICT)}</p><p style="font-size:0.84rem;color:#6b7280;margin:4px 0">{e(ONCHAIN_WHY)}</p>')
    rows = [(f"MVRV {x['lv']:.1f}", f"{x['price']:,.0f}", "닿음(일봉 종가)" if x["hit"] else "아직") for x in oc.get("levels", [])]
    s150 = oc.get("sma150")
    if s150:
        rows.append(("150일선", f"{s150:,.0f}", "위로 마감하면 추세 회복 신호(150일선 규칙)"))
    tb = "".join(f"<tr><td>{e(a)}</td><td>{e(b)}</td><td>{e(c)}</td></tr>" for a, b, c in rows)
    h.append('<div style="font-weight:700;margin:10px 0 4px">📏 바닥권 단계 가격 (참고 — 실현가격 × 단계, 매일 조금씩 바뀜)</div>'
             f'<table class="mtab"><tr><th>단계</th><th>가격</th><th>상태</th></tr>{tb}</table>')
    hr = "".join(f"<tr><td>{a}</td><td>{n}일</td><td>{p:,.0f}</td><td>{dd:+.0%}</td><td>{bd}일</td><td>{m:.2f}</td><td>{y:+.0%}</td></tr>"
                 for a, n, p, dd, bd, m, y in ONCHAIN_HISTORY)
    h.append('<div style="font-weight:700;margin:10px 0 4px">📜 과거 바닥권(가격 &lt; 실현가격)</div>'
             '<table class="mtab"><tr><th>시작</th><th>아래 일수</th><th>이탈 종가</th><th>이탈 뒤 더 빠짐</th><th>바닥까지</th><th>최저 MVRV</th><th>1년 뒤</th></tr>'
             f'{hr}</table><p style="font-size:0.82rem;color:#6b7280;margin:4px 0">이탈한 뒤에도 보통 더 빠졌어요(2022년 6월 −15%·5일, 11월 −25%·82일, '
             '2018년 −34%·26일). 1년 뒤는 9번 중 7번 플러스 — 마이너스 2번은 진짜 바닥 전 2014년 10월의 짧은 이탈이었어요.</p>')
    zt = ""
    if zone_tracks:
        def f_(d):
            return (f"{d['n']}건 · 끝남 {d['closed']}건" + (f" 평균 {d['avgR']:+.2f}R" if d["avgR"] is not None else "") + f" · 보유 {d['open']}건")
        zt = f"<br>실전 기록(바닥권에서 나온 추천): 숏 {f_(zone_tracks['short'])} / 롱 {f_(zone_tracks['long'])}"
    h.append('<p style="font-size:0.84rem;margin:8px 0">📉 선물 추천 규칙은 그대로예요(바닥권 롱 풀기·숏 막기 모두 사전 기준 탈락). '
             f'새 실전 기록에 그때 MVRV를 남겨 계속 확인해요.{zt}</p>')
    return "".join(h)


# ---------------------------------------------------------------- v29.6 보유 중 포지션 관리
HOLD_EVIDENCE = ("5년 검증(Bitget 선물, 같은 매매법): **규칙대로 들고 있기가 가장 나았어요.** "
                 "물타기는 롱·숏 각각 72가지(자리 0.33·0.5·0.75R × 크기 × 손절 × 청산 × 위험)를 3개 거래소 5년으로 시험해도 "
                 "Bitget 두 기간을 모두 나아지게 한 방식이 하나도 없었어요. 0.5R 넘게 밀린 거래는 롱 약 80%·숏 약 75%가 결국 손절로 끝났고, "
                 "추가 물량은 수익보다 낙폭을 더 키워요. 손절을 넓히고 물타면 더 나빴어요. "
                 "불리할 때 일찍 정리하는 것도 기간마다 엇갈려 이득이 없었어요. "
                 "목표1에서 더 사는 불타기도 지금 청산 규칙에서는 손해라 v35.11부터 권하지 않아요(목표1 뒤 평균 −0.28R).")


def held_position_card(t: dict) -> tuple:
    """실전 추적 '보유' 기록 하나 → (제목, 할 일 줄 목록). 가격은 선물 표기(1000PEPE 등은 ×배수)."""
    lv = t.get("live") or {}
    m = float(t.get("mult") or 1)
    p = lambda x: fmt_price(None if x is None else float(x) * m)
    long_ = t.get("direction") == "long"
    coin = t["symbol"].split("/")[0] if m == 1 else f"{int(m)}{t['symbol'].split('/')[0]}"
    sig_kst = (pd.Timestamp(t["signal_ts"]) + _bar_td() + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M")
    title = f"{coin} {'롱' if long_ else '숏'} · {t.get('family', '')} · 신호 {sig_kst} 마감"
    if not lv:
        return title, ["상태 계산 전이에요. 잠시 뒤 다시 확인돼요."]
    rn = lv.get("R_now")
    lines = [f"진입 {p(lv['entry'])} → 마지막 4시간봉 종가 {p(lv['last_close'])}"
             + (f" (**{rn:+.2f}R**)" if rn is not None else "") + f" · 보유 {lv['held']}/{lv['hmax']}봉"]
    no_tp = lv.get("tp1") is not None and float(lv["tp1"]) <= 0     # v34: 목표1이 0 아래(손절폭이 아주 큰 숏) → 도달 불가
    if lv["stage"] == 0 and no_tp:
        lines.append(f"🛑 손절 {p(lv['sl'])} 그대로. 목표1이 0 아래라 도달할 수 없어요 — 손절이나 보유 기한({lv['hmax']}봉)으로만 정리")
    elif lv["stage"] == 0:
        lines.append(f"🛑 손절 {p(lv['sl'])} 그대로. 목표1 {p(lv['tp1'])}에 닿으면 손절을 **진입가 {p(lv['entry'])}**로 올리기 "
                     "(트레일링 주문을 걸어 뒀다면 자동)")
    else:
        lines.append(f"🛑 목표1 도달 → 손절은 본전 이상. 다음 봉 손절선 **{p(lv['stop_next'])}** "
                     f"({'최고가 −' if long_ else '최저가 +'} {lv['trail']:g} ATR, 봉마다 유리한 쪽으로만 옮김). 트레일링 주문이 있으면 그대로 두기")
    pyr = lv.get("pyramid") or {}
    sz_ = pyr.get("size", 0.5)
    if no_tp or not _pyr_family(t):   # v35.9: 불타기는 박스 돌파·되돌림·눌림목만
        pass
    elif pyr.get("first_idx") is None:
        lines.append(f"➕ 불타기: 목표1 {p(pyr.get('level'))}에 닿으면 처음 수량의 {sz_:g}배 추가 — 목표1 가격에 "
                     f"{'매수' if long_ else '매도'} 역지정가 주문을 걸어 두면 자동. 추가분도 같은 추적 손절로 함께 정리")
    elif pyr.get("now"):
        lines.append(f"➕ 불타기: ✅ 방금 마감한 봉에서 목표1에 닿음 — 주문이 체결됐으면 추가분 손절도 **{p(pyr.get('add_stop'))}**부터 "
                     f"같은 추적 손절로 함께. 주문을 안 걸어 뒀다면 지금 가격이 목표1 근처일 때만 {sz_:g}배 추가, 멀어졌으면 건너뛰기")
    else:
        fk = (pd.Timestamp(pyr["first_ts"]) + _bar_td() + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M")
        lines.append(f"➕ 불타기: {fk} 마감 봉에서 목표1에 이미 닿음 — 추가했으면 추가분도 다음 봉 손절선 {p(lv['stop_next'])}로 함께, "
                     "놓쳤으면 건너뛰기(늦게 추가하면 검증 밖)")
    if rn is not None and rn <= -0.3:
        lines.append(f"🚫 물타기·손절 {'내리기' if long_ else '올리기'}: 하지 않기 — 이만큼 밀린 {'롱' if long_ else '숏'}은 "
                     f"5년 검증에서 대부분 손절로 끝났어요(0.5R 넘게 밀리면 약 {80 if long_ else 75}%). 물타기 72가지 중 나아진 방식이 없었어요")
    else:
        lines.append(f"🚫 물타기·손절 {'내리기' if long_ else '올리기'}: 하지 않기")
    left = max(0, lv["hmax"] - lv["held"])
    lines.append(f"⏱ 남은 시간 {left}봉(약 {left * _bar_h() / 24:.1f}일) — 그때까지 안 끝나면 그 봉 종가에 정리")
    return title, lines
