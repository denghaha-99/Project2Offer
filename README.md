# Project2Offer

本地优先（Local-First）的项目面试与简历生成工具。  
基于真实源码或实践文档，自动过滤脱敏后生成贴合项目细节的面试拷打题、隐患排雷与 STAR 简历模块。

## 核心特性

- **多源输入**：支持本地代码目录、公开 GitHub / Gitee 仓库链接、以及通用实践产物文档（PDF / Word / Markdown / TXT）。
- **本地脱敏与透明预览**：自动忽略依赖与构建目录，自动隐藏密钥、数据库密码、手机号与内网 IP，发送给模型前支持人工预览与编辑。
- **结构化输出**：生成项目概览与架构图、可直接复用的 STAR 简历段落、带关联文件位置与连环追问的高频面试题，以及真实代码隐患的高情商应对思路。
- **离线导出**：支持一键复制 Markdown 或导出单文件离线 HTML 报告。
- **自带模型 Key**：兼容所有 OpenAI 协议接口（DeepSeek / 通义千问 / 豆包 / Ollama 本地模型），零中间服务留存。

## 快速开始

```bash
# 1. 安装依赖
pip install -r requirements.txt

# 2. 启动本地服务（自动打开浏览器）
python app.py
```

启动后访问 `http://127.0.0.1:8765`，在右上角点击【配置模型】填入你的 API Key 即可使用（也可复制 `.env.example` 为 `.env` 预置配置）。
<img width="1920" height="919" alt="image" src="https://github.com/user-attachments/assets/30f432be-6065-4868-8f07-a2102c8f207f" />
<img width="1920" height="919" alt="image" src="https://github.com/user-attachments/assets/ebe685c8-7275-4b2d-aa93-33c835cc5f9e" />
<img width="1920" height="919" alt="image" src="https://github.com/user-attachments/assets/0516bae2-ae69-4ddf-bf74-b64306fcc564" />
<img width="1920" height="919" alt="image" src="https://github.com/user-attachments/assets/1cd16974-127c-4576-8cec-157a53697e58" />




