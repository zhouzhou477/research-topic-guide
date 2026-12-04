# 06-MVP · 研究选题向导

## 公网链接

- [GitHub Pages 项目入口](https://zhouzhou477.github.io/research-topic-guide/)
- [在线交互演示](https://zhouzhou477.github.io/research-topic-guide/demo.html)
- [完整 MVP 下载](https://zhouzhou477.github.io/research-topic-guide/research-topic-guide-mvp.zip)
- [GitHub 公开源码仓库](https://github.com/zhouzhou477/research-topic-guide)

公网演示使用合成案例。完整 MVP 在本机运行，可读取真实 PDF 正文并生成带 PDF 页码和原句的选题建议。GitHub Pages 提供演示和下载入口。

## 运行完整 MVP

1. 安装 Python 3.10 或更新版本，确认命令行能运行 `python`。下载并完整解压 MVP。
2. 在 Windows 双击 `启动-MVP.cmd`。缺少依赖或版本不一致时，脚本会在应用环境安装指定的 Flask 与 pypdf。应用在本机运行。
3. 先选择包内 `示例PDF` 目录的前三份 PDF。确认范围、打开证据页、选择题目并下载简报。只导入第四份课程安排记录，可以走证据不足的暂缓流程。
4. 再使用有权限处理的自备 PDF。正文、证据和项目状态保存在本机。首版采用可解释文本规则与问题模板，证据适用性由本人核对。

## 测试与待验证事项

当前发布版复验中，16 项集成测试通过，Chrome 主线跑通，比较页抽查的三条证据全部回查到对应 PDF 页与引句。以本人真实材料完成论文选题的签收属于后续试用。详见[复验测试记录](复验测试记录.md)、[发布版复验报告](复验报告.md)及[原独立验收报告](测试报告.md)。
