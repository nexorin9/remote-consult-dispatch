# UI 栈决策：remote-consult-dispatch

- 轮次：`round_064_20261110_011142`
- 生成：`cf_retrofit.py` 于 2026-11-17 02:20:23（机器可证部分已填，其余必须人工或模型填实）
- 渲染栈（已核）：`pyqt` / Qt（PySide6 桌面）
- 令牌文件（已核）：`design-system/remote-consult-dispatch/tokens.css`
- 硬约束：`uis/UI_BASELINE.md`

> 下面六项决策里仍为空的行，是补建还没完成的部分。空着就是没做完。

# 选型包（参考候选）

- 场景：remote consult dispatch
- 渲染栈：pyqt
- 生成方式：`cf_ui_ref.py --brief`，数据源 `uis/SOURCES.json` 与 `uis/*/data/`
- 硬约束：[`uis/UI_BASELINE.md`](../uis/UI_BASELINE.md)

## 一、栈的判断

Qt / PySide6：Qt 默认样式是本项目「像半成品」的最大来源。必须提供 theme.qss 覆盖 10 个以上控件，令牌用模板注入；做不到就改本地 Web 工作台。

## 二、视觉方向候选

**Data-Dense Dashboard**（`data-dense-dashboard`，BI/Analytics，复杂度 Medium）
- 关键词：Multiple charts/widgets, data tables, KPI cards, minimal padding, grid layout, space-efficient, maximum data visibility
- 适用：Business intelligence dashboards, financial analytics, enterprise reporting, operational dashboards, data warehousing
- 禁用场景：Marketing dashboards, consumer-facing analytics, simple reporting
- 效果与动效：Hover tooltips, chart zoom on click, row highlighting on hover, smooth filter animations, data loading spinners
- 令牌建议：--grid-gap: 8px, --card-padding: 12px, --font-size-small: 12px, --table-row-height: 36px, --sidebar-width: 240px, --header-height: 56px
- 可访问性要求：risk:low|requires:contrast-text-4.5,keyboard,visible-focus,reduced-motion

**Flat Design**（`flat-design`，General，复杂度 Low）
- 关键词：2D, minimalist, bold colors, no shadows, clean lines, simple shapes, typography-focused, modern, icon-heavy
- 适用：Web apps, mobile apps, cross-platform, startup MVPs, user-friendly, SaaS, dashboards, corporate
- 禁用场景：Complex 3D, premium/luxury, artistic portfolios, immersive experiences, high-detail
- 效果与动效：No gradients/shadows, simple hover (color/opacity shift), fast loading, clean transitions (150-200ms ease), minimal icons
- 令牌建议：--shadow: none, --color-palette: 4-6 solid, --border-radius: 2px, --gradient: none, --icons: simplified SVG, --animation: minimal 150-200ms
- 可访问性要求：risk:low|requires:contrast-text-4.5,keyboard,visible-focus,reduced-motion

## 三、配色候选（需按 UI_BASELINE 第四节覆盖）

**Remote Work/Collaboration Tool**：主 #6366F1 / 强调 #059669 / 底 #F5F3FF / 文字 #312E81 / 边框 #E0E7FF
- 说明：Calm indigo + success green [Accent adjusted from #10B981]
**SaaS (General)**：主 #2563EB / 强调 #EA580C / 底 #F8FAFC / 文字 #1E293B / 边框 #E2E8F0
- 说明：Trust blue + orange CTA contrast [Accent adjusted from #F97316]

## 四、字体候选

**Classic Elegant**（Serif + Sans）：标题 Playfair Display / 正文 Inter
- 调性：elegant, luxury, sophisticated, timeless, premium, editorial
**Modern Professional**（Sans + Sans）：标题 Poppins / 正文 Open Sans
- 调性：modern, professional, clean, corporate, friendly, approachable
- 中文必须落到 `PingFang SC / HarmonyOS Sans / Source Han Sans / Microsoft YaHei`，不联网加载中文字体。

## 五、动效候选

**Hover Micro-interaction**（强度 Subtle）：hover
- 时长 150-200ms，缓动 power1.out
- 注意：Runs on transform/opacity only so it stays on the compositor thread
**Hover Micro-interaction**（强度 Standard）：hover
- 时长 200-300ms，缓动 power2.out
- 注意：quickTo() avoids GC churn on lists with 20+ hoverable cards

## 六、必读规范条目

- 未命中，按 `uis/INDEX.md` 的「要写一个核查工作台界面」路线手工取用。
- Qt 项目：以上篇目是 Web 实现，取其中的信息层级、焦点与交互纪律，落到 QSS 与 QTableView 上。

## 七、参考仓库


## 八、下一步

```bash
python3 cf_ui_ref.py --design-system -p "<产品名>" --query "remote consult dispatch" --stack pyqt --out <项目根>
python3 cf_ui_ref.py --audit <项目根>
```
