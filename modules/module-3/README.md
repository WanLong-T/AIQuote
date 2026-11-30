# 模块 3：投标模板分析

网页位于 `packages/bid-template-analysis`，本目录保存独立后端与业务运行代码。门户沿用现有模块 3 入口，开发端口为 3003；后端提供 `/api/module3`。

## 本地运行

1. 在仓库根目录安装前端依赖：`npm install`。
2. 创建 Python 虚拟环境并安装：`pip install -r modules/module-3/requirements.txt`。
3. 设置 `AIQUOTE_MODEL_BASE_URL`、`AIQUOTE_MODEL_API_KEY`、`AIQUOTE_MODEL_NAME`，或用 `AIQUOTE_MODEL_CONFIG` 指向本机私有配置文件。
4. 在仓库根目录运行 `Start-Module3-Web.ps1`。

模块 3 的项目上传、资料库和运行结果保存在仓库根目录的 `local_module3_runs`、`local_module3_catalog`；这些目录不提交。私有模型配置和 Python 环境也不提交。
