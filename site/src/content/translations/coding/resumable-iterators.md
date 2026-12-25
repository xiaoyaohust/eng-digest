---
title: "可恢复迭代器：列表与 UTF-8 文件的检查点设计"
description: "设计紧凑的恢复游标，用 Java 与 Python 实现列表和文件可恢复迭代器，附可运行测试与精确重启语义。"
socialTitle: "可恢复迭代器：列表与文件检查点"
socialDescription: "用紧凑游标、字节偏移与版本校验实现可恢复的列表与 UTF-8 文件迭代器。"
lang: zh-CN
draft: false
---

## 题目

实现一个可恢复迭代器（resumable iterator）：它按顺序返回元素，在执行过程中可以导出检查点（checkpoint），并能在进程重启后或另一台机器上根据该检查点重新构造出来。

基础题遍历一个列表；追问改为从 UTF-8 文件中逐行读取。从检查点恢复后，必须从下一个未读项继续迭代，相对于该已保存位置不能多出额外的重复或跳过。

遵循以下契约：

- 数据源是一个带有稳定数据源 ID 和版本号的不可变快照。另一台机器必须独立获取同一份快照，检查点本身不包含数据内容。
- `checkpoint()` 描述的是下一次 `next()` 将要返回的项。获取检查点不会推进迭代。
- 位于末尾的检查点是合法的，恢复后会得到一个已耗尽的迭代器。耗尽后继续调用 `next()`，Java 抛出 `NoSuchElementException`，Python 抛出 `StopIteration`。
- 非法位置以及不匹配的数据源 ID 或版本号必须被拒绝。迭代器是单消费者对象，不涉及并发修改或并发方法调用。

对于文件场景，数据源必须是可随机定位（seekable）、未压缩、不可变的普通文件。行以 LF（`\n`）结尾；如果是 CRLF，则去掉紧邻 LF 之前的 CR。没有 LF 结尾的最后一行也要返回，单独出现的 CR 保留为正文内容。末尾的 LF 只用来终止前一行，不会额外产生空行；只包含一个 `\n` 的文件包含一行空行。

“恢复时不重复”是相对于**已保存的检查点**而言的。如果进程在保存检查点之后又读出了更多元素才崩溃，恢复后这些后续元素会被重新返回，迭代器无法凭空还原从未持久化过的进度。

## 先写测试，再写实现

题面要求采用测试先行的做法。在选定字段或文件 API 之前，先明确可观察的行为。下面这些验收用例同时覆盖下文完整程序与仓库中的自动化测试。

<div class="table-scroll" role="region" aria-label="可恢复迭代器验收测试" tabindex="0">

| 用例 | 预期结果 | 能捕获的错误 |
| --- | --- | --- |
| 从 `[A, B, C]` 开始 | 首次返回 `A`，初始位置为 0 | 构造时提前推进游标 |
| 读取 `A`、保存检查点并重建 | 下一次返回 `B` | 保存成了上一次已返回元素的下标 |
| 反复调用 `checkpoint()` 或 `hasNext()` | 位置保持不变 | 观测操作意外消费数据 |
| 多次保存与重建 | 剩余元素保持原有顺序 | 恢复逻辑依赖旧对象状态 |
| 空数据源、单元素和末尾检查点 | 正确耗尽，不额外返回 | 差一边界错误 |
| 负数或越界位置 | 拒绝该检查点 | 下标或 seek 超出数据源范围 |
| 错误的数据源 ID 或版本 | 拒绝该检查点 | 把游标套用到其他快照上 |
| 多字节 UTF-8、CRLF、空行、无 LF 末行 | 文本和字节位置均正确 | 按字符计数、过度裁剪或丢弃末行 |
| 单行跨越多个读取缓冲区 | 完整且仅返回一次该行 | 丢弃缓冲区余量或把一行拆断 |
| 持久化文件检查点、关闭、重载并换路径恢复 | 从同一逻辑记录继续 | 序列化了文件句柄、缓冲区或本机路径 |

</div>

例如，一个很短的测试就可以先消费 `A`、保存状态、丢弃旧迭代器、构造新对象并断言第一次返回 `B`。这比把所有元素一次性读完的测试更能抓住恢复契约的核心。

## 核心算法：持久化下一个未读位置

对于长度为 `n` 的列表快照 `items`，维护游标 `i` 并保持如下不变量：

```text
0 <= i <= n
items[0:i] has been returned by this traversal
items[i:n] remains unread
```

`next()` 返回 `items[i]` 并把 `i` 加 1。`checkpoint()` 复制 `i` 以及数据源 ID 和版本号。重建时校验这些字段并恢复已保存的下标。

不需要记录已经返回过的值，不需要建去重集合，也不需要拷贝剩余后缀。位置本身就能区分相同的值：遍历 `[A, A, B]` 时必须把两个 `A` 都返回出来。

```mermaid
flowchart LR
    Cursor["已返回 A<br/>下一个下标 = 1"] -->|"checkpoint"| Saved["数据源 ID 与版本<br/>保存下标 = 1"]
    Saved -->|"重建"| Resume["下次返回 B<br/>随后下标 = 2"]
```

*保存下来的游标足以在同一份快照上重建遍历，不需要指向旧迭代器的任何引用。*

随机访问很重要。在链表上调用 `get(i)` 一般不是常数时间。因此 Java 快照会把传入列表一次性拷贝进数组列表，Python 则存成元组。新建的迭代器共享这份不可变序列，重建时不会再次拷贝。拷贝冻结的是序列结构本身，而不是里面任意可变对象的内部状态；载荷对象也必须遵守快照契约。

## 文件追问：位置必须是字节偏移

如果保存行号，恢复时就得把前面的行重新读一遍跳过。对 UTF-8 文件而言，保存字符数也不够：不同字符占用的字节数不同，而普通文件定位按字节偏移工作。

正确的做法是保存上一次成功返回的那一行（包含其行尾符）紧后的字节偏移。看下面这个文件：

```text
cat\ncafé\r\n\nbird\r
```

这里的转义序列代表实际的行尾字节。`cat\n` 占 4 字节；`café\r\n` 占 7 字节，因为 `é` 占 2 个 UTF-8 字节；空行占 1 字节；`bird\r` 占 5 字节且没有 LF。因此每返回一行后的检查点偏移依次为 **4、11、12 和 17**。

在原始字节里扫描 LF，仅在 CR 紧邻该 LF 之前时才去掉 CR，然后把整行按 UTF-8 解码。合法的多字节 UTF-8 序列内部绝不会出现 LF 字节。实现会拒绝非法 UTF-8，并且只在解码成功后才推进逻辑游标。

### 缓冲读取必须保持逻辑游标准确

带缓冲的输入流一次可能预读多行字节，因此底层文件描述符的位置往往跑在已返回给调用方的那一行前面。如果直接拿描述符位置当检查点，重建后就会跳过已预读但尚未消费的行。Java 的 [BufferedInputStream 文档](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/io/BufferedInputStream.html)描述了这种预读行为。

下面的实现单独维护逻辑偏移，并在多次调用间复用同一个缓冲流，让后续行继续消费缓冲区里剩余的未读字节。如果每读一行短文本就重新打开文件并丢弃缓冲区，会引入不必要的 I/O 放大。

在当前契约下，不可变文件的长度是已知的。`hasNext()` 只需判断 `nextOffset < size`，不必预先读出一行，因此不需要前瞻缓存。如果换成长短未知的流式数据源，`hasNext()` 可能需要前瞻；那类变体必须缓存预取到的元素，并在 `next()` 真正返回它之前，把检查点留在它的起始偏移处。

Python 版本以**二进制模式**打开文件。缓冲二进制流的位置是字节偏移，而文本流可能暴露不透明的位置标记并执行换行符转换，详见 Python 的 [I/O 文档](https://docs.python.org/3/library/io.html)。Java 版本显式累计已消费的字节数，而不是向底层通道询问预读后的位置。`RandomAccessFile.readLine()` 也不适合通用 UTF-8 文本，因为它文档化的字节到字符转换并不执行 UTF-8 解码，详见 [Java API 文档](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/io/RandomAccessFile.html#readLine())。

### 校验身份，而不假装文件大小能证明不可变性

每个文件检查点包含逻辑数据源 ID、不可变版本号、快照字节长度和下一个字节偏移。重建时路径由调用方重新传入，不同机器上的路径可以不同。应用程序在构造迭代器之前，负责把 ID 和版本号解析到对应的不可变文件。

这份契约非常关键。单靠文件大小或修改时间戳无法证明文件内容没有被篡改。示例把文件大小当作附加健全性检查，但不会在每次恢复时对整个文件算哈希。在复用同一版本号的情况下做等长覆盖违反了输入契约，这些检查无法发现。真实存储层应当使用不可变对象版本或可信内容清单。在重建时计算并验证全文件摘要会为 `S` 字节的文件增加 `O(S)` 的开销。

恢复的偏移量必须是 0、文件尾（EOF），或者紧跟在 LF 之后。只需检查前一个字节，就能在不扫描前缀的情况下拒绝落在行中或 UTF-8 字符中间的游标。检查点属于应用状态；如果检查点来自不受信任的外部调用方，需要在 API 边界补充认证与鉴权。

## Java 实现

保存为 `ResumableIterators.java`，使用 Java 17 或更高版本运行。两个迭代器类都提供构造函数和三个核心方法：`hasNext`、`next`、`checkpoint`，文件版本额外提供 `close` 用于释放资源，没有层层嵌套的算法辅助链。

```java
import java.io.*;
import java.nio.ByteBuffer;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public class ResumableIterators {
    public record Snapshot<T>(String sourceId, String version, List<T> items) {
        public Snapshot {
            if (sourceId == null || sourceId.isBlank() || version == null || version.isBlank()) {
                throw new IllegalArgumentException("Source ID and version are required");
            }
            items = Collections.unmodifiableList(new ArrayList<>(Objects.requireNonNull(items)));
        }
    }

    public record ListState(String sourceId, String version, int nextIndex) {}
    public record FileState(String sourceId, String version, long size, long nextOffset) {}

    public static final class ResumableList<T> implements Iterator<T> {
        private final Snapshot<T> source;
        private int index;

        public ResumableList(Snapshot<T> source, ListState state) {
            this.source = Objects.requireNonNull(source);
            if (state != null && (!source.sourceId().equals(state.sourceId())
                    || !source.version().equals(state.version()))) {
                throw new IllegalArgumentException("Snapshot mismatch");
            }
            index = state == null ? 0 : state.nextIndex();
            if (index < 0 || index > source.items().size()) {
                throw new IllegalArgumentException("Invalid list position");
            }
        }

        public boolean hasNext() {
            return index < source.items().size();
        }

        public T next() {
            if (!hasNext()) throw new NoSuchElementException("List exhausted");
            T item = source.items().get(index);
            index++;
            return item;
        }

        public ListState checkpoint() {
            return new ListState(source.sourceId(), source.version(), index);
        }
    }

    public static final class Utf8Lines implements AutoCloseable {
        private final String sourceId, version;
        private final long size;
        private final BufferedInputStream input;
        private long nextOffset;
        private boolean closed, failed;

        public Utf8Lines(Path path, String sourceId, String version,
                         FileState state, int bufferSize) throws IOException {
            if (sourceId == null || sourceId.isBlank() || version == null || version.isBlank()
                    || bufferSize < 2) {
                throw new IllegalArgumentException("Invalid source or buffer size");
            }
            this.sourceId = sourceId;
            this.version = version;
            FileInputStream raw = new FileInputStream(path.toFile());
            try {
                size = raw.getChannel().size();
                if (state != null && (!sourceId.equals(state.sourceId())
                        || !version.equals(state.version()) || size != state.size())) {
                    throw new IllegalArgumentException("Snapshot mismatch");
                }
                nextOffset = state == null ? 0 : state.nextOffset();
                if (nextOffset < 0 || nextOffset > size) {
                    throw new IllegalArgumentException("Invalid byte position");
                }
                // Only line starts and EOF are valid recovery boundaries.
                if (nextOffset > 0 && nextOffset < size) {
                    raw.getChannel().position(nextOffset - 1);
                    if (raw.read() != '\n') throw new IllegalArgumentException("Not a line boundary");
                }
                raw.getChannel().position(nextOffset);
                input = new BufferedInputStream(raw, bufferSize);
            } catch (IOException | RuntimeException error) {
                try { raw.close(); } catch (IOException cleanup) { error.addSuppressed(cleanup); }
                throw error;
            }
        }

        public boolean hasNext() {
            if (closed || failed) throw new IllegalStateException("Close and reconstruct the iterator");
            return nextOffset < size;
        }

        public String next() throws IOException {
            if (!hasNext()) throw new NoSuchElementException("File exhausted");
            try {
                ByteArrayOutputStream line = new ByteArrayOutputStream();
                long position = nextOffset;
                boolean endedWithLf = false;
                while (position < size) {
                    int value = input.read();
                    if (value < 0) throw new EOFException("Snapshot was truncated");
                    position++;
                    if (value == '\n') { endedWithLf = true; break; }
                    line.write(value);
                }
                byte[] bytes = line.toByteArray();
                int length = bytes.length;
                if (endedWithLf && length > 0 && bytes[length - 1] == '\r') length--;
                String result = StandardCharsets.UTF_8.newDecoder()
                        .onMalformedInput(CodingErrorAction.REPORT)
                        .onUnmappableCharacter(CodingErrorAction.REPORT)
                        .decode(ByteBuffer.wrap(bytes, 0, length)).toString();
                // Commit progress only after a complete line decodes successfully.
                nextOffset = position;
                return result;
            } catch (IOException error) {
                failed = true;
                throw error;
            }
        }

        public FileState checkpoint() {
            return new FileState(sourceId, version, size, nextOffset);
        }

        public void close() throws IOException {
            closed = true;
            input.close();
        }
    }

    public static void main(String[] args) throws Exception {
        // Test 1: Repeated checkpoints do not consume the next unread item.
        Snapshot<String> source = new Snapshot<>("letters", "v1", List.of("A", "B", "C", "D"));
        ResumableList<String> first = new ResumableList<>(source, null);
        System.out.println("List first: " + first.next());
        ListState saved = first.checkpoint();
        System.out.println("List checkpoint: " + saved.nextIndex());
        System.out.println("List checkpoint stable: " + saved.equals(first.checkpoint()));

        // Test 2: New objects can resume repeatedly, including at the end.
        ResumableList<String> second = new ResumableList<>(source, saved);
        System.out.println("List resume: " + second.next());
        ResumableList<String> third = new ResumableList<>(source, second.checkpoint());
        System.out.println("List resume again: " + third.next() + "," + third.next());
        System.out.println("List exhausted: " + new ResumableList<>(source, third.checkpoint()).hasNext());
        try { third.next(); throw new AssertionError(); }
        catch (NoSuchElementException expected) { System.out.println("List exhausted next: rejected"); }

        // Test 3: Empty and single-element snapshots have the expected boundaries.
        System.out.println("Empty list: " + new ResumableList<>(new Snapshot<>("empty", "v1", List.of()), null).hasNext());
        ResumableList<String> single = new ResumableList<>(new Snapshot<>("single", "v1", List.of("only")), null);
        System.out.println("Single list: " + single.next() + "," + single.hasNext());

        // Test 4: Reject both out-of-range indices and a different version.
        for (int invalid : new int[]{-1, source.items().size() + 1}) {
            try { new ResumableList<>(source, new ListState("letters", "v1", invalid)); throw new AssertionError(); }
            catch (IllegalArgumentException expected) { }
        }
        System.out.println("Invalid list states: rejected");
        try { new ResumableList<>(source, new ListState("letters", "v2", 0)); throw new AssertionError(); }
        catch (IllegalArgumentException expected) { System.out.println("Wrong snapshot: rejected"); }

        Path directory = Files.createTempDirectory("resumable-iterator-");
        Path original = directory.resolve("source.txt"), replica = directory.resolve("replica.txt");
        Path statePath = directory.resolve("checkpoint.bin");
        int bufferSize = 7;
        try {
            // Test 5: UTF-8 byte offsets stay correct despite internal read-ahead.
            Files.writeString(original, "cat\ncaf\u00e9\r\n\nbird\r", StandardCharsets.UTF_8);
            FileState fileState;
            try (Utf8Lines lines = new Utf8Lines(original, "file", "v1", null, bufferSize)) {
                System.out.println("File first: " + lines.next());
                fileState = lines.checkpoint();
                lines.hasNext(); lines.hasNext();
                System.out.println("File checkpoint: " + fileState.nextOffset());
                System.out.println("File checkpoint stable: " + fileState.equals(lines.checkpoint()));
            }

            // Test 6: Persist the state, reload it, and use the same snapshot at another path.
            try (DataOutputStream out = new DataOutputStream(Files.newOutputStream(statePath))) {
                out.writeUTF(fileState.sourceId()); out.writeUTF(fileState.version());
                out.writeLong(fileState.size()); out.writeLong(fileState.nextOffset());
            }
            try (DataInputStream in = new DataInputStream(Files.newInputStream(statePath))) {
                fileState = new FileState(in.readUTF(), in.readUTF(), in.readLong(), in.readLong());
            }
            Files.copy(original, replica);
            FileState end;
            try (Utf8Lines lines = new Utf8Lines(replica, "file", "v1", fileState, bufferSize)) {
                System.out.println("File resume: " + lines.next());
                System.out.println("File next offset: " + lines.checkpoint().nextOffset());
                System.out.println("File empty line length: " + lines.next().length());
                System.out.println("File final: " + lines.next().replace("\r", "<CR>"));
                System.out.println("File exhausted: " + lines.hasNext());
                end = lines.checkpoint();
                try { lines.next(); throw new AssertionError(); }
                catch (NoSuchElementException expected) { System.out.println("File exhausted next: rejected"); }
            }
            try (Utf8Lines lines = new Utf8Lines(replica, "file", "v1", end, bufferSize)) {
                System.out.println("File EOF resume: " + lines.hasNext());
            }

            // Test 7: Reject wrong versions and cursors in the middle of a line.
            for (FileState invalid : List.of(new FileState("file", "v2", fileState.size(), 4),
                    new FileState("file", "v1", fileState.size(), 5))) {
                try (Utf8Lines ignored = new Utf8Lines(replica, "file", "v1", invalid, bufferSize)) {
                    throw new AssertionError();
                } catch (IllegalArgumentException expected) { }
            }
            System.out.println("Invalid file states: rejected");

            // Test 8: A changed length cannot reuse the old snapshot checkpoint.
            Files.writeString(replica, "extra", StandardOpenOption.APPEND);
            try (Utf8Lines ignored = new Utf8Lines(replica, "file", "v1", fileState, bufferSize)) {
                throw new AssertionError();
            } catch (IllegalArgumentException expected) { System.out.println("Changed file size: rejected"); }

            // Test 9: Empty input, one empty line, and lines spanning several buffers.
            Files.writeString(original, "");
            try (Utf8Lines lines = new Utf8Lines(original, "empty-file", "v1", null, bufferSize)) {
                System.out.println("Empty file: " + lines.hasNext());
            }
            Files.writeString(original, "\n");
            try (Utf8Lines lines = new Utf8Lines(original, "blank-file", "v1", null, bufferSize)) {
                System.out.println("Blank file: " + lines.next().length() + "," + lines.hasNext());
            }
            Files.writeString(original, "x".repeat(bufferSize * 5 + 3) + "\n");
            try (Utf8Lines lines = new Utf8Lines(original, "long-file", "v1", null, bufferSize)) {
                System.out.println("Long line length: " + lines.next().length());
            }
        } finally {
            Files.deleteIfExists(statePath); Files.deleteIfExists(replica);
            Files.deleteIfExists(original); Files.deleteIfExists(directory);
        }
    }
}
```

`sourceId` 和 `version` 独立于物理文件路径标识一份快照。`main` 里的小缓冲区是刻意设置的测试输入，实现接受任意不小于 2 字节的缓冲区大小。如果发生 I/O 或解码错误，逻辑检查点保持不变，同时文件迭代器会被标记为不可继续读取：应当关闭它并从已保存的检查点重建，而不是在部分消费的缓冲区上继续读。失败或关闭之后仍然可以读取当前的检查点。

示例里的检查点序列化演示了落盘往返，但仅仅关闭文件流并不能构成通用的断电持久化保证。生产级的检查点存储需要明确的原子替换与刷盘协议，或者建立在具备相应持久性契约的存储系统之上。

## Python 实现

保存为 `resumable_iterators.py`。API 与 Java 版本一一对应。`next` 方法同时接入了 Python 的迭代器协议，因此普通的 `next(iterator)` 和 `for` 循环都能直接使用。不可变 dataclass 保存状态记录，元组冻结输入序列结构。

```python
from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Generic, Tuple, TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class Snapshot(Generic[T]):
    source_id: str
    version: str
    items: Tuple[T, ...]

    def __post_init__(self):
        if not isinstance(self.source_id, str) or not self.source_id.strip():
            raise ValueError("Source ID is required")
        if not isinstance(self.version, str) or not self.version.strip():
            raise ValueError("Version is required")
        object.__setattr__(self, "items", tuple(self.items))


@dataclass(frozen=True)
class ListState:
    source_id: str
    version: str
    next_index: int


@dataclass(frozen=True)
class FileState:
    source_id: str
    version: str
    size: int
    next_offset: int


class ResumableList(Generic[T]):
    def __init__(self, source, state=None):
        if state is not None and (not isinstance(state, ListState)
                or state.source_id != source.source_id or state.version != source.version):
            raise ValueError("Snapshot mismatch")
        index = 0 if state is None else state.next_index
        if type(index) is not int or not 0 <= index <= len(source.items):
            raise ValueError("Invalid list position")
        self.source, self.index = source, index

    def has_next(self):
        return self.index < len(self.source.items)

    def next(self):
        if not self.has_next():
            raise StopIteration("List exhausted")
        item = self.source.items[self.index]
        self.index += 1
        return item

    def checkpoint(self):
        return ListState(self.source.source_id, self.source.version, self.index)

    def __iter__(self):
        return self

    __next__ = next


class Utf8Lines:
    def __init__(self, path, source_id, version, state=None, buffer_size=8192):
        if (not isinstance(source_id, str) or not source_id.strip()
                or not isinstance(version, str) or not version.strip()
                or type(buffer_size) is not int or buffer_size < 2):
            raise ValueError("Invalid source or buffer size")
        self.source_id, self.version = source_id, version
        self.failed = False
        self.file = open(path, "rb", buffering=buffer_size)
        try:
            self.size = os.fstat(self.file.fileno()).st_size
            if state is not None and (not isinstance(state, FileState)
                    or state.source_id != source_id or state.version != version
                    or type(state.size) is not int or state.size != self.size):
                raise ValueError("Snapshot mismatch")
            self.next_offset = 0 if state is None else state.next_offset
            if type(self.next_offset) is not int or not 0 <= self.next_offset <= self.size:
                raise ValueError("Invalid byte position")
            # Validate a boundary without reading all preceding lines.
            if 0 < self.next_offset < self.size:
                self.file.seek(self.next_offset - 1)
                if self.file.read(1) != b"\n":
                    raise ValueError("Not a line boundary")
            self.file.seek(self.next_offset)
        except Exception:
            self.file.close()
            raise

    def has_next(self):
        if self.file.closed or self.failed:
            raise ValueError("Close and reconstruct the iterator")
        return self.next_offset < self.size

    def next(self):
        if not self.has_next():
            raise StopIteration("File exhausted")
        try:
            raw = self.file.readline(self.size - self.next_offset)
            position = self.next_offset + len(raw)
            if not raw or (not raw.endswith(b"\n") and position < self.size):
                raise OSError("Snapshot was truncated")
            # Remove only the agreed line terminator; preserve a standalone CR.
            content = raw
            if raw.endswith(b"\n"):
                content = raw[:-1]
                if content.endswith(b"\r"):
                    content = content[:-1]
            result = content.decode("utf-8", errors="strict")
            self.next_offset = position
            return result
        except (OSError, UnicodeError):
            self.failed = True
            raise

    def checkpoint(self):
        return FileState(self.source_id, self.version, self.size, self.next_offset)

    def close(self):
        self.file.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        self.close()

    def __iter__(self):
        return self

    __next__ = next


def main():
    # Test 1: Repeated checkpoints do not consume the next unread item.
    source = Snapshot("letters", "v1", ("A", "B", "C", "D"))
    first = ResumableList(source)
    print("List first:", first.next())
    saved = first.checkpoint()
    print("List checkpoint:", saved.next_index)
    print("List checkpoint stable:", str(saved == first.checkpoint()).lower())

    # Test 2: New objects can resume repeatedly, including at the end.
    second = ResumableList(source, saved)
    print("List resume:", second.next())
    third = ResumableList(source, second.checkpoint())
    print("List resume again:", third.next() + "," + third.next())
    print("List exhausted:", str(ResumableList(source, third.checkpoint()).has_next()).lower())
    try:
        third.next()
        raise AssertionError("Expected exhaustion")
    except StopIteration:
        print("List exhausted next: rejected")

    # Test 3: Empty and single-element snapshots have the expected boundaries.
    print("Empty list:", str(ResumableList(Snapshot("empty", "v1", ())).has_next()).lower())
    single = ResumableList(Snapshot("single", "v1", ("only",)))
    print("Single list:", single.next() + "," + str(single.has_next()).lower())

    # Test 4: Reject both out-of-range indices and a different version.
    for invalid in (-1, len(source.items) + 1):
        try:
            ResumableList(source, ListState("letters", "v1", invalid))
            raise AssertionError("Expected rejection")
        except ValueError:
            pass
    print("Invalid list states: rejected")
    try:
        ResumableList(source, ListState("letters", "v2", 0))
        raise AssertionError("Expected rejection")
    except ValueError:
        print("Wrong snapshot: rejected")

    with TemporaryDirectory(prefix="resumable-iterator-") as directory:
        original, replica = Path(directory) / "source.txt", Path(directory) / "replica.txt"
        state_path = Path(directory) / "checkpoint.json"
        buffer_size = 7

        # Test 5: UTF-8 byte offsets stay correct despite internal read-ahead.
        original.write_bytes("cat\ncaf\u00e9\r\n\nbird\r".encode("utf-8"))
        with Utf8Lines(original, "file", "v1", buffer_size=buffer_size) as lines:
            print("File first:", lines.next())
            file_state = lines.checkpoint()
            lines.has_next()
            lines.has_next()
            print("File checkpoint:", file_state.next_offset)
            print("File checkpoint stable:", str(file_state == lines.checkpoint()).lower())

        # Test 6: Persist the state, reload it, and use the same snapshot at another path.
        state_path.write_text(json.dumps(asdict(file_state)), encoding="utf-8")
        file_state = FileState(**json.loads(state_path.read_text(encoding="utf-8")))
        replica.write_bytes(original.read_bytes())
        with Utf8Lines(replica, "file", "v1", file_state, buffer_size) as lines:
            print("File resume:", lines.next())
            print("File next offset:", lines.checkpoint().next_offset)
            print("File empty line length:", len(lines.next()))
            print("File final:", lines.next().replace("\r", "<CR>"))
            print("File exhausted:", str(lines.has_next()).lower())
            end = lines.checkpoint()
            try:
                lines.next()
                raise AssertionError("Expected exhaustion")
            except StopIteration:
                print("File exhausted next: rejected")
        with Utf8Lines(replica, "file", "v1", end, buffer_size) as lines:
            print("File EOF resume:", str(lines.has_next()).lower())

        # Test 7: Reject wrong versions and cursors in the middle of a line.
        for invalid in (FileState("file", "v2", file_state.size, 4),
                        FileState("file", "v1", file_state.size, 5)):
            try:
                with Utf8Lines(replica, "file", "v1", invalid, buffer_size):
                    raise AssertionError("Expected rejection")
            except ValueError:
                pass
        print("Invalid file states: rejected")

        # Test 8: A changed length cannot reuse the old snapshot checkpoint.
        with replica.open("ab") as output:
            output.write(b"extra")
        try:
            with Utf8Lines(replica, "file", "v1", file_state, buffer_size):
                raise AssertionError("Expected rejection")
        except ValueError:
            print("Changed file size: rejected")

        # Test 9: Empty input, one empty line, and lines spanning several buffers.
        original.write_bytes(b"")
        with Utf8Lines(original, "empty-file", "v1", buffer_size=buffer_size) as lines:
            print("Empty file:", str(lines.has_next()).lower())
        original.write_bytes(b"\n")
        with Utf8Lines(original, "blank-file", "v1", buffer_size=buffer_size) as lines:
            print("Blank file:", str(len(lines.next())) + "," + str(lines.has_next()).lower())
        original.write_bytes(b"x" * (buffer_size * 5 + 3) + b"\n")
        with Utf8Lines(original, "long-file", "v1", buffer_size=buffer_size) as lines:
            print("Long line length:", len(lines.next()))


if __name__ == "__main__":
    main()
```

上面 Java 和 Python 的检查点编码是各自独立的示例，并非跨语言共享线格式，二者都只存放普通值而非运行时对象。需要跨语言检查点的服务应当定义统一的版本化编码格式，并在输入端校验各字段。

## 预期输出

两份完整程序都会打印：

```text
List first: A
List checkpoint: 1
List checkpoint stable: true
List resume: B
List resume again: C,D
List exhausted: false
List exhausted next: rejected
Empty list: false
Single list: only,false
Invalid list states: rejected
Wrong snapshot: rejected
File first: cat
File checkpoint: 4
File checkpoint stable: true
File resume: café
File next offset: 11
File empty line length: 0
File final: bird<CR>
File exhausted: false
File exhausted next: rejected
File EOF resume: false
Invalid file states: rejected
Changed file size: rejected
Empty file: false
Blank file: 0,false
Long line length: 38
```

临时文件测试演示了关闭旧句柄并从磁盘重载状态后的重建过程，但并未模拟断电、远端存储中断或存储系统的持久性行为。

## 游标正确性说明

对于列表，初始游标为 0。假设 `i` 指向下一个未读元素，成功的 `next()` 恰好返回 `items[i]` 并把游标改为 `i + 1`。检查点只复制该游标而不改动它。重建时在同一版本上装回相同下标，不变量保持不变。当 `i = n` 时，未读后缀为空，重建后依然处于耗尽状态。

对于文件，初始游标为字节 0。读取从该逻辑边界开始，一直收集到单个 LF 或快照的最后一个字节。只有在收集到的文本成功解码后，`next()` 才会把逻辑偏移更新到下一个字节边界。无论底层文件描述符预读了多远，持久保留的缓冲区都会按顺序提供后续字节。因此从保存的边界重新打开文件，就会精确从同一未读后缀继续。

行尾契约消除了几种常见歧义：`A\n` 产生一行 `A`；`A\n\n` 产生 `A` 和一个空行；`A\r\n` 产生 `A`；`A\r` 产生包含末尾 CR 的一行。其他应用可以选择不同规则，但检查点记录与解码必须在每台机器上遵循同一套规则。

## 复杂度分析

设 `n` 为列表长度，`S` 为文件字节大小，`L` 为返回单行（含行尾符）消费的字节数，`B` 为配置的读缓冲区大小。假设数据源元数据长度有界，并采用常规的常数时间整数与下标模型。

<div class="table-scroll" role="region" aria-label="可恢复迭代器复杂度" tabindex="0">

| 操作 | 列表快照 | UTF-8 文件快照 |
| --- | --- | --- |
| 准备不可变数据源 | 防御性拷贝耗费 `O(n)` 时间和序列存储 | 外部职责；创建或计算快照哈希可能耗费 `O(S)` |
| 构造或重建迭代器 | 在已有快照上为 `O(1)` | `O(B)` 缓冲区分配加上打开文件、读元数据与 seek 开销，无需扫描前缀 |
| `hasNext` / `has_next` | `O(1)` | `O(1)`，因为快照长度已知 |
| `next` | `O(1)` | `O(L)` 字节处理，缓冲 I/O 均摊到整趟扫描中 |
| `checkpoint` | `O(1)` | `O(1)` |
| 迭代器工作空间 | `O(1)`（不含共享数据源） | `O(B + L)`，用于缓冲区和当前行 |
| 检查点大小 | `O(1)` 个字段 | `O(1)` 个字段 |

</div>

读完整个文件会处理 `O(S)` 字节。冷启动填充缓冲区时即使只读一行短文本也可能传输最多 `B` 字节，但这笔开销会被后续共享同一缓冲区的调用摊薄。操作系统页缓存、短读和存储设备决定了实际 I/O 延迟；文件打开和 seek 操作并不等同于常数级真实耗时。Java 的 [FileChannel API](https://docs.oracle.com/en/java/javase/17/docs/api/java.base/java/nio/channels/FileChannel.html) 提供了按位置随机访问的能力，让应用代码不必重扫前面已经读过的记录。

在既定表示下，这些界限都是最优的：返回列表元素只需常数操作，物化一行文本必须处理其全部字节。常数大小的游标避免了重复携带数据源里已有的数据。如果任意超长行必须满足严格的内存上限，就需要把 API 改成按块返回或限制最大行长，因为返回完整的一行本身就至少需要与行长成正比的空间。

## 面试中要讲清的恢复边界

数据源发生变化时必须对应新的版本号并明确策略：拒绝旧检查点、重开旧的不可变版本，或者执行应用层迁移。单个数字下标无法推断插入和删除如何改变了位置含义。只追加（append-only）的尾部追踪读取器也需要与本文固定快照不同的 EOF 和版本契约。

压缩流需要另一套定位方案。gzip 文件中任意字节偏移通常不包含恢复解压所需的解码器状态。带索引的压缩格式、块边界或解码器状态检查点可以改变这一权衡。同样，按字节范围拉取远端对象也只有在指向同一不可变对象版本时才安全。

最后，要把迭代遍历与下游副作用区分开。如果先执行 `process(item)` 再 `save(checkpoint)`，两者之间发生崩溃就会重放已经处理过的记录；反过来先存检查点再处理，恢复后就可能跳过副作用。要想让重复执行安全，需要把进度与副作用纳入原子提交，或者按数据源版本加记录位置实现持久化幂等。发件箱（outbox）或数据库事务只有在真实事务边界同时覆盖进度记录和副作用记录时才起作用。

迭代器本身的核心状态非常精简：数据源版本指明正在读取哪份序列，游标指明未读后缀从哪里开始。持久化和下游处理则负责补齐外围应用所需的更高一层恢复保证。
