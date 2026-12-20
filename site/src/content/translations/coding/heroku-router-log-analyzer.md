---
title: "Heroku 路由日志分析器"
description: "用 Java 和 Python 在无需正则表达式的情况下解析路由日志，按归一化端点分组，并精确统计调用次数、中位数和众数。"
lang: zh-CN
draft: false
---

即使原始路径里带着不同的用户 ID，两次请求也可能命中同一条 API 路由。这道面试题里，路径决定怎么分组，耗时数据决定每组需要保存什么。求平均值只需要维护累计和。要精确求中位数，如果耗时范围没有小到适合用直方图，下面的排序解法会保存每次请求的响应时间。

## 题目

给定一个可迭代的 Heroku 路由日志行序列，统计每个端点（endpoint）的请求。每条记录有一个路由器前缀，以及用空白字符分隔的 `key=value` 字段。读取 `method`、`path`、`dyno`（处理请求的后端实例）、`connect` 和 `service`。响应时间等于 `connect + service`，题目给定的格式使用毫秒。下面三条记录保留了原题的耗时和 dyno，用示例 ID 替代了原有的用户 ID，并省略了与统计无关的元数据。

```text
2014-01-09T06:16:53.748849+00:00 heroku[router]: method=POST path=/api/online/platforms/facebook_canvas/users/101/add_ticket dyno=web.12 connect=12ms service=21ms
2014-01-09T06:16:53.742892+00:00 heroku[router]: method=GET path=/api/users/101/count_pending_messages dyno=web.8 connect=9ms service=9ms
2014-01-09T06:16:53.766841+00:00 heroku[router]: method=POST path=/logs/save_personal_data dyno=web.10 connect=1ms service=42ms
```

把每个用户 ID 替换为 `{resource_id}`。端点标识由 HTTP 方法、一个空格和归一化后的路径组成。例如，`GET /api/users/101/count_pending_messages` 和 `GET /api/users/202/count_pending_messages` 的端点标识相同。而同一路径上的 `POST` 请求使用另一个标识。

返回一个以端点标识为键的映射。每个键对应一个包含五项指标的映射。

<div class="table-scroll" role="region" aria-label="端点统计指标" tabindex="0">

| 指标 | 定义 |
| --- | --- |
| `called` | 该端点组内有效请求的数量。 |
| `response_time_mean` | 响应时间之和除以请求数。 |
| `response_time_median` | 将耗时排序。请求数为奇数时取正中间的值，为偶数时取中间两个值的平均值。 |
| `response_time_mode` | 出现次数最多的响应时间。 |
| `dyno_mode` | 该组内处理请求最多的 dyno。 |

</div>

第一个端点只有一条请求，统计结果如下。另两个端点的响应时间分别是 18 和 43 毫秒。题目还给了一个汇总更多日志的示例，其中票据端点被调用三次，均值约为 38.67 毫秒，中位数和众数都是 33 毫秒。这组指标对应另一批数据。按原题逐行输出哈希记录的格式，外层映射的键会放进名为 `request_identifier` 的字段。

```json
{
  "POST /api/online/platforms/facebook_canvas/users/{resource_id}/add_ticket": {
    "called": 1,
    "response_time_mean": 33.0,
    "response_time_median": 33.0,
    "response_time_mode": 33,
    "dyno_mode": "web.12"
  }
}
```

## 和面试官确认输入输出约定

**情况 A：每行一条日志，还是导出后粘连。** 先问粘贴样例时是否丢失了换行。分析器要求每个输入字符串恰好对应一条记录，并且已去掉行结束符。遇到字符串内部含有换行，或出现第二个路由器标记的情况，会跳过该字符串。如果原始数据确实把多条记录连在一起，先在输入层按确认过的边界规则拆分。样例的第二个时间戳紧挨着上条日志的 `bytes` 值，单靠空格无法恢复这个边界。

**情况 B：自动发现端点，还是按固定列表统计。** 先问要输出所有出现过的端点，还是只报较长样例中的六种路由模式。如果 Python 没有传入 `tracked_endpoints`，或 Java 传入 `null`，就按首次出现顺序输出全部已观察到的端点。如果传入列表，就先为归一化后的目标键建立分组，忽略列表之外的请求。输出保留列表顺序，合并重复键，并包含从未命中的端点。空列表得到空报表。原题示例中，零调用端点的次数、均值和中位数均为零，两个众数留空。本文依次返回 `0`、`0.0`、`0.0` 和两个空值。若调用方需要分辨未定义的均值或中位数与实际测得的零，也可以把那两个字段改成可空值。

**情况 C：众数并列。** 先确认是返回所有并列值，还是只选一个。每项只返回一个值时，需要约定可复现的规则。响应时间并列取较小值，dyno 并列取字典序靠前的名称。所以 `web.10` 和 `web.2` 并列时，按字符串顺序选 `web.10`。如果所有耗时都只出现一次，按这条规则取最小值。返回所有并列值，或在没有重复耗时的分组中返回空值，都对应不同的输出约定。

**情况 D：哪些路径段算 ID。** 先问 ID 是否只在 `users` 后出现，还是可以位于任意纯数字段。实现会去掉查询字符串，把由 ASCII 数字组成的非空路径段全部替换。例如，`/users/007/orders/42/?page=2` 变成 `/users/{resource_id}/orders/{resource_id}/`。连续斜杠和末尾斜杠都会保留。百分号编码和 `v2` 这类混合路径段原样保留。如果某段数字是固定版本号或年份，就按已知路由模板匹配，或只替换指定位置。

**情况 E：什么算有效记录。** 先问遇到非法记录时，是让整批失败，还是只跳过该条。这里要求恰好有一个 `heroku[router]:` 标记，且每个必需字段在标记之后恰好出现一次。字段用空格或制表符分隔。必需字段的值不带引号和空白。方法非空，路径以斜杠开头且没有片段标识符，dyno 名称非空且只含 ASCII 字符。程序忽略额外字段，允许它们带不含空白的引号值，例如 `fwd="192.0.2.8"`。如果生产格式的引号值里含空格，就需要能识别引号边界的分词器。耗时必须是带配置后缀的非负十进制整数，且两项之和要能用有符号 32 位整数表示。缺少字段、必需键重复、耗时非法、路径不符合约定的记录都会被跳过。所有有效记录都计入统计，与 HTTP 状态码无关。

## 算法

```mermaid
flowchart TD
    A["Read one router record"] --> B["Extract and validate five fields"]
    B --> C["Normalize the path"]
    C --> D["Group by method and path"]
    D --> E["Summarize each group"]
```

每条输入最多经过一次前四步。最后一步只读取为各端点保留下来的统计数据。

1. **解析。** 按空格和制表符切分，再扫描一遍字段。遇到路由器标记后，按每个相关字段中第一个 `=` 拆分键和值，查询参数的值可以继续包含等号。五个字段全部验证通过后，再更新分组。
2. **归一化。** 去掉查询字符串，按 `/` 拆分路径，替换纯数字段，再用 `/` 拼回去。保留空路径段，就能保留开头、末尾和连续的斜杠。
3. **聚合。** 用 HTTP 方法加归一化路径做哈希键。每组保存响应时间列表、耗时累计和及 dyno 频次表。列表长度就是调用次数。如果按固定目标出报表，先用目标键初始化同一张哈希表，再读日志。
4. **汇总。** 用累计和除以调用次数得到均值。每组的耗时只排序一次。取中间一个或两个值求中位数，再线性扫描连续的相等值来找众数。只有看到更长的一段才更新众数。由于列表已经排序，频次并列时会保留较小的耗时。最后扫描一次 dyno 频次表，先比次数，再比名称的字典序。

例如，排序后的耗时为 `18, 18, 21`，均值为 19，中位数和众数都是 18。若只有 `33, 39` 两个耗时，中位数为 36，按并列规则众数为 33。

如果只需要固定六条路由，可以预先建六个命名分组。如果后缀固定为 `ms`，验证后缀后就可以去掉末尾两个字符。如果只有一个已知的 ID 位置，只检查对应段就够了。通用实现接收可迭代的日志输入和可选的已归一化目标列表，并把占位符和耗时后缀设为实例配置。目标键应使用同一个占位符。空后缀支持直接传入整数。后缀决定如何解析、以什么单位报告，同一批日志应使用统一的单位。五个必需字段名和路由器标记属于日志格式本身。

如果路由已知，给每条路由写一个简短的整路径匹配正则，可以精确表达哪些数字位置是 ID。对替换所有纯数字段的规则，按字面分隔符拆字段和路径就够了。面试中，用一次线性扫描也更容易说清重复字段、分隔符和查询字符串的处理方式。

## Java 解法

使用 Java 17 或更高版本，将代码保存为 `HerokuLogAnalyzer.java`，运行 `javac HerokuLogAnalyzer.java && java HerokuLogAnalyzer`。分析器有两个核心方法，`analyze` 和 `summarize`。构造函数配置占位符和耗时后缀。占位符使用非空且不含斜杠的单个路径段，后缀不含空白字符。返回结果的每一行都是一个以五项指标名为键的映射。

```java
import java.util.ArrayList;
import java.util.HashMap;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.StringTokenizer;

public class HerokuLogAnalyzer {
    private static final String ROUTER = "heroku[router]:";
    private static final Set<String> REQUIRED =
            Set.of("method", "path", "dyno", "connect", "service");
    private final String placeholder;
    private final String durationSuffix;

    private static class Bucket {
        final List<Integer> times = new ArrayList<>();
        final Map<String, Integer> dynos = new HashMap<>();
        long total;
    }

    public HerokuLogAnalyzer() {
        this("{resource_id}", "ms");
    }

    public HerokuLogAnalyzer(String placeholder, String durationSuffix) {
        this.placeholder = placeholder;
        this.durationSuffix = durationSuffix;
    }

    public Map<String, Map<String, Object>> analyze(
            Iterable<String> logs, List<String> trackedEndpoints) {
        Map<String, Bucket> buckets = new LinkedHashMap<>();
        if (trackedEndpoints != null) {
            for (String endpoint : trackedEndpoints) {
                buckets.putIfAbsent(endpoint, new Bucket());
            }
        }

        rows:
        for (String line : logs) {
            // Step 1: Scan fields and validate the request.
            if (line.indexOf('\n') >= 0 || line.indexOf('\r') >= 0) {
                continue;
            }
            Map<String, String> fields = new HashMap<>();
            boolean routerSeen = false;
            StringTokenizer tokens = new StringTokenizer(line, " \t");
            while (tokens.hasMoreTokens()) {
                String token = tokens.nextToken();
                if (token.equals(ROUTER)) {
                    if (routerSeen) {
                        continue rows;
                    }
                    routerSeen = true;
                    continue;
                }
                int equals = token.indexOf('=');
                if (!routerSeen || equals < 0) {
                    continue;
                }
                String key = token.substring(0, equals);
                if (REQUIRED.contains(key)) {
                    String value = token.substring(equals + 1);
                    if (value.isEmpty() || value.indexOf('"') >= 0
                            || fields.putIfAbsent(key, value) != null) {
                        continue rows;
                    }
                }
            }
            if (fields.size() != REQUIRED.size()) {
                continue;
            }
            String path = fields.get("path");
            String dyno = fields.get("dyno");
            if (!path.startsWith("/") || path.indexOf('#') >= 0
                    || !dyno.chars().allMatch(c -> c < 128)) {
                continue;
            }
            long responseTime = 0;
            for (String key : List.of("connect", "service")) {
                String value = fields.get(key);
                if (!value.endsWith(durationSuffix)) {
                    continue rows;
                }
                String digits = value.substring(0, value.length() - durationSuffix.length());
                if (digits.isEmpty() || !digits.chars().allMatch(c -> c >= '0' && c <= '9')) {
                    continue rows;
                }
                try {
                    responseTime += Integer.parseInt(digits);
                } catch (NumberFormatException overflow) {
                    continue rows;
                }
            }
            if (responseTime > Integer.MAX_VALUE) {
                continue;
            }

            // Step 2: Normalize complete numeric path segments.
            int query = path.indexOf('?');
            if (query >= 0) {
                path = path.substring(0, query);
            }
            StringBuilder normalized = new StringBuilder();
            int segmentStart = 0;
            while (true) {
                int slash = path.indexOf('/', segmentStart);
                int segmentEnd = slash < 0 ? path.length() : slash;
                String segment = path.substring(segmentStart, segmentEnd);
                boolean numeric = !segment.isEmpty()
                        && segment.chars().allMatch(c -> c >= '0' && c <= '9');
                normalized.append(numeric ? placeholder : segment);
                if (slash < 0) {
                    break;
                }
                normalized.append('/');
                segmentStart = slash + 1;
            }
            String endpoint = fields.get("method") + " " + normalized;

            // Step 3: Update the endpoint bucket.
            if (trackedEndpoints != null && !buckets.containsKey(endpoint)) {
                continue;
            }
            Bucket bucket = buckets.computeIfAbsent(endpoint, key -> new Bucket());
            bucket.times.add((int) responseTime);
            bucket.total += responseTime;
            bucket.dynos.merge(dyno, 1, Integer::sum);
        }

        // Step 4: Materialize the report in endpoint order.
        Map<String, Map<String, Object>> report = new LinkedHashMap<>();
        for (var entry : buckets.entrySet()) {
            report.put(entry.getKey(), summarize(entry.getValue()));
        }
        return report;
    }

    private Map<String, Object> summarize(Bucket bucket) {
        // Compute mean and median, then scan sorted runs for the time mode.
        List<Integer> times = bucket.times;
        int count = times.size();
        double mean = 0.0;
        double median = 0.0;
        Integer mode = null;
        if (count > 0) {
            mean = (double) bucket.total / count;
            times.sort(null);
            int middle = count / 2;
            median = count % 2 == 1
                    ? times.get(middle)
                    : ((long) times.get(middle - 1) + times.get(middle)) / 2.0;

            int runLength = 0;
            int bestFrequency = 0;
            for (int i = 0; i < count; i++) {
                int time = times.get(i);
                runLength = i > 0 && time == times.get(i - 1) ? runLength + 1 : 1;
                if (runLength > bestFrequency) {
                    bestFrequency = runLength;
                    mode = time;
                }
            }
        }

        // Pick the most frequent dyno, breaking ties by name.
        String dynoMode = null;
        int bestDynoFrequency = 0;
        for (var entry : bucket.dynos.entrySet()) {
            String name = entry.getKey();
            int frequency = entry.getValue();
            if (frequency > bestDynoFrequency
                    || (frequency == bestDynoFrequency && name.compareTo(dynoMode) < 0)) {
                bestDynoFrequency = frequency;
                dynoMode = name;
            }
        }

        Map<String, Object> metrics = new LinkedHashMap<>();
        metrics.put("called", count);
        metrics.put("response_time_mean", mean);
        metrics.put("response_time_median", median);
        metrics.put("response_time_mode", mode);
        metrics.put("dyno_mode", dynoMode);
        return metrics;
    }

    public static void main(String[] args) {
        var analyzer = new HerokuLogAnalyzer();
        String ticket = "heroku[router]: method=POST path=/api/online/platforms/"
                + "facebook_canvas/users/101/add_ticket dyno=web.12 connect=12ms service=21ms";
        String messages = "heroku[router]: method=GET path=/api/users/101/count_pending_messages"
                + " dyno=web.8 connect=9ms service=9ms";
        String save = "heroku[router]: method=POST path=/logs/save_personal_data"
                + " dyno=web.10 connect=1ms service=42ms";
        record Example(String label, HerokuLogAnalyzer solver, List<String> logs,
                       List<String> targets) {}

        var examples = List.of(
                // Source timings: three separate endpoints with times 33, 18, and 43.
                new Example("Source sample", analyzer, List.of(ticket, messages, save), null),
                // Three user IDs merge, giving mean 19, median 18, mode 18, and web.8.
                new Example("Odd group", analyzer, List.of(messages,
                        "heroku[router]: method=GET path=/api/users/202/count_pending_messages"
                                + " dyno=web.8 connect=11ms service=10ms",
                        "heroku[router]: method=GET path=/api/users/303/count_pending_messages"
                                + " dyno=web.2 connect=9ms service=9ms"), null),
                // Two calls give median 36, time mode 33, and lexical dyno winner web.10.
                new Example("Even group and ties", analyzer, List.of(save.replace(
                        "connect=1ms service=42ms", "connect=1ms service=38ms"),
                        save.replace("web.10 connect=1ms service=42ms",
                                "web.2 connect=1ms service=32ms")), null),
                // Preseed an unseen target, keep target order, and omit the untracked POSTs.
                new Example("Tracked endpoints", analyzer, List.of(ticket, messages, save), List.of(
                        "GET /api/users/{resource_id}",
                        "GET /api/users/{resource_id}/count_pending_messages")),
                // Skip a glued pair, a missing service time, and an invalid duration.
                new Example("Malformed records", analyzer, List.of(messages,
                        ticket + " bytes=782014-01-09T06:16:53.742892+00:00 " + messages,
                        messages.replace(" service=9ms", ""),
                        messages.replace("connect=9ms", "connect=-9ms")), null),
                // Apply a custom suffix and placeholder, strip the query, and preserve slashes.
                new Example("Custom format", new HerokuLogAnalyzer(":id", "us"), List.of(
                        "heroku[router]: method=GET path=/users/007//orders/42/?page=a=b"
                                + " dyno=web.1 connect=0us service=5us"), null)
        );

        for (Example example : examples) {
            System.out.println(example.label());
            for (var entry : example.solver().analyze(example.logs(), example.targets()).entrySet()) {
                var row = entry.getValue();
                System.out.printf(Locale.ROOT, "%s | %d | %.3f | %.3f | %s | %s%n",
                        entry.getKey(), row.get("called"), row.get("response_time_mean"),
                        row.get("response_time_median"), row.get("response_time_mode"),
                        row.get("dyno_mode"));
            }
        }
    }
}
```

## Python 解法

使用 Python 3.10 或更高版本，将代码保存为 `heroku_log_analyzer.py`，运行 `python3 heroku_log_analyzer.py`。该类有同样的两个核心方法，返回的字典采用相同的键。两种实现采用相同的整数耗时范围，接受的耗时数值一致。

```python
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from itertools import groupby

ROUTER = "heroku[router]:"
REQUIRED = {"method", "path", "dyno", "connect", "service"}
MAX_RESPONSE_TIME = (1 << 31) - 1
Metrics = dict[str, int | float | str | None]


@dataclass
class Bucket:
    times: list[int] = field(default_factory=list)
    dynos: dict[str, int] = field(default_factory=dict)
    total: int = 0


class HerokuLogAnalyzer:
    def __init__(self, placeholder: str = "{resource_id}", duration_suffix: str = "ms"):
        self.placeholder = placeholder
        self.duration_suffix = duration_suffix

    def analyze(
        self, logs: Iterable[str], tracked_endpoints: Sequence[str] | None = None
    ) -> dict[str, Metrics]:
        buckets = {}
        if tracked_endpoints is not None:
            buckets = {endpoint: Bucket() for endpoint in tracked_endpoints}

        for line in logs:
            # Step 1: Scan fields and validate the request.
            if "\n" in line or "\r" in line:
                continue
            fields = {}
            router_seen = False
            invalid = False
            for token in line.replace("\t", " ").split(" "):
                if token == ROUTER:
                    if router_seen:
                        invalid = True
                        break
                    router_seen = True
                    continue
                key, separator, value = token.partition("=")
                if router_seen and separator and key in REQUIRED:
                    if not value or '"' in value or key in fields:
                        invalid = True
                        break
                    fields[key] = value
            if invalid or fields.keys() != REQUIRED:
                continue
            path, dyno = fields["path"], fields["dyno"]
            if not path.startswith("/") or "#" in path or not dyno.isascii():
                continue
            durations = []
            for key in ("connect", "service"):
                value = fields[key]
                if not value.endswith(self.duration_suffix):
                    break
                digits = value.removesuffix(self.duration_suffix)
                if not digits.isascii() or not digits.isdecimal():
                    break
                significant = digits.lstrip("0")
                if len(significant) > len(str(MAX_RESPONSE_TIME)):
                    break
                durations.append(int(significant or "0"))
            response_time = sum(durations)
            if len(durations) != 2 or response_time > MAX_RESPONSE_TIME:
                continue

            # Step 2: Normalize complete numeric path segments.
            path = path.partition("?")[0]
            normalized = "/".join(
                self.placeholder if part.isascii() and part.isdecimal() else part
                for part in path.split("/")
            )
            endpoint = fields["method"] + " " + normalized

            # Step 3: Update the endpoint bucket.
            if endpoint not in buckets:
                if tracked_endpoints is not None:
                    continue
                buckets[endpoint] = Bucket()
            bucket = buckets[endpoint]
            bucket.times.append(response_time)
            bucket.total += response_time
            bucket.dynos[dyno] = bucket.dynos.get(dyno, 0) + 1

        # Step 4: Materialize the report in endpoint order.
        return {endpoint: self._summarize(bucket) for endpoint, bucket in buckets.items()}

    def _summarize(self, bucket: Bucket) -> Metrics:
        # Compute mean and median, then scan sorted runs for the time mode.
        times = bucket.times
        count = len(times)
        mean = median = 0.0
        mode = None
        if count:
            mean = bucket.total / count
            times.sort()
            middle = count // 2
            median = float(times[middle]) if count % 2 else (times[middle - 1] + times[middle]) / 2
            best_frequency = 0
            for time, run in groupby(times):
                frequency = sum(1 for _ in run)
                if frequency > best_frequency:
                    best_frequency, mode = frequency, time

        # Pick the most frequent dyno, breaking ties by name.
        dyno_mode = min(bucket.dynos, key=lambda name: (-bucket.dynos[name], name), default=None)
        return {
            "called": count,
            "response_time_mean": mean,
            "response_time_median": median,
            "response_time_mode": mode,
            "dyno_mode": dyno_mode,
        }


if __name__ == "__main__":
    analyzer = HerokuLogAnalyzer()
    ticket = (
        "heroku[router]: method=POST path=/api/online/platforms/"
        "facebook_canvas/users/101/add_ticket dyno=web.12 connect=12ms service=21ms"
    )
    messages = (
        "heroku[router]: method=GET path=/api/users/101/count_pending_messages"
        " dyno=web.8 connect=9ms service=9ms"
    )
    save = (
        "heroku[router]: method=POST path=/logs/save_personal_data"
        " dyno=web.10 connect=1ms service=42ms"
    )
    examples = [
        # Source timings: three separate endpoints with times 33, 18, and 43.
        ("Source sample", analyzer, [ticket, messages, save], None),
        # Three user IDs merge, giving mean 19, median 18, mode 18, and web.8.
        ("Odd group", analyzer, [
            messages,
            "heroku[router]: method=GET path=/api/users/202/count_pending_messages"
            " dyno=web.8 connect=11ms service=10ms",
            "heroku[router]: method=GET path=/api/users/303/count_pending_messages"
            " dyno=web.2 connect=9ms service=9ms",
        ], None),
        # Two calls give median 36, time mode 33, and lexical dyno winner web.10.
        ("Even group and ties", analyzer, [
            save.replace("connect=1ms service=42ms", "connect=1ms service=38ms"),
            save.replace("web.10 connect=1ms service=42ms", "web.2 connect=1ms service=32ms"),
        ], None),
        # Preseed an unseen target, keep target order, and omit the untracked POSTs.
        ("Tracked endpoints", analyzer, [ticket, messages, save], [
            "GET /api/users/{resource_id}",
            "GET /api/users/{resource_id}/count_pending_messages",
        ]),
        # Skip a glued pair, a missing service time, and an invalid duration.
        ("Malformed records", analyzer, [
            messages, ticket + " bytes=782014-01-09T06:16:53.742892+00:00 " + messages,
            messages.replace(" service=9ms", ""), messages.replace("connect=9ms", "connect=-9ms"),
        ], None),
        # Apply a custom suffix and placeholder, strip the query, and preserve slashes.
        ("Custom format", HerokuLogAnalyzer(":id", "us"), [
            "heroku[router]: method=GET path=/users/007//orders/42/?page=a=b"
            " dyno=web.1 connect=0us service=5us",
        ], None),
    ]

    for label, solver, logs, targets in examples:
        print(label)
        for endpoint, row in solver.analyze(logs, targets).items():
            mode = row["response_time_mode"]
            dyno = row["dyno_mode"]
            print(
                f"{endpoint} | {row['called']} | {row['response_time_mean']:.3f} | "
                f"{row['response_time_median']:.3f} | "
                f"{mode if mode is not None else 'null'} | {dyno if dyno is not None else 'null'}"
            )
```

## 核对运行输出

两个程序按相同的顺序打印端点、调用次数、均值、中位数、响应时间众数和 dyno 众数。这些用例的完整输出如下。

```text
Source sample
POST /api/online/platforms/facebook_canvas/users/{resource_id}/add_ticket | 1 | 33.000 | 33.000 | 33 | web.12
GET /api/users/{resource_id}/count_pending_messages | 1 | 18.000 | 18.000 | 18 | web.8
POST /logs/save_personal_data | 1 | 43.000 | 43.000 | 43 | web.10
Odd group
GET /api/users/{resource_id}/count_pending_messages | 3 | 19.000 | 18.000 | 18 | web.8
Even group and ties
POST /logs/save_personal_data | 2 | 36.000 | 36.000 | 33 | web.10
Tracked endpoints
GET /api/users/{resource_id} | 0 | 0.000 | 0.000 | null | null
GET /api/users/{resource_id}/count_pending_messages | 1 | 18.000 | 18.000 | 18 | web.8
Malformed records
GET /api/users/{resource_id}/count_pending_messages | 1 | 18.000 | 18.000 | 18 | web.8
Custom format
GET /users/:id//orders/:id/ | 1 | 5.000 | 5.000 | 5 | web.1
```

## 时间和空间复杂度

设 `N` 为输入字符串数量，`L` 为平均行长，`Lmax` 为最大行长。设 `E` 为输出端点数，包含零调用的目标。对端点 `e`，设 `k_e` 为计入统计的请求数，`D_e` 为不同 dyno 的个数。设 `T` 为输入目标列表的总字符数，另为每一项计一个单位的开销。假设占位符和耗时后缀长度固定，哈希表操作按平均情况分析。

**时间。** 解析与归一化对每行扫描常数次，包括对字符串键做哈希和比较，总耗时为 `O(N · L)`。初始化目标分组花费 `O(T)`。对各组排序花费 `O(Σ k_e log k_e)`。由于每条计入统计的请求只属于一个分组，该项至多为 `O(N log N)`。排序完成后，每个端点求均值、读取中位数都只需要常数时间。扫描相同耗时的连续段共花费 `O(Σ k_e)`。扫描 dyno 频次表共访问 `Σ D_e` 项，最多为 `N`。并列时比较名称的总耗时不超过各端点去重后 dyno 名称的总长度，已经由输入长度覆盖。计入所有输出行，总时间为 `O(N · L + T + E + Σ k_e log k_e)`。

**空间。** 耗时列表为每条计入统计的请求保存一个整数。频次表为**每个端点内**不同的 dyno 各保留一项，总共最多 `N` 项。输出行包含 `O(E)` 个字段，并复用归一化键。设 `S_keys` 为保留的端点键和 dyno 名称的总长度。排序可能需要与最大分组大小成正比的临时缓冲区，解析单行最多需要 `O(Lmax)` 临时空间。因此，包含输出且排除输入时，峰值空间为 `O(N + E + S_keys + Lmax)`。如果 dyno 名称长度有界，端点键的典型长度为 `O(L)`，则保留的数据占用 `O(N + E · L)` 空间。标签可能任意长或目标键明显更长时，按实际字符总数估算。

扫描日志的耗时与输入大小成线性关系。选择排序是为了方便求中位数，也让众数可以复用排好的数据。如果面试官要求每组达到期望线性时间，可以用随机 Quickselect 找到中间的一个或两个排名，再用响应时间频次表求众数。Quickselect 若连续遇到不利的枢轴，可能退化到二次时间。中位数的中位数算法能保证线性选择，但实现更复杂。如果面试官给出了很小且已知的耗时范围，可以用直方图计数并扫描各桶，同时求出两个指标，无需保留耗时列表。
