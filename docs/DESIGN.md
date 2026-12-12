# 设计系统摘要：remote-consult-dispatch

- 生成器：`uis/ui-ux-pro-max-skill`（query: `remote-consult-dispatch`）
- 主文件：`design-system/remote-consult-dispatch/MASTER.md`
- 令牌：`design-system/remote-consult-dispatch/tokens.css` / `tokens.json`
- 硬约束：`uis/UI_BASELINE.md`（冲突时以基线为准）
- 体检：`python3 cf_ui_ref.py --audit .`

## 令牌预览

```css
/* Design Tokens - Auto-generated */
/* Do not edit directly - modify tokens.json instead */

/* === PRIMITIVES === */
:root {

}

/* === SEMANTIC === */
:root {
  --color-primary: #6366F1;
  --color-on-primary: #000000;
  --color-secondary: #818CF8;
  --color-on-secondary: #0F172A;
  --color-accent: #059669;
  --color-on-accent: #000000;
  --color-background: #F5F3FF;
  --color-foreground: #312E81;
  --color-card: #FFFFFF;
  --color-card-foreground: #312E81;
  --color-muted: #EBEFF9;
  --color-muted-foreground: #475569;
  --color-border: #E0E7FF;
  --color-destructive: #DC2626;
  --color-on-destructive: #FFFFFF;
  --color-ring: #6366F1;
  --font-heading: Outfit, sans-serif;
  --font-body: "Work Sans", sans-serif;
  --space-xs: 4px;
  --space-sm: 8px;
  --space-md: 16px;
  --space-lg: 24px;
  --space-xl: 32px;
  --space-2xl: 48px;
  --space-3xl: 64px;
}

/* === COMPONENTS === */
:root {

}
```

## 待人工确认

- [ ] 主色是否为机构识别色，饱和度是否低于 60%
- [ ] 字体是否落到中文系统栈（不是 Fira Code 一类技术感字体）
- [ ] 语义四色是否齐全
- [ ] 是否补齐 radius / shadow / duration / ring 四组令牌
- [ ] `docs/ui-stack.md` 六项决策是否填实
