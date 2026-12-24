"""
app.py — 코인 추천 웹 화면 (핸드폰 우선)
실행:  streamlit run app.py
배포:  README.md 참고 (Streamlit Community Cloud 또는 본인 PC/서버)

동작 방식
- 전체 스캔(무거움)은 신호 봉이 마감될 때만 자동 실행 (4시간봉 기준 한국시간 01·05·09·13·17·21시 직후)
- 그 사이에는 추천 코인의 현재가만 몇 초 만에 받아서 상태(진입가 근처/추격/무효/놓침)를 자동 갱신
- v32.8: 전체 스캔은 서버 쪽 별도 작업으로 실행 → 폰 화면을 끄거나 다른 앱으로 가도 분석이 끊기지 않고 끝까지 진행
⚠️ 참고용 화면입니다. 자동 주문 기능은 없습니다.
"""
import math
import contextlib
import dataclasses
import io
import threading
import time
import traceback

import pandas as pd
import streamlit as st

import app_logic as L
import crypto_market_regime as cmr

# 앱을 켜둔 채 엔진 파일만 바뀌면 예전 엔진이 메모리에 남음 → 디스크 버전이 다르면 자동으로 다시 불러옴
_reloaded = False
try:
    import importlib
    import re as _re0
    _m0 = _re0.search(r'APP_VERSION = "([^"]+)"', open(cmr.__file__, encoding="utf-8").read())
    if _m0 and getattr(cmr, "APP_VERSION", None) != _m0.group(1):
        cmr = importlib.reload(cmr)
        L = importlib.reload(L)
        _reloaded = True
except Exception:
    pass

st.set_page_config(page_title="▲", page_icon="▲", layout="centered",
                   initial_sidebar_state="collapsed")
st.markdown(f"<style>{L.CSS}</style>", unsafe_allow_html=True)


@st.cache_resource
def get_store() -> dict:
    """모든 접속(폰/PC)이 분석 결과를 공유 → 접속할 때마다 새로 스캔하지 않음."""
    return {"lock": threading.Lock(), "result": None, "log": "", "error": None, "scan_cfg": None,
            "live_at": None, "live_log": "", "bt": None, "bt_error": None}


store = get_store()
if _reloaded:  # 예전 엔진으로 만든 결과는 버리고 새 엔진으로 다시 분석
    for _k in ("result", "port", "port_key", "mval", "hvol", "export", "sim"):   # 연구실 결과는 데이터라 유지
        store[_k] = None
    store["lab_cfg_loaded"], store["force_rescan"] = False, True
for _k, _v in {"lab": None, "lab_error": None, "lab_cfg": None, "lab_cfg_loaded": False,
               "force_rescan": False, "hvol": None, "hvol_error": None, "port": None, "port_key": None,
               "port_error": None, "sim": None, "mval": None, "mval_error": None,
               "export": None, "export_name": None, "export_error": None}.items():
    store.setdefault(_k, _v)  # 앱이 켜진 채 코드만 바뀐 경우에도 새 항목이 생기도록


def kst(ts) -> str:
    return (pd.Timestamp(ts) + pd.Timedelta(hours=9)).strftime("%H:%M")


# v35.9: Streamlit 새 버전은 use_container_width를 없애는 중(경고 → 제거 예정) — 설치된 버전에 맞는 인자를 씀
try:
    _WIDE = {"width": "stretch"} if tuple(int(x) for x in st.__version__.split(".")[:2]) >= (1, 50) else {"use_container_width": True}
except Exception:
    _WIDE = {"use_container_width": True}
APP_VERSION = "2026-12-24 v35.13"    # 엔진(crypto_market_regime.APP_VERSION)과 항상 같은 값으로 올릴 것
st.title("▲")
_engine_ver = getattr(cmr, "APP_VERSION", None)
st.caption(f"Bitget 선물용 · 스윙 신호 · 참고용(자동 주문 아님) · 버전 {APP_VERSION}")
if _engine_ver != APP_VERSION:
    import os
    import re as _re
    _path = getattr(cmr, "__file__", "?")
    try:
        _disk = _re.search(r'APP_VERSION = "([^"]+)"', open(_path, encoding="utf-8").read())
        _disk_ver = _disk.group(1) if _disk else "버전 표시 없음"
    except Exception:
        _disk_ver = "읽기 실패"
    if _disk_ver == APP_VERSION:
        st.error(f"⚠️ 엔진 파일은 새 버전({_disk_ver})으로 바뀌었는데, 실행 중인 앱이 예전 엔진({_engine_ver or '이전 버전'})을 "
                 "메모리에 그대로 들고 있어요. 앱을 완전히 종료한 뒤 다시 실행해 주세요.")
        st.markdown("- 내 PC에서 실행 중이면: 실행 창(검은 창)에서 **Ctrl + C**로 끄고 `streamlit run app.py`로 다시 실행\n"
                    "- Streamlit Cloud면: 오른쪽 아래 **Manage app → Reboot app**")
    elif _disk_ver > APP_VERSION:
        st.error(f"⚠️ 엔진 파일({_disk_ver})이 화면 파일 app.py({APP_VERSION})보다 새 버전이에요. "
                 "app.py와 app_logic.py도 같은 버전으로 교체해 주세요.")
    else:
        st.error(f"⚠️ 화면 파일 app.py({APP_VERSION})가 엔진 파일({_disk_ver})보다 새 버전이에요. "
                 "crypto_market_regime.py를 새 파일로 교체해 주세요.")
    st.code(f"화면(app.py) 버전: {APP_VERSION}\n엔진 파일(디스크) 버전: {_disk_ver}\n"
            f"실행 중인 엔진(메모리) 버전: {_engine_ver or '이전 버전'}\n엔진 파일 위치: {_path}\n"
            f"엔진 파일 크기: {os.path.getsize(_path) if os.path.exists(_path) else 0:,} 바이트", language=None)
    st.stop()

# 클라우드 영구 저장(GitHub Gist): Secrets에 GITHUB_TOKEN·GIST_ID가 있으면 시작할 때 불러오고, 바뀌면 저장
try:
    _gh_tok, _gh_gist = st.secrets.get("GITHUB_TOKEN", ""), st.secrets.get("GIST_ID", "")
except Exception:
    _gh_tok, _gh_gist = "", ""
cmr.configure_cloud_store(_gh_tok, _gh_gist)
if cmr.CLOUD["enabled"] and cmr.CLOUD["restored"] is None and time.time() - cmr.CLOUD.get("restore_fail_at", 0.0) > 300:
    with store["lock"]:
        store["cloud_msg"] = cmr.cloud_restore()
        store["lab_cfg_loaded"] = False   # 내려받은 연구실 설정을 다시 읽도록
else:
    cmr.cloud_sync()

# 전략 연구실에서 적용한 설정 불러오기 (저장 파일 → 한 번만), 매 실행마다 엔진에 반영
if not store["lab_cfg_loaded"]:
    store["lab_cfg"] = cmr.load_lab_config()
    store["lab_cfg_loaded"] = True
if store["lab_cfg"]:
    cmr.apply_lab_config(store["lab_cfg"], save=False)
if "pending_fams" in st.session_state:  # 연구실 설정 적용 직후 신호 유형 선택을 맞춤
    st.session_state["fams"] = st.session_state.pop("pending_fams")
if "pending_tsm" in st.session_state:
    st.session_state["tsm_on"] = st.session_state.pop("pending_tsm")

# ---------------------------------------------------------------- 설정
if cmr.migrate_risk_default():               # v35.13: 저장된 예전 기본 1% → 0.5% (한 번만)
    st.session_state["risk_pct"] = cmr.DEFAULT_RISK_PCT
    st.session_state["risk_moved"] = True
_saved = cmr.load_app_settings()             # v35.11: 잔고·위험 %를 파일(+Gist)에 저장 — 예전엔 새로 접속할 때마다 300 USDT로 돌아갔음
for _k, _d in (("balance", 300.0), ("risk_pct", cmr.DEFAULT_RISK_PCT), ("max_total", 12.0), ("max_n", 12)):
    if _k not in st.session_state:
        st.session_state[_k] = _saved.get(_k, _d)


def _save_settings() -> None:
    cmr.save_app_settings({k: st.session_state[k] for k in ("balance", "risk_pct", "max_total", "max_n")})


if "balance" not in _saved:
    st.warning(f"⚠️ 계좌 잔고가 아직 저장되지 않아 **{st.session_state['balance']:,.0f} USDT**로 수량을 계산해요. "
               "실제 잔고와 다르면 위험도 그만큼 달라져요. '⚙️ 설정'에서 실제 잔고를 넣어 주세요(한 번 넣으면 저장돼요).")
if st.session_state.get("risk_moved"):
    st.info("거래당 위험을 1%에서 **0.5%로** 낮췄어요. 새 추천부터 수량이 절반이 되고, 이미 들고 있는 포지션의 수량 표시는 그대로예요. "
            "'⚙️ 설정'에서 바꿀 수 있어요.")
with st.expander("⚙️ 설정"):
    c1, c2 = st.columns(2)
    if "balance" not in _saved and st.button("지금 값이 실제 잔고예요 (저장)"):
        _save_settings()
        st.rerun()
    balance = c1.number_input("계좌 잔고 (USDT)", min_value=10.0, step=10.0, key="balance", on_change=_save_settings)
    risk_pct = c2.number_input("트레이드당 리스크 (%)", min_value=0.1, max_value=3.0, step=0.05, format="%.2f",
                               key="risk_pct", on_change=_save_settings, help="손절가에 닿았을 때 잃는 금액이 계좌의 몇 %인지")
    _rp, _ry = cmr.risk_outlook(risk_pct)
    st.markdown(f"거래당 위험 **{risk_pct:g}%** → 3년 안에 40% 넘는 낙폭을 겪을 확률 **약 {_rp:.0%}** · 연수익 중앙값 {_ry:+.0%}")
    st.caption("참고: 0.5% → 약 4%(오차 범위 1–26%) · 0.75% → 약 22% · 1% → 약 53%(32–87%). 상장폐지 코인까지 넣은 과거 계산(수동 시각)이고, "
               "규칙을 만든 코인이 섞여 있어 실제 수익은 더 낮을 수 있어요. 보유 중 평가손실은 빠져 있어 낙폭은 더 클 수 있어요.")
    c3, c4 = st.columns(2)
    max_total = c3.number_input("총 리스크 상한 (%)", min_value=1.0, max_value=20.0, step=0.5,
                                key="max_total", on_change=_save_settings,
                                help="동시에 들고 있는 모든 포지션이 한꺼번에 손절될 때 잃는 합계 상한")
    open_pos = c4.number_input("지금 보유 중인 포지션 수", min_value=0, max_value=30, value=0, step=1,
                               key="open_pos", help="프로그램은 거래소 계좌를 볼 수 없어서 직접 입력해야 정확해요")
    max_n = st.slider("같은 방향 동시 추천 최대 개수", 1, 15, key="max_n", on_change=_save_settings,
                      help="알트코인은 BTC와 같이 움직여서, 같은 방향을 많이 잡아도 분산이 잘 안 됩니다")
    c5, c6 = st.columns(2)
    top_n = c5.slider("스캔 코인 수 (Bitget 선물 거래대금 순위)", 10, 150, 100, key="top_n",
                      help="과거 검증의 '거래량 구간별' 결과에서 플러스가 확인된 구간까지만 늘리세요. "
                           "바꾼 뒤 '새로 분석'을 눌러야 반영")
    live_sec = c6.selectbox("가격 자동 갱신(초)", [15, 30, 60], index=1, key="live_sec")
    tf_choice = st.radio("신호 봉", ["4시간봉 (기본)", "1시간봉 (비교용)"], horizontal=True, key="tf_choice")
    bitget_only = st.checkbox("Bitget 선물 거래 가능한 코인만", value=True, key="bitget_only")
    _tsm_default = {} if "tsm_on" in st.session_state else {"value": bool((store["lab_cfg"] or {}).get("tsm"))}
    c7, c8 = st.columns(2)
    tsm_on = c7.checkbox("📈 추세 포트폴리오 표시", key="tsm_on",
                         help="매일 일봉 마감 후 추세가 살아있는 코인을 변동성 비중으로 보유(롱). 연구실에서 통과하면 자동으로 켜져요",
                         **_tsm_default)
    c8.caption("포트폴리오 대상: **메이저 + BTC** · v28 시장 관문: BTC가 100일선 위 **그리고** 대상 코인 절반 이상이 "
               "20일선 위일 때만 보유 (2.5년 검증: 최대 낙폭 −47% → −25%)")
    port_n = len(cmr.tsm_universe())
    port_mode = st.radio("포트폴리오 자금", ["신호 매매에 더해서 (권장 · 신호가 메인)", "계좌를 나눠서"], horizontal=True,
                         key="port_mode",
                         help="더해서: 신호 매매 수량은 계좌 전체 기준 그대로, 포트폴리오는 계좌의 아래 비율만큼 추가로 보유. "
                              "나눠서: 계좌를 둘로 나눠 신호 매매 수량이 줄어요. 신호와 합친 검증(2024.10~, 포트폴리오 20%): "
                              "더해서 → 신호 단독보다 연 수익↑·최대 낙폭 거의 같음(−41%→−42%) / 나눠서 → 수익↓·낙폭↓(−35%)") \
        if tsm_on else "신호 매매에 더해서"
    port_overlay = not str(port_mode).startswith("계좌")
    port_alloc = st.slider("추세 포트폴리오 금액 (계좌의 %)", 10, 100, 20, step=5, key="port_alloc",
                           help="포트폴리오에 쓰는 금액. 관문이 켜지면 이 금액의 최대 100%(또는 150%)만큼 코인을 보유해요. "
                                "신호 매매가 메인이면 20~30%를 권해요") if tsm_on else 0
    port_gross_lbl = st.radio("포트폴리오 비중 합계 상한", ["100% (기본)", "150% (적극)"], horizontal=True, key="port_gross",
                              help="관문이 켜졌을 때 코인들의 비중 합계 상한. 2.5년 검증: 100% → 연 +26%·낙폭 −25%, "
                                   "150% → 연 +40%·낙폭 −35%. 실전 기록 90일 전에는 100%를 권해요") if tsm_on else "100%"
    port_gross = 1.5 if str(port_gross_lbl).startswith("150") else 1.0
    _cl = cmr.CLOUD
    if _cl.get("config_error"):
        st.warning(f"☁️ 기록 저장 설정 확인 필요: {_cl['config_error']} (Streamlit Cloud → 앱 Settings → Secrets)")
    elif _cl["enabled"]:
        _when = f" · 마지막 저장 {kst(_cl['last_sync'])}" if _cl.get("last_sync") is not None else ""
        if _cl.get("last_error"):
            st.warning(f"☁️ 기록 저장(GitHub Gist) 오류: {_cl['last_error']}")
        else:
            st.caption(f"☁️ 기록 저장: GitHub Gist 연결됨{_when} — 재시작해도 실전 추적·연구실 설정이 유지돼요")
    else:
        st.caption("⚠️ 기록 저장 안 됨: Streamlit Cloud가 재시작되면 실전 추적·연구실 설정이 초기화돼요. "
                   "README의 'GitHub Gist 연결' 순서대로 설정하세요.")
    macro_f = st.checkbox("🧭 거시 흐름과 반대 방향 신호 제외 (2년 검증: 역방향 진입 평균 −0.43R)", value=True, key="macro_f")
    auto_def = st.checkbox("🛡 자동 방어 (실전 성과가 나빠진 신호 유형은 리스크 절반 → 계속 나쁘면 자동 중지)",
                           value=True, key="auto_def")
    _fam_default = {} if "fams" in st.session_state else {
        "default": ["돌파", "돌파 후 되돌림", "추세 눌림목", "빗각 지지", "아래꼬리 연속"]
    }
    fams = st.multiselect("추천할 신호 유형", ["돌파", "돌파 후 되돌림", "추세 눌림목", "빗각 지지", "아래꼬리 연속", "위치 다이버전스", "신고점 돌파", "추세", "박스 역매매"],
                          key="fams",
                          help="v29(5년·2021.10~2026.10, 2021-23 ↔ 2024-26 두 사이클 교차 검증)에서 살아남은 3가지 + 🧪 빗각 지지(v31)·아래꼬리 연속(v32) 시험 운용이 기본이에요. "
                               "박스 돌파: 15일(90봉) 박스·거래량 2배. 돌파 후 되돌림: 품질 박스 돌파 뒤 경계 재확인. "
                               "추세 눌림목: 상승 추세 속 눌림 롱·하락 추세 속 반등 숏(위험 ½ 고정 — 5년 검증에서 계좌 효율이 더 좋았음). "
                               "빗각 지지: 일봉 큰 파동 각도를 꼭짓점에 평행 복사한 선에 닿고 위에서 마감한 롱(200일선 위, 한국 09시) — "
                               "거래당 성과는 좋았지만 사전 기준을 다 넘지 못해 위험 ¼ 시험 운용. "
                               "아래꼬리 연속: 일봉 아래꼬리(0.5 일봉 ATR 이상, 위꼬리보다 김)가 2번째 연속으로 마감 + BTC 200일선 위 + 코인 EMA20 위면 09시 롱 — "
                               "5년 사전 기준을 모두 통과, 새 매매법이라 위험 ¼로 실전 30건 확인. "
                               "위치 다이버전스는 2021-23 사이클에서 마이너스라 기본에서 뺐어요. "
                               "신고점 돌파·추세·박스 역매매는 근거가 약해요.", **_fam_default)
    diag_bull = True   # v32.2: 🧪 빗각 지지 'BTC 대상승일 때만'은 항상 켬(사용자 결정 — 사이드바 체크박스 없앰)
    if store["lab_cfg"]:
        st.caption("🧪 연구실 적용 설정: " + cmr.lab_config_text(store["lab_cfg"]))
        if st.button("연구실 설정 초기화"):
            cmr.reset_lab_config()
            store["lab_cfg"], store["force_rescan"] = None, True
            st.rerun()

tf = "1h" if tf_choice.startswith("1") else "4h"
# 신호 매매가 메인: '더해서'면 신호 수량은 계좌 전체 기준 그대로, '나눠서'면 포트폴리오 금액을 뺀 나머지 기준
bal_sig = balance if port_overlay else balance * (1 - port_alloc / 100)
bal_port = balance * port_alloc / 100        # 추세 포트폴리오에 쓰는 금액
risk_cfg = cmr.RiskConfig(account_balance=bal_sig, risk_per_trade_pct=risk_pct, max_concurrent_setups=max_n,
                          max_total_risk_pct=max_total, open_positions=int(open_pos))
scan_cfg = (top_n, bitget_only, tf, tuple(sorted(fams)), cmr.lab_config_text(store["lab_cfg"] or {}), auto_def, macro_f, diag_bull)


# ---------------------------------------------------------------- 전략 연구실 화면
def render_lab() -> None:
    st.caption("근거 있는 소수의 후보만 미리 정해두고, 과거의 앞 2/3(개발 구간)에서 비교한 뒤 뒤 1/3(확인 구간)으로 "
               "한 번 더 확인해요. 모든 기준을 통과한 후보만 실전 추천에 적용할 수 있어요.")
    b1, b2 = st.columns(2)
    n_coins = b1.slider("검증할 코인 수", 9, 30, 30, step=3, key="lab_n",
                        help="거래량 1~30위·31~60위·61~100위에서 3분의 1씩 고르게 뽑아요")
    period = b2.selectbox("기간", ["1년", "2년"], index=1, key="lab_period")
    days = {"1년": 365, "2년": 730}[period]
    est = max(1, round(n_coins * (6 if tf == "4h" else 20) * days / 365 / 60))
    st.caption(f"{cmr.tf_label(tf)} 기준 · 예상 소요 약 {est}분 이상(데이터 받는 시간 포함) · 화면을 켜둔 채 기다려주세요")
    if st.button("▶ 연구실 실행", type="primary", **_WIDE):
        prog = st.progress(0.0, text="과거 데이터 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym}")

        with store["lock"]:
            cmr.BITGET_ONLY = bitget_only
            cmr.set_timeframe(tf)
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["lab"] = cmr.run_strategy_lab_and_save(n_coins, days, cb)
                store["lab_error"] = None
            except Exception:
                store["lab_error"] = traceback.format_exc() + "\n" + buf.getvalue()
            finally:  # 추천 화면이 쓰는 봉 모드로 되돌림
                r0 = store["result"]
                cmr.set_timeframe(r0.get("timeframe", "4h") if r0 else "4h")
        prog.empty()

    if store.get("lab_error"):
        st.error("연구실 실행 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["lab_error"], language=None)
    lab = store.get("lab")
    if not lab:
        st.info("아직 실행한 결과가 없어요. 코인 수와 기간을 고르고 '▶ 연구실 실행'을 눌러주세요.")
        return

    st.caption(f"{lab['exchange']} · {cmr.tf_label(lab['timeframe'])} · "
               f"{pd.Timestamp(lab['start']):%Y-%m-%d} ~ {pd.Timestamp(lab['end']):%Y-%m-%d} · "
               f"확인 구간 {pd.Timestamp(lab['split_ts']):%Y-%m-%d}~ · 코인 {len(lab['coins'])}개 · "
               f"시험 후보 {lab['k_tests']}개(우연 확률 기준 {lab['alpha']:.3f} 미만)")
    b = lab["baseline"]
    st.markdown(f"**기준 전략 (박스 돌파 · 봉 마감 직후 시장가)** — 개발 {b['dev_n']}건 {(b['dev_avg'] or 0):+.2f}R · "
                f"확인 {b['hold_n']}건 {(b['hold_avg'] or 0):+.2f}R · 거래량 구간 {b['tiers']}")
    if not lab["config"]["baseline_ok"]:
        st.warning("기준 전략이 개발·확인 구간 중 한쪽에서 마이너스예요. 실전 투입은 보류하고 모의로 지켜보는 걸 권해요.")
    rows = [{"판정": r["verdict"], "후보": r["name"], "종류": r["kind"], "개발 구간": r["dev"], "확인 구간": r["hold"],
             "거래량 구간": r["tiers"], "통과 시 적용": r["apply"],
             "미충족 기준": ", ".join(k for k, v in r["checks"].items() if not v) or "-"} for r in lab["rows"]]
    st.dataframe(pd.DataFrame(rows), hide_index=True, **_WIDE)
    st.caption("✅ 통과: 모든 기준 충족 → 정상 리스크 · 🧪 시험 운용: 개발·확인 구간 기준은 넘었지만 표본·우연 확률 등 "
               "일부 미달 → 리스크 ¼로 실전 투입, 실전 30건이 기준선 안이면 자동 승격 · 🟡 보류(표시): 참고만 · ❌ 탈락")

    if lab.get("per_coin_month"):
        st.caption(cmr.lab_frequency_text(lab, top_n) + " (과거 기준 예상치, 시장 상황에 따라 크게 달라져요)")
    st.caption("🛡 이 결과의 신호 유형별 성과가 자동 방어 기준선으로 저장됐어요. 실전 추적 성과가 이 기준 아래로 "
               "떨어지면 추천이 자동으로 감축·중지돼요.")
    cfg = lab["config"]
    if any(r["verdict"].startswith(("✅", "🧪")) for r in lab["rows"] if r.get("kind") != "v27 매매법"):
        st.markdown("**추천 설정:** " + cmr.lab_config_text(cfg))
        if st.button("✔ 이 설정 적용", **_WIDE):
            cmr.apply_lab_config(cfg)
            store["lab_cfg"], store["force_rescan"] = cfg, True
            add_ = set()   # 신고점 돌파는 자동으로 켜지 않음 (1시간 안 진입이 필요해 수동 운용에 부적합)
            if add_:
                st.session_state["pending_fams"] = sorted(set(st.session_state.get("fams", ["돌파"])) | add_)
            if cfg.get("tsm"):
                st.session_state["pending_tsm"] = True
            st.rerun()
    else:
        st.info("통과하거나 시험 운용할 후보가 없어요. 지금 설정(박스 돌파 · 봉 마감 직후 시장가)을 그대로 쓰는 게 근거에 맞아요.")

    t1, t3, t2 = st.tabs(["기준 전략 상세", "추세 포트폴리오", "📋 복사용"])
    with t3:
        tsm_ = lab.get("tsm")
        if tsm_:
            st.caption(f"대상 {len(tsm_['coins'])}개(메이저+BTC)를 일봉으로 매일 점검 · 수수료·슬리피지·롱 펀딩비 차감 후 · "
                       + ("v28 시장 관문 적용" if tsm_.get("gated") else "BTC 일봉이 없어 관문 없이 계산"))
            cv = {"추세 포트폴리오(v28)": (1 + tsm_["daily"]).cumprod(), "같은 코인 단순 보유": (1 + tsm_["ew_daily"]).cumprod()}
            if tsm_.get("old_daily") is not None:
                cv["관문 없던 방식(v27)"] = (1 + tsm_["old_daily"]).cumprod()
            st.line_chart(pd.DataFrame(cv))
            a_, e_ = tsm_["all"], tsm_["ew"]
            o_ = tsm_.get("old") or {}
            st.markdown(f"- 추세 포트폴리오(v28): 연 {a_['cagr']:+.0%} · 최대 낙폭 {a_['max_dd']:.0%} · 샤프 {a_['sharpe']:.2f} · "
                        f"플러스 달 {(a_.get('pos_months') or 0):.0%}\n"
                        + (f"- 관문 없던 방식(v27): 연 {o_['cagr']:+.0%} · 최대 낙폭 {o_['max_dd']:.0%} · 샤프 {o_['sharpe']:.2f}\n"
                           if o_.get("cagr") is not None else "")
                        + f"- 단순 보유: 연 {e_['cagr']:+.0%} · 최대 낙폭 {e_['max_dd']:.0%} · 샤프 {e_['sharpe']:.2f}")
        else:
            st.write("추세 포트폴리오는 4시간봉 모드에서 일봉 데이터로 검증해요.")
    base_tr = lab["trades"]["base"]
    with t1:
        st.caption("기준 전략(박스 돌파) 거래를 거래량 구간·방향·진입 시점 변동성으로 나눠 본 결과")
        for by in ("tier", "direction", "vol"):
            st.dataframe(cmr.backtest_group_table(base_tr, by), hide_index=True, **_WIDE)
        st.markdown(cmr.suggest_scan_count(base_tr, {"돌파"}))
    with t2:
        st.caption("이 내용을 복사해서 보내주시면 결과를 해석해 드릴게요.")
        st.code(cmr.lab_report_text(lab), language=None)
    st.caption("ⓘ 스프레드·펀딩비 필터는 과거 기록이 없어 반영되지 않았어요. 후보를 결과에 맞춰 계속 바꾸면 과거에만 맞는 "
               "전략이 되기 쉬우니, 적용한 뒤에는 최소 4주 소액·모의로 실제 결과를 확인하세요.")


def render_hourly_vol() -> None:
    st.markdown("#### 🕐 시간대별 변동성")
    st.caption("1시간봉으로 한국시간 시간대별 평균 변동폭을 재요. 코인·시기마다 변동성 크기가 달라서, 각 봉을 그 코인의 "
               "직전 1주 평균 변동폭으로 나눈 값(평균 = 1.0)으로 비교해요. 확인·진입하기 좋은 시간을 고르는 참고용이에요.")
    h1, h2 = st.columns(2)
    hv_n = h1.slider("분석 코인 수", 5, 20, 10, key="hv_n", help="BTC + 거래량 상위 코인")
    hv_days = h2.selectbox("기간", [30, 60, 90], index=1, key="hv_days", format_func=lambda d: f"최근 {d}일")
    if st.button("▶ 시간대 분석", **_WIDE):
        prog = st.progress(0.0, text="1시간봉 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym}")

        with store["lock"]:
            cmr.BITGET_ONLY = bitget_only
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["hvol"] = cmr.hourly_volatility_profile(hv_n, hv_days, cb)
                store["hvol_error"] = None
            except Exception:
                store["hvol_error"] = traceback.format_exc() + "\n" + buf.getvalue()
        prog.empty()
    if store.get("hvol_error"):
        st.error("시간대 분석 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["hvol_error"], language=None)
    hv = store.get("hvol")
    if not hv:
        return
    st.caption(f"코인 {len(hv['coins'])}개 · 최근 {hv['days']}일 · 1시간봉 {hv['bars']:,}개 · 분석 {kst(hv['ran_at'])}")
    chart = pd.DataFrame({"변동폭 (평균=1)": [hv["profile"][h] for h in range(24)]},
                         index=[f"{h:02d}시" for h in range(24)])
    st.bar_chart(chart)
    st.markdown("\n".join(f"- {x}" for x in cmr.hourly_vol_lines(hv)))
    st.caption("ⓘ 막대의 시각은 1시간봉이 '시작하는' 한국시간이에요. 예) 01시 막대 = 01:00~02:00. "
               "4시간봉은 01·05·09·13·17·21시에 마감돼요.")


def render_macro_validation() -> None:
    st.markdown("#### 🧭 거시 방향 검증")
    st.caption("2년치 일봉으로 매일의 거시 방향 판정을 다시 계산하고, 그 뒤 7일 동안 알트 지수가 실제로 어떻게 "
               "움직였는지 판정별로 집계해요. 결과는 메인 화면 시장 카드에 '과거 검증' 줄로 표시돼요.")
    m1, m2 = st.columns(2)
    mv_n = m1.slider("검증 코인 수", 10, 30, 20, key="mv_n", help="알트 지수·50일선 참여도 계산용")
    mv_h = m2.selectbox("판정 뒤 관찰 기간", [3, 7, 14], index=1, key="mv_h", format_func=lambda d: f"{d}일")
    if st.button("▶ 거시 방향 검증", **_WIDE):
        prog = st.progress(0.0, text="일봉 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym}")

        with store["lock"]:
            cmr.BITGET_ONLY = bitget_only
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["mval"] = cmr.validate_macro(mv_n, 730, mv_h, cb)
                store["mval_error"], store["force_rescan"] = None, True  # 메인 카드 문구 갱신
            except Exception:
                store["mval_error"] = traceback.format_exc() + "\n" + buf.getvalue()
        prog.empty()
    if store.get("mval_error"):
        st.error("거시 방향 검증 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["mval_error"], language=None)
    v = store.get("mval") or cmr.load_macro_validation()
    if not v:
        return
    st.caption(f"{v['exchange']} · {v['start']} ~ {v['end']} · 코인 {len(v['coins'])}개 · 판정 뒤 {v['horizon']}일")
    kr = {"uptrend": "상승 판정", "sideways": "횡보 판정", "downtrend": "하락 판정", "all": "전체 날짜"}
    st.dataframe(pd.DataFrame([{"판정": kr[r["state"]], "일수": r["days"], "알트 지수 평균": f"{r['alt_mean']:+.1%}",
                                "알트 오른 비율": f"{r['alt_up']:.0%}", "BTC 평균": f"{r['btc_mean']:+.1%}",
                                "BTC 오른 비율": f"{r['btc_up']:.0%}"} for r in v["all"]]),
                 hide_index=True, **_WIDE)
    st.markdown("\n".join(f"- {x}" for x in cmr.macro_validation_lines(v)))
    st.caption("ⓘ 과거로 재현할 수 있는 일봉 근거(BTC 일봉·알트 지수·알트/BTC·ETH/BTC·50일선 참여도, 실제 판정의 약 75%)만 "
               "검증해요. 4시간봉 근거와 도미넌스 기록은 과거 데이터가 없어 제외돼요.")


def render_export_perp() -> None:
    """v29.3: Bitget 선물 캔들 내보내기 (현물로 검증한 매매법을 선물 차트로 재검증)."""
    x1, x2 = st.columns(2)
    p_n = x1.slider("코인 수 (거래량 순위)", 30, 100, 100, step=10, key="exp_n")
    p_days = x2.selectbox("기간", [730, 1095, 1825], index=2, key="exp_days",
                          format_func=lambda d: f"{d // 365}년" + (" (2022 하락장 포함)" if d >= 1825 else ""))
    p_mark = st.checkbox("마크 가격 4시간봉 포함 (손절 발동 기준 '최신 가격 vs 마크 가격' 비교용)", value=True, key="exp_mark")
    _y = p_days / 365
    st.caption(f"담기는 것: 상위 {p_n}개 + BTC의 Bitget 선물 4시간봉·일봉{' · 마크 가격 4시간봉' if p_mark else ''} (선물 표기 가격 그대로). "
               f"예상 소요 약 {round(p_n * _y * (0.04 + (0.025 if p_mark else 0)) + 3)}분 · "
               f"예상 크기 약 {max(2, round(p_n * _y * (0.03 + (0.015 if p_mark else 0)) + 1))}MB")
    st.caption("⏳ PC에서 받으세요(폰 서버는 해외라 Bitget 응답이 제한될 수 있어요). 도중에 끊겨도 같은 설정으로 다시 누르면 "
               "12시간 안에 받은 코인은 건너뛰고 이어서 받아요.")
    if st.button("▶ 선물 데이터 만들기", **_WIDE):
        prog = st.progress(0.0, text="Bitget 선물 데이터 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym} ({i}/{n})")

        with store["lock"]:
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["export_perp"] = cmr.export_perp_data(p_n, p_days, p_mark, cb)
                now_ = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
                store["export_perp_name"] = f"research_perp_{p_n}coins_{p_days}d_{now_:%Y%m%d_%H%M}.zip"
                store["export_perp_error"] = None
            except Exception:
                store["export_perp_error"] = traceback.format_exc() + "\n" + buf.getvalue()
        prog.empty()
    if store.get("export_perp_error"):
        st.error("선물 데이터 만들기 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["export_perp_error"], language=None)
    if store.get("export_perp"):
        st.download_button(f"⬇ 다운로드 ({len(store['export_perp']) / 1e6:.1f}MB)", data=store["export_perp"],
                           file_name=store["export_perp_name"], mime="application/zip", **_WIDE)
        st.caption("받은 zip 파일을 그대로 Claude 대화창에 올려주세요. 압축을 풀 필요 없어요.")


def render_export_taker() -> None:
    """v30.1: Binance 시장가 매수 거래량(CVD) 내보내기 — 매집 검증용."""
    x1, x2 = st.columns(2)
    t_n = x1.slider("코인 수 (거래량 순위)", 30, 100, 100, step=10, key="tk_n")
    t_days = x2.selectbox("기간", [730, 1095, 1825], index=2, key="tk_days",
                          format_func=lambda d: f"{d // 365}년" + (" (2022 하락장 포함)" if d >= 1825 else ""))
    m1, m2 = st.columns(2)
    t_spot = m1.checkbox("현물", value=True, key="tk_spot", help="진짜 매수세(현물로 산 양)를 보는 핵심 자료")
    t_perp = m2.checkbox("선물", value=True, key="tk_perp", help="레버리지 매수·매도 — 현물과 비교해 '현물이 끄는 상승'인지 보려면 필요")
    mk = [m for m, on in (("spot", t_spot), ("perp", t_perp)) if on]
    _y = t_days / 365
    st.caption(f"담기는 것: 상위 {t_n}개 + BTC의 Binance 4시간봉 + 시장가로 산 수량·체결 건수 (시장마다 zip 1개). "
               f"예상 소요 약 {round(t_n * _y * 0.012 * len(mk) + 2)}분 · 파일당 약 {max(2, round(t_n * _y * 0.04))}MB "
               f"(25MB가 넘으면 기간이나 코인 수를 줄여 주세요)")
    st.caption("⏳ PC에서만 받을 수 있어요(폰 서버는 미국이라 Binance가 막혀 있어요). Binance에 없는 코인은 빠져요. "
               "도중에 끊겨도 같은 설정으로 다시 누르면 12시간 안에 받은 코인은 건너뛰어요.")
    if st.button("▶ 시장가 매수 거래량 받기", **_WIDE, disabled=not mk):
        prog = st.progress(0.0, text="Binance 데이터 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym} ({i}/{n})")

        with store["lock"]:
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["export_taker"] = cmr.export_taker_data(t_n, t_days, tuple(mk), cb)
                now_ = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
                store["export_taker_stamp"] = f"{t_n}coins_{t_days}d_{now_:%Y%m%d_%H%M}"
                store["export_taker_error"] = None
            except cmr.BinanceBlocked as e:
                store["export_taker_error"] = str(e)
            except Exception:
                store["export_taker_error"] = traceback.format_exc() + "\n" + buf.getvalue()
        prog.empty()
    if store.get("export_taker_error"):
        st.error("시장가 매수 거래량 받기 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["export_taker_error"], language=None)
    for m, data in (store.get("export_taker") or {}).items():
        nm = "현물" if m == "spot" else "선물"
        st.download_button(f"⬇ {nm} 다운로드 ({len(data) / 1e6:.1f}MB)", data=data, key=f"dl_taker_{m}",
                           file_name=f"taker_{m}_{store.get('export_taker_stamp', '')}.zip",
                           mime="application/zip", **_WIDE)
    if store.get("export_taker"):
        st.caption("받은 zip 파일을 그대로 Claude 대화창에 올려주세요(현물·선물 둘 다). 압축을 풀 필요 없어요.")


def render_export() -> None:
    st.markdown("#### 📦 연구용 데이터 내보내기")
    st.caption("거래소 API로 과거 데이터를 받아 파일 하나(zip)로 저장해요. 이 파일을 Claude와의 대화에 올리면 "
               "Claude가 직접 수십 가지 변형을 돌려 정밀 검증할 수 있어요.")
    ex_mode = st.radio("내보낼 데이터", ["4시간봉·일봉 (기본, 최대 5년)", "1시간봉 전용 (최대 2년)", "Bitget 선물 캔들 (현물 비교용)",
                                     "시장가 매수 거래량 (Binance · 매집 검증용)"],
                       horizontal=True, key="ex_mode",
                       help="1시간봉 전용: 1시간봉 매매법을 찾는 연구용. 1시간봉과 일봉(거시 흐름 계산용)만 담아요\n\n"
                            "Bitget 선물 캔들: v29.4부터 앱은 선물 차트로 분석해요. 선물 차트로 매매법을 다시 검증할 때 쓰는 자료예요\n\n"
                            "시장가 매수 거래량: 시장가로 산 양과 판 양을 따로 담아요. 캔들 거래량으로는 알 수 없는 '누가 사고 있나(매집)'를 검증하는 자료예요")
    if ex_mode.startswith("Bitget 선물"):
        render_export_perp()
        return
    if ex_mode.startswith("시장가 매수"):
        render_export_taker()
        return
    only_1h = ex_mode.startswith("1시간봉")
    x1, x2 = st.columns(2)
    ex_n = x1.slider("코인 수 (거래량 순위)", 30, 100, 60 if only_1h else 100, step=10, key="ex_n1" if only_1h else "ex_n",
                     help="61~100위까지 넣어야 스캔 범위 판단이 가능해요")
    if only_1h:
        ex_days = x2.selectbox("기간", [365, 730], index=1, key="ex_days1", format_func=lambda d: f"{d // 365}년")
        ex_1h = False
    else:
        ex_days = x2.selectbox("기간", [365, 730, 1095, 1825], index=1, key="ex_days",
                               format_func=lambda d: f"{d // 365}년" + (" (2022 하락장 포함)" if d >= 1825 else ""))
        ex_1h = st.checkbox("1시간봉 포함 (상위 30개·1년, 파일이 커지고 시간이 더 걸려요)", value=False, key="ex_1h")
    if only_1h:
        st.caption(f"1시간봉 {ex_n}개 코인 · {ex_days // 365}년 + 일봉 · 예상 소요 {max(5, round(ex_n * 0.35 * ex_days / 365))}분 이상 · "
                   f"예상 크기 약 {max(2, round(ex_n * 0.17 * ex_days / 365 + 1))}MB (30MB가 넘으면 코인 수를 줄여 주세요)")
    else:
        st.caption("함께 담기는 것: 경제 일정, 상위 30개 코인의 펀딩비·미결제약정 기록, 코인베이스 프리미엄 계산용 BTC·ETH 1시간봉(최대 2년)")
        _yrs_full, _yrs_more = min(ex_days, 730) / 730, max(0, ex_days - 730) / 730
        st.caption(f"예상 소요 {max(5, round(ex_n * (0.12 * _yrs_full + 0.08 * _yrs_more) + 5 + (6 if ex_1h else 0)))}분 이상 · "
                   f"예상 크기 약 {max(2, round(ex_n * (0.11 * _yrs_full + 0.06 * _yrs_more) + 2 + (5 if ex_1h else 0)))}MB")
    if ex_days > 730:
        st.caption("⏳ 3·5년은 오래 걸려요. 도중에 화면이 꺼져 끊겨도 같은 설정으로 다시 누르면, 12시간 안에 받아 둔 코인은 "
                   "건너뛰고 이어서 받아요. 오래된 코인만 5년치가 있고, 최근 상장 코인은 상장일부터 들어가요. "
                   "1시간봉은 이미 받은 2년 파일에 있으니 빼는 게 좋아요(업로드 크기).")
    if st.button("▶ 데이터 만들기", **_WIDE):
        prog = st.progress(0.0, text="데이터 받는 중...")

        def cb(i: int, n: int, sym: str) -> None:
            prog.progress(min(i / max(n, 1), 1.0), text=f"{sym} ({i}/{n})")

        with store["lock"]:
            cmr.BITGET_ONLY = bitget_only
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["export"] = cmr.export_research_data(ex_n, ex_days, ex_1h, cb, only_1h=only_1h)
                now_ = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
                store["export_name"] = (f"research_data_{'1h_' if only_1h else ''}{ex_n}coins_{ex_days}d_{now_:%Y%m%d_%H%M}.zip")
                store["export_error"] = None
            except Exception:
                store["export_error"] = traceback.format_exc() + "\n" + buf.getvalue()
        prog.empty()
    if store.get("export_error"):
        st.error("데이터 만들기 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["export_error"], language=None)
    if store.get("export"):
        st.download_button(f"⬇ 다운로드 ({len(store['export']) / 1e6:.1f}MB)", data=store["export"],
                           file_name=store["export_name"], mime="application/zip", **_WIDE)
        st.caption("받은 zip 파일을 그대로 Claude 대화창에 올려주세요. 압축을 풀 필요 없어요.")


page = st.radio("화면", ["📅 오늘의 투자", "📋 추천", "🧪 전략 연구실"], horizontal=True, key="page",
                label_visibility="collapsed")
if page.endswith("전략 연구실"):
    render_lab()
    st.divider()
    render_export()
    st.divider()
    render_macro_validation()
    st.divider()
    render_hourly_vol()
    st.stop()


def _cloud_after_scan() -> None:
    try:
        cmr.cloud_sync(force=True)
    except Exception:
        pass


def _scan_worker(job: dict, cfg: dict) -> None:
    """v32.8: 전체 스캔을 서버 쪽 별도 작업으로 실행 → 폰 화면을 끄거나 다른 앱으로 가도(접속이 끊겨도) 분석이 계속됨.
    화면(접속)은 진행 상황만 읽어서 보여주고, 다시 열면 이어서 보거나 끝난 결과를 바로 보여줌."""
    try:
        with store["lock"]:
            r = store["result"]
            # 다른 접속이 이미 이번 봉 기준으로 스캔했다면 그 결과를 재사용
            if not job["force"] and r is not None and not cmr.needs_full_rescan(r.get("asof_utc"), r.get("timeframe")):
                return
            cmr.TOP_N_BY_VOLUME = cfg["top_n"]
            cmr.BITGET_ONLY = cfg["bitget_only"]
            cmr.ENABLED_FAMILIES = set(cfg["fams"])
            cmr.DIAG_BULL_ONLY = bool(cfg["diag_bull"])
            cmr.AUTO_DEFENSE = cfg["auto_def"]
            cmr.MACRO_FILTER = cfg["macro_f"]
            cmr.set_timeframe(cfg["tf"])

            def cb(i: int, n: int, sym: str) -> None:   # 화면 함수(st.*)는 쓰지 않음 — 진행 상황만 기록
                job.update(done=i, total=n, cur=sym)

            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    res_ = cmr.run_analysis(cfg["risk_cfg"], cb)
                store.update(result=res_, log=buf.getvalue(), error=None, scan_cfg=cfg["scan_cfg"], live_at=cmr.utc_now())
            except Exception:
                store["error"] = traceback.format_exc()
                store["log"] = buf.getvalue()
            _cloud_after_scan()   # 실전 추적이 갱신됐으니 바로 클라우드에 저장
    except Exception:
        store["error"] = traceback.format_exc()
    finally:
        job["running"] = False
        job["ended"] = time.time()


def start_scan(force: bool) -> dict:
    """진행 중인 스캔이 있으면 그것을 돌려주고, 없으면 서버 쪽에서 새로 시작."""
    lock = store.setdefault("scan_job_lock", threading.Lock())
    with lock:
        job = store.get("scan_job") or {}
        if job.get("running"):
            return job
        job = {"running": True, "force": force, "done": 0, "total": 0, "cur": "", "started": time.time()}
        store["scan_job"] = job
    cfg = dict(top_n=top_n, bitget_only=bitget_only, fams=tuple(fams), diag_bull=diag_bull, auto_def=auto_def,
               macro_f=macro_f, tf=tf, risk_cfg=risk_cfg, scan_cfg=scan_cfg)
    threading.Thread(target=_scan_worker, args=(job, cfg), daemon=True).start()
    return job


def wait_scan(job: dict) -> None:
    """진행 막대만 보여주며 기다림. 이 화면이 닫혀도(폰 화면 꺼짐·다른 앱) 분석은 서버에서 끝까지 진행됨."""
    prog = st.progress(0.0, text="분석 준비 중...")
    while job.get("running"):
        n, i = job.get("total") or 0, job.get("done") or 0
        prog.progress(min(i / max(n, 1), 1.0),
                      text=f"분석 중 {i}/{n}  {job.get('cur', '')} · 화면을 꺼도 서버에서 계속 분석해요")
        time.sleep(0.5)
    prog.empty()


top_l, top_r = st.columns([3, 2])
refresh = top_r.button("🔄 새로 분석", type="primary", **_WIDE)
_job = store.get("scan_job") or {}
if _job.get("running"):            # 다른 기기·이전 화면에서 시작한 분석이 진행 중이면 이어서 보여줌
    wait_scan(_job)
else:
    cur = store["result"]
    forced = refresh or store.get("force_rescan", False)
    if forced or cur is None or cmr.needs_full_rescan(cur.get("asof_utc"), cur.get("timeframe")):
        store["force_rescan"] = False
        wait_scan(start_scan(force=forced))
if store["result"] is not None:
    st.session_state["shown_asof"] = store["result"].get("asof_utc")

res = store["result"]
if store["error"]:
    st.error("분석 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
    st.code(store["error"], language=None)
if res is None:
    st.stop()
res_tf = res.get("timeframe", "4h")
top_l.caption(f"전체 분석 {kst(res['asof_utc'])} · 다음 신호 갱신 {kst(cmr.next_candle_close(res_tf))} "
              f"({cmr.tf_label(res_tf)} 마감)")
if store["scan_cfg"] != scan_cfg:
    st.info("설정(스캔 코인 수·봉 모드 등)이 바뀌었어요. '🔄 새로 분석'을 누르면 반영됩니다.")
if res_tf == "1h":
    st.caption("⚠️ 1시간봉은 비교용이에요. 신호가 잦은 대신 가짜 신호와 수수료 비중이 커집니다.")

# ---------------------------------------------------------------- 시장 국면
regime = res["regime"]
macro_hours = regime.snapshot.get("macro_span_hours", 0.0)
# v35.4: 거시는 한 줄 요약(추천 규칙·흐름·BTC 보유·출렁임·이벤트)만 보이고, 나머지는 '자세히'에 모음
_ev_top = cmr.active_event()
st.markdown(L.macro_strip_html(res, regime, cmr.event_text(_ev_top) if _ev_top else ""), unsafe_allow_html=True)
_rk = cmr.risk_outlook(risk_pct)[0]
if _rk >= 0.10:
    st.warning(f"거래당 위험 {risk_pct:g}% — 3년 안에 계좌가 40% 넘게 줄어들 확률이 약 {_rk:.0%}예요. 0.5%면 약 4%예요.")
else:
    st.caption(f"⚖️ 거래당 위험 {risk_pct:g}% · 3년 안에 40% 넘는 낙폭 확률 약 {_rk:.0%} (과거 계산)")
with st.expander("🧭 거시 자세히 보기"):
    _t1, _t2, _t3, _t4 = st.tabs(["방향·규칙", "흐름 차트", "세부 근거", "⛏ 온체인 바닥선"])
    with _t1:
        st.markdown(L.direction_html(res.get("direction") or {}, res.get("macro_filter")), unsafe_allow_html=True)
        st.markdown(L.STYLE_NOTE)
    with _t2:
        _flow_html = L.flow_summary_html(regime)
        if _flow_html:
            f_ = regime.flow
            _idx = pd.to_datetime(f_["date"])
            st.markdown(_flow_html, unsafe_allow_html=True)
            st.line_chart(pd.DataFrame({"일봉 흐름 점수": f_["score"], "상승 기준 +0.25": 0.25, "하락 기준 −0.25": -0.25},
                                       index=_idx), height=170)
            cols_ = {"BTC": f_["btc"]}
            if f_.get("alt"):
                cols_["알트 지수"] = f_["alt"]
            st.caption("BTC·알트 지수(기간 시작 = 100) — 알트가 위로 벌어지면 알트 강세")
            st.line_chart(pd.DataFrame(cols_, index=_idx), height=180)
            st.caption("50일선 위 코인 비율(%) — 50% 위면 참여 넓음")
            st.bar_chart(pd.DataFrame({"50일선 위 코인 %": f_["b50pct"]}, index=_idx), height=140)
        else:
            st.write("흐름 기록을 아직 계산하지 못했어요.")
    with _t3:
        st.markdown(L.regime_html(regime, macro_hours, res.get("macro_filter"), compact=True), unsafe_allow_html=True)
        if "btc_d" not in regime.snapshot:
            st.caption("ⓘ 이번엔 도미넌스 자료를 못 받아 나머지 근거로 판단했어요.")
        st.markdown(L.regime_detail_html(regime), unsafe_allow_html=True)
    with _t4:   # v35.6 온체인 바닥선(실현가격) — 표시용, 선물 추천 규칙에는 안 씀
        try:
            _ztr = [t for t in cmr.load_tracks() if t.get("onchain_mv") is not None and t["onchain_mv"] < 1]
            _zs = {"long": cmr._track_part([t for t in _ztr if t["direction"] == "long"]),
                   "short": cmr._track_part([t for t in _ztr if t["direction"] == "short"])} if _ztr else None
            st.markdown(L.onchain_html(res.get("onchain") or {}, _zs), unsafe_allow_html=True)
        except Exception as _e:
            st.caption(f"온체인 표시 실패: {_e}")

# ---------------------------------------------------------------- 서킷브레이커
breaker = cmr.circuit_breaker_triggered(risk_cfg)
if breaker:   # v35.9: 신규 진입 카드만 숨김 — 보유 포지션 관리표·기록·매매 결과 입력은 계속 보여야 손절·기한을 놓치지 않음
    st.error(f"🛑 {breaker}\n\n손실 만회 목적의 추가 진입이 계좌를 가장 크게 망가뜨립니다. 오늘은 새 진입을 쉬세요. "
             "(아래 보유 포지션 관리는 계속 확인하세요)")


# ---------------------------------------------------------------- 추천 (가격만 자동 갱신)
def live_refresh_if_due() -> None:
    r = store["result"]
    if not r or not (r.get("all_setups") or (r.get("filter_stats") or {}).get("watchlist")):
        return
    last = store.get("live_at")
    if last is not None and (cmr.utc_now() - last).total_seconds() < live_sec:
        return
    if not store["lock"].acquire(blocking=False):  # 전체 스캔 중이면 이번 갱신은 건너뜀
        return
    try:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            cmr.refresh_live_status(r["all_setups"])
            wl = (r.get("filter_stats") or {}).get("watchlist") or []
            if wl:
                cmr.refresh_watch_prices(wl[:30])
        store["live_at"], store["live_log"] = cmr.utc_now(), buf.getvalue()
    except Exception:
        store["live_log"] = traceback.format_exc()
    finally:
        store["lock"].release()


def render(items: list, slots: int = 10 ** 6) -> None:
    if breaker:   # v35.9: 손실 한도 — 새 진입 카드 숨김
        if items:
            st.caption(f"🛑 손실 한도라 새 진입 카드 {len(items)}개를 숨겼어요.")
        return
    ev = cmr.active_event()
    drift_ = (store.get("result") or {}).get("event_drift")   # v32.3 FOMC 선반영 참고(표시만)
    for k, s in enumerate(items):
        mult = getattr(s, "risk_mult", 1.0) or 1.0  # 자동 방어 '주의'면 0.5
        s.event_note = cmr.event_text(ev) if ev else ""
        s.drift_note = cmr.fomc_card_note(drift_, s)
        if ev:
            mult *= cmr.EVENT_RISK_MULT
        rc = dataclasses.replace(risk_cfg, risk_per_trade_pct=risk_pct * mult)
        # v30.2: 시장가 신호는 지금 가격 기준으로 수량 계산(신호 뒤 가격이 움직였으면 손절까지 거리가 달라짐)
        px_ = L.market_price(s)
        sizing = cmr.apply_liquidity_cap(cmr.calculate_position_size(px_, s.sl, rc), getattr(s, "vol24h", None))
        st.markdown(L.card_html(s, sizing, risk_pct * mult, over_limit=k >= slots), unsafe_allow_html=True)
        with st.expander("📋 주문 메모 (복사)"):
            st.code(L.order_memo(s, sizing, L.leverage_guide(px_, s.sl)), language=None)


def _needs_page_reload() -> bool:
    """화면을 켜둔 채로 ① 새 봉이 마감됐거나 ② 다른 기기·작업이 새 분석을 끝냈거나 ③ 분석이 진행 중이면 화면 전체를 다시 그림."""
    r0 = store["result"]
    if (store.get("scan_job") or {}).get("running"):
        return True
    if r0 is None or store["error"]:
        return False
    return (cmr.needs_full_rescan(r0.get("asof_utc"), r0.get("timeframe"))
            or st.session_state.get("shown_asof") != r0.get("asof_utc"))


def _held_note(held_sig: list) -> None:
    """v35.11: 이미 진행 중인 코인의 신호와, 앱 기록 보유 수 ≠ 직접 넣은 보유 수를 알려줌."""
    if held_sig:
        st.caption("📌 이미 진행 중인 코인이라 새 진입에서 뺀 신호: " + ", ".join(
            f"{s.symbol.split('/')[0]}({'반대 방향' if s.opposite_tracked else '같은 방향'})" for s in held_sig))
    n_ = sum(t["status"] == "보유" and not t.get("paused") for t in cmr.load_tracks())
    if n_ and int(open_pos) == 0:
        st.caption(f"ⓘ 앱 기록에는 보유 {n_}개가 있는데 설정의 '지금 보유 중인 포지션 수'는 0이에요. "
                   "실제 보유 수를 넣어야 동시 12개 한도가 맞게 계산돼요.")


def recommendations() -> None:
    # 화면을 켜둔 채 봉이 마감되면(자동 갱신 중 감지) 전체 재분석을 위해 앱 전체를 다시 실행
    if fragment is not None and _needs_page_reload():
        st.rerun()
    live_refresh_if_due()
    r = store["result"]
    fs_ = r.get("filter_stats") or {}
    if fs_.get("perp_source") == "none":
        st.warning("⚠️ Bitget 선물 목록을 받지 못해 선물 거래 가능 여부를 확인하지 못했어요. 이번 추천·돌파 임박 코인은 "
                   "Bitget에 있는지 직접 확인하세요. 다음 분석 때 자동으로 다시 시도해요.")
    elif fs_.get("perp_source") == "cache":
        st.caption("ⓘ Bitget 선물 목록 조회가 일시적으로 실패해 최근 저장본(7일 이내)으로 걸렀어요.")
    _ud = fs_.get("universe_diag") or {}
    if fs_.get("universe") and fs_["universe"] < 0.8 * top_n:
        st.warning(f"⚠️ 스캔한 코인이 설정({top_n}개)보다 적은 {fs_['universe']}개예요. 거래소 응답: {_ud.get('거래량 목록', '확인 불가')}. "
                   "실패한 거래소가 있으면 서버 위치 때문에 막힌 거예요(Streamlit Cloud는 해외 서버). 추천이 PC와 다를 수 있어요.")
    elif "현물 목록 부족" in str(_ud.get("순위 기준", "")):
        st.caption("ⓘ 이 서버에선 거래소 현물 목록이 지역 제한으로 비어 있어서 Bitget 선물 거래대금 순위로 코인을 골랐어요. "
                   "분석 차트(Bitget 선물)·매매법·설정은 PC와 같고, 코인 순위만 조금 다를 수 있어요.")
    # v35.4: 거시 필터·출렁임·이벤트는 맨 위 한 줄 요약(🧭)에 있으므로 여기서는 반복하지 않음
    _dt = cmr.fomc_drift_text(r.get("event_drift"))
    if _dt:
        st.caption(_dt)
    paused = [s for s in r["all_setups"] if getattr(s, "health", "") == "paused"]
    with contextlib.redirect_stdout(io.StringIO()):     # v35.11: 엔진과 같은 고르기(코인당 하나 · 보유 중 코인은 칸 안 씀)
        setups, held_sig = cmr.pick_setups(r["all_setups"], risk_cfg)
    for fam_, h_ in (r.get("health") or {}).items():
        if h_.get("state") == "paused":
            st.error(f"⏸ 자동 중지: '{fam_}' 신호 — {h_['reason']}. 성과가 회복되면 자동으로 다시 추천돼요.")
        elif h_.get("state") == "caution":
            st.warning(f"🛡 자동 방어: '{fam_}' 신호 — {h_['reason']}.")
    dead = [s for s in setups if s.live_status in ("invalid", "missed")]
    alive = [s for s in setups if s.live_status not in ("invalid", "missed")]
    # v30.2: 시장가 신호는 가격이 멀어져도 '대기(지정가)' 탭으로 보내지 않음 — 지정가 대기는 검증에서 더 나빴음
    _wait = lambda s: s.live_status == "chase" and L.entry_label(s) != "진입(시장가)"
    ready = sorted([s for s in alive if not _wait(s)], key=L.sort_key, reverse=True)
    waiting = sorted([s for s in alive if _wait(s)], key=L.sort_key, reverse=True)
    slots = cmr.available_slots(risk_cfg)

    _held_note(held_sig)
    if store.get("live_at") is not None:
        st.caption(f"💹 가격 갱신 {kst(store['live_at'])} · {live_sec}초마다 자동")
    if slots == 0:
        st.warning(f"보유 상한에 도달했어요 (보유 {int(open_pos)}개 · 최대 {cmr.MAX_POSITIONS}개, 총 리스크 {max_total:g}%). "
                   "새 진입은 기존 포지션이 정리된 뒤에 검토하세요.")
    else:
        st.caption(f"🎯 새로 잡을 수 있는 포지션 {slots}개 (최대 {cmr.MAX_POSITIONS}개 · 총 리스크 상한 {max_total:g}%, 보유 {int(open_pos)}개)")

    if not alive:
        rare = " 돌파 신호는 원래 드물어서 비어 있는 날이 많아요. 아래 '돌파 임박 관찰'에서 곧 신호가 날 수 있는 코인을 확인하세요." \
            if set(fams) == {"돌파"} else ""
        st.info("**지금은 조건에 맞는 코인이 없어요.**\n\n"
                "켜둔 신호 유형에서 손익비·상위추세·스프레드 조건을 모두 통과한 코인이 없다는 뜻입니다."
                f"{rare} 억지로 진입하지 않는 것도 전략이에요.")
    else:
        tab1, tab2 = st.tabs([f"✅ 진입 검토 ({len(ready)})", f"⏳ 대기 ({len(waiting)})"])
        with tab1:
            st.caption("현재가가 진입가 근처인 코인. 우선순위 순이고, 리스크 한도 안의 코인만 진입 대상이에요.")
            if ready:
                render(ready, slots)
            else:
                st.write("지금 진입가 근처인 코인은 없어요. '대기' 탭의 지정가를 확인하세요.")
        with tab2:
            st.caption("아직 되돌림 전이라 지금 들어가면 추격인 코인. 지정가만 걸어두고, "
                       "체결될 때 리스크 한도가 남아 있는지 확인하세요.")
            if waiting:
                render(waiting)
            else:
                st.write("대기 중인 코인이 없어요.")
    if dead:
        with st.expander(f"❌ 무효·놓침 ({len(dead)}) — 다음 봉 마감 때 목록에서 정리돼요"):
            for s in dead:
                st.markdown(L.dead_line(s), unsafe_allow_html=True)
    if paused:
        with st.expander(f"⏸ 자동 중지된 신호 ({len(paused)}) — 참고용, 진입 대상 아님"):
            st.caption("최근 실전 성과가 기준 아래로 떨어진 유형이에요. 결과는 계속 추적하고, 회복되면 자동으로 다시 추천돼요.")
            for s in paused:
                st.markdown(L.paused_line(s), unsafe_allow_html=True)
    skipped_ = r.get("vol_skipped") or []                # v32.9 흔들림 상위 1/3 눌림목 건너뛰기
    if skipped_:
        with st.expander(f"⏭ 건너뛴 눌림목 ({len(skipped_)}) — 흔들림 상위 1/3, 진입 대상 아님"):
            st.caption("흔들림 상위 1/3 눌림목은 5년 자료에서 −0.07R(나머지 +0.30R) → 건너뜀. 결과는 따로 기록해요.")
            for s in skipped_:
                st.markdown(L.skip_line(s), unsafe_allow_html=True)
    mblk_ = r.get("macro_blocked") or []                 # v35.5 거시 필터로 막힌 신호(진입 대상 아님, 결과만 기록)
    if mblk_:
        _b50 = ((r.get("macro_filter") or {}).get("btc50") or {}).get("up")
        with st.expander(f"🚧 거시 필터로 쉬는 신호 ({len(mblk_)}) — 진입 대상 아님, 결과만 기록"):
            st.caption("일봉 흐름과 반대 방향이라 이번엔 추천하지 않은 신호예요. '들어갔다면' 결과를 따로 기록해 필터가 맞는지 확인해요."
                       + (f" 지금 BTC 일봉은 50일선 {'위' if _b50 else '아래'}." if _b50 is not None else ""))
            for s in mblk_:
                st.markdown(L.paused_line(s), unsafe_allow_html=True)
    shadow_ = r.get("shadow_new") or []                  # v33 👻 그림자 기록(스프링 · 20/50 재교차)
    if shadow_:
        with st.expander(f"👻 그림자 기록 신호 ({len(shadow_)}) — 스프링 · 20/50 재교차, 진입 대상 아님"):
            st.caption("추천 규칙에 넣지 않은 매매법의 실전 확인용 기록이에요. 돈은 걸지 마세요.")
            for s in shadow_[:40]:
                st.markdown(L.shadow_line(s), unsafe_allow_html=True)
    watch = (r.get("filter_stats") or {}).get("watchlist") or []
    if watch:
        with st.expander(f"👀 돌파 임박 관찰 ({len(watch)}) — 아직 진입 신호 아님", expanded=not alive):
            st.caption("유효한 박스의 경계에 1 ATR 이내로 붙은 코인이에요. 봉이 거래량과 함께 경계 밖에서 마감하면 "
                       "위 추천 목록으로 올라와요. 미리 알림을 걸어두고 기다리세요.")
            for w in watch[:15]:
                st.markdown(L.watch_line(w), unsafe_allow_html=True)


def get_portfolio():
    """오늘의 추세 포트폴리오 (하루에 한 번 계산해서 저장). 꺼져 있으면 None."""
    if not tsm_on:
        return None
    day_key = (str(cmr.current_candle_start("1d")), port_n, round(bal_port, 2), cmr.TSM_TRIAL, port_gross)
    if store.get("port_key") != day_key:
        with st.spinner("일봉으로 포트폴리오 계산 중..."):
            buf = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf):
                    store["port"] = cmr.build_daily_portfolio(port_n, bal_port, port_gross)
                store["port_key"], store["port_error"] = day_key, None
                if cmr.record_portfolio(store["port"]):          # 날짜당 한 번: '앱 지시대로 했다면' 실전 추적용
                    cmr.cloud_sync()                                # (1분 간격 제한 — 못 올리면 다음 화면 갱신 때 올림)
            except Exception:
                store["port_error"] = traceback.format_exc() + "\n" + buf.getvalue()
    return None if store.get("port_error") else store.get("port")


def render_portfolio_section() -> None:
    st.markdown("#### ② 추세 포트폴리오 조정")
    if not tsm_on:
        st.info("추세 포트폴리오는 꺼져 있어요. 전략 연구실에서 통과하면 자동으로 켜지고, 설정에서 직접 켤 수도 있어요.")
        return
    if not (store["lab_cfg"] or {}).get("tsm"):
        st.caption("⚠️ 연구실 검증을 통과하지 않은 상태에서 켠 거예요. 참고용으로 보세요.")
    get_portfolio()
    if store.get("port_error"):
        st.error("포트폴리오 계산 중 오류가 발생했어요. 아래 내용을 그대로 복사해서 알려주세요.")
        st.code(store["port_error"], language=None)
        return
    pf = store.get("port")
    if not pf:
        return
    st.markdown(L.portfolio_gate_html(pf, cmr.tsm_gate_text(pf["gate"])), unsafe_allow_html=True)
    act = [r for r in pf["rows"] if r["status"] != "유지"]
    keep = [r for r in pf["rows"] if r["status"] == "유지"]
    dl = kst(pf["deadline"]) if pf.get("deadline") is not None else "21시"
    st.caption(f"기준 일봉 {pd.Timestamp(pf['date']):%m-%d} · 대상 {pf['coins']}개 중 보유 {pf['n_hold']}개 · "
               f"비중 합계 {pf['gross']:.0%} / 상한 {pf.get('gross_cap', 1.0):.0%} "
               f"(포트폴리오 금액 = 계좌의 {port_alloc}% = {bal_port:,.0f} USDT 기준) · ⏰ 조정 마감 {dl}")
    if pf.get("trial"):
        st.caption("🧪 시험 운용 중이라 비중을 ¼로 계산했어요. 다음 연구실에서 통과하면 정상 비중으로 바뀌어요.")
    if act:
        for r in act:
            st.markdown(L.portfolio_line(r), unsafe_allow_html=True)
    elif pf["n_hold"]:
        st.write("오늘은 조정할 포지션이 없어요. 보유 중인 코인을 그대로 두세요.")
    else:
        st.write("보유할 코인이 없어요. 포트폴리오 배분은 현금(USDT)으로 두세요.")
    if keep:
        with st.expander(f"⚪ 그대로 유지 ({len(keep)})"):
            for r in keep:
                st.markdown(L.portfolio_line(r), unsafe_allow_html=True)
    with st.expander("🧾 포트폴리오 주문 방법"):
        st.markdown(L.portfolio_exec_rules(pf.get("gross_cap", 1.0), dl))
    trk = cmr.portfolio_tracking()
    with st.expander("📒 포트폴리오 실전 추적 (앱 지시대로 했다면)", expanded=False):
        if not trk:
            st.write("기록이 이틀 이상 쌓이면 '매일 앱 목록대로 조정했다면'의 성과가 여기 나와요. 앱을 하루 한 번(09시 이후) 열면 자동 기록돼요.")
        else:
            st.line_chart(trk["curve"].rename("앱대로 했다면(시작=1)"))
            st.markdown(f"- {trk['start']} ~ {trk['end']} ({trk['days']}일, 기록 {trk['records']}일·빠진 날 {trk['missing']}일) · "
                        f"누적 **{trk['total']:+.1%}** · 최대 낙폭 {trk['max_dd']:.1%} · 관문 켜진 날 {trk['gate_days']}일 · 조정 {trk['rebalances']}회\n"
                        f"- 비교 기준(2.5년 검증): 보유한 날 약 31% · 플러스 달 29% · 쉬는 달 29% · 최악의 달 −8% — 수익이 몇 달에 몰려요")
        st.caption("ⓘ 규칙은 실전 기록 90일(관문 켜진 날 30일 이상)이 쌓이기 전에는 바꾸지 마세요. 짧은 기간 성과로 규칙을 바꾸면 "
                   "과거에만 맞는 규칙이 되기 쉬워요. 기록은 Gist에 함께 저장돼요.")
    st.caption("ⓘ 보유 조건: 시장 관문 켜짐 + 코인 종가가 50일선 위 + 30일 수익률 플러스. 하나라도 깨지면 다음 날 09시에 '정리'로 올라와요. "
               "포트폴리오 비중은 신호 매매의 리스크 한도와 별개라, 둘을 합친 전체 노출을 함께 확인하세요.")


def render_simulator() -> None:
    with st.expander("📈 성장 시뮬레이터 — 지금 페이스면 몇 년 뒤 얼마일까"):
        R_, src = cmr.simulation_source(cmr.load_tracks(), cmr.load_lab_reference())
        ref_ = cmr.load_lab_reference() or {}
        pcm = (ref_.get("per_coin_month") or {}).get("immediate" if cmr.BREAKOUT_ENTRY == "immediate" else "base")
        default_tpy = int(round(pcm * top_n * 12)) if pcm else 150
        g1, g2 = st.columns(2)
        dep = g1.number_input("월 추가 입금 (USDT)", min_value=0.0, value=0.0, step=50.0, key="sim_dep")
        until = g2.selectbox("기간", ["2030년 말", "2032년 말"], index=1, key="sim_until")
        g3, g4 = st.columns(2)
        tpy = g3.number_input("연간 거래 수", min_value=10, max_value=1000, value=max(10, default_tpy), step=10, key="sim_tpy",
                              help="기본값은 연구실 결과의 예상 빈도 × 스캔 코인 수. 1일 1거래면 365")
        rk = g4.number_input("거래당 리스크 (%)", min_value=0.1, max_value=5.0, value=float(risk_pct), step=0.1, key="sim_rk")
        st.caption(f"거래 결과 출처: {src}")
        if st.button("▶ 시뮬레이션", **_WIDE):
            end = pd.Timestamp("2030-12-31" if until.startswith("2030") else "2032-12-31")
            years = max((end - pd.Timestamp.now()) / pd.Timedelta("365.25D"), 0.25)
            with st.spinner("계산 중..."):
                store["sim"] = {"out": cmr.growth_projection(R_, tpy, rk, years, balance, dep), "years": years,
                                "until": until, "tpy": tpy, "rk": rk, "dep": dep, "src": src}
        sim = store.get("sim")
        if not sim:
            return
        o = sim["out"]
        yrs = [f"{y:.2f}년 후" if y != int(y) else f"{int(y)}년 후" for y in o["year"]]
        st.dataframe(pd.DataFrame({"시점": yrs, "하위 10%": [f"${x:,.0f}" for x in o["p10"]],
                                   "중앙값": [f"${x:,.0f}" for x in o["p50"]], "상위 10%": [f"${x:,.0f}" for x in o["p90"]]}),
                     hide_index=True, **_WIDE)
        st.markdown(f"- {sim['until']}까지 거래 {o['n_trades']:,}건 · 입금 총액 ${o['deposited']:,.0f}\n"
                    f"- 목표(500억 원 ≈ ${cmr.GOAL_USD / 1e6:.1f}M) 도달 확률 **{o['hit']:.1%}** · "
                    f"한때 고점 대비 90% 이상 잃을 확률 **{o['ruin']:.1%}**")
        st.caption("ⓘ 거래 결과를 실제 분포에서 다시 뽑아 2,000번 시뮬레이션해요. 계좌가 5만 달러를 넘으면 알트코인 체결 한계로 "
                   "거래당 성과가 조금씩 줄어드는 것까지 반영했어요. 과거·최근 성과가 앞으로도 이어진다는 가정이라 참고용이에요.")


def get_phase():
    """오늘의 시장 국면(하루 한 번). 실패하면 None — 화면에 표시만 하고 설정은 바꾸지 않음."""
    key = str(cmr.current_candle_start("1d"))
    if store.get("phase_key") != key:
        try:
            with contextlib.redirect_stdout(io.StringIO()):
                store["phase"] = cmr.market_phase()
        except Exception:
            store["phase"] = None
        store["phase_key"] = key
    return store.get("phase")


def phase_html(ph) -> str:
    s = ph["stats"]
    (nl, rl), (ns, rs) = s["long"], s["short"]
    return (f'<div class="allot">🧭 <b>시장 국면: {ph["name"]}</b> ({ph["days"]}일째) — BTC {ph["close"]:,.0f} · '
            f'200일 평균 대비 {ph["gap"]:+.1%} · 60일 수익률 {ph["r60"]:+.1%}<br>'
            f'<span class="k">5년 검증 이 국면 성과: 추천 신호 롱 {nl}건 {rl:+.2f}R{" (표본 적음)" if nl < 100 else ""} · '
            f'숏 {ns}건 {rs:+.2f}R{" (표본 적음)" if ns < 100 else ""} · '
            f'포트폴리오 연환산 {s["port"]} — {s["note"]}. 국면별로 설정을 바꾸는 건 5년 교차 검증에서 효과가 없어 '
            f'설정은 그대로예요.</span></div>')


# ---------------------------------------------------------------- v32.4 장기 후보(그림자 기록) — 표시·기록만
LT_TRACK_HOURS = 6


def _lt_worker(job: dict, n: int) -> None:
    """뒤에서 실행: (이번 달 명단이 없으면) 명단 만들기 → 기록·클라우드 저장 → 이후 성과 계산. 화면을 막지 않음."""
    try:
        if job.get("due"):
            cmr.cloud_pull(0)                       # 다른 기기(PC↔폰)가 이번 달 명단을 이미 만들었으면 그걸 씀
            if cmr.longterm_due():
                job["stage"] = "명단"
                res = cmr.longterm_scan(n, progress_cb=lambda k, tot, s_: job.update(done=k, total=tot, cur=s_))
                cmr.record_longterm(res)
                cmr.cloud_sync(force=True)
        job["stage"] = "성과"
        store["lt_track"] = cmr.longterm_tracking()
        job["error"] = None
    except Exception as e:
        job["error"] = f"{type(e).__name__}: {str(e)[:200]}"
    finally:
        job["running"] = False
        job["ended"] = time.time()


def lt_kick() -> None:
    """이번 달 명단이 없거나 성과 계산이 6시간 넘게 지났으면 뒤에서 계산 시작 (실패하면 30분 뒤 다시)."""
    lock = store.setdefault("lt_lock", threading.Lock())
    with lock:
        job = store.get("lt_job") or {}
        if job.get("running") or (job.get("error") and time.time() - job.get("ended", 0) < 1800):
            return
        due = cmr.longterm_due()
        trk = store.get("lt_track")
        n_months = len(cmr.load_longterm_log()["months"])
        stale = (n_months > 0 and (trk is None or cmr.utc_now() - trk["at"] > pd.Timedelta(hours=LT_TRACK_HOURS)
                                   or len(trk.get("rows", [])) != min(n_months, 12)))
        if not due and not stale:
            return
        job = {"running": True, "due": due, "stage": "명단" if due else "성과", "done": 0, "total": 0, "cur": "",
               "error": None, "started": time.time()}
        store["lt_job"] = job
    threading.Thread(target=_lt_worker, args=(job, int(top_n)), daemon=True).start()


def _pct(x, signed: bool = True) -> str:
    return "-" if x is None or (isinstance(x, float) and pd.isna(x)) else (f"{x:+.1%}" if signed else f"{x:.0%}")


def render_longterm_section(setups, watch) -> None:
    lt_kick()
    log = cmr.load_longterm_log()
    cur = log["months"][-1] if log["months"] else None
    job = store.get("lt_job") or {}
    title = "🌱 장기 후보 — 그림자 기록 (추천 아님)" + (f" · {cur['month']} 명단 {len(cur['sel'])}개" if cur else "")
    with st.expander(title):
        st.caption("매달 월봉이 마감되면(한국 1일 09시) 그 뒤 처음 앱을 열 때 **'월봉 수렴 + 긴 바닥'** 코인을 자동으로 골라 "
                   "기록하고, 이후 성과를 쌓아요. **추천 규칙·순위·위험에는 전혀 안 쓰여요** — 이 조건이 진짜인지 실전 기록으로 "
                   "확인하는 용도예요.")
        if job.get("running"):
            if job.get("stage") == "명단":
                st.info(f"⏳ 이번 달 명단 만드는 중 {job.get('done', 0)}/{job.get('total') or '?'} {job.get('cur', '')} — "
                        "코인마다 일봉을 받아서 몇 분 걸려요(처음 한 번은 더 오래). 다른 화면을 봐도 계속 돌아가요.")
            else:
                st.info("⏳ 기록 이후 성과 계산 중...")
        if job.get("error"):
            st.warning(f"계산이 실패했어요: {job['error']} — 30분 뒤 앱을 열면 다시 시도해요.")
        if cur:
            sig_syms = {getattr(s_, "symbol", "") for s_ in setups}
            watch_syms = {w.get("symbol") for w in watch}
            st.markdown(f"**{cur['month']} 명단** — 스캔 코인 {cur.get('n', len(cur['p0']))}개 중 {len(cur['sel'])}개 · "
                        f"기록 {kst(cur['made_at'])} · 기준 가격: {cur.get('price_src', '선물 현재가')}")
            rows = [{"코인": x["s"].split("/")[0], "수렴": _pct(x.get("f1"), False), "고점 후(주)": x.get("wk"),
                     "고점 대비": _pct(x.get("dd")), "150일선": {True: "위", False: "아래"}.get(x.get("a150"), "-"),
                     "90일": _pct(x.get("r90")),
                     "지금 앱": "🔔 신호" if x["s"] in sig_syms else ("알림 대기" if x["s"] in watch_syms else "")}
                    for x in cur["sel"]]
            if rows:
                st.dataframe(pd.DataFrame(rows), hide_index=True, **_WIDE)
            else:
                st.write("이번 달은 조건에 맞는 코인이 없어요.")
            st.caption("수렴 = 최근 3개월 폭 ÷ 최근 12개월 폭(월봉, 작을수록 좁게 뭉침 · 스캔 코인 중 하위 1/3) · 고점 후 = "
                       "Bitget 선물 상장 이후 최고점에서 지난 주 수(상위 1/3) · 고점 대비·150일선·90일 = 기록할 때 기준 · "
                       "'지금 앱' = 지금 추천 목록·알림 목록에 있는지")
            trk = store.get("lt_track")
            if trk and trk.get("rows"):
                st.markdown("**기록 이후 성과** — 기록 시점 가격 → 지금, 같은 비중 · 수수료·펀딩 빼기 전")
                st.dataframe(pd.DataFrame([{
                    "명단": r_["month"], "코인": r_["n_sel"], "명단 그냥 보유": _pct(r_["hold"]),
                    "150일선 위에서만": _pct(r_["ma"]), "스캔 코인 전체": _pct(r_["uni"]), "차이": _pct(r_["diff"]),
                    "앱 신호 R 명단": (f"{r_['sig_in'][1]:+.2f} ({r_['sig_in'][0]}건)" if r_["sig_in"][0] else "-"),
                    "앱 신호 R 나머지": (f"{r_['sig_out'][1]:+.2f} ({r_['sig_out'][0]}건)" if r_["sig_out"][0] else "-")}
                    for r_ in reversed(trk["rows"])]), hide_index=True, **_WIDE)
                st.markdown(f"- {cmr.longterm_judge_text(trk['judge'])}")
                if trk.get("detail"):
                    st.markdown(f"**{trk['rows'][-1]['month']} 명단 코인별**")
                    st.dataframe(pd.DataFrame(trk["detail"]), hide_index=True, **_WIDE)
                st.caption(f"마지막 계산 {kst(trk['at'])} · {LT_TRACK_HOURS}시간마다 다시 계산"
                           + ("" if trk.get("prices_ok") else " · ⚠️ 현재가를 못 받아 수익이 비어 있어요"))
        elif not job.get("running"):
            st.write("아직 명단이 없어요. 앱을 열어 두면 자동으로 만들어요.")
        st.markdown(
            "**왜 추천이 아닌가요?**\n"
            "- 5년 검증에서 이 명단 코인에서 나온 앱 4시간봉 신호는 거래당 R이 나머지의 약 2배였어요. 하지만 매달 같은 수의 "
            "코인을 **무작위로** 골라도 그만큼 나오는 경우가 5~18%라 우연을 배제하지 못했어요.\n"
            "- 10배 이상 오른 코인 7개는 모두 2022~23년 바닥 한 번에서 나왔어요. 사이클 한 번이라 '미리 고르는 법'은 확인하지 못했어요.\n"
            "- 2025-10-10 급락 꼬리가 12개월 폭을 키워서 2026-10 명단까지는 '수렴'이 실제보다 좋아 보이는 코인이 있어요.\n\n"
            "**그래도 쓰고 싶다면** — 명단 코인이라도 **앱 신호가 뜰 때만** 평소 규칙대로 들어가세요. 장기 보유는 아주 소액으로, "
            "150일선 아래로 마감하면 쉬는 쪽으로.\n\n"
            f"**판정 (미리 정함)** — 명단 {cmr.LT_JUDGE_MONTHS}개(1년)가 쌓이면 ① 명단 코인 앱 신호의 거래당 R이 나머지보다 높고"
            f"(명단 쪽 {cmr.LT_JUDGE_MIN_SIG}건 이상) ② 명단 평균이 전체 평균보다 높은 달이 {cmr.LT_JUDGE_MONTHS}달 중 "
            f"{cmr.LT_JUDGE_WIN}달 이상이면 '쓸만한 후보'. 적용 여부는 그때 따로 결정해요.")


def render_held(key: str) -> None:
    """v35.3 📌 보유 포지션 관리표(수동 거래용). 추천대로 들어갔다면 지금 걸어 둘 주문과 할 일."""
    if store["lock"].acquire(timeout=3):   # v35.9: 연구실·내보내기 같은 긴 작업 중이면 기다리지 않고 저장된 기록으로 보여줌
        try:
            store["track_refresh"] = cmr.refresh_tracks()
        except Exception as _e:
            print(f"[warn] 추적 갱신 실패: {_e}")
        finally:
            store["lock"].release()
    rows_ = L.manage_pick(cmr.load_tracks())     # v35.4: 보유·대기 + 최근 36시간 안에 청산·미체결된 것
    if not rows_:
        return
    held = [t for t in rows_ if t["status"] == "보유"]
    live_ = {}
    if held:   # v35.4: 실시간 가격으로 손절선·목표1 도달을 바로 알림(1분에 한 번)
        cache_ = store.get("held_px") or {}
        if cache_.get("at") is None or (cmr.utc_now() - cache_["at"]).total_seconds() > 60:
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    cache_ = {"at": cmr.utc_now(), "px": cmr._last_prices("bitget", sorted({t["symbol"] for t in held}))}
                store["held_px"] = cache_
            except Exception:
                cache_ = {"at": cmr.utc_now(), "px": {}}
                store["held_px"] = cache_      # 실패해도 1분 동안은 다시 묻지 않음
        live_ = cache_.get("px") or {}
    n_open = sum(t["status"] in ("보유", "대기") for t in rows_)
    n_closed = len(rows_) - n_open
    st.markdown(f"#### 📌 포지션 관리 — 보유 {n_open} · 최근 정리 {n_closed}")
    df_all, need, urg = L.manage_table(sorted(rows_, key=lambda x: str(x.get("signal_ts", ""))),
                                       risk_cfg.account_balance, risk_cfg.risk_per_trade_pct, live_)
    df = df_all[[c for c in df_all.columns if not c.startswith("_")]]
    def _sty(row):
        i = row.name
        bg = ("background-color: rgba(220,38,38,.22); font-weight:700" if urg[i] else
              "background-color: rgba(250,204,21,.28); font-weight:700" if need[i] else "")
        dim = "color: rgba(128,128,128,.95)" if bool(df_all["_closed"].iloc[i]) else ""
        return [bg if c == "👉 할 일" else dim for c in row.index]
    def _pl(v):
        return "color:#16a34a;font-weight:700" if isinstance(v, str) and v.startswith("+") else ("color:#dc2626;font-weight:700" if isinstance(v, str) and v.startswith("-") and v != "-" else "")
    try:
        sty = df.style.apply(_sty, axis=1).map(_pl, subset=["손익"])
    except AttributeError:   # 옛 pandas
        sty = df.style.apply(_sty, axis=1).applymap(_pl, subset=["손익"])
    view = st.radio("보기", ["📋 표", "📱 카드", "🔢 엑셀형"], horizontal=True, key=f"held_view_{key}", label_visibility="collapsed")
    if view.startswith("📱"):
        st.markdown(L.manage_cards_html(df_all, need, urg), unsafe_allow_html=True)
    elif view.startswith("🔢"):     # 정렬·CSV 내려받기가 되는 표
        st.dataframe(sty, hide_index=True, **_WIDE)
    else:
        st.markdown(L.manage_table_html(df_all, need, urg), unsafe_allow_html=True)
    chk = max(((t.get("checked", "") or "") for t in held), default="")
    st.caption("빨강 = 바로 할 일 · 노랑 = 할 일 · 회색 = 최근 정리됨(36시간 표시, 할 일 아래) · 손절가 = 지금 걸어 둘 손절 주문 · "
               "예전에 걸어 둔 불타기 역지정가 주문이 있으면 취소하세요(v35.11부터 권하지 않음) · 목표1에 닿으면 손절은 본전 → 그 봉 마감 뒤 추적 손절"
               + (f" · 실시간 가격 {kst(store['held_px']['at'])}" if live_ and store.get("held_px") else "")
               + (f" · 기록 계산 {kst(chk)}" if chk else ""))
    if not held:
        return
    with st.expander("포지션별 자세한 할 일"):
        st.markdown("".join(L.held_detail_html(t_) for t_ in sorted(held, key=lambda x: str(x.get("signal_ts", "")))),
                    unsafe_allow_html=True)
        st.caption("ⓘ " + L.HOLD_EVIDENCE)


def render_today() -> None:
    now_kst = pd.Timestamp.now(tz="UTC").tz_localize(None) + pd.Timedelta(hours=9)
    st.markdown(f"### 📅 {now_kst:%m월 %d일} 오늘의 투자")
    st.caption(f"⏱ 진입 시간: 돌파·되돌림 봉 마감 후 2시간 안(4시간 넘으면 건너뛰기) · 눌림목 8시간 안 · "
               f"빗각·꼬리 그날 21시까지 · 다음 갱신 {kst(cmr.next_candle_close(res_tf))}")
    live_refresh_if_due()
    try:
        render_held("today")          # v35.3: 첫 화면 맨 위에 보유 포지션 관리표
    except Exception as _e:
        st.caption(f"📌 보유 포지션 표시 실패: {type(_e).__name__}: {str(_e)[:120]}")
    r = store["result"]
    with contextlib.redirect_stdout(io.StringIO()):     # v35.11: 엔진과 같은 고르기(코인당 하나 · 보유 중 코인은 칸 안 씀)
        setups, held_sig = cmr.pick_setups(r["all_setups"], risk_cfg)
    _mk = lambda s: L.entry_label(s) == "진입(시장가)"
    ready = sorted([s for s in setups if s.live_status == "ready" or (s.live_status == "chase" and _mk(s))],
                   key=L.sort_key, reverse=True)
    waiting = [s for s in setups if s.live_status == "chase" and not _mk(s)]
    slots = cmr.available_slots(risk_cfg)
    todo = ready[:slots] if slots > 0 and not breaker else []   # v35.9: 손실 한도면 오늘 새 진입 0
    pf = get_portfolio()
    watch = (r.get("filter_stats") or {}).get("watchlist") or []
    sig_notional = sig_risk = 0.0
    ev_now = cmr.active_event()
    for s in todo:
        mult = (getattr(s, "risk_mult", 1.0) or 1.0) * (cmr.EVENT_RISK_MULT if ev_now else 1.0)
        sz = cmr.apply_liquidity_cap(cmr.calculate_position_size(L.market_price(s), s.sl, dataclasses.replace(
            risk_cfg, risk_per_trade_pct=risk_pct * mult)), getattr(s, "vol24h", None))
        sig_notional += sz["notional"]
        sig_risk += sz["risk_amount"]
    port_notional = (pf["gross"] * bal_port) if pf else 0.0
    n_adj = sum(1 for x in (pf or {}).get("rows", []) if x["status"] != "유지")
    gate_txt = ""
    if pf and (pf.get("gate") or {}).get("enabled"):
        gate_txt = (" (🟢 관문 켜짐" if pf["gate"]["on"] else " (🔴 관문 꺼짐") + \
                   (" · 오늘 바뀜)" if pf["gate"].get("changed") else ")")
    lev = (sig_notional + port_notional) / balance if balance else 0.0
    alloc_txt = ((f"신호 매매 계좌 전체 ({bal_sig:,.0f} USDT) 기준 + 추세 포트폴리오 계좌의 {port_alloc}% ({bal_port:,.0f} USDT) 추가"
                  if port_overlay else
                  f"신호 매매 {100 - port_alloc}% ({bal_sig:,.0f} USDT) · 추세 포트폴리오 {port_alloc}% ({bal_port:,.0f} USDT)")
                 if tsm_on else f"신호 매매 100% ({balance:,.0f} USDT) · 추세 포트폴리오 꺼짐")
    n_maj = sum(1 for s in todo if getattr(s, "group", "") == "메이저")
    st.markdown(f'<div class="allot">📋 <b>오늘 할 일</b>: 신규 진입 {len(todo)}건(메이저 {n_maj} · 일반 알트 {len(todo) - n_maj}) · '
                f'지정가 대기 {len(waiting)}건 · '
                f'포트폴리오 조정 {n_adj}건{gate_txt} · 알림 {min(len(watch), 5)}건<br>'
                f'💼 <b>계좌 배분</b>: {alloc_txt}<br>'
                f'📊 <b>전체 노출</b>: 신규 진입 ${sig_notional:,.0f} + 포트폴리오 보유 ${port_notional:,.0f} '
                f'= 계좌의 <b>{lev:.1f}배</b> · 신규 진입이 모두 손절되면 −${sig_risk:,.0f} (계좌의 {sig_risk / balance * 100:.1f}%)'
                f'</div>', unsafe_allow_html=True)
    ph = get_phase()
    if ph:
        st.markdown(phase_html(ph), unsafe_allow_html=True)
    nxt = cmr.next_events(n=3)
    if ev_now:
        st.warning(f"📅 {cmr.event_text(ev_now)} — 신규 진입 위험 ½ · 시장가 자제 · 손절 주문 확인")
    _dt = cmr.fomc_drift_text(r.get("event_drift"))
    if _dt:
        st.caption(_dt)
    if nxt:
        st.caption("📅 다가오는 일정: " + " · ".join(cmr.event_text(x) for x in nxt))
    if lev > 3:
        st.warning(f"전체 노출이 계좌의 {lev:.1f}배예요 — 신규 진입 수를 줄이세요(알트는 같이 움직임).")
    st.markdown("#### ① 오늘 진입할 신호")
    _held_note(held_sig)
    if ready and slots > 0:
        st.caption(f"우선순위 순 · 리스크 한도 안에서 새로 잡을 수 있는 포지션 {slots}개")
        render(ready[:slots])
        if len(ready) > slots:
            st.caption(f"한도 밖 {len(ready) - slots}개는 '📋 추천' 화면에서 참고용으로 볼 수 있어요.")
    elif ready:
        st.warning("진입 신호가 있지만 총 리스크 한도에 도달했어요. 기존 포지션이 정리된 뒤에 검토하세요.")
    else:
        st.write("오늘은 새로 진입할 신호가 없어요." + (f" 지정가 대기 중인 신호 {len(waiting)}개는 '📋 추천' 화면에서 "
                                              "지정가를 걸어두세요." if waiting else ""))
    render_portfolio_section()
    st.markdown("#### ③ 알림 걸어둘 코인")
    watch = (r.get("filter_stats") or {}).get("watchlist") or []
    if watch:
        st.caption("거래소 앱에서 경계 가격에 가격 알림을 걸어두세요. 경계 밖에서 봉이 마감하면 신호로 올라와요.")
        for w in watch[:5]:
            st.markdown(L.watch_line(w), unsafe_allow_html=True)
    else:
        st.write("지금 박스 경계에 붙어 있는 코인이 없어요.")
    st.markdown("#### ④ 체크리스트")
    st.markdown("- 진입했다면 **손절 주문을 거래소에 바로 등록**했나요?\n"
                "- 보유 포지션 수를 설정의 '지금 보유 중인 포지션 수'에 반영했나요?\n"
                "- 어제 청산한 거래를 '📋 추천' 화면 아래 '매매 결과 기록'에 적었나요? (서킷브레이커용)\n"
                "- 자동 방어 경고(⚠️·⏸)가 있으면 그 유형은 비중을 줄이거나 쉬세요.")
    try:
        render_longterm_section(setups, watch)
    except Exception as e:   # 그림자 기록이 화면을 깨뜨리지 않게
        st.caption(f"🌱 장기 후보 표시 실패: {type(e).__name__}: {str(e)[:120]}")
    render_simulator()


fragment = getattr(st, "fragment", None)
if page.endswith("오늘의 투자"):
    render_today()
    if fragment is not None:   # v32.8: 첫 화면도 켜둔 채 봉이 마감되면 자동으로 새로 분석(예전엔 추천 화면에서만 됐음)
        @fragment(run_every=30)
        def _bar_watch() -> None:
            if _needs_page_reload():
                st.rerun()
        _bar_watch()
    st.stop()
if fragment is not None:
    recommendations = fragment(run_every=live_sec)(recommendations)
recommendations()

# ---------------------------------------------------------------- 실전 추천 자동 추적
# v29.6: 화면을 열 때 다른 기기(PC↔폰) 기록을 당겨와 합치고, 진행 중인 기록은 10분마다 다시 계산
with store["lock"]:
    try:
        store["track_refresh"] = cmr.refresh_tracks()
    except Exception as _e:
        print(f"[warn] 추적 갱신 실패: {_e}")
_tracks = cmr.load_tracks()
_held = L.manage_pick(_tracks)        # v35.4: 보유 + 최근 36시간 안에 정리된 것도
if _held:
    try:
        render_held("rec")            # v35.3: 수동 거래용 관리표
    except Exception as _e:
        st.caption(f"📌 보유 포지션 표시 실패: {type(_e).__name__}: {str(_e)[:120]}")
if _tracks:
    with st.expander(f"📈 실전 추천 추적 ({len(_tracks)}건)"):
        st.caption("앱이 낸 추천을 '그대로 모두 진입했다면'으로 가정하고, 이후 실제 완성봉으로 체결·손절·익절 결과를 "
                   "자동 계산해요. 과거 검증이 아니라 지금 시장에서의 성과예요.")
        rows_, notes_ = cmr.tracking_summary(_tracks, cmr.load_lab_reference())
        if rows_:
            st.dataframe(pd.DataFrame(rows_), hide_index=True, **_WIDE)
        for n_ in notes_:
            st.markdown(f"- {n_}")
        # v30.2: 진행 중(대기·보유)은 전부 + 끝난 기록은 최근 30건. 코인 이름으로 찾기 (예전엔 최근 12건만 보여서
        # 그 뒤 추천이 많이 나오면 이미 끝난 기록이 목록에서 밀려 '사라진' 것처럼 보였음)
        q_t = st.text_input("🔍 코인으로 찾기 (예: AVAX) — 비우면 진행 중 전부 + 끝난 최근 30건", key="track_find").strip().upper()
        q_t = q_t.replace("/USDT", "").replace(":USDT", "")
        if q_t:
            show_ = [t for t in _tracks if t["symbol"].split("/")[0] == q_t or q_t in str(t.get("perp", ""))]
        else:
            act_ = [t for t in _tracks if t["status"] in cmr.ACTIVE_TRACK]
            show_ = act_ + [t for t in _tracks if t["status"] not in cmr.ACTIVE_TRACK][-30:]
        show_ = sorted(show_, key=lambda t: str(t["signal_ts"]), reverse=True)
        bar_ = pd.Timedelta(cmr.TIMEFRAME)
        recent = [{"코인": t["symbol"].split("/")[0], "유형": t["family"], "방향": "롱" if t["direction"] == "long" else "숏",
                   "신호 봉 마감(한국)": (pd.Timestamp(t["signal_ts"]) + bar_ + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M"),
                   "상태": t["status"], "R": t.get("R") if t["status"] == "종료" else (
                       round(t["live"]["R_now"], 2) if t.get("live") and t["live"].get("R_now") is not None else None),
                   "청산": t.get("reason", "") + (" · 직접 추가" if t.get("recovered") else ""),
                   "확인": (pd.Timestamp(t["checked"]) + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M") if t.get("checked") else ""}
                  for t in show_]
        if recent:
            st.dataframe(pd.DataFrame(recent), hide_index=True, **_WIDE)
        elif q_t:
            st.warning(f"{q_t}: 추적 기록이 없어요. 아래 '추적에 안 보이는 추천 다시 찾기'로 넣을 수 있어요.")
        st.caption("ⓘ 보유 중인 R은 마지막 4시간봉 종가 기준(아직 안 끝난 값). 'R'·'청산'은 Bitget 선물 완성봉으로 계산하고, "
                   "PC·폰 기록은 클라우드(Gist)로 합쳐요 — 더 진행된 상태(종료 > 보유 > 대기)가 남아요. "
                   "실제 체결 가격·시점과는 조금 다를 수 있어요. '확인 불가' = 오래도록 차트를 받을 수 없어 끝낸 기록.")

# v32.9: 건너뛴 눌림목 그림자 기록 — '건너뛴 게 맞았나' 확인용
_skips = cmr.load_tracks(cmr.SKIP_TRACK_FILE)
if _skips:
    with st.expander(f"⏭ 건너뛴 눌림목 기록 ({len(_skips)}건 · 들어갔다면)"):
        sm_ = cmr.skip_tracking_summary(_skips, _tracks)
        a_, b_ = sm_["skip"], sm_["peer"]
        fmt_ = lambda d: (f"끝남 {d['closed']}건 합 {d['sumR']:+.2f}R" + (f" (평균 {d['avgR']:+.2f}R, 손절 {d['stops']}건)" if d["avgR"] is not None else "")
                          + f" · 보유 {d['open']}건 지금 {d['openR']:+.2f}R")
        st.markdown(f"- **건너뛴 눌림목**: {fmt_(a_)}\n- **같은 기간 추천된 눌림목**: {fmt_(b_)}")
        st.caption("건너뛴 쪽 평균이 추천된 쪽보다 계속 낮으면 규칙이 맞는 거예요. 실전 30건이 쌓이면 다시 판단해요. "
                   "이 기록은 자동 방어·승격·코인당 한 포지션 계산에는 섞지 않아요.")
        bar_s = pd.Timedelta(cmr.TIMEFRAME)
        rows_s = [{"코인": t["symbol"].split("/")[0], "방향": "롱" if t["direction"] == "long" else "숏",
                   "신호 봉 마감(한국)": (pd.Timestamp(t["signal_ts"]) + bar_s + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M"),
                   "상태": t["status"], "R": t.get("R") if t["status"] == "종료" else (
                       round(t["live"]["R_now"], 2) if t.get("live") and t["live"].get("R_now") is not None else None),
                   "청산": t.get("reason", "")}
                  for t in sorted(_skips, key=lambda t: str(t["signal_ts"]), reverse=True)[:60]]
        st.dataframe(pd.DataFrame(rows_s), hide_index=True, **_WIDE)

# v35.5: 🚧 거시 필터로 막힌 신호 기록 — '필터가 없었다면', 진입 대상 아님
_mbs = cmr.load_tracks(cmr.MACRO_TRACK_FILE)
_mbsum = cmr.macro_block_summary(_mbs, _tracks) if _mbs else None
if _mbsum and _mbsum["rows"]:
    with st.expander(f"🚧 거시 필터로 막힌 신호 기록 ({len(_mbsum['rows'])}건 · 들어갔다면)"):
        sm_ = _mbsum
        fmt_ = lambda d: (f"{d['n']}건 · 끝남 {d['closed']}건 합 {d['sumR']:+.2f}R"
                          + (f" (평균 {d['avgR']:+.2f}R, 손절 {d['stops']}건)" if d["avgR"] is not None else "")
                          + f" · 보유 {d['open']}건 지금 {d['openR']:+.2f}R")
        st.markdown(f"- **막힌 신호 전체**: {fmt_(sm_['block'])}\n"
                    f"  - 롱 {fmt_(sm_['long'])}\n  - 숏 {fmt_(sm_['short'])}\n"
                    f"- **'BTC 합의 때만 막기'였다면 풀렸을 신호**: {fmt_(sm_['m3'])}\n"
                    f"- **그래도 막혔을 신호**: {fmt_(sm_['m3_keep'])}\n"
                    f"- **같은 기간 추천된 신호**: {fmt_(sm_['peer'])}")
        st.caption("막힌 쪽 평균이 추천된 쪽보다 계속 낮으면 필터가 맞는 거예요. '풀렸을 신호'가 30건 넘게 쌓여 평균이 플러스면 "
                   "'BTC 합의 때만 막기'를 다시 검토해요(규칙은 사용자 결정으로만 바꿔요). "
                   "BTC 합의 = 롱을 막을 때 BTC 일봉이 50일선 아래, 숏을 막을 때 위. "
                   "흔들림 상위 1/3 눌림목과 이미 포지션이 있는 코인은 필터가 없어도 못 들어갔을 신호라 빼요. 자동 방어·승격·코인당 한 포지션 계산에는 섞지 않아요.")
        bar_m = pd.Timedelta(cmr.TIMEFRAME)
        rows_m = [{"코인": t["symbol"].split("/")[0], "방향": "롱" if t["direction"] == "long" else "숏", "유형": t.get("family", ""),
                   "신호 봉 마감(한국)": (pd.Timestamp(t["signal_ts"]) + bar_m + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M"),
                   "거시 점수": t.get("macro_score"),
                   "BTC 50일선": {True: "위", False: "아래"}.get(t.get("btc_up50"), "-"),
                   "BTC 합의면": "풀림" if t.get("m3_release") else ("막힘" if t.get("btc_up50") is not None else "-"),
                   "상태": t["status"], "R": t.get("R") if t["status"] == "종료" else (
                       round(t["live"]["R_now"], 2) if t.get("live") and t["live"].get("R_now") is not None else None),
                   "청산": t.get("reason", "")}
                  for t in sorted(_mbsum["rows"], key=lambda t: str(t["signal_ts"]), reverse=True)[:60]]
        st.dataframe(pd.DataFrame(rows_m), hide_index=True, **_WIDE)

# v33: 👻 그림자 기록 — 스프링(박스 상단 확인) · 20/50 눌림 재교차, 진입 대상 아님
_shadows = cmr.load_tracks(cmr.SHADOW_TRACK_FILE)
with st.expander(f"👻 그림자 기록 ({len(_shadows)}건 · 스프링 · 20/50 재교차 · 들어갔다면)"):
    if not _shadows:
        st.caption("아직 기록이 없어요. 분석을 실행하면 최근 3일 신호부터 쌓여요.")
    else:
        sm_sh = cmr.shadow_tracking_summary(_shadows)
        ref_ = {"스프링": "과거 재구성 거래당 +0.16R(2021~23) · +0.19R(2024~)", "20/50 재교차": "과거 재구성 거래당 +0.29R(2021~23) · +0.19R(2024~)"}
        lines_ = []
        for fam_, d_ in sm_sh.items():
            body_ = (f"끝남 {d_['closed']}/{cmr.SHADOW_DECIDE_N}건 합 {d_['sumR']:+.2f}R"
                     + (f" (평균 {d_['avgR']:+.2f}R, 승률 {d_['win']:.0%}, 손절 {d_['stops']}건)" if d_["avgR"] is not None else "")
                     + f" · 보유 {d_['open']}건 지금 {d_['openR']:+.2f}R · 롱 {d_['long']} 숏 {d_['short']}")
            if d_["decision"]:
                body_ += f" → **{d_['decision']}**"
            lines_.append(f"- **{fam_}**: {body_}  \n  <span style='font-size:0.8em;color:#888'>{ref_[fam_]}</span>")
        st.markdown("\n".join(lines_), unsafe_allow_html=True)
        st.caption("판단 기준(미리 정함): 유형별로 끝난 기록이 30건 쌓였을 때 평균 R이 0보다 크면 '위험 ¼ 시험 운용' 제안, "
                   "0 이하면 기록 중단 제안. 이 기록은 실전 추천·자동 방어·승격·코인당 한 포지션 계산에 섞지 않아요"
                   "(그림자끼리는 유형별로 코인당 한 포지션).")
        bar_h = pd.Timedelta(cmr.TIMEFRAME)
        rows_h = [{"유형": t.get("family", ""), "코인": t["symbol"].split("/")[0], "방향": "롱" if t["direction"] == "long" else "숏",
                   "신호 봉 마감(한국)": (pd.Timestamp(t["signal_ts"]) + bar_h + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M"),
                   "상태": t["status"], "R": t.get("R") if t["status"] == "종료" else (
                       round(t["live"]["R_now"], 2) if t.get("live") and t["live"].get("R_now") is not None else None),
                   "청산": t.get("reason", "")}
                  for t in sorted(_shadows, key=lambda t: str(t["signal_ts"]), reverse=True)[:80]]
        st.dataframe(pd.DataFrame(rows_h), hide_index=True, **_WIDE)

# v35: 💸 펀딩 쏠림 실전 기록 — 쏠림(위험 ½) 추천과 나머지의 실전 성적을 따로 보여 줌
if getattr(cmr, "FUNDING_CROWD", False):
    _ft = [t for t in cmr.load_tracks() if "funding_crowd" in t]
    _fc = [t for t in _ft if t.get("funding_crowd")]
    with st.expander(f"💸 펀딩 쏠림 실전 기록 (쏠림 {len(_fc)}건 / v35 이후 {len(_ft)}건)"):
        if not _ft:
            st.caption("v35 이후 새 추천부터 신호 봉 마감까지 최근 3일 펀딩 평균을 함께 저장해요. 쏠림 = 롱인데 연 +20% 초과, 숏인데 연 −20% 미만.")
        else:
            def _fsum(xs):
                done = [x["R"] for x in xs if x.get("status") == "종료" and x.get("R") is not None]
                return f"{len(xs)}건(끝남 {len(done)}건" + (f", 평균 {sum(done) / len(done):+.2f}R)" if done else ")")
            st.markdown(f"쏠림 **{_fsum(_fc)}** · 쏠리지 않음 {_fsum([t for t in _ft if not t.get('funding_crowd')])}")
            st.caption("5년 검증(Binance 펀딩, v34 3종): 쏠림 2021~23 −0.37R · 2024~ +0.05R, 쏠리지 않음 +0.47R · +0.42R. "
                       "실전 숫자는 건수가 적을 때 크게 흔들리니 참고만 하세요. 진입 대상 아님.")
            bar_f = pd.Timedelta(cmr.TIMEFRAME)
            rows_f = [{"코인": t["symbol"].split("/")[0], "방향": "롱" if t["direction"] == "long" else "숏",
                       "신호 봉 마감(한국)": (pd.Timestamp(t["signal_ts"]) + bar_f + pd.Timedelta(hours=9)).strftime("%m-%d %H:%M"),
                       "개미 쏠림(내 방향)": (f"{t['crowd_z']:+.2f}" if t.get("crowd_z") is not None else "—"),
                       "3일 펀딩(연)": (f"{t['funding_f3'] * 100:+.0f}%" if t.get("funding_f3") is not None else "—"),
                       "쏠림": "예" if t.get("funding_crowd") else "", "상태": t["status"],
                       "R": t.get("R") if t["status"] == "종료" else None}
                      for t in sorted(_ft, key=lambda t: str(t["signal_ts"]), reverse=True)[:60]]
            st.dataframe(pd.DataFrame(rows_f), hide_index=True, **_WIDE)

# v35.1: 🔄 30일 되돌림 전진 시험 — 규칙을 고정해 두고 앞으로의 결과로만 판정 (기록·표시만, 매매에 안 씀)
with st.expander("🔄 30일 되돌림 전진 시험 (기록만 · 매매에 안 씀)"):
    st.caption("ETF 이후 2024년엔 '지난 30일 흐름과 다음 30일 흐름이 반대'였지만 2025~26년엔 사라졌어요. 과거 자료로는 판단이 안 돼서 "
               f"규칙을 고정해 두고 {cmr.REVERSAL_START}부터 매주 일요일(UTC) 기준으로 코인 10개({', '.join(cmr.REVERSAL_COINS)})의 결과만 모아 판정해요. "
               f"판정: 기준일 {cmr.REVERSAL_WEEKS}개 결과가 다 나오면 한 번 — 합친 순위상관 ≤ {cmr.REVERSAL_IC_MAX} 이고 음수 코인 "
               f"{cmr.REVERSAL_NEG_COINS}개 이상이면 '되돌림 확인'(그때 매매 규칙 후보로 따로 검증).")
    _rk = "rev_" + str(cmr.utc_now().date())
    if st.button("현황 계산", key="rev_btn") or _rk in st.session_state:
        try:
            if _rk not in st.session_state:
                with st.spinner("Bitget 일봉 받는 중…"):
                    st.session_state[_rk] = cmr.reversal_forward_stats(cmr.EXCHANGES[0] if cmr.EXCHANGES else "bitget")
            _rv = st.session_state[_rk]
            if _rv["n_done"] == 0:
                st.info(f"아직 결과가 나온 기록이 없어요. 첫 결과는 {_rv['first_result_at'].date()} 이후, 판정은 {_rv['verdict_at'].date()} 이후예요.")
            else:
                _ic = "—" if _rv["ic"] is None else f"{_rv['ic']:+.2f}"
                _hit = "—" if _rv["hit"] is None else f"{_rv['hit']:.0%}"
                st.markdown(f"**{_rv['status']}** · 결과 나온 기준일 {_rv['weeks_done']}/{cmr.REVERSAL_WEEKS}주 · 기록 {_rv['n_done']}개 · "
                            f"합친 순위상관 {_ic} · 음수 코인 {_rv['neg_coins']}개 · 되돌림 적중 {_hit} · 판정 {_rv['verdict_at'].date()} 이후")
                st.caption("판정 전 숫자는 참고만 하세요(독립 30일 구간이 적어 크게 흔들려요).")
            if _rv["rows"]:
                _df_rv = pd.DataFrame([{"기준일": r["base"].strftime("%Y-%m-%d"), "코인": r["coin"], "지난 30일": f"{(math.exp(r['past']) - 1) * 100:+.1f}%",
                                        "다음 30일": ("—" if r["next"] is None else f"{(math.exp(r['next']) - 1) * 100:+.1f}%")}
                                       for r in sorted(_rv["rows"], key=lambda r: (r["base"], r["coin"]), reverse=True)[:40]])
                st.dataframe(_df_rv, hide_index=True, **_WIDE)
            if _rv["missing"]:
                st.caption("Bitget에서 못 받은 코인: " + ", ".join(_rv["missing"]))
        except Exception as e:
            st.warning(f"되돌림 기록 계산 실패: {e}")

# v34: 🔁 청산 변경 확인 — 같은 추천을 옛 청산(v33)으로 했다면, 짝지어 100건에서 한 번 판단
if getattr(cmr, "OLD_EXIT_ON", False):
    _olds = cmr.load_tracks(cmr.OLD_EXIT_TRACK_FILE)
    _oe = cmr.old_exit_summary(cmr.load_tracks(), _olds)
    with st.expander(f"🔁 v34 청산 변경 확인 ({_oe['n']}/{_oe['need']}건 · 옛 청산이었다면)"):
        if not _olds:
            st.caption("아직 기록이 없어요. v34 이후 새 추천부터 옛 청산(손절폭·목표1 원래대로, 추적 1/0.75 ATR, 보유 60봉) 결과를 함께 쌓아요.")
        else:
            if _oe["n"]:
                st.markdown(f"끝난 짝 **{_oe['n']}건**: 새 청산 평균 **{_oe['new_avg']:+.2f}R** · 옛 청산 평균 {_oe['old_avg']:+.2f}R · "
                            f"차이 **{_oe['diff']:+.2f}R/거래**" + (f" → **{_oe['decision']}**" if _oe["decision"] else "")
                            + f"  \n유형별: " + " · ".join(f"{f} {n}건" + (f" {d:+.2f}R" if d is not None else "")
                                                         for f, (n, d) in _oe["by_family"].items()))
            st.caption(f"옛 청산 기록 중 보유 {_oe['open_old']}건. 판단(미리 정함): 짝 {_oe['need']}건이 쌓이면 한 번만 봐서 새 청산이 "
                       f"거래당 {abs(cmr.OLD_EXIT_REVERT_R):.2f}R 넘게 뒤처지면 '되돌리기 제안', 아니면 유지. 그 전에는 흔들림이 커서"
                       "(30건이면 진짜로 나아도 나빠 보일 확률 약 35%) 숫자만 보고 바꾸지 않아요. 진입 대상 아님.")

# v30.2: 추천받아 들어갔는데 추적에 안 보일 때 — 최근 3일 신호를 지금 규칙으로 다시 찾아 넣기
with st.expander("🔧 추적에 안 보이는 추천 다시 찾기"):
    st.caption("들어간 코인 이름을 넣으면, 최근 3일(4시간봉 18개) 안에 켜둔 매매법 규칙으로 나왔던 신호를 Bitget 선물 차트로 다시 찾아요. "
               "그때의 거시 필터·동시 추천 개수 제한은 다시 확인하지 않으니, 실제로 받은 추천과 같은 줄(시각·방향)을 골라 넣으세요.")
    rq_ = st.text_input("코인 (예: AVAX)", key="recover_q").strip().upper().replace("/USDT", "").replace(":USDT", "")
    ss_ = st.session_state
    if ss_.get("recover_msg"):
        st.success(ss_.pop("recover_msg"))
    if rq_ and st.button("🔎 최근 신호 찾기", key="recover_go"):
        with store["lock"]:
            buf_ = io.StringIO()
            try:
                with contextlib.redirect_stdout(buf_):
                    ss_["recover_hits"] = cmr.find_recent_signals(rq_)
                ss_["recover_q_done"] = rq_
            except Exception:
                ss_["recover_hits"], ss_["recover_q_done"] = [], rq_
                st.code(traceback.format_exc(), language=None)
    if ss_.get("recover_q_done") == rq_ and rq_:
        hits_ = ss_.get("recover_hits") or []
        if not hits_:
            st.info(f"{rq_}: 최근 3일 안에 켜둔 매매법 규칙의 신호가 없어요. 코인 이름이나 켜둔 신호 유형을 확인해 주세요.")
        for k_, h_ in enumerate(hits_):
            m_ = h_.get("mult") or 1
            c1_, c2_ = st.columns([4, 1])
            c1_.markdown(f"**{h_['symbol'].split('/')[0]}** · {h_['family']} · {'롱' if h_['direction'] == 'long' else '숏'} · "
                         f"신호 봉 마감 {h_['close_kst']} · 진입 {L.fmt_price(h_['entry'] * m_)} · 손절 {L.fmt_price(h_['sl'] * m_)} · "
                         f"목표1 {L.fmt_price(h_['tp1'] * m_)}")
            if c2_.button("추적에 넣기", key=f"recover_add_{k_}"):
                with store["lock"]:
                    msg_ = cmr.add_recovered_track(h_)
                ss_["recover_msg"] = f"{h_['symbol'].split('/')[0]} {h_['close_kst']}: {msg_}"
                st.rerun()

# ---------------------------------------------------------------- 부가 기능
with st.expander("📖 용어 / 사용법"):
    st.markdown(
        "- **진입(지정가)**: 이 가격에 지정가 주문을 걸어요. 시장가로 쫓아 들어가지 않는 게 핵심입니다.\n"
        "- **손절**: 이 가격에 닿으면 무조건 정리. 수량은 '손절 가격까지의 손실이 계좌의 리스크 %'가 되도록 계산돼 있어요(수수료·미끄러짐을 더한 실제 손실은 평균 약 1.08배).\n"
        "- **청산 계획(v29)**: 목표1(추적 시작)에 닿아도 팔지 않고 손절을 진입가로 올림 → 이후 최고가(롱)·최저가(숏)에서 "
        "카드에 적힌 폭(v34: 세 유형 모두 0.5 ATR)만큼 되돌리면 전량 정리. 최대 보유 박스 돌파·되돌림 10일(60봉), 눌림목 20일(120봉). "
        "진입 직후 손절 주문과 트레일링 주문(활성화 가격 = 목표1, 되돌림 % = 카드 값)을 함께 걸어두면 돼요 — "
        "봉 마감마다 손절을 손으로 옮기는 것과 결과가 비슷했어요(15분봉 5년 시험).\n"
        "- **🔧 v34 청산 조율**: 박스 돌파·되돌림·눌림목의 손절폭은 예전의 0.75배, 목표1(추적 시작)은 돌파·눌림목 1.5배 멀리·되돌림 0.75배 가깝게, "
        "추적 0.5 ATR. 5년 검증에서 거래당 수익이 커진 대신 이기는 비율은 4건 중 1건 정도로 줄고 연패가 길어져요. "
        "같은 위험이면 손절이 가까워 수량이 약 1.33배예요. 옛 청산이었다면 어땠을지 뒤에서 같이 기록해 100건에서 한 번 비교해요.\n"
        "- **🔁 돌파 후 되돌림**: v35.2부터 켈리 비중 1.39배(예전 '실전 30건까지 절반'은 없앰). **📈 추세 눌림목**: 위험 ½ 고정 × 켈리 0.93.\n"
        "- **🧪 빗각 지지(v31 시험 운용)**: 일봉에서 큰 저점 → 가장 큰 양봉 고가로 각도를 잡고, 그 각도를 이후 주요 꼭짓점 6곳에 평행 복사한 선에 "
        "닿고 위에서 마감(200일선 위)하면 09시 시장가 롱. 손절 = 진입가 − 2 일봉 ATR, 목표 5R 뒤 1.5 ATR 추적, 최대 30일. 위험 ¼로 시작, "
        "실전 30건 평균이 플러스면 0.5배로 승격. v31.1: 사용자 결정으로 BTC 대상승 국면일 때만(항상 켬).\n"
        "- **🧪 아래꼬리 연속(v32 시험 운용)**: 일봉 아래꼬리(시가·종가 중 낮은 값 − 저가)가 그 봉 ATR의 0.5배 이상이고 위꼬리보다 긴 봉이 "
        "정확히 2번째 연속으로 마감 + BTC 일봉 종가가 200일 평균 위 + 코인 종가가 EMA20 위면 09시 시장가 롱(3번째 연속은 신호 아님). "
        "손절 = 진입가 − 2 일봉 ATR, 목표 5R 뒤 3 ATR(4시간봉) 추적, 최대 30일. 5년 사전 기준을 모두 통과했지만 새 매매법이라 위험 ¼로 시작, "
        "실전 30건 평균이 플러스면 0.5배로 승격.\n"
        "- **⚖️ 유형별 켈리 비중(v35.2)**: 매매법마다 '평균 R ÷ R 흔들림'에 맞춰 위험 비중을 줌 — 돌파 후 되돌림 1.39배 · 박스 돌파 1.05배 · "
        "추세 눌림목 0.93배(고정 ½ 위에 곱함). 비중은 다른 자료(Binance 현물 5년)에서 구해 Bitget에 적용(과적합 방지). 같은 낙폭에서 연수익이 "
        "8칸(두 자료 × 두 사이클 × 전 신호·수동) 모두 높았고 별도 검토자도 같은 결과(Bitget 2024~ +149→+162%). 되돌림의 '실전 30건 전 절반'은 없앰.\n"
        "- **🪜 간단 추천 카드(v35.3)**: 손절·진입(수량)·목표1을 가격 순서대로(진입가 대비 %·손익 금액), 그 아래 '목표1 닿으면 할 일' 한 줄과 "
        "명목·레버리지·기한 한 줄, 주의는 짧은 표시(빨강 = 꼭 확인). 주문 순서·규칙·자세한 주의는 'ⓘ 자세히'를 눌러 보기.\n"
        "- **📌 보유 포지션 관리(v35.3)**: 첫 화면 맨 위와 추천 화면에. 📱 카드/📋 표로 바꿔 보기 — 👉 지금 할 일(노란색 = 할 일 있음), "
        "🛑 지금 걸어 둘 손절 주문(지금가 대비 거리), 🎯 목표1, 진입→지금, 수량, ⏱ 기한.\n"
        "- **🔄 30일 되돌림 전진 시험(v35.1)**: ETF 이후 '지난 30일과 다음 30일이 반대로 움직이는지'를 2026-11-22부터 매주 코인 10개로 기록해 "
        "2027-06-16 이후 한 번 판정(규칙 고정). 기록·표시만, 매매에 안 씀. 펼침에서 '현황 계산'을 누르면 Bitget 일봉으로 계산.\n"
        "- **BTC 매매 제외 이유**: 지금 3종 매매법을 BTC에도 적용해 5년 시험한 결과 BTC 거래 자체는 플러스(2021~23 +0.09R, 2024~ +0.64R)였지만 "
        "계좌에 더하면 성장이 줄고(연 +57→+54%, +109→+93%) 2024~ 최대 낙폭이 −27.6→−35.2%로 깊어져 넣지 않음(동시 보유 자리를 차지하고 알트와 함께 움직임).\n"
        "- **💸 펀딩 쏠림 위험 ½(v35)**: 신호 봉 마감까지 그 코인 Bitget 펀딩의 최근 3일 평균(8시간 기준으로 맞춰 연환산)이 "
        "롱인데 +20% 초과, 숏인데 −20% 미만이면 신규 진입 위험 ½. 남들이 이미 같은 쪽에 빚을 내 몰려 있으면 털리기 쉬움. "
        "5년 검증(v34 3종 2,297건)에서 쏠림 거래 2021~23 −0.37R · 2024~ +0.05R(쏠리지 않음 +0.47R · +0.42R), 별도 검토자 재계산도 같은 판정. "
        "예전 '현재 펀딩 연 20% 넘으면 제외'를 이것으로 바꿈(빼는 것보다 ½이 계좌 결과가 안정적). 같이 시험한 미결제약정 급증·CPI/FOMC 24시간 전 진입은 "
        "통과 못 해 넣지 않음.\n"
        "- **🗓 일요일 진입(v32.1)**: 박스 돌파·돌파 후 되돌림·추세 눌림목 신호의 봉이 일요일(한국 시각)에 마감하면 위험 ½로 계산. "
        "5년 검증에서 일요일 진입만 3자료·두 사이클 모두 거래당 손해(손절 72~76%, 다른 날 56~58%). 사용자 결정으로 적용.\n"
        "- **💧 거래대금 적음 위험 ½(v35.12)**: 24시간 Bitget 선물 거래대금이 300만$ 미만이면 신규 진입 위험 ½. 수익을 늘리는 규칙이 아니라 "
        "급등락·체결 오차에 대한 보험이에요(같은 낙폭 연수익은 4칸 중 3칸에서 조금 낮아짐). 사용자 결정으로 적용.\n"
        "- **🌊 시장 출렁임 위험 ½(v32.6)**: 스캔한 코인들의 4시간봉 Choppiness Index(28봉) 중앙값이 52를 넘으면 "
        "박스 돌파·돌파 후 되돌림·추세 눌림목 신규 진입 위험 ½. 5년 3자료 교차 검증에서 같은 낙폭 연수익이 전 신호 6/6·수동 6/6 높고 "
        "(평균 +52%p·+21%p) 무작위 대조 20번을 모두 이김. 결과를 본 뒤 고른 기간이라 사용자 결정으로 적용.\n"
        "- **📐 FOMC 선반영 참고(v32.3)**: FOMC 발표 3일 전부터 발표 뒤 24시간까지, 발표 전 3일 알트·BTC 수익률과 "
        "과거 경향을 보여 줘요. 5년 FOMC 40회에서 알트가 3일 오른 채 발표를 맞으면 14회 중 11회 발표 뒤 24시간 내렸고, "
        "내린 채 맞으면 26회 중 20회 올랐어요(판단 기준 = 발표 전 마지막 09·13·17·21시 마감 봉). BTC·ETH는 약하고 CPI·실적엔 없음. "
        "사전 기준을 다 통과한 규칙이 아니라 추천·리스크엔 반영하지 않는 참고 표시예요.\n"
        "- **🧭 시장 국면**: BTC 일봉이 200일 평균 위·아래인지와 60일 수익률(±20%)로 나눈 4가지. 5년 검증에서 국면마다 설정을 "
        "바꾸는 건 효과가 없어 표시만 해요(국면별 과거 성과 참고용). 예외: 🧪 빗각 지지는 사용자 결정으로 대상승일 때만.\n"
        "- **손익비**: (목표1까지 거리) ÷ (손절까지 거리).\n"
        "- **상태**: ✅ 진입가 근처 / ⏳ 추격 구간(대기) / ❌ 무효(손절선을 먼저 넘음) / ⌛ 놓침(목표1에 먼저 닿음). "
        "가격만 자동 갱신하고, 신호 자체는 봉 마감 때만 새로 계산해요.\n"
        "- **총 리스크 상한**: 보유 포지션과 새 진입을 합쳐 한꺼번에 손절돼도 이 % 이상 잃지 않도록 진입 수를 제한해요.\n"
        "- **↔ 시장 역행**: 시장 전체 방향과 반대로 가는 코인. 개별적으로는 근거가 있지만 거시 흐름을 거스르니 비중을 작게.\n"
        "- **레버리지 상한 가이드**: 청산가가 손절가보다 훨씬 멀리 있도록 잡은 상한(최대 10배, 격리마진 기준).\n"
        "- **🎯 매물대 겹침 / 🩸 유동성 스윕**: 신뢰도를 높여주는 보조 근거예요."
    )

with st.expander("📝 매매 결과 기록 (서킷브레이커용)"):
    st.caption("하루 손실 5% / 주간 10%를 넘으면 신규 추천을 자동 중단합니다. "
               "※ Streamlit Cloud에서는 앱이 재시작되면 기록이 초기화될 수 있어요.")
    lc1, lc2 = st.columns(2)
    pnl = lc1.number_input("손익 (USDT, 손실은 음수)", value=0.0, step=1.0, key="pnl_in")
    sym_in = lc2.text_input("코인 (선택)", key="pnl_sym")
    if st.button("기록 저장"):
        cmr.log_trade_result(float(pnl), sym_in)
        st.success("저장했어요.")
        st.rerun()

fs = res.get("filter_stats") or {}
if fs.get("universe"):
    with st.expander(f"🧮 필터 통과 현황 · PC·폰 비교 ({fs.get('universe', 0)}개 → {fs.get('passed', 0)}개)"):
        fp_ = fs.get("fingerprint") or {}
        if fp_:
            st.markdown("**비교용 지문** — PC와 폰 결과가 다르면 이 줄부터 같은지 보세요 (기준 봉 시각·코인 수·신호 유형·자동 방어)")
            st.caption(f"분석 시각 {kst(res['asof_utc'])} · " + " · ".join(f"{k} {v}" for k, v in fp_.items()))
        cs_ = fs.get("coin_status") or {}
        if cs_:
            q_ = st.text_input("🔍 코인 찾기 — 다른 기기에서 추천된 코인 이름을 넣으면 여기서 왜 안 나왔는지 보여줘요 (예: SOL)",
                               key="coin_find").strip().upper().replace("/USDT", "").replace(":USDT", "")
            if q_:
                hits = [(s_, d_) for s_, d_ in cs_.items()
                        if s_.split("/")[0] == q_ or d_.get("perp", "").split("/")[0] == q_]
                if not hits:
                    st.warning(f"{q_}: 이번 스캔 코인 목록({len(cs_)}개)에 없어요 — 거래대금 순위 밖이거나 Bitget 선물이 없는 코인이에요. "
                               "다른 기기에서 나왔다면 그쪽 '스캔 코인 수'가 더 크거나 순위 기준이 다른 거예요(위 지문 확인).")
                for s_, d_ in hits:
                    live_ = [x for x in res.get("setups", []) if x.symbol == s_]
                    st.info(f"**{s_.split('/')[0]}** · 거래대금 순위 {d_['rank']}위 · {d_['status']}"
                            + (f" → {d_['final']}" if d_.get("final") else "")
                            + (" · 지금 상태: " + ", ".join(" ".join(L.STATUS_INFO.get(x.live_status, ("", x.live_status)))
                                                         for x in live_) if live_ else ""))
        st.caption("각 조건에서 몇 개가 걸러졌는지예요. 한 조건이 거의 다 걸러내거나 아무것도 못 거르면 기준 점검이 필요해요.")
        if fs.get("universe_diag"):
            st.caption("스캔 대상: " + ", ".join(f"{k} {v}" for k, v in fs["universe_diag"].items()))
        rows = sorted((fs.get("rejects") or {}).items(), key=lambda kv: -kv[1])
        if rows:
            st.table(pd.DataFrame([{"제외 사유": cmr.REJECT_LABELS.get(k, k), "코인 수": v} for k, v in rows]))

if store["log"].strip() or store.get("live_log", "").strip():
    with st.expander("🔍 분석 로그"):
        st.code((store["log"] + "\n" + store.get("live_log", "")).strip(), language=None)

st.caption("⚠️ 참고용 정보이며 수익을 보장하지 않습니다. 손절은 반드시 지키고, 감당 가능한 금액만 사용하세요.")
