export default {
  sheets: [
    {
      name: "事项台账",
      rows: [
        [{ v: "BYF 微信聊天事项台账 · 2026-10-24 至 2026-12-09（来源：采购协作群真实聊天记录）", style: "title" }],
        ["序号", "发起日期", "项目/部件", "询价单号", "类别", "关键细节（数量/规格/要求）", "关键时间点", "责任人/参与人", "当前状态", "待办/下一步", "最新进展（含来源时间）"].map(x => ({ v: x, style: "th" })),

        [1, { d: "2026-10-24", style: "date" }, "钢圈", "XJ1326102401", "客户询价·重点紧急", "一年15万个；需确认打样时间、INMETRO认证流程（客人协助）；样品约73mm，客人要求开口最大允许尺寸74mm", "10-26承诺下班前回复预计答复时间；10-28(周三)前答复剩余3个问题及成本影响", "刘塬(采购)、魏锦星(质检)、技术李工/韦邓江", "跟进中", "确认尺寸变动是否影响成本并补复客人；跟进模具调整评估", "10-28 22:01 客人回复：端部轻微张开可接受，但要求设定开口最大允许尺寸74mm（魏锦星已收到）"],
        [2, { d: "2026-11-04", style: "date" }, "6005-T5 双腔矩形铝型材", "XJ1326110401", "客户询价", "6005-T5 双腔矩形铝型材构件，具体规格见询价单", "11-04发起，当日采购已确认收到", "李小莹(pur)、刘塬(采购)", "待报价", "安排报价并回复客人", "11-05 07:46 李小莹确认OK，暂无后续报价记录"],
        [3, { d: "2026-11-09", style: "date" }, "恒温阀（设备替换）", "XJ1326110901", "客户询价", "客人设备需替换恒温阀；下端塑料件缺图纸，材质尺寸未明确", "11-16确定报价口径：注明客人未明确尺寸/材质，按我方所选材质尺寸报价", "李小莹(pur)、刘塬(采购)", "跟进中", "按既定口径出具报价；如客人提供图纸再复核", "11-16 19:38 Lina确认：报价时注明客人未明确尺寸和材质，按我方报价对应材质尺寸"],
        [4, { d: "2026-11-30", style: "date" }, "铝型材（重复询价）", "XJ1326113001", "客户询价·重复", "与前期5款铝型材中的一款重复", "11-30 13:39 刘塬确认已报过价", "刘塬(采购)、李小莹(pur)", "已闭环", "无需重复报价", "11-30 13:42 Lina回复“好的”，事项关闭"],
        [5, { d: "2026-12-02", style: "date" }, "偏心组件（五款·大货核验）", "—", "大货/出货", "工厂大货实物照片与客户样品照片比对；工厂仍在生产，尚未包装打托", "12-03 01:17 大货照片已转发客人，客人无异常反馈", "BYF质检、乔乔、Grace", "已闭环", "正常出货；包装打托后补齐照片", "12-03 01:17 Lina通知客人无异常、正常出货；乔乔07:11收到"],
        [6, { d: "2026-12-07", style: "date" }, "小拖车支腿（轻型）", "XJ1326120701", "客户询价·大客户", "大客户轻型拖车支腿；数量先报4500pcs/年，后更正为8000pcs以上/年", "12-07 21:50 更正数量口径", "技术李工、李小莹(pur)、刘塬(采购)", "待报价", "按8000pcs+/年口径安排报价", "12-07 20:27 技术李工收到；数量当日两次更新"],
        [7, { d: "2026-12-09", style: "date" }, "板簧（重点项目）", "XJ1326120901", "客户询价·重点", "大客户重点板簧项目", "12-09 要求当天提供报价", "技术李工、李小莹(pur)、刘塬(采购)", "待报价", "当天出具报价并回复客人", "12-09 10:50 刘塬确认收到；暂无报价回执记录"],

        [null],
        [{ v: "状态统计", style: "total_lbl" }, { v: "事项总数", style: "total_lbl" }, { f: "=COUNTA(C3:C9)", style: "total_val" }, { v: "跟进中", style: "total_lbl" }, { f: '=COUNTIF(I3:I9,"跟进中")', style: "total_val" }, { v: "待报价", style: "total_lbl" }, { f: '=COUNTIF(I3:I9,"待报价")', style: "total_val" }, { v: "已闭环", style: "total_lbl" }, { f: '=COUNTIF(I3:I9,"已闭环")', style: "total_val" }]
      ],
      styles: {
        title: { bold: true, size: 13, color: "#FFFFFF", fill: "#2F5597", align: "left", valign: "center" },
        th: { bold: true, color: "#FFFFFF", fill: "#4472C4", align: "center", valign: "center", wrap: true, border: "thin" },
        td: { color: "#1A1A1A", valign: "top", wrap: true, border: "thin" },
        date: { format: "yyyy-mm-dd", align: "center" },
        seq: { align: "center" },
        total_lbl: { bold: true, fill: "#D9E2F3", color: "#1F3864" },
        total_val: { bold: true, fill: "#D9E2F3", color: "#1F3864", align: "center" },
      },
      styleRanges: [
        { range: "A1:K1", style: "title" },
        { range: "A2:K2", style: "th" },
        { range: "A3:K9", style: "td" },
      ],
      merges: ["A1:K1"],
      freeze: { rows: 2, cols: 1 },
      filter: "A2:K9",
      rowHeights: { "1": 30, "2": 30 },
      columns: { A: 6, B: 12, C: 22, D: 16, E: 18, F: 42, G: 36, H: 24, I: 11, J: 30, K: 44 },
      validations: [
        { range: "I3:I9", list: ["跟进中", "待报价", "已闭环"] },
      ],
      conditionalFormats: [
        { range: "I3:I9", op: "==", value: "已闭环", style: { fill: "#C6EFCE", color: "#006100" } },
        { range: "I3:I9", op: "==", value: "跟进中", style: { fill: "#FFEB9C", color: "#9C6500" } },
        { range: "I3:I9", op: "==", value: "待报价", style: { fill: "#FFC7CE", color: "#9C0006" } },
      ],
    },

    {
      name: "关键时间点",
      rows: [
        [{ v: "关键时间点 · 事项节点追踪（按聊天记录发生顺序）", style: "title2" }],
        ["序号", "日期时间", "项目/部件", "节点/事项", "责任人", "状态", "来源"].map(x => ({ v: x, style: "th" })),

        [1, { d: "2026-10-24 20:13", style: "datetime" }, "钢圈", "发起钢圈询价（15万个/年），要求确认打样时间与INMETRO认证", "Lina Gao", "已发起", "聊天记录"],
        [2, { d: "2026-10-26 13:30", style: "datetime" }, "钢圈", "承诺当日下班前回复客户预计答复时间", "魏锦星", "已完成", "聊天记录"],
        [3, { d: "2026-10-26 16:40", style: "datetime" }, "钢圈", "客户5个问题：2个已明确答复，3个预计周三(10-28)前答复", "魏锦星", "跟进中", "聊天记录"],
        [4, { d: "2026-10-26 16:43", style: "datetime" }, "钢圈", "要求周三答复客人时同步回复成本影响（无变动则免）", "Lina Gao", "跟进中", "聊天记录"],
        [5, { d: "2026-10-27 08:47", style: "datetime" }, "钢圈", "确认样品尺寸约73mm", "魏锦星", "已完成", "聊天记录"],
        [6, { d: "2026-10-28 17:34", style: "datetime" }, "门锁部件", "发出门锁部件回复报告（中英双语）", "魏锦星", "已完成", "文件记录"],
        [7, { d: "2026-10-28 22:01", style: "datetime" }, "门锁部件", "客人接受轻微张开，要求开口最大允许尺寸74mm", "Lina Gao", "已确认", "聊天记录"],
        [8, { d: "2026-11-04 21:56", style: "datetime" }, "铝型材6005", "发起铝型材询价，请采购协助", "Lina Gao", "已发起", "聊天记录"],
        [9, { d: "2026-11-05 07:46", style: "datetime" }, "铝型材6005", "采购确认收到", "李小莹", "待报价", "聊天记录"],
        [10, { d: "2026-11-09 18:17", style: "datetime" }, "恒温阀", "发起恒温阀替换询价", "Lina Gao", "已发起", "聊天记录"],
        [11, { d: "2026-11-16 19:38", style: "datetime" }, "恒温阀", "确定报价口径：注明尺寸/材质未明确，按我方报价", "Lina Gao", "已确认", "聊天记录"],
        [12, { d: "2026-11-30 13:39", style: "datetime" }, "铝型材1130", "确认已报过价（重复询价）", "刘塬", "已闭环", "聊天记录"],
        [13, { d: "2026-12-02 18:23", style: "datetime" }, "偏心组件", "发出大货与客户样品照片包", "BYF质检", "已完成", "文件记录"],
        [14, { d: "2026-12-03 01:17", style: "datetime" }, "偏心组件", "客人无异常反馈，通知正常出货", "Lina Gao", "已闭环", "聊天记录"],
        [15, { d: "2026-12-07 21:50", style: "datetime" }, "支腿", "数量更正为8000pcs以上/年", "Lina Gao", "待报价", "聊天记录"],
        [16, { d: "2026-12-09 10:44", style: "datetime" }, "板簧", "发起重点板簧询价，要求当天报价", "Lina Gao", "待报价", "聊天记录"],
      ],
      styles: {
        title2: { bold: true, size: 13, color: "#FFFFFF", fill: "#2F5597", align: "left", valign: "center" },
        th: { bold: true, color: "#FFFFFF", fill: "#4472C4", align: "center", valign: "center", wrap: true, border: "thin" },
        td: { color: "#1A1A1A", valign: "top", wrap: true, border: "thin" },
        datetime: { format: "yyyy-mm-dd hh:mm", align: "center" },
        seq: { align: "center" },
        status: { align: "center" },
      },
      styleRanges: [
        { range: "A1:G1", style: "title2" },
        { range: "A2:G2", style: "th" },
        { range: "A3:G18", style: "td" },
      ],
      merges: ["A1:G1"],
      freeze: { rows: 2, cols: 1 },
      filter: "A2:G18",
      rowHeights: { "1": 30, "2": 26 },
      columns: { A: 6, B: 18, C: 16, D: 48, E: 14, F: 11, G: 12 },
      validations: [
        { range: "F3:F18", list: ["已发起", "已完成", "已确认", "跟进中", "待报价", "已闭环"] },
      ],
      conditionalFormats: [
        { range: "F3:F18", op: "==", value: "已闭环", style: { fill: "#C6EFCE", color: "#006100" } },
        { range: "F3:F18", op: "==", value: "已确认", style: { fill: "#C6EFCE", color: "#006100" } },
        { range: "F3:F18", op: "==", value: "已完成", style: { fill: "#C6EFCE", color: "#006100" } },
        { range: "F3:F18", op: "==", value: "跟进中", style: { fill: "#FFEB9C", color: "#9C6500" } },
        { range: "F3:F18", op: "==", value: "待报价", style: { fill: "#FFC7CE", color: "#9C0006" } },
        { range: "F3:F18", op: "==", value: "已发起", style: { fill: "#D9E2F3", color: "#1F3864" } },
      ],
    },
  ],
};
