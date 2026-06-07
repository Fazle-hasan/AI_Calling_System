"""
Generates `cost_breakdown.xlsx` — a multi-sheet workbook explaining the per-minute
call cost from first principles, all the way up to yearly projection.

STALE (June 2026): the per-component INR pricing assumed here (Plivo + Deepgram +
Smallest.ai + Gemini) modeled the self-orchestrated stack that Decision 14 removed.
The live stack now runs on Vapi, which bundles telephony + STT + LLM + TTS with a
per-minute platform fee. This generator needs to be rewritten before the workbook
is regenerated — see knowledge_base/04-costs.md for the new pricing shape.

Run (after rewrite):  python3 knowledge_base/build_cost_excel.py
"""

from __future__ import annotations
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
from openpyxl.utils import get_column_letter
from openpyxl.chart import BarChart, PieChart, Reference
from openpyxl.chart.label import DataLabelList

# ─────────────────────────────────────────────────────────────
# Constants — verified April 2026
# ─────────────────────────────────────────────────────────────
USD_INR = 85.0

# Volume assumptions
CALLS_PER_DAY = 50
MIN_PER_CALL = 3
DAYS_PER_MONTH = 30
CALLS_PER_MONTH = CALLS_PER_DAY * DAYS_PER_MONTH               # 1,500
MIN_PER_MONTH = CALLS_PER_MONTH * MIN_PER_CALL                 # 4,500

# Speech assumption (BPO style: agent talks ~40% of the time)
AGENT_CHARS_PER_MIN = 350

# Provider rates (verified)
PLIVO_OUT_PER_MIN_INR = 0.74
DEEPGRAM_USD_PER_MIN = 0.0077
SMALLEST_USD_PER_1K_CHARS = 0.020
GEMINI_INPUT_USD_PER_M = 0.10
GEMINI_OUTPUT_USD_PER_M = 0.40

# LLM token assumptions per minute
LLM_INPUT_TOKENS_PER_MIN = 1000
LLM_OUTPUT_TOKENS_PER_MIN = 230

# Fixed monthly costs
PLIVO_DID_INR_PER_MONTH = 250
VPS_INR_PER_MONTH = 600

# ─────────────────────────────────────────────────────────────
# Style helpers
# ─────────────────────────────────────────────────────────────
TITLE_FILL = PatternFill("solid", fgColor="1F4E78")
HEADER_FILL = PatternFill("solid", fgColor="2E75B6")
SUBHEAD_FILL = PatternFill("solid", fgColor="9DC3E6")
TOTAL_FILL = PatternFill("solid", fgColor="FFE699")
HIGHLIGHT_FILL = PatternFill("solid", fgColor="C6E0B4")
NOTE_FILL = PatternFill("solid", fgColor="F2F2F2")

WHITE_FONT_BOLD = Font(name="Calibri", size=14, bold=True, color="FFFFFF")
HEADER_FONT = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
SUBHEAD_FONT = Font(name="Calibri", size=11, bold=True, color="000000")
TOTAL_FONT = Font(name="Calibri", size=11, bold=True)
NORMAL_FONT = Font(name="Calibri", size=11)
NOTE_FONT = Font(name="Calibri", size=10, italic=True, color="595959")

THIN = Side(border_style="thin", color="BFBFBF")
BORDER = Border(top=THIN, bottom=THIN, left=THIN, right=THIN)

CENTER = Alignment(horizontal="center", vertical="center", wrap_text=True)
LEFT = Alignment(horizontal="left", vertical="center", wrap_text=True)
RIGHT = Alignment(horizontal="right", vertical="center")


def title(ws, row, text, span=6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    cell = ws.cell(row=row, column=1, value=text)
    cell.fill = TITLE_FILL
    cell.font = WHITE_FONT_BOLD
    cell.alignment = CENTER
    ws.row_dimensions[row].height = 28


def header_row(ws, row, headers):
    for i, h in enumerate(headers, start=1):
        c = ws.cell(row=row, column=i, value=h)
        c.fill = HEADER_FILL
        c.font = HEADER_FONT
        c.alignment = CENTER
        c.border = BORDER
    ws.row_dimensions[row].height = 22


def write_row(ws, row, values, *, fill=None, font=None, formats=None, total=False):
    for i, v in enumerate(values, start=1):
        c = ws.cell(row=row, column=i, value=v)
        c.alignment = LEFT if i == 1 else RIGHT
        c.font = font or (TOTAL_FONT if total else NORMAL_FONT)
        if fill:
            c.fill = fill
        elif total:
            c.fill = TOTAL_FILL
        if formats and i - 1 < len(formats) and formats[i - 1]:
            c.number_format = formats[i - 1]
        c.border = BORDER


def auto_widths(ws, widths):
    for i, w in enumerate(widths, start=1):
        ws.column_dimensions[get_column_letter(i)].width = w


def note(ws, row, text, span=6):
    ws.merge_cells(start_row=row, start_column=1, end_row=row, end_column=span)
    c = ws.cell(row=row, column=1, value=text)
    c.fill = NOTE_FILL
    c.font = NOTE_FONT
    c.alignment = LEFT


# ─────────────────────────────────────────────────────────────
# Math (computed once, used everywhere)
# ─────────────────────────────────────────────────────────────
def usd_to_inr(usd: float) -> float:
    return usd * USD_INR


# Per-minute component cost (₹)
plivo_per_min = PLIVO_OUT_PER_MIN_INR                                            # 0.74
stt_per_min = usd_to_inr(DEEPGRAM_USD_PER_MIN)                                   # 0.6545
tts_per_min = usd_to_inr(SMALLEST_USD_PER_1K_CHARS) * (AGENT_CHARS_PER_MIN / 1000)  # 0.595
llm_input_per_min = usd_to_inr(GEMINI_INPUT_USD_PER_M) * (LLM_INPUT_TOKENS_PER_MIN / 1_000_000)
llm_output_per_min = usd_to_inr(GEMINI_OUTPUT_USD_PER_M) * (LLM_OUTPUT_TOKENS_PER_MIN / 1_000_000)
llm_per_min = llm_input_per_min + llm_output_per_min                              # ~0.0163

variable_per_min = plivo_per_min + stt_per_min + tts_per_min + llm_per_min
# ~= 0.74 + 0.65 + 0.60 + 0.02 = 2.01

# Fixed amortized over the month
fixed_total_per_month = PLIVO_DID_INR_PER_MONTH + VPS_INR_PER_MONTH               # 850
fixed_per_min = fixed_total_per_month / MIN_PER_MONTH                             # 0.189

per_minute_total = variable_per_min + fixed_per_min                               # ~2.19
per_call_total = per_minute_total * MIN_PER_CALL                                  # ~6.58
per_day_total = CALLS_PER_DAY * MIN_PER_CALL * variable_per_min + (fixed_total_per_month / DAYS_PER_MONTH)
per_month_variable = MIN_PER_MONTH * variable_per_min
per_month_total = per_month_variable + fixed_total_per_month
per_year_total = per_month_total * 12
per_second_total = per_minute_total / 60


# ─────────────────────────────────────────────────────────────
# Sheet 1 — Summary
# ─────────────────────────────────────────────────────────────
def sheet_summary(wb: Workbook):
    ws = wb.active
    ws.title = "Summary"

    title(ws, 1, "AI Calling Agent — Cost Summary (Verified April 2026)", span=4)

    ws["A3"] = "Headline number"
    ws["A3"].font = SUBHEAD_FONT
    ws["A3"].fill = SUBHEAD_FILL
    ws.merge_cells("A3:D3")

    rows = [
        ("Per second of call",           per_second_total,    "₹#,##0.0000"),
        ("Per minute of call",           per_minute_total,    "₹#,##0.00"),
        ("Per call (3 minutes)",         per_call_total,      "₹#,##0.00"),
        ("Per day (50 calls × 3 min)",   per_day_total,       "₹#,##0"),
        ("Per month (1,500 calls / 4,500 min)", per_month_total, "₹#,##0"),
        ("Per year (18,000 calls / 54,000 min)", per_year_total, "₹#,##0"),
    ]
    r = 4
    for label, value, fmt in rows:
        ws.cell(row=r, column=1, value=label).font = NORMAL_FONT
        ws.cell(row=r, column=1).alignment = LEFT
        ws.cell(row=r, column=1).border = BORDER
        c = ws.cell(row=r, column=2, value=value)
        c.font = TOTAL_FONT
        if "minute" in label or "(3 minutes)" in label or "month" in label.lower():
            c.fill = HIGHLIGHT_FILL
        c.number_format = fmt
        c.alignment = RIGHT
        c.border = BORDER
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        r += 1

    r += 1
    title(ws, r, "Budget Check", span=4); r += 1
    headers = ["Item", "Amount", "Notes"]
    header_row(ws, r, headers + [""]); r += 1
    write_row(ws, r, ["Monthly budget (target)", 15000, "User specified", ""], formats=[None, "₹#,##0", None, None]); r += 1
    write_row(ws, r, ["Verified monthly cost", per_month_total, "1,500 calls × 3 min", ""],
              formats=[None, "₹#,##0", None, None], total=True); r += 1
    write_row(ws, r, ["Buffer remaining", 15000 - per_month_total, "For retries, voicemail, experiments", ""],
              formats=[None, "₹#,##0", None, None], fill=HIGHLIGHT_FILL); r += 1
    write_row(ws, r, ["Buffer % of budget", (15000 - per_month_total) / 15000, "", ""],
              formats=[None, "0.0%", None, None]); r += 1

    r += 1
    title(ws, r, "Volume Assumptions", span=4); r += 1
    for label, val in [
        ("Calls per day", CALLS_PER_DAY),
        ("Minutes per call (avg)", MIN_PER_CALL),
        ("Days per month", DAYS_PER_MONTH),
        ("Calls per month", CALLS_PER_MONTH),
        ("Minutes per month", MIN_PER_MONTH),
        ("Calls per year", CALLS_PER_MONTH * 12),
        ("USD → INR rate used", USD_INR),
    ]:
        ws.cell(row=r, column=1, value=label).font = NORMAL_FONT
        ws.cell(row=r, column=1).alignment = LEFT
        ws.cell(row=r, column=1).border = BORDER
        c = ws.cell(row=r, column=2, value=val)
        c.font = NORMAL_FONT
        c.alignment = RIGHT
        c.border = BORDER
        c.number_format = "#,##0.00" if label.startswith("USD") else "#,##0"
        ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=4)
        r += 1

    r += 1
    note(ws, r,
         "Read 'Per-Minute Breakdown' next — it shows exactly how the ₹/min figure is built up.",
         span=4)

    auto_widths(ws, [42, 18, 14, 14])


# ─────────────────────────────────────────────────────────────
# Sheet 2 — Per-Minute Breakdown (the headline answer)
# ─────────────────────────────────────────────────────────────
def sheet_per_minute(wb: Workbook):
    ws = wb.create_sheet("Per-Minute Breakdown")

    title(ws, 1, "How Each Minute of a Call Costs ₹{:.2f}".format(per_minute_total), span=7)

    note(ws, 2,
         "Every minute on the wire pays four real-time vendors (telephony, STT, LLM, TTS) plus a tiny "
         "share of fixed monthly costs (DID rental + VPS) amortised across all minutes.",
         span=7)

    r = 4
    title(ws, r, "Variable Cost Components (charged per minute)", span=7); r += 1
    header_row(ws, r, ["Component", "Provider", "Unit price", "Per-min math", "Per-min ₹", "% of per-min", ""]); r += 1

    components = [
        ("Telephony",  "Plivo IN local mobile (outbound)",
         "₹0.74 / min",                          "₹0.74 × 1 min",
         plivo_per_min),
        ("STT",        "Deepgram Nova-3 (PAYG)",
         "$0.0077 / min",                        f"$0.0077 × ₹{USD_INR}",
         stt_per_min),
        ("LLM",        "Gemini 2.5 Flash Lite",
         "$0.10/M in, $0.40/M out",              f"{LLM_INPUT_TOKENS_PER_MIN}+{LLM_OUTPUT_TOKENS_PER_MIN} tok/min",
         llm_per_min),
        ("TTS",        "Smallest.ai Lightning V2",
         "$0.020 / 1k chars",                    f"{AGENT_CHARS_PER_MIN} chars/min × $0.020/1k × ₹{USD_INR}",
         tts_per_min),
    ]
    for c in components:
        pct = c[4] / per_minute_total
        write_row(ws, r, [c[0], c[1], c[2], c[3], c[4], pct, ""],
                  formats=[None, None, None, None, "₹#,##0.0000", "0.0%", None])
        r += 1

    write_row(ws, r,
              ["Variable subtotal", "", "", "", variable_per_min, variable_per_min / per_minute_total, ""],
              formats=[None, None, None, None, "₹#,##0.0000", "0.0%", None],
              fill=HIGHLIGHT_FILL, total=True)
    r += 2

    title(ws, r, "Fixed Costs (amortised across all 4,500 minutes)", span=7); r += 1
    header_row(ws, r, ["Component", "Vendor", "₹/month", "÷ 4,500 min", "Per-min ₹", "% of per-min", ""]); r += 1
    fixed_items = [
        ("DID rental", "Plivo (1 India local mobile DID)", PLIVO_DID_INR_PER_MONTH),
        ("VPS",        "Hetzner CX22 / DO BLR1 droplet",   VPS_INR_PER_MONTH),
    ]
    for label, vendor, monthly in fixed_items:
        per_min = monthly / MIN_PER_MONTH
        write_row(ws, r,
                  [label, vendor, monthly, f"{monthly} ÷ {MIN_PER_MONTH}",
                   per_min, per_min / per_minute_total, ""],
                  formats=[None, None, "₹#,##0", None, "₹#,##0.0000", "0.0%", None])
        r += 1

    write_row(ws, r,
              ["Fixed subtotal", "", fixed_total_per_month, "", fixed_per_min,
               fixed_per_min / per_minute_total, ""],
              formats=[None, None, "₹#,##0", None, "₹#,##0.0000", "0.0%", None],
              fill=HIGHLIGHT_FILL, total=True)
    r += 2

    title(ws, r, "Grand total per minute", span=7); r += 1
    write_row(ws, r,
              ["TOTAL", "All-in cost per minute of call", "", "", per_minute_total, 1.0, ""],
              formats=[None, None, None, None, "₹#,##0.0000", "0.0%", None],
              total=True)
    r += 2

    note(ws, r,
         "Why LLM cost is tiny: at 1,000 input + 230 output tokens/min, "
         "Gemini 2.5 Flash Lite costs only ₹{:.4f}/min — about {:.2f}% of the bill.".format(
             llm_per_min, llm_per_min / per_minute_total * 100),
         span=7); r += 1
    note(ws, r,
         "Why TTS scales by minute: agent speaks ~{} chars/min during a call, "
         "each char is billed at $0.020/1k.".format(AGENT_CHARS_PER_MIN),
         span=7); r += 1

    auto_widths(ws, [16, 36, 26, 32, 14, 14, 4])

    # Pie chart — share of cost
    chart = PieChart()
    chart.title = "Where each ₹/minute goes"
    pie_start_row = r + 2
    ws.cell(row=pie_start_row, column=1, value="Component").font = SUBHEAD_FONT
    ws.cell(row=pie_start_row, column=2, value="Per-min ₹").font = SUBHEAD_FONT
    pie_data = [
        ("Telephony", plivo_per_min),
        ("STT",       stt_per_min),
        ("TTS",       tts_per_min),
        ("LLM",       llm_per_min),
        ("Fixed",     fixed_per_min),
    ]
    for i, (k, v) in enumerate(pie_data, start=1):
        ws.cell(row=pie_start_row + i, column=1, value=k)
        ws.cell(row=pie_start_row + i, column=2, value=round(v, 4))

    labels = Reference(ws, min_col=1, min_row=pie_start_row + 1, max_row=pie_start_row + len(pie_data))
    data = Reference(ws, min_col=2, min_row=pie_start_row, max_row=pie_start_row + len(pie_data))
    chart.add_data(data, titles_from_data=True)
    chart.set_categories(labels)
    chart.dataLabels = DataLabelList(showPercent=True)
    chart.height = 10
    chart.width = 16
    ws.add_chart(chart, f"D{pie_start_row}")


# ─────────────────────────────────────────────────────────────
# Sheet 3 — Per-Call Breakdown (3 min)
# ─────────────────────────────────────────────────────────────
def sheet_per_call(wb: Workbook):
    ws = wb.create_sheet("Per-Call (3 min)")
    title(ws, 1, f"Per-Call Cost — {MIN_PER_CALL}-Minute Call", span=5)

    r = 3
    header_row(ws, r, ["Component", "₹ per minute", "× minutes", "₹ per call", "% of call"]); r += 1
    parts = [
        ("Telephony (Plivo)",     plivo_per_min),
        ("STT (Deepgram)",        stt_per_min),
        ("TTS (Smallest.ai)",     tts_per_min),
        ("LLM (Gemini)",          llm_per_min),
        ("Fixed allocation",      fixed_per_min),
    ]
    for label, ppm in parts:
        per_call = ppm * MIN_PER_CALL
        write_row(ws, r, [label, ppm, MIN_PER_CALL, per_call, per_call / per_call_total],
                  formats=[None, "₹#,##0.0000", "0", "₹#,##0.00", "0.0%"])
        r += 1

    write_row(ws, r,
              ["TOTAL per 3-minute call", per_minute_total, MIN_PER_CALL, per_call_total, 1.0],
              formats=[None, "₹#,##0.0000", "0", "₹#,##0.00", "0.0%"],
              total=True)
    r += 2

    note(ws, r,
         "Real calls won't all be exactly 3 min. If the average drifts to 2 min, monthly bill drops "
         "to ~₹{:,.0f}. If it climbs to 4 min, ~₹{:,.0f}. Hard cap at 7 min prevents runaway calls.".format(
             (variable_per_min * CALLS_PER_DAY * 2 * DAYS_PER_MONTH) + fixed_total_per_month,
             (variable_per_min * CALLS_PER_DAY * 4 * DAYS_PER_MONTH) + fixed_total_per_month
         ),
         span=5)

    auto_widths(ws, [30, 16, 12, 16, 12])


# ─────────────────────────────────────────────────────────────
# Sheet 4 — Monthly Breakdown
# ─────────────────────────────────────────────────────────────
def sheet_monthly(wb: Workbook):
    ws = wb.create_sheet("Monthly Breakdown")

    title(ws, 1, f"Monthly Cost — {CALLS_PER_MONTH:,} calls / {MIN_PER_MONTH:,} minutes", span=6)

    r = 3
    title(ws, r, "Variable line items", span=6); r += 1
    header_row(ws, r, ["Item", "Rate", "Volume", "Math", "Cost (₹)", "% of total"]); r += 1
    var_items = [
        ("Plivo outbound minutes", "₹0.74/min",          f"{MIN_PER_MONTH:,} min",
         f"{MIN_PER_MONTH:,} × ₹0.74",                    plivo_per_min * MIN_PER_MONTH),
        ("Deepgram STT minutes",   "$0.0077/min",        f"{MIN_PER_MONTH:,} min",
         f"{MIN_PER_MONTH:,} × $0.0077 × ₹{USD_INR}",     stt_per_min * MIN_PER_MONTH),
        ("Smallest.ai TTS chars",  "$0.020/1k chars",    f"{MIN_PER_MONTH * AGENT_CHARS_PER_MIN:,} chars",
         f"{MIN_PER_MONTH * AGENT_CHARS_PER_MIN:,} × $0.020/1k × ₹{USD_INR}",
         tts_per_min * MIN_PER_MONTH),
        ("Gemini LLM tokens",      "$0.10/$0.40 per M", f"{LLM_INPUT_TOKENS_PER_MIN * MIN_PER_MONTH:,}/{LLM_OUTPUT_TOKENS_PER_MIN * MIN_PER_MONTH:,}",
         "tokens × USD price × ₹85",                     llm_per_min * MIN_PER_MONTH),
    ]
    var_total = 0.0
    for label, rate, vol, math, cost in var_items:
        var_total += cost
        write_row(ws, r, [label, rate, vol, math, cost, cost / per_month_total],
                  formats=[None, None, None, None, "₹#,##0", "0.0%"])
        r += 1
    write_row(ws, r,
              ["Variable subtotal", "", "", "", var_total, var_total / per_month_total],
              formats=[None, None, None, None, "₹#,##0", "0.0%"],
              fill=HIGHLIGHT_FILL, total=True)
    r += 2

    title(ws, r, "Fixed line items", span=6); r += 1
    header_row(ws, r, ["Item", "Rate", "Volume", "Math", "Cost (₹)", "% of total"]); r += 1
    fixed_items = [
        ("Plivo DID rental",  "₹250/mo",  "1 number", "₹250 × 1",     PLIVO_DID_INR_PER_MONTH),
        ("VPS hosting",       "₹600/mo",  "1 server", "₹600 × 1",     VPS_INR_PER_MONTH),
        ("Supabase DB",       "Free tier", "MVP volume","—",            0),
    ]
    fixed_total = 0.0
    for label, rate, vol, math, cost in fixed_items:
        fixed_total += cost
        write_row(ws, r, [label, rate, vol, math, cost, cost / per_month_total],
                  formats=[None, None, None, None, "₹#,##0", "0.0%"])
        r += 1
    write_row(ws, r,
              ["Fixed subtotal", "", "", "", fixed_total, fixed_total / per_month_total],
              formats=[None, None, None, None, "₹#,##0", "0.0%"],
              fill=HIGHLIGHT_FILL, total=True)
    r += 2

    title(ws, r, "Monthly grand total", span=6); r += 1
    write_row(ws, r,
              ["TOTAL", "", "", "", per_month_total, 1.0],
              formats=[None, None, None, None, "₹#,##0", "0.0%"],
              total=True)
    r += 1
    write_row(ws, r,
              ["Effective per-minute (incl. fixed)", "", "", "",
               per_month_total / MIN_PER_MONTH, ""],
              formats=[None, None, None, None, "₹#,##0.00", None])
    r += 1
    write_row(ws, r,
              ["Effective per-call (incl. fixed)", "", "", "",
               per_month_total / CALLS_PER_MONTH, ""],
              formats=[None, None, None, None, "₹#,##0.00", None])
    r += 2

    note(ws, r,
         f"Buffer left: ₹{15000 - per_month_total:,.0f}/mo "
         f"({(15000 - per_month_total) / 15000 * 100:.1f}% of ₹15,000 budget). "
         "Use it for retries, machine-detection time, voice A/B tests, or scaling.",
         span=6)

    auto_widths(ws, [30, 18, 22, 38, 14, 12])

    # Bar chart
    bar = BarChart()
    bar.title = "Monthly cost share"
    bar.type = "bar"
    bar.style = 11
    bar.x_axis.title = "₹ per month"
    bar.y_axis.title = "Component"

    chart_start = r + 3
    ws.cell(row=chart_start,     column=1, value="Component").font = SUBHEAD_FONT
    ws.cell(row=chart_start,     column=2, value="₹ / month").font = SUBHEAD_FONT
    rows_for_chart = [
        ("Telephony",          plivo_per_min * MIN_PER_MONTH + PLIVO_DID_INR_PER_MONTH),
        ("STT (Deepgram)",     stt_per_min * MIN_PER_MONTH),
        ("TTS (Smallest.ai)",  tts_per_min * MIN_PER_MONTH),
        ("LLM (Gemini)",       llm_per_min * MIN_PER_MONTH),
        ("VPS",                VPS_INR_PER_MONTH),
    ]
    for i, (k, v) in enumerate(rows_for_chart, start=1):
        ws.cell(row=chart_start + i, column=1, value=k)
        ws.cell(row=chart_start + i, column=2, value=round(v, 0))
    cats = Reference(ws, min_col=1, min_row=chart_start + 1, max_row=chart_start + len(rows_for_chart))
    data = Reference(ws, min_col=2, min_row=chart_start,     max_row=chart_start + len(rows_for_chart))
    bar.add_data(data, titles_from_data=True)
    bar.set_categories(cats)
    bar.height = 10
    bar.width = 18
    ws.add_chart(bar, f"D{chart_start}")


# ─────────────────────────────────────────────────────────────
# Sheet 5 — Provider Pricing reference card
# ─────────────────────────────────────────────────────────────
def sheet_providers(wb: Workbook):
    ws = wb.create_sheet("Provider Pricing")
    title(ws, 1, "Verified Provider Pricing (April 2026)", span=6)

    r = 3
    header_row(ws, r, ["Provider", "Service", "Unit", "USD", "INR", "Source"]); r += 1
    rows = [
        ("Plivo",     "Outbound IN local mobile",         "/min",        None,                  0.74,   "https://www.plivo.com/voice/pricing/in/"),
        ("Plivo",     "Inbound to DID",                   "/min",        None,                  0.34,   ""),
        ("Plivo",     "DID rental (local mobile)",        "/month",      None,                  250,    ""),
        ("Deepgram",  "Nova-3 STT (Monolingual, PAYG)",   "/min",        0.0077,                usd_to_inr(0.0077), "https://deepgram.com/pricing"),
        ("Deepgram",  "Nova-3 STT (Multilingual, PAYG)",  "/min",        0.0092,                usd_to_inr(0.0092), ""),
        ("Deepgram",  "Aura-2 TTS (PAYG)",                "/1k chars",   0.030,                 usd_to_inr(0.030),  ""),
        ("Deepgram",  "Aura-1 TTS (PAYG)",                "/1k chars",   0.0150,                usd_to_inr(0.0150), ""),
        ("Gemini",    "2.5 Flash Lite — text input",      "/M tokens",   0.10,                  usd_to_inr(0.10),   "https://ai.google.dev/gemini-api/docs/pricing"),
        ("Gemini",    "2.5 Flash Lite — audio input",     "/M tokens",   0.30,                  usd_to_inr(0.30),   ""),
        ("Gemini",    "2.5 Flash Lite — output",          "/M tokens",   0.40,                  usd_to_inr(0.40),   ""),
        ("Gemini",    "2.5 Flash Native Audio — audio in","/M tokens",   3.00,                  usd_to_inr(3.00),   ""),
        ("Gemini",    "2.5 Flash Native Audio — audio out","/M tokens",  12.00,                 usd_to_inr(12.00),  ""),
        ("Smallest.ai","Lightning V2 TTS",                "/1k chars",   0.020,                 usd_to_inr(0.020),  "https://smallest.ai/pricing"),
        ("Smallest.ai","Lightning V3.1 TTS",              "/1k chars",   0.025,                 usd_to_inr(0.025),  ""),
        ("Smallest.ai","Pulse Realtime STT",              "/min",        0.008,                 usd_to_inr(0.008),  ""),
        ("Smallest.ai","Pulse Batch STT",                 "/min",        0.005,                 usd_to_inr(0.005),  ""),
        ("ElevenLabs","Flash v2.5 TTS",                   "/1k chars",   0.050,                 usd_to_inr(0.050),  "https://elevenlabs.io/pricing"),
        ("ElevenLabs","Multilingual v2 TTS",              "/1k chars",   0.100,                 usd_to_inr(0.100),  ""),
        ("Supabase",  "Free tier",                        "/month",      0,                     0,                  "https://supabase.com/pricing"),
        ("Supabase",  "Pro tier",                         "/month",      25,                    usd_to_inr(25),     ""),
        ("Hetzner",   "CX22 VPS (2 vCPU, 4 GB RAM)",      "/month",      None,                  600,                "https://www.hetzner.com/cloud"),
    ]
    for p, s, unit, usd, inr, src in rows:
        write_row(ws, r,
                  [p, s, unit, usd if usd is not None else "—", inr, src],
                  formats=[None, None, None, "$#,##0.0000" if usd is not None else None, "₹#,##0.0000", None])
        r += 1

    auto_widths(ws, [14, 38, 12, 14, 14, 50])


# ─────────────────────────────────────────────────────────────
# Sheet 6 — TTS Comparison
# ─────────────────────────────────────────────────────────────
def sheet_tts(wb: Workbook):
    ws = wb.create_sheet("TTS Comparison")
    title(ws, 1, "TTS Provider Comparison (assuming 350 chars/min agent talk)", span=6)

    r = 3
    header_row(ws, r, ["Provider / Model", "$/1k chars", "₹/1k chars", "₹/min effective", "₹/3-min call", "₹/month (4,500 min)"]); r += 1

    options = [
        ("Smallest.ai Lightning V2 (chosen)", 0.020, True),
        ("Smallest.ai Lightning V3.1",        0.025, False),
        ("Deepgram Aura-2 (PAYG)",            0.030, False),
        ("Deepgram Aura-1 (PAYG)",            0.0150, False),
        ("ElevenLabs Flash v2.5",             0.050, False),
        ("ElevenLabs Multilingual v2",        0.100, False),
    ]
    for label, usd_per_1k, chosen in options:
        inr_per_1k = usd_to_inr(usd_per_1k)
        per_min = inr_per_1k * (AGENT_CHARS_PER_MIN / 1000)
        per_call = per_min * MIN_PER_CALL
        per_month = per_min * MIN_PER_MONTH
        write_row(ws, r,
                  [label, usd_per_1k, inr_per_1k, per_min, per_call, per_month],
                  formats=[None, "$#,##0.0000", "₹#,##0.0000", "₹#,##0.0000", "₹#,##0.00", "₹#,##0"],
                  fill=HIGHLIGHT_FILL if chosen else None,
                  total=chosen)
        r += 1

    r += 1
    note(ws, r,
         "Smallest.ai Lightning V2 is the default — cheapest reliable Indian-English voice. "
         "ElevenLabs Flash v2.5 is the obvious upgrade if voice quality becomes a sales lever.",
         span=6)

    auto_widths(ws, [38, 14, 16, 18, 18, 22])


# ─────────────────────────────────────────────────────────────
# Sheet 7 — STT Comparison
# ─────────────────────────────────────────────────────────────
def sheet_stt(wb: Workbook):
    ws = wb.create_sheet("STT Comparison")
    title(ws, 1, "STT Provider Comparison", span=5)

    r = 3
    header_row(ws, r, ["Provider / Model", "$/min", "₹/min", "₹/3-min call", "₹/month (4,500 min)"]); r += 1
    options = [
        ("Deepgram Nova-3 (chosen)",                    0.0077, True),
        ("Smallest.ai Pulse Realtime",                  0.008,  False),
        ("Smallest.ai Pulse Batch (post-call only)",    0.005,  False),
        ("Deepgram Nova-3 Multilingual",                0.0092, False),
        ("Deepgram Voice Agent API (full bundle)",      0.075,  False),
        ("Gemini 2.5 Flash Lite — audio batch",         0.0006, False),
        ("Gemini 2.5 Flash Native Audio (Live API)",    0.006,  False),
    ]
    for label, usd_per_min, chosen in options:
        inr_per_min = usd_to_inr(usd_per_min)
        per_call = inr_per_min * MIN_PER_CALL
        per_month = inr_per_min * MIN_PER_MONTH
        write_row(ws, r,
                  [label, usd_per_min, inr_per_min, per_call, per_month],
                  formats=[None, "$#,##0.0000", "₹#,##0.0000", "₹#,##0.00", "₹#,##0"],
                  fill=HIGHLIGHT_FILL if chosen else None,
                  total=chosen)
        r += 1

    r += 1
    note(ws, r,
         "Deepgram is preferred for live calls — best Indian-English accuracy and lowest latency. "
         "Gemini Live API is the auto-fallback when Deepgram isn't configured.",
         span=5)

    auto_widths(ws, [42, 14, 14, 18, 22])


# ─────────────────────────────────────────────────────────────
# Sheet 8 — Volume Scaling
# ─────────────────────────────────────────────────────────────
def sheet_scaling(wb: Workbook):
    ws = wb.create_sheet("Volume Scaling")
    title(ws, 1, "How Cost Scales With Volume", span=6)

    r = 3
    header_row(ws, r, ["Tier", "Calls/month", "Minutes/month", "₹/month total", "₹/call", "Notes"]); r += 1

    tiers = [
        ("Today (MVP)",    1500,    4500,   "PAYG everywhere"),
        ("5×",             7500,    22500,  "Switch Deepgram to Growth tier (-15%)"),
        ("20×",            30000,   90000,  "3 DIDs (₹750), commit-pricing on STT/TTS"),
        ("100×",           150000,  450000, "Enterprise contracts (~30% off), 50+ DIDs"),
    ]
    for tier, cm, mm, notes in tiers:
        # Approximate: variable cost scales linearly; fixed grows with DID count
        dids = max(1, cm // 10000)
        fixed = dids * PLIVO_DID_INR_PER_MONTH + (VPS_INR_PER_MONTH * max(1, cm // 5000))
        var = mm * variable_per_min
        total = var + fixed
        per_call = total / cm
        write_row(ws, r,
                  [tier, cm, mm, total, per_call, notes],
                  formats=[None, "#,##0", "#,##0", "₹#,##0", "₹#,##0.00", None])
        r += 1

    r += 1
    note(ws, r,
         "Per-call cost stays remarkably flat as volume grows — the marginal call is basically all variable cost.",
         span=6)

    auto_widths(ws, [16, 16, 18, 18, 14, 60])


# ─────────────────────────────────────────────────────────────
# Sheet 9 — How To Read This
# ─────────────────────────────────────────────────────────────
def sheet_readme(wb: Workbook):
    ws = wb.create_sheet("Read Me", 0)
    title(ws, 1, "AI Calling Agent — Cost Workbook", span=4)

    r = 3
    sections = [
        ("What is this?",
         "Comprehensive cost model for an AI voice agent that calls BPO hiring candidates in India. "
         "Verified pricing as of April 2026 from each provider's official page."),
        ("How is the per-minute cost ₹{:.2f} built up?".format(per_minute_total),
         "Open the 'Per-Minute Breakdown' sheet. It shows each variable component (telephony, STT, LLM, TTS) "
         "plus the amortised fixed costs (DID rental, VPS) that together make one minute of call cost ₹{:.2f}.".format(per_minute_total)),
        ("What about a single 3-minute call?",
         "₹{:.2f} per call. See 'Per-Call (3 min)' sheet for the breakdown.".format(per_call_total)),
        ("What's the monthly burn?",
         "₹{:,.0f}/month for 1,500 calls × 3 min, leaving ~₹{:,.0f} buffer under the ₹15,000 budget. "
         "See 'Monthly Breakdown'.".format(per_month_total, 15000 - per_month_total)),
        ("Which providers and at what rate?",
         "See 'Provider Pricing' for the verified rate card from every vendor we use, with USD/INR side-by-side."),
        ("Could TTS or STT be cheaper?",
         "See 'TTS Comparison' and 'STT Comparison'. Smallest.ai Lightning V2 is already the cheapest reliable TTS for Indian English; "
         "Deepgram Nova-3 is the lowest-latency STT with strong Indian-English accuracy."),
        ("How does this scale to 5×, 20×, 100× volume?",
         "See 'Volume Scaling'. Per-call cost stays essentially flat — variable costs dominate."),
        ("Where do these numbers come from?",
         "Each sheet has the math worked out cell-by-cell. Sources are linked in 'Provider Pricing'. "
         "USD→INR rate used: ₹{:.0f}/$ (April 2026).".format(USD_INR)),
    ]
    for q, a in sections:
        ws.cell(row=r, column=1, value=q).font = SUBHEAD_FONT
        ws.cell(row=r, column=1).fill = SUBHEAD_FILL
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        r += 1
        c = ws.cell(row=r, column=1, value=a)
        c.font = NORMAL_FONT
        c.alignment = LEFT
        ws.merge_cells(start_row=r, start_column=1, end_row=r, end_column=4)
        ws.row_dimensions[r].height = 36
        r += 2

    auto_widths(ws, [25, 25, 25, 25])


# ─────────────────────────────────────────────────────────────
# Main
# ─────────────────────────────────────────────────────────────
def main():
    wb = Workbook()
    sheet_summary(wb)
    sheet_per_minute(wb)
    sheet_per_call(wb)
    sheet_monthly(wb)
    sheet_providers(wb)
    sheet_tts(wb)
    sheet_stt(wb)
    sheet_scaling(wb)
    sheet_readme(wb)

    out = Path(__file__).parent / "cost_breakdown.xlsx"
    wb.save(out)
    print(f"Wrote {out}")
    print(f"Per minute: Rs. {per_minute_total:.4f}")
    print(f"Per 3-min call: Rs. {per_call_total:.2f}")
    print(f"Per month: Rs. {per_month_total:,.0f}")


if __name__ == "__main__":
    main()
