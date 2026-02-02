# CACXMoon - EVE Online Moon Mining Analyzer

## 简介 / Introduction

CACXMoon 是一个用于 EVE Online 月球采矿分析的工具。它可以帮助玩家分析月球扫描数据，计算不同矿物组合的价值，并根据市场价格提供最优的采矿建议。

CACXMoon is a tool for EVE Online moon mining analysis. It helps players analyze moon scan data, calculate the value of different mineral compositions, and provide optimal mining recommendations based on market prices.

主要功能：
- 解析 EVE 客户端的月球扫描数据
- 计算手动采集和使用开采矿机开采两种方式的价值
- 根据实时市场价格进行价值评估
- 提供筛选和排序功能，快速找到高价值目标

Key features:
- Parse moon scan data from EVE client
- Calculate values for manual extraction and drill mining methods
- Evaluate values based on real-time market prices
- Provide filtering and sorting functions to quickly find high-value targets

## 快速开始 / Quick Start

### 环境要求 / Requirements

- Python 3.8+
- MongoDB 数据库
- EVE Online 游戏账户（用于获取扫描数据）

- Python 3.8+
- MongoDB database
- EVE Online game account (for obtaining scan data)

### 安装 / Installation

1. 克隆仓库 / Clone repository:
```bash
git clone <repository-url>
cd CACXMoon
```

2. 安装依赖 / Install dependencies:
```bash
pip install -r requirements.txt
```

3. 配置环境变量 / Configure environment variables:
```bash
export MONGODB_URL="mongodb://localhost:27017/cacxmoon"
export JANICE_API_KEY="your_janice_api_key"
```

4. 初始化数据库 / Initialize database:
访问 `/seed` 端点来填充初始数据
Access the `/seed` endpoint to populate initial data

### 运行应用 / Run Application

```bash
uvicorn app.main:app --reload
```

访问 `http://localhost:8000` 使用该工具。

Access `http://localhost:8000` to use the tool.

## 使用说明 / Usage

### 1. 数据输入 / Data Input

1. 在游戏中扫描月球资源分布
2. 复制扫描结果到 "数据输入 & 管理" 页面的文本框中
3. 点击 "提交扫描数据" 按钮

1. Scan moon resources in-game
2. Copy scan results to the textbox on the "数据输入 & 管理" page
3. Click the "提交扫描数据" button

### 2. 价值分析 / Value Analysis

在 "价值分析" 页面，你可以：

On the "价值分析" page, you can:

- 按区域、星座或星系筛选月球
- 按特定矿石类型筛选
- 设置月球等级要求
- 按名称、钻机价值或手动采集价值排序
- 限制显示结果数量

- Filter moons by region, constellation or solar system
- Filter by specific ore types
- Set moon rank requirements
- Sort by name, drilling value or manual extraction value
- Limit the number of displayed results

### 3. 系统管理 / System Management

- 使用 "初始化基础数据" 按钮加载游戏数据
- 使用 "更新市场价格" 按钮获取最新的市场价格

- Use "初始化基础数据" button to load game data
- Use "更新市场价格" button to get latest market prices

## 技术架构 / Technical Architecture

- 后端：FastAPI + MongoDB
- 前端：原生 HTML/CSS/JavaScript
- 数据源：EVE 官方 API 和 Janice 市场 API

- Backend: FastAPI + MongoDB
- Frontend: Native HTML/CSS/JavaScript
- Data sources: EVE official API and Janice Market API

## 贡献 / Contributing

欢迎提交 Issue 和 Pull Request。

Issues and Pull Requests are welcome.

## 许可证 / License

MIT