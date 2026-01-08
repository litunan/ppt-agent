# 微信搜索功能配置说明

## ✅ 已完成的配置

我已经将原项目（`backend/simpleOutline`）的微信搜索功能完整迁移到 LangGraph 项目中。

## 📁 新增文件

1. **`cache_utils.py`** - 缓存工具模块
   - 缓存搜索结果，避免重复请求
   - 提高响应速度
   - 缓存文件存储在 `cache/` 目录

2. **`weixin_search.py`** - 微信搜索核心模块
   - 搜狗微信搜索：`sogou_weixin_search()`
   - 获取真实URL：`get_real_url()`
   - 抓取文章内容：`get_article_content()`
   - 完整流程：`get_wechat_articles()`

3. **`test_weixin_search.py`** - 测试脚本
   - 验证搜索功能
   - 测试工具集成

4. **`.env.template`** - 环境变量模板
   - 配置示例
   - 参数说明

## 🔧 使用方式

### 方式1：使用 Mock 搜索（默认，适合开发）

```bash
# 在 .env 文件中
USE_MOCK_TOOLS=true
```

- **优点**：快速、稳定、无需网络
- **缺点**：内容是模板生成的假数据

### 方式2：使用真实微信搜索（生产环境）

```bash
# 在 .env 文件中
USE_MOCK_TOOLS=false
```

- **优点**：获取真实的微信公众号文章
- **缺点**：需要网络，速度较慢（每次搜索约10秒）

## 🧪 测试验证

刚才的测试结果显示：

```
✅ 成功获取 2 篇文章

【文章1】八部门联合发文!事关"人工智能+制造"...
  发布: 2026-01-07
  内容长度: 2000 字

【文章2】英伟达的下一次工业革命:人工智能工厂
  发布: 2026-01-07
  内容长度: 2000 字

搜索耗时: 9.84 秒
```

## 📊 工作原理

```
用户输入主题 → Outline Graph → should_search?
                                      │
                                      ▼ (主题 < 200字)
                                 search_node
                                      │
                                      ▼
                              document_search.invoke()
                                      │
                                      ▼
                         USE_MOCK_TOOLS == false?
                                      │
                         ┌────────────┴────────────┐
                         │                         │
                      (true)                    (false)
                         │                         │
                         ▼                         ▼
                  _mock_search_result()    _real_weixin_search()
                  返回模板数据                      │
                                                  ▼
                                          get_wechat_articles()
                                                  │
                                      ┌───────────┴───────────┐
                                      │                       │
                                      ▼                       ▼
                            sogou_weixin_search()    get_real_url()
                            搜索文章列表               解析真实URL
                                      │                       │
                                      └───────────┬───────────┘
                                                  ▼
                                        get_article_content()
                                        抓取文章正文
                                                  │
                                                  ▼
                                          返回格式化文本
```

## 📝 关键特性

### 1. 自动缓存
- 搜索结果会自动缓存到 `cache/` 目录
- 相同关键词再次搜索时直接读取缓存
- 大幅提高响应速度

### 2. 降级保护
- 即使微信搜索失败，也会自动降级到 Mock 数据
- 保证流程不中断

```python
try:
    result = _real_weixin_search(keyword)
except Exception:
    # 自动降级
    return _mock_search_result(keyword)
```

### 3. 内容截断
- 每篇文章内容限制为 2000 字
- 避免上下文过长影响 LLM 性能

### 4. 搜索数量控制
- 默认搜索 3 篇文章
- 可通过环境变量 `SEARCH_MAX_RESULTS` 调整

## ⚙️ 配置参数

在 `.env` 文件中配置：

```bash
# 是否使用 Mock 搜索
USE_MOCK_TOOLS=false

# 搜索文章数量（建议 2-5 篇）
SEARCH_MAX_RESULTS=3

# 是否启用缓存
ENABLE_CACHE=true
```

## 🚀 快速开始

### 1. 安装依赖

```bash
cd backend/langgraph_agents
conda activate trainppt
pip install requests lxml
```

### 2. 配置环境变量

```bash
# 复制模板
cp .env.template .env

# 编辑 .env
USE_MOCK_TOOLS=false  # 启用真实搜索
```

### 3. 测试搜索

```bash
python test_weixin_search.py
```

### 4. 启动服务

```bash
cd /Users/anthony/Desktop/my/TrainPPTAgent-main
./start_langgraph.sh start
```

## 📈 性能对比

| 指标 | Mock 搜索 | 真实搜索 |
|------|-----------|----------|
| 响应时间 | <1ms | ~10秒 |
| 内容质量 | 模板数据 | 真实文章 |
| 网络依赖 | 无 | 需要 |
| 缓存支持 | - | 支持 |
| 适用场景 | 开发测试 | 生产环境 |

## 🔍 搜索结果示例

### Mock 搜索输出

```text
【文章1】人工智能的发展现状
人工智能是当前社会关注的重要话题。近年来，随着技术的发展和应用场景的拓展，
人工智能领域取得了显著进展。专家指出，未来五年将是人工智能发展的关键时期。

【文章2】如何理解人工智能
人工智能的核心概念包括多个方面。首先，需要了解其基本原理；
其次，要掌握实际应用方法；最后，还需关注最新发展趋势。
```

### 真实搜索输出

```text
【文章1】八部门联合发文!事关"人工智能+制造"
发布时间: 2026-01-07
链接: https://mp.weixin.qq.com/s?...

为投资者提供专业资讯服务。资讯传递价值，专业伴随成长！
——腾讯官方证券投资平台

"见证历史"这几个字自选哥这几天都有点说腻了！相信很多股友炒股时间不长，
却一直在见证历史，也算是弥补了炒股人生中的一点遗憾了。

2026年1月7日，A股收出了一个必将载入史册的K线——上证指数，十四连阳...

【文章2】英伟达的下一次工业革命:人工智能工厂
发布时间: 2026-01-07
链接: https://mp.weixin.qq.com/s?...

英伟达CEO黄仁勋在CES 2026上表示，我们正处于一场新工业革命的开端...
```

## ⚠️ 注意事项

### 1. 搜狗反爬虫
- 搜狗可能会封IP或要求验证码
- 建议使用缓存减少请求频率
- 可以配置代理IP（需修改代码）

### 2. 网络稳定性
- 真实搜索需要稳定网络
- 建议设置超时时间（默认30秒）
- 失败时会自动降级到Mock

### 3. 内容合规
- 仅用于技术研究和学习
- 遵守微信公众号内容使用规范
- 注意数据隐私保护

## 🛠️ 故障排除

### 问题1：导入错误

```
ImportError: attempted relative import with no known parent package
```

**解决**：已在代码中添加兼容处理，支持相对和绝对导入

### 问题2：搜索失败

```
[WeixinSearch] 搜索失败，状态码: 403
```

**原因**：可能被搜狗反爬虫拦截

**解决**：
1. 稍等片刻再试
2. 使用缓存的结果
3. 临时切换到 Mock 模式

### 问题3：缓存过期

**清理缓存**：
```bash
rm -rf backend/langgraph_agents/cache/*
```

## 📚 参考资料

- 原实现：`backend/simpleOutline/weixin_search.py`
- 工具定义：`backend/langgraph_agents/tools.py`
- 测试脚本：`backend/langgraph_agents/test_weixin_search.py`

## 🎉 总结

✅ **已完成**：
- 微信搜索功能完整迁移
- 缓存机制实现
- Mock/真实搜索切换
- 降级保护
- 测试验证通过

✅ **可直接使用**：
- 设置 `USE_MOCK_TOOLS=false` 即可启用真实搜索
- 搜索结果会自动提供给 LLM 生成大纲
- 提高 PPT 内容的专业性和时效性

🚀 **开始使用**：
```bash
cd backend/langgraph_agents
echo "USE_MOCK_TOOLS=false" > .env
./start_langgraph.sh start
```

现在你的 LangGraph PPT Agent 已经具备真实的微信搜索能力了！
