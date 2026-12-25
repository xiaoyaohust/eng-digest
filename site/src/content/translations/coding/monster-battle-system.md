---
title: "怪兽对战系统：回合模拟与最优攻击者选择"
description: "用 Java 与 Python 构建确定性的怪兽回合制对战系统，并在不改变规则的前提下优化重复的最优攻击者查询。"
socialTitle: "怪兽对战：回合模拟与选人优化"
socialDescription: "三阶段怪兽对战题解：单调指针、整数倍率与按防守属性预排序。"
lang: zh-CN
draft: false
---

## 题目

为两支怪兽队伍实现一个回合制对战模拟器。每只怪兽有名称、正整数生命值（HP）和正整数攻击力。A 队先攻，每次攻击后两队交替出击。攻击会扣减防守方 HP，HP 降至 0 或以下的怪兽被淘汰。返回一份事件日志，记录每次攻击、每次淘汰和最终胜者。面试官分三个阶段推进需求：

1. **基础对战：** 每队第一只存活的怪兽攻击对方第一只存活的怪兽，伤害等于攻击力。
2. **属性克制对战：** 攻击顺序不变，但伤害按属性克制表调整。火克草、被水克；水克火、被草克；草克水、被火克；电克水。克制造成双倍伤害，被克制造成半倍伤害，其余组合为正常伤害。
3. **智能选择攻击者：** 防守方仍是对方第一只存活的怪兽，但攻击方挑选能对该防守方造成最高伤害的*存活*怪兽。如果多只怪兽伤害相同，选原始队伍列表中靠前的那只。

例如，面对水属性防守方，攻击力 20 的火属性怪兽造成 `20 × 0.5 = 10` 点伤害，而攻击力 15 的电属性怪兽造成 `15 × 2 = 30` 点伤害。第 3 阶段即使火属性排在前面，也会选电属性出战。这些数字只是用来说明规则，实现必须支持任意队伍规模、名称、HP、攻击力和属性克制表，不能把 `20`、`15` 或队伍人数写死在算法里。

这道题既考模拟，也考面向对象设计。`Monster` 负责维护 HP 和伤害计算，`Team` 负责顺序管理和选人，`BattleSimulator` 负责回合推进与日志记录。下文代码通过模式参数区分三个阶段，让一份完整的 Java 程序和一份完整的 Python 程序就能演示全部三个阶段，而不必重复几乎一样的类定义。

## 从简单循环到高效选人

在第 1 阶段，为每支队伍维护一个指向首只存活怪兽的指针。在题目规则下 HP 绝不会回升，因此当前指针指向的怪兽阵亡后，指针只会单调前进。整场战斗中，指针最多移动该队怪兽总数次。第 2 阶段只改变伤害计算。可以用整数**两倍倍率**编码克制系数：`1` 表示半倍伤害，`2` 表示正常伤害，`4` 表示双倍伤害，于是 `damage = attack × twiceMultiplier // 2`，避免了浮点舍入误差。属性表作为输入传给模拟器，未配置的组合默认按正常伤害处理。

第 3 阶段最直接的做法是每回合扫描所有存活的攻击者。这种写法简单，队伍较小时很合适；但如果回合很多，就会对着同一个防守方属性反复做相同的比较。攻击者的攻击力和属性从不变化，因此它对*每一种防守属性*的伤害在整场战斗中都是固定不变的。

因此可以为每支队伍按**每种防守属性**预先排好一份候选顺序，排序键为 `(伤害降序, 原始下标升序)`。战斗期间，为每份顺序维护一个游标：如果游标当前指向的怪兽已经阵亡就向前推进，否则它就是当前最优攻击者。阵亡的怪兽不会复活，所以每个游标最多把候选列表扫一遍。对于题目给出的固定攻击力规则，完全不需要堆，也不必每回合全队重扫。

```text
For a Water defender, Team A's precomputed order might be:
  ElectricEel: 30 damage, index 1
  GrassGolem:  24 damage, index 2
  FireDragon:  10 damage, index 0

If ElectricEel dies, advance the Water cursor to GrassGolem.
The Fire, Grass, and Electric defender cursors are independent.
```

排序依据是**计算后的实际伤害**，而不是原始攻击力。平局按原始列表下标决定，而不是按怪兽名称。无论哪个阶段，防守方始终是对方第一只存活的怪兽，智能选人只改变攻击方。

还有两个边界契约需要说清楚。空队伍在开战前即判负；两队都为空则为平局。此外，整数截断会让攻击力为 1 的怪兽在被克制时打出 **0** 点伤害。题目给出的四属性表不存在互相被克制的组合，因此对阵双方不会同时打出 0 伤害。但通用模拟器允许传入其他属性表；如果扩展后的克制表让双方连续两回合都造成 0 伤害，当前防守方和 HP 永远不会变化，模拟器会在两回合零伤害后判定僵局结束。这忠实保留了原有伤害公式，而不是偷偷发明一条“最低造成 1 点伤害”的新规则。

## Java 实现

保存为 `Main.java`，使用 Java 17 或更高版本运行。`main` 中的 `FIRE`、`WATER` 等名称只是示例数据，模拟器本身接受任意字符串属性名和任意克制表。`BASIC`、`ELEMENTAL`、`SMART` 三种模式分别对应面试的三个阶段。

```java
import java.util.*;

enum Mode { BASIC, ELEMENTAL, SMART }

class Monster {
    final String name;
    final String type;
    final int attack;
    long hp;

    Monster(String name, long hp, int attack, String type) {
        if (name == null || name.isBlank() || type == null || type.isBlank()
                || hp <= 0 || attack <= 0) {
            throw new IllegalArgumentException("Invalid monster");
        }
        this.name = name;
        this.hp = hp;
        this.attack = attack;
        this.type = type;
    }

    boolean alive() { return hp > 0; }

    long damageTo(String defenderType, Map<String, Map<String, Integer>> chart) {
        int factor = chart.getOrDefault(type, Map.of()).getOrDefault(defenderType, 2);
        return (long) attack * factor / 2;
    }

    void takeDamage(long damage) { hp = Math.max(0, hp - damage); }
}

class Team {
    final String name;
    final List<Monster> monsters;
    private int front = 0;
    private final Map<String, List<Integer>> ranks = new HashMap<>();
    private final Map<String, Integer> cursors = new HashMap<>();

    Team(String name, List<Monster> monsters) {
        if (name == null || name.isBlank() || monsters == null
                || monsters.stream().anyMatch(Objects::isNull)) {
            throw new IllegalArgumentException("Invalid team");
        }
        this.name = name;
        this.monsters = List.copyOf(monsters);
    }

    Monster firstAlive() {
        while (front < monsters.size() && !monsters.get(front).alive()) front++;
        return front == monsters.size() ? null : monsters.get(front);
    }

    void prepareRanks(Set<String> defenderTypes, Map<String, Map<String, Integer>> chart) {
        ranks.clear();
        cursors.clear();
        for (String defenderType : defenderTypes) {
            List<Integer> order = new ArrayList<>();
            for (int i = 0; i < monsters.size(); i++) order.add(i);
            order.sort((left, right) -> {
                long a = monsters.get(left).damageTo(defenderType, chart);
                long b = monsters.get(right).damageTo(defenderType, chart);
                int byDamage = Long.compare(b, a);
                return byDamage != 0 ? byDamage : Integer.compare(left, right);
            });
            ranks.put(defenderType, order);
            cursors.put(defenderType, 0);
        }
    }

    Monster bestAgainst(String defenderType) {
        List<Integer> order = ranks.get(defenderType);
        int cursor = cursors.get(defenderType);
        while (cursor < order.size() && !monsters.get(order.get(cursor)).alive()) cursor++;
        cursors.put(defenderType, cursor);
        return cursor == order.size() ? null : monsters.get(order.get(cursor));
    }
}

class BattleSimulator {
    private final Map<String, Map<String, Integer>> chart;

    BattleSimulator(Map<String, Map<String, Integer>> chart) {
        this.chart = Objects.requireNonNull(chart);
    }

    List<String> battle(Team teamA, Team teamB, Mode mode) {
        Objects.requireNonNull(mode);
        List<String> log = new ArrayList<>();
        log.add("Battle begins: " + teamA.name + " vs " + teamB.name);

        // Rankings are needed only for the smart-attacker stage.
        if (mode == Mode.SMART) {
            Set<String> types = new HashSet<>();
            for (Monster monster : teamA.monsters) types.add(monster.type);
            for (Monster monster : teamB.monsters) types.add(monster.type);
            teamA.prepareRanks(types, chart);
            teamB.prepareRanks(types, chart);
        }

        Team attacking = teamA;
        Team defending = teamB;
        int zeroDamageTurns = 0;
        while (teamA.firstAlive() != null && teamB.firstAlive() != null) {
            Monster defender = defending.firstAlive();
            Monster attacker = mode == Mode.SMART
                    ? attacking.bestAgainst(defender.type) : attacking.firstAlive();
            long damage = mode == Mode.BASIC ? attacker.attack : attacker.damageTo(defender.type, chart);
            defender.takeDamage(damage);

            // One line records both the attack and an elimination, if any.
            String effect = mode == Mode.BASIC ? ""
                    : damage > attacker.attack ? " (Super effective!)"
                    : damage < attacker.attack ? " (Not very effective...)" : "";
            String result = defender.alive()
                    ? defender.name + " has " + defender.hp + " HP remaining."
                    : defender.name + " is eliminated!";
            log.add(attacker.name + " attacks " + defender.name + " for "
                    + damage + " damage" + effect + ". " + result);

            // Two zero-damage turns leave both current defenders unchanged.
            zeroDamageTurns = damage == 0 ? zeroDamageTurns + 1 : 0;
            if (zeroDamageTurns == 2) break;
            Team previous = attacking;
            attacking = defending;
            defending = previous;
        }

        if (zeroDamageTurns == 2) log.add("Battle ends: stalemate (no damage).");
        else if (teamA.firstAlive() == null && teamB.firstAlive() == null)
            log.add("Battle ends: draw (both teams are empty).");
        else if (teamB.firstAlive() == null) log.add("Battle ends: " + teamA.name + " wins!");
        else log.add("Battle ends: " + teamB.name + " wins!");
        return log;
    }
}

public class Main {
    public static void main(String[] args) {
        Map<String, Map<String, Integer>> chart = Map.of(
                "FIRE", Map.of("GRASS", 4, "WATER", 1),
                "WATER", Map.of("FIRE", 4, "GRASS", 1),
                "GRASS", Map.of("WATER", 4, "FIRE", 1),
                "ELECTRIC", Map.of("WATER", 4));
        BattleSimulator simulator = new BattleSimulator(chart);

        // Test 1: Basic rules use the first living attacker; the sample begins with Dragon.
        Team heroes = new Team("Heroes", List.of(
                new Monster("Dragon", 100, 25, "FIRE"),
                new Monster("Griffin", 80, 20, "GRASS")));
        Team monsters = new Team("Monsters", List.of(
                new Monster("Goblin", 30, 10, "GRASS"),
                new Monster("Orc", 50, 15, "WATER"),
                new Monster("Troll", 70, 12, "ELECTRIC")));
        List<String> basic = simulator.battle(heroes, monsters, Mode.BASIC);
        System.out.println("Test 1: " + basic.get(1));
        System.out.println("Test 1 result: " + basic.get(basic.size() - 1));

        // Test 2: Fire loses half damage against Water; Water doubles against Fire.
        Team fire = new Team("Fire", List.of(new Monster("FireDragon", 100, 20, "FIRE")));
        Team water = new Team("Water", List.of(new Monster("WaterSerpent", 80, 15, "WATER")));
        List<String> elemental = simulator.battle(fire, water, Mode.ELEMENTAL);
        System.out.println("Test 2: " + elemental.get(1));
        System.out.println("Test 2: " + elemental.get(2));

        // Test 3: ElectricEel beats FireDragon as the attacker against Water.
        Team elements = new Team("Elements", List.of(
                new Monster("FireDragon", 100, 20, "FIRE"),
                new Monster("ElectricEel", 60, 15, "ELECTRIC")));
        Team aquatics = new Team("Aquatics", List.of(
                new Monster("WaterSerpent", 30, 10, "WATER")));
        List<String> smart = simulator.battle(elements, aquatics, Mode.SMART);
        System.out.println("Test 3: " + smart.get(1));

        // Test 4: After Water falls, FireDragon becomes best against Grass.
        Team changing = new Team("Changing", List.of(
                new Monster("FireDragon", 100, 20, "FIRE"),
                new Monster("ElectricEel", 100, 15, "ELECTRIC")));
        Team mixed = new Team("Mixed", List.of(
                new Monster("WaterMonster", 30, 5, "WATER"),
                new Monster("GrassMonster", 40, 5, "GRASS")));
        List<String> switched = simulator.battle(changing, mixed, Mode.SMART);
        System.out.println("Test 4 first: " + switched.get(1));
        System.out.println("Test 4 later: " + switched.get(3));

        // Test 5: Equal damage chooses the earlier attacker in the team list.
        Team tied = new Team("Tied", List.of(
                new Monster("First", 20, 20, "FIRE"),
                new Monster("Second", 20, 20, "WATER")));
        Team target = new Team("Target", List.of(new Monster("Dummy", 20, 5, "ELECTRIC")));
        List<String> tie = simulator.battle(tied, target, Mode.SMART);
        System.out.println("Test 5: " + tie.get(1));

        // Test 6: An extended chart can make both one-point attacks round to zero.
        BattleSimulator symmetricWeak = new BattleSimulator(Map.of(
                "LIGHT", Map.of("DARK", 1), "DARK", Map.of("LIGHT", 1)));
        Team tinyLight = new Team("TinyLight", List.of(new Monster("Spark", 5, 1, "LIGHT")));
        Team tinyDark = new Team("TinyDark", List.of(new Monster("Shade", 5, 1, "DARK")));
        List<String> stalemate = symmetricWeak.battle(tinyLight, tinyDark, Mode.ELEMENTAL);
        System.out.println("Test 6: " + stalemate.get(stalemate.size() - 1));

        // Test 7: An empty Team B loses before any attacks occur.
        Team lone = new Team("Lone", List.of(new Monster("Solo", 10, 3, "FIRE")));
        Team empty = new Team("Empty", List.of());
        List<String> noOpponent = simulator.battle(lone, empty, Mode.BASIC);
        System.out.println("Test 7: " + noOpponent.get(noOpponent.size() - 1));
    }
}
```

Test 1 的第一条战斗记录是 `Dragon attacks Goblin for 25 damage. Goblin has 5 HP remaining.`。Test 2 先由火属性对水属性造成 10 点伤害，再由水属性对火属性造成 30 点伤害。Test 3 第一条记录是 `ElectricEel attacks WaterSerpent for 30 damage (Super effective!). WaterSerpent is eliminated!`。Test 4 先派电属性对付水属性，随后切换为火属性对付草属性。Test 5 选择的是 `First` 而非 `Second`。Test 6 会以僵局结束，而不是死循环；Test 7 根本不会发起攻击。每场战斗都传入新建的怪兽对象，因为对战会直接修改它们的 HP。

## Python 实现

Python 版本采用相同的契约和排序思路，在 Python 3.10 或更高版本上运行。数据类把怪兽与队伍状态表达得清晰明确，回合循环集中在 `battle` 方法里，没有零碎的辅助函数堆砌。

```python
from dataclasses import dataclass, field


@dataclass
class Monster:
    name: str
    hp: int
    attack: int
    type: str

    def __post_init__(self) -> None:
        if not self.name or not self.type or self.hp <= 0 or self.attack <= 0:
            raise ValueError("Invalid monster")

    def damage_to(self, defender_type: str, chart: dict[str, dict[str, int]]) -> int:
        factor = chart.get(self.type, {}).get(defender_type, 2)
        return self.attack * factor // 2


@dataclass
class Team:
    name: str
    monsters: list[Monster]
    front: int = 0
    ranks: dict[str, list[int]] = field(default_factory=dict)
    cursors: dict[str, int] = field(default_factory=dict)

    def first_alive(self) -> Monster | None:
        while self.front < len(self.monsters) and self.monsters[self.front].hp <= 0:
            self.front += 1
        return self.monsters[self.front] if self.front < len(self.monsters) else None

    def prepare_ranks(self, defender_types: set[str], chart: dict[str, dict[str, int]]) -> None:
        # Damage is fixed for each attacker and defender type; tie by list position.
        self.ranks = {
            defender_type: sorted(
                range(len(self.monsters)),
                key=lambda index: (-self.monsters[index].damage_to(defender_type, chart), index),
            )
            for defender_type in defender_types
        }
        self.cursors = {defender_type: 0 for defender_type in defender_types}

    def best_against(self, defender_type: str) -> Monster | None:
        order = self.ranks[defender_type]
        cursor = self.cursors[defender_type]
        while cursor < len(order) and self.monsters[order[cursor]].hp <= 0:
            cursor += 1
        self.cursors[defender_type] = cursor
        return self.monsters[order[cursor]] if cursor < len(order) else None


class BattleSimulator:
    def __init__(self, chart: dict[str, dict[str, int]]) -> None:
        self.chart = chart

    def battle(self, team_a: Team, team_b: Team, mode: str) -> list[str]:
        if mode not in {"BASIC", "ELEMENTAL", "SMART"}:
            raise ValueError("Unknown battle mode")
        log = [f"Battle begins: {team_a.name} vs {team_b.name}"]

        # Build rankings only for the smart-attacker stage.
        if mode == "SMART":
            types = {monster.type for team in (team_a, team_b) for monster in team.monsters}
            team_a.prepare_ranks(types, self.chart)
            team_b.prepare_ranks(types, self.chart)

        attacking, defending = team_a, team_b
        zero_damage_turns = 0
        while team_a.first_alive() and team_b.first_alive():
            defender = defending.first_alive()
            attacker = (attacking.best_against(defender.type) if mode == "SMART"
                        else attacking.first_alive())
            damage = attacker.attack if mode == "BASIC" else attacker.damage_to(defender.type, self.chart)
            defender.hp = max(0, defender.hp - damage)

            # One line records both the attack and an elimination, if any.
            effect = ("" if mode == "BASIC" else
                      " (Super effective!)" if damage > attacker.attack else
                      " (Not very effective...)" if damage < attacker.attack else "")
            result = (f"{defender.name} has {defender.hp} HP remaining." if defender.hp > 0
                      else f"{defender.name} is eliminated!")
            log.append(f"{attacker.name} attacks {defender.name} for {damage} damage{effect}. {result}")

            # Both sides dealing zero leaves the same defender pair forever.
            zero_damage_turns = zero_damage_turns + 1 if damage == 0 else 0
            if zero_damage_turns == 2:
                break
            attacking, defending = defending, attacking

        if zero_damage_turns == 2:
            log.append("Battle ends: stalemate (no damage).")
        elif team_a.first_alive() is None and team_b.first_alive() is None:
            log.append("Battle ends: draw (both teams are empty).")
        elif team_b.first_alive() is None:
            log.append(f"Battle ends: {team_a.name} wins!")
        else:
            log.append(f"Battle ends: {team_b.name} wins!")
        return log


def main() -> None:
    chart = {
        "FIRE": {"GRASS": 4, "WATER": 1},
        "WATER": {"FIRE": 4, "GRASS": 1},
        "GRASS": {"WATER": 4, "FIRE": 1},
        "ELECTRIC": {"WATER": 4},
    }
    simulator = BattleSimulator(chart)

    # Test 1: Basic rules use the first living attacker from the stated example.
    heroes = Team("Heroes", [Monster("Dragon", 100, 25, "FIRE"), Monster("Griffin", 80, 20, "GRASS")])
    monsters = Team("Monsters", [Monster("Goblin", 30, 10, "GRASS"),
                                 Monster("Orc", 50, 15, "WATER"), Monster("Troll", 70, 12, "ELECTRIC")])
    basic = simulator.battle(heroes, monsters, "BASIC")
    print("Test 1:", basic[1])
    print("Test 1 result:", basic[-1])

    # Test 2: Fire's weak hit deals 10; Water's strong reply deals 30.
    fire = Team("Fire", [Monster("FireDragon", 100, 20, "FIRE")])
    water = Team("Water", [Monster("WaterSerpent", 80, 15, "WATER")])
    elemental = simulator.battle(fire, water, "ELEMENTAL")
    print("Test 2:", elemental[1])
    print("Test 2:", elemental[2])

    # Test 3: ElectricEel deals more damage than the earlier FireDragon against Water.
    elements = Team("Elements", [Monster("FireDragon", 100, 20, "FIRE"),
                                 Monster("ElectricEel", 60, 15, "ELECTRIC")])
    aquatics = Team("Aquatics", [Monster("WaterSerpent", 30, 10, "WATER")])
    smart = simulator.battle(elements, aquatics, "SMART")
    print("Test 3:", smart[1])

    # Test 4: The best attacker switches from Electric to Fire after Water falls.
    changing = Team("Changing", [Monster("FireDragon", 100, 20, "FIRE"),
                                  Monster("ElectricEel", 100, 15, "ELECTRIC")])
    mixed = Team("Mixed", [Monster("WaterMonster", 30, 5, "WATER"),
                           Monster("GrassMonster", 40, 5, "GRASS")])
    switched = simulator.battle(changing, mixed, "SMART")
    print("Test 4 first:", switched[1])
    print("Test 4 later:", switched[3])

    # Test 5: Equal damage is resolved by the original list order.
    tied = Team("Tied", [Monster("First", 20, 20, "FIRE"), Monster("Second", 20, 20, "WATER")])
    target = Team("Target", [Monster("Dummy", 20, 5, "ELECTRIC")])
    tie = simulator.battle(tied, target, "SMART")
    print("Test 5:", tie[1])

    # Test 6: An extended chart makes both one-point attacks round to zero.
    symmetric_weak = BattleSimulator({"LIGHT": {"DARK": 1}, "DARK": {"LIGHT": 1}})
    tiny_light = Team("TinyLight", [Monster("Spark", 5, 1, "LIGHT")])
    tiny_dark = Team("TinyDark", [Monster("Shade", 5, 1, "DARK")])
    stalemate = symmetric_weak.battle(tiny_light, tiny_dark, "ELEMENTAL")
    print("Test 6:", stalemate[-1])

    # Test 7: An empty Team B loses before the first attack.
    lone = Team("Lone", [Monster("Solo", 10, 3, "FIRE")])
    empty = Team("Empty", [])
    no_opponent = simulator.battle(lone, empty, "BASIC")
    print("Test 7:", no_opponent[-1])


if __name__ == "__main__":
    main()
```

## 正确性与复杂度分析

在基础对战和属性克制对战中，`firstAlive` 恰好就是规则指定的攻击者和防守者。指针只跳过 HP 为 0 的怪兽，由于 HP 永不增加，被跳过的怪兽不可能重新存活。战斗在每次攻击后交换攻守双方，并在下一次攻击前检查是否有一方全灭。

在智能选人阶段，防守方依然是 `firstAlive`。每只攻击者对该防守属性的伤害固定不变，因此预先排好的顺序准确反映了所有潜在攻击者的优劣。跳过已阵亡的候选者绝不会漏掉更优的*存活*攻击者：游标之前全已阵亡，游标之后伤害都不更高（或在平局规则下靠后）。游标永不回退，排序完成后的选人操作均摊为常数时间。

设 `N` 为两队怪兽总数，`K` 为两队中出现过的不同防守属性数，`R` 为记录的攻击次数，`L` 为返回日志的总字符数。第 1 和第 2 阶段的总模拟时间是 **`O(N + R + L)`**：指针最多推进 `N` 次，每回合除构造日志字符串外都是常数操作。算上队伍列表和返回日志，额外状态为 **`O(N + L)`**；如果不计输入对象，模拟过程本身只多占 `O(L)`。

第 3 阶段为每支队伍和每种防守属性排序，最坏耗时 **`O(KN log N + R + L)`**。每个排序游标在*整场战斗*中最多跳过 `N` 个条目，累计至多 `KN` 次额外推进，已经被排序开销覆盖。预排序表占用 **`O(KN)`** 空间，事件日志占用 `O(L)`，总额外空间为 **`O(KN + L)`**。在题目给定的四种属性下，`K` 是很小的常数；预处理完成后，每次攻击选人都是均摊 `O(1)`。因为题目要求记录每次攻击，任何正确实现都绕不开 `Ω(R)` 条日志。如果只是一场规模很小的一次性对战，更简单的 `O(RN)` 线性扫描在工程上可能反而更划算。

## 如果面试官再加入上千个技能怎么办？

题面附带资料还提到一个*可能的后续变体*：每只怪兽拥有大量带属性的技能，战斗会被反复重放，而且回合数可能多到无法逐条写日志。那是另一份需求契约，不属于上述三个阶段。在那套额外规则下，每种技能属性只需保留威力最高的一个技能，按防守属性缓存最优技能，并在多场战斗间共享不可变的怪兽定义，避免每次深拷贝所有技能。如果输出只要求胜者或压缩摘要，伤害固定的单挑有时可以一次跳过 `ceil(remainingHP / damage)` 次攻击；**但只要还要求返回每次攻击的完整日志，就不能跳过单个回合**。可见输出契约和数据结构同样关键。
