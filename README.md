# DSA 智能决策工作台 — 每日自动更新部署说明

把本压缩包里的文件上传到你的 GitHub 仓库（如 `zl-202620/gupiao-touzi`）：

1. 覆盖上传 `index.html`、`data.json`、`scripts/update_data.py` 和 `.github/workflows/update-data.yml`（注意保留目录结构）。
2. 打开仓库顶部的 **Actions** 标签页，点击 **Daily Update Stock Data → Run workflow** 手动测试一次。
3. 之后每个工作日北京时间 **15:40** 会自动抓取最新 20 日收盘行情并更新 `data.json`，打开 `https://zl-202620.github.io/gupiao-touzi/` 即为最新实盘数据。
