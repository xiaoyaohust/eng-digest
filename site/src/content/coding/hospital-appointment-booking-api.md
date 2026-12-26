---
title: "Hospital Appointment Booking API"
description: "Book a doctor's first open slot with one counter per doctor and date, keep state across POST requests, and prevent double booking under concurrency in Java and Python."
date: 2026-12-26
difficulty: easy
patterns: [hash-map, monotonic-cursor, per-key-locking]
languages: [java, python]
tags: [api-design, hash-table, concurrency, scheduling, interview]
draft: false
socialImage:
  src: "/social/hospital-appointment-booking-api.png"
  alt: "Hospital Appointment Booking API. A day grid with the first three slots taken and the cursor on slot 3."
  width: 1200
  height: 630
---

A patient asks for the earliest opening with a given doctor on a given day. The service has to pick that slot, remember that it is gone, and give the next caller a different one. The picking part takes one line of code. The interview is mostly about what you store between calls, and what happens when two patients ask at the same moment.

## Problem statement

Design an API for a hospital with 1,000 doctors. Each doctor works from 9:00 AM to 5:00 PM, and the day is divided into 15-minute appointment slots.

Given a doctor and a date, the API must:

1. Book the first available slot for that doctor on that date.
2. Return the booked time slot, or an error if the day is full.
3. Keep its state across calls, so a slot booked by one `POST` request stays booked for every later request.

For example, three calls for doctor `D0001` on Monday, March 2, 2026 return 09:00 to 09:15, then 09:15 to 09:30, then 09:30 to 09:45. A call for another doctor, or for the same doctor on another date, starts again at 09:00.

## API contract

One endpoint is enough: `POST /appointments/book-first-available`. The request names the doctor and the date:

```json
{
  "doctorId": "D0001",
  "date": "2026-03-02"
}
```

A successful response describes the slot. `slotIndex` counts from 0 at the start of the shift:

```json
{
  "doctorId": "D0001",
  "date": "2026-03-02",
  "slotIndex": 0,
  "startTime": "09:00",
  "endTime": "09:15"
}
```

A failed response carries a code for programs and a message for people:

```json
{
  "error": "NO_AVAILABILITY",
  "message": "No available slot for doctor D0001 on 2026-03-02"
}
```

The solver below returns these outcomes as values. A thin HTTP controller would parse the JSON, call the solver, and map each outcome to a status code:

<div class="table-scroll" role="region" aria-label="Outcomes and HTTP status codes" tabindex="0">

| Outcome | HTTP status | Reason |
| --- | --- | --- |
| Slot booked | `201 Created` | The call created an appointment. |
| `INVALID_REQUEST` | `400 Bad Request` | The doctor ID or the date is missing. |
| `UNKNOWN_DOCTOR` | `404 Not Found` | The doctor is not on the hospital's list. |
| `NO_AVAILABILITY` | `409 Conflict` | The request is valid, but the day is already full. |

</div>

Some teams return `200 OK` with an error body when a day is full, because a full day is a normal business result. Either choice works if every client knows about it. This article uses `409`, so monitoring and client libraries can tell a booking from a refusal without reading the body.

The method is `POST` because each call changes state. Sending the same request twice books two slots, so clients and proxies must not repeat it freely the way they can repeat a `GET`.

**Keeping state across calls.** In a coding round, state means a map in memory that belongs to one long-lived service object. Every request must reach that same object. If a controller creates a new service per request, every patient gets 09:00. Memory also disappears on a restart and is not shared between servers, so a production version moves the same state into a database. A unique constraint on `(doctor_id, date, slot_index)` and a transaction then do the work that the locks do here.

## Solving it with the given numbers

Start with the numbers in the prompt. From 9:00 to 17:00 is 480 minutes, and 480 / 15 gives 32 slots per doctor per day. Slot `i` starts `i * 15` minutes after 9:00, so an index is all you need to store. The clock times can be computed when the response is built.

<figure>
  <a href="/images/coding/hospital-appointment-booking-api/slot-map-en.svg" title="View full size"><img src="/images/coding/hospital-appointment-booking-api/slot-map-en.svg" width="640" height="700" loading="lazy" decoding="async" alt="A grid of 32 slots with one row per hour from 9:00 to 16:00 and four slots per row. Each cell shows a slot index and its start time, from slot 0 at 09:00 to slot 31 at 16:45. Slots 0, 1, and 2 are taken. The cursor nextSlot points at slot 3, 09:45. Slots 4 to 31 are free. A box below gives the formula: start equals workStart plus slotIndex times slotMinutes, so slot 3 starts at 09:00 plus 45 minutes, which is 09:45." /></a>
  <figcaption>Figure 1. One doctor's day after three bookings. The index fixes the start time, and every slot before the cursor is taken.</figcaption>
</figure>

With exactly 32 slots, three small representations work:

- **A `boolean[32]`.** Scan for the first `false` and set it to `true`. The scan takes at most 32 steps, which is a constant.
- **A 32-bit `int` used as a bitmask.** Bit `i` is 1 when slot `i` is taken. The first free slot is the lowest 0 bit, and `Integer.numberOfTrailingZeros(~mask)` finds it directly. It returns 32 when every bit is set, which means the day is full.
- **One counter, `nextSlot`.** It starts at 0 and only moves up. Each booking takes the current value and adds one. When it reaches 32, the day is full.

The counter works because of a detail in the prompt: the only operation is "book the first available slot". Slots are handed out in order and never come back, so the taken slots are always `0` through `nextSlot - 1`. One number describes the whole day, and there is nothing to scan.

The bitmask is a neat trick for this prompt, but it depends on the day having at most 32 slots. With 10-minute slots, an eight-hour day has 48, and `1 << 32` in Java wraps around to `1 << 0`. The code would mark the wrong slot without any error.

## From fixed numbers to a general solution

The program should not contain `1000`, `9:00`, `17:00`, `15`, or `32`. All of them become constructor parameters or values derived from those parameters:

<div class="table-scroll" role="region" aria-label="From fixed numbers to parameters" tabindex="0">

| Number in the prompt | In the general solution |
| --- | --- |
| 9:00 AM | `workStart` parameter |
| 5:00 PM | `workEnd` parameter |
| 15 minutes | `slotMinutes` parameter |
| 1,000 doctors | `validDoctorIds`, an optional set of IDs |
| 32 slots | `totalSlots = totalWorkMinutes / slotMinutes`, computed once in the constructor |

</div>

The hospital's numbers appear only in `main`, where the test creates the object. A clinic that opens from 10:00 to 11:00 with 20-minute slots is another object with other arguments, and the solver code stays the same.

## Data structures and locking

**State.** A map goes from `(doctorId, date)` to a `DaySchedule`, and a `DaySchedule` holds one integer, `nextSlot`. An entry is created the first time someone books that doctor on that date. There is no need to prepare 1,000 doctors for every day of the year in advance.

**Booking.** Each call takes four steps:

1. Validate the request.
2. Find or create the `DaySchedule` for the doctor and date.
3. Lock that schedule, take `nextSlot` if it is below `totalSlots`, and add one.
4. Convert the slot index to a start and end time.

**Why a lock is needed.** Step 3 reads a number, compares it, and writes it back. Without a lock, two threads can both read 3 and both return slot 3. Two patients now have the same appointment, and neither request reported an error.

**Where the lock goes.** One lock around the whole service would be correct, but a booking for one doctor would then wait for bookings with everyone else. Two calls conflict only when they share both the doctor and the date, so each `DaySchedule` has its own lock.

<figure>
  <a href="/images/coding/hospital-appointment-booking-api/request-flow-en.svg" title="View full size"><img src="/images/coding/hospital-appointment-booking-api/request-flow-en.svg" width="640" height="690" loading="lazy" decoding="async" alt="Three POST requests arrive together. Requests A and B are for doctor D0001 on 2026-03-02, and request C is for doctor D0002 on the same date. All three look up a concurrent map keyed by doctor and date. A and B reach the same DaySchedule, where a lock lets them in one at a time and nextSlot goes from 0 to 1 to 2. C reaches a different DaySchedule with its own lock, where nextSlot goes from 0 to 1. The responses are slot 0 at 09:00 for A, slot 1 at 09:15 for B, and slot 0 at 09:00 for C." /></a>
  <figcaption>Figure 2. Requests A and B share a schedule and take turns. Request C has another key, so it does not wait for them. If B gets the lock first, A and B swap slots.</figcaption>
</figure>

Creating the map entry has to be atomic too. If two threads each create a `DaySchedule` for the same key, each one locks its own copy and both return slot 0. In Java, `ConcurrentHashMap.computeIfAbsent` creates the value at most once per key. In Python, a short registry lock protects the lookup and the insert, and it is released before the booking starts.

Python's global interpreter lock does not replace these locks. A thread can be paused between reading `next_slot` and writing it back.

### When to choose another structure

The counter is the best fit for the operation in the prompt. It stops being enough when slots can come back or be taken out of order:

<div class="table-scroll" role="region" aria-label="Slot structures compared" tabindex="0">

| Structure | Book first available | Space per day | Choose it when |
| --- | --- | --- | --- |
| `nextSlot` counter | `O(1)` | `O(1)` | Slots are only booked in order. |
| `boolean[S]` with a scan | `O(S)` | `O(S)` | Slots can be canceled or picked by time, and `S` is small. |
| `BitSet` with `nextClearBit` | `O(S / 64)` | `O(S / 64)` words | The same needs, with many slots per day. |
| Counter plus a min heap of canceled slots | `O(log S)` | `O(S)` worst case | Slots can be canceled, but not picked by time. |

</div>

Here `S` is the number of slots in one day.

## Edge cases and unusual inputs

The prompt leaves several situations open. State the default you will implement, then explain how the code would change under the other reading.

**Which doctors exist.** **Case A (default):** the constructor accepts an optional set of valid doctor IDs. With a set, an ID outside it returns `UNKNOWN_DOCTOR`. With a null or empty set, any nonblank ID is accepted, which suits a service that learns about doctors from another system. **Case B:** if every request must match one of the 1,000 registered doctors, make the set required and reject an empty one in the constructor. This also stops misspelled IDs from creating map entries.

**The shift does not divide evenly.** A shift from 9:00 to 17:10 leaves 10 minutes after the last 15-minute slot. **Case A (default):** round down and offer only complete slots, so the last appointment ends at 17:00. **Case B:** treat the leftover as a configuration mistake and throw from the constructor when `totalWorkMinutes % slotMinutes` is not zero.

**The date is in the past, or today's shift has started.** **Case A (default):** the service is a plain calendar. It assigns slots from `workStart` for any date, so the same calls always give the same results. **Case B:** pass in a `Clock`, reject past dates, and skip slots that have already started. The counter still works. Before booking for today, raise `nextSlot` to the first slot that has not started. Read the clock in the hospital's time zone.

**Canceling an appointment or picking a time.** **Case A (default):** the prompt asks only for the first available slot, so one counter is enough. **Case B:** to add `cancel(doctorId, date, slotIndex)`, keep canceled slots in a min heap. Every canceled slot is earlier than `nextSlot`, so a booking takes the smallest value from the heap first and uses the counter only when the heap is empty. Both operations cost `O(log S)`. Also record which slots are currently booked, because canceling the same slot twice would put it in the heap twice and sell it to two patients. If patients can pick a specific time, slots after the counter may be taken too. A `boolean[]`, a `BitSet`, or a `TreeSet` of free slots is then the simpler choice.

**Several servers and repeated requests.** **Case A (default):** one process, with one lock per doctor and date, never sells a slot twice. **Case B:** with several servers, a lock in one process does not stop another process. Let the database decide. Either lock the row for that doctor and date inside a transaction, or insert the next slot under the unique constraint and retry when the insert fails. Repeated requests are a separate problem. If the response is lost and the client retries, a second slot is booked. The client can send an `Idempotency-Key` header, and the server stores the first response under that key and returns it for every repeat.

**Invalid configuration.** The constructor rejects a `workEnd` that is not later than `workStart`, a `slotMinutes` of zero or less, and a slot longer than the whole shift. An overnight shift such as 22:00 to 06:00 falls under the first rule, and so does a shift that ends exactly at midnight, because midnight is stored as 00:00. Supporting them means storing the shift length in minutes and deciding which date the slots after midnight belong to.

**Invalid requests.** A blank `doctorId` or a missing `date` returns `INVALID_REQUEST`. The check runs before the map lookup, so a bad request leaves no entry behind.

**Days off.** The prompt says nothing about weekends or holidays, so every date can be booked. A real hospital would load working days from a calendar and check them during validation.

## Java solution

Save as `HospitalAppointmentService.java` and run `javac HospitalAppointmentService.java && java HospitalAppointmentService` with Java 17 or later. The solver is a constructor plus one method, `bookFirstAvailable`. The locked step is `DaySchedule.bookNext`. The two records only carry data.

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

`bookNext` returns the old value of `nextSlot` and then increases it. Both happen inside one `synchronized` method, so no other thread can run between them. The record `DoctorDateKey` gets `equals` and `hashCode` from the compiler, so two keys with the same doctor and date find the same entry.

## Python solution

Save as `hospital_appointment_service.py` and run `python3 hospital_appointment_service.py` with Python 3.10 or later. It has the same structure, the same tests, and the same output format.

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

Two details are specific to Python. The full-day check is `slot_index is None`, because `if not slot_index` would treat slot 0 as a failure. Callers should also pass a `date` and not a `datetime`. A `datetime` is accepted as a key, but it never equals the plain date, so the same day would get two schedules.

## Verify the output

Both programs were compiled and run, and they print identical output:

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

- Test 1 matches the example in the problem statement.
- Test 2 shows that other doctors and other dates are independent. Test 2c returns slot 3, so the state from Test 1 was kept.
- Test 3 fills a day. Call 32 gets the last slot, ending at 17:00, and call 33 gets an error.
- Test 4 uses a different shift, slot length, and doctor list, with no change to the solver.
- Test 5 covers invalid requests, an uneven shift, and invalid configurations.
- Test 6 sends 100 calls from 16 threads. Exactly 32 succeed, all with different slots, and 68 are refused.

A concurrency test can only find a bug. It cannot prove that none exists, because the bad timing may not happen in one run. The guarantee comes from the reasoning above: every read and write of `nextSlot` happens under that schedule's lock.

## Time and space complexity

Define three variables:

- `S` is the number of slots in one doctor's day, `(workEnd - workStart) / slotMinutes` rounded down.
- `K` is the number of `(doctorId, date)` pairs that have received a valid booking request.
- `M` is the number of IDs in `validDoctorIds`, or 0 without a list.

**Time.**

- One call to `bookFirstAvailable` is `O(1)` on average. It does one set lookup, one map lookup, one comparison, one increment, and a small amount of time arithmetic. None of these depends on `S`, `K`, or `M`. The average comes from hashing.
- With a `boolean[S]` scan, one call is `O(S)`. For the fixed 32 slots that is at most 32 steps, so it is also a constant there. The difference shows when `S` is a parameter.
- The constructor is `O(M)`, because it copies the doctor list.

These bounds count work and not waiting. Calls for the same doctor and date take turns, so a call may wait for the ones ahead of it. Each of them holds the lock only for a comparison and an increment.

**Space.**

- With the counter, the total is `O(K + M)`: one small object for each active doctor and date, plus the doctor list. `S` does not appear, because a full day and an empty day both take one integer.
- With a `boolean[S]`, the total is `O(K * S + M)`, because each active day stores every slot.

If all 1,000 doctors are booked on all 365 days of a year, `K` is 365,000. The counter version stores 365,000 integers, and the array version stores 11,680,000 booleans. In both versions `K` grows as dates pass, so a service that runs for years should remove past dates from the map or move them to permanent storage.
