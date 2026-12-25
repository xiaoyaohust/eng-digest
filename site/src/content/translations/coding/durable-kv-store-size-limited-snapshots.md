---
title: "支持持久化与单文件大小上限的内存 KV 存储"
description: "用自定义 UTF-8 长度前缀编码、定长分块文件和原子清单替换实现可恢复的 KV 快照，附可运行的 Java 与 Python 实现。"
socialTitle: "持久化内存 KV 与分块快照"
socialDescription: "先按字节长度编码，再按上限切分并原子发布清单，构建可恢复 KV 快照。"
lang: zh-CN
draft: false
---

## 题目

实现一个键和值均为字符串的内存键值存储，支持 `put(key, value)`、`get(key)` 和 `delete(key)`。调用 `save()` 时，以自定义二进制格式把**整个当前状态**写入磁盘。指向同一目录的新建存储实例必须能恢复上一次成功保存的状态。键和值可以为空，也可以包含标点、换行符和 Unicode 字符；`null`/`None` 不作为存储值。上一次成功 `save()` 之后的修改不需要在重启后保留。

追问增加了单文件大小上限 `maxFileBytes`：**任何快照数据文件都不能超过该字节数**。示例给定的上限是 1,024 字节，但算法必须适用于任意受支持的上限值。本文实现同时保证体积很小的清单文件（manifest）也不超过这个上限。约定目录归单个存储实例独占，同一时间只有一个写入方，且保存清理旧文件期间不会有并发恢复。

有两个合理口径需要和面试官确认：序列化后的单条记录是否可以跨文件，还是必须完整落在同一个文件里？本文采用第一种，这也是拆分完整快照时最自然的含义。如果要求每条记录必须留在单个文件内，就需要为超大记录单独制定规则，装箱也会变成另一个问题。只要是把一整段有序字节流连续切块，就完全不需要首次适应（first-fit）或最佳适应（best-fit）。

## 先编码，再切分字节流

如果采用 `key:value\n` 这样的分隔符，一旦键或值本身包含冒号、逗号或换行符就会产生歧义。更稳妥的做法是把每个字符串编码为 4 字节长度前缀加对应数量的原始 UTF-8 字节。整份快照的布局如下：

```text
"KVS1" | entry count (4 bytes)
       | key byte length (4) | key bytes | value byte length (4) | value bytes
       | ... repeated once per entry
```

所有整数均采用大端序（big-endian）。长度记录的是**字节数**，而不是 Java 的 `String.length()` 字符数或 Python 的 `len(str)` 码点数。例如，`"你好"` 是 2 个字符，却占 6 个 UTF-8 字节。Java 的 [`DataOutputStream.writeInt`](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/io/DataOutputStream.html) 写入大端序整数，Python 的 [`struct` 格式前缀 `>`](https://docs.python.org/3/library/struct.html) 同样指定大端序。这里我们自行写出标准 UTF-8 字节，而不使用采用不同编码变体的 Java `writeUTF`。

把整份快照编码成长度为 `S` 的字节数组后，第 `i` 个分块就是 `snapshot[i*C : min((i+1)*C, S)]`，其中 `C = maxFileBytes`，数据文件总数为 `ceil(S/C)`。一个多字节 Unicode 字符可能会跨越两个文件的边界：这完全安全，因为恢复时会**先拼接字节**再解码，逐文件独立解码才是错的。

空存储依然会生成一个 8 字节的快照头，因此对应一个数据文件。这样可以避免把“没有清单文件”（从未保存过）和“保存过一个合法的空存储”混为一谈。

## 整代发布与原子提交

直接覆盖当前分块文件存在风险：一旦中途崩溃，磁盘上就会残留新旧混杂的字节。因此，每次 `save()` 都生成一个全新的代次（generation）ID，写出新的分块文件，而不触碰当前清单所指向的旧代次。只有在所有新分块都写完并刷盘后，才原子替换 `manifest.bin`。这一替换操作就是**逻辑提交点**。如果进程在此前中断，恢复依然会按旧清单读取完整旧代次；未被清单引用的新分块没有危害，可以留待后续清理。

```text
manifest.bin  -> generation G1, chunk count, total length, CRC32
chunk-G1-00000000.bin
chunk-G1-00000001.bin

save new state:
  write and flush chunk-G2-... files
  atomically replace manifest.bin -> G2
  best-effort delete G1 files
```

固定 44 字节的清单文件记录了魔数与版本号、代次 ID、分块大小上限、分块数量、快照总长度和 CRC32 校验和。恢复时会先校验清单大小、每个分块的精确长度、整体校验和、条目边界、重复键以及尾部多余字节，**全部通过后再替换内存中的映射**。CRC32 用于检测意外损坏，而不是防范蓄意篡改的认证机制。分块缺失或损坏必须直接报错，不能悄悄返回残缺数据。

代码要求清单替换必须在同目录下原子完成，**不会静默退化为非原子移动**。Java 文档说明了 [`ATOMIC_MOVE`](https://docs.oracle.com/en/java/javase/25/docs/api/java.base/java/nio/file/StandardCopyOption.html)，Python 文档说明了 [`os.replace`](https://docs.python.org/3/library/os.html#os.replace)。发布前会先将文件内容刷新到存储介质。要在突然断电场景下提供更强保证，还需要依赖文件系统行为并对目录元数据执行同步；这份紧凑的面试实现面向支持上述原子重命名语义的文件系统，确保进程中断后能安全恢复。如果有多个并发写入方，则需要增加排他锁或事务性存储层。

## Java 实现

把完整程序保存为 `Main.java`。`maxFileBytes` 是构造函数参数，而不是写死在序列化器里的常量。格式常量（`KVS1`、`KVM1`、版本号 1 和 44 字节清单）定义的是磁盘协议，并非取自示例数字。辅助方法负责二进制编码和文件发布，核心对外操作保持为 `put`、`get`、`delete`、`save` 和 `restore`。

```java
import java.io.*;
import java.nio.*;
import java.nio.channels.FileChannel;
import java.nio.charset.*;
import java.nio.file.*;
import java.util.*;
import java.util.zip.CRC32;

class DurableKVStore {
    private static final int SNAPSHOT_MAGIC = 0x4B565331; // KVS1
    private static final int MANIFEST_MAGIC = 0x4B564D31; // KVM1
    private static final int VERSION = 1;
    private static final int MANIFEST_BYTES = 44;

    private final Path directory;
    private final int maxFileBytes;
    private Map<String, String> values = new LinkedHashMap<>();

    DurableKVStore(Path directory, int maxFileBytes) throws IOException {
        if (directory == null || maxFileBytes < MANIFEST_BYTES) {
            throw new IllegalArgumentException("Invalid directory or file limit");
        }
        this.directory = directory;
        this.maxFileBytes = maxFileBytes;
        Files.createDirectories(directory);
        restore();
    }

    public void put(String key, String value) {
        if (key == null || value == null) throw new IllegalArgumentException("Null key/value");
        values.put(key, value);
    }

    public String get(String key) {
        return values.get(Objects.requireNonNull(key));
    }

    public void delete(String key) {
        values.remove(Objects.requireNonNull(key));
    }

    public void save() throws IOException {
        // Encode one unambiguous snapshot using UTF-8 byte lengths.
        ByteArrayOutputStream buffer = new ByteArrayOutputStream();
        try (DataOutputStream out = new DataOutputStream(buffer)) {
            out.writeInt(SNAPSHOT_MAGIC);
            out.writeInt(values.size());
            for (Map.Entry<String, String> entry : values.entrySet()) {
                byte[] key = utf8(entry.getKey());
                byte[] value = utf8(entry.getValue());
                out.writeInt(key.length);
                out.write(key);
                out.writeInt(value.length);
                out.write(value);
            }
        }
        byte[] snapshot = buffer.toByteArray();
        UUID next = UUID.randomUUID();
        int chunkCount = 1 + (snapshot.length - 1) / maxFileBytes;

        // Publish complete, size-bounded chunks under a fresh generation ID.
        for (int i = 0; i < chunkCount; i++) {
            int start = i * maxFileBytes;
            int length = Math.min(maxFileBytes, snapshot.length - start);
            Path file = chunkPath(next, i);
            publish(file.resolveSibling(file.getFileName() + ".tmp"), file, snapshot, start, length);
        }

        CRC32 crc = new CRC32();
        crc.update(snapshot);
        byte[] manifest = ByteBuffer.allocate(MANIFEST_BYTES)
                .putInt(MANIFEST_MAGIC).putInt(VERSION)
                .putLong(next.getMostSignificantBits()).putLong(next.getLeastSignificantBits())
                .putInt(maxFileBytes).putInt(chunkCount)
                .putLong(snapshot.length).putInt((int) crc.getValue()).array();
        Path target = directory.resolve("manifest.bin");
        publish(directory.resolve("manifest.bin.tmp"), target, manifest, 0, manifest.length);

        // Cleanup happens only after the new manifest commits; failure leaves valid data.
        String currentPrefix = "chunk-" + next.toString().replace("-", "") + "-";
        try (DirectoryStream<Path> files = Files.newDirectoryStream(directory, "chunk-*")) {
            for (Path file : files) {
                String name = file.getFileName().toString();
                if (!name.startsWith(currentPrefix) || name.endsWith(".tmp")) {
                    try { Files.deleteIfExists(file); } catch (IOException ignored) { /* retry later */ }
                }
            }
        } catch (IOException ignored) { /* cleanup is best effort */ }
    }

    public void restore() throws IOException {
        Path manifestPath = directory.resolve("manifest.bin");
        if (!Files.exists(manifestPath)) {
            values = new LinkedHashMap<>();
            return;
        }

        // Validate metadata and reassemble exactly the named generation.
        byte[] raw = Files.readAllBytes(manifestPath);
        if (raw.length != MANIFEST_BYTES) throw new IOException("Invalid manifest size");
        ByteBuffer meta = ByteBuffer.wrap(raw);
        if (meta.getInt() != MANIFEST_MAGIC || meta.getInt() != VERSION) {
            throw new IOException("Unknown manifest format");
        }
        UUID id = new UUID(meta.getLong(), meta.getLong());
        int savedLimit = meta.getInt();
        int count = meta.getInt();
        long total = meta.getLong();
        long expectedCrc = Integer.toUnsignedLong(meta.getInt());
        if (savedLimit != maxFileBytes || total < 8 || total > Integer.MAX_VALUE
                || count != 1 + (total - 1) / savedLimit) {
            throw new IOException("Invalid manifest values or file limit");
        }

        ByteArrayOutputStream joined = new ByteArrayOutputStream((int) total);
        for (int i = 0; i < count; i++) {
            byte[] chunk = Files.readAllBytes(chunkPath(id, i));
            int expected = (int) Math.min(maxFileBytes, total - joined.size());
            if (chunk.length != expected) throw new IOException("Missing or invalid chunk");
            joined.write(chunk);
        }
        byte[] snapshot = joined.toByteArray();
        CRC32 crc = new CRC32();
        crc.update(snapshot);
        if (crc.getValue() != expectedCrc) throw new IOException("Snapshot checksum mismatch");

        // Parse into a temporary map, then swap only after full validation.
        ByteBuffer input = ByteBuffer.wrap(snapshot);
        if (input.getInt() != SNAPSHOT_MAGIC) throw new IOException("Unknown snapshot format");
        int entries = input.getInt();
        if (entries < 0 || entries > (snapshot.length - 8) / 8) {
            throw new IOException("Invalid entry count");
        }
        Map<String, String> restored = new LinkedHashMap<>();
        for (int i = 0; i < entries; i++) {
            String key = readString(input);
            String value = readString(input);
            if (restored.putIfAbsent(key, value) != null) throw new IOException("Duplicate key");
        }
        if (input.hasRemaining()) throw new IOException("Trailing snapshot bytes");
        values = restored;
    }

    private static byte[] utf8(String text) throws CharacterCodingException {
        ByteBuffer encoded = StandardCharsets.UTF_8.newEncoder()
                .onMalformedInput(CodingErrorAction.REPORT).encode(CharBuffer.wrap(text));
        byte[] bytes = new byte[encoded.remaining()];
        encoded.get(bytes);
        return bytes;
    }

    private static String readString(ByteBuffer input) throws IOException {
        if (input.remaining() < 4) throw new IOException("Truncated length");
        int length = input.getInt();
        if (length < 0 || length > input.remaining()) throw new IOException("Invalid string length");
        ByteBuffer bytes = input.slice();
        bytes.limit(length);
        String result = StandardCharsets.UTF_8.newDecoder()
                .onMalformedInput(CodingErrorAction.REPORT).decode(bytes).toString();
        input.position(input.position() + length);
        return result;
    }

    private Path chunkPath(UUID id, int index) {
        return directory.resolve(String.format(Locale.ROOT, "chunk-%s-%08d.bin",
                id.toString().replace("-", ""), index));
    }

    private static void publish(Path temp, Path target, byte[] bytes, int start, int length)
            throws IOException {
        try (FileChannel file = FileChannel.open(temp,
                StandardOpenOption.CREATE, StandardOpenOption.TRUNCATE_EXISTING,
                StandardOpenOption.WRITE)) {
            ByteBuffer data = ByteBuffer.wrap(bytes, start, length);
            while (data.hasRemaining()) file.write(data);
            file.force(true);
        }
        Files.move(temp, target, StandardCopyOption.ATOMIC_MOVE,
                StandardCopyOption.REPLACE_EXISTING);
    }
}

public class Main {
    public static void main(String[] args) throws Exception {
        Path directory = Files.createTempDirectory("durable-kv-");
        int maxFileBytes = 1024; // Example input, not an algorithm constant.
        try {
            // Test 1: Ordinary, empty, delimiter-containing, and Unicode strings survive reopen.
            DurableKVStore first = new DurableKVStore(directory, maxFileBytes);
            first.put("name", "John:Doe");
            first.put("line,\nkey", "snow: 雪 and 🙂");
            first.put("", "");
            first.save();
            DurableKVStore reopened = new DurableKVStore(directory, maxFileBytes);
            System.out.println("Test 1: " + ("John:Doe".equals(reopened.get("name"))
                    && "snow: 雪 and 🙂".equals(reopened.get("line,\nkey"))
                    && "".equals(reopened.get("")))); // true

            // Test 2: One large value crosses chunk and UTF-8 boundaries safely.
            String large = "🙂".repeat(maxFileBytes);
            reopened.put("large", large);
            reopened.save();
            DurableKVStore split = new DurableKVStore(directory, maxFileBytes);
            long chunks = 0;
            boolean withinLimit = Files.size(directory.resolve("manifest.bin")) <= maxFileBytes;
            try (var files = Files.list(directory)) {
                for (Path file : files.toList()) {
                    if (file.getFileName().toString().startsWith("chunk-")
                            && file.getFileName().toString().endsWith(".bin")) {
                        chunks++;
                        withinLimit &= Files.size(file) <= maxFileBytes;
                    }
                }
            }
            System.out.println("Test 2: " + (large.equals(split.get("large"))
                    && chunks > 1 && withinLimit)); // true

            // Test 3: Overwrite and delete are reflected in the next saved generation.
            split.put("name", "Jane");
            split.delete("line,\nkey");
            split.save();
            DurableKVStore updated = new DurableKVStore(directory, maxFileBytes);
            System.out.println("Test 3: " + ("Jane".equals(updated.get("name"))
                    && updated.get("line,\nkey") == null)); // true

            // Test 4: Changes made after the last save do not survive a reopen.
            updated.put("unsaved", "temporary");
            DurableKVStore lastSaved = new DurableKVStore(directory, maxFileBytes);
            System.out.println("Test 4: " + (lastSaved.get("unsaved") == null)); // true

            // Test 5: Corrupting an active chunk must make restore fail, not return partial data.
            Path chunk;
            try (var files = Files.list(directory)) {
                chunk = files.filter(p -> p.getFileName().toString().endsWith(".bin")
                        && p.getFileName().toString().startsWith("chunk-"))
                        .findFirst().orElseThrow();
            }
            byte[] damaged = Files.readAllBytes(chunk);
            damaged[0] ^= 1;
            Files.write(chunk, damaged);
            boolean rejected = false;
            try { new DurableKVStore(directory, maxFileBytes); }
            catch (IOException expected) { rejected = true; }
            System.out.println("Test 5: " + rejected); // true
        } finally {
            try (var files = Files.list(directory)) {
                for (Path file : files.toList()) Files.deleteIfExists(file);
            }
            Files.deleteIfExists(directory);
        }
    }
}
```

文件发布辅助方法先把内容强制刷盘，再发起原子重命名。如果文件系统不支持 `ATOMIC_MOVE`，`save()` 会直接失败，而不会偷偷削弱恢复契约。示例里的 `1,024` 只出现在测试代码里，调用方可以传入其他受支持的 `maxFileBytes`。

## Python 实现

保存为 `durable_kv_store.py`，使用 Python 3.10 或更高版本运行。Python 与 Java 版本使用完全相同的大端序编码和清单布局。`os.replace` 只在所有新分块落盘完成后才替换清单，目录本身需要位于同一个文件系统中。

```python
import os
import struct
import tempfile
import uuid
import zlib
from pathlib import Path


class DurableKVStore:
    MANIFEST = struct.Struct(">4sI16sIIQI")
    MAX_INT32 = (1 << 31) - 1

    def __init__(self, directory: str | Path, max_file_bytes: int):
        if not isinstance(max_file_bytes, int) or not (
            self.MANIFEST.size <= max_file_bytes <= self.MAX_INT32
        ):
            raise ValueError("Invalid file limit")
        self.directory = Path(directory)
        self.max_file_bytes = max_file_bytes
        self.directory.mkdir(parents=True, exist_ok=True)
        self.values: dict[str, str] = {}
        self.restore()

    def put(self, key: str, value: str) -> None:
        if not isinstance(key, str) or not isinstance(value, str):
            raise TypeError("Keys and values must be strings")
        self.values[key] = value

    def get(self, key: str) -> str | None:
        return self.values.get(key)

    def delete(self, key: str) -> None:
        self.values.pop(key, None)

    def save(self) -> None:
        # The custom snapshot uses byte lengths, never delimiters or character counts.
        if len(self.values) > self.MAX_INT32:
            raise ValueError("Too many entries")
        snapshot = bytearray(b"KVS1")
        snapshot.extend(struct.pack(">I", len(self.values)))
        for key, value in self.values.items():
            for text in (key, value):
                encoded = text.encode("utf-8")
                if len(encoded) > self.MAX_INT32:
                    raise ValueError("String is too large")
                snapshot.extend(struct.pack(">I", len(encoded)))
                snapshot.extend(encoded)
        if len(snapshot) > self.MAX_INT32:
            raise ValueError("Snapshot is too large for this in-memory implementation")

        # Write a new generation; an old manifest never points at these partial files.
        generation = uuid.uuid4().bytes
        name = generation.hex()
        count = (len(snapshot) + self.max_file_bytes - 1) // self.max_file_bytes
        for index in range(count):
            start = index * self.max_file_bytes
            chunk = memoryview(snapshot)[start : start + self.max_file_bytes]
            final = self.directory / f"chunk-{name}-{index:08d}.bin"
            self._publish(final.with_name(final.name + ".tmp"), final, chunk)

        manifest = self.MANIFEST.pack(
            b"KVM1", 1, generation, self.max_file_bytes,
            count, len(snapshot), zlib.crc32(snapshot),
        )
        final = self.directory / "manifest.bin"
        self._publish(self.directory / "manifest.bin.tmp", final, manifest)

        # Old chunks and abandoned temporary files are no longer referenced.
        prefix = f"chunk-{name}-"
        for file in self.directory.glob("chunk-*"):
            if not file.name.startswith(prefix) or file.name.endswith(".tmp"):
                try:
                    file.unlink()
                except OSError:
                    pass  # Cleanup can be retried after a later save.

    def restore(self) -> None:
        manifest_path = self.directory / "manifest.bin"
        if not manifest_path.exists():
            self.values = {}
            return

        raw = manifest_path.read_bytes()
        if len(raw) != self.MANIFEST.size:
            raise ValueError("Invalid manifest size")
        magic, version, generation, saved_limit, count, total, expected_crc = (
            self.MANIFEST.unpack(raw)
        )
        if (magic != b"KVM1" or version != 1 or saved_limit != self.max_file_bytes
                or total < 8 or total > self.MAX_INT32
                or count != (total + saved_limit - 1) // saved_limit):
            raise ValueError("Invalid manifest values or file limit")

        # Read only the chunks named by the manifest, in their original byte order.
        parts = []
        remaining = total
        for index in range(count):
            file = self.directory / f"chunk-{generation.hex()}-{index:08d}.bin"
            chunk = file.read_bytes()
            expected = min(saved_limit, remaining)
            if len(chunk) != expected:
                raise ValueError("Invalid chunk size")
            parts.append(chunk)
            remaining -= len(chunk)
        snapshot = b"".join(parts)
        if zlib.crc32(snapshot) != expected_crc:
            raise ValueError("Snapshot checksum mismatch")

        # Parse into a separate dictionary so failure cannot expose partial state.
        if snapshot[:4] != b"KVS1":
            raise ValueError("Unknown snapshot format")
        entries = struct.unpack_from(">I", snapshot, 4)[0]
        if entries > (len(snapshot) - 8) // 8:
            raise ValueError("Invalid entry count")
        restored = {}
        position = 8
        for _ in range(entries):
            key, position = self._read_string(snapshot, position)
            value, position = self._read_string(snapshot, position)
            if key in restored:
                raise ValueError("Duplicate key")
            restored[key] = value
        if position != len(snapshot):
            raise ValueError("Trailing snapshot bytes")
        self.values = restored

    @staticmethod
    def _read_string(snapshot: bytes, position: int) -> tuple[str, int]:
        if position + 4 > len(snapshot):
            raise ValueError("Truncated string length")
        length = struct.unpack_from(">I", snapshot, position)[0]
        position += 4
        if length > len(snapshot) - position:
            raise ValueError("Invalid string length")
        text = snapshot[position : position + length].decode("utf-8")
        return text, position + length

    @staticmethod
    def _publish(temp: Path, final: Path, data: bytes | memoryview) -> None:
        with temp.open("wb") as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        os.replace(temp, final)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="durable-kv-") as root:
        max_file_bytes = 1024  # Example input, not an algorithm constant.

        # Test 1: Ordinary, empty, delimiter-containing, and Unicode strings survive reopen.
        first = DurableKVStore(root, max_file_bytes)
        first.put("name", "John:Doe")
        first.put("line,\nkey", "snow: 雪 and 🙂")
        first.put("", "")
        first.save()
        reopened = DurableKVStore(root, max_file_bytes)
        print("Test 1:", reopened.get("name") == "John:Doe"
              and reopened.get("line,\nkey") == "snow: 雪 and 🙂"
              and reopened.get("") == "")  # True

        # Test 2: A large value spans files; every file stays within the input limit.
        large = "🙂" * max_file_bytes
        reopened.put("large", large)
        reopened.save()
        split = DurableKVStore(root, max_file_bytes)
        chunks = list(Path(root).glob("chunk-*.bin"))
        within_limit = all(file.stat().st_size <= max_file_bytes for file in chunks)
        within_limit &= (Path(root) / "manifest.bin").stat().st_size <= max_file_bytes
        print("Test 2:", split.get("large") == large
              and len(chunks) > 1 and within_limit)  # True

        # Test 3: An overwrite and deletion persist in the next generation.
        split.put("name", "Jane")
        split.delete("line,\nkey")
        split.save()
        updated = DurableKVStore(root, max_file_bytes)
        print("Test 3:", updated.get("name") == "Jane"
              and updated.get("line,\nkey") is None)  # True

        # Test 4: Changes made after the last save do not survive a reopen.
        updated.put("unsaved", "temporary")
        last_saved = DurableKVStore(root, max_file_bytes)
        print("Test 4:", last_saved.get("unsaved") is None)  # True

        # Test 5: A damaged active chunk is rejected instead of partially restored.
        chunk = next(Path(root).glob("chunk-*.bin"))
        damaged = bytearray(chunk.read_bytes())
        damaged[0] ^= 1
        chunk.write_bytes(damaged)
        try:
            DurableKVStore(root, max_file_bytes)
            rejected = False
        except (OSError, ValueError):
            rejected = True
        print("Test 5:", rejected)  # True
```

## 复杂度与边界讨论

设 `S` 为快照总字节数（包含长度前缀），`C` 为单文件字节上限。数据文件总数为 `F = ceil(S/C)`。在内存哈希表中，`put`、`get` 和 `delete` 均为**平均 O(1) 时间**。`save` 和 `restore` 为 **O(S + F) 时间**，涵盖序列化、磁盘 I/O 与逐文件开销；由于每个文件至少含 1 字节，在固定上限下就是 O(S)。对全量快照而言，这已经达到时间最优：保存时每个字节都必须写出，恢复时每个字节都必须读回。两份实现都使用 **O(S) 辅助内存**来拼装整份二进制快照；在保存过程中，新旧两代分块还会临时多占 O(S) 磁盘空间。

如果面试官提出严格的内存限制，可以把同一套长度前缀格式改成流式分块读写，而不在内存里先拼完整块数据。这样快照缓冲区可以降到 O(C) 加上单次编码的最大字符串长度，代价是代码和错误处理会变长，而磁盘格式和“最后提交清单”的规则保持不变。如果要求 `put()` 本身就立即持久化，纯快照接口就不够了：需要引入预写日志（write-ahead log，WAL），或在每次写入时同步保存并讨论写放大代价。如果规定记录*不能*跨文件，则应按顺序切到下一个文件（通常称为 next-fit），拒绝或单独处理大于 `C` 的记录，并重新定义单文件解析格式；除非题目明确允许回填复用到更早的文件，否则不要生搬硬套 first-fit 或 best-fit。
