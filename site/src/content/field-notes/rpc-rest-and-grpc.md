---
title: "RPC, REST, and gRPC in Production"
description: "Follow one call across a network as a procedure, as a resource, and as frames on an HTTP/2 stream, then plan for unknown outcomes, shrinking deadlines, sticky connections, and contracts that outlive their authors."
date: 2026-12-25T05:40:00Z
topic: "Computer Networking Fundamentals"
tags: [networking, rpc, rest, grpc, http, api-design, reliability]
featured: true
draft: false
socialImage:
  src: "/social/rpc-rest-and-grpc.png"
  alt: "A checkout service calling a shipping service, with the call shown as a procedure, as a resource, and as an HTTP/2 stream that ends in a status trailer"
  width: 1200
  height: 630
---

A checkout service needs two things from shipping: a price for delivering an order, and later a printed label that a carrier will bill for. While both features live in one program, each is a function call. When shipping becomes a separate service, the same two lines of code depend on a network, a second machine, and an agreement about bytes. RPC, REST, and gRPC are three names that come up when a team writes that agreement, and they describe different layers of it. RPC is a way to shape a call. REST is a set of constraints on how clients and servers exchange representations of resources, and most everyday HTTP APIs borrow part of it. gRPC is one concrete RPC system with a wire protocol, a schema language, and rules for time and status. This article follows the quote and the label through each of them, looks at what fails, and ends with a way to choose for one boundary at a time.

## The call that stops being local

Inside one process, `buyLabel(order)` has a simple contract with its caller. It returns a value, or it throws. If the process dies in the middle, the caller dies with it, so no surviving code has to wonder what happened. The arguments are already in memory, the call takes nanoseconds, and both sides were compiled together.

Moving `buyLabel` to another machine removes each of those guarantees. The arguments have to become bytes and then become objects again, perhaps in a different language. The trip costs time that no compiler can remove. If a round trip between two machines in one zone takes 0.5 ms, a loop that fetches 200 quotes one after another spends 100 ms waiting, where the local version spent about a microsecond. The two sides are deployed on different days, so they can disagree about what an order is. These inputs, like the others in the calculations below, are planning assumptions to replace with your own measurements.

The hardest change concerns failure. One side can stop while the other continues, and the survivor cannot tell a crashed machine from a broken link or a slow one. Waldo, Wyant, Wollrath, and Kendall made this argument at Sun in 1994: a local failure is either total or detectable by something like the operating system, while in a distributed system no common agent can say which component failed. They concluded that partial failure has to be visible in the interface. [A Note on Distributed Computing](https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf)

### Three outcomes behind one error

Suppose checkout asks for a label and receives no answer within its time limit. The request may have been lost on the way, in which case no label exists. The shipping service may have crashed halfway. Or the label was bought, the carrier has billed for it, and only the reply was lost. Checkout sees the same timeout in all three cases.

<div class="table-scroll" role="region" aria-label="What a caller knows after different failures" tabindex="0">

| What the caller sees | What may have happened | What is safe to do next |
| --- | --- | --- |
| Connection refused | The request was never sent | Send it again, perhaps to another server |
| HTTP/2 `REFUSED_STREAM`, or a stream above the last one named in `GOAWAY` | The server did not process it | Send it again |
| An error status written by the application | The server reached a decision | Follow the meaning of that status |
| Connection reset after the request was sent | Not executed, partly executed, or finished | Repeat only if repeating is harmless |
| Timeout | Not executed, still running, or finished | Repeat only if repeating is harmless |

</div>

The last two rows are the reason this subject is more than a choice of format. Assume a service buys 50 labels per second and 0.1 percent of those calls end without an answer. That is 4,320 uncertain calls per day. If half of them had succeeded and every caller simply tries again, the business pays for 2,160 duplicate labels each day. Nothing in JSON, protobuf, or HTTP/2 removes those duplicates. The interface has to.

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/call-outcomes-en.svg" title="View full size"><img src="/images/field-notes/rpc-rest-and-grpc/call-outcomes-en.svg" width="640" height="980" loading="lazy" decoding="async" alt="Top: a local call inside one process either returns a value or throws. Middle: a remote call passes from the caller through a client stub, the network, and a server stub to the procedure, and the result returns the same way. Bottom: three places where the call can break. If the request is lost the label was not bought, if the server crashes midway the state is partial, and if the reply is lost the label was bought. The caller sees the same timeout in all three cases." /></a>
  <figcaption>Figure 1. A stub can hide the bytes and the network. It cannot hide that a timeout leaves three possible histories.</figcaption>
</figure>

## One path and one JSON body

The most direct remote version is a single HTTP endpoint. Checkout sends a POST with a JSON body, and shipping answers with another JSON body.

```http
POST /buyLabel HTTP/1.1
Host: shipping.internal
Content-Type: application/json

{"order_id":1042,"service":"ground"}
```

This is a reasonable first design. Every language can produce it, a person can repeat it with `curl`, and the logs are readable. Two services owned by one team, a few dozen requests per second, and one version of each may never need more than this and a time limit on the client.

### Where the agreement starts to strain

The strain appears in several places, usually at different times.

The contract lives in people's heads and in the handler code. A developer renames `service` to `service_level`, the tests of the shipping service pass, and checkout breaks in production. A third team writes a client in another language and guesses which fields are optional.

Every operation looks the same to the network. A quote is a read and a label is a purchase, and both are POST requests to a path. A cache cannot store the quote, and a proxy cannot know which request is safe to repeat.

Time is not part of the agreement. Checkout gives up after 800 ms, and shipping continues to compute an answer that no one will read. If shipping calls two more services, they do not know about the 800 ms either.

Some exchanges do not fit one request and one response. Parcel tracking produces updates for days, and a warehouse scanner uploads thousands of readings.

Finally, each team writes the same client code by hand: URLs, encoding, retries, error mapping, and metrics. Those copies drift apart.

An HTTP API repairs some of these problems by using more of what HTTP already defines. An RPC system repairs an overlapping set by generating code from a schema. The two families start from different ideas about what a request is.

## Three terms at three different layers

<div class="table-scroll" role="region" aria-label="What RPC, REST, everyday HTTP APIs, and gRPC each define" tabindex="0">

| Term | What it names | What it fixes | What it leaves open |
| --- | --- | --- | --- |
| RPC | The shape of an interaction: call a named procedure, wait for its result | A procedure name, arguments, a result or an error | Wire format, transport, schema language, failure rules |
| REST | An architectural style | Resources, a uniform interface, self descriptive messages, hypermedia, stateless requests, explicit cacheability | The protocol and the media type, though HTTP is the usual home |
| Everyday HTTP API | A practice | HTTP methods, paths, status codes, usually JSON and an OpenAPI file | Naming, errors, versioning, deadlines, streaming |
| gRPC | One RPC system | HTTP/2 framing, message prefixes, status codes, deadlines, four call types, usually protobuf | Load balancing policy, retry policy, what a method means |

</div>

A sentence such as "REST versus gRPC" compares a style with an implementation. The useful comparison at a service boundary is between an HTTP API built around resources and an RPC API built around methods, with gRPC as the best documented example of the second. Other RPC systems exist with other formats, and JSON over a single POST path, as above, is also RPC.

### RPC

James White described the idea in RFC 707 in January 1976. He proposed modeling remote resources as procedures so that application programmers would not need a new protocol for each service, and he added a warning in the same paper: "Local procedure calls are cheap; remote procedure calls are not." [RFC 707](https://www.rfc-editor.org/rfc/rfc707.html)

Birrell and Nelson described a working system at Xerox PARC in 1984, and its structure is still recognizable. A programmer writes an interface module that lists procedure names and types. A generator reads it and emits two stubs. The client stub looks like the procedure, packs the arguments into packets, and hands them to a runtime. The server stub unpacks them and makes an ordinary local call. Packing data for the wire is called marshaling. A call identifier matches each result to its call and lets the server recognize a retransmitted packet instead of running the procedure a second time. The schema that the generator reads is now called an interface definition language, or IDL. [Implementing Remote Procedure Calls](https://web.eecs.umich.edu/~mosharaf/Readings/RPC.pdf)

The paper is precise about what the caller may conclude. If the call returns, the procedure ran exactly once. If the call raises a failure, it ran once or not at all, and "the user is not told which." The usual name for this guarantee is at most once. It holds while the server remembers the call identifier. If the server restarts and forgets, or the caller starts a new call with a new identifier, the protection ends.

The authors also chose to have no time limit on a call, because local calls have none and they wanted the two to feel alike. Later systems reversed that choice. In gRPC a deadline is a field in the protocol, and the official guide tells clients to set one every time.

### REST

Roy Fielding's dissertation described REST in 2000 as the architectural style behind the Web. A client works with resources, which are named by URIs. It receives and sends representations of them, such as an HTML page or a JSON document. All resources share one interface, so a component that knows nothing about shipping can still understand that a message is a read, that it may be stored for a minute, and what format it is in. Requests are stateless, meaning each one carries what the server needs to understand it. The responses contain links and forms that tell the client what it can do next. [Fielding, chapter 5](https://ics.uci.edu/~fielding/pubs/dissertation/rest_arch_style.htm)

The dissertation states the price as well. A uniform interface "degrades efficiency, since information is transferred in a standardized form rather than one which is specific to an application's needs." The benefit goes to everything between the two ends. Fielding also explains how HTTP differs from RPC: requests are directed to resources through a generic interface whose semantics intermediaries can interpret almost as well as the origin. [Fielding, chapter 6](https://ics.uci.edu/~fielding/pubs/dissertation/evaluation.htm)

### Textbook REST and the APIs people run

Most production APIs described as REST use resource paths, HTTP methods, status codes, and JSON. They usually do not let hypermedia drive the client. The client's developer reads documentation or an OpenAPI file and builds the URLs in code. Fielding objected to this use of the word in 2008 and wrote that an API not driven by hypertext "cannot be a REST API." [REST APIs must be hypertext driven](https://roy.gbiv.com/untangled/2008/rest-apis-must-be-hypertext-driven)

Both positions are useful. Links suit clients that cannot be updated in step with the server, which is why a browser from last year can use a site designed this morning. An application with a compiled screen for each operation gains less from discovering its operations at run time, and a documented set of paths serves it well. The rest of this article says "HTTP API" for the common practice and keeps "REST" for the style. An HTTP API can use caching, conditional requests, and safe retries fully without hypermedia, because those come from HTTP itself.

## A resource request from end to end

A quote in a resource design has a name of its own. Checkout asks for its current representation:

```http
GET /v1/orders/1042/quote HTTP/1.1
Host: shipping.example
Accept: application/json
If-None-Match: "q-77"
```

Each part is legible to software that has never heard of shipping. `GET` is defined as safe, so the client is not asking for a change of state, and any component may repeat it. The path names the target. `Accept` states which formats the client can read. `If-None-Match` carries the entity tag of the copy that the client already holds. If the quote has not changed, the server says so without sending it again:

```http
HTTP/1.1 304 Not Modified
ETag: "q-77"
Cache-Control: private, max-age=30
```

`Cache-Control` tells caches who may store the response and for how long. This quote is private to one customer, so only the client may reuse it. The list of carrier service levels is the same for everyone, and there the effect is large. If the list is 40 KB and clients read it 5,000 times per second, the origin sends 200 MB per second. Marked `public, max-age=60` behind 30 edge caches that each refresh it once a minute, the origin answers about one request every two seconds. No client code changed, because the meaning was in the message. [RFC 9111](https://www.rfc-editor.org/rfc/rfc9111.html)

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/http-exchange-en.svg" title="View full size"><img src="/images/field-notes/rpc-rest-and-grpc/http-exchange-en.svg" width="640" height="985" loading="lazy" decoding="async" alt="Top: an HTTP request split into method, target, accepted format, and validator, each labeled with what an intermediary learns from it. Middle: a GET for a public list passes a shared cache, which answers from its copy while fresh and asks the origin with an entity tag when stale, receiving a 304. Bottom: a POST that buys a label carries an idempotency key. The first reply is lost, the client repeats the request with the same key, and the server returns the stored result without buying a second label." /></a>
  <figcaption>Figure 2. The method, the validator, and the freshness rules are visible to every hop. A purchase needs one more field, which only the origin understands.</figcaption>
</figure>

### Repeating a request

RFC 9110 defines a method as idempotent when several identical requests have the same intended effect as one. `PUT`, `DELETE`, and the safe methods qualify. `POST` does not. The specification then assigns duties: a client should not automatically retry a request with a nonidempotent method unless it knows that repeating is harmless, and a proxy must not do so at all. [RFC 9110, idempotent methods](https://www.rfc-editor.org/rfc/rfc9110.html#name-idempotent-methods)

Buying a label therefore needs help from the application. One option is to let the client choose the name, as in `PUT /v1/labels/lbl-7f3a`, so that a repeated request addresses the same label. The other is a key in a header:

```http
POST /v1/labels HTTP/1.1
Host: shipping.example
Content-Type: application/json
Idempotency-Key: "7f3a2c9e-51d0"

{"order_id":1042,"service":"ground"}
```

The server records the key together with the result, in the same transaction as the purchase record. A repeated key returns the recorded result. The details carry most of the difficulty. The key has to be compared with the request body, so that a client bug cannot attach an old key to a new order. Two copies that arrive at the same moment need a unique constraint or a lock, since both would otherwise find no record. The retention period has to exceed the longest retry. When the server calls an outside carrier, the carrier needs a key as well, because the local transaction cannot cover a purchase made elsewhere.

Stripe's API documents one version of these rules. In its first API version it saves the status code and body of the first request once execution has begun, returns the same answer for later uses of the key, including `500` errors, rejects a key reused with different parameters, and may remove keys after at least 24 hours. [Stripe idempotent requests](https://docs.stripe.com/api/idempotent_requests)

This key does the same job as the call identifier of 1984. The difference is who creates it and how long it is remembered.

### Describing the API

An OpenAPI document lists the paths, methods, parameters, and schemas of an HTTP API, and tools generate clients, server interfaces, and documentation from it. It gives HTTP APIs much of what an IDL gives RPC. The strength of the contract depends on the process around it. A document extracted from handler code describes what the server does today. A document that is reviewed first and checked in the build describes what the server is allowed to do. [OpenAPI 3.2.0](https://spec.openapis.org/oas/v3.2.0.html)

## A gRPC call from end to end

In gRPC the contract comes first. The shipping team writes a service definition in protobuf:

```proto
syntax = "proto3";
package shipping.v1;

service Shipping {
  rpc GetQuote(GetQuoteRequest) returns (Quote) {
    option idempotency_level = NO_SIDE_EFFECTS;
  }
  rpc BuyLabel(BuyLabelRequest) returns (Label);
  rpc WatchParcel(WatchParcelRequest) returns (stream ParcelEvent);
}

message GetQuoteRequest {
  int64 order_id = 1;
  string destination = 2;
  int32 weight_grams = 3;
  bool express = 4;
}
```

The compiler and its plugins generate message classes, a client stub, and a server interface for each language. Checkout calls the stub with a time limit:

```go
ctx, cancel := context.WithTimeout(ctx, 800*time.Millisecond)
defer cancel()
quote, err := shipping.GetQuote(ctx, &pb.GetQuoteRequest{
	OrderId: 1042, Destination: "Oakland", WeightGrams: 1200, Express: true,
})
```

The line looks local, and the two extra parts show that it is not. `ctx` carries a deadline and a way to cancel. `err` may mean that the outcome is unknown.

### What the message looks like in bytes

A protobuf message is a sequence of fields. Each field begins with a tag, a small integer computed as `(field_number << 3) | wire_type`, and is followed by its value. Integers use a variable length encoding that spends 7 bits of each byte on data. The request above becomes 17 bytes:

```text
08 92 08                        field 1, varint: 1042
12 07 4f 61 6b 6c 61 6e 64      field 2, 7 bytes: "Oakland"
18 b0 09                        field 3, varint: 1200
20 01                           field 4, varint: true
```

The same values in compact JSON take 76 bytes. The difference is mostly the names. JSON sends `"weight_grams"` with every message, and protobuf sends the number 3 and relies on both sides to share the schema. A reply with four numbered fields (`order_id` 1042, `carrier` "ACME", `price_cents` 1899, `eta_days` 2) behaves alike, at 14 bytes against 66. At 20,000 calls per second the two payloads together save about 2.2 MB per second, which matters on a busy internal path and is invisible on a quiet one.

The ratio depends on content. When the destination is a 1,000 character string, protobuf needs 1,011 bytes and JSON needs 1,069, because text is text in both. The cost of parsing often matters more than size, and it varies with the language, the library, and the shape of the message, so measure it with your own data. These sizes come from encoding the messages in this article and can be repeated with any protobuf library. [Protobuf encoding](https://protobuf.dev/programming-guides/encoding/)

### Frames, messages, and trailers

The gRPC runtime maps one call to one HTTP/2 stream. The client opens the stream with a HEADERS frame:

```text
HEADERS   :method = POST
          :path = /shipping.v1.Shipping/GetQuote
          te = trailers
          content-type = application/grpc+proto
          grpc-timeout = 800m
DATA      00 00 00 00 11 [17 bytes of protobuf]     END_STREAM
```

Every call is a `POST`, and the path is the service and method name. The DATA frame carries the message behind a 5 byte prefix: one byte for a compression flag and four for the length. The prefix exists because DATA frame boundaries carry no meaning. A large message can span many frames, and one frame can hold several small messages, so the receiver needs its own way to find where each ends. [gRPC over HTTP/2](https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md)

The server answers on the same stream:

```text
HEADERS   :status = 200
          content-type = application/grpc+proto
DATA      00 00 00 00 0e [14 bytes of protobuf]
HEADERS   grpc-status = 0                           END_STREAM
```

The final block of headers arrives after the body and is called a trailer. An HTTP status has to be sent before the first byte of the body. A stream that has delivered 900 parcel events and then lost its database connection has already announced `200`. The trailer gives the server a place to report the true end of the call. A call that fails at once can put everything into a single HEADERS frame, which the specification calls Trailers-Only.

`grpc-status` is an integer from a fixed list of 17 codes. `OK` is 0, `INVALID_ARGUMENT` is 3, `DEADLINE_EXCEEDED` is 4, `UNAVAILABLE` is 14. The HTTP status stays `200` even when the call fails, and other HTTP codes normally come from something in the middle that does not speak gRPC. A client that receives such a response without `grpc-status` translates it with a published table: `502`, `503`, `504`, and `429` become `UNAVAILABLE`, and `404` becomes `UNIMPLEMENTED`. [gRPC status codes](https://github.com/grpc/grpc/blob/master/doc/statuscodes.md) · [HTTP to gRPC mapping](https://github.com/grpc/grpc/blob/master/doc/http-grpc-status-mapping.md)

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/grpc-on-http2-en.svg" title="View full size"><img src="/images/field-notes/rpc-rest-and-grpc/grpc-on-http2-en.svg" width="640" height="1005" loading="lazy" decoding="async" alt="Top: one HTTP/2 stream for one call. The client sends HEADERS with the path and the timeout, then DATA holding a 5 byte prefix and a 17 byte message. The server sends HEADERS with status 200, DATA with the reply, and a final HEADERS frame with grpc-status 0. Middle: DATA frames count against a 65,535 byte flow control window, and HEADERS frames do not. Bottom left: three clients with one connection each through a layer 4 balancer reach only three of ten servers. Bottom right: a balancer that chooses per call reaches all ten." /></a>
  <figcaption>Figure 3. One call is one stream, and its real status arrives last. Many calls share one connection, so whatever balances connections does not balance calls.</figcaption>
</figure>

### Four shapes of call

Because a stream can carry any number of prefixed messages in each direction, gRPC defines four call types with the same framing.

<div class="table-scroll" role="region" aria-label="The four gRPC call types" tabindex="0">

| Type | Messages from the client | Messages from the server | Example in shipping | A question to settle early |
| --- | --- | --- | --- | --- |
| Unary | One | One | Get a quote | Is it safe to repeat? |
| Server streaming | One | Many | Watch a parcel | Where does the client resume after a break? |
| Client streaming | Many | One | Upload scanner readings | Which readings were stored if it breaks? |
| Bidirectional streaming | Many | Many | A live session with a sorting robot | Who may stop, and how is order defined across directions? |

</div>

Messages keep their order within one stream. A stream stays on the server where it began, and a deploy or a broken connection ends it. gRPC does not replay a stream that has already delivered messages, so a long stream needs a cursor and a log, as the [long polling field note](/field-notes/long-polling/) describes for a different transport. The gRPC performance guide advises using streams when they help the application's own logic, since they cannot be rebalanced after they start and are harder to debug. [gRPC performance](https://grpc.io/docs/guides/performance/)

### Flow control and stream limits

HTTP/2 protects a slow receiver with credit. Each stream and each connection starts with a window of 65,535 bytes. The sender spends the window on DATA frames, and the receiver returns credit as it consumes them. HEADERS frames are not counted. When a client reads parcel events slowly, the window empties and the server's writes begin to wait. That is the intended result, provided the server code does not hold a lock or a database cursor while it waits. [RFC 9113, flow control](https://www.rfc-editor.org/rfc/rfc9113.html#name-flow-control)

The same window limits speed over long distances. With 65,535 bytes in flight and a 40 ms round trip, one stream can move at most about 1.6 MB per second however fast the link is. Implementations raise the window or tune it while running, so check yours before moving large messages between regions.

A connection also limits how many streams are open at once. RFC 9113 recommends allowing at least 100. By Little's law, 100 slots with calls that take 20 ms allow 5,000 calls per second on one connection. If a slow dependency stretches those calls to 200 ms, the ceiling drops to 500, and further calls wait inside the client before they are sent. Server dashboards show nothing unusual during such a wait, so measure it at the client.

## Deadlines, cancellation, and retries

A timeout says how long to wait. A deadline is a point in time after which the answer has no value. gRPC sends the remaining time in the `grpc-timeout` header, and a server that calls another service can pass on what is left. The Go and Java libraries propagate the deadline by default, and in C++ it has to be enabled. Without a deadline from the client, the server assumes that it has forever. [gRPC deadlines](https://grpc.io/docs/guides/deadlines/)

Give the quote a budget of 800 ms at the first service:

- Checkout spends 50 ms on its own work and calls shipping with 750 ms.
- Shipping spends 120 ms and calls pricing with 630 ms.
- Pricing spends 80 ms and calls the carrier adapter with 550 ms.

If the slowest one in a hundred adapter calls takes 600 ms, then at least one quote in a hundred misses the budget, and no setting inside the adapter can change that. Either the work above it has to shrink, or the product has to accept a longer wait or an answer without that carrier. The calculation is worth doing on paper before anyone tunes a timeout.

Sending a duration instead of a clock time means that the machines do not need synchronized clocks. The cost is small: the time a request spends on the wire is not subtracted, so each hop's deadline falls slightly later than its caller's.

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/deadline-budget-en.svg" title="View full size"><img src="/images/field-notes/rpc-rest-and-grpc/deadline-budget-en.svg" width="640" height="985" loading="lazy" decoding="async" alt="Top: a budget of 800 milliseconds shrinks across three calls. Checkout uses 50 and passes 750, shipping uses 120 and passes 630, pricing uses 80 and passes 550 to the carrier adapter. Middle: when the budget ends, a cancel signal travels down the chain. A handler that checks for it stops, and one that ignores it keeps working for a caller that has left. Bottom: three attempts at each of three layers turn one request into 27 calls at the last service, compared with 3 when only the layer next to the failure retries." /></a>
  <figcaption>Figure 4. The budget only shrinks. Cancellation saves work when handlers listen, and layered retries multiply it.</figcaption>
</figure>

### Cancellation is a request

When the deadline passes, the client reports `DEADLINE_EXCEEDED` and the call is cancelled on the server. The library cannot stop your handler. Its documentation says that the application is responsible for ending the work it started, by checking whether the call was cancelled and passing that signal to databases and other calls. A handler that ignores it keeps consuming processor time and connections for a reader who has gone. During an overload this work crowds out requests that could still succeed. [gRPC cancellation](https://grpc.io/docs/guides/cancellation/)

Cancellation also does not undo anything. The description of `DEADLINE_EXCEEDED` warns that the error may be returned even if the operation completed successfully. A label may exist after the client has shown an error page. The next step is to look up the label by its idempotency key, or to repeat the call with the same key.

HTTP APIs meet the same problem with fewer shared conventions. An HTTP/2 client can reset a stream and an HTTP/1.1 client can close the connection, and most server frameworks report either event. The closest standard field is the `wait` preference in RFC 7240, a hint about how long the client expects to wait, and it says nothing about passing the remainder on. Organizations that want deadlines across HTTP services define their own header and need every hop to honor it. [RFC 7240](https://www.rfc-editor.org/rfc/rfc7240.html#section-4.3)

### Retries multiply

A retry is useful when a failure is brief and local. When the cause is overload, a retry adds load to the thing that is failing. The effect compounds with depth. If three layers each make up to three attempts, one request can become 27 calls at the bottom. An article in the Amazon Builders' Library gives a case with five layers and three tries at each, which raises load on the database 243 times. [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/)

The gRPC design for retries contains several useful limits. A retry policy is configured per method and names the status codes that qualify. The deadline covers all attempts together. Delays grow exponentially with random variation. A token count for each server name pauses retries when failures outnumber successes by too much, and a server can send `grpc-retry-pushback-ms` to delay or forbid the next attempt. Once response headers have arrived the call is committed, and the library will not retry it. Without a policy, the library repeats only calls that it knows no server application has seen. [gRPC retry design](https://github.com/grpc/proposal/blob/master/A6-client-retries.md)

Choosing the codes is a statement about the method. `UNAVAILABLE` usually means the request did not run, and the status documentation still cautions that retrying a nonidempotent operation is not always safe. `DEADLINE_EXCEEDED` says little about execution. gRPC has no built in suppression of duplicates, and its protocol document says calls are not assumed to be idempotent unless defined to be. `BuyLabelRequest` therefore needs a key field, exactly as the HTTP version needed a header.

Whatever the protocol, pick one layer to retry, usually the one nearest the failure that still knows whether repeating is safe, and give it a budget such as 10 percent of normal traffic.

## Connections and load balancing

An HTTP/1.1 connection carries one exchange at a time, so a busy client opens several and replaces them often. A balancer that assigns connections to servers spreads such traffic reasonably well. This kind is called layer 4, because it sees TCP connections and not the requests inside.

HTTP/2 places many calls on one connection, and gRPC keeps that connection open. Consider three checkout instances and ten shipping instances behind a layer 4 balancer. Three connections reach at most three servers, and the other seven receive nothing. Adding five more servers changes nothing, because no client has a reason to reconnect. An idle connection stays attached to its server just as firmly as a busy one, so the next burst goes to the same place. The Kubernetes blog described this in 2018 with a service where only one pod did any work. The behavior follows from how HTTP/2 works and applies to HTTP/2 APIs of any style. [gRPC load balancing on Kubernetes](https://kubernetes.io/blog/2018/11/07/grpc-load-balancing-on-kubernetes-without-tears/)

There are three common remedies.

A layer 7 proxy terminates HTTP/2, sees each call, and picks a server for it. Clients stay simple. The proxy adds a hop and becomes a system to size and operate.

The client can balance for itself. It learns every server address from name resolution, holds a connection to each, and chooses per call. In gRPC this is a policy. The default, `pick_first`, uses one address and does no balancing, and `round_robin` rotates through all of them. With this approach the address list has to stay fresh, and connections grow as clients multiplied by servers: 300 clients and 100 servers make 30,000. A control plane can supply addresses and policy through the xDS protocol, which gRPC clients can read directly. [gRPC load balancing](https://github.com/grpc/grpc/blob/master/doc/load-balancing.md)

The server can limit how long a connection lives. With `MAX_CONNECTION_AGE`, it sends `GOAWAY`, lets open calls finish, and the client reconnects through the balancer. The gRPC design gives this option for layer 4 balancers specifically and adds 10 percent of random variation. With 600 connections and a 5 minute limit, the balancer sees about two reconnections per second. The spread becomes even slowly, and a stream longer than the grace period is cut. [gRPC server connection management](https://github.com/grpc/proposal/blob/master/A9-server-side-conn-mgt.md)

Keepalive PINGs answer a different question, which is whether the peer is still there. They do not spread load, and a client that sends them too often is disconnected. The [keep alive field note](/field-notes/keep-alive-reuse-probes-and-timeouts/) covers PING intervals, idle timers, gRPC health checks, and draining, so this article leaves them there.

## Changing the contract

Two services that are deployed separately always run mixed versions for a while. A contract has to survive a new client with an old server and an old client with a new server.

Protobuf handles this through field numbers. A reader that finds an unknown number skips it, because the tag says how long the value is. A reader that misses a field uses its default. Adding a field is therefore safe in the binary format, and renaming one does not change the bytes at all.

The dangerous change is reusing a number. Suppose the team deletes `int32 weight_grams = 3` and later adds `int32 insured_cents = 3`. An old client sends the bytes `18 b0 09`, meaning 1,200 grams. A new server reads the same bytes as an insured value of 1,200 cents. Both are valid integers, so there is no parse error and no log line, only wrong numbers in the database. The protobuf documentation lists data corruption and leaked personal data among the consequences and calls a parse error the best case. Deleting a field should always leave a `reserved` line behind, which makes the compiler reject the reuse. [Protobuf field numbers](https://protobuf.dev/programming-guides/proto3/#consequences)

<div class="table-scroll" role="region" aria-label="Effect of schema changes on binary protobuf, JSON, and generated code" tabindex="0">

| Change | Protobuf binary | JSON with field names | Generated code |
| --- | --- | --- | --- |
| Add an optional field | Old readers skip it | Safe if readers ignore unknown names | Compiles |
| Rename a field, same number | No change on the wire | Breaks readers of the old name | Breaks callers when regenerated |
| Remove a field and reserve its number | Readers see the default | Breaks readers that require it | Breaks callers when regenerated |
| Reuse a number for a new meaning | Misread without an error | Not applicable, since names identify fields | Compiles |
| Change `int32` to `string` | Unreadable for old readers | Breaks strict readers | Breaks callers when regenerated |
| Keep the schema and change the meaning, such as grams to ounces | Misread without an error | Misread without an error | Compiles |

</div>

JSON has the opposite profile. Names travel with the data, so a value is unlikely to be read as something else, and a rename breaks readers at once. An API that exposes protobuf messages as JSON has both sets of constraints. Protobuf's own JSON format puts field names on the wire, does not support unknown fields by default, and writes `int64` values as strings, because many JSON parsers hold numbers as doubles and lose precision above 2⁵³. [ProtoJSON](https://protobuf.dev/programming-guides/json/)

Tools can check the mechanical part. `buf breaking` compares a schema with an earlier version and fails the build at a chosen level, from generated source down to wire format only. OpenAPI documents have similar comparison tools. The last row of the table is out of reach for all of them, and it needs a new field name and a reviewer. [Buf breaking change detection](https://buf.build/docs/breaking/)

Public HTTP APIs usually add versions for changes that cannot be made compatible. GitHub names versions by date in the `X-GitHub-Api-Version` header and supports a version for at least 24 months after its successor appears. The number matters less than the promise: someone has to run the old behavior for two years. [GitHub API versions](https://docs.github.com/en/rest/about-the-rest-api/api-versions)

## Other failures worth rehearsing

### Something in the path does not understand trailers

RFC 9110 notes that intermediaries may discard trailers, and it advises servers not to put anything there that the recipient must have. gRPC depends on its trailer, so every proxy on the path has to preserve it. When one does not, the client receives a complete body and no status, and it has to report an error for work that succeeded. The `te: trailers` request header exists to reveal such proxies.

Cloudflare met this when it added gRPC support in 2020. Its internal proxies spoke HTTP/1.1 with limited support for trailers. The team converted each call at the edge into the `grpc-web` format, which moves the trailer into the body, passed it through the existing pipeline, and converted it back before contacting the origin. The lesson is to test the whole path, including the parts operated by someone else, with a call that fails after sending data. [Road to gRPC](https://blog.cloudflare.com/road-to-grpc/)

### A dashboard full of 200s

A load balancer that counts HTTP status codes reports a perfect day while every call returns `grpc-status: 13`. Health checks and alerts have the same blind spot. Collect the gRPC status from the client, the server, or a proxy that parses it. HTTP APIs can create the problem for themselves by returning `200` with an error object in the body.

### A stream that stops in the middle

A tracking stream breaks after event 900 of 1,000. The client holds 900 valid events and an error. If the server had finished, a status would have arrived, so its absence shows that the list is incomplete. A handwritten HTTP stream needs an equivalent end marker, because a reader may otherwise accept a truncated body as a short one. In both designs the client should resume from the last event it processed.

### A message that outgrows its limit

The Go server refuses messages over 4 MB by default. A response that lists all labels works in testing and fails on the day a large customer passes the limit. Raising the limit moves the failure to memory, since a message is usually held whole while it is encoded and decoded. Page the results, stream them, or put large objects in object storage and return a reference. [`grpc-go` server defaults](https://github.com/grpc/grpc-go/blob/master/server.go)

### Overload that feeds itself

A slow database raises latency in shipping. Clients time out and retry, abandoned handlers continue, connections run out of streams, and calls queue in clients until their deadlines have nearly passed. The server then receives requests that cannot finish in time. Reject work early when the remaining deadline is shorter than the usual service time, keep queues short, and return `UNAVAILABLE` or `503` with a delay before memory or threads run out. The Google SRE book's chapter on cascading failures covers deadline propagation and retry budgets as parts of one defense. [Addressing cascading failures](https://sre.google/sre-book/addressing-cascading-failures/)

## From one service to a global fleet

With a handful of services, the choice of protocol has little effect on performance. One HTTP endpoint style, a client library with a timeout, and an idempotency rule for writes cover most needs. The main benefit of an IDL at this size is fewer mistakes between teams.

With dozens of services in several languages, handwritten clients become the expensive part. This is where generated code, common deadlines, and shared metrics begin to repay their setup. The build has to publish schemas, and someone has to own the rules for changing them.

With hundreds of services, connection behavior and uneven load dominate. Teams adopt a mesh or balancing in the client, prefer servers in the same zone, and cap concurrency per caller. Central defaults for deadlines and retries matter more than any single service's settings, because retries in one layer become load in another.

Across regions, the speed of light sets the budget. A call that crosses an ocean spends 70 ms or more on one round trip, so three sequential calls consume over 200 ms before any work is done. The remedy is an interface with fewer, larger operations: ask for all quotes of an order in one request. This advice applies equally to a resource API and an RPC API. At this scale the public edge and the internal network usually have different contracts, joined by a gateway.

## What to watch in production

<div class="table-scroll" role="region" aria-label="Signals to monitor for remote calls" tabindex="0">

| Signal | Why it matters | Where to read it |
| --- | --- | --- |
| Calls and attempts per second, by method | Attempts divided by calls shows retry amplification | Client. In gRPC, `grpc.client.attempt.started` and the call histograms |
| Status by method and caller | HTTP status alone hides gRPC failures | Client and server, plus the edge for errors that the server never sees |
| Share of calls that miss their deadline | An early sign of a budget that no longer fits | Client, compared with server time |
| Client time minus server time | Network, queueing for a stream, and connection setup | Both sides, joined by trace |
| Work finished after cancellation | Capacity spent on absent callers | Server |
| Message size at p99 and maximum | Growth toward a limit, slow parsing | Both sides |
| Calls per server and connections per server | Sticky connections appear as a few hot servers | Server |
| Time blocked on flow control | Slow readers or a small window | Sender |
| Requests that hit an idempotency record | Real duplicates being absorbed | Server |
| Breaking changes found and waived | The health of the contract | Build system |

</div>

The gRPC metric names in the table come from its OpenTelemetry metrics, which separate a call as the application sees it from the attempts beneath it. That distinction is worth copying for HTTP clients. [gRPC OpenTelemetry metrics](https://grpc.io/docs/guides/opentelemetry-metrics/)

Debugging differs more than monitoring. Anyone can repeat an HTTP request with `curl` and read the answer. A gRPC call needs a tool with the schema, such as `grpcurl`, which can fetch it from a server that enables reflection. Decide whether reflection is available in production, and provide a documented way to make a test call before the first incident.

## How organizations combine them

Dropbox described its move to gRPC in 2019. Its earlier framework sent protobuf over HTTP/1.1, so the gain was less about encoding than about shared behavior. Courier, its layer on top of gRPC, supplies service identity, tracing, and deadlines. Deadlines became mandatory in service definitions, and the post says this fixed whole classes of reliability problems. The context reaches past RPC: their SQL proxy reads a deadline from a comment in the query and kills queries that exceed it. The cost was a long migration in which each service ran both stacks. The general lesson is that a consistent rule for time across every call is worth more than a faster encoder. [Courier](https://dropbox.tech/infrastructure/courier-dropbox-migration-to-grpc)

LinkedIn shows that encoding and interface style are separate decisions. In 2023 it reported adding protobuf as an encoding under Rest.li, its existing REST framework with more than 50,000 endpoints. Throughput per host rose by an average of 6.25 percent for responses and 1.77 percent for requests, and services with large payloads saw latency fall by up to 60 percent. The resource model stayed as it was. In 2024 its engineers described a further move to gRPC, motivated by streaming, deadlines, and support for languages other than Java. They run both protocols side by side through a generated bridge so that no team has to stop. The averages are a useful correction to expectations: a compact format helped most where payloads were large. [Protobuf in Rest.li](https://www.linkedin.com/blog/engineering/infrastructure/linkedin-integrates-protocol-buffers-with-rest-li-for-improved-m) · [LinkedIn at QCon London](https://www.infoq.com/news/2024/04/qcon-london-grpc-linkedin)

Google's public API guidelines design methods around resources and then expose them in two ways. Each RPC carries an annotation with an HTTP method and path, and a proxy translates JSON requests into gRPC calls. The interface has to fit both, which is why bidirectional streams need an alternative method for clients that use plain HTTP. One definition serves two audiences, and the price is a second mapping to test. [AIP 127](https://google.aip.dev/127)

GitHub's REST API shows what HTTP semantics return at the edge. Clients send the entity tag they hold, and a `304` response to an authorized request does not count against the primary rate limit. The provider saves work, the client saves quota, and any HTTP library can take part. [GitHub API best practices](https://docs.github.com/en/rest/using-the-rest-api/best-practices-for-using-the-rest-api)

These are accounts by the companies themselves, and their gains came from particular starting points. They support a pattern and do not predict your numbers.

## Recent developments

<div class="table-scroll" role="region" aria-label="Recent developments and their maturity" tabindex="0">

| Development | When | Maturity | What it changes |
| --- | --- | --- | --- |
| JSON transcoding in Envoy and `grpc-gateway` | `grpc-gateway` began in 2015 | Established | One schema, two client styles |
| Schema compatibility checks in the build | Buf reached 1.0 in 2022 | Established | Finds mechanical breaks before release |
| Connect protocol | CNCF sandbox since 2024 | Emerging | Unary RPC without trailers, usable with `curl` |
| gRPC over HTTP/3 | Design merged in 2021, trials at the edge in 2025 | Emerging | Loss and network changes hurt less |
| HTTP QUERY method | RFC 10008, June 2026 | New standard | Safe, repeatable reads with a request body |
| `Idempotency-Key` header | Internet Draft, November 2026 | Practice established, standard unfinished | A common meaning for a common header |
| Bidirectional streams from browsers | WebSocket option in Connect, December 2026 | Experimental | Fills a gap that `fetch` leaves |

</div>

### Browsers remain a separate client

Browser code cannot produce the gRPC protocol, because no browser API gives enough control over HTTP/2 frames and trailers. The gRPC blog explained this in 2019, and it is still the reason that adapted protocols exist. `grpc-web` moves the trailer into the response body and expects a proxy such as Envoy, or a server that supports it, to translate. The official client supports unary calls and server streaming, and its streaming plans say that client streaming over `fetch` is not planned. Chrome's documentation shows the underlying limit: a streamed request body is half duplex, so the response is not available until the request has been sent. [gRPC in the browser](https://grpc.io/blog/state-of-grpc-web/) · [Streaming plans for gRPC on the web](https://github.com/grpc/grpc-web/blob/master/doc/streaming-roadmap.md) · [Chrome streaming requests](https://developer.chrome.com/docs/capabilities/web-apis/fetch-streaming-requests)

Connect takes another approach. A unary call is a plain POST with a protobuf or JSON body, an ordinary HTTP status, and no trailers. Methods marked as free of side effects can use GET, which allows browser and edge caches to work. Its libraries also speak gRPC and `grpc-web` from the same handlers. The project joined the CNCF sandbox in 2024. In December 2026, version 2.2.0 of its Go library added an optional WebSocket mode for the streaming shapes that `fetch` cannot carry, so that feature has had little time in production. I found specifications and release notes for Connect but no independent study of large deployments, so evaluate it with your own traffic. [Connect protocol](https://connectrpc.com/docs/protocol/) · [Connect at the CNCF](https://www.cncf.io/projects/connect-rpc/) · [`connect-go` releases](https://github.com/connectrpc/connect-go/releases)

### gRPC on HTTP/3

HTTP/3 runs over QUIC, where a lost packet delays only the streams whose data it carried. The gRPC design document for it was merged in 2021 and lists `grpc-dotnet` as the implementation. The message format is unchanged. At gRPConf 2025 Cloudflare said that its network accepts gRPC over HTTP/3 behind an opt in flag, reported a quicker handshake in a small laboratory test, and showed trial results with Uber. The same talk said QUIC can need more processor time for the same throughput. The likely gain is on mobile and lossy networks. Within a data center, where loss is rare, HTTP/2 remains the documented default, and I found no official statement of equal support across all gRPC languages. [gRPC over HTTP/3 design](https://github.com/grpc/proposal/blob/master/G2-http3-protocol.md) · [Cloudflare at gRPConf 2025](https://hosted-files.sched.co/grpcconf2025/85/Bringing%20HTTP_3%20to%20gRPC%20at%20Cloudflare%20scale.pdf)

### HTTP gains a safe method with a body

Complex reads have long been awkward in HTTP. A filter that does not fit in a URL was sent with `POST`, which hides from every intermediary that the request is a read. RFC 10008, published in June 2026, defines `QUERY`: a safe and idempotent method whose body describes the query, with rules for caching the response. A generic client may repeat it after a failure. Check caches, gateways, and frameworks for support one by one before relying on it. [RFC 10008](https://www.rfc-editor.org/rfc/rfc10008.html)

The `Idempotency-Key` header is moving through the same organization more slowly. The November 2026 draft recommends `422` when a key is reused with a different body and `409` when the first request is still running. Those rules are already sound practice, and the draft may still change. [Idempotency key draft](https://datatracker.ietf.org/doc/draft-ietf-httpapi-idempotency-key-header/)

These developments make the families more alike. RPC systems are gaining cacheable GET calls and plain HTTP errors, and HTTP APIs are gaining stronger schemas and repeatable complex reads. None of them alters the unknown outcome, the shrinking deadline, or the cost of a changed meaning.

## Choosing for one boundary

An organization does not need one answer. Each boundary has its own clients, network, and owners.

<div class="table-scroll" role="region" aria-label="Behavior of generic RPC, common HTTP APIs, and gRPC under different constraints" tabindex="0">

| Constraint | Generic RPC | Common HTTP or REST API | gRPC |
| --- | --- | --- | --- |
| Caching | Depends on the system. Calls rarely tell a cache what may be stored | GET responses carry freshness and validators that browsers, proxies, and edge caches understand | Every call is a POST, so standard HTTP caches do not reuse responses. Caching is done in the application |
| Browser | Needs a protocol the browser can send | Native, with ordinary cross origin rules | Needs `grpc-web`, Connect, or transcoding. Client and bidirectional streams are limited |
| Streaming | Some systems offer it, others only one reply | Response streaming and Server-Sent Events. Two way traffic usually moves to WebSocket | Four call types with flow control on one stream |
| Contract evolution | Set by its IDL, or by convention if it has none | Names on the wire. OpenAPI helps when it is enforced | Numbers on the wire. Additions are safe and reused numbers are misread silently |
| Load balancing | Follows the transport underneath | Works per connection on HTTP/1.1. Needs balancing per request on HTTP/2 | Needs balancing per call in a proxy or client, or a limit on connection age |
| Debugging | Needs the system's own tools | `curl`, browser tools, and readable logs | Needs the schema and a tool such as `grpcurl` |
| Partial failure | Ranges from precise rules to a bare exception | Method semantics say what may be repeated. Deadlines are a local convention | Deadline, cancellation, and status are in the protocol. Duplicate suppression is left to the application |

</div>

An HTTP API suits a boundary where you do not control the clients. Partners, browsers, scripts, and future users can all send a GET, and a cache can answer it for you. It also suits data that many clients read and few change, and teams whose gateway, security filters, and logs already understand HTTP.

An RPC system with an IDL suits a boundary where both ends belong to one organization, calls are frequent and small, several languages are involved, or the exchange is a stream. gRPC is the usual candidate, since its deadlines, status codes, and generated clients come as a set. It needs an HTTP/2 path from end to end, balancing per call, and a build that distributes schemas. If those are missing, the first months will be spent on them.

<figure>
  <a href="/images/field-notes/rpc-rest-and-grpc/boundary-choice-en.svg" title="View full size"><img src="/images/field-notes/rpc-rest-and-grpc/boundary-choice-en.svg" width="640" height="965" loading="lazy" decoding="async" alt="Top: four goals that compete, which are answers from shared caches and browsers, streams in both directions, a strict schema with generated clients, and calls a person can make with curl. Dots show how directly an HTTP API, Connect, and gRPC serve each. Bottom: a typical layout. Browsers and partners reach a gateway through an HTTP API, the gateway translates to gRPC between internal services, and a slow job leaves through a queue. A note says to pick the first goal for each boundary separately." /></a>
  <figcaption>Figure 5. Four goals compete at one boundary. A gateway lets the public edge and the internal network rank them differently.</figcaption>
</figure>

A common arrangement uses both. The public side is an HTTP API designed around resources. A gateway checks identity and translates, and internal services use gRPC. Envoy can perform the translation from annotations in the schema, and `grpc-gateway` generates a proxy that does the same. Translation has seams. Envoy represents a server stream as one JSON array, error details have to be mapped, and the public contract changes whenever someone edits an internal message. Separate public messages from internal ones once outside clients exist. [Envoy JSON transcoder](https://www.envoyproxy.io/docs/envoy/latest/configuration/http/http_filters/grpc_json_transcoder_filter)

A call may also be the wrong shape. If the caller does not need the answer in order to continue, a queue removes the shared fate of the two services and turns the unknown outcome into a message that is delivered again. If a browser only listens for updates, [Server-Sent Events](/field-notes/server-sent-events/) need no schema compiler. If both sides talk constantly, the [WebSocket field note](/field-notes/websocket/) describes that channel, along with the framing and recovery it leaves to you.

## Tradeoffs

A uniform interface trades specificity for reach. Any cache or proxy can take part, and operations that do not look like reading or replacing a resource have to be expressed as one. "Cancel this label and refund it" becomes a new resource that records the cancellation, or a custom action on an old one. Both work, and both need a convention.

A schema trades freedom for early detection. A mistake that would surface in production surfaces in a build. In return, each change passes through a compiler, a release of generated code, and an owner. For two services in one repository this is overhead, and for forty clients in five languages it is cheaper than the alternative.

Binary encoding trades inspection for size and parsing cost. The gain is large for small messages with many numeric fields, small for long strings, and close to zero when most of the latency is a database query. If a call takes 40 ms and encoding accounts for 0.3 ms, removing encoding entirely saves less than 1 percent.

Multiplexing trades connections for shared fate. One connection saves handshakes and memory, and it concentrates many calls on one server, one congestion window, and one lost packet. The [HTTP versions field note](/field-notes/http-versions-https-and-tls/) explains that last effect.

Tail latency follows from these choices more than from the protocol's name. A hot server caused by a sticky connection, a call waiting for a free stream, and a retry after a timeout each add far more to p99 than the difference between two encodings.

## Common misconceptions

"REST means JSON over HTTP." REST is a style with specific constraints, and JSON is one possible representation. An API can use JSON and HTTP and still be RPC in shape, which is often a sensible design.

"gRPC is fast because it is binary." Compact messages help. Connection reuse, multiplexing, and generated parsers contribute as well, and an HTTP API can use HTTP/2 and protobuf too, as LinkedIn did. Measure where the time goes first.

"RPC makes a remote call the same as a local one." The syntax can match. Latency, version skew, and unknown outcomes remain, and the first RPC papers said so.

"A timeout means that it failed." It means the caller stopped waiting. The label may have been bought.

"PUT is always safe to retry." Repeating one PUT is harmless on its own. If another client wrote in between, a late repeat overwrites the newer value. A condition such as `If-Match` with an entity tag prevents that.

"Protobuf schemas are always backward compatible." The format makes compatible changes easy. Reused numbers and changed meanings pass every parser.

"gRPC includes load balancing, so it is handled." The mechanism is included. The default policy sends every call to one address.

## Design heuristics

Give every remote call a deadline, and set it from what the user can wait for. The exception is a stream that is meant to stay open, which needs a rule for detecting a stalled peer.

Decide for each method whether it is safe, idempotent, or neither, and write it in the contract. Give the third group a key from the client. A method whose duplicates are harmless can skip the key.

Retry in one layer, within a budget, and only for methods and errors that you have named.

Prefer operations that match a user's task over operations that match a table row. Ten small calls across a network rarely beat one larger one. Watch the opposite error as well, where one response grows to hold everything for everyone.

Reserve the number and the name of each deleted protobuf field. Check compatibility in the build before the second client exists, because retrofitting the rule takes longer.

Test through the real path. Send a failing call, a long stream, and a large message through every proxy that production traffic uses.

Start with the protocol your team already operates. A new one should answer a problem you can describe with a number or an incident.

## How senior and staff engineers think about it

An engineer new to the subject compares syntax and benchmark charts. With experience, attention moves to what happens between two owners over several years.

They ask where the state lives. If a call creates something, one service holds the record that decides whether it happened. That record, together with the client's key, is what makes the call recoverable. A design with no such record has no correct answer after a timeout.

They ask where the failure boundary is. A synchronous call joins the availability of two services. If checkout needs four services that are each available 99.9 percent of the time, and they fail independently, checkout can reach about 99.6 percent at best. Some of those calls can become optional, cached, or asynchronous, and that change usually helps more than a new protocol.

They ask who owns the contract. An interface shared by many teams needs someone who can refuse a change, a place where schemas are published, and a date for retiring old versions. The tools do not create that authority.

They ask whether the browser is a client, now or later. The answer affects authentication, streaming, caching, and debugging all at once, and it is expensive to discover after the interface is fixed.

They ask about the scaling unit and the blast radius. With calls multiplexed on long connections, the unit is a server with its set of attached clients. When it fails, all of those calls fail together and reconnect together, so reconnection needs random delay.

They also ask whether the migration is justified. Dropbox and LinkedIn ran two protocols for a long time to avoid stopping work. The benefit should cover that period. Adding deadlines and idempotency keys to the existing HTTP services may deliver most of the reliability for much less effort, and it is worth doing first in either case.

## A mental model

Think of a remote call as a letter that asks someone to act, sent through a post office that sometimes loses mail in either direction. RPC decides that the letter names an action. REST decides that the letter names a thing and uses a small set of verbs that every sorting office understands. gRPC supplies printed forms, a stamp with an expiry time, and a receipt attached at the end.

Four questions apply to any of them. What does the caller know if no answer comes? How much time is left, and who else knows it? Who in the middle has to understand the message? Which changes can one side make without asking the other?

## What to take away

RPC, REST, and gRPC answer questions at different layers, so a system can use resource design, RPC between services, and protobuf under either. The network gives every remote call a third outcome besides success and failure, and only an idempotent operation or a remembered key resolves it. HTTP semantics let strangers in the path cache, revalidate, and repeat reads. gRPC puts deadlines, status, streaming, and generated code into one package, and in return asks for a path that keeps trailers, balancing per call, and careful field numbers. The choice belongs to each boundary. It begins with who the clients are and what must happen when the answer never arrives.

## Further Reading

- [Implementing Remote Procedure Calls](https://dl.acm.org/doi/10.1145/2080.357392) by Birrell and Nelson, 1984, explains stubs, binding, and call identifiers in a working system and states exactly what a failed call means.
- [A Note on Distributed Computing](https://dthain.github.io/distsys-fa21/papers/Waldo1997_Chapter_ANoteOnDistributedComputing.pdf) by Waldo and colleagues, 1994, argues that partial failure cannot be hidden behind a local interface.
- [RFC 707](https://www.rfc-editor.org/rfc/rfc707.html) shows the procedure call model being proposed for networks in 1976, with its limits already listed.
- [Architectural Styles and the Design of Network-based Software Architectures](https://ics.uci.edu/~fielding/pubs/dissertation/top.htm) is Fielding's dissertation, and chapters 5 and 6 define REST and separate it from RPC.
- [RFC 9110](https://www.rfc-editor.org/rfc/rfc9110.html) defines the methods, status codes, validators, and retry rules that HTTP APIs rely on.
- [gRPC over HTTP/2](https://github.com/grpc/grpc/blob/master/doc/PROTOCOL-HTTP2.md) is the wire specification, short enough to read in one sitting beside a packet capture.
- [gRPC retry design](https://github.com/grpc/proposal/blob/master/A6-client-retries.md) works through when a call may be repeated, including committed calls, hedging, and server pushback.
- [Protobuf language guide](https://protobuf.dev/programming-guides/proto3/) lists which schema changes are safe on the wire and which corrupt data.
- [Timeouts, retries, and backoff with jitter](https://aws.amazon.com/builders-library/timeouts-retries-and-backoff-with-jitter/) gives practical methods for choosing limits and shows how retries multiply through layers.
- [Courier](https://dropbox.tech/infrastructure/courier-dropbox-migration-to-grpc) records what a company added around gRPC and how it migrated without stopping.
- [Connect protocol](https://connectrpc.com/docs/protocol/) is a readable example of RPC designed to fit ordinary HTTP tools and browsers.
- [RFC 10008](https://www.rfc-editor.org/rfc/rfc10008.html) defines the QUERY method and compares it with GET and POST in one table.
