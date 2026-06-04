# Evidence-Backed Intelligence System 产品设计文档

> 版本：v0.1  
> 文档类型：Product Design + Technical Architecture  
> 产品暂定名：**SignalBrief / EvidenceIntel / EventLens**  
> 核心定位：**一个跨新闻、官方来源和社区平台的 evidence-backed intelligence system**

---

## 1. 产品一句话定位

本产品是一个多源证据驱动的事件情报系统。它从新闻、官方来源、研究资料、论坛和社区平台中抽取 claims，并为每个 claim 绑定支持证据、反方证据、来源类型、置信度、争议状态和可能演化路径。

它不是单纯告诉用户：

> “发生了什么？”

而是告诉用户：

> “哪些说法被证据支持，哪些仍然只是信号，哪些存在争议，接下来可能如何演化。”

英文定位：

> A cross-source evidence-backed intelligence system that extracts claims from news, official sources, and community platforms, links them to evidence, separates facts from signals and disputes, and analyzes how events may evolve.

---

## 2. 产品不是做什么

必须先排除错误方向。

### 2.1 不是普通新闻聚合器

普通新闻聚合器的逻辑是：

```text
抓新闻 → 去重 → 摘要 → 展示
```

这没有明显壁垒。Google News、Feedly、Perplexity、各类 RSS reader 和新闻 API 工具都可以做。

### 2.2 不是 AI 新闻总结器

“AI 帮我总结新闻”不是创新点。任何接入 LLM 和新闻 API 的产品都可以做。

### 2.3 不是预测未来的玄学系统

本产品不承诺预测未来。它只提供：

- 已确认事实
- 被报道但未完全确认的 claims
- 社区信号
- 争议信息
- 基于证据的影响分析
- 带置信度的 scenario analysis

### 2.4 不是“真相裁判”

本产品不应该宣称：

> “我们告诉你绝对真相。”

更准确的表达是：

> “我们展示证据链、来源分歧、置信度和推断边界。”

---

## 3. 产品核心价值

用户不缺新闻，用户缺的是：

1. 快速知道重要事件。
2. 分清事实、传闻、观点和推断。
3. 看到每个说法背后的证据。
4. 知道哪些社区信号值得继续追踪。
5. 理解事件可能如何演化。
6. 根据自己的身份、行业、地区和兴趣得到个性化影响分析。

产品价值从低到高分为四层：

| 层级 | 用户问题 | 产品回答 |
|---|---|---|
| L1 信息层 | 今天发生了什么？ | 事件摘要 |
| L2 证据层 | 这个说法有证据吗？ | Claim + Evidence |
| L3 判断层 | 这件事可信度多高？ | Confidence Score + Dispute Status |
| L4 情报层 | 这件事对我有什么影响？ | Personalized Impact + Scenarios |

---

## 4. 目标用户

### 4.1 第一阶段目标用户

MVP 不做全世界所有用户。第一阶段建议聚焦：

> AI / Robotics / Tech Policy 领域的知识工作者。

包括：

- AI/ML 学生
- Robotics 研究生
- 软件工程师
- AI startup founder
- 技术投资观察者
- 研究者
- 政策观察者
- 想跟踪 AI/Robotics 趋势的人

### 4.2 用户画像

#### Persona A：AI/Robotics 学生

需求：

- 想快速知道 AI/Robotics 最新趋势。
- 想找研究方向。
- 想看论文、公司、实验室和政策动态之间的关系。
- 不想每天刷大量新闻和论坛。

#### Persona B：AI Startup Founder

需求：

- 关注 AI regulation、funding、模型发布、开源项目、平台政策变化。
- 需要知道某个信号是否可信。
- 关心某个事件是否会影响产品、成本、合规和竞争格局。

#### Persona C：Tech Analyst / Investor

需求：

- 追踪公司、行业、政策、社区情绪。
- 识别早期信号。
- 区分 confirmed event 和 weak signal。
- 查看事件从 rumour 到 confirmation 的生命周期。

---

## 5. 核心创新点

### 5.1 Article-centric → Event-centric

传统新闻产品以 article 为中心：

```text
Article
- title
- source
- author
- publishedAt
- summary
```

本产品以 event 为中心：

```text
Event
- claims
- evidence
- entities
- timeline
- source comparison
- confidence score
- signal score
- dispute status
- possible scenarios
```

### 5.2 Summary-level citation → Claim-level evidence

普通 RAG/新闻总结通常只给整段回答附几个链接。问题是：链接存在不代表每个 claim 都被支持。

本产品把每个 claim 单独处理：

```text
Claim A → supported by official source
Claim B → reported by two news sources
Claim C → mentioned by community, unverified
Claim D → contradicted by another source
```

### 5.3 News-only → Multi-source evidence

数据来源包括：

- 官方来源
- 新闻来源
- 研究来源
- 社区平台
- 论坛讨论
- GitHub / issue / release 数据

但不同来源有不同权重。社区平台用于 signal detection，不直接当作 confirmed fact。

### 5.4 Fact vs Signal vs Dispute vs Inference

系统必须明确区分：

| 类型 | 含义 | 示例 |
|---|---|---|
| Verified Fact | 已确认事实 | 官方发布某产品 |
| Reported Claim | 媒体报道但未完全确认 | 某公司可能裁员 |
| Community Signal | 社区讨论信号 | HN/Reddit 用户大量讨论延迟问题 |
| Opinion | 主观看法 | 用户认为产品变差 |
| Disputed Claim | 来源之间冲突 | 官方否认，媒体报道称存在 |
| Inference | 基于证据的推断 | 可能增加 startup 合规成本 |

### 5.5 Event lifecycle tracking

事件不是一次性对象。它会演化：

```text
Weak signal → media report → official response → confirmation/dispute → impact → follow-up event
```

系统要追踪事件版本和状态变化。

---

## 6. 产品核心对象

### 6.1 Event

事件是产品的主对象。

```ts
type Event = {
  id: string;
  title: string;
  summary: string;
  category: EventCategory;
  status: EventStatus;
  importanceScore: number;
  confidenceScore: number;
  signalScore: number;
  firstSeenAt: Date;
  lastUpdatedAt: Date;
  region?: string[];
  entities: Entity[];
  claims: Claim[];
  timeline: TimelineItem[];
  sources: Source[];
};
```

Event status：

```ts
type EventStatus =
  | "weak_signal"
  | "reported"
  | "confirmed"
  | "disputed"
  | "debunked"
  | "resolved"
  | "developing";
```

---

### 6.2 Claim

Claim 是系统最重要的分析单位。

```ts
type Claim = {
  id: string;
  eventId: string;
  text: string;
  claimType: ClaimType;
  status: ClaimStatus;
  confidenceScore: number;
  evidenceCount: number;
  contradictionCount: number;
  createdAt: Date;
  updatedAt: Date;
};
```

Claim type：

```ts
type ClaimType =
  | "verified_fact"
  | "reported_claim"
  | "community_signal"
  | "opinion"
  | "inference"
  | "prediction"
  | "disputed_claim";
```

Claim status：

```ts
type ClaimStatus =
  | "confirmed"
  | "supported"
  | "unverified"
  | "disputed"
  | "contradicted"
  | "false"
  | "unclear";
```

---

### 6.3 Evidence

Evidence 是 claim 的证据节点。

```ts
type Evidence = {
  id: string;
  claimId: string;
  sourceId: string;
  url: string;
  title?: string;
  evidenceText?: string;
  supportType: SupportType;
  sourceReliabilityScore: number;
  extractedAt: Date;
};
```

Support type：

```ts
type SupportType =
  | "supports"
  | "contradicts"
  | "mentions"
  | "context"
  | "primary_evidence"
  | "secondary_report";
```

---

### 6.4 Source

```ts
type Source = {
  id: string;
  name: string;
  url: string;
  sourceType: SourceType;
  reliabilityScore: number;
  politicalBias?: string;
  domainExpertise?: string[];
  createdAt: Date;
};
```

Source type：

```ts
type SourceType =
  | "official"
  | "government"
  | "company"
  | "academic"
  | "news"
  | "forum"
  | "social"
  | "github"
  | "database";
```

Source 权重原则：

| 来源类型 | 事实权重 | 信号权重 | 用途 |
|---|---:|---:|---|
| 官方公告 | 高 | 中 | 事实确认 |
| 政府/监管/法院 | 高 | 中 | 事实确认 |
| 公司博客 | 中高 | 中 | 官方立场 |
| 主流新闻 | 中高 | 中 | 报道与背景 |
| 专业媒体 | 中 | 中高 | 领域解释 |
| Hacker News / Reddit | 低 | 高 | 社区信号 |
| X / 社交平台 | 低 | 高 | 实时信号 |
| 匿名爆料 | 很低 | 中 | 弱信号 |

---

### 6.5 CommunitySignal

社区信号必须单独建模，不能和事实混在一起。

```ts
type CommunitySignal = {
  id: string;
  eventId?: string;
  platform: "hackernews" | "reddit" | "github" | "x" | "forum";
  topic: string;
  volumeScore: number;
  sentiment: "positive" | "negative" | "mixed" | "neutral";
  credibilityScore: number;
  relatedClaims: string[];
  firstSeenAt: Date;
  lastSeenAt: Date;
};
```

---

### 6.6 Entity

```ts
type Entity = {
  id: string;
  name: string;
  entityType: EntityType;
  description?: string;
  aliases?: string[];
};
```

```ts
type EntityType =
  | "person"
  | "company"
  | "country"
  | "government"
  | "university"
  | "lab"
  | "technology"
  | "product"
  | "paper"
  | "policy"
  | "organization";
```

---

### 6.7 TimelineItem

```ts
type TimelineItem = {
  id: string;
  eventId: string;
  happenedAt: Date;
  description: string;
  sourceId?: string;
  confidenceScore: number;
};
```

---

## 7. Evidence Graph 设计

### 7.1 为什么不是普通 Event Graph

Event Graph 只表示：

```text
Entity → related_to → Event
Event → happened_in → Location
Company → affected_by → Policy
```

这不够。

本产品真正需要的是 Evidence Graph：

```text
Claim → supported_by → Evidence
Claim → contradicted_by → Evidence
Evidence → from → Source
Source → has_type → Official/News/Forum
Claim → belongs_to → Event
Event → involves → Entity
Event → evolves_into → Follow-up Event
```

### 7.2 Graph 示例

```text
Event: New AI regulation proposed

Claim A: Regulation applies to high-risk AI systems
  ├── supported_by: official government document
  ├── supported_by: Reuters report
  └── confidence: 92

Claim B: Startups will face higher compliance costs
  ├── based_on: Claim A
  ├── supported_by: analyst commentary
  ├── contradicted_by: industry association response
  └── confidence: 58

Claim C: Developers are worried about open-source impact
  ├── mentioned_by: Reddit thread
  ├── mentioned_by: Hacker News discussion
  └── signal_score: 76
```

---

## 8. 系统 Pipeline

### 8.1 总流程

```text
1. Source ingestion
   ↓
2. Raw document normalization
   ↓
3. Deduplication
   ↓
4. Event clustering
   ↓
5. Entity extraction
   ↓
6. Claim extraction
   ↓
7. Evidence linking
   ↓
8. Contradiction detection
   ↓
9. Confidence scoring
   ↓
10. Signal scoring
   ↓
11. Timeline construction
   ↓
12. Event intelligence generation
   ↓
13. User-facing dashboard / Ask AI
```

---

### 8.2 Step 1: Source ingestion

MVP 数据源建议：

#### Official / Primary Sources

- OpenAI blog
- Anthropic blog
- Google DeepMind blog
- Meta AI blog
- NVIDIA blog
- GitHub releases
- arXiv RSS
- government / regulator pages for AI policy

#### News Sources

- RSS feeds from selected tech media
- News APIs where allowed
- GDELT / other open event datasets where useful

#### Community Sources

- Hacker News
- selected Reddit subreddits
- GitHub Issues / Discussions
- Product Hunt

注意：平台内容必须遵守 API、ToS、版权和隐私要求。MVP 阶段不要抓取需要复杂授权或高合规风险的数据。

---

### 8.3 Step 2: Normalization

所有原始数据统一成 RawItem。

```ts
type RawItem = {
  id: string;
  sourceId: string;
  url: string;
  title: string;
  text?: string;
  snippet?: string;
  author?: string;
  publishedAt?: Date;
  fetchedAt: Date;
  language: string;
  rawHash: string;
  sourceType: SourceType;
};
```

---

### 8.4 Step 3: Deduplication

去重要结合：

- URL canonicalization
- title similarity
- content hash
- embedding similarity
- source/time window
- entity overlap

伪代码：

```ts
function isDuplicate(a: RawItem, b: RawItem): boolean {
  const titleScore = cosine(embed(a.title), embed(b.title));
  const contentScore = cosine(embed(a.snippet), embed(b.snippet));
  const sameTimeWindow = Math.abs(a.publishedAt - b.publishedAt) < 48h;
  const entityOverlap = jaccard(extractEntities(a), extractEntities(b));

  return (
    titleScore > 0.92 ||
    (contentScore > 0.88 && sameTimeWindow && entityOverlap > 0.4)
  );
}
```

---

### 8.5 Step 4: Event clustering

将相似 RawItems 聚合成 Event。

事件聚类依据：

- embedding similarity
- overlapping entities
- overlapping claims
- time proximity
- location overlap
- source diversity
- category match

输出：

```ts
type EventClusterCandidate = {
  rawItems: RawItem[];
  candidateTitle: string;
  mainEntities: Entity[];
  eventCategory: EventCategory;
  clusterConfidence: number;
};
```

---

### 8.6 Step 5: Entity extraction

实体抽取类型：

- person
- company
- country
- government
- university
- research lab
- product
- model
- AI system
- paper
- law / policy
- technology
- industry

MVP 可以先用 LLM extraction + simple entity normalization。

后续可以加入：

- entity alias table
- canonical entity resolver
- Wikidata / DBpedia linking
- custom taxonomy

---

### 8.7 Step 6: Claim extraction

对每个 raw item 抽取 claims。

LLM 输出格式：

```json
{
  "claims": [
    {
      "text": "Company X released Product Y.",
      "type": "verified_fact",
      "evidence_span": "...",
      "entities": ["Company X", "Product Y"],
      "confidence": 0.9
    },
    {
      "text": "Users report latency issues.",
      "type": "community_signal",
      "evidence_span": "...",
      "entities": ["Product Y"],
      "confidence": 0.55
    }
  ]
}
```

抽取原则：

- 不抽取空泛句子。
- 不把观点当事实。
- 不把社区讨论当确认事实。
- 每个 claim 必须有 evidence span 或 source reference。
- 推断类 claim 必须标注 assumption。

---

### 8.8 Step 7: Evidence linking

每个 claim 要绑定 evidence。

Evidence linking 方法：

1. claim 与 source text 进行 semantic matching。
2. 找支持片段。
3. 找反驳片段。
4. 标注 support type。
5. 计算 evidence strength。

Evidence strength 因素：

- source type
- source reliability
- directness
- recency
- independence
- whether primary source
- whether multiple sources support the same claim

---

### 8.9 Step 8: Contradiction detection

检测不同来源对同一 claim 是否冲突。

例子：

```text
Claim: Company X is planning layoffs.

Source A: anonymous forum post says layoffs are coming.
Source B: company spokesperson denies layoffs.
Source C: news outlet reports hiring freeze but not layoffs.
```

系统输出：

```text
Status: disputed / unclear
Confidence: low-medium
Reason: community signal exists, but official denial and no independent confirmation.
```

---

### 8.10 Step 9: Confidence scoring

Confidence Score 评估一个 claim 的可信度。

不要用单一 LLM 直接打分。应使用规则 + 模型混合。

参考公式：

```text
Confidence Score =
  primary_source_score * 0.30
+ independent_source_score * 0.20
+ source_reliability_score * 0.15
+ evidence_directness_score * 0.15
+ contradiction_penalty * -0.15
+ recency_score * 0.05
```

评分解释：

| 因素 | 说明 |
|---|---|
| primary_source_score | 是否有官方/原始来源 |
| independent_source_score | 是否有多个独立来源 |
| source_reliability_score | 来源历史可信度 |
| evidence_directness_score | 证据是否直接支持 claim |
| contradiction_penalty | 是否存在反方证据 |
| recency_score | 是否过旧 |

Confidence 等级：

| 分数 | 等级 | 含义 |
|---:|---|---|
| 85-100 | High | 强证据支持 |
| 65-84 | Medium-high | 多来源支持，但仍有不确定性 |
| 45-64 | Medium | 有部分证据，仍需谨慎 |
| 25-44 | Low | 主要是弱信号或单一来源 |
| 0-24 | Very low | 缺少可靠证据 |

---

### 8.11 Step 10: Signal scoring

Signal Score 评估一个话题是否值得关注，不代表它一定真实。

参考公式：

```text
Signal Score =
  community_volume * 0.25
+ growth_rate * 0.25
+ entity_importance * 0.20
+ cross_platform_presence * 0.15
+ novelty_score * 0.10
+ credibility_hint * 0.05
```

关键原则：

```text
High signal ≠ High confidence
```

示例：

```text
Claim: Company X may be preparing layoffs.
Confidence Score: 28/100
Signal Score: 82/100
Interpretation: Low-confidence but high-attention signal. Worth tracking, not confirmed.
```

---

### 8.12 Step 11: Timeline construction

Event timeline 应该记录：

- first signal
- first media report
- official confirmation
- official denial
- follow-up event
- community reaction
- market/product/research impact

Example：

```text
2026-06-01 09:12 — First Reddit thread mentions issue
2026-06-01 12:30 — Hacker News discussion gains attention
2026-06-02 08:00 — Tech media reports the issue
2026-06-02 14:00 — Company publishes official statement
2026-06-03 10:00 — Follow-up patch released on GitHub
```

---

## 9. RAG / GraphRAG 设计

### 9.1 第一阶段：Baseline RAG

用于基础问答：

```text
User query → embed query → retrieve relevant articles/claims/evidence → answer with citations
```

适合问题：

- 这个事件发生了什么？
- 有哪些来源提到它？
- 官方说法是什么？
- 社区在讨论什么？

### 9.2 第二阶段：Metadata-aware RAG

加上 metadata filters：

- source type
- source reliability
- date range
- event category
- entity
- claim status
- region

示例查询：

```text
Find all high-confidence claims about AI regulation in Europe from official or news sources in the last 30 days.
```

### 9.3 第三阶段：Evidence Graph Retrieval

基于图结构检索：

```text
Claim → Evidence → Source → Event → Entity → Related Event
```

适合问题：

- 这个 claim 被哪些来源支持？
- 有没有反方证据？
- 这个事件和之前哪个事件有关？
- 哪些公司被同一政策影响？

### 9.4 第四阶段：GraphRAG

用于多跳分析：

```text
过去 6 个月，哪些 AI 公司最频繁受到监管变化影响？
某项 AI policy 如何从社区讨论变成官方政策争议？
某个技术趋势是否正在从 research signal 变成 industry adoption？
```

GraphRAG 不应该是 MVP 第一优先级。先完成 Baseline RAG + Evidence Graph，再做 GraphRAG。

---

## 10. 技术栈建议

### 10.1 Frontend

推荐：

```text
Next.js / React
TypeScript
Tailwind CSS
shadcn/ui
React Query / TanStack Query
Zustand or Redux Toolkit
```

页面类型：

- Dashboard
- Event Detail
- Claim Detail
- Source Detail
- Entity Detail
- Ask AI
- Watchlist
- Admin / Evaluation Console

---

### 10.2 Backend

两种路线。

#### 路线 A：Node/Express/NestJS

适合你已有全栈基础。

```text
Node.js
NestJS or Express
TypeScript
Prisma ORM
PostgreSQL
pgvector
BullMQ + Redis
```

优点：

- 和 React/Next.js 技术栈统一。
- 适合 portfolio。
- 易于做 API 和任务队列。

#### 路线 B：Python/FastAPI

适合 AI pipeline。

```text
Python
FastAPI
SQLAlchemy
PostgreSQL
pgvector
Celery + Redis
NetworkX / Neo4j client
```

优点：

- NLP/ML/embedding/LLM pipeline 更自然。
- 后期做 graph analysis 更方便。

#### 推荐实际方案

MVP 推荐：

```text
Frontend: Next.js + TypeScript
Backend API: FastAPI or NestJS
Database: PostgreSQL + pgvector
Queue: Redis + Celery/BullMQ
Graph layer: start with PostgreSQL tables, later add Neo4j/Kuzu
LLM: OpenAI/Anthropic/local model abstraction layer
```

如果你一个人做，为了减少复杂度：

```text
Next.js frontend + FastAPI backend + PostgreSQL + Redis
```

---

### 10.3 Database

主数据库：

```text
PostgreSQL
```

向量搜索：

```text
pgvector
```

队列：

```text
Redis
```

图数据库：

MVP 不一定需要单独图数据库。可以先用关系表表达图关系。

后续可选：

```text
Neo4j
Kuzu
ArangoDB
```

建议路线：

```text
Phase 1: PostgreSQL relational schema
Phase 2: PostgreSQL + pgvector
Phase 3: add graph tables
Phase 4: migrate heavy graph traversal to Neo4j/Kuzu if needed
```

---

### 10.4 LLM Layer

不要把 OpenAI API 调用散落在业务代码里。应抽象成：

```ts
interface LLMProvider {
  extractClaims(input: RawItem): Promise<ClaimExtractionResult>;
  extractEntities(input: RawItem): Promise<EntityExtractionResult>;
  summarizeEvent(event: Event): Promise<EventSummary>;
  analyzeImpact(event: Event): Promise<ImpactAnalysis>;
  answerQuestion(query: string, context: RetrievedContext): Promise<Answer>;
}
```

这样后续可替换：

- OpenAI
- Anthropic
- Gemini
- local LLM
- specialized extraction model

---

### 10.5 Embeddings

Embedding 用于：

- article similarity
- event clustering
- claim similarity
- query retrieval
- duplicate detection

表结构中需要存：

- raw item embedding
- claim embedding
- event embedding
- entity embedding optional

---

### 10.6 Background Jobs

后台任务：

```text
fetch_sources_job
normalize_raw_items_job
deduplicate_job
cluster_events_job
extract_entities_job
extract_claims_job
link_evidence_job
score_claims_job
build_timeline_job
generate_event_summary_job
refresh_watchlists_job
```

任务队列原因：

- 新闻源抓取不是用户请求同步完成。
- LLM 调用慢且可能失败。
- 需要 retry。
- 需要监控每个 pipeline step。

---

## 11. 数据库 Schema 初版

### 11.1 sources

```sql
CREATE TABLE sources (
  id UUID PRIMARY KEY,
  name TEXT NOT NULL,
  url TEXT,
  source_type TEXT NOT NULL,
  reliability_score NUMERIC DEFAULT 50,
  domain_expertise TEXT[],
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

### 11.2 raw_items

```sql
CREATE TABLE raw_items (
  id UUID PRIMARY KEY,
  source_id UUID REFERENCES sources(id),
  url TEXT NOT NULL,
  title TEXT NOT NULL,
  snippet TEXT,
  raw_text TEXT,
  author TEXT,
  published_at TIMESTAMP,
  fetched_at TIMESTAMP DEFAULT NOW(),
  language TEXT DEFAULT 'en',
  raw_hash TEXT,
  embedding VECTOR(1536),
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 11.3 events

```sql
CREATE TABLE events (
  id UUID PRIMARY KEY,
  title TEXT NOT NULL,
  summary TEXT,
  category TEXT,
  status TEXT DEFAULT 'developing',
  importance_score NUMERIC DEFAULT 0,
  confidence_score NUMERIC DEFAULT 0,
  signal_score NUMERIC DEFAULT 0,
  first_seen_at TIMESTAMP,
  last_updated_at TIMESTAMP,
  embedding VECTOR(1536),
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

### 11.4 event_items

```sql
CREATE TABLE event_items (
  event_id UUID REFERENCES events(id),
  raw_item_id UUID REFERENCES raw_items(id),
  relevance_score NUMERIC DEFAULT 0,
  PRIMARY KEY (event_id, raw_item_id)
);
```

### 11.5 claims

```sql
CREATE TABLE claims (
  id UUID PRIMARY KEY,
  event_id UUID REFERENCES events(id),
  text TEXT NOT NULL,
  claim_type TEXT NOT NULL,
  status TEXT DEFAULT 'unverified',
  confidence_score NUMERIC DEFAULT 0,
  evidence_count INTEGER DEFAULT 0,
  contradiction_count INTEGER DEFAULT 0,
  embedding VECTOR(1536),
  created_at TIMESTAMP DEFAULT NOW(),
  updated_at TIMESTAMP DEFAULT NOW()
);
```

### 11.6 evidence

```sql
CREATE TABLE evidence (
  id UUID PRIMARY KEY,
  claim_id UUID REFERENCES claims(id),
  source_id UUID REFERENCES sources(id),
  raw_item_id UUID REFERENCES raw_items(id),
  url TEXT,
  evidence_text TEXT,
  support_type TEXT NOT NULL,
  source_reliability_score NUMERIC DEFAULT 50,
  extracted_at TIMESTAMP DEFAULT NOW()
);
```

### 11.7 entities

```sql
CREATE TABLE entities (
  id UUID PRIMARY KEY,
  name TEXT NOT NULL,
  entity_type TEXT NOT NULL,
  description TEXT,
  aliases TEXT[],
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 11.8 event_entities

```sql
CREATE TABLE event_entities (
  event_id UUID REFERENCES events(id),
  entity_id UUID REFERENCES entities(id),
  role TEXT,
  PRIMARY KEY (event_id, entity_id)
);
```

### 11.9 claim_entities

```sql
CREATE TABLE claim_entities (
  claim_id UUID REFERENCES claims(id),
  entity_id UUID REFERENCES entities(id),
  role TEXT,
  PRIMARY KEY (claim_id, entity_id)
);
```

### 11.10 timeline_items

```sql
CREATE TABLE timeline_items (
  id UUID PRIMARY KEY,
  event_id UUID REFERENCES events(id),
  happened_at TIMESTAMP,
  description TEXT NOT NULL,
  source_id UUID REFERENCES sources(id),
  raw_item_id UUID REFERENCES raw_items(id),
  confidence_score NUMERIC DEFAULT 0,
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 11.11 community_signals

```sql
CREATE TABLE community_signals (
  id UUID PRIMARY KEY,
  event_id UUID REFERENCES events(id),
  platform TEXT NOT NULL,
  topic TEXT NOT NULL,
  volume_score NUMERIC DEFAULT 0,
  sentiment TEXT DEFAULT 'neutral',
  credibility_score NUMERIC DEFAULT 0,
  first_seen_at TIMESTAMP,
  last_seen_at TIMESTAMP,
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 11.12 watchlists

```sql
CREATE TABLE watchlists (
  id UUID PRIMARY KEY,
  user_id UUID NOT NULL,
  name TEXT NOT NULL,
  description TEXT,
  created_at TIMESTAMP DEFAULT NOW()
);
```

### 11.13 watchlist_items

```sql
CREATE TABLE watchlist_items (
  id UUID PRIMARY KEY,
  watchlist_id UUID REFERENCES watchlists(id),
  target_type TEXT NOT NULL,
  target_value TEXT NOT NULL,
  created_at TIMESTAMP DEFAULT NOW()
);
```

---

## 12. API 设计

### 12.1 Events API

```http
GET /api/events
GET /api/events/:id
GET /api/events/:id/claims
GET /api/events/:id/evidence
GET /api/events/:id/timeline
GET /api/events/:id/related
```

Query params：

```text
category
status
minConfidence
minSignal
sourceType
entity
dateFrom
dateTo
```

---

### 12.2 Claims API

```http
GET /api/claims/:id
GET /api/claims/:id/evidence
GET /api/claims/search?q=
```

---

### 12.3 Evidence API

```http
GET /api/evidence/:id
GET /api/evidence?claimId=
```

---

### 12.4 Sources API

```http
GET /api/sources
GET /api/sources/:id
POST /api/sources
PATCH /api/sources/:id
```

---

### 12.5 Ask API

```http
POST /api/ask
```

Request：

```json
{
  "question": "Is this claim supported by evidence?",
  "filters": {
    "sourceTypes": ["official", "news"],
    "dateRange": "last_30_days",
    "minConfidence": 60
  }
}
```

Response：

```json
{
  "answer": "Current evidence supports the product release, but performance claims remain unverified.",
  "claims": [],
  "evidence": [],
  "confidence": 72,
  "uncertainties": [
    "No independent benchmark has confirmed the performance claim."
  ]
}
```

---

### 12.6 Admin Pipeline API

```http
POST /api/admin/jobs/fetch-sources
POST /api/admin/jobs/cluster-events
POST /api/admin/jobs/extract-claims
GET /api/admin/jobs/:id
```

---

## 13. 页面设计

### 13.1 Dashboard

首页不是普通新闻流，而是 Intelligence Brief。

模块：

```text
Today’s Evidence Brief
Confirmed Events
Rising Signals
Disputed Claims
High-impact Events
Community Hot Topics
Policy Watch
Research Watch
Company Watch
```

Event card 显示：

```text
Title
Status Badge
Summary
Confidence Score
Signal Score
Source Count
Claim Count
Disputed Count
Last Updated
```

状态 badge：

- Confirmed
- Reported
- Weak Signal
- Disputed
- Developing
- Debunked

---

### 13.2 Event Detail Page

结构：

```text
1. Event Header
2. Executive Summary
3. Status + Confidence + Signal Score
4. Verified Facts
5. Reported Claims
6. Community Signals
7. Disputed / Unclear Points
8. Evidence Panel
9. Timeline
10. Key Entities
11. Related Events
12. Possible Next Developments
13. Ask about this event
```

Example layout：

```text
[Event Title]
Status: Developing | Confidence: 72 | Signal: 86

Summary:
...

Verified Facts:
- Claim A [High confidence] [3 sources]

Community Signals:
- Claim B [Low confidence, high signal] [HN + Reddit]

Disputed:
- Claim C [official source contradicts community claim]

Timeline:
...
```

---

### 13.3 Claim Detail Page

显示：

```text
Claim text
Claim type
Status
Confidence score
Evidence list
Contradictions
Source comparison
Related claims
Related event
```

---

### 13.4 Source Detail Page

显示：

```text
Source name
Source type
Reliability score
Domain expertise
Events covered
Claims supported
Claims contradicted
```

---

### 13.5 Entity Detail Page

例如 NVIDIA / OpenAI / EU AI Act / Robotics / Waterloo。

显示：

```text
Entity summary
Related events
Claims involving entity
Timeline
Signal trend
Confidence trend
```

---

### 13.6 Ask AI Page

用户可以问：

```text
这个消息是真的吗？
这个 claim 被哪些来源支持？
有没有反方证据？
最近 AI regulation 有什么高置信度变化？
社区对某个模型的主要抱怨是什么？
哪些 robotics 事件正在从 weak signal 变成 confirmed event？
```

回答必须包含：

- direct answer
- supporting claims
- evidence links
- confidence level
- uncertainty / disputed points
- source list

---

## 14. MVP 范围

### 14.1 MVP 领域

第一版只做：

```text
AI / Robotics / Tech Policy
```

不要做：

- 全世界所有新闻
- 所有政治新闻
- 金融交易建议
- 医疗建议
- 犯罪预测
- 自动判定个人真假

### 14.2 MVP 数据源

建议：

```text
Official:
- OpenAI / Anthropic / Google DeepMind / Meta AI / NVIDIA blogs
- GitHub releases
- arXiv feeds
- AI policy official pages

News:
- selected tech RSS feeds
- selected mainstream news feeds/APIs where allowed

Community:
- Hacker News
- selected Reddit communities
- GitHub Issues/Discussions
```

### 14.3 MVP 功能

必须有：

```text
1. Source ingestion
2. Raw item normalization
3. Deduplication
4. Event clustering
5. Claim extraction
6. Evidence linking
7. Confidence Score
8. Signal Score
9. Timeline
10. Dashboard
11. Event Detail Page
12. Ask AI with evidence citations
```

暂时不做：

```text
1. Mobile app
2. Full GraphRAG
3. Real-time push notifications
4. User-generated public posting
5. Paid subscription
6. Full social network monitoring
7. Financial prediction
```

---

## 15. 开发里程碑

### Phase 0: Product Spec

目标：确定产品边界。

产出：

- 产品定位
- 数据对象
- MVP source list
- scoring rules
- UI wireframe

---

### Phase 1: Basic Full-stack Skeleton

目标：搭建基础系统。

功能：

- auth optional
- dashboard layout
- events list
- event detail
- source management
- PostgreSQL schema
- basic REST API

技术：

```text
Next.js + TypeScript
FastAPI/NestJS
PostgreSQL
Prisma/SQLAlchemy
```

---

### Phase 2: Ingestion Pipeline

目标：自动拉取数据。

功能：

- RSS/source fetcher
- raw item storage
- hash deduplication
- source type classification
- scheduled jobs

技术：

```text
Redis queue
Celery/BullMQ
cron jobs
```

---

### Phase 3: Event Clustering

目标：把文章/帖子合并成事件。

功能：

- embedding generation
- similarity search
- event candidate creation
- manual review screen

技术：

```text
pgvector
embedding model
clustering logic
```

---

### Phase 4: Claim + Evidence System

目标：建立核心壁垒。

功能：

- claim extraction
- evidence span extraction
- support/contradiction classification
- confidence score
- signal score

技术：

```text
LLM structured output
JSON schema validation
claim/evidence tables
scoring service
```

---

### Phase 5: Ask AI

目标：支持证据问答。

功能：

- query understanding
- retrieval over events/claims/evidence
- answer generation with citations
- uncertainty labels

技术：

```text
RAG
metadata filters
pgvector
LLM answer generation
```

---

### Phase 6: Evidence Graph / GraphRAG

目标：支持多跳分析。

功能：

- entity graph
- claim-source-event graph
- related event retrieval
- event lifecycle tracking

技术：

```text
PostgreSQL graph tables initially
Neo4j/Kuzu optional later
GraphRAG retrieval layer
```

---

## 16. Evaluation 评估体系

没有评估体系，这个项目会变成“看起来很智能”。必须评估。

### 16.1 核心指标

| 指标 | 说明 |
|---|---|
| Event clustering accuracy | 相同事件是否被正确合并 |
| Duplicate rate | 重复事件比例 |
| Claim extraction precision | 抽取出的 claim 是否真实存在于原文 |
| Claim support accuracy | evidence 是否真的支持 claim |
| Contradiction detection accuracy | 是否正确识别冲突 |
| Confidence calibration | 高分 claim 是否真的更可靠 |
| Signal usefulness | 高 signal 是否值得追踪 |
| Hallucination rate | AI 是否生成无来源内容 |
| Citation correctness | 引用是否对应回答内容 |

### 16.2 人工评估表

每周抽样 50 个 event，人工打分：

```text
1. Event 是否真实存在？0/1
2. Event clustering 是否正确？1-5
3. Summary 是否准确？1-5
4. Claims 是否可被来源支持？1-5
5. Evidence linking 是否准确？1-5
6. Disputed points 是否标出？1-5
7. Inference 是否过度？1-5
8. Confidence score 是否合理？1-5
```

### 16.3 最低通过标准

MVP 目标：

```text
Event clustering accuracy > 80%
Claim support accuracy > 85%
Unsupported inference rate < 10%
Citation correctness > 85%
Duplicate event rate < 15%
```

---

## 17. 安全、合规与风险

### 17.1 版权风险

原则：

- 不保存不必要全文。
- 不重发布完整文章。
- 保留标题、URL、metadata、少量必要 evidence span。
- 使用官方 API/RSS/授权来源。
- 显示原始来源链接。

### 17.2 平台 ToS 风险

社区平台数据要遵守：

- API 使用条款
- rate limit
- 内容保存限制
- 删除请求
- 用户隐私
- AI training 限制

### 17.3 隐私风险

不要暴露普通个人用户信息。对社区内容做聚合分析，不要做针对普通人的画像。

### 17.4 误导风险

系统必须避免：

- 把低置信度信号写成事实。
- 把观点写成事实。
- 把推断写成结论。
- 隐藏争议点。
- 用模糊 citation 装作证据充分。

### 17.5 产品责任措辞

推荐使用：

```text
Evidence-supported
Reported
Community signal
Disputed
Unverified
Possible scenario
Insufficient evidence
```

避免使用：

```text
Guaranteed true
Definitely will happen
100% accurate
The truth is
```

---

## 18. 项目壁垒

### 18.1 数据壁垒

长期积累：

- event history
- claim history
- evidence graph
- source reliability
- entity relationships
- signal-to-confirmation lifecycle

### 18.2 技术壁垒

核心不是 LLM，而是 pipeline：

```text
multi-source ingestion
claim extraction
evidence linking
contradiction detection
confidence scoring
signal scoring
event lifecycle tracking
```

### 18.3 领域壁垒

先专注 AI/Robotics/Tech Policy，形成自己的 taxonomy。

### 18.4 评估壁垒

自建 benchmark 证明系统比普通 AI 新闻总结更可靠。

### 18.5 用户反馈壁垒

用户反馈可以优化：

- relevance ranking
- source trust
- signal usefulness
- personalized impact
- scenario quality

---

## 19. Repo 结构建议

```text
evidence-intelligence/
  frontend/
    app/
    components/
    features/
      events/
      claims/
      evidence/
      ask/
      watchlist/
    lib/
    types/

  backend/
    app/
      api/
      models/
      schemas/
      services/
        ingestion/
        clustering/
        extraction/
        evidence_linking/
        scoring/
        rag/
        graph/
      jobs/
      db/
    tests/

  docs/
    PRODUCT_DESIGN.md
    ARCHITECTURE.md
    API_SPEC.md
    DATA_MODEL.md
    EVALUATION.md

  infra/
    docker-compose.yml
    postgres/
    redis/

  scripts/
    seed_sources.py
    run_pipeline.py
```

---

## 20. Docker Compose 初版

```yaml
services:
  postgres:
    image: pgvector/pgvector:pg16
    environment:
      POSTGRES_USER: app
      POSTGRES_PASSWORD: app
      POSTGRES_DB: evidence_intel
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data

  redis:
    image: redis:7
    ports:
      - "6379:6379"

  backend:
    build: ./backend
    ports:
      - "8000:8000"
    depends_on:
      - postgres
      - redis
    environment:
      DATABASE_URL: postgresql://app:app@postgres:5432/evidence_intel
      REDIS_URL: redis://redis:6379

  frontend:
    build: ./frontend
    ports:
      - "3000:3000"
    depends_on:
      - backend

volumes:
  postgres_data:
```

---

## 21. 示例用户流程

### Flow 1: 用户查看今日简报

```text
User opens Dashboard
→ sees Top Confirmed Events
→ sees Rising Signals
→ opens one AI regulation event
→ checks verified facts, community signals, disputed claims
→ asks: “How may this affect AI startups?”
→ receives evidence-backed scenario answer
```

### Flow 2: 用户核查一个爆料

```text
User asks: “Is Company X laying off employees?”
→ system searches claims + community signals + news + official sources
→ finds Reddit/HN discussions
→ finds no official confirmation
→ finds one news source saying hiring freeze, not layoffs
→ answer: Low confidence, high signal, worth tracking
```

### Flow 3: 用户追踪实体

```text
User adds “NVIDIA” to watchlist
→ system tracks events involving NVIDIA
→ shows confirmed news, community signals, policy risks
→ weekly brief summarizes changes
```

---

## 22. 示例输出格式

### Event Output

```text
Event: New AI regulation proposal may affect high-risk AI systems

Status: Developing
Confidence Score: 78/100
Signal Score: 64/100

Verified Facts:
- The proposal was published by the official regulator.
- The document mentions requirements for high-risk AI systems.

Reported Claims:
- Several news outlets report that startups may face higher compliance burden.

Community Signals:
- Hacker News discussions focus on open-source model impact.
- Reddit discussions show concern about compliance costs.

Disputed / Unclear:
- The exact effect on open-source developers is unclear.

Possible Next Developments:
1. Regulator publishes clarification.
2. Industry groups respond.
3. Compliance tooling demand increases.

System Note:
The policy existence is high-confidence. The startup impact analysis is medium-confidence. The open-source effect remains unclear.
```

---

## 23. 技术难点

### 23.1 Claim extraction 难

LLM 容易：

- 把观点抽成事实。
- 过度归纳。
- 生成原文没有的 claim。

解决：

- 使用 structured output。
- 要求 evidence span。
- 抽取后做 verification pass。
- 人工评估样本。

### 23.2 Evidence linking 难

找到相似文本不等于支持 claim。

解决：

- support / contradict / mention / context 四分类。
- 使用 NLI-style verification。
- 对 primary source 加权。

### 23.3 Community signal 容易污染事实层

论坛热度容易误导。

解决：

- Confidence Score 和 Signal Score 分开。
- CommunitySignal 单独建表。
- UI 明确标注 Weak Signal。

### 23.4 GraphRAG 容易过度设计

一开始做复杂 GraphRAG 会拖垮项目。

解决：

- 先做 PostgreSQL relational graph。
- 先把 Evidence Graph 数据存起来。
- 后期再接 Neo4j/Kuzu。

---

## 24. 最终技术路线

```text
Phase 1:
Next.js + Backend + PostgreSQL
Events / Claims / Evidence 基础 CRUD

Phase 2:
RSS/API ingestion + raw_items + dedup

Phase 3:
Embeddings + event clustering + pgvector

Phase 4:
LLM claim extraction + evidence linking

Phase 5:
Confidence Score + Signal Score + dashboard

Phase 6:
Ask AI with RAG + metadata filters

Phase 7:
Evidence Graph + entity tracking

Phase 8:
GraphRAG + event lifecycle intelligence
```

---

## 25. 最硬产品原则

1. 不把社区信号当事实。
2. 不把 AI 推断写成确定结论。
3. 每个重要 claim 必须有 evidence。
4. 每个 answer 必须暴露 uncertainty。
5. Confidence 和 Signal 必须分开。
6. Official source、news source、community source 必须分层。
7. MVP 只做一个垂直领域。
8. 先做 Evidence Graph，再做 GraphRAG。
9. 先证明可靠性，再追求功能复杂度。
10. 如果产品变成普通摘要器，项目价值直接下降。

---

## 26. 最终总结

本产品的核心不是新闻聚合，也不是 AI 摘要。

核心是：

> 从新闻、官方来源和社区平台中抽取 claims，构建 evidence graph，区分事实、信号、争议和推断，并追踪事件如何随时间演化。

真正壁垒是：

```text
Persistent Event Memory
+ Claim-level Evidence Linking
+ Source Reliability Scoring
+ Community Signal Detection
+ Confidence/Signal Separation
+ Evidence Graph Retrieval
+ User Feedback Loop
```

最终目标：

> 让用户不是更快地刷新闻，而是更可靠地理解世界变化。

