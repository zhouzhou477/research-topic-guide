# 研究选题向导

用已收集的 PDF 提取原文证据，梳理研究缺口、比较选题并导出简报。

## 两种体验

- **网页交互演示** 使用合成样例展示导入、筛选、证据核查、比较和导出流程。自选 PDF 在演示中仅显示文件清单。
- **完整 MVP** 在本人电脑运行，可读取真实、含文字层的 PDF。证据保留页码和原句。应用使用本机规则和问题模板，无需外部模型。

## 启动完整 MVP

需要 Python 3.10 或更新版本。Windows 用户可双击 `启动-MVP.cmd`。启动脚本会检查依赖版本，必要时在应用目录的 `.venv` 安装指定版本。

```sh
python -m pip install -r requirements.txt
python app.py --port 8765
```

应用仅监听本机地址。请使用启动窗口提供的登录链接，并自行保管该地址。PDF 与提取文本保存在本机未加密的数据库中。共享电脑请使用样例，试用结束可删除当前项目。

PDF 解析使用 `pypdf 7.2.0`。每份文件的解析进程最多运行 30 秒，超时文件会标为读取失败，同批其他文件继续处理。此前下载过 MVP 的用户，请重新下载并启动新版。

GitHub Pages 提供项目入口、可下载的本机 MVP 和交互演示。Python 服务在启动完整 MVP 后运行。

## 项目提交材料

- [查看提交目录](https://github.com/zhouzhou477/research-topic-guide/tree/main/2026210531-%E5%91%A8%E6%8C%AF%E5%AE%87-%E7%BC%BA%E5%8F%A3%E6%8C%96%E6%8E%98%E5%8A%A9%E6%89%8B)
- [下载项目提交 ZIP](https://zhouzhou477.github.io/research-topic-guide/course-submission.zip)
