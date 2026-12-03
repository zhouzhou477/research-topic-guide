# 研究选题向导

用已收集的 PDF 提取原文证据，梳理研究缺口、比较选题并导出简报。

## 两种体验

- **网页交互演示** 使用合成样例展示导入、筛选、证据核查、比较和导出流程。自选 PDF 在演示中仅显示文件清单。
- **完整 MVP** 在本人电脑运行，可读取真实、含文字层的 PDF。证据保留页码和原句。应用使用本机规则和问题模板，无需外部模型。

## 启动完整 MVP

需要 Python 3.10 或更新版本。Windows 用户可双击 `启动-MVP.cmd`。

```sh
python -m pip install -r requirements.txt
python app.py --port 8765
```

应用仅监听本机地址。请使用启动窗口提供的登录链接。PDF 与项目数据保存在本机。仓库不会包含使用者上传的资料。

GitHub Pages 提供项目入口、可下载的本机 MVP 和交互演示。Python 服务在启动完整 MVP 后运行。

## 项目提交材料

- [查看提交目录](./2026210531-周振宇-缺口挖掘助手/)
- [下载项目提交 ZIP](https://zhouzhou477.github.io/research-topic-guide/course-submission.zip)
