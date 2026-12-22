# 核心流程原型入口

本次以集中开发方式实现完整应用，没有虚构第11周历史原型。

可运行的最小端到端入口：

```powershell
# 在仓库根目录执行；先按 README 安装依赖
.venv/Scripts/python.exe src/prototype/demo_pipeline.py
```

该脚本在临时目录内编排四页模板故事并导出 JSON 和 PDF，验证结构化文本 → 插画关联 → 持久化 → 文档导出流程，不产生云端模型费用。
