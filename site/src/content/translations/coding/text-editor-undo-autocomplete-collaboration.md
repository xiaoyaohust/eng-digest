---
title: "设计文本编辑器：撤销、自动补全与协同编辑"
description: "从可变文本缓冲区出发，逐步实现可逆编辑、实时前缀索引以及最终一致的协同编辑。"
socialTitle: "文本编辑器：撤销、补全与协同"
socialDescription: "一步步构建撤销重做、实时前缀自动补全与协同编辑方案。"
lang: zh-CN
draft: false
---

## 题目

分四个阶段设计一个文本编辑器：

1. 支持 `insert(position, text)`、`delete(start, end)` 和 `get_text()`。
2. 增加 `undo()` 和 `redo()`。撤销之后执行新的编辑会清空重做分支。历史记录必须高效，不能在每次编辑后复制整篇文档。
3. 增加 `suggest(prefix, k)`：返回最多 `k` 个以 `prefix` 开头的小写单词，按出现频次排序。插入、删除、撤销和重做都必须同步更新补全结果。
4. 说明多用户如何并发编辑、乱序接收操作、解决冲突，并最终看到一致的文本。

本文采用从 0 开始的下标和左闭右开删除区间：`delete(start, end)` 删除 `[start, end)`。`get_text()` 和 `suggest()` 都是查询操作，只有编辑操作才会进入撤销历史。空编辑不做任何修改，非法偏移量抛出异常。

**“频次”需要精确定义。**“插入次数”既可以指历史插入事件数，也可以指另一种含义，而“删除会改变频次”这条要求指向了后者：这里指的是**当前文档中实际存在的完整单词出现次数**。单词定义为连续极长的 `[a-z]` 字符序列，其他字符都是分隔符。因此，在 `cat` 后插入 `s` 会把索引从 `cat: 1` 变为 `cats: 1`。如果面试官确实要统计累计插入事件数，就应该直接记录插入事件，且删除时不扣减计数。下文统一采用当前文档实时词频这一口径。

## 面试解题思路

对于常规面试规模的文本缓冲区，Java 用 `StringBuilder`，Python 用字符列表即可。在中间位置编辑会移动字符，时间复杂度是 O(n)，但代码足够紧凑，便于把撤销和索引写对。如果需求明确提到超大文档以及频繁的任意位置编辑，再把底层缓冲区换成平衡 Rope 或 Piece Tree。那属于另一种工程权衡，在题目没有给出相应规模前，没必要手写一棵平衡树。

核心抽象是**替换编辑（replacement edit）**：

```text
Edit(position, before, after)

insert(p, "abc")  = Edit(p, "", "abc")
delete(p, p + 3)  = Edit(p, "abc", "")
undo(Edit(p, a, b)) applies Edit(p, b, a)
```

历史栈里保存的是编辑记录，而不是文档快照。普通编辑压入撤销栈并清空重做栈。执行撤销时，应用逆操作并把原编辑移入重做栈；执行重做时，重新应用该编辑并放回撤销栈。内部的应用函数**不会**改动两个栈，避免撤销操作意外产生一条新的用户编辑。

自动补全用一棵前缀树（trie），只在每个完整单词节点记录频次。查询时先花 O(|prefix|) 走到前缀节点，再遍历该子树，并用堆维护最优的 `k` 个词。排序规则是频次降序，频次相同时按字典序升序，以保证结果确定。在每个前缀树节点缓存一份 top-k 列表可以加速读多写少的场景，但每次编辑都要更新大量缓存列表；在读写比例未明确时，基础前缀树是更稳妥的起点。

### 必须防住的边界缺陷

只统计被插入或被删除子串里的单词是**不够**的。删掉 `hello world` 中间的空格会拼出 `helloworld`；在 `cat` 末尾插入 `s` 会变成 `cats`。每次编辑前，需要把受影响区间的两端向外扩展到相邻的小写字母边界。先从前缀树移除旧局部窗口内的所有完整单词，再修改缓冲区，最后把新局部窗口内的所有完整单词加入前缀树。文档其余部分的单词边界不会变化，因此不需要全篇重建索引。

## Java 实现

实现只用一个类，`Edit` 和 `TrieNode` 是轻量的数据结构。普通编辑、撤销和重做共用同一个 `apply` 方法。保存为 `TextEditor.java`，执行 `javac TextEditor.java && java TextEditor` 运行。

```java
import java.util.*;
import java.util.regex.*;

public class TextEditor {
    private final StringBuilder text = new StringBuilder();
    private final Deque<Edit> undo = new ArrayDeque<>();
    private final Deque<Edit> redo = new ArrayDeque<>();
    private final TrieNode root = new TrieNode();
    private static final Pattern WORD = Pattern.compile("[a-z]+");

    private static class Edit {
        final int position;
        final String before, after;
        Edit(int position, String before, String after) {
            this.position = position;
            this.before = before;
            this.after = after;
        }
    }

    private static class TrieNode {
        final Map<Character, TrieNode> children = new HashMap<>();
        int frequency;
        String word;
    }

    private static class Candidate {
        final String word;
        final int frequency;
        Candidate(String word, int frequency) {
            this.word = word;
            this.frequency = frequency;
        }
    }

    public void insert(int position, String value) {
        Objects.requireNonNull(value);
        if (position < 0 || position > text.length()) throw new IllegalArgumentException("Invalid position");
        if (value.isEmpty()) return;
        Edit edit = new Edit(position, "", value);
        apply(edit);
        undo.push(edit);
        redo.clear();
    }

    public void delete(int start, int end) {
        if (start < 0 || end < start || end > text.length()) throw new IllegalArgumentException("Invalid range");
        if (start == end) return;
        Edit edit = new Edit(start, text.substring(start, end), "");
        apply(edit);
        undo.push(edit);
        redo.clear();
    }

    public boolean undo() {
        if (undo.isEmpty()) return false;
        Edit edit = undo.pop();
        apply(new Edit(edit.position, edit.after, edit.before));
        redo.push(edit);
        return true;
    }

    public boolean redo() {
        if (redo.isEmpty()) return false;
        Edit edit = redo.pop();
        apply(edit);
        undo.push(edit);
        return true;
    }

    public String getText() {
        return text.toString();
    }

    public List<String> suggest(String prefix, int k) {
        Objects.requireNonNull(prefix);
        if (k <= 0) return List.of();
        for (int i = 0; i < prefix.length(); i++) {
            char c = prefix.charAt(i);
            if (c < 'a' || c > 'z') throw new IllegalArgumentException("Prefix must be lowercase a-z");
        }

        TrieNode node = root;
        for (char c : prefix.toCharArray()) {
            node = node.children.get(c);
            if (node == null) return List.of();
        }

        // The worst candidate is removed first: low frequency, then later alphabetically.
        PriorityQueue<Candidate> best = new PriorityQueue<>((a, b) -> {
            int byFrequency = Integer.compare(a.frequency, b.frequency);
            return byFrequency != 0 ? byFrequency : b.word.compareTo(a.word);
        });
        Deque<TrieNode> pending = new ArrayDeque<>();
        pending.push(node);
        while (!pending.isEmpty()) {
            TrieNode current = pending.pop();
            if (current.frequency > 0) {
                best.add(new Candidate(current.word, current.frequency));
                if (best.size() > k) best.poll();
            }
            for (TrieNode child : current.children.values()) {
                pending.push(child);
            }
        }
        List<Candidate> ranked = new ArrayList<>(best);
        ranked.sort((a, b) -> {
            int byFrequency = Integer.compare(b.frequency, a.frequency);
            return byFrequency != 0 ? byFrequency : a.word.compareTo(b.word);
        });
        List<String> result = new ArrayList<>();
        for (Candidate candidate : ranked) result.add(candidate.word);
        return result;
    }

    private void apply(Edit edit) {
        int end = edit.position + edit.before.length();
        int left = edit.position;
        int right = end;
        while (left > 0 && isLetter(text.charAt(left - 1))) left--;
        while (right < text.length() && isLetter(text.charAt(right))) right++;

        // Remove complete old words, edit the buffer, then add complete new words.
        adjust(text.substring(left, right), -1);
        text.replace(edit.position, end, edit.after);
        int newRight = right + edit.after.length() - edit.before.length();
        adjust(text.substring(left, newRight), 1);
    }

    private void adjust(String fragment, int delta) {
        Matcher matcher = WORD.matcher(fragment);
        while (matcher.find()) {
            String word = matcher.group();
            TrieNode node = root;
            List<TrieNode> path = new ArrayList<>();
            path.add(root);
            for (char c : word.toCharArray()) {
                if (delta > 0) node.children.putIfAbsent(c, new TrieNode());
                node = node.children.get(c);
                path.add(node);
            }
            node.frequency += delta;
            node.word = node.frequency > 0 ? word : null;

            // Prune a word that no longer occurs, without removing shared prefixes.
            if (delta < 0) {
                for (int i = word.length(); i > 0; i--) {
                    TrieNode child = path.get(i);
                    if (child.frequency != 0 || !child.children.isEmpty()) break;
                    path.get(i - 1).children.remove(word.charAt(i - 1));
                }
            }
        }
    }

    private static boolean isLetter(char c) {
        return c >= 'a' && c <= 'z';
    }

    public static void main(String[] args) {
        TextEditor editor = new TextEditor();

        // Test 1: Middle insertion and half-open deletion: heXXllo -> hllo.
        editor.insert(0, "hello");
        editor.insert(2, "XX");
        editor.delete(1, 4);
        System.out.println(editor.getText()); // hllo

        // Test 2: Undo, redo, and a new edit that clears the redo branch.
        editor.undo();
        System.out.println(editor.getText()); // heXXllo
        editor.redo();
        editor.undo();
        editor.insert(editor.getText().length(), "!");
        System.out.println(editor.redo()); // false

        // Test 3: Deleting a separator merges words; undo restores both words.
        TextEditor words = new TextEditor();
        words.insert(0, "hello world");
        words.delete(5, 6);
        System.out.println(words.suggest("hello", 5)); // [helloworld]
        words.undo();
        System.out.println(words.suggest("hello", 5)); // [hello]

        // Test 4: Frequency ranking and alphabetical tie-breaking.
        TextEditor ranking = new TextEditor();
        ranking.insert(0, "app apple apple apply");
        System.out.println(ranking.suggest("app", 2)); // [apple, app]
        ranking.delete(10, 16);
        System.out.println(ranking.suggest("app", 2)); // [app, apple]

        // Test 5: Inserting one letter changes a complete word.
        TextEditor boundary = new TextEditor();
        boundary.insert(0, "cat");
        boundary.insert(boundary.getText().length(), "s");
        System.out.println(boundary.suggest("cat", 5)); // [cats]
    }
}
```

## Python 实现

算法完全一致。保存为 `text_editor.py`，执行 `python3 text_editor.py` 运行。

```python
import heapq
import re


class TrieNode:
    def __init__(self):
        self.children = {}
        self.frequency = 0
        self.word = None


class TextEditor:
    def __init__(self):
        self.text = []
        self.undo_stack = []
        self.redo_stack = []
        self.root = TrieNode()

    def insert(self, position, value):
        if not isinstance(value, str) or not 0 <= position <= len(self.text):
            raise ValueError("Invalid insert")
        if not value:
            return
        edit = (position, "", value)
        self._apply(edit)
        self.undo_stack.append(edit)
        self.redo_stack.clear()

    def delete(self, start, end):
        if not 0 <= start <= end <= len(self.text):
            raise ValueError("Invalid range")
        if start == end:
            return
        edit = (start, "".join(self.text[start:end]), "")
        self._apply(edit)
        self.undo_stack.append(edit)
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return False
        position, before, after = self.undo_stack.pop()
        self._apply((position, after, before))
        self.redo_stack.append((position, before, after))
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        edit = self.redo_stack.pop()
        self._apply(edit)
        self.undo_stack.append(edit)
        return True

    def get_text(self):
        return "".join(self.text)

    def suggest(self, prefix, k):
        if not isinstance(prefix, str) or re.fullmatch(r"[a-z]*", prefix) is None:
            raise ValueError("Prefix must be lowercase a-z")
        if k <= 0:
            return []

        node = self.root
        for char in prefix:
            node = node.children.get(char)
            if node is None:
                return []

        def matches():
            pending = [node]
            while pending:
                current = pending.pop()
                if current.frequency:
                    yield current.word, current.frequency
                pending.extend(current.children.values())

        best = heapq.nsmallest(k, matches(), key=lambda item: (-item[1], item[0]))
        return [word for word, _ in best]

    def _apply(self, edit):
        position, before, after = edit
        end = position + len(before)
        left, right = position, end
        while left > 0 and "a" <= self.text[left - 1] <= "z":
            left -= 1
        while right < len(self.text) and "a" <= self.text[right] <= "z":
            right += 1

        # Remove complete old words, edit the buffer, then add complete new words.
        self._adjust("".join(self.text[left:right]), -1)
        self.text[position:end] = list(after)
        new_right = right + len(after) - len(before)
        self._adjust("".join(self.text[left:new_right]), 1)

    def _adjust(self, fragment, delta):
        for word in re.findall(r"[a-z]+", fragment):
            node = self.root
            path = [node]
            for char in word:
                if delta > 0:
                    node.children.setdefault(char, TrieNode())
                node = node.children[char]
                path.append(node)
            node.frequency += delta
            node.word = word if node.frequency > 0 else None

            # Prune a word that no longer occurs, without removing shared prefixes.
            if delta < 0:
                for i in range(len(word), 0, -1):
                    child = path[i]
                    if child.frequency or child.children:
                        break
                    del path[i - 1].children[word[i - 1]]


if __name__ == "__main__":
    editor = TextEditor()

    # Test 1: Middle insertion and half-open deletion: heXXllo -> hllo.
    editor.insert(0, "hello")
    editor.insert(2, "XX")
    editor.delete(1, 4)
    print(editor.get_text())  # hllo

    # Test 2: Undo, redo, and a new edit that clears the redo branch.
    editor.undo()
    print(editor.get_text())  # heXXllo
    editor.redo()
    editor.undo()
    editor.insert(len(editor.get_text()), "!")
    print(editor.redo())  # False

    # Test 3: Deleting a separator merges words; undo restores both words.
    words = TextEditor()
    words.insert(0, "hello world")
    words.delete(5, 6)
    print(words.suggest("hello", 5))  # ['helloworld']
    words.undo()
    print(words.suggest("hello", 5))  # ['hello']

    # Test 4: Frequency ranking and alphabetical tie-breaking.
    ranking = TextEditor()
    ranking.insert(0, "app apple apple apply")
    print(ranking.suggest("app", 2))  # ['apple', 'app']
    ranking.delete(10, 16)
    print(ranking.suggest("app", 2))  # ['app', 'apple']

    # Test 5: Inserting one letter changes a complete word.
    boundary = TextEditor()
    boundary.insert(0, "cat")
    boundary.insert(len(boundary.get_text()), "s")
    print(boundary.suggest("cat", 5))  # ['cats']
```

## 复杂度分析

设 `n` 为文档长度，`e` 为一次编辑前后局部窗口内的字符数，`p` 为前缀长度，`v` 为该前缀子树中的前缀树节点数，`w` 为子树中的完整单词数，`k` 为请求的结果数量。

| 操作 | 时间复杂度 | 原因 |
| --- | --- | --- |
| `insert`、`delete`、`undo`、`redo` | O(n + e) | 数组缓冲区最多移动 O(n) 个字符，只需重新分词并更新受影响的局部单词。 |
| `get_text` | O(n) | 把缓冲区复制或拼接成字符串。 |
| `suggest` | O(p + v + w log k) | 沿前缀下行，遍历子树，并用堆保留最优的 `k` 个完整单词。 |

缓冲区占 O(n) 空间；由于空分支会被剪除，前缀树只占用 O(**当前不同单词**的总长度) 空间。历史记录保存被插入和删除的字符串，占用 O(保留的编辑长度之和)，而不是每次编辑 O(n)。查询堆需要 O(k) 额外空间，子树遍历需要与待访问边界成正比的空间。完整单词字符串只存放在终止节点，遍历时不必在每个前缀重新拼接字符串。代码中的偏移量按语言原生字符串单位计算（Java 中是 UTF-16 代码单元，Python 中是 Unicode 码点）。生产级编辑器必须明确规定光标在 Unicode 字素簇上的移动规则。

不存在放之四海而皆准的最优缓冲区结构。Rope 或平衡 Piece Tree 可以把任意位置编辑降到接近 O(log n + 编辑长度)，但树平衡、元数据维护和撤销集成会让实现复杂得多。如果编辑主要集中在单个光标附近，间隙缓冲区（gap buffer）在实践中往往更简单也更快，只是随机跳转光标仍可能耗费 O(n)。结构选型应当基于明确的工作负载，而不是为了套用面试题解里的高级数据结构。

## 第四部分：实时协同编辑带来哪些变化？

上面的本地编辑器只适用于**单一线性编辑历史**。把绝对偏移量直接发给其他用户是不够的。从 `ab` 开始，Alice 和 Bob 同时在位置 1 插入字符。如果两边都盲目把远端操作应用到位置 1，一个副本可能得到 `aXYb`，另一个副本却得到 `aYXb`。

如果存在中心服务器按版本号为所有操作定序，**操作转换（operational transformation，OT）**是合理的设计：把迟到的操作针对服务器已接受的编辑做位置变换，并为插入/插入、插入/删除、删除/删除定义明确规则。同一逻辑位置上的两次插入可以用用户 ID 等确定性规则打破平局。真正困难的是变换规则和版本号追踪。

如果离线编辑和乱序投递是核心需求，应该使用**序列 CRDT**，例如 RGA 风格的设计：

```text
Insert { opId, elementId, afterElementId, character }
Delete { opId, targetElementId }

Replica state:
  elementId -> character, predecessor, tombstone
  seen opIds
  pending operations whose referenced element has not arrived
```

插入操作引用的是稳定的元素 ID，而不是会飘移的整数偏移量。同一个前驱节点下的并发子节点采用确定性的全序排列，例如 Lamport 计数器加上用户 ID。删除操作只把目标标记为墓碑（tombstone），这样后续插入仍然可以引用该 ID。重复操作会被忽略；前驱尚未到达的插入会先暂存；目标尚未到达的删除也会保留，直到目标元素出现。只要所有副本最终收到相同的合法操作及其依赖，无论消息以何种顺序送达，都会物化出完全一致的可见序列。这是协议层提供的保证，单靠本地的 `TextEditor` 类无法做到。关于排序与墓碑模型的形式化分析，可以参考 [RGA 风格的收敛研究](https://www.microsoft.com/en-us/research/wp-content/uploads/2016/07/podc16-complete.pdf)。

协同场景下的撤销语义也会改变：Alice 撤销时应该针对自己插入的元素 ID 发出一条新操作来撤回**她自己**的最后一次编辑，而不是回滚到旧的整篇快照从而抹掉 Bob 的修改。撤销删除则需要明确定义重新插入策略，在并发编辑之后也不一定能完全复原旧位置。在把原型当作生产系统之前，还需要持久化操作日志或检查点、保证站点 ID 唯一，并处理缺失依赖与墓碑垃圾回收。

这道题在面试中的关键在于递进关系：可变缓冲区解决本地编辑，逆操作解决本地历史，前缀树配合局部边界修复解决动态补全，稳定标识与收敛协议解决协同编辑。每一阶段改变的都是底层状态模型，而不只是往同一个类里多加几个方法。
