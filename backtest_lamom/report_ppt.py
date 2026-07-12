"""LA-MOM / OR-REV 백테스트 결과 → PPT 보고서 (02_maxV2 스타일)."""

from __future__ import annotations

import os
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as mticker
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Inches, Pt

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

FONT = "맑은 고딕"
NAVY = RGBColor(0x1F, 0x2A, 0x44)
BLUE = RGBColor(0x2E, 0x5B, 0xFF)
GRAY = RGBColor(0x60, 0x66, 0x72)
LIGHT = RGBColor(0xF2, 0xF4, 0xF8)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

CHART_DIR = Path(__file__).resolve().parent / "_ppt_charts"
SLIDE_W = Inches(13.333)
SLIDE_H = Inches(7.5)


def _eok(won: float) -> float:
    return won / 1e8


def resolve_out_path(name: str) -> Path:
    candidates = [
        Path(os.path.expanduser("~")) / "Desktop",
        Path(os.path.expanduser("~")) / "OneDrive" / "Desktop",
        Path(os.path.expanduser("~")) / "바탕 화면",
    ]
    for d in candidates:
        if d.exists():
            return d / name
    return Path(__file__).resolve().parent / "output" / name


def make_charts(res: dict, tag: str = "") -> dict[str, Path]:
    CHART_DIR.mkdir(exist_ok=True)
    paths: dict[str, Path] = {}
    sfx = f"_{tag}" if tag else ""

    eq = res.get("equity_curve") or []
    if eq:
        dates = [__import__("pandas").Timestamp(r["date"]) for r in eq]
        vals = [_eok(r["bankroll"]) for r in eq]
        fig, ax = plt.subplots(figsize=(10.5, 5.2), dpi=150)
        ax.plot(dates, vals, color="#2E5BFF", lw=2.2)
        ax.fill_between(dates, vals, color="#2E5BFF", alpha=0.08)
        ax.set_yscale("log")
        ax.set_title("뱅크롤 성장 곡선 (청산 후·매수 전, 로그)", fontsize=15, weight="bold")
        ax.set_ylabel("뱅크롤 (억원)")
        ax.grid(True, which="both", ls="--", alpha=0.3)
        ax.yaxis.set_major_formatter(mticker.FuncFormatter(lambda x, _: f"{x:,.0f}"))
        fig.autofmt_xdate()
        fig.tight_layout()
        p1 = CHART_DIR / f"chart_growth{sfx}.png"
        fig.savefig(p1)
        plt.close(fig)
        paths["growth"] = p1

    yr = res.get("yearly") or []
    if yr:
        years = [str(r["year"]) for r in yr]
        rets = [r["return_pct"] for r in yr]
        fig, ax = plt.subplots(figsize=(6.2, 5.0), dpi=150)
        palette = ["#2E5BFF", "#1B9E5A", "#D1A33A", "#8E44AD", "#E0663A", "#3AA0C0", "#C0405A"]
        colors = [palette[i % len(palette)] for i in range(len(years))]
        bars = ax.bar(years, rets, color=colors)
        ax.set_title("년도별 수익률", fontsize=15, weight="bold")
        ax.set_ylabel("수익률 (%)")
        ax.grid(True, axis="y", ls="--", alpha=0.3)
        for b, v in zip(bars, rets):
            ax.text(
                b.get_x() + b.get_width() / 2,
                v,
                f"{v:+,.0f}%",
                ha="center",
                va="bottom" if v >= 0 else "top",
                fontsize=11,
                weight="bold",
            )
        ax.margins(y=0.15)
        fig.tight_layout()
        p2 = CHART_DIR / f"chart_yearly{sfx}.png"
        fig.savefig(p2)
        plt.close(fig)
        paths["yearly"] = p2

    fx, bk = res.get("fixed") or {}, res.get("bankroll") or {}
    if fx and bk:
        fig, (axL, axR) = plt.subplots(1, 2, figsize=(9.6, 4.6), dpi=150)
        axL.bar(["고정 1천만원", "뱅크롤 복리"], [fx["trades"], bk["trades"]], color=["#9AA6C0", "#2E5BFF"])
        axL.set_title("체결 매매 건수", fontsize=13, weight="bold")
        for i, v in enumerate([fx["trades"], bk["trades"]]):
            axL.text(i, v, f"{v:,}", ha="center", va="bottom", fontsize=11, weight="bold")
        axL.grid(True, axis="y", ls="--", alpha=0.3)
        axL.margins(y=0.15)
        axR.bar(["고정 1천만원", "뱅크롤 복리"], [fx["win_rate"], bk["win_rate"]], color=["#9AA6C0", "#1B9E5A"])
        axR.set_title("승률 (%)", fontsize=13, weight="bold")
        axR.set_ylim(0, 100)
        for i, v in enumerate([fx["win_rate"], bk["win_rate"]]):
            axR.text(i, v, f"{v:.2f}%", ha="center", va="bottom", fontsize=11, weight="bold")
        axR.grid(True, axis="y", ls="--", alpha=0.3)
        fig.suptitle("고정 1천만원 vs 뱅크롤 복리", fontsize=15, weight="bold")
        fig.tight_layout()
        p3 = CHART_DIR / f"chart_compare{sfx}.png"
        fig.savefig(p3)
        plt.close(fig)
        paths["compare"] = p3

    return paths


def _blank(prs: Presentation):
    return prs.slides.add_slide(prs.slide_layouts[6])


def _bg(slide, color: RGBColor) -> None:
    fill = slide.background.fill
    fill.solid()
    fill.fore_color.rgb = color


def _box(slide, x, y, w, h, text, size, *, color=NAVY, bold=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP):
    tb = slide.shapes.add_textbox(x, y, w, h)
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for i, line in enumerate(lines):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        r = p.add_run()
        r.text = line
        r.font.size = Pt(size)
        r.font.bold = bold
        r.font.name = FONT
        r.font.color.rgb = color
    return tb


def _accent_bar(slide, y=Inches(1.15)):
    bar = slide.shapes.add_shape(1, Inches(0.6), y, Inches(2.2), Pt(5))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()


def _title(slide, text):
    _box(slide, Inches(0.6), Inches(0.45), Inches(12), Inches(0.8), text, 30, color=NAVY, bold=True)
    _accent_bar(slide)


def _table(slide, x, y, w, rows: list[list[str]], *, col_w=None, header=True, font_size=14, highlight_rows=None, row_h=0.45):
    highlight_rows = highlight_rows or {}
    n_r, n_c = len(rows), len(rows[0])
    h = Inches(row_h * n_r)
    gtbl = slide.shapes.add_table(n_r, n_c, x, y, w, h).table
    if col_w:
        for ci, cw in enumerate(col_w):
            gtbl.columns[ci].width = cw
    for ri, row in enumerate(rows):
        gtbl.rows[ri].height = Inches(row_h)
        for ci, val in enumerate(row):
            cell = gtbl.cell(ri, ci)
            cell.margin_top = Pt(2)
            cell.margin_bottom = Pt(2)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if ci == 0 else PP_ALIGN.RIGHT
            r = p.add_run()
            r.text = str(val)
            r.font.name = FONT
            r.font.size = Pt(font_size)
            if header and ri == 0:
                cell.fill.solid()
                cell.fill.fore_color.rgb = NAVY
                r.font.color.rgb = WHITE
                r.font.bold = True
            elif ri in highlight_rows:
                cell.fill.solid()
                cell.fill.fore_color.rgb = highlight_rows[ri]
                r.font.bold = True
                r.font.color.rgb = NAVY
            else:
                cell.fill.solid()
                cell.fill.fore_color.rgb = WHITE if ri % 2 else LIGHT
                r.font.color.rgb = NAVY
    return gtbl


def _pic_centered(slide, img: Path, *, top=Inches(1.5), height=Inches(5.4)):
    from PIL import Image

    with Image.open(img) as im:
        ratio = im.width / im.height
    h = height
    w = Emu(int(h * ratio))
    x = Emu(int((SLIDE_W - w) / 2))
    slide.shapes.add_picture(str(img), x, top, height=h)


def strategy_label(p: dict) -> str:
    s = p.get("strategy")
    return {"la_mom": "LA-MOM (유동성 가중 모멘텀)", "or_rev": "OR-REV (과매도 반등)"}.get(s, str(s))


def build_cond_rows(p: dict) -> list[list[str]]:
    strat = p.get("strategy")
    mode = p.get("trade_mode", "t1o_t2o")
    mode_label = p.get("trade_mode_label") or {
        "t1o_t2o": "T+1시가→T+2시가",
        "t1o_t1c": "T+1시가→T+1종가",
        "tc_t1o": "T종가→T+1시가",
        "t1o_t2c": "T+1시가→T+2종가",
    }.get(mode, str(mode))
    rows = [
        ["항목", "값"],
        ["전략", strategy_label(p)],
        ["데이터", "00_archive merged + features (수정주가)"],
        ["기간", f"{p.get('start')} ~ {p.get('end')} (실데이터 ~ {p.get('effective_end')})"],
        ["체결 구조", mode_label],
        ["포지션", f"뱅크롤 ÷ {p.get('max_positions')} · 일 최대 {p.get('max_positions')}종 · 점수 상위"],
        ["비용", f"왕복 {p.get('cost_total', 0.01)*100:.1f}% (매수/매도 각 절반)"],
        ["유니버스", "ETF·우선주 제외 · 상장 60일+ · 시총/대금/가격 필터"],
        [
            "시총·대금·가격",
            f"시총≥{p.get('min_mcap', 0)/1e8:.0f}억 · 대금≥{p.get('min_trading_value', 0)/1e8:.0f}억 · 주가≥{p.get('min_price', 0):,.0f}원",
        ],
    ]
    if strat == "la_mom":
        rows.extend(
            [
                ["R1 조건", f"{p.get('r1_min', 0)*100:.0f}% < R1 ≤ {p.get('r1_max', 0)*100:.0f}%"],
                ["상대거래량", f"RV ≥ {p.get('rv_min')}"],
                ["거래대금 백분위", f"TVR ≥ {p.get('tvr_min')}"],
                [
                    "스코어 가중",
                    f"R1 {p.get('w_r1')} · R5 {p.get('w_r5')} · logRV {p.get('w_rv')} · TVR {p.get('w_tvr')}",
                ],
            ]
        )
    else:
        rows.extend(
            [
                [
                    "R1 조건",
                    f"{p.get('rev_r1_floor', 0)*100:.0f}% ≤ R1 ≤ {p.get('rev_r1_min', 0)*100:.0f}%",
                ],
                ["상대거래량", f"RV ≥ {p.get('rev_rv_min')}"],
                ["거래대금 백분위", f"TVR ≥ {p.get('rev_tvr_min')}"],
                [
                    "스코어 가중",
                    f"|R1| {p.get('rev_w_r1')} · logRV {p.get('rev_w_rv')} · TVR {p.get('rev_w_tvr')} · |R5-| {p.get('rev_w_r5')}",
                ],
            ]
        )
    return rows


def build_caveats(p: dict) -> str:
    return (
        "• 일봉만 사용. 장중 체결 경로·호가·VI는 반영하지 않음.\n"
        "• T+1/T+2 시가 체결 가정. 실전 API 지정가·지연·부분체결은 다를 수 있음.\n"
        f"• 비용 왕복 {p.get('cost_total', 0.01)*100:.1f}% 고정. 종목·유동성에 따라 실슬리피지는 더 클 수 있음.\n"
        "• 생존편향은 archive에 상폐 종목이 포함된 범위까지 완화. 관리/정지 플래그는 메타 미완 시 이름·market 필터만 적용.\n"
        "• 본 결과는 과거 구간 백테스트이며 미래 수익을 보장하지 않음. CAGR 1차, MDD는 보조 지표.\n"
        "• 민감도(필터 임계값) 변경 시 과적합 위험이 있음. 기본값과 스윕 결과를 함께 볼 것."
    )


def add_detail_slides(
    prs: Presentation,
    res: dict,
    charts: dict,
    *,
    title: str,
    subtitle: str,
) -> None:
    p = res["params"]
    fx = res.get("fixed") or {}
    bk = res.get("bankroll") or {}

    s = _blank(prs)
    _bg(s, NAVY)
    bar = s.shapes.add_shape(1, Inches(0.9), Inches(2.55), Inches(2.6), Pt(6))
    bar.fill.solid()
    bar.fill.fore_color.rgb = BLUE
    bar.line.fill.background()
    _box(s, Inches(0.9), Inches(2.7), Inches(11.5), Inches(1.5), title, 36, color=WHITE, bold=True)
    _box(s, Inches(0.9), Inches(3.9), Inches(11.5), Inches(0.8), subtitle, 20, color=RGBColor(0xB9, 0xC6, 0xE6))
    _box(
        s,
        Inches(0.9),
        Inches(5.7),
        Inches(11.5),
        Inches(1.2),
        f"기간  {p.get('start')} ~ {p.get('end')}  (실데이터 ~ {p.get('effective_end')})\n"
        f"{strategy_label(p)} · {p.get('trade_mode_label', p.get('trade_mode'))} · 비용 {p.get('cost_total', 0.01)*100:g}% · 슬롯 {p.get('max_positions')}",
        15,
        color=RGBColor(0x9A, 0xA6, 0xC0),
    )

    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "백테스트 조건")
    _table(s, Inches(0.9), Inches(1.5), Inches(11.5), build_cond_rows(p), col_w=[Inches(4.5), Inches(7.0)], font_size=13, row_h=0.38)

    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "[고정 1천만원] 결과")
    if fx:
        frows = [
            ["항목", "값"],
            ["매매 건수", f"{fx['trades']:,}건"],
            ["매매일", f"{fx['trade_days']:,}일"],
            ["순손익", f"{fx['net_pnl']:+,.0f}원"],
            ["승률", f"{fx['win_rate']:.2f}%"],
            ["매매당 평균 수익률", f"{fx['avg_ret']:+.2f}%"],
            ["일평균 매수", f"{fx['avg_daily']:.2f}건/일"],
        ]
        _table(s, Inches(0.9), Inches(1.6), Inches(8.0), frows, col_w=[Inches(4.0), Inches(4.0)], font_size=15)
    else:
        _box(s, Inches(0.9), Inches(2.0), Inches(10), Inches(1), "고정모드 매매 없음", 18, color=GRAY)

    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "[뱅크롤 연동] 결과 — 시작 1억 복리")
    if bk:
        brows = [
            ["항목", "값"],
            ["체결 매매 건수", f"{bk['trades']:,}건"],
            ["매매일", f"{bk['trade_days']:,}일"],
            ["승률", f"{bk['win_rate']:.2f}%"],
            ["최종 뱅크롤", f"{bk['final_bankroll']:,.0f}원"],
            ["최종 누적 수익률", f"{bk['cum_ret']:+,.2f}%"],
            ["년평균 수익률 (CAGR)", f"{bk['cagr']:+,.2f}%"],
            ["MDD", f"{bk['mdd']:.2f}%"],
        ]
        _table(
            s,
            Inches(0.9),
            Inches(1.6),
            Inches(6.3),
            brows,
            col_w=[Inches(3.3), Inches(3.0)],
            font_size=14,
            highlight_rows={4: RGBColor(0xE9, 0xEF, 0xFF), 6: RGBColor(0xE6, 0xF0, 0xE9)},
        )
        yr = res.get("yearly") or []
        yrows = [["연도", "매매", "승률", "수익률", "종료"]]
        for r in yr:
            yrows.append(
                [
                    str(r["year"]),
                    f"{r['trades']:,}",
                    f"{r['win_rate']:.1f}%",
                    f"{r['return_pct']:+,.0f}%",
                    f"{_eok(r['end_bankroll']):,.1f}억",
                ]
            )
        _table(
            s,
            Inches(7.5),
            Inches(1.6),
            Inches(5.2),
            yrows,
            col_w=[Inches(0.9), Inches(1.0), Inches(1.0), Inches(1.2), Inches(1.1)],
            font_size=12,
            row_h=0.4,
        )
    else:
        _box(s, Inches(0.9), Inches(2.0), Inches(10), Inches(1), "뱅크롤 체결 없음", 18, color=GRAY)

    if charts.get("growth"):
        s = _blank(prs)
        _bg(s, WHITE)
        _title(s, "뱅크롤 성장 곡선")
        _pic_centered(s, charts["growth"], top=Inches(1.45), height=Inches(5.5))

    if charts.get("yearly") or charts.get("compare"):
        s = _blank(prs)
        _bg(s, WHITE)
        _title(s, "년도별 수익률 · 고정 vs 뱅크롤")
        if charts.get("yearly"):
            s.shapes.add_picture(str(charts["yearly"]), Inches(0.7), Inches(1.6), height=Inches(4.9))
        if charts.get("compare"):
            s.shapes.add_picture(str(charts["compare"]), Inches(6.6), Inches(2.2), height=Inches(3.6))

    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "해석 시 주의사항")
    _box(s, Inches(0.9), Inches(1.6), Inches(11.6), Inches(5.4), build_caveats(p), 15, color=RGBColor(0x33, 0x3A, 0x48))


def build_single_ppt(res: dict, out_name: str, *, title: str, subtitle: str) -> Path:
    charts = make_charts(res, tag=res["params"].get("strategy", "run"))
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H
    add_detail_slides(prs, res, charts, title=title, subtitle=subtitle)
    out = resolve_out_path(out_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out


def make_compare_chart(results: list[dict], tag: str) -> Path:
    CHART_DIR.mkdir(exist_ok=True)
    labels = [r["short"].replace("\n", " ") for r in results]
    cagrs = [r["res"]["bankroll"].get("cagr", 0) if r["res"].get("bankroll") else 0 for r in results]
    mdds = [r["res"]["bankroll"].get("mdd", 0) if r["res"].get("bankroll") else 0 for r in results]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11, 4.8), dpi=150)
    ax1.bar(range(len(labels)), cagrs, color="#2E5BFF")
    ax1.set_xticks(range(len(labels)))
    ax1.set_xticklabels(labels, fontsize=9, rotation=15)
    ax1.set_title("CAGR (%)", weight="bold")
    ax1.grid(True, axis="y", ls="--", alpha=0.3)
    for i, v in enumerate(cagrs):
        ax1.text(i, v, f"{v:+.1f}", ha="center", va="bottom" if v >= 0 else "top", fontsize=9)

    ax2.bar(range(len(labels)), mdds, color="#D13A3A")
    ax2.set_xticks(range(len(labels)))
    ax2.set_xticklabels(labels, fontsize=9, rotation=15)
    ax2.set_title("MDD (%)", weight="bold")
    ax2.grid(True, axis="y", ls="--", alpha=0.3)
    for i, v in enumerate(mdds):
        ax2.text(i, v, f"{v:.1f}", ha="center", va="bottom", fontsize=9)

    fig.suptitle("세트 비교", fontsize=14, weight="bold")
    fig.tight_layout()
    path = CHART_DIR / f"chart_sets_{tag}.png"
    fig.savefig(path)
    plt.close(fig)
    return path


def build_compare_ppt(
    results: list[dict],
    *,
    out_name: str,
    subtitle: str,
    chart_tag: str,
) -> Path:
    """results: [{key,name,short,sub,res}, ...]"""
    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    s = _blank(prs)
    _bg(s, NAVY)
    _box(s, Inches(0.9), Inches(2.6), Inches(11.5), Inches(1.2), "LA-MOM / OR-REV 세트 비교", 34, color=WHITE, bold=True)
    _box(s, Inches(0.9), Inches(4.0), Inches(11.5), Inches(1.0), subtitle, 18, color=RGBColor(0xB9, 0xC6, 0xE6))

    # 비교표
    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "비교 요약 (뱅크롤 복리)")
    rows = [["세트", "매매", "승률", "CAGR", "MDD", "최종뱅크롤"]]
    for r in results:
        bk = r["res"].get("bankroll") or {}
        rows.append(
            [
                r["name"],
                f"{bk.get('trades', 0):,}",
                f"{bk.get('win_rate', 0):.1f}%",
                f"{bk.get('cagr', 0):+.1f}%",
                f"{bk.get('mdd', 0):.1f}%",
                f"{bk.get('final_bankroll', 0):,.0f}",
            ]
        )
    _table(
        s,
        Inches(0.6),
        Inches(1.5),
        Inches(12.1),
        rows,
        col_w=[Inches(3.2), Inches(1.4), Inches(1.4), Inches(1.5), Inches(1.4), Inches(3.2)],
        font_size=12,
        row_h=0.42,
    )

    cmp_chart = make_compare_chart(results, chart_tag)
    s = _blank(prs)
    _bg(s, WHITE)
    _title(s, "CAGR · MDD 비교")
    _pic_centered(s, cmp_chart, top=Inches(1.5), height=Inches(5.2))

    for r in results:
        charts = make_charts(r["res"], tag=f"{chart_tag}_{r['key']}")
        add_detail_slides(
            prs,
            r["res"],
            charts,
            title=r["name"],
            subtitle=r.get("sub") or subtitle,
        )

    out = resolve_out_path(out_name)
    out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out))
    return out
