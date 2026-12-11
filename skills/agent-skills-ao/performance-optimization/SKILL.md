---
name: performance-optimization
description: Optimizes application performance. Use when performance requirements exist, when you suspect performance regressions, or when Core Web Vitals or load times need improvement. Use when profiling reveals bottlenecks that need fixing.
metadata:
  version: "0.2.0"
---

# Performance Optimization

## 每轮先提醒：时间花在下一处最大可兑现收益上

**开轮、改代码之前先留一行：关键整段负载及证据 → 最大可减成本 → 候选能省的上限与所需时间 → 首次去留检查点。** 首轮先在固定的代表负载上测整段，读回执行路径并拆主要阶段。把候选按能改变的端到端绝对成本排序。没有分段数据时，先做一个能区分前两种假设的最小观测，然后行动。

- 先算最乐观上限。局部阶段只占计分时间 5%，即使全部消掉，也最多省整体时间的 5%。对吞吐、尾延迟、并发或非线性计分，用对应负载与实际评分方法估算。端到端上限低于已定的最小有效收益、或明显不如仍可验证的主路径时，把它放到后面。必要的正确性和硬门修复仍优先处理。
- 优先改变付费最多的工作量或等待。找全表/重复扫描、重复往返、扩大了的候选和回表、串行等待、重复解析等。一个计数、实际计划、剖析切片或阶段计时就能区分路线时先做它。可快速测到的局部加速只给该局部记证。
- 用「从假设到可信决定的全部墙钟 ÷ 已验证端到端收益」衡量效率。收益用节省的毫秒或可比的计分增量，同一轮固定单位。准备、实现、构建、运行、排队、复核都计入。零收益或未验证记为未获得收益。排候选时用保守预期收益除以取得可信结果的成本，不按微基准百分比排。
- 一次只追一个主假设。发生实际路径未命中、机制计数未改变、收益落入噪声或超出取证预算时，当轮重排热点。下一次进入同一路径前要有新的区分证据。高上限改造允许有截止地续一段，依据是已观察到的端到端成本、可回退切片、下一次可信证据的时间和交付缓冲。

### 从首条证据到交付只走一次

- 已有可用的基线命令时，第一批执行动作直接跑短代表负载，并在同一步保存原始输出。与该负载无关的读档、资料查询和工具准备按缺口再做。第一次定位优先用现成的阶段计时、执行计划或工作量计数。
- 第一组覆盖本轮硬门且收益已经足以决定去留的结果写出后，就冻结当前实物和原始样本并交接。交接只需要几项可核对的信息：采用/停止、最大热点与证据、同口径的收益、整轮墙钟、仍待正式验证的项目和回退点。链接原件，避免重算和重排已经有的表。额外案例仅在会改变取舍或对应本轮硬门时执行。
- 把当前轮判定和后续正式晋级分开。已确认能并行的复核或补测交给独立负责者并保留其回执。若需要实际提测/发布，由该候选继续通过目标环境硬门，工时与缺口据实计入。

### 热点确认后查资料、选解法

- 根据实测热点、真实调用和任务限制缩小问题。先查现有代码、项目知识库和失败记录，再围绕耗时机制定向联网查解法。优先核对官方文档、相关开源实现和原研究，有工程案例或教程可以用于找候选。查清版本、数据形态和资源前提。近期资料已覆盖同一机制和条件时直接引用。热点、规模或约束变了，重新检索相关部分。无法联网时，记录缺口，以现有证据推进可回退的探针。
- 比较有依据的不同机制。给每个可行候选留下来源、减少的实际工作量、预期端到端收益、准备与实施成本、风险和最便宜的区分证据。优先试在截止前最可能兑现的路线，留下备选及触发条件。调研做到能决定下一次验证即可，只有一个有依据的候选时可先试。
- 首次快筛否定当前机制时，用新证据重排候选。现有经验和资料无法解释时，带着反例重新定向查找，再决定试备选还是换热点。

### 快筛与晋级

1. 复用现有可执行基线、代表负载和真值。固定输入、实际产物、入口、有效配置和关键计分窗口。语义反例失败或路径未命中时先修复/回退，计时不能给该候选加分。
2. 先写本次要区分的判断和判据，再选能区分它的最小验证。路径和工作量可用计划、计数或剖析验证。量化端到端收益时，用口径一致、环境可比、结果可复算的真实对照，计入实际需要的准备工作。按负载、风险、噪声和本轮决策选择对照时长、样本数、数据分布、负载组合和工具。差异清楚就决定去留。差异接近噪声时，仅补会改变取舍的证据。正式放行按赛题或项目的语义、负载、资源与恢复要求验证拟交付的真实配置。
3. 收尾记录实际最大热点、减少的工作量、前后端到端、整轮墙钟、晋级或停止理由。下轮用已接受版本重新看成本分布，原热点已消掉就重新选。保留失败证据和能直接回退的版本。

<!-- project-structure-architect:gate:v1:start -->
## Project structure gate / 文件树结构门禁

只要本工作流将初始化或重组项目，或新建、移动应用、服务、包、模块、页面、API、研究步骤、实验、流水线、测试、文档或多文件产物树，必须先使用 `project-structure-architect`。

1. 开始前：读取适用的 `AGENTS.md`、`PROJECT_STRUCTURE.md`、`.project-structure.yaml` 和现有文件树，锁定项目类型、蓝图及唯一合理路径。
2. 运行中：每次新增或移动文件前先判断职责、所有者、复用范围和对应测试；禁止同义目录、根目录堆放、跨层混放及无关重组。
3. 阶段收口：纵向切片或阶段完成后检查结构漂移；新项目或重大重组更新结构文档，最终运行结构审计。出现 `BLOCK` 时停止结构性写入并先修正或询问用户。

纯内容编辑且目标路径已由用户或现有规范唯一确定时，可不重复调用。
<!-- project-structure-architect:gate:v1:end -->

## Overview

Measure before optimizing. Performance work without measurement is guessing — and guessing leads to premature optimization that adds complexity without improving what matters. Profile first, identify the actual bottleneck, research and choose a mechanism, then verify its effect in the intended workload.

## When to Use

- Performance requirements exist in the spec (load time budgets, response time SLAs)
- Users or monitoring report slow behavior
- Core Web Vitals scores are below thresholds
- You suspect a change introduced a regression
- Building features that handle large datasets or high traffic

**When NOT to use:** Don't optimize before you have evidence of a problem. Premature optimization adds complexity that costs more than the performance it gains.

## Core Web Vitals Targets

| Metric | Good | Needs Improvement | Poor |
|--------|------|-------------------|------|
| **LCP** (Largest Contentful Paint) | ≤ 2.5s | ≤ 4.0s | > 4.0s |
| **INP** (Interaction to Next Paint) | ≤ 200ms | ≤ 500ms | > 500ms |
| **CLS** (Cumulative Layout Shift) | ≤ 0.1 | ≤ 0.25 | > 0.25 |

## The Optimization Workflow

```
1. MEASURE  → Establish baseline with real data
2. IDENTIFY → Find the actual bottleneck (not assumed)
3. RESEARCH → Use project evidence and targeted sources to compare mechanisms
4. FIX      → Test the most promising applicable change
5. VERIFY   → Verify correctness and end-to-end benefit
6. GUARD    → Add monitoring or tests to prevent regression
```

### Stagnation Gate

Re-rank at the first failed or inconclusive round. If several attempts stay on the same path without new discriminating evidence, stop making changes there and run a stagnation review before investing again. Treat an iteration as ineffective when it fails the agreed gate, only improves one seed or a local sub-metric, repeats an already-failed route, changes no bottleneck ranking, or cannot explain/reproduce the claimed gain.

The stagnation review must record:

- The relevant attempts, measurements, and rejection reasons.
- The shared failure pattern and the routes that are now exhausted.
- The strongest current bottleneck evidence, not guesses.
- The next missing measurement, profiler, workload, or theory needed.
- A clear decision: continue optimizing, change direction, freeze the result, or rebuild the measurement method.

Do not continue small tweaks until that review is complete.

### Step 1: Measure

For web user-facing performance, select the applicable forms of evidence. For backend, database, CLI and batch work, measure the real request or job and profile the dominant phase.

- **Synthetic (Lighthouse, DevTools Performance tab):** Controlled conditions, reproducible. Best for CI regression detection and isolating specific issues.
- **RUM (web-vitals library, CrUX):** Real user data in real conditions. Used to confirm field user experience when the task has real user data.

**Frontend:**
```bash
# Synthetic: Lighthouse in Chrome DevTools (or CI)
# Chrome DevTools → Performance tab → Record
# Chrome DevTools MCP → Performance trace

# RUM: Web Vitals library in code
import { onLCP, onINP, onCLS } from 'web-vitals';

onLCP(console.log);
onINP(console.log);
onCLS(console.log);
```

**Backend:**
```bash
# Response time logging
# Application Performance Monitoring (APM)
# Database query logging with timing

# Simple timing
console.time('db-query');
const result = await db.query(...);
console.timeEnd('db-query');
```

### Where to Start Measuring

Use the symptom to decide what to measure first:

```
What is slow?
├── First page load
│   ├── Large bundle? --> Measure bundle size, check code splitting
│   ├── Slow server response? --> Measure TTFB in DevTools Network waterfall
│   │   ├── DNS long? --> Add dns-prefetch / preconnect for known origins
│   │   ├── TCP/TLS long? --> Enable HTTP/2, check edge deployment, keep-alive
│   │   └── Waiting (server) long? --> Profile backend, check queries and caching
│   └── Render-blocking resources? --> Check network waterfall for CSS/JS blocking
├── Interaction feels sluggish
│   ├── UI freezes on click? --> Profile main thread, look for long tasks (>50ms)
│   ├── Form input lag? --> Check re-renders, controlled component overhead
│   └── Animation jank? --> Check layout thrashing, forced reflows
├── Page after navigation
│   ├── Data loading? --> Measure API response times, check for waterfalls
│   └── Client rendering? --> Profile component render time, check for N+1 fetches
└── Backend / API
    ├── Single endpoint slow? --> Profile database queries, check indexes
    ├── All endpoints slow? --> Check connection pool, memory, CPU
    └── Intermittent slowness? --> Check for lock contention, GC pauses, external deps
```

### Step 2: Identify the Bottleneck

Common bottlenecks by category:

**Frontend:**

| Symptom | Likely Cause | Investigation |
|---------|-------------|---------------|
| Slow LCP | Large images, render-blocking resources, slow server | Check network waterfall, image sizes |
| High CLS | Images without dimensions, late-loading content, font shifts | Check layout shift attribution |
| Poor INP | Heavy JavaScript on main thread, large DOM updates | Check long tasks in Performance trace |
| Slow initial load | Large bundle, many network requests | Check bundle size, code splitting |

**Backend:**

| Symptom | Likely Cause | Investigation |
|---------|-------------|---------------|
| Slow API responses | N+1 queries, missing indexes, unoptimized queries | Check database query log |
| Memory growth | Leaked references, unbounded caches, large payloads | Heap snapshot analysis |
| CPU spikes | Synchronous heavy computation, regex backtracking | CPU profiling |
| High latency | Missing caching, redundant computation, network hops | Trace requests through the stack |

### Steps 3–4: Research and Fix the Measured Bottleneck

Use the research step above to choose a change suited to the measured bottleneck. The patterns below are examples to consult when applicable.

#### N+1 Queries (Backend)

```typescript
// BAD: N+1 — one query per task for the owner
const tasks = await db.tasks.findMany();
for (const task of tasks) {
  task.owner = await db.users.findUnique({ where: { id: task.ownerId } });
}

// GOOD: Single query with join/include
const tasks = await db.tasks.findMany({
  include: { owner: true },
});
```

#### Unbounded Data Fetching

```typescript
// BAD: Fetching all records
const allTasks = await db.tasks.findMany();

// GOOD: Paginated with limits
const tasks = await db.tasks.findMany({
  take: 20,
  skip: (page - 1) * 20,
  orderBy: { createdAt: 'desc' },
});
```

#### Missing Image Optimization (Frontend)

For example, give a portrait mobile crop and a wide desktop crop their own source and rendition widths. Set each crop's width and height to its intrinsic ratio, and set sizes to its actual layout width. Put high fetch priority on the confirmed LCP image.

#### Unnecessary Re-renders (React)

```tsx
// BAD: Creates new object on every render, causing children to re-render
function TaskList() {
  return <TaskFilters options={{ sortBy: 'date', order: 'desc' }} />;
}

// GOOD: Stable reference
const DEFAULT_OPTIONS = { sortBy: 'date', order: 'desc' } as const;
function TaskList() {
  return <TaskFilters options={DEFAULT_OPTIONS} />;
}

// Use React.memo for expensive components
const TaskItem = React.memo(function TaskItem({ task }: Props) {
  return <div>{/* expensive render */}</div>;
});

// Use useMemo for expensive computations
function TaskStats({ tasks }: Props) {
  const stats = useMemo(() => calculateStats(tasks), [tasks]);
  return <div>{stats.completed} / {stats.total}</div>;
}
```

#### Large Bundle Size

```typescript
// Modern bundlers (Vite, webpack 5+) handle named imports with tree-shaking automatically,
// provided the dependency ships ESM and is marked `sideEffects: false` in package.json.
// Profile before changing import styles — the real gains come from splitting and lazy loading.

// GOOD: Dynamic import for heavy, rarely-used features
const ChartLibrary = lazy(() => import('./ChartLibrary'));

// GOOD: Route-level code splitting wrapped in Suspense
const SettingsPage = lazy(() => import('./pages/Settings'));

function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <SettingsPage />
    </Suspense>
  );
}
```

#### Missing Caching (Backend)

```typescript
// Cache frequently-read, rarely-changed data
const CACHE_TTL = 5 * 60 * 1000; // 5 minutes
let cachedConfig: AppConfig | null = null;
let cacheExpiry = 0;

async function getAppConfig(): Promise<AppConfig> {
  if (cachedConfig && Date.now() < cacheExpiry) {
    return cachedConfig;
  }
  cachedConfig = await db.config.findFirst();
  cacheExpiry = Date.now() + CACHE_TTL;
  return cachedConfig;
}

// HTTP caching headers for static assets
app.use('/static', express.static('public', {
  maxAge: '1y',           // Cache for 1 year
  immutable: true,        // Never revalidate (use content hashing in filenames)
}));

// Cache-Control for API responses
res.set('Cache-Control', 'public, max-age=300'); // 5 minutes
```

## Performance Budget

Set budgets from the project's workload or scoring rules and enforce them. The values below are web app examples:

```
JavaScript bundle: < 200KB gzipped (initial load)
CSS: < 50KB gzipped
Images: < 200KB per image (above the fold)
Fonts: < 100KB total
API response time: < 200ms (p95)
Time to Interactive: < 3.5s on 4G
Lighthouse Performance score: ≥ 90
```

**Enforce in CI:**
```bash
# Bundle size check
npx bundlesize --config bundlesize.config.json

# Lighthouse CI
npx lhci autorun
```

## See Also

For detailed performance checklists, optimization commands, and anti-pattern reference, see [the shared performance checklist](../../references/performance-checklist.md).


## Common Rationalizations

| Rationalization | Reality |
|---|---|
| "We'll optimize later" | Performance debt compounds. Fix obvious anti-patterns now, defer micro-optimizations. |
| "It's fast on my machine" | Your machine isn't the user's. Profile on representative hardware and networks. |
| "This optimization is obvious" | If you didn't measure, you don't know. Profile first. |
| "Users won't notice 100ms" | Research shows 100ms delays impact conversion rates. Users notice more than you think. |
| "The framework handles performance" | Frameworks prevent some issues but can't fix N+1 queries or oversized bundles. |

## Red Flags

- Optimization without profiling data to justify it
- Repeated queries that dominate measured request cost
- List endpoints without pagination
- Images without dimensions, lazy loading, or responsive sizes
- Bundle size growing without review
- No performance monitoring in production
- `React.memo` and `useMemo` everywhere (overusing is as bad as underusing)

## Verification

After any performance-related change:

- [ ] Before and after measurements exist (specific numbers)
- [ ] The specific bottleneck is identified and addressed
- [ ] Applicable Web Vitals or the project's agreed backend/throughput/tail-latency threshold passes
- [ ] Any affected frontend bundle meets the project's budget
- [ ] Changes to data fetching meet the measured workload budget
- [ ] Performance budget passes in CI (if configured)
- [ ] Existing tests still pass (optimization didn't break behavior)
