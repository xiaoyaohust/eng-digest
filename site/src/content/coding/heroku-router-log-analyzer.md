---
title: "Heroku Router Log Analyzer"
description: "Parse router logs without regex, group requests by normalized endpoint, and compute exact counts, medians, and modes in Java and Python."
date: 2026-12-20
difficulty: medium
patterns: [string-parsing, hash-map, sorting]
languages: [java, python]
tags: [logs, hash-table, aggregation, interview]
draft: false
---

Two requests can hit the same API route even when their raw paths contain different user IDs. In this interview problem, the path gives you the grouping rule, and the timing data determines what each group must keep. A running sum is enough for the mean. To compute the exact median without a bound small enough for a histogram, the sort-based solution below keeps the individual response times.

## Problem statement

Given an iterable of Heroku router log lines, report statistics for each endpoint. Each record has a router prefix and whitespace-delimited `key=value` fields. Read `method`, `path`, `dyno` (the backend instance), `connect`, and `service`. The response time is `connect + service`, in milliseconds for the supplied format. For example, the following three records use the timings and dynos from the prompt with sample user IDs substituted and unrelated metadata omitted:

```text
2014-01-09T06:16:53.748849+00:00 heroku[router]: method=POST path=/api/online/platforms/facebook_canvas/users/101/add_ticket dyno=web.12 connect=12ms service=21ms
2014-01-09T06:16:53.742892+00:00 heroku[router]: method=GET path=/api/users/101/count_pending_messages dyno=web.8 connect=9ms service=9ms
2014-01-09T06:16:53.766841+00:00 heroku[router]: method=POST path=/logs/save_personal_data dyno=web.10 connect=1ms service=42ms
```

Replace each user ID with `{resource_id}`. The endpoint identifier is the HTTP method, one space, and the normalized path. For example, `GET /api/users/101/count_pending_messages` and `GET /api/users/202/count_pending_messages` have the same identifier. A `POST` to that path has a separate identifier.

Return a map keyed by endpoint identifier, with a map of five metrics for each key:

<div class="table-scroll" role="region" aria-label="Endpoint metrics" tabindex="0">

| Metric | Definition |
| --- | --- |
| `called` | Number of valid requests in the endpoint group. |
| `response_time_mean` | Sum of the response times divided by the request count. |
| `response_time_median` | Middle sorted time for an odd count, or the average of the two middle times for an even count. |
| `response_time_mode` | Most frequent response time. |
| `dyno_mode` | Dyno with the most requests in the group. |

</div>

The single-record report for the first endpoint is shown below. The other two endpoints have response times of 18 and 43 ms, respectively. The prompt also illustrates a larger report. Its example with three ticket requests, a mean of about 38.67 ms, and a median and mode of 33 ms describes a separate aggregate from the three displayed input records. In the prompt's row-oriented hash format, the outer map key would appear in a field named `request_identifier`.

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

## Clarify the contract with the interviewer

**Case A — One record per line or concatenated export.** Ask whether the line breaks in the pasted sample were lost during export. The analyzer expects one record per input string, with line terminators removed. It skips strings with an embedded line break or a second router prefix token. If the data truly concatenates records, first recover boundaries in the input layer using a confirmed framing rule. In the sample, the second timestamp touches the preceding `bytes` value, so splitting on spaces does not recover the boundary.

**Case B — Discover endpoints or report a fixed list.** Ask whether to report every observed endpoint or only the six route patterns in the longer example. With no `tracked_endpoints` argument in Python, or `null` in Java, emit all observed endpoints in first-seen order. With a list, preseed its normalized keys and ignore requests outside it. The output keeps list order, collapses duplicate keys, and includes untouched targets. An empty list requests an empty report. For an untouched target, the prompt shows zero for count, mean and median, with blank modes. This solution uses `0`, `0.0`, `0.0`, and two nulls in that order. If the consumer needs to distinguish an undefined mean or median from a legitimate zero, those two fields can be nullable as well.

**Case C — Tied modes.** Ask whether to return all winners or one. A single-value report needs a reproducible rule. Choose the smaller response time and the lexicographically smaller dyno name among tied candidates. Thus, when `web.10` and `web.2` tie, `web.10` wins by text order. If every time occurs once, the smallest is the mode under this rule. A list of winners or a null for a group without a repeated time would be a different output contract.

**Case D — Which path segments count as IDs?** Ask whether IDs only follow `users` or may occupy any numeric segment. The implementation strips the query string and replaces every nonempty slash-delimited segment consisting entirely of ASCII digits. So `/users/007/orders/42/?page=2` becomes `/users/{resource_id}/orders/{resource_id}/`. Repeated and trailing slashes are preserved. Percent escapes and mixed segments such as `v2` are left as written. If a numeric segment is a literal version or year, use known route templates or restrict replacement to designated positions.

**Case E — What is a valid record?** Ask whether to reject the batch or skip a bad record. Here, a record needs one `heroku[router]:` token and one occurrence of each required field after it. Tokens are separated by spaces or tabs. Required values are unquoted and whitespace-free, with a nonempty method, a slash-prefixed path without a fragment, and a nonempty ASCII dyno label. Extra fields are ignored and can contain whitespace-free quoted values such as `fwd="192.0.2.8"`. A production format with quoted spaces needs a quote-aware tokenizer. Durations are nonnegative decimal integers with the configured suffix, and their sum must fit a signed 32-bit integer. Missing fields, duplicate required keys, invalid times, and paths outside this contract are skipped. Every valid row counts regardless of HTTP status.

## Algorithm

```mermaid
flowchart TD
    A["Read one router record"] --> B["Extract and validate five fields"]
    B --> C["Normalize the path"]
    C --> D["Group by method and path"]
    D --> E["Summarize each group"]
```

Each input record goes through the first four steps at most once. The final step reads only the retained endpoint data.

1. **Parse.** Split on spaces and tabs and scan the tokens once. After the router marker, split each relevant token at its first `=`, so a query value may contain further equals signs. Validate the five fields before updating a group.
2. **Normalize.** Drop the query, split the path on `/`, replace all-digit segments, and join with `/`. Leading, trailing, and repeated separators survive because empty segments stay in the string.
3. **Aggregate.** Use the method and normalized path as the hash key. Store a list of response times, a running sum, and a frequency map for dynos. The list size gives the call count. For a report over fixed targets, preseed the same map with the requested keys before reading the logs.
4. **Summarize.** Divide the sum by the count for the mean. Sort each group's times once. The middle position or pair gives the median, and a linear scan of equal-value runs gives the mode. A strictly longer run replaces the current winner. Since times are sorted, this keeps the smaller time in a tie. Scan the dyno frequency map once, using frequency first and text order second.

For example, sorted times `18, 18, 21` give a mean of 19, a median of 18, and a mode of 18. Two times `33, 39` give a median of 36 and a mode of 33 under the tie rule.

A fixed six-route report could start with six named buckets. A fixed `ms` suffix permits removing two characters after checking the suffix. A single known ID position permits a direct segment check. The generic implementation takes an iterable of records and an optional list of already-normalized targets, and makes the placeholder and duration suffix instance settings. Use the same placeholder in target keys. An empty suffix accepts bare integers. A suffix controls parsing and the unit reported, so a batch must use one unit. The five required field names and router marker describe the log schema.

A short anchored regex per known route can express which numeric positions are IDs. For the all-numeric-segment rule, literal token and path splitting are enough. The same linear scan also makes the decisions about duplicate fields, delimiters, and query strings visible to the interviewer.

## Java solution

Save as `HerokuLogAnalyzer.java` and run `javac HerokuLogAnalyzer.java && java HerokuLogAnalyzer` with Java 17 or later. The analyzer has two core methods, `analyze` and `summarize`. Its constructors configure the placeholder and duration suffix. Use a nonempty slash-free path segment for the placeholder and a whitespace-free suffix. Each returned row is a map with the five metric names as keys.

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

## Python solution

Save as `heroku_log_analyzer.py` and run `python3 heroku_log_analyzer.py` with Python 3.10 or later. The class has the same two core methods and returns dictionaries with the same keys. Both implementations use the same integer timing range so they accept the same duration values.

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

## Verify the output

Both programs print columns in the order endpoint, count, mean, median, time mode, and dyno mode. The full report on these cases is:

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

## Time and space complexity

Let `N` be the number of input strings, `L` their average length, and `Lmax` the maximum line length. Let `E` be the number of reported endpoints, including zero-call targets, `k_e` the number of accepted requests for endpoint `e`, and `D_e` its number of distinct dynos. Let `T` be the total character count of the supplied target list, counting one unit of overhead per entry. Assume a fixed-size placeholder and duration suffix, and average-case hash table operations.

**Time.** Parsing and normalizing scan each line a constant number of times, for `O(N · L)` total, including hashing and comparing the strings used as keys. Seeding targets costs `O(T)`. Sorting each group costs `O(Σ k_e log k_e)`, at most `O(N log N)` because the groups partition the accepted requests. Computing the mean and reading the median then take constant time per endpoint. The time-mode run scans do `O(Σ k_e)` work. The dyno scan visits `Σ D_e` entries, which is at most `N`. Any text comparisons for dyno ties cost at most the total length of the distinct per-endpoint dyno names, already bounded by the input length. Including all output rows, the total is `O(N · L + T + E + Σ k_e log k_e)`.

**Space.** The lists retain one integer per accepted request. The frequency maps retain one entry per distinct dyno **per endpoint**, at most `N` entries in total. Output rows use `O(E)` fields and reuse the normalized keys. Let `S_keys` be the combined length of the retained endpoint keys and dyno labels. Sorting may need a temporary buffer proportional to the largest bucket, and parsing needs at most `O(Lmax)` scratch space for one line. Peak space, including the output and excluding the input, is therefore `O(N + E + S_keys + Lmax)`. With bounded dyno labels and endpoint keys of typical length `O(L)`, retained space is `O(N + E · L)`. For arbitrarily long labels or unusually long target keys, use the character-count bound.

The log scan is linear in input size. Sorting is a deliberate choice for the median and also lets it share the ordered data with the mode scan. If the interviewer asks for expected linear time per group, use randomized Quickselect for the middle rank or ranks and a response-time frequency map for the mode. Quickselect can take quadratic time with unlucky pivots. Median-of-medians can guarantee linear selection with more implementation work. If the interviewer gives a small, known timing range instead, a histogram supports both statistics by counting and scanning the bins without retaining a list of times.
