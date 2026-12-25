---
title: "网格植物感染：扩散、康复、死亡与隔离带"
description: "五道层层递进的网格题，涵盖多源 BFS、按时间推进的事件模拟与精确隔离带规划，附 Java 和 Python 实现。"
socialTitle: "网格植物感染：扩散与隔离带"
socialDescription: "五道递进网格题：多源 BFS、三队列事件归并与隔离带搜索。"
lang: zh-CN
draft: false
---

## 题目

给定一个矩形植物网格。`X` 表示已感染，`.` 表示健康，后续部分还会加入表示免疫的 `I`。每个格子的八个邻居包含对角线方向。每天，已感染的植物会传染给周围所有相邻的健康植物；当天新感染的植物要到次日才能继续传播。依次回答五个难度递增的问题：

1. 网格中只有 `X` 和 `.`，多少天后不再可能出现新的感染？
2. 加入既不会被感染也不会传播的 `I`，多少天后感染停止？
3. 每株植物在感染满 `D` 天后康复并变为免疫状态。多少天后**不再有任何待发生的感染或康复**？
4. 如果一株已感染的植物在任意时刻拥有至少 `K` 个已感染邻居，就会启动一个为期 `D` 天的死亡倒计时。多少天后不再有任何状态变化，总共有多少株植物死亡？
5. 每天开始时，你可以选择焚烧一整行或一整列。死亡植物总数的最小值是多少？

原题笔记曾短暂探讨过另一个感染阈值 `T`，随后明确回到了最初的规则：**只要有一个已感染邻居就会被传染**。本文解法遵循这一最终版本。`K` 只用于第 4 部分的死亡规则及其在第 5 部分的延续。网格尺寸、`D` 和 `K` 均不写死。

### 精确的每日时间线

后续部分必须明确事件顺序。本文始终采用如下顺序：当天**开始**时可执行一次可选的焚烧；现有已感染植物向外传播；次日生效的所有新感染同时可见；任何新满足 `K` 条件的已感染植物启动死亡倒计时；到期死亡发生；最后，未安排死亡的到期植物发生康复。在第 `t` 天被感染的植物，会在第 `t + 1` 天首次向外传播，并正常在第 **`t + D` 天结束时**康复。因此即便 `D = 1`，它也会先传播再康复。第 0 天代表初始输入状态；答案是最后一次实际发生状态变化的那一天，如果什么变化都不会发生，答案就是 0。

植物一旦进入死亡倒计时，就会一直保持感染状态，直到在触发日 `+ D` 天死亡，它原本的康复安排随之取消。之后已感染邻居数降到 `K` 以下也不会取消已经排期的死亡。只有*已感染*的植物才会触发这一规则。这些约定与原题讨论的最终口径一致。如果面试官改成同日康复优先于死亡，或者要求 `K` 个邻居连续保持成立，事件顺序和状态转移就必须相应调整。

第 5 部分还需要补充一条约定，因为简短的题面没有说明焚烧的代价。这里规定焚烧会杀死**该行或该列上所有仍存活的植物**，包括健康、已感染、免疫和已康复的植物。这些死亡都计入优化目标，此前已经死亡或已被焚烧的格子不会重复计费。被焚烧的格子永久清空并阻断传播。焚烧是可选操作，每天至多烧一行*或*一列，并且可以发生在第一天的传播和死亡阈值检查之前。如果把焚烧视为无代价清除，就会变成一个截然不同的优化问题。下文也会讨论这些替代解释。

## 第 1、2 部分：多源 BFS

把**所有**初始的 `X` 格子以距离 0 放入队列。队列的每一层对应一天。处理一个已感染格子时，检查它的八个邻居：`.` 在首次被发现时标记为感染并进入下一层，`I` 直接跳过。发现时立即标记可以防止重复入队，而按当前层固定长度扩展则保证新感染的格子不会在同一天继续传播。

对于单行 `X...`，各格子的感染天数是 0、1、2、3，因此答案是 3。加入免疫墙后，部分 `.` 格子可能永远不会被传染；稳定意味着**不会再发生任何变化**，而不是所有植物都被感染。对于 `m × n` 网格，这两部分的时间复杂度都是 `O(mn)`，最坏情况下的队列空间也是 `O(mn)`。检查八个邻居只是常数因子。

## 第 3 部分：BFS 加上最后一次康复

一个很关键的简化在于：在既定时间线下，康复不会改变任何格子的首次感染时间。对于任意 `D ≥ 1`，每个已感染格子在康复之前，都有机会在次日完成一次传播。因此，同一趟多源 BFS 就能直接算出每个可达格子的首次感染日。如果最后一次感染发生在第 `L` 天，那么最后一次康复就发生在第 `L + D` 天。若初始网格中没有 `X`，直接返回 0。时间与空间复杂度仍然是 `O(mn)`，完全不需要空转模拟 `D` 天。

## 第 4 部分：感染时刻加按时间顺序的事件流

死亡引入了第二个时钟。一株植物可以在第 0 天感染，在第 4 天凑齐第 `K` 个已感染邻居，并在第 `4 + D` 天死亡，而不是第 `0 + D` 天。触发死亡时，正常康复会被取消。此外，植物康复或死亡时，周围邻居的已感染邻居数也会随之减少。

仍然先跑 BFS 求出所有首次感染日。这依然有效：每株已感染植物都会在次日完成传播，**早于**当天任何到期的死亡或康复。接着需要按 `(day, event type)` 顺序处理三类事件：

| 事件 | 同日优先级 | 效果 |
| --- | ---: | --- |
| 感染 | 1 | 将该植物标记为感染；给每个邻居的已感染邻居计数加 1；检查新满足条件的死亡触发。 |
| 死亡 | 2 | 如果仍处于感染状态且今天正是它的排期死亡日，移除其感染状态并把邻居计数减 1。 |
| 康复 | 3 | 如果仍处于感染状态且未安排死亡，移除其感染状态并把邻居计数减 1。 |

这些事件还有一个非常实用的性质。BFS 产生的感染日是非递减的；给每个感染日加上同一个 `D` 得到的康复日同样非递减；而死亡只会在按时间顺序处理触发条件时排期，因此死亡日（触发日 `+ D`）入队时也是非递减的。只要为三类事件各维护一个 **FIFO 队列**，每步取三个队头中最早的一个，同一天按上表顺序打破平局。这是常数时间的三路归并，不需要通用的优先队列。

以 `XX..`、`D = 2`、`K = 2` 为例：第二株植物在第 1 天获得第二个已感染邻居，排期在第 3 天死亡；第三株植物在第 2 天达到阈值，在第 4 天死亡；两端两株植物正常康复。答案是 `(4 days, 2 deaths)`。一旦安排了死亡，队列中原本排好的康复事件就过期了，处理时检查植物当前状态即可忽略。

每个可达格子至多产生一次感染、一次正常康复和一次排期死亡事件。BFS 加上三队列归并总共只需要 `O(mn)` 时间和 `O(mn)` 空间，每个事件最多检查八个邻居。因为读入网格本身就需要 `Ω(mn)`，这已经达到渐近最优，同时避免了在 `D` 很大时按天开桶的内存浪费。

## 第 5 部分：精确但开销更高的规划器

前四部分都在求一个固定过程的最终结果，第 5 部分则要求*每天*选择一个动作，而动作会改变后续网格。像“烧掉感染最多的一行”这样的贪心规则可能牺牲大量健康植物，却错过代价更低的一列。只在第 0 天枚举烧哪一行或哪一列也不够，因为第二次有效的焚烧可能取决于第一天的扩散结果。

对于规模较小的面试网格，可以采用记忆化状态空间搜索。状态记录每个格子当前是健康、免疫、已康复、已死亡、已焚烧还是已感染；对已感染格子，还要记录剩余康复天数以及（若已触发）剩余死亡天数。对每个状态，尝试**不焚烧**以及每一种非空行或非空列的焚烧方案。按上文规则同步推进一天，累加当天产生的死亡数，然后递归求解，并缓存相同状态的最小未来死亡数。当状态里不再有已感染植物时，后续代价为 0，因为不会再有活细胞状态转移。由于枚举了每一种允许的当步选择并对余下状态求最优解，该方法在既定规则下一定能找到全局最小值。

若每天有 `A = m + n + 1` 种选择，且最多经历 `H` 个有效天数，不加记忆化的宽松时间上界为 `O(A^H · mn)`。这里 `H` 至多在 `mn + D` 量级：感染最多波及 `mn` 个新格子，而最后一次康复或死亡至多发生在最后一次触发后的 `D` 天。加上记忆化后，设可达状态数为 `S`，时间复杂度为 `O(S · A · mn)`，空间复杂度为 `O(S · mn)`，在一般网格上仍可能是指数级。这给出的是**精确最优解**，并不意味着大网格下的生产级规划器开销低廉。更大规模的输入需要先明确额外约束、可采纳下界（admissible lower bound）或近似目标，才能承诺更快的算法。

例如 `XX`、`D = 2`、`K = 1`：如果什么都不做，两株植物都会触发死亡，总死亡数为 2。如果在第 0 天烧掉任意一列单格，被烧的一株立即死亡，另一株失去已感染邻居，之后顺利康复。最小死亡数为 1。如果阈值判定发生在第一次允许焚烧**之前**，这个例子的答案就会不同，因此事件先后本身就是题目定义的一部分。

## Java 实现

把完整程序保存为 `PlantInfection.java`。该类提供三个方法，分别对应第 1 到第 3 部分、第 4 部分和第 5 部分。`main` 方法会实例化该类并打印预期与实际输出。轻量的数据载体类不会让核心求解方法变复杂。

```java
import java.util.*;

public class PlantInfection {
    private static final int[] DR = {-1, -1, -1, 0, 0, 1, 1, 1};
    private static final int[] DC = {-1, 0, 1, -1, 1, -1, 0, 1};
    private int height, width, recoveryDays, deathThreshold;
    private Map<String, Integer> memo;

    public static final class Result {
        public final long days;
        public final int deaths;
        Result(long days, int deaths) { this.days = days; this.deaths = deaths; }
        public String toString() { return "(" + days + " days, " + deaths + " deaths)"; }
    }

    private static final class Event {
        final long day;
        final int type, id;
        Event(long day, int type, int id) {
            this.day = day; this.type = type; this.id = id;
        }
    }

    // Parts 1 and 2 pass recoveryDays = 0; Part 3 passes D >= 1.
    public long spreadDays(String[] grid, long recoveryDays) {
        if (recoveryDays < 0) throw new IllegalArgumentException("Negative recovery time");
        if (grid.length == 0 || grid[0].isEmpty()) return 0;
        int m = grid.length, n = grid[0].length();
        int[] distance = new int[m * n];
        Arrays.fill(distance, -1);
        ArrayDeque<Integer> queue = new ArrayDeque<>();
        for (int r = 0; r < m; r++) {
            for (int c = 0; c < n; c++) {
                if (grid[r].charAt(c) == 'X') {
                    int id = r * n + c;
                    distance[id] = 0;
                    queue.add(id);
                }
            }
        }
        if (queue.isEmpty()) return 0;

        int lastInfection = 0;
        while (!queue.isEmpty()) {
            int id = queue.remove(), r = id / n, c = id % n;
            for (int d = 0; d < 8; d++) {
                int nr = r + DR[d], nc = c + DC[d];
                if (nr < 0 || nr >= m || nc < 0 || nc >= n) continue;
                int next = nr * n + nc;
                if (grid[nr].charAt(nc) != '.' || distance[next] != -1) continue;
                distance[next] = distance[id] + 1;
                lastInfection = Math.max(lastInfection, distance[next]);
                queue.add(next);
            }
        }
        return lastInfection + recoveryDays;
    }

    public Result simulateDeaths(String[] grid, long dDays, int k) {
        if (dDays < 1 || k < 0) throw new IllegalArgumentException("Invalid D or K");
        if (grid.length == 0 || grid[0].isEmpty()) return new Result(0, 0);
        int m = grid.length, n = grid[0].length(), size = m * n;
        int[] infectedDay = new int[size];
        Arrays.fill(infectedDay, -1);
        ArrayDeque<Integer> bfs = new ArrayDeque<>();
        ArrayList<Integer> infectionOrder = new ArrayList<>();
        for (int r = 0; r < m; r++) {
            for (int c = 0; c < n; c++) {
                if (grid[r].charAt(c) == 'X') {
                    int id = r * n + c;
                    infectedDay[id] = 0;
                    bfs.add(id);
                    infectionOrder.add(id);
                }
            }
        }
        if (bfs.isEmpty()) return new Result(0, 0);

        // Death cannot prevent next-day spread, so BFS still fixes first infection days.
        while (!bfs.isEmpty()) {
            int id = bfs.remove(), r = id / n, c = id % n;
            for (int direction = 0; direction < 8; direction++) {
                int nr = r + DR[direction], nc = c + DC[direction];
                if (nr < 0 || nr >= m || nc < 0 || nc >= n) continue;
                int next = nr * n + nc;
                if (grid[nr].charAt(nc) != '.' || infectedDay[next] != -1) continue;
                infectedDay[next] = infectedDay[id] + 1;
                bfs.add(next);
                infectionOrder.add(next);
            }
        }

        ArrayDeque<Event> infections = new ArrayDeque<>();
        ArrayDeque<Event> deathsDue = new ArrayDeque<>();
        ArrayDeque<Event> recoveries = new ArrayDeque<>();
        for (int id : infectionOrder) {
            infections.add(new Event(infectedDay[id], 0, id));
            recoveries.add(new Event((long) infectedDay[id] + dDays, 2, id));
        }
        List<ArrayDeque<Event>> streams = Arrays.asList(infections, deathsDue, recoveries);
        boolean[] infected = new boolean[size];
        int[] neighborCount = new int[size];
        long[] deathDay = new long[size];
        Arrays.fill(deathDay, -1);
        long lastChange = 0;
        int deaths = 0;

        while (!infections.isEmpty() || !deathsDue.isEmpty() || !recoveries.isEmpty()) {
            Event event = null;
            ArrayDeque<Event> chosen = null;
            for (ArrayDeque<Event> stream : streams) {
                if (stream.isEmpty()) continue;
                Event head = stream.peek();
                if (event == null || head.day < event.day
                        || (head.day == event.day && head.type < event.type)) {
                    event = head;
                    chosen = stream;
                }
            }
            chosen.remove();
            int id = event.id, r = id / n, c = id % n;
            if (event.type == 0) {
                infected[id] = true;
                lastChange = event.day;
                // A new X can trigger itself or an already infected neighbor.
                for (int candidate = -1; candidate < 8; candidate++) {
                    int target;
                    if (candidate == -1) target = id;
                    else {
                        int nr = r + DR[candidate], nc = c + DC[candidate];
                        if (nr < 0 || nr >= m || nc < 0 || nc >= n) continue;
                        target = nr * n + nc;
                        neighborCount[target]++;
                    }
                    if (infected[target] && deathDay[target] == -1
                            && neighborCount[target] >= k) {
                        deathDay[target] = event.day + dDays;
                        deathsDue.add(new Event(deathDay[target], 1, target));
                    }
                }
            } else if (infected[id] && (event.type == 1
                    ? deathDay[id] == event.day : deathDay[id] == -1)) {
                // A scheduled death wins over the plant's old recovery event.
                infected[id] = false;
                lastChange = event.day;
                if (event.type == 1) deaths++;
                for (int direction = 0; direction < 8; direction++) {
                    int nr = r + DR[direction], nc = c + DC[direction];
                    if (nr >= 0 && nr < m && nc >= 0 && nc < n) {
                        neighborCount[nr * n + nc]--;
                    }
                }
            }
        }
        return new Result(lastChange, deaths);
    }

    public int minDeaths(String[] grid, int dDays, int k) {
        if (dDays < 1 || k < 0) throw new IllegalArgumentException("Invalid D or K");
        if (grid.length == 0 || grid[0].isEmpty()) return 0;
        // If doing nothing causes no deaths, zero is already optimal.
        if (simulateDeaths(grid, dDays, k).deaths == 0) return 0;
        height = grid.length; width = grid[0].length();
        recoveryDays = dDays; deathThreshold = k;
        char[] state = new char[height * width];
        int[] recovery = new int[state.length], death = new int[state.length];
        for (int r = 0; r < height; r++) {
            for (int c = 0; c < width; c++) {
                int id = r * width + c;
                state[id] = grid[r].charAt(c);
                if (state[id] == 'X') recovery[id] = dDays;
            }
        }
        memo = new HashMap<>();
        return search(state, recovery, death);
    }

    private int search(char[] state, int[] recovery, int[] death) {
        boolean hasInfection = false;
        for (char cell : state) if (cell == 'X') hasInfection = true;
        if (!hasInfection) return 0;
        String key = Arrays.toString(state) + Arrays.toString(recovery) + Arrays.toString(death);
        if (memo.containsKey(key)) return memo.get(key);
        int size = state.length, best = size;

        for (int action = -1; action < height + width; action++) {
            char[] next = state.clone();
            int[] rec = recovery.clone(), die = death.clone();
            int cost = 0;
            if (action >= 0) {
                for (int id = 0; id < size; id++) {
                    boolean onLine = action < height ? id / width == action
                        : id % width == action - height;
                    if (onLine && next[id] != 'D' && next[id] != 'B') {
                        next[id] = 'B'; rec[id] = die[id] = 0; cost++;
                    }
                }
                if (cost == 0) continue;
            }
            if (cost >= best) continue;

            // The burn happens before today's threshold check and spread.
            for (int id = 0; id < size; id++) {
                if (next[id] != 'X' || die[id] != 0) continue;
                int r = id / width, c = id % width, count = 0;
                for (int direction = 0; direction < 8; direction++) {
                    int nr = r + DR[direction], nc = c + DC[direction];
                    if (nr >= 0 && nr < height && nc >= 0 && nc < width
                            && next[nr * width + nc] == 'X') count++;
                }
                if (count >= deathThreshold) die[id] = recoveryDays;
            }

            boolean[] oldInfected = new boolean[size], newlyInfected = new boolean[size];
            for (int id = 0; id < size; id++) {
                if (next[id] != 'X') continue;
                oldInfected[id] = true;
                int r = id / width, c = id % width;
                for (int direction = 0; direction < 8; direction++) {
                    int nr = r + DR[direction], nc = c + DC[direction];
                    if (nr >= 0 && nr < height && nc >= 0 && nc < width) {
                        int neighbor = nr * width + nc;
                        if (next[neighbor] == '.') newlyInfected[neighbor] = true;
                    }
                }
            }
            for (int id = 0; id < size; id++) {
                if (newlyInfected[id]) {
                    next[id] = 'X'; rec[id] = recoveryDays; die[id] = 0;
                }
            }

            // New infections can start a countdown before due recoveries.
            boolean[] justTriggered = new boolean[size];
            for (int id = 0; id < size; id++) {
                if (next[id] != 'X' || die[id] != 0) continue;
                int r = id / width, c = id % width, count = 0;
                for (int direction = 0; direction < 8; direction++) {
                    int nr = r + DR[direction], nc = c + DC[direction];
                    if (nr >= 0 && nr < height && nc >= 0 && nc < width
                            && next[nr * width + nc] == 'X') count++;
                }
                if (count >= deathThreshold) {
                    die[id] = recoveryDays;
                    justTriggered[id] = true;
                }
            }
            for (int id = 0; id < size; id++) {
                if (!oldInfected[id] || justTriggered[id]) continue;
                if (die[id] > 0) {
                    if (--die[id] == 0) { next[id] = 'D'; cost++; }
                } else if (--rec[id] == 0) {
                    next[id] = 'R';
                }
            }
            best = Math.min(best, cost + search(next, rec, die));
        }
        memo.put(key, best);
        return best;
    }

    public static void main(String[] args) {
        PlantInfection solver = new PlantInfection();
        // Part 1: a single-row chain advances one cell per day.
        System.out.println("P1 expected 3, actual " + solver.spreadDays(new String[]{"X..."}, 0));
        // Part 2: an immune column blocks the right side; the left side takes two days.
        System.out.println("P2 expected 2, actual " + solver.spreadDays(
            new String[]{"XI.", ".I.", ".I."}, 0));
        // Part 3: with D=1, spread precedes recovery on the same day.
        System.out.println("P3 expected 2, actual " + solver.spreadDays(new String[]{"X."}, 1));
        // Part 4: a later neighbor triggers the middle plants' deaths.
        System.out.println("P4 expected (4 days, 2 deaths), actual " + solver.simulateDeaths(
            new String[]{"XX.."}, 2, 2));
        // Part 4: an initially qualifying pair dies on day D.
        System.out.println("P4 expected (2 days, 2 deaths), actual " + solver.simulateDeaths(
            new String[]{"XX"}, 2, 1));
        // Part 5: burn one infected column before the first threshold check.
        System.out.println("P5 expected 1, actual " + solver.minDeaths(new String[]{"XX"}, 2, 1));
        // Part 5: no burn is best when the isolated plant will recover.
        System.out.println("P5 expected 0, actual " + solver.minDeaths(new String[]{"X"}, 2, 1));
    }
}
```

## Python 实现

Python 版本暴露相同的三个公开方法。直接用 Python 3 运行，底部的测试代码会实例化求解类、逐一调用并打印结果。

```python
from collections import deque
from functools import lru_cache


class PlantInfection:
    DIRS = tuple((dr, dc) for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                 if dr != 0 or dc != 0)

    def spread_days(self, grid, recovery_days=0):
        if recovery_days < 0:
            raise ValueError("Negative recovery time")
        if not grid or not grid[0]:
            return 0
        rows, cols = len(grid), len(grid[0])
        distance = [-1] * (rows * cols)
        queue = deque()
        for r in range(rows):
            for c in range(cols):
                if grid[r][c] == "X":
                    cell = r * cols + c
                    distance[cell] = 0
                    queue.append(cell)
        if not queue:
            return 0

        last_infection = 0
        while queue:
            cell = queue.popleft()
            r, c = divmod(cell, cols)
            for dr, dc in self.DIRS:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < rows and 0 <= nc < cols):
                    continue
                neighbor = nr * cols + nc
                if grid[nr][nc] != "." or distance[neighbor] != -1:
                    continue
                distance[neighbor] = distance[cell] + 1
                last_infection = max(last_infection, distance[neighbor])
                queue.append(neighbor)
        return last_infection + recovery_days

    def simulate_deaths(self, grid, days_to_recover, k):
        if days_to_recover < 1 or k < 0:
            raise ValueError("Invalid D or K")
        if not grid or not grid[0]:
            return (0, 0)
        rows, cols = len(grid), len(grid[0])
        size = rows * cols
        infected_day = [-1] * size
        queue = deque()
        infection_order = []
        for r in range(rows):
            for c in range(cols):
                if grid[r][c] == "X":
                    cell = r * cols + c
                    infected_day[cell] = 0
                    queue.append(cell)
                    infection_order.append(cell)
        if not queue:
            return (0, 0)

        # The first spread happens before any D >= 1 removal.
        while queue:
            cell = queue.popleft()
            r, c = divmod(cell, cols)
            for dr, dc in self.DIRS:
                nr, nc = r + dr, c + dc
                if not (0 <= nr < rows and 0 <= nc < cols):
                    continue
                neighbor = nr * cols + nc
                if grid[nr][nc] != "." or infected_day[neighbor] != -1:
                    continue
                infected_day[neighbor] = infected_day[cell] + 1
                queue.append(neighbor)
                infection_order.append(neighbor)

        infections = deque((infected_day[cell], 0, cell) for cell in infection_order)
        deaths_due = deque()
        recoveries = deque((infected_day[cell] + days_to_recover, 2, cell)
                           for cell in infection_order)
        infected = [False] * size
        neighbor_count = [0] * size
        death_day = [-1] * size
        last_change = deaths = 0

        while infections or deaths_due or recoveries:
            streams = [stream for stream in (infections, deaths_due, recoveries) if stream]
            chosen = min(streams, key=lambda stream: stream[0][:2])
            day, kind, cell = chosen.popleft()
            r, c = divmod(cell, cols)
            if kind == 0:
                infected[cell] = True
                last_change = day
                # Check this cell and every neighbor affected by the new infection.
                affected = [cell]
                for dr, dc in self.DIRS:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols:
                        neighbor = nr * cols + nc
                        neighbor_count[neighbor] += 1
                        affected.append(neighbor)
                for target in affected:
                    if infected[target] and death_day[target] == -1 \
                            and neighbor_count[target] >= k:
                        death_day[target] = day + days_to_recover
                        deaths_due.append((death_day[target], 1, target))
            elif infected[cell] and ((kind == 1 and death_day[cell] == day)
                                    or (kind == 2 and death_day[cell] == -1)):
                infected[cell] = False
                last_change = day
                if kind == 1:
                    deaths += 1
                for dr, dc in self.DIRS:
                    nr, nc = r + dr, c + dc
                    if 0 <= nr < rows and 0 <= nc < cols:
                        neighbor_count[nr * cols + nc] -= 1
        return (last_change, deaths)

    def min_deaths(self, grid, days_to_recover, k):
        if days_to_recover < 1 or k < 0:
            raise ValueError("Invalid D or K")
        if not grid or not grid[0]:
            return 0
        # Zero natural deaths is an immediate optimal answer: do not burn.
        if self.simulate_deaths(grid, days_to_recover, k)[1] == 0:
            return 0
        rows, cols = len(grid), len(grid[0])
        size = rows * cols
        start = tuple("".join(grid))
        recovery = tuple(days_to_recover if cell == "X" else 0 for cell in start)
        death = (0,) * size

        @lru_cache(None)
        def search(state, remaining_recovery, remaining_death):
            if "X" not in state:
                return 0
            best = size
            for action in range(-1, rows + cols):
                current = list(state)
                rec = list(remaining_recovery)
                die = list(remaining_death)
                cost = 0
                if action >= 0:
                    for cell in range(size):
                        on_line = (cell // cols == action if action < rows
                                   else cell % cols == action - rows)
                        if on_line and current[cell] not in ("D", "B"):
                            current[cell] = "B"
                            rec[cell] = die[cell] = 0
                            cost += 1
                    if cost == 0:
                        continue
                if cost >= best:
                    continue

                # Threshold checks happen after today's optional burn.
                for cell in range(size):
                    if current[cell] != "X" or die[cell] != 0:
                        continue
                    r, c = divmod(cell, cols)
                    count = sum(0 <= r + dr < rows and 0 <= c + dc < cols
                                and current[(r + dr) * cols + c + dc] == "X"
                                for dr, dc in self.DIRS)
                    if count >= k:
                        die[cell] = days_to_recover

                old_infected = [cell == "X" for cell in current]
                newly_infected = [False] * size
                for cell, active in enumerate(old_infected):
                    if not active:
                        continue
                    r, c = divmod(cell, cols)
                    for dr, dc in self.DIRS:
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < rows and 0 <= nc < cols:
                            neighbor = nr * cols + nc
                            if current[neighbor] == ".":
                                newly_infected[neighbor] = True
                for cell, new in enumerate(newly_infected):
                    if new:
                        current[cell] = "X"
                        rec[cell], die[cell] = days_to_recover, 0

                # New infections may trigger death before today's recoveries.
                just_triggered = [False] * size
                for cell in range(size):
                    if current[cell] != "X" or die[cell] != 0:
                        continue
                    r, c = divmod(cell, cols)
                    count = sum(0 <= r + dr < rows and 0 <= c + dc < cols
                                and current[(r + dr) * cols + c + dc] == "X"
                                for dr, dc in self.DIRS)
                    if count >= k:
                        die[cell] = days_to_recover
                        just_triggered[cell] = True
                for cell, old in enumerate(old_infected):
                    if not old or just_triggered[cell]:
                        continue
                    if die[cell] > 0:
                        die[cell] -= 1
                        if die[cell] == 0:
                            current[cell] = "D"
                            cost += 1
                    else:
                        rec[cell] -= 1
                        if rec[cell] == 0:
                            current[cell] = "R"
                best = min(best, cost + search(tuple(current), tuple(rec), tuple(die)))
            return best

        return search(start, recovery, death)


def main():
    solver = PlantInfection()
    # Part 1: one source in a row takes three days to reach the final cell.
    print("P1 expected 3, actual", solver.spread_days(["X..."]))
    # Part 2: an immune column blocks the right side, not the left-side spread.
    print("P2 expected 2, actual", solver.spread_days(["XI.", ".I.", ".I."]))
    # Part 3: D=1 still allows spread on the recovery day.
    print("P3 expected 2, actual", solver.spread_days(["X."], 1))
    # Part 4: threshold reached later; middle plants die on days 3 and 4.
    print("P4 expected (4, 2), actual", solver.simulate_deaths(["XX.."], 2, 2))
    # Part 4: both initial plants immediately meet K=1 and die on day 2.
    print("P4 expected (2, 2), actual", solver.simulate_deaths(["XX"], 2, 1))
    # Part 5: burning one of two infected plants saves the other from death.
    print("P5 expected 1, actual", solver.min_deaths(["XX"], 2, 1))
    # Part 5: an isolated plant recovers, so doing nothing costs zero.
    print("P5 expected 0, actual", solver.min_deaths(["X"], 2, 1))


if __name__ == "__main__":
    main()
```

## 复杂度与面试中需要确认的细节

设 `N = m × n`。第 1 到第 3 部分的时间与空间复杂度都是 `O(N)`，因为每个格子至多入队一次。第 4 部分中每个可达格子至多产生三条事件，且三条队列各自已经按天数有序，因此同样只需要 **`O(N)` 时间和 `O(N)` 空间**。第 5 部分会访问 `S` 个不同的每日状态；每个状态至多有 `m + n + 1` 种动作且每次转移耗费 `O(N)`，因此时间复杂度为 `O(S(m+n+1)N)`，记忆化空间为 `O(SN)`，另加递归栈开销。这一解法面向小规模网格，不应在没有前提的情况下对大输入作出高效承诺。

有三个细节会实质改变答案：焚烧本身是否计入死亡数？焚烧是每天可选还是必须执行？第一次 `K` 阈值判定发生在第一次焚烧之前还是之后？本文实现做出了明确且一致的约定。如果焚烧属于无代价清除，只需保留状态转移而不再把被烧格计入 `cost`；如果每天必须焚烧，则去掉不焚烧这一分支。如果第 5 部分独立于康复和 `K` 规则，状态空间还能小得多。面试时应该把这些替代理解说清楚，而不是默默去解另一道题。
