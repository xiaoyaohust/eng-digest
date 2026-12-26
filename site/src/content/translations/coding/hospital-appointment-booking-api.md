---
title: "医院预约 API"
description: "每个医生每天只用一个计数器，就能订到最早的空位。讲清楚如何跨 POST 请求保留状态、并发时如何避免重复预约，附 Java 和 Python 解法。"
lang: zh-CN
draft: false
socialImage:
  src: "/social/hospital-appointment-booking-api.zh-CN.png"
  alt: "医院预约 API。一天的时间格里前三格已被预约，游标停在 slot 3。"
  width: 1200
  height: 630
---

患者想预约某位医生某一天最早的空位。服务要选出这个时间段，记住它已经被占用，再给下一个请求分配另一个时间段。“选”这一步只要一行代码。面试主要考的是两次调用之间保存什么，以及两位患者同时发来请求时会发生什么。

## 题目

为一家有 1,000 名医生的医院设计 API。每位医生的工作时间是上午 9:00 到下午 5:00，一天按 15 分钟划分成若干个预约时间段（slot）。

给定医生和日期，API 需要做到：

1. 为这位医生在这一天预订最早可用的 slot。
2. 返回订到的时间段。如果当天已经约满，返回错误。
3. 跨调用保留状态。一次 `POST` 请求订走的 slot，对之后的所有请求来说都是已占用。

例如，对医生 `D0001` 在 2026 年 3 月 2 日（周一）连续调用三次，依次得到 09:00 到 09:15、09:15 到 09:30、09:30 到 09:45。换一位医生，或者同一位医生换一天，都重新从 09:00 开始。

## API 契约

一个接口就够了：`POST /appointments/book-first-available`。请求里写明医生和日期：

```json
{
  "doctorId": "D0001",
  "date": "2026-03-02"
}
```

成功的响应描述订到的 slot。`slotIndex` 从上班时间开始，由 0 往后数：

```json
{
  "doctorId": "D0001",
  "date": "2026-03-02",
  "slotIndex": 0,
  "startTime": "09:00",
  "endTime": "09:15"
}
```

失败的响应带有一个给程序判断的错误码，和一段给人看的说明：

```json
{
  "error": "NO_AVAILABILITY",
  "message": "No available slot for doctor D0001 on 2026-03-02"
}
```

下面的求解类把这些结果作为返回值。外面再包一层很薄的 HTTP controller，负责解析 JSON、调用求解类，并把每种结果对应到状态码：

<div class="table-scroll" role="region" aria-label="处理结果与 HTTP 状态码" tabindex="0">

| 结果 | HTTP 状态码 | 原因 |
| --- | --- | --- |
| 预约成功 | `201 Created` | 这次调用创建了一条预约。 |
| `INVALID_REQUEST` | `400 Bad Request` | 缺少医生 ID 或日期。 |
| `UNKNOWN_DOCTOR` | `404 Not Found` | 医院名单里没有这位医生。 |
| `NO_AVAILABILITY` | `409 Conflict` | 请求本身有效，但当天已经约满。 |

</div>

也有团队在约满时返回 `200 OK`，再把错误写进响应体，因为约满是正常的业务结果。只要所有客户端都清楚约定，两种做法都可行。本文采用 `409`，这样监控系统和客户端库不用读响应体，就能区分预约成功和被拒绝。

接口使用 `POST`，因为每次调用都会改变状态。同一个请求发送两次会订走两个 slot，所以客户端和代理不能像重复发送 `GET` 那样随意重发它。

**跨调用保留状态。** 在 coding 面试里，状态就是内存中的一个 map，它属于一个长期存活的服务对象，所有请求都必须访问同一个对象。如果 controller 每次请求都新建一个服务对象，那么每位患者都会得到 09:00。内存中的状态在重启后会丢失，也无法在多台服务器之间共享，所以生产版本会把同样的状态放进数据库。这时由 `(doctor_id, date, slot_index)` 上的唯一约束和事务，来承担这里由锁完成的工作。

## 用题目给定的数字求解

先看题目里的数字。从 9:00 到 17:00 是 480 分钟，480 / 15 得到每位医生每天 32 个 slot。第 `i` 个 slot 在 9:00 之后 `i * 15` 分钟开始，所以只需要保存下标，具体时间可以在生成响应时再计算。

<figure>
  <a href="/images/coding/hospital-appointment-booking-api/slot-map-zh.svg" title="查看原图"><img src="/images/coding/hospital-appointment-booking-api/slot-map-zh.svg" width="640" height="700" loading="lazy" decoding="async" alt="32 个 slot 组成的网格，从 9:00 到 16:00 每小时一行，每行四个 slot。每格写有 slot 下标和开始时间，从 09:00 的 slot 0 到 16:45 的 slot 31。slot 0、1、2 已被预约。游标 nextSlot 指向 09:45 的 slot 3。slot 4 到 31 空闲。下方给出公式：开始时间等于 workStart 加上 slotIndex 乘以 slotMinutes，所以 slot 3 的开始时间是 09:00 加 45 分钟，即 09:45。" /></a>
  <figcaption>图 1. 一位医生完成三次预约后的一天。下标决定开始时间，游标之前的 slot 全部已被占用。</figcaption>
</figure>

在恰好 32 个 slot 的前提下，有三种很小的表示方法：

- **`boolean[32]`。** 扫描到第一个 `false`，把它改成 `true`。最多扫描 32 步，是一个常数。
- **用一个 32 位 `int` 做 bitmask。** 第 `i` 位是 1，表示 slot `i` 已被占用。最早的空位就是最低的那个 0，用 `Integer.numberOfTrailingZeros(~mask)` 可以直接找到。所有位都是 1 时它返回 32，表示当天约满。
- **一个计数器 `nextSlot`。** 它从 0 开始，只增不减。每次预约取走当前值，再加一。到达 32 时，当天约满。

计数器能够成立，靠的是题目里的一个细节：唯一的操作是“预订最早可用的 slot”。slot 按顺序发放，发出去就不会退回来，所以已占用的 slot 永远是 `0` 到 `nextSlot - 1`。一个数字就描述了一整天，不需要扫描任何东西。

bitmask 用在这道题上很巧妙，但它要求一天最多 32 个 slot。如果每格 10 分钟，八小时就有 48 个 slot，而 Java 里的 `1 << 32` 会绕回到 `1 << 0`。代码会标记错误的 slot，而且不报任何错。

## 从固定数字到通用解

程序里不应该出现 `1000`、`9:00`、`17:00`、`15` 或 `32`。它们全部变成构造参数，或者由构造参数计算出来：

<div class="table-scroll" role="region" aria-label="从固定数字到参数" tabindex="0">

| 题目中的数字 | 通用解中的表示 |
| --- | --- |
| 上午 9:00 | 参数 `workStart` |
| 下午 5:00 | 参数 `workEnd` |
| 15 分钟 | 参数 `slotMinutes` |
| 1,000 名医生 | `validDoctorIds`，可选的 ID 集合 |
| 32 个 slot | `totalSlots = totalWorkMinutes / slotMinutes`，在构造函数里计算一次 |

</div>

这家医院的具体数字只出现在 `main` 里，也就是测试创建对象的地方。一家 10:00 到 11:00 营业、每格 20 分钟的诊所，只是用另一组参数创建的另一个对象，求解代码完全不变。

## 数据结构与加锁

**状态。** 用一个 map 从 `(doctorId, date)` 映射到 `DaySchedule`，而 `DaySchedule` 里只有一个整数 `nextSlot`。某位医生某一天第一次被预约时，才创建对应的条目。不需要提前为 1,000 名医生准备好一年中的每一天。

**预约。** 每次调用分四步：

1. 校验请求。
2. 查找或创建这位医生这一天的 `DaySchedule`。
3. 锁住这个 schedule，如果 `nextSlot` 小于 `totalSlots`，就取走它并加一。
4. 把 slot 下标换算成开始和结束时间。

**为什么需要锁。** 第 3 步要读一个数、做比较、再写回去。没有锁的话，两个线程可能都读到 3，于是都返回 slot 3。两位患者拿到了同一个时间段，而且两个请求都没有报错。

**锁放在哪里。** 给整个服务加一把锁也是正确的，但预约一位医生时就要等待所有其他医生的预约。两次调用只有在医生和日期都相同时才会冲突，所以每个 `DaySchedule` 各有一把锁。

<figure>
  <a href="/images/coding/hospital-appointment-booking-api/request-flow-zh.svg" title="查看原图"><img src="/images/coding/hospital-appointment-booking-api/request-flow-zh.svg" width="640" height="690" loading="lazy" decoding="async" alt="三个 POST 请求同时到达。请求 A 和 B 预约医生 D0001 的 2026-03-02，请求 C 预约医生 D0002 的同一天。三个请求都在以医生和日期为键的并发 map 中查找。A 和 B 找到同一个 DaySchedule，锁让它们逐个进入，nextSlot 从 0 变成 1 再变成 2。C 找到另一个 DaySchedule，它有自己的锁，nextSlot 从 0 变成 1。响应分别是 A 得到 09:00 的 slot 0，B 得到 09:15 的 slot 1，C 得到 09:00 的 slot 0。" /></a>
  <figcaption>图 2. 请求 A 和 B 共用一个 schedule，需要排队。请求 C 的键不同，不用等它们。如果 B 先拿到锁，A 和 B 的 slot 就会互换。</figcaption>
</figure>

创建 map 条目这一步也必须是原子的。如果两个线程为同一个键各建了一个 `DaySchedule`，它们锁住的就是各自的副本，结果都返回 slot 0。在 Java 里，`ConcurrentHashMap.computeIfAbsent` 保证每个键最多创建一次。在 Python 里，用一把只持有很短时间的注册表锁保护查找和插入，并在开始预约之前释放。

Python 的全局解释器锁（GIL）代替不了这些锁。线程可能在读出 `next_slot` 之后、写回之前被暂停。

### 什么时候换别的结构

对题目要求的操作来说，计数器是最合适的选择。一旦 slot 可以退回，或者可以不按顺序占用，它就不够用了：

<div class="table-scroll" role="region" aria-label="几种 slot 结构的对比" tabindex="0">

| 结构 | 预订最早空位 | 每天占用空间 | 适用场景 |
| --- | --- | --- | --- |
| `nextSlot` 计数器 | `O(1)` | `O(1)` | slot 只按顺序预约。 |
| `boolean[S]` 加扫描 | `O(S)` | `O(S)` | slot 可以取消或按时间挑选，且 `S` 较小。 |
| `BitSet` 的 `nextClearBit` | `O(S / 64)` | `O(S / 64)` 个字 | 需求同上，但每天的 slot 很多。 |
| 计数器加已取消 slot 的最小堆 | `O(log S)` | 最坏 `O(S)` | slot 可以取消，但不能按时间挑选。 |

</div>

这里的 `S` 是一天的 slot 数量。

## 边界情况与特殊输入

题目有几种情况没有写明。先讲清楚默认实现哪一种，再说明换一种理解时代码怎么改。

**有哪些医生。** **Case A（默认）：** 构造函数接收一个可选的合法医生 ID 集合。传入集合时，不在其中的 ID 返回 `UNKNOWN_DOCTOR`。传入 null 或空集合时，任何非空白的 ID 都接受，适合医生信息由其他系统提供的服务。**Case B：** 如果要求每个请求都必须命中已注册的 1,000 名医生，就把集合设为必填，并在构造函数里拒绝空集合。这样也能防止拼错的 ID 在 map 里创建条目。

**工作时长不能整除。** 9:00 到 17:10 的班次，在最后一个 15 分钟的 slot 之后还剩 10 分钟。**Case A（默认）：** 向下取整，只提供完整的 slot，所以最后一个预约在 17:00 结束。**Case B：** 把零头当作配置错误，当 `totalWorkMinutes % slotMinutes` 不为零时在构造函数里抛出异常。

**日期已经过去，或者当天已经开始上班。** **Case A（默认）：** 把服务当作单纯的日历，任何日期都从 `workStart` 开始分配，所以同样的调用总是得到同样的结果。**Case B：** 注入一个 `Clock`，拒绝过去的日期，并跳过已经开始的 slot。计数器仍然适用。为当天预约之前，先把 `nextSlot` 提高到第一个尚未开始的 slot。读取时间时要用医院所在的时区。

**取消预约，或者指定时间。** **Case A（默认）：** 题目只要求预订最早可用的 slot，一个计数器就够了。**Case B：** 要增加 `cancel(doctorId, date, slotIndex)`，可以把取消的 slot 放进最小堆。每个取消的 slot 都早于 `nextSlot`，所以预约时先从堆里取最小值，堆为空时才使用计数器。两种操作都是 `O(log S)`。还要记录哪些 slot 当前处于已预约状态，因为同一个 slot 取消两次会在堆里出现两次，最后被两位患者同时订走。如果患者可以指定时间，计数器之后的 slot 也可能被占用，这时用 `boolean[]`、`BitSet`，或者保存空闲 slot 的 `TreeSet` 会更简单。

**多台服务器与重复请求。** **Case A（默认）：** 单个进程内，每个医生和日期一把锁，同一个 slot 不会被订走两次。**Case B：** 有多台服务器时，一个进程里的锁管不住另一个进程，应该由数据库来裁决。可以在事务里锁住这位医生这一天对应的行，也可以在唯一约束下插入下一个 slot，插入失败就重试。重复请求是另一个问题。如果响应丢失，客户端重试，就会多订一个 slot。客户端可以带上 `Idempotency-Key` 请求头，服务器按这个键保存第一次的响应，之后的重复请求都返回同一个结果。

**非法配置。** 构造函数会拒绝不晚于 `workStart` 的 `workEnd`、小于或等于零的 `slotMinutes`，以及比整个班次还长的 slot。22:00 到 06:00 这样的跨午夜班次属于第一种，恰好在午夜结束的班次也一样，因为午夜存成 00:00。要支持它们，就得保存班次的总分钟数，并确定午夜之后的 slot 算哪一天。

**非法请求。** `doctorId` 为空白或缺少 `date` 时，返回 `INVALID_REQUEST`。校验发生在查找 map 之前，所以错误的请求不会留下任何条目。

**休息日。** 题目没有提到周末或节假日，所以每一天都可以预约。实际的医院会从日历中读取工作日，并在校验阶段检查。

## Java 解法

保存为 `HospitalAppointmentService.java`，用 Java 17 或更高版本运行 `javac HospitalAppointmentService.java && java HospitalAppointmentService`。求解类只有一个构造函数和一个方法 `bookFirstAvailable`。需要加锁的步骤是 `DaySchedule.bookNext`。两个 record 只用来承载数据。

```java
import java.time.Duration;
import java.time.LocalDate;
import java.time.LocalTime;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.Callable;
import java.util.concurrent.ConcurrentHashMap;
import java.util.concurrent.ConcurrentMap;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;

public class HospitalAppointmentService {
    record DoctorDateKey(String doctorId, LocalDate date) {}

    // State for one doctor on one date: every slot before nextSlot is taken.
    static final class DaySchedule {
        private int nextSlot = 0;

        // Takes the earliest free slot and returns its index, or -1 when the day is full.
        synchronized int bookNext(int totalSlots) {
            return nextSlot < totalSlots ? nextSlot++ : -1;
        }
    }

    // Holds either a booked slot or an error code with a message.
    public record BookingResponse(String doctorId, LocalDate date, Integer slotIndex,
                                  LocalTime startTime, LocalTime endTime,
                                  String error, String message) {
        static BookingResponse failure(String doctorId, LocalDate date, String error, String message) {
            return new BookingResponse(doctorId, date, null, null, null, error, message);
        }

        @Override
        public String toString() {
            return error != null ? error + ": " + message
                    : doctorId + " " + date + " slot " + slotIndex + " " + startTime + "-" + endTime;
        }
    }

    private final LocalTime workStart;
    private final int slotMinutes;
    private final int totalSlots;
    private final Set<String> validDoctorIds; // Empty means any doctor ID is accepted.
    private final ConcurrentMap<DoctorDateKey, DaySchedule> schedules = new ConcurrentHashMap<>();

    public HospitalAppointmentService(LocalTime workStart, LocalTime workEnd, int slotMinutes,
                                      Set<String> validDoctorIds) {
        // --- Validate the configuration ---
        if (workStart == null || workEnd == null || !workEnd.isAfter(workStart)) {
            throw new IllegalArgumentException("workEnd must be after workStart on the same day");
        }
        if (slotMinutes <= 0) {
            throw new IllegalArgumentException("slotMinutes must be positive");
        }

        // --- Derive the number of complete slots; a leftover shorter than one slot is dropped ---
        this.totalSlots = (int) (Duration.between(workStart, workEnd).toMinutes() / slotMinutes);
        if (totalSlots == 0) {
            throw new IllegalArgumentException("the shift is shorter than one slot");
        }
        this.workStart = workStart;
        this.slotMinutes = slotMinutes;
        this.validDoctorIds = validDoctorIds == null ? Set.of() : Set.copyOf(validDoctorIds);
    }

    public BookingResponse bookFirstAvailable(String doctorId, LocalDate date) {
        // --- Validate the request ---
        if (doctorId == null || doctorId.isBlank() || date == null) {
            return BookingResponse.failure(doctorId, date, "INVALID_REQUEST",
                    "doctorId and date are required");
        }
        if (!validDoctorIds.isEmpty() && !validDoctorIds.contains(doctorId)) {
            return BookingResponse.failure(doctorId, date, "UNKNOWN_DOCTOR",
                    "Doctor " + doctorId + " does not exist");
        }

        // --- Find or create the schedule for this doctor and date ---
        DaySchedule schedule = schedules.computeIfAbsent(
                new DoctorDateKey(doctorId, date), key -> new DaySchedule());

        // --- Book the earliest slot under that schedule's own lock ---
        int slotIndex = schedule.bookNext(totalSlots);
        if (slotIndex < 0) {
            return BookingResponse.failure(doctorId, date, "NO_AVAILABILITY",
                    "No available slot for doctor " + doctorId + " on " + date);
        }

        // --- Convert the slot index to clock times and build the response ---
        LocalTime startTime = workStart.plusMinutes((long) slotIndex * slotMinutes);
        return new BookingResponse(doctorId, date, slotIndex, startTime,
                startTime.plusMinutes(slotMinutes), null, null);
    }

    public static void main(String[] args) throws Exception {
        // The hospital from the prompt: 1,000 doctors, 09:00 to 17:00, 15-minute slots.
        Set<String> doctorIds = new HashSet<>();
        for (int i = 1; i <= 1000; i++) {
            doctorIds.add(String.format("D%04d", i));
        }
        HospitalAppointmentService hospital = new HospitalAppointmentService(
                LocalTime.of(9, 0), LocalTime.of(17, 0), 15, doctorIds);
        LocalDate monday = LocalDate.of(2026, 3, 2);
        LocalDate tuesday = LocalDate.of(2026, 3, 3);

        // Test 1: Three calls for one doctor and date return the first three slots in order.
        for (int i = 0; i < 3; i++) {
            System.out.println("Test 1: " + hospital.bookFirstAvailable("D0001", monday));
        }

        // Test 2: Another doctor or another date starts at slot 0; the first pair resumes at slot 3.
        System.out.println("Test 2a: " + hospital.bookFirstAvailable("D0002", monday));
        System.out.println("Test 2b: " + hospital.bookFirstAvailable("D0001", tuesday));
        System.out.println("Test 2c: " + hospital.bookFirstAvailable("D0001", monday));

        // Test 3: All 32 slots of one day can be booked, and call 33 finds no availability.
        List<BookingResponse> fullDay = new ArrayList<>();
        for (int i = 0; i < 33; i++) {
            fullDay.add(hospital.bookFirstAvailable("D0003", monday));
        }
        System.out.println("Test 3: call 32: " + fullDay.get(31));
        System.out.println("Test 3: call 33: " + fullDay.get(32));

        // Test 4: A different shift, slot length, and doctor list need no code change.
        HospitalAppointmentService clinic = new HospitalAppointmentService(
                LocalTime.of(10, 0), LocalTime.of(11, 0), 20, Set.of("C1", "C2"));
        for (int i = 0; i < 4; i++) {
            System.out.println("Test 4: " + clinic.bookFirstAvailable("C1", monday));
        }
        System.out.println("Test 4: " + clinic.bookFirstAvailable("D0001", monday));

        // Test 5a: A blank doctor ID or a missing date is rejected without touching any schedule.
        System.out.println("Test 5a: " + hospital.bookFirstAvailable("  ", monday));
        System.out.println("Test 5a: " + hospital.bookFirstAvailable("D0001", null));

        // Test 5b: A 40-minute shift holds two complete 15-minute slots; no doctor list is given.
        HospitalAppointmentService shortShift = new HospitalAppointmentService(
                LocalTime.of(9, 0), LocalTime.of(9, 40), 15, null);
        for (int i = 0; i < 3; i++) {
            System.out.println("Test 5b: " + shortShift.bookFirstAvailable("ANY", monday));
        }

        // Test 5c: An overnight shift, a zero slot length, and an oversized slot are all rejected.
        // Each row holds a start hour, an end hour, and slot minutes.
        int[][] badConfigs = {{22, 6, 15}, {9, 17, 0}, {9, 10, 90}};
        for (int[] config : badConfigs) {
            try {
                new HospitalAppointmentService(
                        LocalTime.of(config[0], 0), LocalTime.of(config[1], 0), config[2], null);
            } catch (IllegalArgumentException error) {
                System.out.println("Test 5c: " + error.getMessage());
            }
        }

        // Test 6: 100 concurrent calls for one doctor and date book each of the 32 slots once.
        ExecutorService pool = Executors.newFixedThreadPool(16);
        List<Callable<BookingResponse>> calls = new ArrayList<>();
        for (int i = 0; i < 100; i++) {
            calls.add(() -> hospital.bookFirstAvailable("D0004", monday));
        }
        int booked = 0;
        int rejected = 0;
        Set<Integer> distinctSlots = new HashSet<>();
        for (Future<BookingResponse> future : pool.invokeAll(calls)) {
            BookingResponse response = future.get();
            if (response.error() == null) {
                booked++;
                distinctSlots.add(response.slotIndex());
            } else if (response.error().equals("NO_AVAILABILITY")) {
                rejected++;
            }
        }
        pool.shutdown();
        System.out.println("Test 6: booked=" + booked + " distinct=" + distinctSlots.size()
                + " rejected=" + rejected);
    }
}
```

`bookNext` 先返回 `nextSlot` 的旧值，再把它加一。两件事都在同一个 `synchronized` 方法里完成，其他线程无法插到中间。record `DoctorDateKey` 的 `equals` 和 `hashCode` 由编译器生成，所以医生和日期都相同的两个键会找到同一个条目。

## Python 解法

保存为 `hospital_appointment_service.py`，用 Python 3.10 或更高版本运行 `python3 hospital_appointment_service.py`。它的结构、测试和输出格式都与 Java 版相同。

```python
from collections.abc import Collection
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from threading import Lock


class DaySchedule:
    """State for one doctor on one date: every slot before next_slot is taken."""

    def __init__(self) -> None:
        self.next_slot = 0
        self.lock = Lock()

    def book_next(self, total_slots: int) -> int | None:
        """Take the earliest free slot and return its index, or None when the day is full."""
        with self.lock:
            if self.next_slot >= total_slots:
                return None
            slot_index = self.next_slot
            self.next_slot += 1
            return slot_index


@dataclass(frozen=True)
class BookingResponse:
    """Holds either a booked slot or an error code with a message."""
    doctor_id: str | None
    day: date | None
    slot_index: int | None = None
    start_time: time | None = None
    end_time: time | None = None
    error: str | None = None
    message: str | None = None

    def __str__(self) -> str:
        if self.error is not None:
            return f"{self.error}: {self.message}"
        return (f"{self.doctor_id} {self.day} slot {self.slot_index} "
                f"{self.start_time:%H:%M}-{self.end_time:%H:%M}")


class HospitalAppointmentService:
    def __init__(self, work_start: time, work_end: time, slot_minutes: int,
                 valid_doctor_ids: Collection[str] | None = None) -> None:
        # --- Validate the configuration ---
        if work_start is None or work_end is None or work_end <= work_start:
            raise ValueError("workEnd must be after workStart on the same day")
        if slot_minutes <= 0:
            raise ValueError("slotMinutes must be positive")

        # --- Derive the number of complete slots; a leftover shorter than one slot is dropped ---
        shift = datetime.combine(date.min, work_end) - datetime.combine(date.min, work_start)
        self.total_slots = shift // timedelta(minutes=slot_minutes)
        if self.total_slots == 0:
            raise ValueError("the shift is shorter than one slot")
        self.work_start = work_start
        self.slot_length = timedelta(minutes=slot_minutes)
        self.valid_doctor_ids = frozenset(valid_doctor_ids or ())  # Empty accepts any doctor ID.
        self.schedules: dict[tuple[str, date], DaySchedule] = {}
        self.registry_lock = Lock()

    def book_first_available(self, doctor_id: str | None, day: date | None) -> BookingResponse:
        # --- Validate the request ---
        if doctor_id is None or not doctor_id.strip() or day is None:
            return BookingResponse(doctor_id, day, error="INVALID_REQUEST",
                                   message="doctorId and date are required")
        if self.valid_doctor_ids and doctor_id not in self.valid_doctor_ids:
            return BookingResponse(doctor_id, day, error="UNKNOWN_DOCTOR",
                                   message=f"Doctor {doctor_id} does not exist")

        # --- Find or create the schedule for this doctor and date ---
        key = (doctor_id, day)
        with self.registry_lock:
            if key not in self.schedules:
                self.schedules[key] = DaySchedule()
            schedule = self.schedules[key]

        # --- Book the earliest slot under that schedule's own lock ---
        slot_index = schedule.book_next(self.total_slots)
        if slot_index is None:
            return BookingResponse(doctor_id, day, error="NO_AVAILABILITY",
                                   message=f"No available slot for doctor {doctor_id} on {day}")

        # --- Convert the slot index to clock times and build the response ---
        start = datetime.combine(day, self.work_start) + slot_index * self.slot_length
        return BookingResponse(doctor_id, day, slot_index, start.time(),
                               (start + self.slot_length).time())


if __name__ == "__main__":
    # The hospital from the prompt: 1,000 doctors, 09:00 to 17:00, 15-minute slots.
    doctor_ids = {f"D{i:04d}" for i in range(1, 1001)}
    hospital = HospitalAppointmentService(time(9, 0), time(17, 0), 15, doctor_ids)
    monday = date(2026, 3, 2)
    tuesday = date(2026, 3, 3)

    # Test 1: Three calls for one doctor and date return the first three slots in order.
    for _ in range(3):
        print("Test 1:", hospital.book_first_available("D0001", monday))

    # Test 2: Another doctor or another date starts at slot 0; the first pair resumes at slot 3.
    print("Test 2a:", hospital.book_first_available("D0002", monday))
    print("Test 2b:", hospital.book_first_available("D0001", tuesday))
    print("Test 2c:", hospital.book_first_available("D0001", monday))

    # Test 3: All 32 slots of one day can be booked, and call 33 finds no availability.
    full_day = [hospital.book_first_available("D0003", monday) for _ in range(33)]
    print("Test 3: call 32:", full_day[31])
    print("Test 3: call 33:", full_day[32])

    # Test 4: A different shift, slot length, and doctor list need no code change.
    clinic = HospitalAppointmentService(time(10, 0), time(11, 0), 20, {"C1", "C2"})
    for _ in range(4):
        print("Test 4:", clinic.book_first_available("C1", monday))
    print("Test 4:", clinic.book_first_available("D0001", monday))

    # Test 5a: A blank doctor ID or a missing date is rejected without touching any schedule.
    print("Test 5a:", hospital.book_first_available("  ", monday))
    print("Test 5a:", hospital.book_first_available("D0001", None))

    # Test 5b: A 40-minute shift holds two complete 15-minute slots; no doctor list is given.
    short_shift = HospitalAppointmentService(time(9, 0), time(9, 40), 15)
    for _ in range(3):
        print("Test 5b:", short_shift.book_first_available("ANY", monday))

    # Test 5c: An overnight shift, a zero slot length, and an oversized slot are all rejected.
    for start_hour, end_hour, slot_minutes in [(22, 6, 15), (9, 17, 0), (9, 10, 90)]:
        try:
            HospitalAppointmentService(time(start_hour), time(end_hour), slot_minutes)
        except ValueError as error:
            print("Test 5c:", error)

    # Test 6: 100 concurrent calls for one doctor and date book each of the 32 slots once.
    with ThreadPoolExecutor(max_workers=16) as pool:
        responses = list(pool.map(
            lambda _: hospital.book_first_available("D0004", monday), range(100)))
    booked = [r.slot_index for r in responses if r.error is None]
    rejected = sum(r.error == "NO_AVAILABILITY" for r in responses)
    print(f"Test 6: booked={len(booked)} distinct={len(set(booked))} rejected={rejected}")
```

有两个细节是 Python 特有的。判断约满要写成 `slot_index is None`，因为 `if not slot_index` 会把 slot 0 当作失败。另外，调用方应该传入 `date`，不要传 `datetime`。`datetime` 也能当作键，但它永远不等于普通的日期，结果同一天会出现两个 schedule。

## 核对运行输出

两个程序都已编译并运行，输出完全一致：

```text
Test 1: D0001 2026-03-02 slot 0 09:00-09:15
Test 1: D0001 2026-03-02 slot 1 09:15-09:30
Test 1: D0001 2026-03-02 slot 2 09:30-09:45
Test 2a: D0002 2026-03-02 slot 0 09:00-09:15
Test 2b: D0001 2026-03-03 slot 0 09:00-09:15
Test 2c: D0001 2026-03-02 slot 3 09:45-10:00
Test 3: call 32: D0003 2026-03-02 slot 31 16:45-17:00
Test 3: call 33: NO_AVAILABILITY: No available slot for doctor D0003 on 2026-03-02
Test 4: C1 2026-03-02 slot 0 10:00-10:20
Test 4: C1 2026-03-02 slot 1 10:20-10:40
Test 4: C1 2026-03-02 slot 2 10:40-11:00
Test 4: NO_AVAILABILITY: No available slot for doctor C1 on 2026-03-02
Test 4: UNKNOWN_DOCTOR: Doctor D0001 does not exist
Test 5a: INVALID_REQUEST: doctorId and date are required
Test 5a: INVALID_REQUEST: doctorId and date are required
Test 5b: ANY 2026-03-02 slot 0 09:00-09:15
Test 5b: ANY 2026-03-02 slot 1 09:15-09:30
Test 5b: NO_AVAILABILITY: No available slot for doctor ANY on 2026-03-02
Test 5c: workEnd must be after workStart on the same day
Test 5c: slotMinutes must be positive
Test 5c: the shift is shorter than one slot
Test 6: booked=32 distinct=32 rejected=68
```

- 测试 1 与题目中的例子一致。
- 测试 2 说明不同医生、不同日期互不影响。测试 2c 返回 slot 3，说明测试 1 的状态保留了下来。
- 测试 3 约满一天。第 32 次调用得到最后一个 slot，17:00 结束，第 33 次得到错误。
- 测试 4 换了班次、slot 长度和医生名单，求解代码没有任何改动。
- 测试 5 覆盖非法请求、不能整除的班次和非法配置。
- 测试 6 用 16 个线程发出 100 次调用。恰好 32 次成功，slot 各不相同，另外 68 次被拒绝。

并发测试只能发现 bug，不能证明没有 bug，因为出错的时机未必在这一次运行中出现。正确性由前面的推理保证：`nextSlot` 的每次读写都在对应 schedule 的锁内进行。

## 时间和空间复杂度

先定义三个变量：

- `S` 是一位医生一天的 slot 数量，即 `(workEnd - workStart) / slotMinutes` 向下取整。
- `K` 是收到过有效预约请求的 `(doctorId, date)` 组合数量。
- `M` 是 `validDoctorIds` 中的 ID 数量，没有名单时为 0。

**时间。**

- 调用一次 `bookFirstAvailable` 平均是 `O(1)`。它查一次集合、查一次 map、做一次比较和一次加一，再做少量时间运算，都与 `S`、`K`、`M` 无关。之所以说“平均”，是因为用到了哈希。
- 如果改成扫描 `boolean[S]`，一次调用是 `O(S)`。在固定 32 个 slot 时最多 32 步，所以也是常数。当 `S` 是参数时，差别才会显现。
- 构造函数是 `O(M)`，因为它要复制医生名单。

这些上界计算的是工作量，不包括等待时间。同一位医生同一天的调用需要排队，所以一次调用可能要等前面的调用完成。每次调用持有锁的时间，只够做一次比较和一次加一。

**空间。**

- 使用计数器时，总空间是 `O(K + M)`：每个活跃的医生和日期组合对应一个小对象，再加上医生名单。这里没有 `S`，因为约满的一天和空闲的一天都只占一个整数。
- 使用 `boolean[S]` 时，总空间是 `O(K * S + M)`，因为每个活跃的日期都要保存所有 slot。

如果 1,000 名医生在一年 365 天里每天都有预约，`K` 就是 365,000。计数器版本保存 365,000 个整数，数组版本保存 11,680,000 个 boolean。两种版本里 `K` 都会随着日期推移不断增长，所以运行多年的服务应该把过去的日期从 map 中移除，或者转存到持久化存储。
