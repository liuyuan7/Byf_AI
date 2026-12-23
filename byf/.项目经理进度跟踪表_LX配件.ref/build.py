from datetime import date

try:
    import openpyxl
except ImportError:
    import subprocess
    import sys
    subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", "openpyxl>=3.1.0"])
    import openpyxl

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.formatting.rule import FormulaRule, CellIsRule, DataBarRule
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.chart import BarChart, Reference
from openpyxl.utils import get_column_letter


OUTPUT = r"G:\BYF\My sourcing\byf\项目经理进度跟踪表_LX配件.xlsx"
TITLE = "项目经理进度跟踪表_LX配件"


def xl_color(css_hex: str) -> str:
    value = css_hex.removeprefix("#").upper()
    if len(value) != 6:
        raise ValueError(f"Expected #RRGGBB, got: {css_hex}")
    return "FF" + value


XL_PRIMARY = xl_color("#70AD47")
XL_DARK = xl_color("#548235")
XL_LIGHT = xl_color("#E2EFDA")
XL_HEADER_TEXT = xl_color("#FFFFFF")
XL_TEXT = xl_color("#1F1F1F")
XL_MUTED = xl_color("#666666")
XL_BORDER = xl_color("#B7B7B7")
XL_CALC = xl_color("#F2F2F2")
XL_WHITE = xl_color("#FFFFFF")
XL_RED_FILL = xl_color("#FFC7CE")
XL_RED_TEXT = xl_color("#9C0006")
XL_YELLOW_FILL = xl_color("#FFEB9C")
XL_YELLOW_TEXT = xl_color("#9C6500")
XL_GREEN_FILL = xl_color("#C6EFCE")
XL_GREEN_TEXT = xl_color("#006100")
XL_BLUE_FILL = xl_color("#DDEBF7")
XL_BLUE_TEXT = xl_color("#1F4E78")
XL_ORANGE_FILL = xl_color("#FCE4D6")
XL_ORANGE_TEXT = xl_color("#843C0C")
XL_GRAY_FILL = xl_color("#E7E6E6")
XL_GRAY_TEXT = xl_color("#595959")

thin_side = Side(style="thin", color=XL_BORDER)
medium_side = Side(style="medium", color=XL_DARK)
THIN_BORDER = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
TOP_BORDER = Border(top=medium_side)

FONT_NAME = "Microsoft YaHei"


def fill(color):
    return PatternFill("solid", fgColor=color)


def set_title(ws, title, subtitle, end_col):
    end_letter = get_column_letter(end_col)
    ws.merge_cells(f"A1:{end_letter}1")
    ws["A1"] = title
    ws["A1"].font = Font(name=FONT_NAME, size=18, bold=True, color=XL_HEADER_TEXT)
    ws["A1"].fill = fill(XL_DARK)
    ws["A1"].alignment = Alignment(horizontal="center", vertical="center")
    ws.row_dimensions[1].height = 32
    ws.merge_cells(f"A2:{end_letter}2")
    ws["A2"] = subtitle
    ws["A2"].font = Font(name=FONT_NAME, size=10, color=XL_MUTED)
    ws["A2"].alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws.row_dimensions[2].height = 26


def style_header(ws, row, start_col, end_col):
    for col in range(start_col, end_col + 1):
        cell = ws.cell(row=row, column=col)
        cell.font = Font(name=FONT_NAME, size=10, bold=True, color=XL_HEADER_TEXT)
        cell.fill = fill(XL_PRIMARY)
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = THIN_BORDER
    ws.row_dimensions[row].height = 36


def style_body(ws, min_row, max_row, min_col, max_col, row_height=36):
    for row in range(min_row, max_row + 1):
        ws.row_dimensions[row].height = row_height
        for col in range(min_col, max_col + 1):
            cell = ws.cell(row=row, column=col)
            cell.font = Font(name=FONT_NAME, size=10, color=XL_TEXT)
            cell.alignment = Alignment(vertical="center", wrap_text=True)
            cell.border = THIN_BORDER


def add_status_cf(ws, cell_range, first_row, status_col):
    statuses = [
        ("已完成", XL_GREEN_FILL, XL_GREEN_TEXT),
        ("进行中", XL_YELLOW_FILL, XL_YELLOW_TEXT),
        ("待外部反馈", XL_ORANGE_FILL, XL_ORANGE_TEXT),
        ("未开始", XL_GRAY_FILL, XL_GRAY_TEXT),
        ("已暂停", XL_BLUE_FILL, XL_BLUE_TEXT),
        ("有逾期", XL_RED_FILL, XL_RED_TEXT),
        ("存在暂停", XL_BLUE_FILL, XL_BLUE_TEXT),
    ]
    for status, bg, fg in statuses:
        formula = f'${status_col}{first_row}="{status}"'
        ws.conditional_formatting.add(
            cell_range,
            FormulaRule(formula=[formula], fill=fill(bg), font=Font(color=fg, bold=True))
        )


def add_risk_cf(ws, cell_range, first_row, risk_col):
    risks = [
        ("高", XL_RED_FILL, XL_RED_TEXT),
        ("中", XL_YELLOW_FILL, XL_YELLOW_TEXT),
        ("低", XL_GREEN_FILL, XL_GREEN_TEXT),
    ]
    for risk, bg, fg in risks:
        formula = f'${risk_col}{first_row}="{risk}"'
        ws.conditional_formatting.add(
            cell_range,
            FormulaRule(formula=[formula], fill=fill(bg), font=Font(color=fg, bold=True))
        )


def add_list_validation(ws, cell_range, options, prompt_title, prompt):
    formula = '"' + ",".join(options) + '"'
    dv = DataValidation(type="list", formula1=formula, allow_blank=True)
    dv.error = "请从下拉列表中选择有效值。"
    dv.errorTitle = "输入无效"
    dv.prompt = prompt
    dv.promptTitle = prompt_title
    dv.showErrorMessage = True
    dv.showInputMessage = True
    ws.add_data_validation(dv)
    dv.add(cell_range)


wb = Workbook()
ws_over = wb.active
ws_over.title = "项目总览"
ws_sum = wb.create_sheet("品类汇总")
ws_detail = wb.create_sheet("品类明细")
ws_help = wb.create_sheet("填写说明")

wb.properties.title = TITLE
wb.properties.subject = "LX配件项目进度跟踪：总览、品类汇总与明细"
wb.properties.creator = "WorkBuddy"
wb.calculation.fullCalcOnLoad = True

categories = [
    "制动鼓刹双气室",
    "凸轮轴",
    "调整臂",
    "制动蹄铁总成",
    "导向臂",
    "双头轮毂螺栓",
    "U型螺栓",
]
status_options = ["未开始", "进行中", "待外部反馈", "已完成", "已暂停"]
priority_options = ["高", "中", "低"]
risk_options = ["低", "中", "高"]

# ---------------------------------------------------------------------------
# 品类明细：一行一个具体事项
# ---------------------------------------------------------------------------
detail_headers = [
    "序号", "品类", "事项名称", "优先级", "负责人", "交付物", "前置依赖",
    "计划开始", "计划完成", "实际开始", "实际完成", "完成率", "状态",
    "风险等级", "风险/问题", "下一步动作", "预算（元）", "实际成本（元）",
    "成本偏差（元）", "更新时间", "备注"
]
set_title(
    ws_detail,
    "品类明细跟踪表",
    "日常维护入口：每行一个具体事项；完成率、状态、风险、预算和实际成本在此维护，汇总自动联动。",
    len(detail_headers),
)
for idx, header in enumerate(detail_headers, 1):
    ws_detail.cell(row=4, column=idx, value=header)
style_header(ws_detail, 4, 1, len(detail_headers))

sample_rows = [
    ["制动鼓刹双气室", "图纸及技术资料确认", "高", "李哲", "签字版图纸/规格书", "客户图纸", date(2026,11,1), date(2026,11,5), date(2026,11,1), date(2026,11,4), 1.0, "已完成", "低", "无", "归档并同步项目群", 3000, 2800, date(2026,12,10), "示例"],
    ["制动鼓刹双气室", "样品送样", "高", "李哲", "样品及送样单", "图纸确认", date(2026,11,10), date(2026,11,12), date(2026,11,10), date(2026,11,12), 1.0, "已完成", "低", "无", "等待测试结果", 8000, 8500, date(2026,12,10), "示例"],
    ["制动鼓刹双气室", "样品测试", "高", "李哲", "测试报告/整改报告", "样品到厂", date(2026,11,20), date(2026,12,10), date(2026,11,20), None, 0.6, "进行中", "高", "测试数据未达客户标准", "12月15日前提交整改报告", 12000, 7000, date(2026,12,14), "已逾期"],
    ["制动鼓刹双气室", "报价及系统单", "高", "李哲", "报价单/系统单", "测试结论", date(2026,12,1), date(2026,12,18), date(2026,12,2), None, 0.5, "待外部反馈", "中", "客户尚未确认报价", "跟进客户确认报价", 22000, 9000, date(2026,12,14), "示例"],

    ["凸轮轴", "技术协议确认", "高", "王芳", "签字版技术协议", "客户需求", date(2026,11,5), date(2026,11,8), date(2026,11,5), date(2026,11,8), 1.0, "已完成", "低", "无", "启动供应商打样", 2500, 2400, date(2026,12,11), "示例"],
    ["凸轮轴", "供应商送样", "高", "王芳", "样品/到厂通知", "技术协议", date(2026,11,15), date(2026,12,5), date(2026,11,16), None, 0.7, "进行中", "中", "供应商模具进度延迟", "12月12日前确认模具完成", 10000, 6500, date(2026,12,14), "已逾期"],
    ["凸轮轴", "性能测试", "高", "王芳", "性能测试报告", "样品到厂", date(2026,12,10), date(2026,12,25), None, None, 0.0, "未开始", "中", "依赖样品到厂", "样品到厂后安排测试", 15000, 0, date(2026,12,14), "示例"],
    ["凸轮轴", "报价评审", "中", "王芳", "内部评审版报价单", "测试报告", date(2026,12,20), date(2026,12,30), None, None, 0.0, "未开始", "低", "无", "测试完成后启动评审", 10500, 0, date(2026,12,14), "示例"],

    ["调整臂", "图纸拆分", "中", "张伟", "拆分后的零件图", "客户图纸", date(2026,11,1), date(2026,11,3), date(2026,11,1), date(2026,11,3), 1.0, "已完成", "低", "无", "归档", 1800, 1700, date(2026,12,8), "示例"],
    ["调整臂", "送样", "中", "张伟", "样品及送样单", "图纸拆分", date(2026,11,8), date(2026,11,10), date(2026,11,8), date(2026,11,10), 1.0, "已完成", "低", "无", "等待测试", 6000, 5800, date(2026,12,8), "示例"],
    ["调整臂", "测试验证", "中", "张伟", "测试验证报告", "送样", date(2026,11,12), date(2026,11,22), date(2026,11,12), date(2026,11,22), 1.0, "已完成", "低", "无", "进入系统单流程", 9000, 8800, date(2026,12,8), "示例"],
    ["调整臂", "系统单及归档", "中", "张伟", "系统单/归档包", "测试报告", date(2026,11,25), date(2026,12,15), date(2026,11,25), None, 0.8, "进行中", "低", "无", "12月15日前完成归档", 9200, 6000, date(2026,12,14), "示例"],

    ["制动蹄铁总成", "工艺方案确认", "高", "陈静", "签字版工艺方案", "客户图纸", date(2026,10,20), date(2026,10,25), date(2026,10,20), date(2026,10,25), 1.0, "已完成", "低", "无", "启动开模", 4000, 3900, date(2026,12,12), "示例"],
    ["制动蹄铁总成", "开模", "高", "陈静", "模具/试模样件", "工艺方案", date(2026,10,26), date(2026,12,20), date(2026,10,28), None, 0.3, "已暂停", "高", "模具厂排产冲突", "12月16日前确认新排期", 30000, 12000, date(2026,12,14), "高风险"],
    ["制动蹄铁总成", "试制送样", "高", "陈静", "试制样品/送样单", "开模完成", date(2026,12,21), date(2027,1,10), None, None, 0.0, "未开始", "中", "依赖开模完成", "开模完成后安排试制", 12000, 0, date(2026,12,14), "示例"],
    ["制动蹄铁总成", "测试及报价", "高", "陈静", "测试报告/报价单", "试制送样", date(2027,1,11), date(2027,1,25), None, None, 0.0, "未开始", "中", "依赖测试结果", "测试完成后报价", 6000, 0, date(2026,12,14), "示例"],

    ["导向臂", "需求确认", "中", "刘洋", "需求确认单", "客户需求", date(2026,11,10), date(2026,11,12), date(2026,11,10), date(2026,11,12), 1.0, "已完成", "低", "无", "启动询价", 1200, 1100, date(2026,12,13), "示例"],
    ["导向臂", "供应商询价", "中", "刘洋", "供应商报价对比表", "需求确认", date(2026,11,15), date(2026,12,1), date(2026,11,15), None, 0.6, "待外部反馈", "中", "两家供应商尚未报价", "12月13日前催办报价", 3000, 1800, date(2026,12,14), "已逾期"],
    ["导向臂", "送样", "中", "刘洋", "样品/送样单", "供应商确定", date(2026,12,5), date(2026,12,15), None, None, 0.0, "未开始", "低", "依赖供应商确定", "确定供应商后送样", 8000, 0, date(2026,12,14), "示例"],
    ["导向臂", "测试", "中", "刘洋", "测试报告", "送样", date(2026,12,16), date(2026,12,28), None, None, 0.0, "未开始", "低", "依赖测试排期", "送样后安排测试", 5800, 0, date(2026,12,14), "示例"],

    ["双头轮毂螺栓", "技术资料确认", "高", "赵磊", "签字版技术资料", "客户图纸", date(2026,11,1), date(2026,11,4), date(2026,11,1), date(2026,11,4), 1.0, "已完成", "低", "无", "启动送样", 2000, 1900, date(2026,12,12), "示例"],
    ["双头轮毂螺栓", "送样", "高", "赵磊", "样品/送样单", "技术资料", date(2026,11,10), date(2026,11,12), date(2026,11,10), date(2026,11,12), 1.0, "已完成", "低", "无", "等待盐雾测试", 9000, 9200, date(2026,12,12), "示例"],
    ["双头轮毂螺栓", "盐雾测试", "高", "赵磊", "盐雾测试报告", "送样", date(2026,11,20), date(2026,12,18), date(2026,11,20), None, 0.75, "进行中", "中", "盐雾测试周期较长", "12月18日前获取报告", 12000, 8000, date(2026,12,14), "示例"],
    ["双头轮毂螺栓", "报价及系统单", "高", "赵磊", "报价单/系统单", "测试报告", date(2026,12,19), date(2026,12,28), None, None, 0.0, "未开始", "低", "依赖测试报告", "报告完成后报价", 9000, 0, date(2026,12,14), "示例"],

    ["U型螺栓", "图纸确认", "低", "孙悦", "签字版图纸", "客户图纸", date(2026,11,5), date(2026,11,6), date(2026,11,5), date(2026,11,6), 1.0, "已完成", "低", "无", "启动打样", 800, 750, date(2026,12,10), "示例"],
    ["U型螺栓", "打样", "低", "孙悦", "打样品", "图纸确认", date(2026,11,15), date(2026,12,10), date(2026,11,18), None, 0.4, "进行中", "低", "无", "12月10日前完成打样", 4500, 1800, date(2026,12,14), "示例"],
    ["U型螺栓", "试装配", "低", "孙悦", "试装配记录", "打样品", date(2026,12,11), date(2026,12,18), None, None, 0.0, "未开始", "低", "依赖打样品", "打样完成后试装配", 5000, 0, date(2026,12,14), "示例"],
    ["U型螺栓", "报价", "低", "孙悦", "报价单", "试装配结果", date(2026,12,19), date(2026,12,22), None, None, 0.0, "未开始", "低", "无", "试装配完成后报价", 4700, 0, date(2026,12,14), "示例"],
]

DETAIL_FIRST = 5
DETAIL_LAST = DETAIL_FIRST + len(sample_rows) - 1
for offset, row_data in enumerate(sample_rows):
    r = DETAIL_FIRST + offset
    ws_detail.cell(row=r, column=1, value=f'=IF(C{r}="","",ROW()-4)')
    # row_data maps to columns B:R, then T:U; S is formula
    for col_idx, value in enumerate(row_data[:17], start=2):
        ws_detail.cell(row=r, column=col_idx, value=value)
    ws_detail.cell(row=r, column=19, value=f'=IF(OR(Q{r}="",R{r}=""),"",R{r}-Q{r})')
    ws_detail.cell(row=r, column=20, value=row_data[17])
    ws_detail.cell(row=r, column=21, value=row_data[18])

style_body(ws_detail, DETAIL_FIRST, DETAIL_LAST, 1, len(detail_headers), row_height=44)
for r in range(DETAIL_FIRST, DETAIL_LAST + 1):
    for c in [8, 9, 10, 11, 20]:
        ws_detail.cell(row=r, column=c).number_format = "yyyy-mm-dd"
        ws_detail.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center")
    ws_detail.cell(row=r, column=12).number_format = "0%"
    ws_detail.cell(row=r, column=12).alignment = Alignment(horizontal="center", vertical="center")
    for c in [17, 18, 19]:
        ws_detail.cell(row=r, column=c).number_format = '¥#,##0.00;[Red]-¥#,##0.00'
        ws_detail.cell(row=r, column=c).alignment = Alignment(horizontal="right", vertical="center")
    ws_detail.cell(row=r, column=19).fill = fill(XL_CALC)
    for c in [1, 4, 5, 13, 14]:
        ws_detail.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

# Column widths
detail_widths = [7, 20, 24, 9, 10, 24, 20, 12, 12, 12, 12, 10, 14, 10, 30, 32, 14, 14, 14, 12, 16]
for i, width in enumerate(detail_widths, 1):
    ws_detail.column_dimensions[get_column_letter(i)].width = width

ws_detail.freeze_panes = "C5"
ws_detail.auto_filter.ref = f"A4:U{DETAIL_LAST}"
ws_detail.sheet_view.zoomScale = 80
ws_detail.sheet_properties.tabColor = XL_PRIMARY
ws_detail.print_title_rows = "1:4"
ws_detail.page_setup.orientation = "landscape"
ws_detail.page_setup.fitToWidth = 1
ws_detail.sheet_properties.pageSetUpPr.fitToPage = True

add_list_validation(ws_detail, "B5:B1000", categories, "品类", "请选择或新增品类。")
add_list_validation(ws_detail, "D5:D1000", priority_options, "优先级", "请选择高/中/低。")
add_list_validation(ws_detail, "M5:M1000", status_options, "状态", "请选择事项当前状态。")
add_list_validation(ws_detail, "N5:N1000", risk_options, "风险等级", "请选择低/中/高。")

ws_detail.conditional_formatting.add("L5:L1000", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=XL_PRIMARY, showValue=True))
add_status_cf(ws_detail, "M5:M1000", 5, "M")
add_risk_cf(ws_detail, "N5:N1000", 5, "N")
ws_detail.conditional_formatting.add(
    "I5:I1000",
    FormulaRule(formula=['AND($I5<>"",$I5<TODAY(),$M5<>"已完成")'], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True))
)
ws_detail.conditional_formatting.add(
    "S5:S1000",
    CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True))
)

# ---------------------------------------------------------------------------
# 品类汇总：公式引用明细
# ---------------------------------------------------------------------------
summary_headers = [
    "品类", "优先级", "负责人", "事项数", "已完成数", "进行中数", "未开始数",
    "逾期数", "完成率", "状态", "计划开始", "计划完成", "实际完成",
    "预算（元）", "实际成本（元）", "成本偏差（元）", "交付物", "依赖关系",
    "主要风险", "下一步"
]
set_title(
    ws_sum,
    "品类汇总表",
    "每个品类一行；事项数、完成率、状态、日期和成本由“品类明细”自动汇总，交付物/风险/下一步由项目经理维护。",
    len(summary_headers),
)
for idx, header in enumerate(summary_headers, 1):
    ws_sum.cell(row=4, column=idx, value=header)
style_header(ws_sum, 4, 1, len(summary_headers))

summary_meta = {
    "制动鼓刹双气室": ["高", "李哲", "图纸/样品/测试报告/报价单", "客户图纸、测试结论", "测试未达客户标准", "提交整改报告并确认报价"],
    "凸轮轴": ["高", "王芳", "技术协议/样品/测试报告/报价单", "供应商模具进度", "供应商模具进度延迟", "确认模具完成并安排测试"],
    "调整臂": ["中", "张伟", "图纸/样品/测试报告/系统单", "测试报告", "无重大风险", "完成系统单及归档"],
    "制动蹄铁总成": ["高", "陈静", "工艺方案/模具/样品/测试报告", "模具厂排产", "模具厂排产冲突", "确认新排期后恢复开模"],
    "导向臂": ["中", "刘洋", "需求单/报价对比/样品/测试报告", "供应商报价", "供应商报价延迟", "催办报价并确定供应商"],
    "双头轮毂螺栓": ["高", "赵磊", "技术资料/样品/盐雾报告/报价单", "盐雾测试周期", "盐雾测试周期较长", "获取盐雾报告并启动报价"],
    "U型螺栓": ["低", "孙悦", "图纸/打样品/试装配记录/报价单", "打样进度", "无重大风险", "完成打样并安排试装配"],
}

SUM_FIRST = 5
SUM_LAST = SUM_FIRST + len(categories) - 1
for i, category in enumerate(categories):
    r = SUM_FIRST + i
    ws_sum.cell(row=r, column=1, value=category)
    meta = summary_meta[category]
    ws_sum.cell(row=r, column=2, value=meta[0])
    ws_sum.cell(row=r, column=3, value=meta[1])
    ws_sum.cell(row=r, column=4, value=f'=COUNTIF(\'品类明细\'!$B$5:$B$1000,$A{r})')
    ws_sum.cell(row=r, column=5, value=f'=COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"已完成")')
    ws_sum.cell(row=r, column=6, value=f'=COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"进行中")+COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"待外部反馈")+COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"已暂停")')
    ws_sum.cell(row=r, column=7, value=f'=COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"未开始")')
    ws_sum.cell(row=r, column=8, value=f'=COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$I$5:$I$1000,"<"&TODAY(),\'品类明细\'!$I$5:$I$1000,"<>",\'品类明细\'!$M$5:$M$1000,"<>已完成")')
    ws_sum.cell(row=r, column=9, value=f'=IFERROR(AVERAGEIF(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$L$5:$L$1000),"")')
    ws_sum.cell(row=r, column=10, value=f'=IF(D{r}=0,"",IF(E{r}=D{r},"已完成",IF(G{r}=D{r},"未开始",IF(H{r}>0,"有逾期",IF(COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$M$5:$M$1000,"已暂停")>0,"存在暂停",IF(F{r}>0,"进行中","待外部反馈"))))))')
    ws_sum.cell(row=r, column=11, value=f'=IF(COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$H$5:$H$1000,">0")=0,"",MINIFS(\'品类明细\'!$H$5:$H$1000,\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$H$5:$H$1000,">0"))')
    ws_sum.cell(row=r, column=12, value=f'=IF(COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$I$5:$I$1000,">0")=0,"",MAXIFS(\'品类明细\'!$I$5:$I$1000,\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$I$5:$I$1000,">0"))')
    ws_sum.cell(row=r, column=13, value=f'=IF(COUNTIFS(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$K$5:$K$1000,">0")=0,"",MAXIFS(\'品类明细\'!$K$5:$K$1000,\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$K$5:$K$1000,">0"))')
    ws_sum.cell(row=r, column=14, value=f'=SUMIF(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$Q$5:$Q$1000)')
    ws_sum.cell(row=r, column=15, value=f'=SUMIF(\'品类明细\'!$B$5:$B$1000,$A{r},\'品类明细\'!$R$5:$R$1000)')
    ws_sum.cell(row=r, column=16, value=f'=IF(OR(N{r}="",O{r}=""),"",O{r}-N{r})')
    ws_sum.cell(row=r, column=17, value=meta[2])
    ws_sum.cell(row=r, column=18, value=meta[3])
    ws_sum.cell(row=r, column=19, value=meta[4])
    ws_sum.cell(row=r, column=20, value=meta[5])

SUM_TOTAL = SUM_LAST + 1
ws_sum.cell(row=SUM_TOTAL, column=1, value="合计")
for c in [4, 5, 6, 7, 8, 14, 15]:
    letter = get_column_letter(c)
    ws_sum.cell(row=SUM_TOTAL, column=c, value=f"=SUM({letter}{SUM_FIRST}:{letter}{SUM_LAST})")
ws_sum.cell(row=SUM_TOTAL, column=9, value='=IFERROR(AVERAGE(\'品类明细\'!$L$5:$L$1000),"")')
ws_sum.cell(row=SUM_TOTAL, column=10, value=f'=IF(D{SUM_TOTAL}=0,"",IF(E{SUM_TOTAL}=D{SUM_TOTAL},"已完成",IF(H{SUM_TOTAL}>0,"有逾期","进行中")))')
ws_sum.cell(row=SUM_TOTAL, column=16, value=f'=IF(OR(N{SUM_TOTAL}="",O{SUM_TOTAL}=""),"",O{SUM_TOTAL}-N{SUM_TOTAL})')

style_body(ws_sum, SUM_FIRST, SUM_TOTAL, 1, len(summary_headers), row_height=52)
for r in range(SUM_FIRST, SUM_TOTAL + 1):
    for c in [11, 12, 13]:
        ws_sum.cell(row=r, column=c).number_format = "yyyy-mm-dd"
        ws_sum.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center")
    ws_sum.cell(row=r, column=9).number_format = "0.0%"
    ws_sum.cell(row=r, column=9).alignment = Alignment(horizontal="center", vertical="center")
    for c in [14, 15, 16]:
        ws_sum.cell(row=r, column=c).number_format = '¥#,##0.00;[Red]-¥#,##0.00'
        ws_sum.cell(row=r, column=c).alignment = Alignment(horizontal="right", vertical="center")
    for c in [2, 3, 4, 5, 6, 7, 8, 10]:
        ws_sum.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for c in range(4, 17):
        ws_sum.cell(row=r, column=c).fill = fill(XL_CALC)

for c in range(1, len(summary_headers) + 1):
    cell = ws_sum.cell(row=SUM_TOTAL, column=c)
    cell.font = Font(name=FONT_NAME, size=10, bold=True, color=XL_HEADER_TEXT)
    cell.fill = fill(XL_DARK)
    cell.border = THIN_BORDER

summary_widths = [22, 9, 10, 9, 10, 10, 10, 9, 11, 14, 12, 12, 12, 14, 14, 14, 30, 24, 28, 32]
for i, width in enumerate(summary_widths, 1):
    ws_sum.column_dimensions[get_column_letter(i)].width = width

ws_sum.freeze_panes = "D5"
ws_sum.auto_filter.ref = f"A4:T{SUM_LAST}"
ws_sum.sheet_view.zoomScale = 80
ws_sum.sheet_properties.tabColor = XL_DARK
ws_sum.print_title_rows = "1:4"
ws_sum.page_setup.orientation = "landscape"
ws_sum.page_setup.fitToWidth = 1
ws_sum.sheet_properties.pageSetUpPr.fitToPage = True

add_list_validation(ws_sum, "A5:A100", categories, "品类", "请选择品类。")
add_list_validation(ws_sum, "B5:B100", priority_options, "优先级", "请选择高/中/低。")
ws_sum.conditional_formatting.add(f"I{SUM_FIRST}:I{SUM_LAST}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=XL_PRIMARY, showValue=True))
add_status_cf(ws_sum, f"J{SUM_FIRST}:J{SUM_LAST}", SUM_FIRST, "J")
ws_sum.conditional_formatting.add(f"H{SUM_FIRST}:H{SUM_LAST}", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))
ws_sum.conditional_formatting.add(f"P{SUM_FIRST}:P{SUM_LAST}", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))

# ---------------------------------------------------------------------------
# 项目总览：KPI + 汇总表 + 图表
# ---------------------------------------------------------------------------
set_title(
    ws_over,
    "LX配件项目进度总览",
    '="数据更新至："&TEXT(TODAY(),"yyyy-mm-dd")&" ｜ 示例数据，可直接替换；汇总由品类明细自动计算。"',
    12,
)

kpis = [
    ("品类总数", "=COUNTA('品类汇总'!$A$5:$A$11)", "0", XL_BLUE_FILL, XL_BLUE_TEXT),
    ("事项总数", "=COUNTA('品类明细'!$C$5:$C$1000)", "0", XL_BLUE_FILL, XL_BLUE_TEXT),
    ("整体完成率", '=IFERROR(AVERAGE(\'品类明细\'!$L$5:$L$1000),"")', "0.0%", XL_GREEN_FILL, XL_GREEN_TEXT),
    ("逾期事项", '=COUNTIFS(\'品类明细\'!$I$5:$I$1000,"<"&TODAY(),\'品类明细\'!$I$5:$I$1000,"<>",\'品类明细\'!$M$5:$M$1000,"<>已完成")', "0", XL_RED_FILL, XL_RED_TEXT),
    ("高风险事项", '=COUNTIF(\'品类明细\'!$N$5:$N$1000,"高")', "0", XL_YELLOW_FILL, XL_YELLOW_TEXT),
    ("预算执行率", '=IFERROR(SUM(\'品类明细\'!$R$5:$R$1000)/SUM(\'品类明细\'!$Q$5:$Q$1000),"")', "0.0%", XL_BLUE_FILL, XL_BLUE_TEXT),
]

for i, (label, formula, numfmt, bg, fg) in enumerate(kpis):
    start_col = 1 + i * 2
    end_col = start_col + 1
    start_letter = get_column_letter(start_col)
    end_letter = get_column_letter(end_col)
    ws_over.merge_cells(f"{start_letter}4:{end_letter}4")
    ws_over.merge_cells(f"{start_letter}5:{end_letter}6")
    label_cell = ws_over.cell(row=4, column=start_col, value=label)
    label_cell.font = Font(name=FONT_NAME, size=10, bold=True, color=XL_MUTED)
    label_cell.fill = fill(XL_CALC)
    label_cell.alignment = Alignment(horizontal="center", vertical="center")
    value_cell = ws_over.cell(row=5, column=start_col, value=formula)
    value_cell.font = Font(name=FONT_NAME, size=22, bold=True, color=fg)
    value_cell.fill = fill(bg)
    value_cell.alignment = Alignment(horizontal="center", vertical="center")
    value_cell.number_format = numfmt
    for r in range(4, 7):
        for c in range(start_col, end_col + 1):
            ws_over.cell(row=r, column=c).border = THIN_BORDER
ws_over.row_dimensions[4].height = 22
ws_over.row_dimensions[5].height = 26
ws_over.row_dimensions[6].height = 18

ws_over.conditional_formatting.add("G5", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))
ws_over.conditional_formatting.add("I5", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))
ws_over.conditional_formatting.add("K5", CellIsRule(operator="greaterThan", formula=["1"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))

over_headers = ["品类", "负责人", "事项数", "完成率", "状态", "计划完成", "逾期数", "主要风险", "下一步", "预算（元）", "实际成本（元）", "成本偏差（元）"]
for idx, header in enumerate(over_headers, 1):
    ws_over.cell(row=9, column=idx, value=header)
style_header(ws_over, 9, 1, len(over_headers))

OVER_FIRST = 10
OVER_LAST = OVER_FIRST + len(categories) - 1
for i in range(len(categories)):
    r = OVER_FIRST + i
    sr = SUM_FIRST + i
    mapping = {1: "A", 2: "C", 3: "D", 4: "I", 5: "J", 6: "L", 7: "H", 8: "S", 9: "T", 10: "N", 11: "O", 12: "P"}
    for c, source_col in mapping.items():
        ws_over.cell(row=r, column=c, value=f"='品类汇总'!{source_col}{sr}")

OVER_TOTAL = OVER_LAST + 1
ws_over.cell(row=OVER_TOTAL, column=1, value="合计")
for c in [3, 7, 10, 11, 12]:
    letter = get_column_letter(c)
    ws_over.cell(row=OVER_TOTAL, column=c, value=f"=SUM({letter}{OVER_FIRST}:{letter}{OVER_LAST})")
ws_over.cell(row=OVER_TOTAL, column=4, value='=IFERROR(AVERAGE(\'品类明细\'!$L$5:$L$1000),"")')
ws_over.cell(row=OVER_TOTAL, column=5, value=f'=IF(C{OVER_TOTAL}=0,"",IF(G{OVER_TOTAL}>0,"有逾期","进行中"))')

style_body(ws_over, OVER_FIRST, OVER_TOTAL, 1, len(over_headers), row_height=44)
for r in range(OVER_FIRST, OVER_TOTAL + 1):
    ws_over.cell(row=r, column=4).number_format = "0.0%"
    ws_over.cell(row=r, column=4).alignment = Alignment(horizontal="center", vertical="center")
    ws_over.cell(row=r, column=6).number_format = "yyyy-mm-dd"
    ws_over.cell(row=r, column=6).alignment = Alignment(horizontal="center", vertical="center")
    for c in [10, 11, 12]:
        ws_over.cell(row=r, column=c).number_format = '¥#,##0.00;[Red]-¥#,##0.00'
        ws_over.cell(row=r, column=c).alignment = Alignment(horizontal="right", vertical="center")
    for c in [2, 3, 5, 7]:
        ws_over.cell(row=r, column=c).alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    for c in range(1, 13):
        ws_over.cell(row=r, column=c).fill = fill(XL_CALC)

for c in range(1, 13):
    cell = ws_over.cell(row=OVER_TOTAL, column=c)
    cell.font = Font(name=FONT_NAME, size=10, bold=True, color=XL_HEADER_TEXT)
    cell.fill = fill(XL_DARK)
    cell.border = THIN_BORDER

over_widths = [22, 10, 9, 11, 14, 12, 9, 30, 34, 14, 14, 14]
for i, width in enumerate(over_widths, 1):
    ws_over.column_dimensions[get_column_letter(i)].width = width

ws_over.freeze_panes = "C10"
ws_over.sheet_view.zoomScale = 85
ws_over.sheet_properties.tabColor = XL_DARK
ws_over.page_setup.orientation = "landscape"
ws_over.page_setup.fitToWidth = 1
ws_over.sheet_properties.pageSetUpPr.fitToPage = True

ws_over.conditional_formatting.add(f"D{OVER_FIRST}:D{OVER_LAST}", DataBarRule(start_type="num", start_value=0, end_type="num", end_value=1, color=XL_PRIMARY, showValue=True))
add_status_cf(ws_over, f"E{OVER_FIRST}:E{OVER_LAST}", OVER_FIRST, "E")
ws_over.conditional_formatting.add(f"G{OVER_FIRST}:G{OVER_LAST}", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))
ws_over.conditional_formatting.add(f"L{OVER_FIRST}:L{OVER_LAST}", CellIsRule(operator="greaterThan", formula=["0"], fill=fill(XL_RED_FILL), font=Font(color=XL_RED_TEXT, bold=True)))

chart = BarChart()
chart.type = "bar"
chart.style = 10
chart.title = "各品类完成率"
chart.y_axis.title = "品类"
chart.x_axis.title = "完成率"
chart.x_axis.numFmt = "0%"
chart.x_axis.scaling.min = 0
chart.x_axis.scaling.max = 1
chart.height = 8
chart.width = 20
data = Reference(ws_over, min_col=4, min_row=9, max_row=OVER_LAST)
cats = Reference(ws_over, min_col=1, min_row=OVER_FIRST, max_row=OVER_LAST)
chart.add_data(data, titles_from_data=True)
chart.set_categories(cats)
chart.legend = None
ws_over.add_chart(chart, "A20")

# ---------------------------------------------------------------------------
# 填写说明
# ---------------------------------------------------------------------------
set_title(ws_help, "填写说明", "先看这一页，再维护明细；所有示例数据仅用于演示，可整体替换。", 2)
ws_help.column_dimensions["A"].width = 26
ws_help.column_dimensions["B"].width = 112
ws_help.sheet_properties.tabColor = XL_GRAY_TEXT
ws_help.freeze_panes = "A4"

help_rows = [
    ("section", "一、工作簿结构", ""),
    ("item", "项目总览", "领导视角：KPI、品类汇总、完成率图表。全部由明细和汇总公式自动生成，不要手填。"),
    ("item", "品类汇总", "每个品类一行：事项数、完成率、状态、日期、预算和成本自动汇总；交付物、依赖、主要风险、下一步由项目经理维护。"),
    ("item", "品类明细", "项目经理日常维护入口：一行一个具体事项。完成率、状态、风险、日期、预算、实际成本和下一步在此更新。"),
    ("section", "二、日常使用步骤", ""),
    ("item", "1. 替换示例数据", "在“品类明细”中删除或覆盖示例行，保留表头和公式列。新增事项时从下一行继续填写，序号和成本偏差公式会自动带出。"),
    ("item", "2. 维护品类信息", "在“品类汇总”中维护品类级优先级、负责人、交付物、依赖关系、主要风险和下一步。"),
    ("item", "3. 查看总览", "回到“项目总览”查看 KPI、品类状态和完成率图表；逾期、高风险、超预算会自动预警。"),
    ("item", "4. 新增品类", "在“品类汇总”插入一行并复制相邻公式；在“品类明细”新增该品类的事项；如品类较多，可同步扩展下拉选项。"),
    ("section", "三、状态与风险定义", ""),
    ("item", "未开始", "事项尚未启动，完成率通常为 0%。"),
    ("item", "进行中", "事项正在推进，完成率按实际进展填写。"),
    ("item", "待外部反馈", "已提交客户、供应商或测试方，等待外部回复。"),
    ("item", "已完成", "事项已完成并形成交付物，完成率填 100%。"),
    ("item", "已暂停", "事项因资源、排产或外部原因暂停，需在风险/问题中说明。"),
    ("item", "风险等级", "低：按计划推进；中：存在可能影响节点的问题；高：已影响或大概率影响关键节点。"),
    ("section", "四、字段与公式口径", ""),
    ("item", "完成率", "明细中由用户填写 0%–100%；汇总和总览按事项完成率取平均。"),
    ("item", "进行中数", "汇总口径包含：进行中、待外部反馈、已暂停。"),
    ("item", "逾期数", "计划完成日期早于今天，且状态不是“已完成”的事项数量。"),
    ("item", "成本偏差", "成本偏差 = 实际成本 − 预算。正数表示超预算，负数表示结余。"),
    ("item", "预算执行率", "预算执行率 = 实际成本合计 ÷ 预算合计；超过 100% 自动标红。"),
    ("item", "汇总状态", "全部完成→已完成；全部未开始→未开始；有逾期→有逾期；存在暂停→存在暂停；其余按推进情况显示。"),
    ("section", "五、颜色与预警", ""),
    ("item", "绿色", "已完成、低风险、达标。"),
    ("item", "黄色", "进行中、中风险、需要关注。"),
    ("item", "红色", "逾期、高风险、成本超预算。"),
    ("item", "蓝色/灰色", "已暂停、未开始等信息状态。"),
    ("section", "六、维护建议", ""),
    ("item", "公式列", "品类汇总 D:P 列、项目总览 KPI 和汇总区、品类明细 A/S 列为公式列，请不要手工覆盖。"),
    ("item", "日期格式", "日期请使用真实日期值，不要输入“12月15日”等文本，否则无法参与逾期判断和排序。"),
    ("item", "数据范围", "公式和下拉默认覆盖到第 1000 行；正常使用足够。超出后需扩展公式、下拉和条件格式范围。"),
    ("item", "示例数据", "当前 7 个品类、28 条事项均为演示数据，不代表真实项目进度。"),
]

row = 4
for kind, label, desc in help_rows:
    if kind == "section":
        ws_help.merge_cells(start_row=row, start_column=1, end_row=row, end_column=2)
        cell = ws_help.cell(row=row, column=1, value=label)
        cell.font = Font(name=FONT_NAME, size=11, bold=True, color=XL_HEADER_TEXT)
        cell.fill = fill(XL_PRIMARY)
        cell.alignment = Alignment(horizontal="left", vertical="center")
        ws_help.row_dimensions[row].height = 24
    else:
        ws_help.cell(row=row, column=1, value=label)
        ws_help.cell(row=row, column=2, value=desc)
        for c in [1, 2]:
            cell = ws_help.cell(row=row, column=c)
            cell.font = Font(name=FONT_NAME, size=10, bold=(c == 1), color=XL_TEXT)
            cell.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            cell.border = THIN_BORDER
        ws_help.row_dimensions[row].height = 34
    row += 1

ws_help.page_setup.orientation = "portrait"
ws_help.page_setup.fitToWidth = 1
ws_help.sheet_properties.pageSetUpPr.fitToPage = True

# Workbook-level view
wb.active = 0
wb.save(OUTPUT)
print(OUTPUT)
